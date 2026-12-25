"""Who may open what (FR-AUTH-02, NFR-SEC-03).

Investigators reach only their own cases. Administrators may look at any case but every
route that changes one uses the ``Investigator`` dependency, which turns them away.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .models import AttributeSet, Case, Description, GenerationJob, Report, Role, SketchVersion, User


def _not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} was not found.")


def open_case(db: Session, user: User, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if case is None or case.deleted_at is not None:
        raise _not_found("This case")
    if user.role is Role.investigator and case.created_by != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This case belongs to another investigator.")
    return case


def open_sketch(db: Session, user: User, sketch_id: int) -> tuple[SketchVersion, Case]:
    sketch = db.get(SketchVersion, sketch_id)
    if sketch is None:
        raise _not_found("This sketch")
    return sketch, open_case(db, user, sketch.case_id)


def open_attribute_set(db: Session, user: User, attribute_id: int) -> tuple[AttributeSet, Case]:
    attribute_set = db.get(AttributeSet, attribute_id)
    if attribute_set is None:
        raise _not_found("This attribute set")
    description = db.get(Description, attribute_set.description_id)
    return attribute_set, open_case(db, user, description.case_id)


def open_job(db: Session, user: User, job_id: int) -> tuple[GenerationJob, Case]:
    job = db.get(GenerationJob, job_id)
    if job is None:
        raise _not_found("This job")
    return job, open_case(db, user, job.case_id)


def open_report(db: Session, user: User, report_id: int) -> tuple[Report, Case]:
    report = db.get(Report, report_id)
    if report is None:
        raise _not_found("This report")
    return report, open_case(db, user, report.case_id)
