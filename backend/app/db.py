"""SQLite persistence layer.

Every user-owned row carries a ``user_id`` and every repository query filters on
it. The schema is ready for real multi-user authentication; in the local MVP a
single ``local-user`` is used.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import get_settings
from .core.utils import utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT,
    display_name TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_settings (
    user_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL DEFAULT 'builtin',
    model TEXT,
    base_url TEXT,
    api_key TEXT,
    external_ai_consent INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resumes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    is_master INTEGER NOT NULL DEFAULT 0,
    active_version_id TEXT,
    master_direction_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_resumes_user ON resumes(user_id);

CREATE TABLE IF NOT EXISTS resume_versions (
    id TEXT PRIMARY KEY,
    resume_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    label TEXT NOT NULL,
    source TEXT NOT NULL,
    original_filename TEXT,
    file_type TEXT,
    file_path TEXT,
    file_size INTEGER,
    checksum TEXT,
    raw_text TEXT NOT NULL,
    extracted_json TEXT NOT NULL,
    quality_json TEXT,
    base_version_id TEXT,
    generation_meta_json TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_versions_user_resume ON resume_versions(user_id, resume_id);

CREATE TABLE IF NOT EXISTS quality_reports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    resume_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    score REAL NOT NULL,
    grade TEXT NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quality_user ON quality_reports(user_id, resume_id);

CREATE TABLE IF NOT EXISTS evidence_items (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT,
    statement TEXT NOT NULL,
    detail TEXT,
    skills_json TEXT NOT NULL DEFAULT '[]',
    tools_json TEXT NOT NULL DEFAULT '[]',
    metrics_text TEXT,
    source_type TEXT NOT NULL,
    source_ref TEXT,
    source_excerpt TEXT,
    confidence REAL NOT NULL DEFAULT 0.8,
    verification_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_user ON evidence_items(user_id, category);
CREATE UNIQUE INDEX IF NOT EXISTS idx_evidence_source
    ON evidence_items(user_id, source_type, source_ref) WHERE source_ref IS NOT NULL;

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    employer TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT,
    employment_type TEXT,
    description TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_name TEXT,
    source_url TEXT,
    retrieved_at TEXT NOT NULL,
    posted_at TEXT,
    valid_through TEXT,
    status TEXT NOT NULL,
    status_note TEXT,
    extracted_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_user ON jobs(user_id, created_at);

CREATE TABLE IF NOT EXISTS job_matches (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    resume_id TEXT,
    version_id TEXT,
    overall_score REAL NOT NULL,
    label TEXT NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_matches_user_job ON job_matches(user_id, job_id);

CREATE TABLE IF NOT EXISTS gap_reports (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    industry_id TEXT NOT NULL,
    role_title TEXT,
    readiness_score REAL NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gap_user ON gap_reports(user_id, created_at);

CREATE TABLE IF NOT EXISTS roadmaps (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    industry_id TEXT NOT NULL,
    role_title TEXT,
    title TEXT NOT NULL,
    gap_report_id TEXT,
    roadmap_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_roadmaps_user ON roadmaps(user_id, updated_at);

CREATE TABLE IF NOT EXISTS discovery_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    target_context TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    current_question_key TEXT,
    asked_keys_json TEXT NOT NULL DEFAULT '[]',
    generated_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discovery_sessions_user ON discovery_sessions(user_id, updated_at);

CREATE TABLE IF NOT EXISTS discovery_messages (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    question_key TEXT,
    meta_json TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discovery_messages_session ON discovery_messages(user_id, session_id);

CREATE TABLE IF NOT EXISTS discovery_proposals (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT,
    statement TEXT NOT NULL,
    detail TEXT,
    skills_json TEXT NOT NULL DEFAULT '[]',
    tools_json TEXT NOT NULL DEFAULT '[]',
    metrics_text TEXT,
    confidence REAL NOT NULL DEFAULT 0.7,
    status TEXT NOT NULL DEFAULT 'proposed',
    generated_by TEXT,
    evidence_item_id TEXT,
    created_at TEXT NOT NULL,
    reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_discovery_proposals_session ON discovery_proposals(user_id, session_id);

CREATE TABLE IF NOT EXISTS resume_change_sets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    resume_id TEXT NOT NULL,
    base_version_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_label TEXT NOT NULL,
    target_json TEXT NOT NULL,
    title TEXT NOT NULL,
    generated_by TEXT NOT NULL,
    keyword_gaps_json TEXT NOT NULL DEFAULT '[]',
    notes_json TEXT NOT NULL DEFAULT '[]',
    improvement_json TEXT,
    applied_version_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_change_sets_user ON resume_change_sets(user_id, created_at);

CREATE TABLE IF NOT EXISTS resume_changes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    change_set_id TEXT NOT NULL,
    order_index INTEGER NOT NULL,
    change_type TEXT NOT NULL,
    section TEXT NOT NULL,
    target_path TEXT NOT NULL,
    target_label TEXT,
    original_text TEXT NOT NULL,
    proposed_text TEXT NOT NULL,
    generated_text TEXT,
    rationale TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'proposed',
    review_category TEXT NOT NULL DEFAULT 'supported',
    edited INTEGER NOT NULL DEFAULT 0,
    review_note TEXT,
    grounding_json TEXT,
    generated_grounding_json TEXT,
    generated_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_changes_set ON resume_changes(user_id, change_set_id);

CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT,
    entity_type TEXT,
    entity_id TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activities_user ON activities(user_id, created_at);
"""


class Database:
    """Thin SQLite wrapper. One connection per operation keeps it thread-safe."""

    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            self._ensure_column(conn, "resumes", "master_direction_json", "TEXT")
            self._ensure_column(conn, "resume_change_sets", "improvement_json", "TEXT")
            self._ensure_column(conn, "resume_changes", "generated_text", "TEXT")
            self._ensure_column(conn, "resume_changes", "generated_grounding_json", "TEXT")
            self._ensure_column(conn, "resume_changes", "review_category", "TEXT DEFAULT 'supported'")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
        """Lightweight additive migration for databases created by earlier builds."""
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def execute(self, sql: str, params: tuple | list = ()) -> int:
        with self.connect() as conn:
            cur = conn.execute(sql, params)
            return cur.rowcount

    def executemany(self, sql: str, seq: list[tuple]) -> None:
        with self.connect() as conn:
            conn.executemany(sql, seq)

    def query(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None


_db: Database | None = None
_db_path: str | None = None


def get_db() -> Database:
    """Return the process-wide database for the configured data directory."""
    global _db, _db_path
    settings = get_settings()
    settings.ensure_dirs()
    if _db is None or _db_path != str(settings.db_path):
        _db = Database(settings.db_path)
        _db_path = str(settings.db_path)
    return _db


def reset_db_cache() -> None:
    global _db, _db_path
    _db = None
    _db_path = None


def ensure_user(user_id: str, display_name: str | None = None, email: str | None = None) -> None:
    db = get_db()
    if not db.query_one("SELECT id FROM users WHERE id = ?", (user_id,)):
        db.execute(
            "INSERT INTO users (id, email, display_name, created_at) VALUES (?, ?, ?, ?)",
            (user_id, email, display_name or user_id, utcnow()),
        )


def log_activity(
    user_id: str,
    kind: str,
    title: str,
    detail: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> None:
    from .core.utils import new_id

    get_db().execute(
        "INSERT INTO activities (id, user_id, kind, title, detail, entity_type, entity_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (new_id("act"), user_id, kind, title, detail, entity_type, entity_id, utcnow()),
    )
