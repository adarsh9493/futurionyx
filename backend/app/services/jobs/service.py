"""Job persistence, matching orchestration and search wrappers."""
from __future__ import annotations

from typing import Any

from ...core.utils import NotFoundError, json_dumps, json_loads, new_id, utcnow
from ...db import get_db, log_activity
from ...schemas import JobCreateRequest
from ..evidence_service import get_skill_inventory
from ..profile_service import get_profile_data
from ..resume_service import get_active_content
from .matcher import match_resume_to_job
from .parser import parse_job_description
from .sources import assess_job_freshness, search_jobs as _search_jobs


def _serialize_job(row: dict[str, Any], latest_match: dict[str, Any] | None = None, include_description: bool = False) -> dict[str, Any]:
    freshness = assess_job_freshness(row)
    extracted = json_loads(row.get("extracted_json"), {}) or {}
    data: dict[str, Any] = {
        "id": row["id"],
        "employer": row["employer"],
        "title": row["title"],
        "location": row["location"],
        "employment_type": row["employment_type"],
        "source_type": row["source_type"],
        "source_name": row["source_name"],
        "source_url": row["source_url"],
        "retrieved_at": row["retrieved_at"],
        "posted_at": row["posted_at"],
        "valid_through": row["valid_through"],
        "status": freshness["status"],
        "status_label": freshness["label"],
        "status_note": freshness["note"],
        "freshness": freshness,
        "created_at": row["created_at"],
        "parsed": {
            "required_skills": [s["name"] for s in extracted.get("required_skills", [])],
            "preferred_skills": [s["name"] for s in extracted.get("preferred_skills", [])],
            "min_years_experience": extracted.get("min_years_experience"),
            "seniority_label": extracted.get("seniority_label"),
            "education_level": extracted.get("education_level"),
            "industry_hint": extracted.get("industry_hint"),
            "stats": extracted.get("stats", {}),
        },
    }
    if include_description:
        data["description"] = row["description"]
        data["parsed_detail"] = extracted
    if latest_match:
        report = json_loads(latest_match["report_json"], {}) or {}
        data["latest_match"] = {
            "id": latest_match["id"],
            "overall_score": latest_match["overall_score"],
            "label": latest_match["label"],
            "confidence": report.get("confidence"),
            "version_id": latest_match["version_id"],
            "resume_id": latest_match["resume_id"],
            "created_at": latest_match["created_at"],
            "top_missing": report.get("missing_required_skills", [])[:4],
            "top_dimensions": [{"key": d["key"], "label": d["label"], "percent": d["percent"]} for d in report.get("dimensions", [])[:3]],
        }
    return data


def _latest_match_row(user_id: str, job_id: str) -> dict[str, Any] | None:
    return get_db().query_one("SELECT * FROM job_matches WHERE user_id = ? AND job_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (user_id, job_id))


def _get_job_row(user_id: str, job_id: str) -> dict[str, Any]:
    row = get_db().query_one("SELECT * FROM jobs WHERE user_id = ? AND id = ?", (user_id, job_id))
    if not row:
        raise NotFoundError("Job listing not found.")
    return row


def create_job(user_id: str, payload: JobCreateRequest, auto_match: bool = True) -> dict[str, Any]:
    db = get_db()
    parsed = parse_job_description(payload.description, payload.title, payload.employer)
    now = utcnow()
    if payload.source_type == "research":
        retrieved = payload.retrieved_at or now
        status = payload.status or "active_at_retrieval"
        default_note = f"Returned by {payload.source_name or 'a job board'} when retrieved. Not independently verified — check the original site before applying."
    else:
        retrieved = payload.retrieved_at or now
        status = payload.status or "unverified"
        default_note = "Pasted manually — Futurionyx has not verified that this role is still open."
    status_note = (payload.status_note or "").strip() or default_note
    job_id = new_id("job")
    db.execute(
        "INSERT INTO jobs (id, user_id, employer, title, location, employment_type, description, source_type, source_name, source_url, retrieved_at, posted_at, valid_through, status, status_note, extracted_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            job_id, user_id, payload.employer.strip()[:160], payload.title.strip()[:160], (payload.location or "").strip()[:160],
            (payload.employment_type or "").strip()[:80], payload.description, payload.source_type,
            (payload.source_name or "").strip()[:80] or None, (payload.source_url or "").strip()[:1000] or None,
            retrieved, payload.posted_at or None, payload.valid_through or None, status, status_note[:500],
            json_dumps(parsed), now,
        ),
    )
    log_activity(user_id, "job_added", f"Job added: {payload.title} at {payload.employer}", f"Source: {payload.source_name or 'manual paste'} · {parsed['stats']['required_skill_count']} required skill(s) detected.", "job", job_id)
    match_created = False
    if auto_match:
        try:
            run_match(user_id, job_id)
            match_created = True
        except NotFoundError:
            match_created = False  # no resume yet
    detail = get_job_detail(user_id, job_id)
    detail["match_created"] = match_created
    return detail


def list_jobs(user_id: str) -> list[dict[str, Any]]:
    db = get_db()
    rows = db.query("SELECT * FROM jobs WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    return [_serialize_job(r, _latest_match_row(user_id, r["id"])) for r in rows]


def get_job_detail(user_id: str, job_id: str) -> dict[str, Any]:
    row = _get_job_row(user_id, job_id)
    db = get_db()
    latest = _latest_match_row(user_id, job_id)
    data = _serialize_job(row, latest, include_description=True)
    if latest:
        data["latest_match"]["report"] = json_loads(latest["report_json"], {}) or {}
        data["latest_match"]["resume_quality"] = json_loads(latest["report_json"], {}).get("resume_quality")
        history = db.query("SELECT id, overall_score, label, resume_id, version_id, created_at FROM job_matches WHERE user_id = ? AND job_id = ? ORDER BY created_at DESC LIMIT 10", (user_id, job_id))
        data["match_history"] = history
    return data


def delete_job(user_id: str, job_id: str) -> dict[str, Any]:
    row = _get_job_row(user_id, job_id)
    db = get_db()
    db.execute("DELETE FROM job_matches WHERE user_id = ? AND job_id = ?", (user_id, job_id))
    db.execute("DELETE FROM jobs WHERE user_id = ? AND id = ?", (user_id, job_id))
    log_activity(user_id, "job_deleted", f"Job removed: {row['title']} at {row['employer']}", None, "job", job_id)
    return {"deleted": True, "job_id": job_id}


def run_match(user_id: str, job_id: str, resume_id: str | None = None, version_id: str | None = None) -> dict[str, Any]:
    db = get_db()
    row = _get_job_row(user_id, job_id)
    parsed = json_loads(row["extracted_json"], {}) or {}
    resolved = get_active_content(user_id, resume_id, version_id)
    inventory = get_skill_inventory(user_id)
    profile = get_profile_data(user_id)
    report = match_resume_to_job(resolved["content"], {**row, "parsed": parsed}, parsed, inventory=inventory, profile=profile)
    # attach resume quality separately so the UI can show two distinct scores
    quality = resolved.get("quality") or {}
    report["resume_quality"] = {
        "score": quality.get("score"),
        "grade": quality.get("grade"),
        "grade_label": quality.get("grade_label"),
        "verdict": quality.get("verdict"),
        "disclaimer": quality.get("disclaimer"),
    }
    report["resume"] = {"resume_id": resolved["resume_id"], "version_id": resolved["version_id"], "version_number": resolved["version_number"], "resume_title": resolved["resume_title"]}
    report["job"] = {"id": row["id"], "employer": row["employer"], "title": row["title"]}
    match_id = new_id("mat")
    now = utcnow()
    db.execute(
        "INSERT INTO job_matches (id, user_id, job_id, resume_id, version_id, overall_score, label, report_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (match_id, user_id, job_id, resolved["resume_id"], resolved["version_id"], report["overall_score"], report["label"], json_dumps(report), now),
    )
    log_activity(
        user_id, "job_matched", f"Match analysed: {row['title']} at {row['employer']}",
        f"Compatibility {report['overall_score']}/100 ({report['label']}) · resume quality {quality.get('score', 'n/a')} · {len(report['missing_qualifications'])} qualification gap(s).",
        "job", job_id,
    )
    return {"id": match_id, "job_id": job_id, "resume_id": resolved["resume_id"], "version_id": resolved["version_id"], "overall_score": report["overall_score"], "label": report["label"], "report": report, "created_at": now}


def search_jobs(source: str, query: str, location: str | None = None, limit: int = 8) -> dict[str, Any]:
    result = _search_jobs(source, query, location, limit)
    for item in result["results"]:
        item["freshness"] = assess_job_freshness(item)
    return result
