"""Requirement documents: complete reading, chunking without losing text, merging repeated requirements, and the design input."""

from __future__ import annotations

import io

import pytest

from ats.requirements_docs import Requirement, RequirementService, RequirementStore, chunks, extract_text, merge_requirements


def test_long_text_is_cut_into_overlapping_chunks_that_cover_everything():
    text = "\n\n".join(f"REQ line {i}: the user must be able to do thing {i}." for i in range(600))
    parts = chunks(text, size=3000, overlap=300)
    assert len(parts) > 5 and all(len(p) <= 3000 for p in parts)
    joined = "\n".join(parts)
    assert all(f"thing {i}." in joined for i in range(600))  # nothing is lost between chunks


def test_word_documents_keep_tables_next_to_their_text():
    docx = pytest.importorskip("docx")
    doc = docx.Document()
    doc.add_heading("Login", level=1)
    doc.add_paragraph("The user shall sign in with email and password.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Field", "Rule"
    table.cell(1, 0).text, table.cell(1, 1).text = "Email", "Mandatory, valid format"
    doc.add_paragraph("After three wrong attempts the account is locked.")
    out = io.BytesIO()
    doc.save(out)
    text = extract_text("spec.docx", out.getvalue(), use_vision=False)
    assert text.index("sign in with email") < text.index("Email | Mandatory, valid format") < text.index("account is locked")
    assert text.startswith("## Login")


def test_repeated_requirements_are_merged_and_numbered():
    found = [
        Requirement(title="Sign in with email", description="User signs in", screen="Login", acceptance_criteria=["valid email accepted"]),
        Requirement(title="Sign in with email", description="User signs in with email and password", screen="Login", acceptance_criteria=["wrong password rejected"]),
        Requirement(title="Reset password", screen="Login"),
    ]
    merged = merge_requirements(found)
    assert [r.req_id for r in merged] == ["REQ-001", "REQ-002"]
    assert merged[0].acceptance_criteria == ["valid email accepted", "wrong password rejected"]
    assert merged[0].description == "User signs in with email and password"


def test_the_catalogue_is_the_primary_design_input(tmp_path):
    store = RequirementStore(tmp_path)
    service = RequirementService(store=store)
    store.add("p1", "spec.txt", "The user shall sign in.")
    store.set_requirements("p1", [Requirement(req_id="REQ-001", title="Sign in", description="The user shall sign in", screen="Login", priority="High",
                                              acceptance_criteria=["Valid credentials open the dashboard"])])  # fmt: skip
    context = service.context("p1")
    assert context.startswith("REQUIREMENTS DOCUMENT") and "REQ-001 [functional, High] (Login) Sign in" in context and "Valid credentials" in context
    store.remove("p1", "spec.txt")
    assert store.documents("p1") == [] and service.context("p1") == ""
