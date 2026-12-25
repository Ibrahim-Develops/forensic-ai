"""Runs the PostgreSQL server that is installed with the Python packages.

This saves a separate database installation. Set DATABASE_URL in .env to use your own
PostgreSQL server instead; nothing in this file is used then.
"""

import importlib.util
import os
import subprocess
import tempfile
from pathlib import Path

import psycopg
from psycopg import sql

from .config import Settings

_EXE = ".exe" if os.name == "nt" else ""
# Keeps the server alive when Ctrl+C is pressed in the window that started it
_DETACHED = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0


def tool(name: str) -> str:
    """Full path of pg_ctl, pg_dump and so on."""
    spec = importlib.util.find_spec("pixeltable_pgserver")
    if spec and spec.submodule_search_locations:
        root = Path(list(spec.submodule_search_locations)[0])
        for version in ("pginstall18", "pginstall"):
            path = root / version / "bin" / f"{name}{_EXE}"
            if path.exists():
                return str(path)
    raise FileNotFoundError(f"{name} was not found. Run setup.bat again.")


def data_folder(settings: Settings) -> Path:
    return settings.data_dir / "postgres"


def is_running(settings: Settings) -> bool:
    result = subprocess.run([tool("pg_isready"), "-h", "127.0.0.1", "-p", str(settings.pg_port), "-q"],
                            creationflags=_DETACHED)
    return result.returncode == 0


def start(settings: Settings) -> None:
    folder = data_folder(settings)
    logs = settings.data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)

    if not (folder / "PG_VERSION").exists():
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            password_file = Path(tmp) / "pw"
            password_file.write_text(settings.pg_password, encoding="utf-8")
            subprocess.run(
                [tool("initdb"), "-D", str(folder), "-U", settings.pg_user, f"--pwfile={password_file}",
                 "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--no-instructions"],
                check=True, capture_output=True, creationflags=_DETACHED)

    if not is_running(settings):
        # The log goes to a file: inheriting this process's output would block it on Windows
        with open(logs / "postgres-start.log", "ab") as out:
            subprocess.run(
                [tool("pg_ctl"), "start", "-D", str(folder), "-w", "-t", "60",
                 "-l", str(logs / "postgres.log"),
                 "-o", f"-p {settings.pg_port} -c listen_addresses=127.0.0.1"],
                check=True, stdout=out, stderr=out, stdin=subprocess.DEVNULL, creationflags=_DETACHED)

    create_database(settings, settings.pg_database)


def create_database(settings: Settings, name: str) -> None:
    with psycopg.connect(host="127.0.0.1", port=settings.pg_port, user=settings.pg_user,
                         password=settings.pg_password, dbname="postgres", autocommit=True) as db:
        exists = db.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if not exists:
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def stop(settings: Settings) -> None:
    if is_running(settings):
        subprocess.run([tool("pg_ctl"), "stop", "-D", str(data_folder(settings)), "-m", "fast", "-w"],
                       check=False, capture_output=True, creationflags=_DETACHED)
