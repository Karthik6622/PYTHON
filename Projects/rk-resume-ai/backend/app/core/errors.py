"""Structured API errors, secure headers, and a small rate limiter."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

LOG = logging.getLogger("rk.api")


class ApiError(Exception):
    """An error whose message is safe to show to the user."""

    def __init__(self, status: int, code: str, message: str, extra: dict | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra or {}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError):  # noqa: ANN202
        return JSONResponse({"error": {"code": exc.code, "message": exc.message, **exc.extra}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, exc: RequestValidationError):  # noqa: ANN202
        fields = [".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()][:6]
        return JSONResponse({"error": {"code": "invalid_request", "message": "Some fields are missing or invalid.", "fields": fields}}, status_code=422)

    @app.exception_handler(Exception)
    async def _any(request: Request, exc: Exception):  # noqa: ANN202
        LOG.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)  # no body, tokens or stack to the user
        return JSONResponse({"error": {"code": "server_error", "message": "Something went wrong on our side. Please try again."}}, status_code=500)


class SecureHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # noqa: ANN001, ANN201
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        resp.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return resp


class RateLimiter:
    """Sliding window per key. In-memory per instance: fine for a single Render service, replace with Redis when scaling out."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self) -> None:
        self.hits.clear()


limiter = RateLimiter()


class RateLimit(BaseHTTPMiddleware):
    def __init__(self, app, per_minute: int) -> None:  # noqa: ANN001
        super().__init__(app)
        self.per_minute = per_minute

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001, ANN201
        ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
        if not limiter.check("ip:" + ip, self.per_minute):
            return JSONResponse({"error": {"code": "rate_limited", "message": "Too many requests. Please slow down and try again shortly."}}, status_code=429, headers={"Retry-After": "30"})
        return await call_next(request)


def ai_rate_limit(user_id: str, limit: int) -> None:
    if not limiter.check("ai:" + user_id, limit):
        raise ApiError(429, "rate_limited", "You are sending AI requests too quickly. Please wait a moment.")
