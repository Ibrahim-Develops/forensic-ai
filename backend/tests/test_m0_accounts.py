"""M0: sign in, roles and accounts."""

import re

import jwt

from app.config import get_settings
from app.models import User

from conftest import Account


def test_tc_auth_01_login_opens_the_system(api, admin):
    """Right password: a token. Wrong password: a clear error."""
    answer = api.post("/api/auth/login", json={"email": admin.email, "password": admin.password})
    assert answer.status_code == 200
    assert answer.json()["user"]["role"] == "admin"
    assert admin.get("/auth/me").json()["email"] == admin.email

    wrong = api.post("/api/auth/login", json={"email": admin.email, "password": "wrong"})
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "The email or password is not correct."
    # An unknown email gets the same answer, so nobody can test which accounts exist
    unknown = api.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert unknown.json() == wrong.json()


def test_tc_auth_02_other_users_case_is_refused(investigator, other_investigator):
    case = investigator.new_case()
    other_investigator.get(f"/cases/{case['case_id']}", expect=403)
    listed = other_investigator.get("/cases", params={"page_size": 100}).json()["items"]
    assert case["case_id"] not in [c["case_id"] for c in listed]


def test_tc_auth_02_nothing_of_another_users_case_can_be_reached(generated, other_investigator, investigator):
    case, sketch = generated["case_id"], generated["sketches"][0]["sketch_id"]
    investigator.post(f"/sketches/{sketch}/final")
    report = investigator.post(f"/cases/{case}/reports", expect=201).json()["report_id"]
    mask = "data:image/png;base64,AAAA"
    for method, path, body in [
        ("GET", f"/cases/{case}", None), ("PATCH", f"/cases/{case}", {"title": "x"}),
        ("DELETE", f"/cases/{case}", None), ("GET", f"/cases/{case}/timeline", None),
        ("GET", f"/cases/{case}/sketches", None), ("GET", f"/cases/{case}/jobs", None),
        ("GET", f"/cases/{case}/reports", None), ("POST", f"/cases/{case}/reports", {}),
        ("GET", f"/cases/{case}/compare?ids={sketch}&ids={sketch + 1}", None),
        ("POST", f"/cases/{case}/descriptions", {"source": "free_text", "text": "a man"}),
        ("POST", f"/cases/{case}/generate", {"attribute_id": generated["attributes"]["attribute_id"]}),
        ("GET", f"/attribute-sets/{generated['attributes']['attribute_id']}", None),
        ("PUT", f"/attribute-sets/{generated['attributes']['attribute_id']}", {"attributes": {}}),
        ("GET", f"/jobs/{generated['job']['job_id']}", None),
        ("POST", f"/jobs/{generated['job']['job_id']}/cancel", {}),
        ("GET", f"/sketches/{sketch}/image", None), ("GET", f"/sketches/{sketch}/export", None),
        ("POST", f"/sketches/{sketch}/refine", {"feature": "nose", "instruction": "thinner"}),
        ("POST", f"/sketches/{sketch}/region", {"feature": "nose", "instruction": "thinner", "mask": mask}),
        ("POST", f"/sketches/{sketch}/final", {}), ("GET", f"/reports/{report}/file", None),
    ]:
        other_investigator.call(method, path, 403, **({"json": body} if body is not None else {}))


def test_every_route_needs_a_login(api):
    """NFR-SEC-02, NFR-SEC-05: only the login itself and the health check are open."""
    open_routes = {"/api/auth/login", "/api/health"}
    checked = 0
    for path, operations in api.get("/openapi.json").json()["paths"].items():
        for method in operations if path not in open_routes else ():
            answer = api.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path))
            assert answer.status_code == 401, f"{method} {path} answered {answer.status_code} without a login"
            checked += 1
    assert checked > 30


def test_tc_auth_03_only_the_admin_creates_accounts(api, admin, investigator):
    """No public sign-up, a temporary password, and a forced change at the first sign-in."""
    investigator.post("/admin/users", {"name": "Someone", "email": "someone@example.com"}, expect=403)
    made = admin.post("/admin/users", {"name": "Sara Malik", "email": "Sara@Example.com"}, 201).json()
    assert made["user"]["role"] == "investigator"

    sara = Account(api, "sara@example.com", made["temporary_password"])
    assert sara.user["must_change_password"]
    assert sara.get("/cases", expect=403).json()["detail"] == "Choose your own password before you continue."
    sara.post("/auth/change-password", {"current_password": made["temporary_password"], "new_password": "short1"}, 422)
    changed = sara.post("/auth/change-password",
                        {"current_password": made["temporary_password"], "new_password": "Chosen-by-me-1"})
    sara.token = changed.json()["access_token"]
    sara.get("/cases", expect=200)
    admin.post("/admin/users", {"name": "Sara Again", "email": "sara@example.com"}, expect=409)


def test_admins_can_look_but_not_change_case_content(admin, generated):
    """NFR-SEC-03."""
    case, sketch = generated["case_id"], generated["sketches"][0]["sketch_id"]
    admin.get(f"/cases/{case}")
    admin.get(f"/sketches/{sketch}/image")
    assert admin.get(f"/cases/{case}").json()["can_edit"] is False
    admin.call("PATCH", f"/cases/{case}", 403, json={"title": "changed"})
    admin.call("DELETE", f"/cases/{case}", 403)
    admin.post("/cases", {"case_no": "A-1", "title": "x", "case_date": "2026-01-01"}, expect=403)
    admin.post(f"/cases/{case}/descriptions", {"source": "free_text", "text": "a man"}, expect=403)
    admin.post(f"/cases/{case}/generate", {"attribute_id": 1}, expect=403)
    admin.post(f"/sketches/{sketch}/refine", {"feature": "nose", "instruction": "thinner"}, expect=403)
    admin.post(f"/sketches/{sketch}/final", expect=403)


def test_passwords_are_stored_as_bcrypt_hashes(db, admin, investigator):
    """NFR-SEC-01: bcrypt with a cost of at least 10."""
    for user in db.query(User):
        kind, cost = user.password_hash.split("$")[1:3]
        assert kind == "2b" and int(cost) >= 10
        assert admin.password not in user.password_hash


def test_tokens_expire_and_cannot_be_forged(api, investigator):
    """NFR-SEC-02."""
    claims = jwt.decode(investigator.token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == get_settings().access_token_minutes * 60

    def status_with(changes, key=get_settings().jwt_secret):
        token = jwt.encode({**claims, **changes}, key, algorithm="HS256")
        return api.get("/api/cases", headers={"Authorization": f"Bearer {token}"}).status_code

    assert status_with({}) == 200
    assert status_with({"exp": claims["iat"] - 10}) == 401
    assert status_with({}, key="another-secret-of-more-than-32-bytes!") == 401
    assert status_with({"role": "admin"}) == 200  # the role comes from the database, not from the token
    forged = jwt.encode({**claims, "role": "admin"}, get_settings().jwt_secret, algorithm="HS256")
    assert api.get("/api/admin/users", headers={"Authorization": f"Bearer {forged}"}).status_code == 403
    unsigned = jwt.encode(claims, None, algorithm="none")
    assert api.get("/api/cases", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


def test_repeated_wrong_passwords_lock_the_login(api, new_investigator):
    user = new_investigator("Locked Out")
    for _ in range(5):
        assert api.post("/api/auth/login", json={"email": user.email, "password": "no"}).status_code == 401
    answer = api.post("/api/auth/login", json={"email": user.email, "password": user.password})
    assert answer.status_code == 429 and "five minutes" in answer.json()["detail"]
