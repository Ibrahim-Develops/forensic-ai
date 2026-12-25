"""M8: accounts, audit log and model settings. Every route needs an administrator."""

from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..config import get_settings
from ..models import AuditLog, GenerationJob, JobStatus, ModelSettings, Role, User
from ..schemas import (
    AuditListOut, AuditOut, ModelSettingsIn, NewPasswordOut, UserIn, UserOut,
)
from ..security import Admin, Db, give_temporary_password, hash_password, temporary_password
from ..services.audit import ACTIONS, record
from ..services.queue import worker_info
from ..worker.catalogue import CONTROLNET, IMAGE_MODELS, local_path

router = APIRouter(prefix="/api/admin", tags=["M8 Administration"])


# -- accounts (FR-AUTH-03, FR-ADM-01) -------------------------------------------
@router.get("/users", response_model=list[UserOut])
def list_users(admin: Admin, db: Db):
    return db.scalars(select(User).order_by(User.role.desc(), User.name)).all()


@router.post("/users", response_model=NewPasswordOut, status_code=status.HTTP_201_CREATED)
def create_investigator(body: UserIn, admin: Admin, db: Db):
    """There is no public sign-up. The temporary password is shown once and must be changed."""
    password = temporary_password()
    user = User(name=body.name, email=body.email.lower(), role=Role.investigator,
                password_hash=hash_password(password), must_change_password=True)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.") from None
    record(db, admin, "user_created", user.email, user.name)
    db.commit()
    db.refresh(user)
    return NewPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


def _investigator(db, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This account was not found.")
    if user.role is not Role.investigator:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only investigator accounts are managed here.")
    return user


@router.post("/users/{user_id}/deactivate", response_model=UserOut)
def deactivate(user_id: int, admin: Admin, db: Db):
    """Block the account and end its open sessions. Its cases and log entries stay."""
    user = _investigator(db, user_id)
    if user.is_active:
        user.is_active = False
        user.token_version += 1
        record(db, admin, "user_deactivated", user.email)
        db.commit()
    return user


@router.post("/users/{user_id}/activate", response_model=UserOut)
def activate(user_id: int, admin: Admin, db: Db):
    user = _investigator(db, user_id)
    if not user.is_active:
        user.is_active = True
        record(db, admin, "user_activated", user.email)
        db.commit()
    return user


@router.post("/users/{user_id}/reset-password", response_model=NewPasswordOut)
def reset_password(user_id: int, admin: Admin, db: Db):
    user = _investigator(db, user_id)
    password = give_temporary_password(user)
    record(db, admin, "password_reset", user.email)
    db.commit()
    return NewPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


# -- audit log (FR-ADM-02) --------------------------------------------------------
@router.get("/audit", response_model=AuditListOut)
def audit_log(
    admin: Admin, db: Db,
    search: str = Query("", max_length=200), action: str = "", user_id: int | None = None,
    date_from: date | None = None, date_to: date | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
):
    query = select(AuditLog, User).outerjoin(User, User.user_id == AuditLog.user_id)
    if text := search.strip():
        pattern = "%" + text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        query = query.where(or_(AuditLog.target.ilike(pattern), AuditLog.details.ilike(pattern),
                                User.name.ilike(pattern), User.email.ilike(pattern)))
    if action:
        query = query.where(AuditLog.action == action)
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    # Days are meant in local time, as the person reading the log sees them
    if date_from:
        query = query.where(AuditLog.time >= datetime.combine(date_from, time.min).astimezone())
    if date_to:
        query = query.where(AuditLog.time < datetime.combine(date_to + timedelta(days=1), time.min).astimezone())
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(AuditLog.log_id.desc()).limit(page_size).offset((page - 1) * page_size))
    return AuditListOut(total=total, items=[
        AuditOut(log_id=entry.log_id, time=entry.time, action=entry.action,
                 action_label=ACTIONS.get(entry.action, entry.action), target=entry.target,
                 details=entry.details, user_name=user.name if user else "Unknown",
                 user_email=user.email if user else "")
        for entry, user in rows])


@router.get("/audit/actions")
def audit_actions(admin: Admin) -> dict[str, str]:
    return ACTIONS


# -- model settings (FR-ADM-03) ------------------------------------------------------
_SETTING = {"image_model": "Model", "image_size": "Size", "num_variants": "Variants", "steps": "Steps",
            "guidance": "Guidance", "front_face_guide": "Front-face guide"}


def _setting_words(value: Any) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return IMAGE_MODELS[value].label if value in IMAGE_MODELS else str(value)


def _settings_out(db) -> dict[str, Any]:
    row = db.get(ModelSettings, 1)
    folder = get_settings().models_dir
    return {
        "image_model": row.image_model, "image_size": row.image_size, "num_variants": row.num_variants,
        "steps": row.steps, "guidance": row.guidance, "front_face_guide": row.front_face_guide,
        "updated_at": row.updated_at,
        "models": [{"id": m.repo, "label": m.label, "licence": m.licence, "note": m.note,
                    "installed": local_path(m, folder) is not None} for m in IMAGE_MODELS.values()],
        "guide_installed": local_path(CONTROLNET, folder) is not None,
    }


@router.get("/settings")
def get_model_settings(admin: Admin, db: Db):
    return _settings_out(db)


@router.put("/settings")
def save_model_settings(body: ModelSettingsIn, admin: Admin, db: Db):
    folder = get_settings().models_dir
    model = IMAGE_MODELS.get(body.image_model)
    if model is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose one of the listed models.")
    if local_path(model, folder) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"{model.label} is not downloaded. Run scripts/download_models.py first.")
    if body.front_face_guide and local_path(CONTROLNET, folder) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The front-face guide is not downloaded. Run scripts/download_models.py first.")
    row = db.get(ModelSettings, 1)
    changes = []
    for field, value in body.model_dump().items():
        if getattr(row, field) != value:
            changes.append(f"{_SETTING[field]}: {_setting_words(getattr(row, field))} to {_setting_words(value)}")
            setattr(row, field, value)
    if changes:
        record(db, admin, "settings_changed", "model settings", "; ".join(changes))
        db.commit()
    return _settings_out(db)


@router.get("/performance")
def performance(admin: Admin, db: Db):
    """Recorded generation times, for NFR-PERF-03 and the evaluation in SRS 6.3."""
    jobs = db.scalars(select(GenerationJob).where(
        GenerationJob.status == JobStatus.done, GenerationJob.seconds.is_not(None))
        .order_by(GenerationJob.job_id.desc()).limit(50)).all()
    return {
        "worker": worker_info(db),
        "jobs": [{"job_id": j.job_id, "kind": j.kind, "images": len(j.request["seeds"]),
                  "size": j.request["size"], "steps": j.request["steps"],
                  "model": j.request["model"], "front_face_guide": j.request["front_face_guide"],
                  "seconds": j.seconds, "finished_at": j.finished_at} for j in jobs],
    }
