"""M6 comparison, M7 reports, M8 administration, and the system rules around them."""

import io
import re
import time
from datetime import date, datetime

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

from app.config import AI_NOTICE, get_settings
from app.database import engine
from app.services import backup


# -- M6 -----------------------------------------------------------------------------
def test_tc_ver_01_compare_shows_what_differs(investigator, generated, run_worker):
    first = generated["sketches"][0]
    investigator.post(f"/sketches/{first['sketch_id']}/refine", {"feature": "nose", "instruction": "thinner"}, 202)
    run_worker()
    child = investigator.get(f"/cases/{generated['case_id']}/sketches").json()[-1]
    answer = investigator.get(f"/cases/{generated['case_id']}/compare",
                              params={"ids": [first["sketch_id"], child["sketch_id"]]}).json()
    assert [v["version_no"] for v in answer["versions"]] == [1, 5]
    assert [a["key"] for a in answer["attributes"] if a["different"]] == ["nose"]
    nose = next(a for a in answer["attributes"] if a["key"] == "nose")
    assert [v.lower() for v in nose["values"]] == ["broad", "thin"]
    investigator.get(f"/cases/{generated['case_id']}/compare", expect=422, params={"ids": [first["sketch_id"]]})


def test_tc_ver_02_one_final_sketch_per_case(investigator, generated):
    one, two = generated["sketches"][:2]
    investigator.post(f"/sketches/{one['sketch_id']}/final", {"notes": "First choice"})
    investigator.post(f"/sketches/{two['sketch_id']}/final", {"notes": "The witness prefers this one"})
    sketches = investigator.get(f"/cases/{generated['case_id']}/sketches").json()
    final = [s for s in sketches if s["is_final"]]
    assert [s["sketch_id"] for s in final] == [two["sketch_id"]]
    assert final[0]["reviewer_notes"] == "The witness prefers this one"
    assert investigator.get(f"/cases/{generated['case_id']}").json()["final_sketch_id"] == two["sketch_id"]


# -- M7 -----------------------------------------------------------------------------
@pytest.fixture
def report(investigator, generated, run_worker):
    case = generated["case_id"]
    investigator.call("PATCH", f"/cases/{case}", 200, json={
        "title": "Robbery <b>& theft</b>", "notes": "Seen by two people"})
    first = generated["sketches"][0]
    investigator.post(f"/sketches/{first['sketch_id']}/refine", {"feature": "nose", "instruction": "thinner"}, 202)
    run_worker()
    sketches = investigator.get(f"/cases/{case}/sketches").json()
    investigator.post(f"/cases/{case}/reports", expect=409)  # no final sketch chosen yet
    investigator.post(f"/sketches/{sketches[-1]['sketch_id']}/final", {"notes": "Approved by the witness"})
    made = investigator.post(f"/cases/{case}/reports", {"include": [s["sketch_id"] for s in sketches[:4]]}, 201).json()
    return {"case": generated["case"], "report": made, "final": sketches[-1]}


def test_tc_rep_01_report_contains_the_whole_case(investigator, report):
    answer = investigator.get(f"/reports/{report['report']['report_id']}/file", params={"download": True})
    assert answer.headers["content-type"] == "application/pdf"
    assert "attachment" in answer.headers["content-disposition"]
    pdf = PdfReader(io.BytesIO(answer.content))
    words = " ".join(" ".join(page.extract_text() for page in pdf.pages).split())
    for expected in (report["case"]["case_no"], "Robbery <b>& theft</b>", "Ayesha Khan", "Seen by two people",
                     "man around 30, oval face", "Approved by the witness", "Thin", "Oval", "Version 1", "Version 4",
                     str(report["final"]["seed"])):
        assert expected in words, expected
    assert sum(len(page.images) for page in pdf.pages) == 5


def test_tc_rep_02_notice_on_every_page_and_image(investigator, report):
    content = investigator.get(f"/reports/{report['report']['report_id']}/file").content
    pages = [" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(content)).pages]
    for number, words in enumerate(pages, 1):
        assert AI_NOTICE in words and f"Page {number} of {len(pages)}" in words

    sketch = report["final"]["sketch_id"]
    for path in (f"/sketches/{sketch}/image", f"/sketches/{sketch}/export"):
        image = Image.open(io.BytesIO(investigator.get(path).content))
        assert image.width == 512 and image.height > 512  # the notice is below the drawing
        band = np.asarray(image.convert("L"))[512:]
        assert band.min() < 40 and (band > 200).sum() > 500  # light letters on a dark band
    exported = Image.open(io.BytesIO(investigator.get(f"/sketches/{sketch}/export").content))
    assert exported.text["Description"] == AI_NOTICE


def test_no_wording_claims_an_identity(investigator, report):
    """SRS 4.4: the system never claims that a sketch is a real person."""
    content = investigator.get(f"/reports/{report['report']['report_id']}/file").content
    words = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages).lower()
    assert not re.search(r"identified as|match(es|ed)? (the|a) (suspect|person)|is the suspect|culprit", words)


# -- M8 -----------------------------------------------------------------------------
def test_tc_adm_01_deactivate_and_reset(api, admin, new_investigator):
    user = new_investigator("Short Stay")
    user_id = user.user["user_id"]
    user.get("/cases")
    admin.post(f"/admin/users/{user_id}/deactivate")
    user.get("/cases", expect=401)  # the open session ends at once
    login = {"email": user.email, "password": user.password}
    assert api.post("/api/auth/login", json=login).status_code == 403
    admin.post(f"/admin/users/{user_id}/activate")
    assert api.post("/api/auth/login", json=login).status_code == 200
    temporary = admin.post(f"/admin/users/{user_id}/reset-password").json()["temporary_password"]
    assert api.post("/api/auth/login", json=login).status_code == 401
    answer = api.post("/api/auth/login", json={"email": user.email, "password": temporary})
    assert answer.json()["user"]["must_change_password"]
    admin.post(f"/admin/users/{admin.user['user_id']}/deactivate", expect=409)  # nobody locks out the admins


def test_a_locked_out_admin_can_be_helped_on_the_server(api, db, capsys, monkeypatch):
    import runpy

    from app.config import PROJECT_ROOT
    from app.models import Role, User
    email = "second-admin@example.com"
    db.add(User(name="Second Admin", email=email, password_hash="forgotten", role=Role.admin))
    db.commit()
    monkeypatch.setattr("sys.argv", ["reset_admin_password.py", email])
    runpy.run_path(str(PROJECT_ROOT / "scripts" / "reset_admin_password.py"), run_name="__main__")
    password = re.search(r"Password:  (\S+)", capsys.readouterr().out).group(1)
    answer = api.post("/api/auth/login", json={"email": email, "password": password})
    assert answer.status_code == 200 and answer.json()["user"]["must_change_password"]


def test_tc_adm_02_audit_log(admin, investigator, report):
    case = f"case {report['case']['case_no']}"
    log = admin.get("/admin/audit", params={"search": report["case"]["case_no"], "page_size": 200}).json()["items"]
    actions = {e["action"] for e in log if e["target"] == case}
    assert {"case_created", "description_created", "sketch_generated", "sketch_refined", "final_selected",
            "report_exported"} <= actions
    for entry in log:
        assert entry["user_email"] == investigator.email
        assert (datetime.now().astimezone() - datetime.fromisoformat(entry["time"])).total_seconds() < 600
    drawn = next(e for e in log if e["action"] == "sketch_generated")
    assert "Versions 1 to 4" in drawn["details"] and "30 steps" in drawn["details"]

    only = admin.get("/admin/audit", params={"action": "report_exported"}).json()["items"]
    assert {e["action"] for e in only} == {"report_exported"}
    assert admin.get("/admin/audit", params={"date_to": "2020-01-01"}).json()["total"] == 0
    investigator.get("/admin/audit", expect=403)


def test_the_audit_log_cannot_be_changed(api):
    """NFR-SEC-04: there is no route that edits or removes an entry."""
    paths = api.get("/openapi.json").json()["paths"]
    assert all(set(methods) == {"get"} for path, methods in paths.items() if "audit" in path)


def test_tc_adm_03_model_settings_are_used_for_the_next_generation(admin, investigator, run_worker):
    old = admin.get("/admin/settings").json()
    keys = ("image_model", "image_size", "num_variants", "steps", "guidance", "front_face_guide")
    before = {k: old[k] for k in keys}
    assert all(m["licence"] for m in old["models"])
    try:
        admin.call("PUT", "/admin/settings", 200, json={**before, "num_variants": 2, "steps": 20, "image_size": 768})
        case = investigator.new_case()["case_id"]
        attributes = investigator.describe(case)["attribute_id"]
        investigator.post(f"/cases/{case}/generate", {"attribute_id": attributes}, 202)
        run_worker()
        sketches = investigator.get(f"/cases/{case}/sketches").json()
        assert [(s["steps"], s["settings"]["size"]) for s in sketches] == [(20, 768)] * 2
        assert Image.open(io.BytesIO(investigator.get(f"/sketches/{sketches[0]['sketch_id']}/image").content)).width == 768
    finally:
        admin.call("PUT", "/admin/settings", 200, json=before)
    for wrong in ({"steps": 500}, {"image_size": 4096}, {"image_model": "someone/unknown-model"}):
        admin.call("PUT", "/admin/settings", 422, json={**before, **wrong})
    investigator.call("PUT", "/admin/settings", 403, json=before)


# -- system rules ---------------------------------------------------------------------
def test_queries_answer_within_two_seconds_on_average(investigator, generated, admin):
    """NFR-PERF-01, with 1000 extra cases in the database."""
    from app.database import SessionLocal
    from app.models import Case
    with SessionLocal() as session:
        session.add_all(Case(created_by=investigator.user["user_id"], case_no=f"BULK-{i}", title=f"Bulk case {i}",
                             case_date=date(2026, 1, 1 + i % 28), notes="") for i in range(1000))
        session.commit()
    times = []
    for user, path in [(investigator, "/cases?page_size=100"), (investigator, "/cases?search=bulk"),
                       (investigator, f"/cases/{generated['case_id']}/timeline"),
                       (investigator, f"/cases/{generated['case_id']}/sketches"), (admin, "/admin/audit"),
                       (admin, "/cases?search=BULK-77")] * 3:
        started = time.perf_counter()
        user.get(path)
        times.append(time.perf_counter() - started)
    assert sum(times) / len(times) < 2 and max(times) < 2


def test_daily_backup_can_be_restored(investigator):
    """SRS 4.3: a backup is made, and restoring it brings back exactly what was there."""
    case = investigator.new_case(case_no="BACKUP-1", title="Must survive")
    settings = get_settings()
    file = backup.make_backup(settings)
    assert file.exists() and file.stat().st_size > 1000 and date.today().isoformat() in file.name
    assert not list(settings.backup_dir.glob("*.partial"))

    later = investigator.new_case(case_no="BACKUP-2", title="Made after the backup")
    investigator.call("PATCH", f"/cases/{case['case_id']}", 200, json={"title": "Changed by mistake"})
    engine.dispose()  # as after stopping the system, which restoring asks for
    backup.restore_database(settings, file)
    assert investigator.get(f"/cases/{case['case_id']}").json()["title"] == "Must survive"
    investigator.get(f"/cases/{later['case_id']}", expect=404)

    broken = settings.backup_dir / "broken.dump"
    broken.write_bytes(file.read_bytes()[:-400])
    with pytest.raises(RuntimeError):
        backup.restore_database(settings, broken)
    assert investigator.get(f"/cases/{case['case_id']}").json()["title"] == "Must survive"


def test_security_headers_and_unknown_addresses(api):
    answer = api.get("/api/nothing-here")
    assert answer.status_code == 404 and answer.json()["detail"]
    assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in answer.headers["content-security-policy"]
