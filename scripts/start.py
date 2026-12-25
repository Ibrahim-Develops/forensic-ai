"""Starts Forensic AI: the database, the web backend and the GPU worker.

    start.bat                 this computer only, http://127.0.0.1:8000
    start.bat https           encrypted, needed before other computers may connect (NFR-SEC-02)
    start.bat --no-browser    do not open the browser
    start.bat --no-worker     website only, sketches wait in the queue

Ctrl+C stops everything.
"""

import argparse
import ipaddress
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

import uvicorn  # noqa: E402

from app import bundled_postgres  # noqa: E402
from app.config import get_settings  # noqa: E402
from certificate import make_certificate  # noqa: E402


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def port_is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1" if host == "0.0.0.0" else host, port)) != 0


class WorkerProcess:
    """Runs the GPU worker and starts it again if it ever crashes."""

    ALREADY_RUNNING = 3  # the same number as in app/worker/run.py

    def __init__(self, log_file: Path):
        self.log_file = log_file
        self.stopping = threading.Event()
        self.process: subprocess.Popen | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _run(self) -> None:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        pause = 10
        while not self.stopping.is_set():
            started = time.monotonic()
            with open(self.log_file, "ab") as log:
                self.process = subprocess.Popen([sys.executable, "-m", "app.worker.run"], cwd=BACKEND,
                                                stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                                creationflags=flags)
                code = self.process.wait()
            if self.stopping.is_set():
                return
            if code == self.ALREADY_RUNNING:
                print("Another GPU worker already draws for this database, so none was started here.", flush=True)
                return
            # A worker that never gets going is tried less and less often
            pause = 10 if time.monotonic() - started > 300 else min(pause * 2, 120)
            print(f"The GPU worker stopped (code {code}). Starting it again in {pause} seconds. "
                  f"Details: {self.log_file}", flush=True)
            self.stopping.wait(pause)

    def stop(self) -> None:
        self.stopping.set()
        if self.process and self.process.poll() is None:
            # A half-finished sketch goes back into the queue at the next start
            self.process.terminate()
            self.process.wait(timeout=10)


def open_browser(url: str) -> None:
    for _ in range(120):
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=2):
                break
        except OSError as error:
            if "CERTIFICATE" in str(error).upper():
                break  # the server answers; our own certificate is simply not known to Python
            time.sleep(0.5)
    webbrowser.open(url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Forensic AI")
    parser.add_argument("mode", nargs="?", choices=["http", "https"], default="http")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-worker", action="store_true")
    options = parser.parse_args()

    settings = get_settings()
    certificate, key = settings.ssl_certfile, settings.ssl_keyfile
    if options.mode == "https" and not certificate:
        certificate, key = make_certificate(settings.data_dir / "certificate")
    secure = bool(certificate and key)
    if not secure and not is_loopback(settings.host):
        sys.exit("Other computers may only connect over HTTPS, because passwords would otherwise be sent "
                 "in plain text.\nStart with:  start.bat https")
    if not port_is_free(settings.host, settings.port):
        sys.exit(f"Port {settings.port} is already in use. Forensic AI may already be running: "
                 f"try the address in your browser, or change PORT in .env.")

    logs = settings.data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if settings.uses_bundled_postgres:
        print("Starting the database", flush=True)
        bundled_postgres.start(settings)

    shown_host = "localhost" if secure or settings.host == "0.0.0.0" else settings.host
    url = f"{'https' if secure else 'http'}://{shown_host}:{settings.port}"
    worker = WorkerProcess(logs / "worker.log")
    try:
        if not options.no_worker:
            worker.start()
        if not options.no_browser:
            threading.Thread(target=open_browser, args=(url,), daemon=True).start()
        print(f"Forensic AI is starting on {url}\nPress Ctrl+C to stop.", flush=True)
        uvicorn.run("app.main:app", host=settings.host, port=settings.port, log_level="warning",
                    ssl_certfile=certificate or None, ssl_keyfile=key or None, server_header=False)
    except KeyboardInterrupt:
        pass
    finally:
        print("Stopping", flush=True)
        worker.stop()
        if settings.uses_bundled_postgres:
            bundled_postgres.stop(settings)


if __name__ == "__main__":
    main()
