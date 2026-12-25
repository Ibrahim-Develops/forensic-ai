"""M0: sign in and passwords (FR-AUTH-01)."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from ..config import get_settings
from ..models import AuditLog, User
from ..schemas import LoginIn, PasswordChangeIn, TokenOut, UserOut
from ..security import (
    Db, SignedIn, check_password_rules, create_token, hash_password, verify_password,
)
from ..services.audit import record

router = APIRouter(prefix="/api/auth", tags=["M0 Authentication"])

MAX_FAILED_TRIES = 5
LOCK_TIME = timedelta(minutes=5)
# Checked when the email is unknown, so both cases take equally long to answer
_DUMMY_HASH = hash_password("no-such-user")


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user), user=UserOut.model_validate(user),
                    expires_in=get_settings().access_token_minutes * 60)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Db):
    email = body.email.strip().lower()
    failed = db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "login_failed", AuditLog.target == email,
        AuditLog.time > datetime.now(timezone.utc) - LOCK_TIME))
    if failed >= MAX_FAILED_TRIES:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed attempts. Wait five minutes and try again.")

    user = db.scalars(select(User).where(User.email == email)).first()
    correct = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not correct:
        record(db, user, "login_failed", email)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The email or password is not correct.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "This account is deactivated. Ask your administrator.")

    user.last_login_at = func.now()
    record(db, user, "login", email)
    db.commit()
    db.refresh(user)
    return _token(user)


@router.get("/me", response_model=UserOut)
def me(user: SignedIn):
    return user


@router.post("/change-password", response_model=TokenOut)
def change_password(body: PasswordChangeIn, user: SignedIn, db: Db):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Your current password is not correct.")
    check_password_rules(body.new_password)
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Choose a password that is different from the current one.")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1  # signs out every other device
    record(db, user, "password_changed", user.email)
    db.commit()
    return _token(user)
