"""M1: cases, search and history."""

from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..access import open_case
from ..models import (
    AttributeSet, Case, CaseStatus, Description, GenerationJob, JobStatus, Report, Role,
    SketchVersion, User,
)
from ..schemas import CaseIn, CaseListOut, CaseOut, CasePatch
from ..security import CurrentUser, Db, Investigator
from ..services.audit import record
from ..services.views import cases_out, sketches_out

router = APIRouter(prefix="/api/cases", tags=["M1 Cases"])


def _duplicate(case_no: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, f"You already have a case with number {case_no}.")


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(body: CaseIn, user: Investigator, db: Db):
    case = Case(created_by=user.user_id, **body.model_dump())
    db.add(case)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _duplicate(body.case_no) from None
    record(db, user, "case_created", f"case {case.case_no}", case.title)
    db.commit()
    db.refresh(case)
    return cases_out(db, [case], user)[0]


@router.get("", response_model=CaseListOut)
def list_cases(
    user: CurrentUser, db: Db,
    search: str = Query("", max_length=200),
    status_: CaseStatus | None = Query(None, alias="status"),
    date_from: date | None = None, date_to: date | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Search by case number, title or date, and filter by status (FR-CASE-02)."""
    query = select(Case).where(Case.deleted_at.is_(None))
    if user.role is Role.investigator:
        query = query.where(Case.created_by == user.user_id)
    if text := search.strip():
        pattern = "%" + text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        matches = [Case.case_no.ilike(pattern), Case.title.ilike(pattern)]
        try:
            matches.append(Case.case_date == date.fromisoformat(text))
        except ValueError:
            pass
        query = query.where(or_(*matches))
    if status_:
        query = query.where(Case.status == status_)
    if date_from:
        query = query.where(Case.case_date >= date_from)
    if date_to:
        query = query.where(Case.case_date <= date_to)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Case.created_at.desc(), Case.case_id.desc())
                      .limit(page_size).offset((page - 1) * page_size)).all()
    return CaseListOut(items=cases_out(db, rows, user), total=total)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: int, user: CurrentUser, db: Db):
    return cases_out(db, [open_case(db, user, case_id)], user)[0]


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(case_id: int, body: CasePatch, user: Investigator, db: Db):
    case = open_case(db, user, case_id)
    changes = []
    for field, value in body.model_dump(exclude_none=True).items():
        old = getattr(case, field)
        if old == value:
            continue
        setattr(case, field, value)
        if field == "status":
            changes.append(f"Status: {old.value} to {value.value}".replace("_", " "))
        elif field == "notes":
            changes.append("Notes changed")
        else:
            name = {"case_no": "Case number", "title": "Title", "case_date": "Date"}[field]
            changes.append(f"{name}: {old} to {value}")
    if changes:
        record(db, user, "case_updated", f"case {case.case_no}", "; ".join(changes))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise _duplicate(body.case_no or "") from None
    return cases_out(db, [case], user)[0]


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(case_id: int, user: Investigator, db: Db):
    """Hide the case from every list. Its records stay in the database and the backups."""
    case = open_case(db, user, case_id)
    case.deleted_at = datetime.now(timezone.utc)
    for job in db.scalars(select(GenerationJob).where(
            GenerationJob.case_id == case_id,
            GenerationJob.status.in_([JobStatus.queued, JobStatus.running]))):
        job.status = JobStatus.cancelled
        job.message = "The case was deleted"
    record(db, user, "case_deleted", f"case {case.case_no}", case.title)
    db.commit()


@router.get("/{case_id}/timeline")
def case_timeline(case_id: int, user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    """Every description, sketch version and refinement in time order (FR-CASE-03)."""
    case = open_case(db, user, case_id)
    events: list[dict[str, Any]] = [
        {"time": case.created_at, "kind": "case", "title": "Case created", "text": case.title,
         "sketch_ids": []}]

    for d in db.scalars(select(Description).where(Description.case_id == case_id)):
        attribute_id = db.scalar(select(func.max(AttributeSet.attribute_id)).where(
            AttributeSet.description_id == d.description_id, AttributeSet.origin != "refined"))
        events.append({
            "time": d.created_at, "kind": "description", "text": d.text, "sketch_ids": [],
            "attribute_id": attribute_id,
            "title": "Description added" if d.source == "free_text" else "Guided form filled in"})

    sketches = db.scalars(select(SketchVersion).where(SketchVersion.case_id == case_id)
                          .order_by(SketchVersion.version_no)).all()
    batches: dict[Any, list] = {}
    for s in sketches_out(db, sketches):
        if s.refinement:
            events.append({
                "time": s.created_at, "kind": "refinement", "sketch_ids": [s.sketch_id],
                "title": f"Version {s.version_no}, refined from version {s.refinement.from_version}",
                "text": s.refinement.change})
        else:
            batches.setdefault(s.settings.get("job_id", s.sketch_id), []).append(s)
    for batch in batches.values():
        first, last = batch[0].version_no, batch[-1].version_no
        events.append({
            "time": batch[-1].created_at, "kind": "sketch", "text": "",
            "sketch_ids": [s.sketch_id for s in batch],
            "title": f"Versions {first} to {last} generated" if last > first
                     else f"Version {first} generated"})

    for s in sketches:
        if s.is_final and s.finalised_at:
            events.append({"time": s.finalised_at, "kind": "final", "sketch_ids": [s.sketch_id],
                           "title": f"Version {s.version_no} marked as final", "text": s.reviewer_notes})

    for r, name in db.execute(select(Report, User.name).join(User, User.user_id == Report.created_by)
                              .where(Report.case_id == case_id)):
        events.append({"time": r.created_at, "kind": "report", "sketch_ids": [],
                       "title": f"Report {r.report_id} exported", "text": f"Prepared by {name}"})
    return sorted(events, key=lambda e: e["time"])
