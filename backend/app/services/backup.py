"""Automatic daily database backups (SRS 4.3).

The backend checks every half hour whether today's backup exists and makes it if not, so
a machine that was switched off at night still gets one. scripts/restore_backup.py puts
a backup back.
"""

import logging
import os
import shutil
import subprocess
import threading
from datetime import date
from pathlib import Path

from sqlalchemy.engine import make_url

from ..bundled_postgres import tool
from ..config import Settings, get_settings

log = logging.getLogger("forensic.backup")
CHECK_EVERY_SECONDS = 30 * 60


def pg_command(settings: Settings, program: str) -> tuple[list[str], dict[str, str]]:
    """Command line and environment for a PostgreSQL tool aimed at our database."""
    url = make_url(settings.sqlalchemy_url)
    try:
        path = tool(program)
    except FileNotFoundError:
        path = shutil.which(program) or program
    command = [path, "-h", url.host or "127.0.0.1", "-p", str(url.port or 5432), "-U", url.username or ""]
    # The password goes through the environment, where other users cannot see it
    return command, {**os.environ, "PGPASSWORD": url.password or ""}


def _run(settings: Settings, program: str, *arguments: str) -> None:
    command, env = pg_command(settings, program)
    result = subprocess.run([*command, *arguments], env=env, capture_output=True, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if result.returncode != 0:
        raise RuntimeError(f"{program} failed: {result.stderr.strip()}")


def dump_database(settings: Settings, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    try:
        _run(settings, "pg_dump", "-Fc", "-f", str(partial), make_url(settings.sqlalchemy_url).database)
        partial.replace(target)  # an interrupted backup never replaces a good one
    finally:
        partial.unlink(missing_ok=True)


def restore_database(settings: Settings, file: Path) -> None:
    """Replace the whole database with a backup. If anything fails, nothing has changed."""
    _run(settings, "pg_restore", "--clean", "--if-exists", "--no-owner", "--single-transaction",
         "-d", make_url(settings.sqlalchemy_url).database, str(file))


def make_backup(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    target = settings.backup_dir / f"forensic_ai_{date.today():%Y-%m-%d}.dump"
    dump_database(settings, target)
    for old in sorted(settings.backup_dir.glob("forensic_ai_*.dump"))[:-settings.backup_keep]:
        old.unlink()
    return target


def todays_backup_exists(settings: Settings) -> bool:
    return (settings.backup_dir / f"forensic_ai_{date.today():%Y-%m-%d}.dump").exists()


def start_daily_backups(stop: threading.Event) -> threading.Thread:
    def loop() -> None:
        settings = get_settings()
        while not stop.is_set():
            if not todays_backup_exists(settings):
                try:
                    log.info("Database backup saved: %s", make_backup(settings).name)
                except Exception:
                    log.exception("Database backup failed, will try again")
            stop.wait(CHECK_EVERY_SECONDS)

    thread = threading.Thread(target=loop, name="daily-backup", daemon=True)
    thread.start()
    return thread
