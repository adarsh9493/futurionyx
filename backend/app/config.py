"""Runtime configuration for Futurionyx.

All values can be overridden with environment variables so the same code can
run locally (single-user) or be deployed behind a real authentication layer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# Repository root: <root>/backend/app/config.py -> parents[2] == <root>
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_name: str = "Futurionyx"
    app_version: str = "0.1.0"
    data_dir: Path = REPO_ROOT / "data"
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_text_chars: int = 400_000
    local_user_id: str = "local-user"
    local_user_name: str = "Local Professional"
    # "local" -> single local user. Replace the auth dependency for multi-user.
    auth_mode: str = "local"
    ai_timeout_seconds: float = 60.0
    job_source_timeout_seconds: float = 15.0
    # Optional environment overrides for AI credentials (kept out of the DB).
    env_openai_api_key: str | None = None
    env_openai_base_url: str | None = None
    env_openai_model: str | None = None
    env_ollama_base_url: str | None = None
    env_ollama_model: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "futurionyx.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    data_dir = _env("FUTURIONYX_DATA_DIR")
    dist_dir = _env("FUTURIONYX_FRONTEND_DIST")
    return Settings(
        data_dir=Path(data_dir).resolve() if data_dir else (REPO_ROOT / "data"),
        frontend_dist=Path(dist_dir).resolve() if dist_dir else (REPO_ROOT / "frontend" / "dist"),
        max_upload_bytes=int(_env("FUTURIONYX_MAX_UPLOAD_MB", "10")) * 1024 * 1024,
        local_user_id=_env("FUTURIONYX_LOCAL_USER_ID", "local-user") or "local-user",
        local_user_name=_env("FUTURIONYX_LOCAL_USER_NAME", "Local Professional") or "Local Professional",
        auth_mode=_env("FUTURIONYX_AUTH_MODE", "local") or "local",
        ai_timeout_seconds=float(_env("FUTURIONYX_AI_TIMEOUT_SECONDS", "60") or "60"),
        job_source_timeout_seconds=float(_env("FUTURIONYX_JOB_SOURCE_TIMEOUT_SECONDS", "15") or "15"),
        env_openai_api_key=_env("FUTURIONYX_OPENAI_API_KEY"),
        env_openai_base_url=_env("FUTURIONYX_OPENAI_BASE_URL"),
        env_openai_model=_env("FUTURIONYX_OPENAI_MODEL"),
        env_ollama_base_url=_env("FUTURIONYX_OLLAMA_BASE_URL"),
        env_ollama_model=_env("FUTURIONYX_OLLAMA_MODEL"),
    )
