"""RK Resume AI backend entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import billing_routes, core_routes, feature_routes
from app.core.config import get_settings
from app.core.errors import RateLimit, SecureHeaders, install_error_handlers
from app.db import AdminRole, Profile, create_all, get_engine, session_factory
from app.services import credits, jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def bootstrap() -> None:
    """Seed plans. In development/SQLite also create tables; production schema comes from supabase/migrations."""
    s = get_settings()
    if get_engine().dialect.name == "sqlite":
        create_all()
    with session_factory()() as db:
        credits.seed_plans(db)


@asynccontextmanager
async def lifespan(_: FastAPI):  # noqa: ANN201
    bootstrap()
    jobs.start_worker()
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="RK Resume AI API", version="1.0.0", lifespan=lifespan, docs_url=None if s.is_production else "/docs", redoc_url=None, openapi_url=None if s.is_production else "/openapi.json")
    app.add_middleware(SecureHeaders)
    app.add_middleware(RateLimit, per_minute=s.rate_limit_per_minute)
    app.add_middleware(CORSMiddleware, allow_origins=s.allowed_origins, allow_credentials=False, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"], max_age=600)
    install_error_handlers(app)
    for r in (core_routes.router, feature_routes.router, billing_routes.router):
        app.include_router(r)
    return app


app = create_app()
