"""Where images and reports live on disk (NFR-SEC-05).

The folder is never served directly. Files only leave through routes that first check
who is asking. The database stores paths relative to this folder, so it can be moved.
"""

from pathlib import Path

from ..config import get_settings


def resolve(relative: str) -> Path:
    root = get_settings().storage_dir.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path is outside the storage folder")
    return path


def download_name(case_no: str, rest: str) -> str:
    """For example "case-FIR-151-26-version-5.png". File names in a web answer must be plain ASCII."""
    plain = "".join(c if c.isascii() and c.isalnum() else "-" for c in case_no)
    return f"case-{plain}-{rest}"


def new_file(relative: str) -> Path:
    path = resolve(relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def sketch_file(case_id: int, sketch_id: int) -> str:
    return f"cases/{case_id}/sketches/{sketch_id}.png"


def mask_file(case_id: int, job_id: int) -> str:
    return f"cases/{case_id}/masks/job_{job_id}.png"


def report_file(case_id: int, report_id: int) -> str:
    return f"cases/{case_id}/reports/report_{report_id}.pdf"
