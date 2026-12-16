"""Dashboard aggregation + data export/deletion helpers."""
from __future__ import annotations

from typing import Any

from ..config import get_settings
from ..core.utils import NotFoundError, json_dumps, json_loads, utcnow
from ..db import get_db
from .evidence_service import get_skill_inventory, get_active_resume_version
from .industry.catalog import INDUSTRIES_BY_ID, get_industry, industry_name, target_profile
from .profile_service import get_profile
from .resume_service import get_active_content, list_resumes

USER_TABLES = [
    "profiles", "ai_settings", "resumes", "resume_versions", "quality_reports", "evidence_items", "jobs", "job_matches",
    "gap_reports", "roadmaps", "discovery_sessions", "discovery_messages", "discovery_proposals",
    "resume_change_sets", "resume_changes", "activities",
]


def _short(text: str, limit: int = 92) -> str:
    """Truncate at a word boundary so action titles never cut mid-word."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "…"


def _names(industry_ids: list[str]) -> list[dict[str, str]]:
    out = []
    for i in industry_ids or []:
        ind = get_industry(i)
        if ind:
            out.append({"id": ind["id"], "name": ind["name"]})
        elif i:
            out.append({"id": i, "name": i.replace("_", " ").title()})
    return out


def get_dashboard(user_id: str) -> dict[str, Any]:
    db = get_db()
    profile_bundle = get_profile(user_id)
    profile = profile_bundle["profile"]
    completeness = profile_bundle["completeness"]

    resumes = list_resumes(user_id)
    master = next((r for r in resumes if r["is_master"]), resumes[0] if resumes else None)
    active_version = None
    quality = None
    if master and master["active_version_id"]:
        active_version = db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (master["active_version_id"], user_id))
        if active_version:
            quality = json_loads(active_version.get("quality_json"), {}) or {}

    ev_counts = {r["verification_status"]: r["c"] for r in db.query("SELECT verification_status, COUNT(*) AS c FROM evidence_items WHERE user_id = ? GROUP BY verification_status", (user_id,))}
    pending_proposals = db.query_one("SELECT COUNT(*) AS c FROM discovery_proposals WHERE user_id = ? AND status = 'proposed'", (user_id,))["c"]
    sessions_count = db.query_one("SELECT COUNT(*) AS c FROM discovery_sessions WHERE user_id = ?", (user_id,))["c"]
    approved_proposals = db.query_one("SELECT COUNT(*) AS c FROM discovery_proposals WHERE user_id = ? AND status = 'approved'", (user_id,))["c"]

    # recent job matches
    match_rows = db.query("SELECT * FROM job_matches WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 12", (user_id,))
    recent_matches: list[dict[str, Any]] = []
    seen_jobs: set[str] = set()
    for m in match_rows:
        if m["job_id"] in seen_jobs:
            continue
        seen_jobs.add(m["job_id"])
        job = db.query_one("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (m["job_id"], user_id))
        if not job:
            continue
        report = json_loads(m["report_json"], {}) or {}
        recent_matches.append({
            "match_id": m["id"], "job_id": job["id"], "employer": job["employer"], "title": job["title"],
            "location": job["location"], "overall_score": m["overall_score"], "label": m["label"],
            "created_at": m["created_at"], "missing_required": report.get("missing_required_skills", [])[:3],
            "apply_url": job["source_url"],
        })
        if len(recent_matches) >= 3:
            break

    jobs_count = db.query_one("SELECT COUNT(*) AS c FROM jobs WHERE user_id = ?", (user_id,))["c"]

    # job compatibility overview across all saved jobs (latest match per job)
    all_match_rows = db.query("SELECT * FROM job_matches WHERE user_id = ? ORDER BY created_at DESC, rowid DESC", (user_id,))
    latest_by_job: dict[str, dict[str, Any]] = {}
    for row in all_match_rows:
        if row["job_id"] not in latest_by_job:
            latest_by_job[row["job_id"]] = row
    scored_matches = list(latest_by_job.values())
    match_overview: dict[str, Any] = {
        "has_matches": bool(scored_matches), "jobs_matched": len(scored_matches), "average_score": None, "best": None,
        "distribution": {"strong": 0, "good": 0, "moderate": 0, "low": 0}, "latest_at": None,
    }
    if scored_matches:
        scores = [float(r["overall_score"]) for r in scored_matches]
        distribution = {"strong": 0, "good": 0, "moderate": 0, "low": 0}
        for score in scores:
            band = "strong" if score >= 80 else "good" if score >= 65 else "moderate" if score >= 50 else "low"
            distribution[band] += 1
        best_row = max(scored_matches, key=lambda r: float(r["overall_score"]))
        best_job = db.query_one("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (best_row["job_id"], user_id))
        best_report = json_loads(best_row["report_json"], {}) or {}
        best = None
        if best_job:
            best = {
                "job_id": best_job["id"], "title": best_job["title"], "employer": best_job["employer"], "location": best_job["location"],
                "overall_score": best_row["overall_score"], "label": best_row["label"],
                "missing_required": best_report.get("missing_required_skills", [])[:3],
            }
        match_overview.update({
            "average_score": round(sum(scores) / len(scores), 1),
            "best": best,
            "distribution": distribution,
            "latest_at": scored_matches[0]["created_at"],
        })

    # skills needing improvement
    skills_needing_improvement: list[dict[str, Any]] = []
    latest_gap = db.query_one("SELECT * FROM gap_reports WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (user_id,))
    gap_report = json_loads(latest_gap["report_json"], {}) if latest_gap else None
    if gap_report:
        for e in (gap_report.get("missing_essential") or [])[:4]:
            skills_needing_improvement.append({"skill": e["skill"], "status": "essential gap", "why": e["explanation"], "target": gap_report["target"]["label"]})
        for e in (gap_report.get("transferable") or [])[:2]:
            if len(skills_needing_improvement) >= 5:
                break
            skills_needing_improvement.append({"skill": e["skill"], "status": "strengthen bridge", "why": e["explanation"], "target": gap_report["target"]["label"]})
    elif profile.get("target_industries"):
        inv = get_skill_inventory(user_id)
        have = {s["name"].lower() for s in inv["skills"]}
        ind_id = profile["target_industries"][0]
        role = (profile.get("target_job_titles") or [None])[0]
        tp = target_profile(ind_id, role) if role else target_profile(ind_id)
        if tp:
            for skill in tp["required_skills"]:
                if skill.lower() not in have:
                    skills_needing_improvement.append({"skill": skill, "status": "not yet evidenced", "why": f"Required for {tp['role_title'] or tp['industry']['name']} roles; not found in your profile, resume or evidence bank.", "target": tp["role_title"] or tp["industry"]["name"]})
            skills_needing_improvement = skills_needing_improvement[:4]

    # roadmap progress
    rm_row = db.query_one("SELECT * FROM roadmaps WHERE user_id = ? ORDER BY updated_at DESC, rowid DESC LIMIT 1", (user_id,))
    transition = None
    if rm_row:
        rm = json_loads(rm_row["roadmap_json"], {}) or {}
        items = [it for ph in rm.get("phases", []) for it in ph.get("items", [])]
        done = sum(1 for it in items if it.get("done"))
        current_phase = None
        for ph in rm.get("phases", []):
            if any(not it.get("done") for it in ph.get("items", [])):
                current_phase = {"phase": ph["phase"], "title": ph["title"], "days": ph["days"]}
                break
        transition = {
            "roadmap_id": rm_row["id"], "title": rm_row["title"], "target": rm.get("target"),
            "total": len(items), "done": done, "percent": round(100 * done / len(items)) if items else 0,
            "current_phase": current_phase, "readiness_score": rm.get("readiness_score"),
            "updated_at": rm_row["updated_at"],
        }

    activities = db.query("SELECT id, kind, title, detail, entity_type, entity_id, created_at FROM activities WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 10", (user_id,))

    targets = {"industries": _names(profile.get("target_industries") or []), "job_titles": profile.get("target_job_titles") or []}

    # recommended next actions
    actions: list[dict[str, Any]] = []

    def act(title: str, description: str, route: str, priority: int, kind: str) -> None:
        actions.append({"title": title, "description": description, "route": route, "priority": priority, "kind": kind})

    if not resumes:
        act("Upload your resume", "Add a PDF, DOCX or TXT resume to unlock extraction, quality analysis, matching and tailoring.", "/resume", 100, "resume")
    else:
        if quality and quality.get("priority_actions"):
            top = quality["priority_actions"][0]
            if quality.get("score", 100) < 85:
                act(f"Resume quality: {_short(top['action'])}", f"{_short(top['issue'], 150)} (current score {quality.get('score')}/100).", "/resume", 80, "quality")
        if profile.get("target_industries") and not gap_report:
            act("Run a skills gap analysis", "Compare your evidence with your target industry and role to see essential gaps, transferable bridges and next steps.", "/gaps", 74, "gap")
        if gap_report and not rm_row:
            act("Build your 30/60/90-day transition plan", f"Turn your gap analysis for {gap_report['target']['label']} into a practical roadmap.", "/planner", 72, "roadmap")
        if sessions_count == 0:
            act("Discover overlooked experience", "Answer a few guided questions to surface valuable experience your resume may not mention yet.", "/discovery", 70, "discovery")
        if pending_proposals > 0:
            act(f"Review {pending_proposals} pending discovery proposal{'s' if pending_proposals != 1 else ''}", "Approve, edit or reject suggested evidence before it is saved to your evidence bank.", "/discovery", 76, "discovery")
        if jobs_count == 0:
            act("Check your fit for a real job", "Paste a job description or search live job boards, then see an explainable compatibility breakdown.", "/jobs", 68, "job")
        if not profile.get("target_industries") or not profile.get("target_job_titles"):
            act("Set your target industries and job titles", "Targets power gap analysis, career roadmaps, job matching and tailoring.", "/profile", 66, "profile")
        if completeness["percent"] < 85:
            top_step = completeness["next_steps"][0] if completeness["next_steps"] else None
            if top_step:
                act(f"Complete your profile: {top_step['label']}", f"{top_step['hint']}. Profile completeness is {completeness['percent']}%.", "/profile", 60 if completeness["percent"] >= 50 else 85, "profile")
        if not master:
            act("Create a master resume", "Build a structured resume from your profile and verified evidence.", "/resume", 70, "resume")
        if profiles_ready(profile) and quality and quality.get("score", 100) >= 85 and jobs_count > 0 and not pending_proposals and rm_row:
            act("Tailor your resume for a target role", "Use Resume Studio to generate reviewable, evidence-grounded improvements for a specific job or industry.", "/studio", 50, "studio")
    actions.sort(key=lambda a: -a["priority"])
    actions = actions[:5]
    if not actions:
        if not profile.get("onboarding_completed"):
            act("Finish onboarding", "Confirm your profile details so recommendations stay accurate.", "/profile", 80, "profile")
        else:
            act("Explore a new target industry", "Browse the industry catalog to compare roles, skills and career paths.", "/industry", 55, "industry")

    gap_payload: dict[str, Any] = {"available": False}
    if gap_report:
        gap_payload = {
            "available": True,
            "id": gap_report["id"],
            "target": gap_report.get("target"),
            "readiness_score": gap_report.get("readiness_score"),
            "readiness_level": gap_report.get("readiness_level"),
            "readiness_summary": gap_report.get("readiness_summary"),
            "counts": gap_report.get("counts") or {},
            "top_gaps": [{"skill": e["skill"], "why": e.get("explanation")} for e in (gap_report.get("missing_essential") or [])[:4]],
            "top_transferable": [{"skill": e["skill"], "from": ((e.get("bridges") or [{}])[0]).get("from_skill")} for e in (gap_report.get("transferable") or [])[:3]],
            "created_at": gap_report.get("created_at"),
        }

    return {
        "greeting_name": (profile.get("full_name") or "").split(" ")[0] if profile.get("full_name") else "",
        "profile": {"completeness": completeness, "current_title": profile.get("current_title"), "years_experience": profile.get("years_experience"), "onboarding_completed": profile.get("onboarding_completed")},
        "resume": {
            "has_resume": bool(resumes), "resume_count": len(resumes),
            "master_resume": {"id": master["id"], "title": master["title"], "version_count": master["version_count"], "active_version_id": master["active_version_id"]} if master else None,
            "quality": {
                "score": quality.get("score"), "grade": quality.get("grade"), "grade_label": quality.get("grade_label"), "verdict": quality.get("verdict"),
                "top_findings": (quality.get("priority_actions") or [])[:3], "dimensions": [{"key": d["key"], "label": d["label"], "score": d["score"], "max_score": d["max_score"], "percent": d["percent"]} for d in (quality.get("dimensions") or [])],
                "disclaimer": quality.get("disclaimer"),
            } if quality else None,
            "stats": json_loads(active_version.get("extracted_json"), {}).get("stats") if active_version else None,
        },
        "targets": targets,
        "recent_matches": recent_matches,
        "match_overview": match_overview,
        "skills_needing_improvement": skills_needing_improvement,
        "gap": gap_payload,
        "transition": transition,
        "evidence": {"total": sum(ev_counts.values()), "verified": ev_counts.get("verified", 0), "explicit": ev_counts.get("explicit", 0), "inferred": ev_counts.get("inferred", 0), "needs_confirmation": ev_counts.get("needs_confirmation", 0), "pending_proposals": pending_proposals, "approved_proposals": approved_proposals},
        "recent_activity": activities,
        "recommended_actions": actions,
        "generated_at": utcnow(),
    }


def profiles_ready(profile: dict[str, Any]) -> bool:
    return bool(profile.get("target_industries") and profile.get("target_job_titles"))


# --------------------------------------------------------------------------- #
# Data export & deletion (privacy controls)
# --------------------------------------------------------------------------- #
def export_user_data(user_id: str) -> dict[str, Any]:
    db = get_db()
    settings = get_settings()
    export: dict[str, Any] = {
        "format": "futurionyx-export",
        "format_version": 1,
        "exported_at": utcnow(),
        "user_id": user_id,
        "notes": [
            "This file contains your personal career data. Store it securely.",
            "AI provider API keys are excluded from exports for safety.",
            "Uploaded resume files themselves are not included; extracted resume content and versions are included.",
        ],
        "data": {},
    }
    user = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    export["data"]["user"] = user or {}
    for table in USER_TABLES:
        rows = db.query(f"SELECT * FROM {table} WHERE user_id = ?", (user_id,))
        cleaned: list[dict[str, Any]] = []
        for row in rows:
            r = dict(row)
            if table == "ai_settings":
                r.pop("api_key", None)
                r["api_key_configured"] = bool(row.get("api_key"))
                r["provider"] = row.get("provider")
            if table == "resume_versions":
                r.pop("file_path", None)
            for key in list(r.keys()):
                if key.endswith("_json") and isinstance(r[key], str):
                    try:
                        r[key[:-5]] = json_loads(r[key], None)
                        r.pop(key)
                    except Exception:
                        pass
            cleaned.append(r)
        export["data"][table] = cleaned
    files = []
    from .resume_service import _safe_user_dir
    folder = settings.uploads_dir / _safe_user_dir(user_id)
    if folder.exists():
        for p in folder.iterdir():
            if p.is_file():
                files.append({"name": p.name, "bytes": p.stat().st_size})
    export["data"]["stored_files"] = files
    return export


def delete_user_data(user_id: str) -> dict[str, Any]:
    from .resume_service import delete_all_resume_files

    db = get_db()
    deleted: dict[str, int] = {}
    for table in USER_TABLES:
        cur = db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        deleted[table] = cur
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    delete_all_resume_files(user_id)
    return {"deleted": True, "deleted_rows": deleted, "uploads_removed": True}


def storage_summary(user_id: str) -> dict[str, Any]:
    settings = get_settings()
    db = get_db()
    counts = {}
    for table in ("resumes", "resume_versions", "evidence_items", "jobs", "job_matches", "roadmaps", "discovery_sessions", "discovery_proposals"):
        counts[table] = db.query_one(f"SELECT COUNT(*) AS c FROM {table} WHERE user_id = ?", (user_id,))["c"]
    from .resume_service import _safe_user_dir
    folder = settings.uploads_dir / _safe_user_dir(user_id)
    upload_bytes = sum(p.stat().st_size for p in folder.iterdir() if p.is_file()) if folder.exists() else 0
    return {"counts": counts, "upload_bytes": upload_bytes, "data_dir": str(settings.data_dir)}
