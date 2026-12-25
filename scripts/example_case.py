"""Creates an example investigator and a complete example case with real sketches.

    1. Start the system with start.bat and wait until it runs.
    2. <runtime folder>\\venv\\Scripts\\python.exe scripts\\example_case.py

It does what an investigator does, through the same web API: a description, four sketches,
two refinements, a final sketch and a report. Email and first password of the example
investigator are written to .env (EXAMPLE_EMAIL and EXAMPLE_PASSWORD). The witness
description is made up.
"""

import base64
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")

from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import create_token, hash_password, temporary_password  # noqa: E402
from app.services.audit import record  # noqa: E402

EMAIL = "example@forensic-ai.local"
DESCRIPTION = ("The man was around 30 years old. He had an oval face, short curly black hair and thick eyebrows. "
               "His nose was broad and he had a light beard. I also noticed a scar on his left cheek.")


class Api:
    def __init__(self):
        self.token, self.context = "", None
        for scheme in ("http", "https"):
            self.base = f"{scheme}://127.0.0.1:{get_settings().port}/api"
            if scheme == "https":  # our own certificate on our own computer
                self.context = ssl._create_unverified_context()
            try:
                self("GET", "/health")
                return
            except OSError:
                continue
        sys.exit("Forensic AI is not running. Start it with start.bat, then try again.")

    def __call__(self, method: str, path: str, body: dict | None = None) -> Any:
        request = urllib.request.Request(
            self.base + path, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60, context=self.context) as answer:
                content = answer.read()
                return json.loads(content) if "json" in answer.headers["Content-Type"] else content
        except urllib.error.HTTPError as error:
            sys.exit(f"{method} {path}: {json.load(error)['detail']}")

    def draw(self, what: str, path: str, body: dict) -> list[int]:
        """Put a drawing in the queue, wait for it and return the new sketches."""
        job, started = self("POST", path, body), time.monotonic()
        while job["status"] in ("queued", "running"):
            print(f"\r{what}: {job['progress']} %  ", end="", flush=True)
            time.sleep(2)
            job = self("GET", f"/jobs/{job['job_id']}")
        print(f"\r{what}: {job['status']} after {time.monotonic() - started:.0f} seconds")
        if job["status"] != "done":
            sys.exit(job["error"] or 1)
        return job["sketch_ids"]


def example_investigator() -> str:
    """A login token for the example account, which is created if it does not exist."""
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == EMAIL))
        if user is None:
            password = temporary_password()
            user = User(name="Example Investigator", email=EMAIL, role=Role.investigator,
                        password_hash=hash_password(password))
            db.add(user)
            record(db, None, "user_created", EMAIL, "With the script for the example case")
            db.commit()
            with open(ROOT / ".env", "a", encoding="utf-8") as env:
                env.write(f"\n# Account of the example case (scripts/example_case.py)\n"
                          f"EXAMPLE_EMAIL={EMAIL}\nEXAMPLE_PASSWORD={password}\n")
            print("Created the example account. Its email and password are in .env.")
        return create_token(user)


def main() -> None:
    api = Api()
    api.token = example_investigator()
    number = api("GET", "/cases?search=EXAMPLE-")["total"] + 1
    case = api("POST", "/cases", {
        "case_no": f"EXAMPLE-{number:03}", "title": "Example with an invented witness", "case_date": f"{date.today()}",
        "notes": "Made by scripts/example_case.py. The person does not exist."})["case_id"]
    attributes = api("POST", f"/cases/{case}/descriptions", {"source": "free_text", "text": DESCRIPTION})

    variants = api.draw("Four sketches", f"/cases/{case}/generate", {"attribute_id": attributes["attribute_id"]})
    thinner = api.draw("Thinner nose", f"/sketches/{variants[0]}/refine", {"feature": "nose", "instruction": "make the nose thinner"})[0]
    beard_area = base64.b64encode(api("GET", f"/sketches/{thinner}/area?feature=facial_hair")).decode()
    final = api.draw("Beard in a marked area", f"/sketches/{thinner}/region", {
        "feature": "facial_hair", "instruction": "full beard", "mask": f"data:image/png;base64,{beard_area}"})[0]

    api("POST", f"/sketches/{final}/final", {"notes": "The witness chose this version."})
    api("POST", f"/cases/{case}/reports", {"include": [variants[0], thinner]})
    print(f"Ready: case EXAMPLE-{number:03}. Sign in as {EMAIL} to see it.")


if __name__ == "__main__":
    main()
