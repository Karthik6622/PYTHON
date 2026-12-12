"""Pictures are not created in chat. This module only recognises a request for one so the assistant can decline kindly."""

from __future__ import annotations

import re

NO_IMAGE_REPLY = (
    "I'm sorry, I can't create pictures. 💛 But I can talk with you for as long as you like, "
    "so tell me what you have in mind and we can explore it together in words."
)

_VERBS = r"(?:generate|create|make|draw|paint|design|render|produce|sketch|illustrate|imagine|show\s+me)"
_NOUNS = (
    r"(?:image|images|picture|pictures|photo|photos|photograph|illustration|artwork|drawing|painting|logo|"
    r"wallpaper|poster|portrait|avatar|icon|sketch|render)"
)
_IMAGE_REQUEST = re.compile(rf"\b{_VERBS}\b[^.?!\n]{{0,60}}?\b{_NOUNS}\b", re.IGNORECASE)
_DRAW_REQUEST = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+)?draw\b", re.IGNORECASE)
_QUESTION_START = re.compile(r"^\s*(?:how|what|why|where|when|which|who)\b", re.IGNORECASE)


def wants_image(text: str) -> bool:
    """True when the message asks the assistant to create a picture (not a question about pictures)."""
    if not text or _QUESTION_START.match(text):
        return False
    return bool(_IMAGE_REQUEST.search(text) or _DRAW_REQUEST.match(text))