"""Authentication seam.

The local MVP resolves every request to a single local user. To move to real
multi-user deployment, replace ``get_current_user_id`` with a session/JWT
dependency that returns the authenticated user's id — all services already
scope data by ``user_id``. Setting FUTURIONYX_AUTH_MODE=header enables a
development-only mode where ``X-User-Id`` selects the tenant (useful for
isolation tests; never expose this mode publicly without real auth).
"""
from __future__ import annotations

import re

from fastapi import Request

from ..config import get_settings
from ..core.utils import AppError, ValidationError
from ..db import ensure_user

_SAFE_USER_ID = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")


def resolve_user_id(request: Request) -> str:
    settings = get_settings()
    if settings.auth_mode == "header":
        user_id = (request.headers.get("X-User-Id") or settings.local_user_id).strip()
    elif settings.auth_mode == "local":
        user_id = settings.local_user_id
    else:
        raise AppError("Authentication mode is not configured correctly.", 500, "auth_misconfigured")
    if not _SAFE_USER_ID.match(user_id):
        raise ValidationError("Invalid user identifier.")
    if user_id == settings.local_user_id:
        ensure_user(user_id, display_name=settings.local_user_name)
    else:
        ensure_user(user_id)
    return user_id


def get_current_user_id(request: Request) -> str:
    """FastAPI dependency returning the current user's id."""
    return resolve_user_id(request)
