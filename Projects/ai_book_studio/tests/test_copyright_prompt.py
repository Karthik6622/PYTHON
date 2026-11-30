"""A copyright-looking prompt is blocked until the user confirms it in the popup."""

from __future__ import annotations

import pytest

from models.book_models import BookInput
from services.book_pipeline import _CopyrightAcknowledgedLLM
from utils.retry_utils import ContentPolicyError
from utils.validation_utils import is_copyright_request, screen_request

PROMPT = "Write an extended version of the Harry Potter novel with new chapters about the later years."


def test_copyright_prompt_is_detected_and_blocked_until_acknowledged() -> None:
    book_input = BookInput(book_idea=PROMPT, author_name="Sam")
    assert is_copyright_request(book_input)
    with pytest.raises(ContentPolicyError):
        screen_request(book_input)
    screen_request(book_input.model_copy(update={"copyright_acknowledged": True}))


def test_original_prompt_is_not_flagged() -> None:
    assert not is_copyright_request(BookInput(book_idea="A lighthouse keeper protects a village from a storm.", author_name="Sam"))


def test_acknowledged_requests_tell_the_model_the_user_confirmed() -> None:
    seen: list[str] = []

    class Inner:
        def generate_text(self, prompt, preset, max_tokens=None):
            seen.append(prompt)
            return "ok"

    assert _CopyrightAcknowledgedLLM(Inner()).generate_text("Plan the book", "plan") == "ok"
    assert "confirmed" in seen[0] and seen[0].endswith("Plan the book")
