"""Test fixtures: isolated SQLite DB, local storage, real JWT signing, and mocked AI / Razorpay HTTP (tests only)."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import time
import uuid

import httpx
import jwt
import pytest
from docx import Document
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

JWT_SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"
WEBHOOK_SECRET = "whsec_test"
KEY_SECRET = "rzp_secret_test"

RESUME_TEXT = """Asha Raman
Senior QA Engineer | Chennai, India | +91 98765 43210 | asha@example.com | linkedin.com/in/asha-raman
Professional Summary
Senior QA engineer with 6 years of experience in web and API testing, automation with Playwright and Python, and CI pipelines for enterprise clients.
Core Skills
Playwright, Python, Selenium, Pytest, REST APIs, Postman, Jira, Git, SQL, Agile
Professional Experience
Senior QA Engineer - Acme Software Pvt Ltd  Jan 2021 - Present
• Built Playwright and Python automation suites covering 120 test cases for the checkout flow
• Led regression testing for 4 releases and reported defects in Jira
• Automated REST API checks with Postman and Pytest
QA Engineer - Beta Systems  Jun 2018 - Dec 2020
• Executed functional and regression tests on web applications
• Wrote test cases and documented defects with screenshots
Education
B.Sc Computer Science - Madras University 2014 - 2017
Certifications
ISTQB Foundation Level
Projects
Test Dashboard - Built a reporting dashboard for test results using Python and SQL
"""


def make_pdf(text: str = RESUME_TEXT) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.split("\n"):
        c.setFont("Helvetica", 10)
        c.drawString(40, y, line[:110])
        y -= 14
        if y < 40:
            c.showPage()
            y = 800
    c.save()
    return buf.getvalue()


def make_docx(text: str = RESUME_TEXT) -> bytes:
    d = Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def token_for(user_id: str, email: str = "", name: str = "Test User") -> dict:
    t = jwt.encode({"sub": user_id, "email": email or f"{user_id[:6]}@example.com", "aud": "authenticated", "exp": int(time.time()) + 3600, "user_metadata": {"full_name": name}}, JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


class FakeAI:
    """Deterministic stand-in for the model endpoint. Used ONLY in automated tests."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail = False
        self.last_user = ""

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        user = body["messages"][-1]["content"]
        self.last_user = user if isinstance(user, str) else ""
        self.calls.append(self.last_user[:60])
        if self.fail:
            return httpx.Response(500, json={"error": "boom"})
        u = self.last_user
        if "Extract the resume below" in u:
            out = {"name": "Asha Raman", "headline": "Senior QA Engineer", "contact": {"email": "asha@example.com", "phone": "+91 98765 43210", "location": "Chennai, India", "links": ["linkedin.com/in/asha-raman"]}, "summary": "Senior QA engineer with 6 years of experience in web and API testing.", "experience": [{"company": "Acme Software Pvt Ltd", "title": "Senior QA Engineer", "start": "Jan 2021", "end": "Present", "bullets": ["Built Playwright and Python automation suites covering 120 test cases for the checkout flow", "Led regression testing for 4 releases and reported defects in Jira"]}, {"company": "Beta Systems", "title": "QA Engineer", "start": "Jun 2018", "end": "Dec 2020", "bullets": ["Executed functional and regression tests on web applications"]}], "education": [{"institution": "Madras University", "degree": "B.Sc Computer Science", "start": "2014", "end": "2017"}], "skills": [{"group": "Core Skills", "items": ["Playwright", "Python", "Selenium", "Pytest", "REST APIs"]}], "projects": [{"name": "Test Dashboard", "description": "Reporting dashboard for test results", "tech": ["Python", "SQL"], "bullets": ["Built a reporting dashboard for test results using Python and SQL"]}], "certifications": ["ISTQB Foundation Level"]}
        elif "Extract the hiring requirements" in u:
            out = {"title": "QA Automation Engineer", "required_skills": ["Playwright", "Python", "Kubernetes"], "preferred_skills": ["Selenium", "Docker"], "tools": ["Jira"], "responsibilities": ["Build automation"], "min_experience_years": 4}
        elif "Compare the resume" in u:
            out = {"experience_alignment": "Strong alignment with automation work.", "relevant_projects": ["Test Dashboard"], "gaps": ["No Kubernetes evidence"], "suggestions": [{"what": "Kubernetes", "how": "Only add it if you have real experience; confirm it first."}]}
        elif "scoring engine" in u:
            out = {"strengths": ["Clear automation experience"], "issues": ["Few quantified results"], "recommendations": [{"area": "Experience", "severity": "high", "issue": "Bullets lack outcomes", "why": "Recruiters scan for impact", "how": "Add real results", "suggested_wording": "Built Playwright suites covering [number] test cases"}] * 5}
        elif "Rewrite the summary" in u:
            out = {"headline": "Senior QA Automation Engineer", "summary": "QA automation engineer with 6 years of experience building Playwright and Python suites for web and API testing.", "experience": [{"index": 0, "bullets": ["Built Playwright and Python automation suites covering 120 test cases for the checkout flow", "Cut release regression time by 73% across 4 releases", "Led regression testing for 4 releases and reported defects in Jira"]}], "projects": [], "skills_order": ["Playwright", "Python", "Kubernetes", "Selenium"], "questions": ["Do you have Kubernetes experience you can confirm?"]}
        elif "Write Naukri profile content" in u:
            out = {"resume_headline": "Senior QA Automation Engineer | Playwright | Python | API Testing | CI Pipelines | Regression Testing | Jira" * 2, "profile_summary": "Senior QA engineer. " * 120, "key_skills": [f"Skill {i}" for i in range(60)], "project_descriptions": [{"name": "Test Dashboard", "description": "Dashboard", "role_description": "x" * 400, "skills_used": ["Python"]}], "preferred_job_roles": ["QA Automation Engineer"]}
        elif "Correct grammar" in u or "Improve clarity" in u or "professional summary" in u:
            out = {"suggestion": "Built suites that improved coverage by 99%.", "notes": []}
        else:
            out = {"suggestion": "short"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(out)}}], "usage": {"prompt_tokens": 100, "completion_tokens": 50}})


class FakeRazorpay:
    def __init__(self) -> None:
        self.payments: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/orders"):
            body = json.loads(request.content)
            oid = "order_" + uuid.uuid4().hex[:12]
            self.orders[oid] = body
            return httpx.Response(200, json={"id": oid, **body})
        m = re.search(r"/payments/(\w+)$", path)
        if m and request.method == "GET":
            p = self.payments.get(m.group(1))
            return httpx.Response(200, json=p) if p else httpx.Response(404, json={})
        return httpx.Response(404, json={})


@pytest.fixture()
def env(tmp_path):
    from app.ai import client as ai_client
    from app.core import errors
    from app.core.config import Settings, reset_settings
    from app.db import init_engine
    from app.payments import razorpay
    from app.services import jobs
    from app.storage import store

    s = Settings(app_env="test", database_url="sqlite://", supabase_jwt_secret=JWT_SECRET, ai_api_key="test-key", razorpay_key_id="rzp_test_id", razorpay_key_secret=KEY_SECRET, razorpay_webhook_secret=WEBHOOK_SECRET,
                 storage_backend="local", local_storage_dir=str(tmp_path / "files"), storage_secret="s3cret", allowed_origins=["http://localhost:3000"], rate_limit_per_minute=100000, ai_rate_limit_per_minute=1000)
    reset_settings(s)
    init_engine("sqlite://")
    store.reset_storage()
    errors.limiter.reset()
    jobs.INLINE = True
    ai, rz = FakeAI(), FakeRazorpay()
    ai_client.set_transport(httpx.MockTransport(ai.handler))
    razorpay.set_transport(httpx.MockTransport(rz.handler))
    import main

    with TestClient(main.app) as client:
        yield type("Env", (), {"client": client, "ai": ai, "rz": rz, "settings": s})()
    ai_client.set_transport(None)
    razorpay.set_transport(None)


class Person:
    def __init__(self, client: TestClient, name: str = "A") -> None:
        self.client = client
        self.id = str(uuid.uuid4())
        self.email = f"{name.lower()}-{self.id[:6]}@example.com"
        self.h = token_for(self.id, self.email, name)

    def get(self, url, **kw):  # noqa: ANN001, ANN003
        return self.client.get(url, headers=self.h, **kw)

    def post(self, url, **kw):  # noqa: ANN001, ANN003
        return self.client.post(url, headers=self.h, **kw)

    def put(self, url, **kw):  # noqa: ANN001, ANN003
        return self.client.put(url, headers=self.h, **kw)

    def patch(self, url, **kw):  # noqa: ANN001, ANN003
        return self.client.patch(url, headers=self.h, **kw)

    def delete(self, url, **kw):  # noqa: ANN001, ANN003
        return self.client.request("DELETE", url, headers=self.h, **kw)

    def upload(self, data: bytes | None = None, name: str = "resume.pdf", ctype: str = "application/pdf"):  # noqa: ANN201
        return self.post("/api/resumes", files={"file": (name, data if data is not None else make_pdf(), ctype)})

    def upgrade(self, plan: str = "professional", credits: int = 20) -> None:
        """Grant entitlement directly in the database (setup only; payment flow is tested separately)."""
        from app.db import CreditWallet, PricingPlan, UserEntitlement, session_factory

        self.get("/api/me")
        with session_factory()() as db:
            db.get(UserEntitlement, self.id).tier = db.get(PricingPlan, plan).tier
            db.get(UserEntitlement, self.id).plan_id = plan
            db.get(CreditWallet, self.id).balance = credits
            db.commit()


@pytest.fixture()
def alice(env):  # noqa: ANN001
    return Person(env.client, "Alice")


@pytest.fixture()
def bob(env):  # noqa: ANN001
    return Person(env.client, "Bob")


def sign_webhook(body: bytes) -> str:
    return hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def sign_checkout(order_id: str, payment_id: str) -> str:
    return hmac.new(KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
