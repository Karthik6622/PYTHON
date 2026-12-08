"""Application settings. Everything comes from environment variables; nothing is hard-coded."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name) or default)
    except ValueError:
        return default


@dataclass
class Settings:
    app_env: str = "development"
    database_url: str = "sqlite:///./rk_resume_ai.db"
    supabase_url: str = ""
    supabase_secret_key: str = ""  # service-role / secret key: server only
    supabase_jwt_secret: str = ""  # only for projects that still sign with a shared HS256 secret
    # AI: model ids are roles, never hard-coded in code paths.
    ai_provider: str = "nvidia"
    ai_base_url: str = "https://integrate.api.nvidia.com/v1"
    ai_api_key: str = ""
    ai_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"  # default: analysis, matching, optimisation (vision capable)
    ai_model_fast: str = ""  # short writing tasks (Nemotron 3.5 Lightning 30B class); falls back to ai_model
    ai_model_premium: str = ""  # hardest rewriting (Nemotron 3 Ultra 550B class); falls back to ai_model
    ai_vision_model: str = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"  # scanned resumes, same model personal_partner uses
    ai_fallback_base_url: str = ""
    ai_fallback_api_key: str = ""
    ai_fallback_model: str = ""
    ai_timeout_seconds: float = 90.0
    ai_max_retries: int = 2
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    frontend_url: str = "http://localhost:3000"
    allowed_origins: list[str] = field(default_factory=list)
    max_upload_mb: int = 5
    max_pdf_pages: int = 12
    rate_limit_per_minute: int = 90
    ai_rate_limit_per_minute: int = 12
    signed_url_seconds: int = 300
    storage_backend: str = "supabase"  # "supabase" or "local" (development and tests only)
    local_storage_dir: str = "./.local_storage"
    storage_secret: str = ""  # signs local download links
    admin_emails: list[str] = field(default_factory=list)  # bootstrap only; real role lives in admin_roles

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


def load_settings() -> Settings:
    origins = [o.strip().rstrip("/") for o in _env("ALLOWED_ORIGINS").split(",") if o.strip()]
    frontend = _env("FRONTEND_URL", "http://localhost:3000").rstrip("/")
    if frontend and frontend not in origins:
        origins.append(frontend)
    s = Settings(
        app_env=_env("APP_ENV", "development"),
        database_url=_env("DATABASE_URL", "sqlite:///./rk_resume_ai.db"),
        supabase_url=_env("SUPABASE_URL").rstrip("/"),
        supabase_secret_key=_env("SUPABASE_SECRET_KEY"),
        supabase_jwt_secret=_env("SUPABASE_JWT_SECRET"),
        ai_provider=_env("AI_PROVIDER", "nvidia"),
        ai_base_url=_env("AI_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/"),
        ai_api_key=_env("AI_API_KEY") or _env("NVIDIA_API_KEY"),
        ai_model=_env("AI_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
        ai_model_fast=_env("AI_MODEL_FAST"),
        ai_model_premium=_env("AI_MODEL_PREMIUM"),
        ai_vision_model=_env("AI_VISION_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
        ai_fallback_base_url=_env("AI_FALLBACK_BASE_URL").rstrip("/"),
        ai_fallback_api_key=_env("AI_FALLBACK_API_KEY"),
        ai_fallback_model=_env("AI_FALLBACK_MODEL"),
        razorpay_key_id=_env("RAZORPAY_KEY_ID"),
        razorpay_key_secret=_env("RAZORPAY_KEY_SECRET"),
        razorpay_webhook_secret=_env("RAZORPAY_WEBHOOK_SECRET"),
        frontend_url=frontend,
        allowed_origins=origins,
        max_upload_mb=_int("MAX_UPLOAD_MB", 5),
        max_pdf_pages=_int("MAX_PDF_PAGES", 12),
        rate_limit_per_minute=_int("RATE_LIMIT_PER_MINUTE", 90),
        ai_rate_limit_per_minute=_int("AI_RATE_LIMIT_PER_MINUTE", 12),
        signed_url_seconds=_int("SIGNED_URL_SECONDS", 300),
        storage_backend=_env("STORAGE_BACKEND", "supabase" if _env("SUPABASE_URL") else "local"),
        local_storage_dir=_env("LOCAL_STORAGE_DIR", "./.local_storage"),
        storage_secret=_env("STORAGE_SECRET") or _env("SUPABASE_SECRET_KEY") or "dev-only-storage-secret",
        admin_emails=[e.strip().lower() for e in _env("ADMIN_EMAILS").split(",") if e.strip()],
    )
    if s.is_production and not s.ai_api_key:
        pass  # AI endpoints answer 503 with a clear message instead of crashing the app
    return s


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def reset_settings(new: Settings | None = None) -> Settings:
    """Used by tests to install a specific configuration."""
    global _settings
    _settings = new or load_settings()
    return _settings
