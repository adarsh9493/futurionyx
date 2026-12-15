"""Futurionyx FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api.routes import router as api_router
from .branding import BRANDING
from .config import get_settings
from .core.utils import AppError
from .db import ensure_user, get_db

logger = logging.getLogger("futurionyx")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    get_db()  # initialise schema
    ensure_user(settings.local_user_id, display_name=settings.local_user_name)
    # Clean any stale temporary files from previous runs.
    for leftover in settings.tmp_dir.glob("*"):
        try:
            if leftover.is_file():
                leftover.unlink()
        except OSError:
            pass
    logger.info("Futurionyx %s started (data dir: %s, auth mode: %s)", __version__, settings.data_dir, settings.auth_mode)
    yield


app = FastAPI(
    title=BRANDING["name"],
    description=f"{BRANDING['category']} — {BRANDING['tagline']}",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173", "http://127.0.0.1:4173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code})


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query", "path"))
        msg = str(err.get("msg", "Invalid value"))
        msg = msg.replace("Value error, ", "")
        parts.append(f"{loc}: {msg}" if loc else msg)
    detail = "Validation failed — " + "; ".join(parts[:4]) if parts else "Validation failed."
    return JSONResponse(status_code=422, content={"detail": detail, "code": "validation_error"})


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(status_code=exc.status_code, content={"detail": detail, "code": "http_error"})


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the error type and path only — never request bodies, resumes or API keys.
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    logger.debug("Unhandled error detail", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred. Please try again — if it persists, check the server logs.", "code": "internal_error"})


app.include_router(api_router)


def _mount_frontend() -> None:
    settings = get_settings()
    dist = settings.frontend_dist
    index = dist / "index.html"
    if not index.is_file():
        @app.get("/", include_in_schema=False)
        def root_placeholder() -> dict:
            return {
                "name": BRANDING["name"],
                "tagline": BRANDING["tagline"],
                "message": "API is running. The frontend build was not found — run `npm install && npm run build` in frontend/, then restart, or use the Vite dev server.",
                "docs": "/docs",
            }
        return

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not found", "code": "not_found"})
        dist_resolved = dist.resolve()
        if full_path:
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist_resolved)
                if candidate.is_file():
                    return FileResponse(candidate)
            except ValueError:
                pass
        return FileResponse(index)


_mount_frontend()
