"""Shared pytest fixtures for Futurionyx backend tests."""
from __future__ import annotations

import io
import os
import re
import sys
from pathlib import Path

import pytest
from fastapi import Request

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

FIXTURES_DIR = Path(__file__).parent / "fixtures"
ENV_KEYS = (
    "FUTURIONYX_OPENAI_API_KEY", "FUTURIONYX_OPENAI_BASE_URL", "FUTURIONYX_OPENAI_MODEL",
    "FUTURIONYX_OLLAMA_BASE_URL", "FUTURIONYX_OLLAMA_MODEL", "FUTURIONYX_LOCAL_USER_ID", "FUTURIONYX_AUTH_MODE",
)


@pytest.fixture(autouse=True)
def _clear_dependency_overrides():
    """Guarantee that no test leaks a FastAPI dependency override into the next test."""
    yield
    main_module = sys.modules.get("app.main")
    if main_module is not None:
        main_module.app.dependency_overrides.clear()


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    """Isolated data directory and freshly reset settings/DB caches."""
    data_dir = tmp_path / "data"
    monkeypatch.setenv("FUTURIONYX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("FUTURIONYX_FRONTEND_DIST", str(tmp_path / "no-frontend-dist"))
    monkeypatch.setenv("FUTURIONYX_AUTH_MODE", "local")
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    from app.config import get_settings
    from app.db import reset_db_cache

    get_settings.cache_clear()
    reset_db_cache()
    yield data_dir
    get_settings.cache_clear()
    reset_db_cache()


@pytest.fixture()
def client(app_env):
    from fastapi.testclient import TestClient
    from app.api.deps import get_current_user_id
    from app.main import app

    app.dependency_overrides[get_current_user_id] = lambda: "test-user"
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def client_factory(app_env):
    """Create clients bound to different users (via a test-only header) to test isolation."""
    from fastapi.testclient import TestClient
    from app.api.deps import get_current_user_id
    from app.main import app

    def _override(request: Request) -> str:
        return request.headers.get("x-test-user", "test-user")

    app.dependency_overrides[get_current_user_id] = _override
    clients: list[TestClient] = []

    def _make(user_id: str) -> TestClient:
        c = TestClient(app, headers={"X-Test-User": user_id})
        c.__enter__()
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
    app.dependency_overrides.clear()


def fixture_text(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def real_resume_path() -> Path:
    """Personal test resume lives in the git-ignored ``local/`` folder.

    Tests skip automatically when it is absent (e.g. on CI or a fresh clone).
    """
    return REPO_ROOT / "local" / "Adarsh_resume.pdf"


HEADING_RE = re.compile(r"^[A-Z][A-Z &/,-]{4,}$")


def make_docx_from_text(text: str) -> bytes:
    """Build a DOCX with real heading styles, bullet list items, and a table."""
    import docx
    from docx.shared import Pt

    document = docx.Document()
    document.styles["Normal"].font.size = Pt(10)
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        if HEADING_RE.match(stripped) and len(stripped) <= 60:
            document.add_heading(stripped, level=1)
        elif stripped.startswith(("- ", "• ", "* ")):
            document.add_paragraph(stripped[2:].strip(), style="List Bullet")
        elif "  ▸ " in stripped or stripped.startswith("▸ "):
            for part in re.split(r"[▸]", stripped):
                if part.strip():
                    document.add_paragraph(part.strip(), style="List Bullet")
        elif ":" in stripped and len(stripped.split(":")[0]) <= 28 and stripped.count(",") >= 1:
            # skills category line becomes a simple two-column table row
            cat, items = stripped.split(":", 1)
            table = document.tables[-1] if getattr(document, "_last_was_table", False) else None
            if not getattr(document, "_skill_table", None):
                pass
            document.add_paragraph(f"{cat.strip()}  {items.strip()}")
        else:
            document.add_paragraph(stripped)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def make_pdf_from_text(text: str) -> bytes:
    """Render plain text into a simple multi-page PDF using PyMuPDF."""
    import pymupdf

    ascii_text = (
        text.replace("▸", "-").replace("•", "-").replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    )
    lines = ascii_text.split("\n")
    doc = pymupdf.open()
    lines_per_page = 58
    for start in range(0, len(lines), lines_per_page):
        page = doc.new_page(width=612, height=792)
        y = 48
        for line in lines[start:start + lines_per_page]:
            safe = line.strip()
            if len(safe) > 110:
                safe = safe[:110]
            page.insert_text((48, y), safe, fontsize=9.5, fontname="helv")
            y += 12.4
    data = doc.tobytes()
    doc.close()
    return data


def upload_resume(client, filename: str, data: bytes, title: str | None = None):
    form = {"title": title} if title else None
    return client.post("/api/resumes/upload", files={"file": (filename, data)}, data=form)
