"""OpenAI-compatible chat client (NVIDIA NIM by default) with timeouts, retries, optional fallback provider,
JSON validation against pydantic schemas, token and cost tracking, and prompt versioning.

Model ids are looked up by role from configuration; nothing here names a model.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db import AIGeneration

LOG = logging.getLogger("rk.ai")
T = TypeVar("T", bound=BaseModel)
_transport: httpx.BaseTransport | None = None  # tests install an httpx.MockTransport here


def set_transport(t: httpx.BaseTransport | None) -> None:
    global _transport
    _transport = t


def model_for(role: str) -> str:
    s = get_settings()
    return {"fast": s.ai_model_fast, "premium": s.ai_model_premium}.get(role, "") or s.ai_model


def extract_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
    raise ValueError("The model did not return valid JSON.")


def _cost(prompt_tokens: int, completion_tokens: int) -> float:
    try:
        pp, cp = float(os.environ.get("AI_COST_PER_1K_PROMPT", "0")), float(os.environ.get("AI_COST_PER_1K_COMPLETION", "0"))
    except ValueError:
        return 0.0
    return round(prompt_tokens / 1000 * pp + completion_tokens / 1000 * cp, 6)


class AIUnavailable(ApiError):
    def __init__(self, message: str = "The AI service is not available right now. Please try again in a moment.") -> None:
        super().__init__(503, "ai_unavailable", message)


def _post(base: str, key: str, model: str, messages: list[dict], max_tokens: int, timeout: float, thinking_off: bool = True) -> dict:
    body: dict = {"model": model, "messages": messages, "temperature": 0.2, "top_p": 0.9, "max_tokens": max_tokens, "stream": False}
    if thinking_off:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    with httpx.Client(transport=_transport, timeout=timeout) as c:
        r = c.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json=body)
        if r.status_code == 400 and thinking_off:  # some endpoints reject the template option
            body.pop("chat_template_kwargs", None)
            r = c.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json=body)
        r.raise_for_status()
        return r.json()


def chat_json(
    db: Session | None,
    *,
    operation: str,
    prompt_version: str,
    system: str,
    user: str,
    schema: type[T],
    role: str = "default",
    user_id: str | None = None,
    max_tokens: int = 3500,
) -> T:
    """Call the model and return a validated pydantic object. Retries on timeouts, 5xx and invalid JSON."""
    s = get_settings()
    providers = []
    if s.ai_api_key:
        providers.append((s.ai_base_url, s.ai_api_key, model_for(role)))
    if s.ai_fallback_base_url and s.ai_fallback_api_key and s.ai_fallback_model:
        providers.append((s.ai_fallback_base_url, s.ai_fallback_api_key, s.ai_fallback_model))
    if not providers:
        raise AIUnavailable("The AI service is not configured on the server yet.")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    last = "unknown"
    for base, key, model in providers:
        for attempt in range(s.ai_max_retries + 1):
            t0 = time.monotonic()
            try:
                data = _post(base, key, model, messages, max_tokens, s.ai_timeout_seconds)
                content = data["choices"][0]["message"]["content"] or ""
                obj = schema.model_validate(extract_json(content))
                usage = data.get("usage") or {}
                pt, ct = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
                _log(db, user_id, operation, model, prompt_version, "ok", pt, ct, int((time.monotonic() - t0) * 1000), "")
                return obj
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last = "timeout"
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                last = f"http {code}"
                if code in (401, 403):
                    break  # bad key: retrying will not help
                if code < 500 and code != 429:
                    break
            except (ValueError, ValidationError, KeyError, IndexError) as exc:
                last = "invalid output"
                messages = messages[:2] + [{"role": "user", "content": "Your last reply was not valid JSON for the required schema. Reply again with ONLY the JSON object."}]
            time.sleep(min(0.4 * (attempt + 1), 1.5) if not os.environ.get("PYTEST_CURRENT_TEST") else 0)
        _log(db, user_id, operation, model, prompt_version, "failed", 0, 0, 0, last)
    raise AIUnavailable()


def chat_vision_text(db: Session | None, image_b64: str, user_id: str | None) -> str:
    """Read a scanned resume page with the vision model (same model personal_partner uses for images)."""
    s = get_settings()
    if not s.ai_api_key:
        raise AIUnavailable("Scanned resumes need the AI service, which is not configured yet.")
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": "Transcribe every piece of text in this resume page exactly, in reading order. Reply with the text only."},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
    ]}]
    t0 = time.monotonic()
    try:
        data = _post(s.ai_base_url, s.ai_api_key, s.ai_vision_model, msgs, 3000, s.ai_timeout_seconds)
        usage = data.get("usage") or {}
        _log(db, user_id, "ocr", s.ai_vision_model, "v1", "ok", int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), int((time.monotonic() - t0) * 1000), "")
        return re.sub(r"<think>.*?</think>", "", data["choices"][0]["message"]["content"] or "", flags=re.S).strip()
    except Exception as exc:  # noqa: BLE001
        _log(db, user_id, "ocr", s.ai_vision_model, "v1", "failed", 0, 0, 0, type(exc).__name__)
        raise AIUnavailable("That scanned resume could not be read right now. Please try again.") from exc


def _log(db: Session | None, user_id: str | None, op: str, model: str, pv: str, status: str, pt: int, ct: int, ms: int, err: str) -> None:
    if db is None:
        return
    try:
        db.add(AIGeneration(user_id=user_id, operation=op, model=model, prompt_version=pv, status=status, prompt_tokens=pt, completion_tokens=ct, cost_usd=_cost(pt, ct), latency_ms=ms, error=err[:300]))
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
