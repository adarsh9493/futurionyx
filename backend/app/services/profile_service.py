"""Profile persistence, completeness scoring and resume-to-profile import."""
from __future__ import annotations

import copy
from typing import Any

from ..core.utils import json_dumps, json_loads, utcnow
from ..db import get_db, log_activity
from ..schemas import ProfilePayload
from .industry.catalog import industry_exists, industry_name
from .resume.taxonomy import find_skills, is_tool_skill, resolve_skill

PROFILE_TEMPLATE: dict[str, Any] = ProfilePayload().model_dump()


def get_profile_data(user_id: str) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT data FROM profiles WHERE user_id = ?", (user_id,))
    if not row:
        return copy.deepcopy(PROFILE_TEMPLATE)
    data = json_loads(row["data"], {}) or {}
    merged = copy.deepcopy(PROFILE_TEMPLATE)
    for key, value in data.items():
        if key in merged and value is not None:
            merged[key] = value
    return merged


def save_profile_data(user_id: str, data: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    now = utcnow()
    existing = db.query_one("SELECT user_id FROM profiles WHERE user_id = ?", (user_id,))
    if existing:
        db.execute("UPDATE profiles SET data = ?, updated_at = ? WHERE user_id = ?", (json_dumps(data), now, user_id))
    else:
        db.execute("INSERT INTO profiles (user_id, data, created_at, updated_at) VALUES (?, ?, ?, ?)", (user_id, json_dumps(data), now, now))
    return data


def compute_completeness(profile: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(key: str, label: str, weight: float, earned: float, hint: str) -> None:
        earned = max(0.0, min(weight, earned))
        checks.append({"key": key, "label": label, "weight": weight, "earned": round(earned, 2), "complete": earned >= weight, "hint": hint})

    contact_weights = [("full_name", 5, "Add your full name"), ("email", 5, "Add your email"), ("phone", 3, "Add a phone number"), ("location", 3, "Add your location"), ("linkedin_url", 2, "Add your LinkedIn profile URL")]
    for key, weight, hint in contact_weights:
        add(key, key.replace("_", " ").title(), weight, weight if str(profile.get(key) or "").strip() else 0, hint)
    add("current_title", "Current professional title", 8, 8 if str(profile.get("current_title") or "").strip() else 0, "Add the title that best describes what you do today")
    add("years_experience", "Years of experience", 5, 5 if profile.get("years_experience") is not None else 0, "Enter your total years of relevant experience")
    summary = str(profile.get("summary") or "").strip()
    add("summary", "Professional summary", 8, 8 if len(summary) >= 30 else (4 if summary else 0), "Write a short summary of your experience and strengths")
    roles = profile.get("work_experience") or []
    complete_roles = [r for r in roles if str(r.get("employer") or "").strip() and str(r.get("title") or "").strip()]
    add("work_experience", "Employment history", 15, 15 if complete_roles else (7 if roles else 0), "Add at least one role with employer and title")
    has_bullets = any([b for b in (r.get("bullets") or []) if str(b).strip()] for r in roles)
    add("work_bullets", "Role accomplishments", 5, 5 if has_bullets else 0, "Describe what you achieved in your roles")
    add("education", "Education or certifications", 8, 8 if (profile.get("education") or profile.get("certifications")) else 0, "Add your education or certifications")
    skills_count = len([s for s in (profile.get("technical_skills") or []) + (profile.get("nontechnical_skills") or []) + (profile.get("skills") or []) if str(s).strip()])
    add("skills", "Skills", 10, 10 if skills_count >= 3 else (6 if skills_count in (1, 2) else 0), "List at least three skills (technical and non-technical)")
    add("industries_worked", "Industries worked in", 4, 4 if profile.get("industries_worked") else 0, "Select the industries you have worked in")
    add("target_industries", "Target industries", 8, 8 if profile.get("target_industries") else 0, "Choose the industries you want to move into")
    add("target_job_titles", "Target job titles", 8, 8 if profile.get("target_job_titles") else 0, "Add one or more job titles you are targeting")
    objectives = str(profile.get("career_objectives") or "").strip()
    add("career_objectives", "Career objectives", 3, 3 if len(objectives) >= 20 else 0, "Describe what you want from your next career move")
    total = sum(c["weight"] for c in checks)
    earned = sum(c["earned"] for c in checks)
    percent = round(earned / total * 100) if total else 0
    missing = [c for c in checks if not c["complete"]]
    return {
        "percent": percent,
        "earned": round(earned, 1),
        "total": total,
        "checks": checks,
        "next_steps": [{"key": c["key"], "label": c["label"], "hint": c["hint"], "weight": c["weight"]} for c in sorted(missing, key=lambda c: -c["weight"])[:5]],
    }


def get_profile(user_id: str) -> dict[str, Any]:
    data = get_profile_data(user_id)
    return {"profile": data, "completeness": compute_completeness(data)}


def update_profile(user_id: str, payload: ProfilePayload) -> dict[str, Any]:
    data = payload.model_dump()
    # normalise industries to catalog ids where they match a known name
    for key in ("industries_worked", "target_industries"):
        cleaned: list[str] = []
        for item in data.get(key) or []:
            value = str(item).strip()
            if not value:
                continue
            if industry_exists(value):
                value = value.lower()
            else:
                from .industry.catalog import find_industry_by_name
                resolved = find_industry_by_name(value)
                value = resolved["id"] if resolved else value
            if value not in cleaned:
                cleaned.append(value)
        data[key] = cleaned
    for key in ("technical_skills", "nontechnical_skills", "skills", "target_job_titles", "preferred_locations"):
        seen: list[str] = []
        for item in data.get(key) or []:
            value = str(item).strip()
            if value and value.lower() not in {x.lower() for x in seen}:
                seen.append(value)
        data[key] = seen
    for key in ("full_name", "email", "phone", "location", "linkedin_url", "website", "current_title", "summary", "career_objectives", "work_authorization", "sponsorship_needed"):
        data[key] = str(data.get(key) or "").strip()
    for role in data.get("work_experience") or []:
        role["bullets"] = [str(b).strip() for b in (role.get("bullets") or []) if str(b).strip()]
    save_profile_data(user_id, data)
    log_activity(user_id, "profile_updated", "Profile updated", "Saved your profile details.", "profile", user_id)
    return get_profile(user_id)


def import_profile_from_resume(user_id: str, extracted: dict[str, Any], overwrite: bool = False) -> dict[str, Any]:
    """Populate the profile from resume evidence only (never invents data)."""
    profile = get_profile_data(user_id)
    contact = extracted.get("contact") or {}

    def val(field: str) -> str:
        return str((contact.get(field) or {}).get("value") or "").strip()

    mapping = {
        "full_name": val("name"), "email": val("email"), "phone": val("phone"),
        "location": val("location"), "linkedin_url": val("linkedin"),
    }
    imported: list[str] = []
    for key, value in mapping.items():
        if value and (overwrite or not str(profile.get(key) or "").strip()):
            profile[key] = value
            imported.append(key)

    summary = (extracted.get("summary") or {}).get("text") or ""
    if summary and (overwrite or not str(profile.get("summary") or "").strip()):
        profile["summary"] = summary
        imported.append("summary")

    roles = extracted.get("experience") or []
    if roles and (overwrite or not profile.get("work_experience")):
        new_roles: list[dict[str, Any]] = []
        for role in roles:
            if not (role.get("employer") or role.get("title")):
                continue
            new_roles.append({
                "employer": role.get("employer") or "",
                "title": role.get("title") or "",
                "location": role.get("location") or "",
                "start_date": role.get("start_date") or "",
                "end_date": role.get("end_date") or "",
                "is_current": bool(role.get("is_current")),
                "bullets": [b.get("text", "") for b in role.get("bullets", []) if b.get("text")],
                "summary": role.get("context") or "",
            })
        if new_roles:
            profile["work_experience"] = new_roles
            imported.append("work_experience")
        latest = roles[0]
        if (latest.get("title") or latest.get("employer")) and (overwrite or not profile.get("current_title")):
            title = latest.get("title") or (f"{latest.get('employer')} role" if latest.get("employer") else "")
            profile["current_title"] = title
            imported.append("current_title")

    stats = extracted.get("stats") or {}
    if stats.get("total_experience_years") is not None and (overwrite or profile.get("years_experience") is None):
        profile["years_experience"] = stats["total_experience_years"]
        imported.append("years_experience")

    education = extracted.get("education") or []
    if education and (overwrite or not profile.get("education")):
        profile["education"] = [
            {"institution": e.get("institution") or "", "degree": e.get("degree") or "", "field_of_study": "", "location": e.get("location") or "", "year": str(e.get("year") or "")}
            for e in education if e.get("degree") or e.get("institution")
        ]
        imported.append("education")

    certifications = extracted.get("certifications") or []
    if certifications and (overwrite or not profile.get("certifications")):
        profile["certifications"] = [
            {"name": c.get("name") or "", "issuer": c.get("issuer") or "", "year": str(c.get("year") or "")}
            for c in certifications if c.get("name")
        ]
        imported.append("certifications")

    # Skills: only explicitly listed skills are moved into the profile; inferred ones are reported separately.
    listed = [s for s in (extracted.get("skills") or []) + (extracted.get("tools") or []) if s.get("origin") == "listed"]
    technical: list[str] = []
    nontechnical: list[str] = []
    soft_markers = ("Leadership", "Communication", "Collaboration", "Team", "Agile", "Scrum", "Problem Solving", "Root Cause", "Triage", "Negotiation", "Documentation", "Management", "Mentoring", "Training", "Stakeholder", "Change Management", "Process Improvement", "Requirements")
    for item in listed:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        category = str(item.get("category") or "")
        canonical = item.get("canonical")
        soft = bool(canonical and any(m.lower() in canonical.lower() for m in soft_markers)) or any(m.lower() in (category + " " + name).lower() for m in ("team leadership", "communication", "collaboration", "program execution", "agile", "scrum"))
        (nontechnical if soft else technical).append(name)
    if technical or nontechnical:
        if overwrite or not (profile.get("technical_skills") or profile.get("nontechnical_skills")):
            profile["technical_skills"] = list(dict.fromkeys(profile.get("technical_skills", []) + technical)) if not overwrite else technical
            profile["nontechnical_skills"] = list(dict.fromkeys(profile.get("nontechnical_skills", []) + nontechnical)) if not overwrite else nontechnical
            imported.append("skills")

    # Industry suggestion: detect industries from resume text keywords (reported, not auto-committed unless overwrite).
    from .industry.catalog import detect_industries
    text_blob = " ".join([
        summary,
        " ".join(f"{r.get('title','')} {r.get('employer','')} {' '.join(b.get('text','') for b in r.get('bullets', []))}" for r in roles),
        " ".join(s.get("name", "") for s in listed),
    ])
    detected = detect_industries(text_blob)
    profile["suggested_industries"] = detected[:3]  # type: ignore[assignment]

    save_profile_data(user_id, profile)
    log_activity(user_id, "profile_imported", "Profile imported from resume", f"Imported: {', '.join(imported) or 'nothing new'}.", "profile", user_id)
    return {
        "profile": get_profile_data(user_id),
        "completeness": compute_completeness(profile),
        "imported_fields": imported,
        "suggested_industries": detected[:3],
        "skipped": [] if imported else ["No new fields were imported. Your profile already has values — enable overwrite to replace them."],
    }


def clear_profile(user_id: str) -> None:
    get_db().execute("DELETE FROM profiles WHERE user_id = ?", (user_id,))
