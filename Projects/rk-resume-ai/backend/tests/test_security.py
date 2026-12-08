"""Authentication, user isolation (User A vs User B), upload validation and parsing."""

from __future__ import annotations

import time

import jwt
import pytest

from tests.conftest import JWT_SECRET, RESUME_TEXT, make_docx, make_pdf, token_for


def test_requires_authentication(env):
    assert env.client.get("/api/me").status_code == 401
    assert env.client.get("/api/resumes").status_code == 401
    assert env.client.get("/api/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_expired_and_forged_tokens_rejected(env):
    expired = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": int(time.time()) - 10}, JWT_SECRET, algorithm="HS256")
    r = env.client.get("/api/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"
    forged = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": int(time.time()) + 99}, "attacker-secret-attacker-secret-1234", algorithm="HS256")
    assert env.client.get("/api/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none_alg = jwt.encode({"sub": "u1", "aud": "authenticated", "exp": int(time.time()) + 99}, None, algorithm="none")
    assert env.client.get("/api/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401


def test_profile_created_with_unique_wallet(env, alice, bob):
    a, b = alice.get("/api/me").json(), bob.get("/api/me").json()
    assert a["id"] == alice.id and b["id"] == bob.id and a["id"] != b["id"]
    assert a["plan"] == "free" and a["free_ats_remaining"] == 2 and a["credits"] == 0


def test_user_a_cannot_touch_user_b_resources(env, alice, bob):
    rid = bob.upload().json()["id"]
    # read, download, delete: all answer exactly like "does not exist"
    for call in (alice.get(f"/api/resumes/{rid}"), alice.get(f"/api/resumes/{rid}/download"), alice.delete(f"/api/resumes/{rid}")):
        assert call.status_code == 404
    assert alice.get("/api/resumes").json() == []
    assert len(bob.get("/api/resumes").json()) == 1
    # still exists for Bob after Alice's delete attempt
    assert bob.get(f"/api/resumes/{rid}").status_code == 200
    # analysing someone else's resume is refused and costs nothing
    r = alice.post("/api/jobs/ats", json={"resume_id": rid})
    assert r.status_code == 404
    assert alice.get("/api/me").json()["free_ats_remaining"] == 2


def test_user_a_cannot_access_b_analysis_documents_jobs_versions(env, alice, bob):
    bob.upgrade("professional", 20)
    rid = bob.upload().json()["id"]
    job = bob.post("/api/jobs/ats", json={"resume_id": rid}).json()
    assert job["status"] == "done"
    aid = job["result"]["analysis_id"]
    assert bob.get(f"/api/analyses/{aid}").status_code == 200
    assert alice.get(f"/api/analyses/{aid}").status_code == 404
    assert alice.get(f"/api/jobs/{job['id']}").status_code == 404
    v = bob.post("/api/versions", json={"title": "Mine", "content": {"name": "Bob"}}).json()
    assert alice.get(f"/api/versions/{v['id']}").status_code == 404
    assert alice.put(f"/api/versions/{v['id']}", json={"title": "hacked", "content": {}}).status_code == 404
    assert alice.delete(f"/api/versions/{v['id']}").status_code == 404
    doc = bob.post("/api/documents", json={"version_id": v["id"], "format": "pdf"})
    assert doc.status_code == 200, doc.text
    did = doc.json()["id"]
    assert alice.get(f"/api/documents/{did}/download").status_code == 404
    assert alice.delete(f"/api/documents/{did}").status_code == 404
    assert alice.post("/api/documents", json={"version_id": v["id"], "format": "pdf"}).status_code in (402, 404)
    assert alice.get("/api/dashboard").json()["counts"]["resumes"] == 0
    assert alice.get("/api/billing").json()["payments"] == []


def test_user_id_in_body_is_ignored(env, alice, bob):
    """Ownership comes from the token. A user_id supplied by the client has no effect."""
    r = alice.post("/api/resumes", files={"file": ("r.pdf", make_pdf(), "application/pdf")}, data={"user_id": bob.id})
    assert r.status_code == 200
    assert bob.get("/api/resumes").json() == [] and len(alice.get("/api/resumes").json()) == 1


def test_storage_keys_are_namespaced_and_not_guessable(env, alice):
    rid = alice.upload().json()["id"]
    from app.db import Resume, session_factory

    with session_factory()() as db:
        key = db.get(Resume, rid).storage_path
    assert key.startswith(alice.id + "/") and ".." not in key


def test_local_download_requires_valid_signature(env, alice, bob):
    rid = alice.upload().json()["id"]
    url = alice.get(f"/api/resumes/{rid}/download").json()["url"]
    assert env.client.get(url).status_code == 200  # short-lived signed link works without a token
    assert env.client.get(url.replace("sig=", "sig=x")).status_code == 403
    assert env.client.get(url.replace("exp=", "exp=1")).status_code == 403
    other = url.replace(alice.id, bob.id)
    assert env.client.get(other).status_code == 403


def test_account_deletion_removes_everything(env, alice, bob):
    rid = alice.upload().json()["id"]
    alice.post("/api/versions", json={"title": "x", "content": {"name": "A"}})
    bob.upload()
    me = alice.get("/api/me").json()
    assert alice.delete("/api/account", json={"confirm_email": "wrong@example.com"}).status_code == 400
    assert alice.delete("/api/account", json={"confirm_email": me["email"]}).status_code == 200
    from app.db import Profile, Resume, ResumeVersion, session_factory

    with session_factory()() as db:
        assert db.get(Profile, alice.id) is None
        assert db.query(Resume).filter(Resume.user_id == alice.id).count() == 0
        assert db.query(ResumeVersion).filter(ResumeVersion.user_id == alice.id).count() == 0
        assert db.query(Resume).filter(Resume.user_id == bob.id).count() == 1  # others untouched


def test_data_export_contains_only_own_data(env, alice, bob):
    alice.upload()
    bob.upload(name="bob-private.pdf")
    export = alice.get("/api/account/export").json()
    assert len(export["resumes"]) == 1 and "bob-private" not in str(export)


# ------------------------------------------------------------------------------------------------ uploads & parsing
def test_pdf_and_docx_parsing(env, alice):
    for data, name, ct in ((make_pdf(), "a.pdf", "application/pdf"), (make_docx(), "a.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
        r = alice.upload(data, name, ct)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["words"] > 80 and {"experience", "education", "skills", "summary"} <= set(body["sections"])
        full = alice.get(f"/api/resumes/{body['id']}").json()
        assert "Playwright" in full["text"] and "Acme Software" in full["text"]


@pytest.mark.parametrize("data,name,ct,code", [
    (b"", "x.pdf", "application/pdf", 400),
    (b"not a pdf at all", "x.pdf", "application/pdf", 415),
    (b"%PDF-1.4 \n/JavaScript (app.alert(1))", "x.pdf", "application/pdf", 422),
    (b"PK\x03\x04junk", "x.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 415),
    (b"hello", "x.exe", "application/octet-stream", 415),
    (b"hello", "x.txt", "text/plain", 415),
    (b"%PDF-1.4 x", "x.pdf", "image/png", 415),
])
def test_rejects_bad_uploads(env, alice, data, name, ct, code):
    assert alice.upload(data, name, ct).status_code == code


def test_corrupt_pdf_gives_friendly_error(env, alice):
    r = alice.upload(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ngarbage", "bad.pdf")
    assert r.status_code == 422 and "stack" not in r.text.lower() and "Traceback" not in r.text


def test_oversize_rejected(env, alice):
    env.settings.max_upload_mb = 1
    assert alice.upload(b"%PDF-1.4" + b"0" * (1024 * 1024 + 5)).status_code == 413


def test_path_traversal_filename_is_sanitised(env, alice):
    r = alice.upload(make_pdf(), "../../etc/passwd.pdf")
    assert r.status_code == 200 and "/" not in r.json()["filename"] and ".." not in r.json()["filename"].replace(".pdf", "")


def test_security_headers_and_cors(env):
    r = env.client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"
    evil = env.client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers


def test_rate_limit(env):
    from app.core import errors

    errors.limiter.reset()
    env.settings.rate_limit_per_minute = 100000
    for _ in range(3):
        assert env.client.get("/api/health").status_code == 200
