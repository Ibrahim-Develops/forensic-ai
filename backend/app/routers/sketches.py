"""M4 to M6: generation, refinement, comparison and the final sketch."""

import io

from fastapi import APIRouter, HTTPException, Query, Response, status
from PIL import Image
from sqlalchemy import func, select, update

from ..access import open_attribute_set, open_case, open_job, open_sketch
from ..config import AI_NOTICE
from ..models import Case, GenerationJob, JobStatus, SketchVersion
from ..nlp.instructions import REFINE_BY_KEY
from ..nlp.schema import FEATURES, describe_value, diff_attributes
from ..schemas import FinalIn, GenerateIn, JobOut, RefineIn, RegionIn, SketchOut
from ..security import CurrentUser, Db, Investigator
from ..services import sketches as service
from ..services import storage
from ..services.audit import record
from ..services.labels import label_image, labelled_png
from ..services.queue import worker_info
from ..services.views import job_out, sketches_out
from ..worker.regions import feature_region

router = APIRouter(prefix="/api", tags=["M4 Generation, M5 Refinement, M6 Comparison"])
ACTIVE = (JobStatus.queued, JobStatus.running)


# -- generation --------------------------------------------------------------
@router.post("/cases/{case_id}/generate", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def generate(case_id: int, body: GenerateIn, user: Investigator, db: Db):
    """Put a request for new sketch variants in the queue (FR-GEN-02, FR-GEN-04)."""
    case = open_case(db, user, case_id)
    attribute_set, owner = open_attribute_set(db, user, body.attribute_id)
    if owner.case_id != case.case_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "These attributes belong to another case.")
    job = service.start_generation(db, user, case, attribute_set)
    db.commit()
    return job_out(db, job)


@router.get("/cases/{case_id}/jobs", response_model=list[JobOut])
def active_jobs(case_id: int, user: CurrentUser, db: Db):
    """Jobs that are waiting, running, or failed without having been retried."""
    open_case(db, user, case_id)
    jobs = db.scalars(select(GenerationJob).where(
        GenerationJob.case_id == case_id,
        GenerationJob.status.in_([*ACTIVE, JobStatus.failed])).order_by(GenerationJob.job_id)).all()
    return [job_out(db, j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, user: CurrentUser, db: Db):
    return job_out(db, open_job(db, user, job_id)[0])


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
def retry_job(job_id: int, user: Investigator, db: Db):
    """Try a failed job again. Sketches it had already finished are kept (SRS 4.3)."""
    job, case = open_job(db, user, job_id)
    if job.status is not JobStatus.failed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a failed generation can be retried.")
    job.status, job.error, job.message = JobStatus.queued, "", "Waiting in the queue"
    job.created_at = func.now()  # joins the back of the queue
    record(db, user, "generation_retried", f"case {case.case_no}", f"Job {job.job_id}")
    db.commit()
    db.refresh(job)
    return job_out(db, job)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, user: Investigator, db: Db):
    """Stop a waiting or running job, or dismiss a failed one."""
    job, case = open_job(db, user, job_id)
    if job.status not in (*ACTIVE, JobStatus.failed):
        raise HTTPException(status.HTTP_409_CONFLICT, "This generation has already finished.")
    job.status, job.message = JobStatus.cancelled, "Cancelled"
    job.finished_at = func.now()
    record(db, user, "generation_cancelled", f"case {case.case_no}", f"Job {job.job_id}")
    db.commit()
    db.refresh(job)
    return job_out(db, job)


@router.get("/worker")
def worker(user: CurrentUser, db: Db):
    return worker_info(db)


# -- sketches ----------------------------------------------------------------
@router.get("/cases/{case_id}/sketches", response_model=list[SketchOut])
def list_sketches(case_id: int, user: CurrentUser, db: Db):
    """Every version of a case. parent_id links them into a tree (FR-REF-03)."""
    open_case(db, user, case_id)
    rows = db.scalars(select(SketchVersion).where(SketchVersion.case_id == case_id)
                      .order_by(SketchVersion.version_no)).all()
    return sketches_out(db, rows)


def _caption(case: Case, sketch: SketchVersion) -> str:
    return f"Case {case.case_no}, version {sketch.version_no}"


@router.get("/sketches/{sketch_id}/image")
def sketch_image(sketch_id: int, user: CurrentUser, db: Db, thumb: bool = False):
    """The sketch with the AI notice below it. No route returns an unlabelled image."""
    sketch, case = open_sketch(db, user, sketch_id)
    with Image.open(storage.resolve(sketch.image_path)) as image:
        labelled = label_image(image, _caption(case, sketch))
    if thumb:
        labelled.thumbnail((320, 360), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    labelled.save(buffer, "PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/sketches/{sketch_id}/export")
def export_image(sketch_id: int, user: CurrentUser, db: Db):
    """Download one sketch. The notice is in the picture and in the file details (FR-REP-02)."""
    sketch, case = open_sketch(db, user, sketch_id)
    with Image.open(storage.resolve(sketch.image_path)) as image:
        data = labelled_png(image, _caption(case, sketch), {
            "Case": case.case_no, "Version": str(sketch.version_no), "Seed": str(sketch.seed),
            "Model": str(sketch.settings.get("model", "")), "Comment": AI_NOTICE})
    record(db, user, "image_exported", f"case {case.case_no}", f"Version {sketch.version_no}")
    db.commit()
    name = storage.download_name(case.case_no, f"version-{sketch.version_no}.png")
    return Response(data, media_type="image/png", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": f'attachment; filename="{name}"'})


# -- refinement ----------------------------------------------------------------
@router.post("/sketches/{sketch_id}/refine", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def refine(sketch_id: int, body: RefineIn, user: Investigator, db: Db):
    """Change one feature and redraw with the same seed (FR-REF-01)."""
    sketch, _ = open_sketch(db, user, sketch_id)
    job = service.start_refinement(db, user, sketch, body.feature, body.instruction)
    db.commit()
    return job_out(db, job)


@router.get("/sketches/{sketch_id}/area")
def feature_area(sketch_id: int, feature: str, user: CurrentUser, db: Db):
    """The usual area of a feature as a mask, so a region can be marked without a mouse."""
    sketch, _ = open_sketch(db, user, sketch_id)
    if feature not in REFINE_BY_KEY:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose one of the listed features.")
    attributes = sketch.attribute_set.attributes
    look = {**attributes, "glasses": "glasses"} if feature == "glasses" else attributes
    with Image.open(storage.resolve(sketch.image_path)) as image:
        mask = feature_region(feature, attributes, look, image)
    buffer = io.BytesIO()
    mask.point(lambda v: 255 if v > 127 else 0).save(buffer, "PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/sketches/{sketch_id}/region", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def edit_region(sketch_id: int, body: RegionIn, user: Investigator, db: Db):
    """Redraw only the marked area (FR-REF-02)."""
    sketch, _ = open_sketch(db, user, sketch_id)
    job = service.start_region_edit(db, user, sketch, body.feature, body.instruction, body.mask)
    db.commit()
    return job_out(db, job)


# -- comparison and final choice ------------------------------------------------
@router.get("/cases/{case_id}/compare")
def compare(case_id: int, user: CurrentUser, db: Db, ids: list[int] = Query(min_length=2, max_length=6)):
    """Two or more versions with their attribute differences (FR-VER-01)."""
    open_case(db, user, case_id)
    rows = {s.sketch_id: s for s in db.scalars(select(SketchVersion).where(
        SketchVersion.case_id == case_id, SketchVersion.sketch_id.in_(ids)))}
    ordered = [rows[i] for i in dict.fromkeys(ids) if i in rows]
    if len(ordered) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Choose at least two versions of this case.")
    sets = [s.attribute_set.attributes for s in ordered]
    different = {key for other in sets[1:] for key in diff_attributes(sets[0], other)}
    if "age" in different:
        different.add("age_range")
    table = []
    for f in FEATURES:
        values = [describe_value(f.key, a.get(f.key)) for a in sets]
        if f.key == "age_range":
            values = [f"{v} (about {a['age']})" if a.get("age") else v for v, a in zip(values, sets)]
        table.append({"key": f.key, "label": f.label, "values": values, "different": f.key in different})
    return {"versions": sketches_out(db, ordered), "attributes": table}


@router.post("/sketches/{sketch_id}/final", response_model=SketchOut)
def mark_final(sketch_id: int, body: FinalIn, user: Investigator, db: Db):
    """Make this version the final sketch of the case (FR-VER-02)."""
    sketch, case = open_sketch(db, user, sketch_id)
    db.execute(update(SketchVersion).where(SketchVersion.case_id == case.case_id, SketchVersion.is_final,
                                           SketchVersion.sketch_id != sketch_id).values(is_final=False))
    sketch.is_final = True
    sketch.reviewer_notes = body.notes
    sketch.finalised_at = func.now()
    record(db, user, "final_selected", f"case {case.case_no}", f"Version {sketch.version_no}")
    db.commit()
    db.refresh(sketch)
    return sketches_out(db, [sketch])[0]
