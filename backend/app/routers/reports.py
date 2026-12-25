"""M7: PDF reports (FR-REP-01, FR-REP-02)."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from ..access import open_case, open_report
from ..models import Report, SketchVersion, User
from ..schemas import ReportIn, ReportOut, SketchOut
from ..security import CurrentUser, Db, Investigator
from ..services import storage
from ..services.audit import record
from ..services.reports import ReportData, ReportSketch, build_pdf
from ..services.views import sketches_out
from ..worker.catalogue import IMAGE_MODELS

router = APIRouter(prefix="/api", tags=["M7 Reports"])

METHODS = {
    "generate": "Drawn from the description",
    "seed_reuse": "One feature changed, same seed",
    "inpaint": "Marked area redrawn",
}


def _report_sketch(s: SketchOut, path: str) -> ReportSketch:
    change = ""
    if s.refinement:
        change = f"From version {s.refinement.from_version}. {s.refinement.change}".replace("→", "to")
    return ReportSketch(version_no=s.version_no, image_file=storage.resolve(path), seed=s.seed,
                        created_at=s.created_at, method=METHODS[s.method], change=change)


def _out(report: Report, version_no: int, name: str) -> ReportOut:
    return ReportOut(report_id=report.report_id, case_id=report.case_id, sketch_id=report.sketch_id,
                     version_no=version_no, created_at=report.created_at, prepared_by=name)


@router.post("/cases/{case_id}/reports", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(case_id: int, body: ReportIn, user: Investigator, db: Db):
    case = open_case(db, user, case_id)
    rows = {s.sketch_id: s for s in db.scalars(select(SketchVersion).where(
        SketchVersion.case_id == case_id).order_by(SketchVersion.version_no))}
    final = next((s for s in rows.values() if s.is_final), None)
    if final is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Mark one version as the final sketch first.")
    if unknown := [i for i in body.include if i not in rows]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Sketch {unknown[0]} does not belong to this case.")
    wanted = set(body.include) - {final.sketch_id}
    shown = {s.sketch_id: s for s in sketches_out(db, rows.values())}

    report = Report(case_id=case_id, sketch_id=final.sketch_id, pdf_path="", created_by=user.user_id)
    db.add(report)
    db.flush()
    report.pdf_path = storage.report_file(case_id, report.report_id)

    description = final.attribute_set.description
    settings = final.settings
    model = IMAGE_MODELS.get(settings["model"])
    guide = "front-face guide on" if settings["front_face_guide"] else "front-face guide off"
    build_pdf(storage.new_file(report.pdf_path), ReportData(
        report_id=report.report_id, case_no=case.case_no, case_title=case.title,
        case_date=f"{case.case_date:%d %b %Y}", case_status=case.status.value.replace("_", " ").capitalize(),
        case_notes=case.notes, investigator=case.owner.name, prepared_by=user.name,
        prepared_at=datetime.now(timezone.utc), description_text=description.text,
        description_source=description.source, description_at=description.created_at,
        attributes=final.attribute_set.attributes,
        final=_report_sketch(shown[final.sketch_id], final.image_path),
        final_prompt=final.prompt, finalised_at=final.finalised_at, reviewer_notes=final.reviewer_notes,
        final_settings=f"{model.label if model else settings['model']}, {settings['size']} x {settings['size']}, "
                       f"{final.steps} steps, guidance {final.guidance:g}, {guide}",
        earlier=[_report_sketch(shown[i], rows[i].image_path) for i in rows if i in wanted]))

    record(db, user, "report_exported", f"case {case.case_no}",
           f"Created report {report.report_id}, final version {final.version_no}")
    db.commit()
    db.refresh(report)
    return _out(report, final.version_no, user.name)


@router.get("/cases/{case_id}/reports", response_model=list[ReportOut])
def list_reports(case_id: int, user: CurrentUser, db: Db):
    open_case(db, user, case_id)
    rows = db.execute(
        select(Report, SketchVersion.version_no, User.name)
        .join(SketchVersion, SketchVersion.sketch_id == Report.sketch_id)
        .join(User, User.user_id == Report.created_by)
        .where(Report.case_id == case_id).order_by(Report.report_id.desc()))
    return [_out(r, version, name) for r, version, name in rows]


@router.get("/reports/{report_id}/file")
def report_file(report_id: int, user: CurrentUser, db: Db, download: bool = False):
    """The PDF, shown in the browser or downloaded. Only downloads are logged as an export."""
    report, case = open_report(db, user, report_id)
    path = storage.resolve(report.pdf_path)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The PDF file is missing. Create the report again.")
    if download:
        record(db, user, "report_exported", f"case {case.case_no}", f"Downloaded report {report_id}")
        db.commit()
    name = storage.download_name(case.case_no, f"report-{report_id}.pdf")
    kind = "attachment" if download else "inline"
    return Response(path.read_bytes(), media_type="application/pdf", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": f'{kind}; filename="{name}"'})
