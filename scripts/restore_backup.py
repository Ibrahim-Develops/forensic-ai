"""Puts a database backup back (SRS 4.3).

    restore_backup.bat                 show the backups that exist
    restore_backup.bat 2026-12-11      go back to the backup of that day

Stop Forensic AI first. The present data is saved as a backup of its own before anything is
changed. Sketch images and reports are ordinary files in data\\storage. They are not part of
the backup and are not touched, so copy that folder to a safe place as well.
"""

import argparse
import os
import socket
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")

from app import bundled_postgres  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.services.backup import dump_database, restore_database  # noqa: E402


def choose(folder: Path, wanted: str) -> Path:
    given = Path(wanted)
    for file in (given, folder / wanted, folder / f"forensic_ai_{wanted}.dump"):
        if file.is_file():
            return file.resolve()
    sys.exit(f"There is no backup called {wanted}. Start this without a date to see all backups.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore a database backup")
    parser.add_argument("backup", nargs="?", help="date of the backup, for example 2026-12-11, or a file")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    options = parser.parse_args()
    settings = get_settings()

    files = sorted(settings.backup_dir.glob("*.dump"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not options.backup:
        print("Backups in", settings.backup_dir)
        for file in files:
            made = datetime.fromtimestamp(file.stat().st_mtime)
            print(f"  {made:%d %b %Y, %H:%M}   {file.stat().st_size / 1024:8.0f} kB   {file.name}")
        print("Give a date to restore one, for example:  restore_backup.bat 2026-12-11" if files
              else "  none yet. One is made every day while Forensic AI is running.")
        return

    file = choose(settings.backup_dir, options.backup)
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", settings.port)) == 0:
            sys.exit("Forensic AI is running. Stop it first (Ctrl+C in its window), then try again.")
    if not options.yes:
        print(f"All cases, accounts and log entries made after {file.name} will be gone from the system.")
        if input("Type RESTORE to continue: ").strip() != "RESTORE":
            sys.exit("Nothing was changed.")

    was_running = not settings.uses_bundled_postgres or bundled_postgres.is_running(settings)
    if settings.uses_bundled_postgres:
        bundled_postgres.start(settings)
    try:
        safety = settings.backup_dir / f"before_restore_{datetime.now():%Y-%m-%d_%H%M%S}.dump"
        dump_database(settings, safety)
        print(f"The present data was saved as {safety.name}")
        restore_database(settings, file)
        print(f"Restored {file.name}. Start Forensic AI again with start.bat.")
    finally:
        if not was_running:
            bundled_postgres.stop(settings)


if __name__ == "__main__":
    main()
