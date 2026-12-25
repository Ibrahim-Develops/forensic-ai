"""Audit log (FR-ADM-02, NFR-SEC-04).

record() only adds the entry to the current database session. It is saved together with
the change it describes, so an action can never be stored without its log entry.
"""

from sqlalchemy.orm import Session

from ..models import AuditLog, User

ACTIONS: dict[str, str] = {
    "login": "Signed in",
    "login_failed": "Failed sign-in",
    "password_changed": "Changed own password",
    "case_created": "Created case",
    "case_updated": "Updated case",
    "case_deleted": "Deleted case",
    "description_created": "Added description",
    "description_rejected": "Description rejected",
    "attributes_approved": "Approved attributes",
    "sketch_generated": "Generated sketches",
    "sketch_refined": "Refined sketch",
    "generation_failed": "Generation failed",
    "generation_retried": "Retried generation",
    "generation_cancelled": "Cancelled generation",
    "final_selected": "Selected final sketch",
    "image_exported": "Exported image",
    "report_exported": "Exported report",
    "user_created": "Created account",
    "user_deactivated": "Deactivated account",
    "user_activated": "Activated account",
    "password_reset": "Reset password",
    "settings_changed": "Changed model settings",
}


def record(db: Session, user: User | int | None, action: str, target: str, details: str = "") -> None:
    if action not in ACTIONS:
        raise ValueError(f"Unknown audit action: {action}")
    user_id = user.user_id if isinstance(user, User) else user
    db.add(AuditLog(user_id=user_id, action=action, target=target, details=details))
