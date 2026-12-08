"""Supabase JWT verification and the authorization dependencies used by every private endpoint.

The caller's identity comes ONLY from the verified token. A user id sent in a body, query or header is never trusted.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx
import jwt
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db import AdminRole, CreditWallet, Profile, UserEntitlement, get_db

LOG = logging.getLogger("rk.auth")
_JWKS: dict = {"keys": [], "at": 0.0}


@dataclass
class CurrentUser:
    id: str
    email: str
    name: str
    profile: Profile


def _jwks_key(token: str):
    s = get_settings()
    if not s.supabase_url:
        raise ApiError(503, "auth_not_configured", "Authentication is not configured on the server.")
    if time.time() - _JWKS["at"] > 600 or not _JWKS["keys"]:
        try:
            r = httpx.get(f"{s.supabase_url}/auth/v1/.well-known/jwks.json", timeout=8)
            r.raise_for_status()
            _JWKS.update(keys=r.json().get("keys", []), at=time.time())
        except Exception as exc:  # noqa: BLE001
            LOG.warning("JWKS fetch failed: %s", type(exc).__name__)
            raise ApiError(503, "auth_unavailable", "Sign-in verification is temporarily unavailable.") from exc
    kid = jwt.get_unverified_header(token).get("kid")
    for jwk in _JWKS["keys"]:
        if jwk.get("kid") == kid:
            return jwt.PyJWK(jwk).key
    _JWKS["at"] = 0.0
    raise ApiError(401, "invalid_token", "Your session is not valid. Please sign in again.")


def decode_token(token: str) -> dict:
    s = get_settings()
    try:
        alg = jwt.get_unverified_header(token).get("alg", "")
        if alg == "HS256":
            if not s.supabase_jwt_secret:
                raise ApiError(401, "invalid_token", "Your session is not valid. Please sign in again.")
            key = s.supabase_jwt_secret
            algorithms = ["HS256"]
        elif alg in ("ES256", "RS256"):
            key, algorithms = _jwks_key(token), [alg]
        else:
            raise ApiError(401, "invalid_token", "Your session is not valid. Please sign in again.")
        return jwt.decode(token, key, algorithms=algorithms, audience="authenticated", options={"require": ["exp", "sub"]})
    except ApiError:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "session_expired", "Your session has expired. Please sign in again.") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(401, "invalid_token", "Your session is not valid. Please sign in again.") from exc


def ensure_account(db: Session, claims: dict) -> Profile:
    """First request after sign-up creates the profile, wallet and entitlement rows (idempotent)."""
    uid_ = claims["sub"]
    profile = db.get(Profile, uid_)
    if profile is None:
        meta = claims.get("user_metadata") or {}
        profile = Profile(id=uid_, email=str(claims.get("email", ""))[:320], full_name=str(meta.get("full_name") or meta.get("name") or "")[:120])
        db.add(profile)
        db.flush()  # the profile must exist before rows that reference it
        db.add(CreditWallet(user_id=uid_, balance=0, free_ats_remaining=2))
        db.add(UserEntitlement(user_id=uid_, tier=0, plan_id="free"))
        db.commit()
    return profile


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "not_authenticated", "Please sign in to continue.")
    claims = decode_token(authorization[7:].strip())
    profile = ensure_account(db, claims)
    if profile.status != "active":
        raise ApiError(403, "account_disabled", "This account is not active.")
    return CurrentUser(id=profile.id, email=profile.email, name=profile.full_name, profile=profile)


def require_admin(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> CurrentUser:
    """Admin rights are read from the admin_roles table on the server. A token claim or request field can never grant them."""
    if db.get(AdminRole, user.id) is None:
        raise ApiError(403, "forbidden", "You do not have access to this area.")
    return user
