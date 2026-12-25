"""Gives an administrator a new temporary password, for when nobody can sign in any more.

    <runtime folder>\\venv\\Scripts\\python.exe scripts\\reset_admin_password.py [email]

It only works on this computer, for someone who can read .env. The system asks for a new
password at the next sign-in.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.chdir(sys.path[0])

from sqlalchemy import select  # noqa: E402

from app import bundled_postgres  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import give_temporary_password  # noqa: E402
from app.services.audit import record  # noqa: E402


def main() -> None:
    settings = get_settings()
    own_server = settings.uses_bundled_postgres and not bundled_postgres.is_running(settings)
    if own_server:
        bundled_postgres.start(settings)
    try:
        with SessionLocal() as db:
            admins = {u.email: u for u in db.scalars(select(User).where(User.role == Role.admin))}
            email = sys.argv[1].lower() if len(sys.argv) > 1 else next(iter(admins), "")
            if email not in admins:
                sys.exit(f"There is no administrator {email}. Administrators: {', '.join(admins) or 'none'}")
            password = give_temporary_password(admins[email])
            record(db, None, "password_reset", email, "With the script on the server")
            db.commit()
            print(f"Email:     {email}\nPassword:  {password}  (temporary, use it once)")
    finally:
        if own_server:
            bundled_postgres.stop(settings)


if __name__ == "__main__":
    main()
