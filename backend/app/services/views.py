"""Turns database rows into the JSON shapes used by several routes."""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    Case, Description, GenerationJob, Refinement, Role, SketchVersion, User,
)
from ..nlp.instructions import REFINE_BY_KEY, summarise
from ..schemas import CaseOut, JobOut, RefinementOut, SketchOut
from .queue import position_and_wait


def cases_out(db: Session, cases: Iterable[Case], viewer: User) -> list[CaseOut]:
    cases = list(cases)
    ids = [c.case_id for c in cases]

    def count(model) -> dict[int, int]:
        rows = db.execute(select(model.case_id, func.count()).where(model.case_id.in_(ids))
                          .group_by(model.case_id))
        return dict(rows.all())

    descriptions, sketches = count(Description), count(SketchVersion)
    final = dict(db.execute(select(SketchVersion.case_id, SketchVersion.sketch_id)
                            .where(SketchVersion.case_id.in_(ids), SketchVersion.is_final)).all())
    latest = dict(db.execute(select(SketchVersion.case_id, func.max(SketchVersion.sketch_id))
                             .where(SketchVersion.case_id.in_(ids))
                             .group_by(SketchVersion.case_id)).all())
    return [
        CaseOut(
            case_id=c.case_id, case_no=c.case_no, title=c.title, case_date=c.case_date, status=c.status,
            notes=c.notes, created_at=c.created_at, owner_id=c.created_by, owner_name=c.owner.name,
            descriptions=descriptions.get(c.case_id, 0), sketches=sketches.get(c.case_id, 0),
            final_sketch_id=final.get(c.case_id),
            cover_sketch_id=final.get(c.case_id) or latest.get(c.case_id),
            can_edit=viewer.role is Role.investigator and c.created_by == viewer.user_id,
        )
        for c in cases
    ]


def sketches_out(db: Session, sketches: Iterable[SketchVersion]) -> list[SketchOut]:
    sketches = list(sketches)
    by_id = {s.sketch_id: s for s in sketches}
    refinements = {
        r.new_sketch_id: r
        for r in db.scalars(select(Refinement).where(Refinement.new_sketch_id.in_(by_id)))
    }
    out = []
    for s in sketches:
        refinement = None
        r = refinements.get(s.sketch_id)
        if r:
            parent = by_id.get(r.sketch_id) or db.get(SketchVersion, r.sketch_id)
            change = summarise(parent.attribute_set.attributes, s.attribute_set.attributes)
            feature = REFINE_BY_KEY[r.feature]
            refinement = RefinementOut(
                from_sketch_id=parent.sketch_id, from_version=parent.version_no, feature=r.feature,
                feature_label=feature.label, instruction=r.instruction,
                change=change or f"{feature.label}: area redrawn")
        out.append(SketchOut(
            sketch_id=s.sketch_id, case_id=s.case_id, version_no=s.version_no, parent_id=s.parent_id,
            attribute_id=s.attribute_id, attributes=s.attribute_set.attributes, prompt=s.prompt,
            negative_prompt=s.negative_prompt, seed=s.seed, steps=s.steps, guidance=s.guidance,
            method=s.method, settings=s.settings, is_final=s.is_final, reviewer_notes=s.reviewer_notes,
            created_at=s.created_at, refinement=refinement))
    return out


def job_out(db: Session, job: GenerationJob) -> JobOut:
    ahead, wait = position_and_wait(db, job)
    return JobOut(
        job_id=job.job_id, case_id=job.case_id, kind=job.kind, status=job.status,
        progress=job.progress, message=job.message, error=job.error, jobs_ahead=ahead,
        wait_seconds=wait, total=len(job.request["seeds"]), sketch_ids=job.result,
        parent_sketch_id=job.request.get("parent_sketch_id"), attribute_id=job.request["attribute_id"],
        created_at=job.created_at, seconds=job.seconds)
