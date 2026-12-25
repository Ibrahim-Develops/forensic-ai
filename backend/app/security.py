"""Passwords, login tokens and the access rules used by every route (M0)."""

import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import Role, User

ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 8
# bcrypt only reads the first 72 bytes, so anything longer would be silently cut
MAX_PASSWORD_BYTES = 72


# --------------------------------------------------------------------------
# Passwords (NFR-SEC-01)
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=get_settings().bcrypt_cost)
    return bcrypt.hashpw(password.encode(), salt).decode()


def verify_password(password: str, password_hash: str) -> bool:
    raw = password.encode()
    if len(raw) > MAX_PASSWORD_BYTES:
        return False
    return bcrypt.checkpw(raw, password_hash.encode())


def check_password_rules(password: str) -> None:
    problem = None
    if len(password) < MIN_PASSWORD_LENGTH:
        problem = f"Use at least {MIN_PASSWORD_LENGTH} characters."
    elif len(password.encode()) > MAX_PASSWORD_BYTES:
        problem = f"Use at most {MAX_PASSWORD_BYTES} characters."
    elif not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        problem = "Use at least one letter and one number."
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)


def temporary_password() -> str:
    """Random password for a new or reset account, without look-alike characters."""
    letters = "".join(c for c in string.ascii_letters if c not in "lIO")
    body = "".join(secrets.choice(letters) for _ in range(8))
    return f"{body}-{secrets.randbelow(9000) + 1000}"


# --------------------------------------------------------------------------
# Tokens (FR-AUTH-01, NFR-SEC-02)
# --------------------------------------------------------------------------
def give_temporary_password(user: User) -> str:
    """The old password and every open session of this person stop working at once."""
    password = temporary_password()
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.token_version += 1
    return password


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.user_id),
        "role": user.role.value,
        "ver": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().access_token_minutes),
    }
    return jwt.encode(claims, get_settings().jwt_secret, algorithm=ALGORITHM)


_bearer = HTTPBearer(auto_error=False)
Db = Annotated[Session, Depends(get_db)]


def _unauthorised(message: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, message, {"WWW-Authenticate": "Bearer"})


def signed_in_user(
    db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    """Any signed-in user, including one who still has to change a temporary password."""
    if credentials is None:
        raise _unauthorised("Sign in to continue.")
    try:
        claims = jwt.decode(credentials.credentials, get_settings().jwt_secret,
                            algorithms=[ALGORITHM], options={"require": ["exp", "sub", "ver"]})
        user = db.get(User, int(claims["sub"]))
    except jwt.ExpiredSignatureError:
        raise _unauthorised("Your session has expired. Sign in again.") from None
    except (jwt.InvalidTokenError, ValueError):
        raise _unauthorised("Sign in to continue.") from None

    if user is None or not user.is_active or claims["ver"] != user.token_version:
        raise _unauthorised("This session is no longer valid. Sign in again.")
    return user


def current_user(user: Annotated[User, Depends(signed_in_user)]) -> User:
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Choose your own password before you continue.")
    return user


# --------------------------------------------------------------------------
# Roles (FR-AUTH-02)
# --------------------------------------------------------------------------
def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role is not Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an administrator can do this.")
    return user


def require_investigator(user: Annotated[User, Depends(current_user)]) -> User:
    """Guards every route that changes case content: administrators may not (NFR-SEC-03)."""
    if user.role is not Role.investigator:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Administrators can view cases but not change them.")
    return user


SignedIn = Annotated[User, Depends(signed_in_user)]
CurrentUser = Annotated[User, Depends(current_user)]
Admin = Annotated[User, Depends(require_admin)]
Investigator = Annotated[User, Depends(require_investigator)]
