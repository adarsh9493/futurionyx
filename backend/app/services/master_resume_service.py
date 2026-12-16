"""Career-targeted master resume management.

This module owns the master-resume workflow that sits alongside job-specific
Resume Studio tailoring:

* one active career-targeted master resume (the existing ``resumes`` row with
  ``is_master = 1``) with a persisted career direction on the resume row so
  future versions can support multiple targeted masters without a redesign;
* previewed and confirmed uploads of updated master resumes, stored as new
  versions under the existing resume/version/file architecture;
* deterministic, evidence-grounded improvement proposals for a selected
  career direction (never job-description tailoring and never fabricated
  experience), reusing the existing change-set review/apply pipeline.

No files or evidence are overwritten: new uploads get unique version ids and
file paths, previous versions remain retrievable, and the existing evidence
bank sync only replaces resume-sourced rows while leaving manual/discovery
evidence and all profile/job/match data untouched.
"""
from __future__ import annotations

import copy
import hashlib
import re
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..core.utils import (
    NotFoundError,
    ValidationError,
    json_dumps,
    json_loads,
    new_id,
    utcnow,
)
from ..db import get_db, log_activity
from ..schemas import CareerDirectionRequest, MasterImprovementRequest
from . import studio_service
from .documents.parsers import parse_document
from .evidence_service import get_skill_inventory, sync_resume_evidence
from .industry.catalog import get_industry, target_profile
from .jobs.matcher import text_similarity
from .resume.extractor import extract_resume
from .resume.quality import analyze_quality
from .resume.taxonomy import (
    FAMILY_LABELS,
    SKILLS,
    extract_metrics,
    find_skills,
    resolve_skill,
    transferable_bridges,
)
from .resume_service import (
    _create_version_record,
    _safe_user_dir,
    get_active_content,
    get_resume_detail,
    get_version_detail,
)

# Generic (industry-agnostic) evidence-area patterns used by the assessment.
_AREA_PATTERNS: dict[str, str] = {
    "systems_integration": r"integrat|interface|system|embedded|hardware|architecture|requirements|api\b|bus\b|network|firmware|controls?",
    "validation_testing": r"validat|test|verif|quality|qa\b|defect|triage|root cause|compliance|audit|inspection|assurance",
    "leadership_collaboration": r"leader|lead\b|mentor|precept|collaborat|cross-functional|stakeholder|team|communication|coordinat|supervis|training|project management|agile",
}


# --------------------------------------------------------------------------- #
#  Career direction resolution
# --------------------------------------------------------------------------- #
def _payload_dict(payload: Any) -> dict[str, Any]:
    if payload is None:
        return {}
    if hasattr(payload, "model_dump"):
        return payload.model_dump()
    if isinstance(payload, dict):
        return dict(payload)
    return {}


def _term_variants(terms: list[Any]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def add(term: str) -> None:
        cleaned = re.sub(r"\s+", " ", str(term or "").strip()).lower()
        if len(cleaned) < 2 or cleaned in seen:
            return
        seen.add(cleaned)
        out.append(cleaned)

    for raw in terms:
        text = str(raw or "").strip()
        if not text:
            continue
        add(text)
        if "/" in text or "," in text:
            for part in re.split(r"[/,]", text):
                add(part)
    return out[:60]


def resolve_career_direction(payload: CareerDirectionRequest | dict[str, Any] | None) -> dict[str, Any]:
    """Resolve a user-selected career direction to a catalog role profile or custom label.

    Career directions are deliberately generic: any industry role profile from the
    curated catalog can be used, optionally with a custom display label, or a
    free-text direction with no catalog profile. No industry-specific branching
    lives here.
    """
    data = _payload_dict(payload)
    industry_id = str(data.get("industry_id") or "").strip().lower()
    role = str(data.get("role") or "").strip()
    custom_label = str(data.get("custom_label") or "").strip()
    if len(role) > 140:
        raise ValidationError("Career direction role must be 140 characters or fewer.")
    if len(custom_label) > 120:
        raise ValidationError("Career direction label must be 120 characters or fewer.")

    if industry_id:
        ind = get_industry(industry_id)
        if not ind:
            raise NotFoundError("Industry not found.")
        canonical_role = ""
        for candidate in ind.get("roles", []):
            if role and candidate.get("title", "").strip().lower() == role.lower():
                canonical_role = candidate["title"]
                break
        if canonical_role:
            tp = target_profile(industry_id, canonical_role)
            role_title = (tp or {}).get("role_title") or canonical_role
        else:
            tp = target_profile(industry_id, None)
            role_title = role or None
        if not tp:
            raise NotFoundError("Industry not found.")
        required = list(dict.fromkeys(tp.get("required_skills") or []))
        preferred = [s for s in dict.fromkeys(tp.get("preferred_skills") or []) if s not in required]
        tools = [str(t.get("name") if isinstance(t, dict) else t).strip() for t in (tp.get("tools") or []) if str(t).strip()]
        certifications = [str(c.get("name") if isinstance(c, dict) else c).strip() for c in (tp.get("certifications") or []) if str(c).strip()]
        default_label = f"{role_title} · {tp['industry']['name']}" if role_title else tp["industry"]["name"]
        # A custom label that simply repeats the chosen role title is not a real relabel;
        # use the composed catalog label so the industry context is kept in the direction.
        if custom_label and role_title and custom_label.lower() == role_title.lower():
            custom_label = ""
        label = (custom_label or default_label)[:120]
        keywords = _term_variants(
            [tp["industry"]["name"], role_title or "", *(tp["industry"].get("keywords") or []), *required, *preferred, *tools]
        )
        return {
            "industry_id": tp["industry"]["id"],
            "industry_name": tp["industry"]["name"],
            "role": role_title,
            "role_level": tp.get("role_level"),
            "role_description": tp.get("role_description"),
            "label": label,
            "custom_label": custom_label or None,
            "required_skills": required,
            "preferred_skills": preferred,
            "skills": list(dict.fromkeys(required + preferred)),
            "tools": tools,
            "certifications": certifications,
            "keywords": keywords,
        }

    if len(custom_label) < 2:
        raise ValidationError("Enter a career direction title (for example 'ADAS Validation Engineer') or choose an industry role profile.")
    keywords = _term_variants([custom_label])
    return {
        "industry_id": None,
        "industry_name": None,
        "role": None,
        "role_level": None,
        "role_description": None,
        "label": custom_label[:120],
        "custom_label": custom_label[:120],
        "required_skills": [],
        "preferred_skills": [],
        "skills": [],
        "tools": [],
        "certifications": [],
        "keywords": keywords,
    }


# --------------------------------------------------------------------------- #
#  Master resume state helpers
# --------------------------------------------------------------------------- #
def _get_master_row(user_id: str) -> dict[str, Any] | None:
    return get_db().query_one(
        "SELECT * FROM resumes WHERE user_id = ? AND is_master = 1 ORDER BY updated_at DESC, rowid DESC LIMIT 1",
        (user_id,),
    )


def _require_master_row(user_id: str) -> dict[str, Any]:
    row = _get_master_row(user_id)
    if not row:
        raise ValidationError("Upload or build a master resume first, then continue.")
    return row


def _direction_from_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    direction = json_loads(row.get("master_direction_json"), None)
    return direction if isinstance(direction, dict) and direction.get("label") else None


def _active_version_summary(user_id: str, master: dict[str, Any]) -> dict[str, Any] | None:
    version_id = master.get("active_version_id")
    if not version_id:
        return None
    full = get_version_detail(user_id, master["id"], version_id)
    quality = full.get("quality") or {}
    summary = {
        "id": full["id"],
        "resume_id": full["resume_id"],
        "version_number": full["version_number"],
        "label": full["label"],
        "source": full["source"],
        "original_filename": full["original_filename"],
        "file_type": full["file_type"],
        "file_size": full["file_size"],
        "base_version_id": full["base_version_id"],
        "generation_meta": full.get("generation_meta"),
        "created_at": full["created_at"],
        "quality_score": full["quality_score"],
        "quality_grade": full["quality_grade"],
        "stats": full.get("stats") or {},
        "is_active": full["is_active"],
        "is_master_resume": full["is_master_resume"],
        "resume_title": full["resume_title"],
        "has_file": full.get("has_file", False),
        "quality": {
            "score": quality.get("score"),
            "grade": quality.get("grade"),
            "grade_label": quality.get("grade_label"),
            "verdict": quality.get("verdict"),
        },
    }
    return summary


def get_master_resume_state(user_id: str) -> dict[str, Any]:
    db = get_db()
    master = _get_master_row(user_id)
    if not master:
        return {
            "has_master": False,
            "master_resume": None,
            "active_version": None,
            "versions": [],
            "career_direction": None,
            "latest_improvement_id": None,
        }
    detail = get_resume_detail(user_id, master["id"])
    direction = _direction_from_row(master)
    latest = db.query_one(
        "SELECT id FROM resume_change_sets WHERE user_id = ? AND resume_id = ? AND target_type = 'career_direction' "
        "ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (user_id, master["id"]),
    )
    return {
        "has_master": True,
        "master_resume": {
            "id": master["id"],
            "title": master["title"],
            "active_version_id": master["active_version_id"],
            "career_direction": direction,
            "created_at": master["created_at"],
            "updated_at": master["updated_at"],
            "version_count": len(detail["versions"]),
        },
        "active_version": _active_version_summary(user_id, master),
        "versions": detail["versions"],
        "career_direction": direction,
        "latest_improvement_id": latest["id"] if latest else None,
    }


def set_career_direction(user_id: str, payload: CareerDirectionRequest) -> dict[str, Any]:
    master = _require_master_row(user_id)
    direction = resolve_career_direction(payload)
    now = utcnow()
    get_db().execute(
        "UPDATE resumes SET master_direction_json = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (json_dumps(direction), now, master["id"], user_id),
    )
    log_activity(
        user_id,
        "master_direction_set",
        f"Career direction set: {direction['label']}",
        f"Active master resume '{master['title']}' is aligned to this career direction for future improvement analysis.",
        "resume",
        master["id"],
    )
    return get_master_resume_state(user_id)


# --------------------------------------------------------------------------- #
#  Preview / commit updated master uploads
# --------------------------------------------------------------------------- #
def _contact_value(contact: dict[str, Any], field: str) -> str | None:
    value = contact.get(field)
    if isinstance(value, dict):
        value = value.get("value")
    text = str(value or "").strip()
    return text or None


def _extracted_preview(extracted: dict[str, Any]) -> dict[str, Any]:
    contact = extracted.get("contact") or {}
    summary = extracted.get("summary")
    summary_text = (summary.get("text") if isinstance(summary, dict) else summary) or ""
    skills = [
        {
            "name": item.get("name"),
            "canonical": item.get("canonical"),
            "kind": item.get("kind") or "skill",
            "category": item.get("category"),
            "verification_status": item.get("verification_status") or "explicit",
            "origin": item.get("origin"),
        }
        for item in (extracted.get("skills") or []) + (extracted.get("tools") or [])
        if item.get("name")
    ]
    experience = []
    for role in extracted.get("experience") or []:
        experience.append({
            "title": role.get("title"),
            "employer": role.get("employer"),
            "location": role.get("location"),
            "start_date": role.get("start_date"),
            "end_date": role.get("end_date"),
            "is_current": bool(role.get("is_current")),
            "verification_status": role.get("verification_status") or "explicit",
            "bullets": [b.get("text") for b in (role.get("bullets") or []) if b.get("text")],
        })
    education = [
        {"degree": e.get("degree"), "institution": e.get("institution"), "location": e.get("location"), "year": e.get("year")}
        for e in extracted.get("education") or []
    ]
    certifications = [
        {"name": c.get("name"), "issuer": c.get("issuer"), "year": c.get("year")}
        for c in extracted.get("certifications") or []
    ]
    projects = []
    for p in extracted.get("projects") or []:
        projects.append({
            "name": p.get("name"),
            "description": p.get("description"),
            "bullets": [b.get("text") for b in (p.get("bullets") or []) if b.get("text")],
        })
    return {
        "contact": {
            "name": _contact_value(contact, "name"),
            "email": _contact_value(contact, "email"),
            "phone": _contact_value(contact, "phone"),
            "location": _contact_value(contact, "location"),
            "linkedin": _contact_value(contact, "linkedin"),
        },
        "summary": summary_text,
        "skills": skills,
        "experience": experience,
        "education": education,
        "certifications": certifications,
        "projects": projects,
        "stats": extracted.get("stats") or {},
        "missing_sections": extracted.get("missing_sections") or [],
    }


def _parse_master_upload(filename: str, data: bytes) -> tuple[str, Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    settings = get_settings()
    display_filename = Path(filename or "resume").name[:200] or "resume"
    parsed = parse_document(data, display_filename, max_bytes=settings.max_upload_bytes, max_chars=settings.max_text_chars)
    extracted = extract_resume(parsed.text)
    quality = analyze_quality(extracted, parsed.text)
    return display_filename, parsed, extracted, quality, {"checksum": hashlib.sha256(data).hexdigest()}


def preview_master_upload(user_id: str, filename: str, data: bytes) -> dict[str, Any]:
    """Parse/extract an uploaded resume for review without persisting anything."""
    display_filename, parsed, extracted, quality, meta = _parse_master_upload(filename, data)
    db = get_db()
    master = _get_master_row(user_id)
    warnings = list(parsed.warnings or []) + list(extracted.get("extraction_notes") or [])
    if master:
        max_n = db.query_one(
            "SELECT COALESCE(MAX(version_number), 0) AS n FROM resume_versions WHERE user_id = ? AND resume_id = ?",
            (user_id, master["id"]),
        )["n"]
        next_version = int(max_n or 0) + 1
        active = _active_version_summary(user_id, master)
        mode = "new_version"
        current_active = (
            {
                "id": active["id"],
                "version_number": active["version_number"],
                "label": active["label"],
                "original_filename": active["original_filename"],
                "created_at": active["created_at"],
            }
            if active
            else None
        )
        version_count = int(max_n or 0)
        master_ref = {"id": master["id"], "title": master["title"], "active_version_id": master["active_version_id"]}
        direction = _direction_from_row(master)
    else:
        next_version = 1
        mode = "create_master"
        current_active = None
        version_count = 0
        master_ref = None
        direction = None
    return {
        "filename": display_filename,
        "file_type": parsed.file_type,
        "file_size": len(data),
        "checksum": meta["checksum"],
        "mode": mode,
        "next_version_number": next_version,
        "current_active_version": current_active,
        "master_resume": master_ref,
        "target_direction": direction,
        "quality": quality,
        "stats": extracted.get("stats") or {},
        "extracted": _extracted_preview(extracted),
        "warnings": warnings,
        "preservation": {
            "creates_new_version": True,
            "preserves_previous_versions": True,
            "previous_version_count": version_count,
            "overwrites_files": False,
            "merges_old_and_new_content": False,
            "preserves_evidence_bank": True,
            "preserves_profile_and_jobs": True,
            "does_not_activate_until_confirmed": True,
        },
    }


def commit_master_upload(user_id: str, filename: str, data: bytes, title: str | None = None) -> dict[str, Any]:
    """Store a confirmed master upload as a new version and activate it.

    If the user has no master resume yet the upload creates one; otherwise it
    appends a new version to the current master resume and makes that version
    active. Previous versions and their files are never modified or merged.
    """
    settings = get_settings()
    settings.ensure_dirs()
    display_filename, parsed, extracted, quality, meta = _parse_master_upload(filename, data)
    db = get_db()
    now = utcnow()
    master = _get_master_row(user_id)
    created_new_master = master is None
    prev_version_id: str | None = None
    if master:
        resume_id = master["id"]
        prev_version_id = master.get("active_version_id")
        resume_title = master["title"]
    else:
        resume_id = new_id("res")
        clean_title = (title or "").strip()[:120] or "Career-Targeted Master Resume"
        db.execute(
            "INSERT INTO resumes (id, user_id, title, is_master, active_version_id, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, NULL, ?, ?)",
            (resume_id, user_id, clean_title, now, now),
        )
        resume_title = clean_title

    rel_path = f"uploads/{_safe_user_dir(user_id)}/{new_id('ver')}.{parsed.file_type}"
    abs_path = settings.data_dir / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    if abs_path.exists():
        rel_path = f"uploads/{_safe_user_dir(user_id)}/{new_id('ver')}.{parsed.file_type}"
        abs_path = settings.data_dir / rel_path
    abs_path.write_bytes(data)

    label_prefix = "Updated master upload" if not created_new_master else "Original master upload"
    generation_meta = {
        "origin": "master_upload",
        "created_master_resume": created_new_master,
        "previous_active_version_id": prev_version_id,
        "source_upload": display_filename,
        "content_replaced_not_merged": True,
    }
    try:
        row = _create_version_record(
            user_id,
            resume_id,
            label=f"{label_prefix} ({display_filename})"[:120],
            source="upload",
            raw_text=parsed.text,
            extracted=extracted,
            quality=quality,
            original_filename=display_filename,
            file_type=parsed.file_type,
            file_path=rel_path,
            file_size=len(data),
            checksum=meta["checksum"],
            base_version_id=prev_version_id,
            generation_meta=generation_meta,
        )
        db.execute(
            "UPDATE resumes SET active_version_id = ?, is_master = 1, updated_at = ? WHERE id = ? AND user_id = ?",
            (row["id"], utcnow(), resume_id, user_id),
        )
        sync_resume_evidence(user_id, resume_id, row["id"], extracted)
    except Exception:
        try:
            abs_path.unlink(missing_ok=True)
        except OSError:
            pass
        if created_new_master:
            try:
                db.execute("DELETE FROM quality_reports WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
                db.execute("DELETE FROM resume_versions WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
                db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))
            except Exception:
                pass
        raise

    state = get_master_resume_state(user_id)
    preserved = [v for v in state.get("versions", []) if v.get("id") != row["id"]]
    log_activity(
        user_id,
        "resume_uploaded",
        f"Master resume {'created' if created_new_master else 'updated'}: {resume_title}",
        f"{display_filename} · active version v{row['version_number']} · {len(preserved)} previous version(s) preserved · quality score {quality['score']} ({quality['grade']}).",
        "resume",
        resume_id,
    )
    state["upload_result"] = {
        "resume_id": resume_id,
        "version_id": row["id"],
        "version_number": row["version_number"],
        "label": row["label"],
        "filename": display_filename,
        "original_filename": display_filename,
        "created_new_master": created_new_master,
        "previous_version_id": prev_version_id,
        "preserved_version_count": len(preserved),
        "activated": True,
        "quality_score": quality["score"],
        "quality_grade": quality["grade"],
    }
    return state


# --------------------------------------------------------------------------- #
#  Assessment + improvement engine (deterministic, evidence-grounded)
# --------------------------------------------------------------------------- #
def _entry_evidence(entry: dict[str, Any]) -> str:
    for src in entry.get("sources") or []:
        if src.get("detail"):
            return f"{src.get('source', 'Evidence')}: {src['detail']}"
    return f"Evidenced as: {entry.get('name')}"


def _rewrite_master_summary(content: dict[str, Any], direction: dict[str, Any], supported_skills: list[str]) -> str:
    latest = studio_service._latest_role(content)
    stats = content.get("stats") or {}
    roles = [r for r in (content.get("experience") or []) if r.get("title") or r.get("employer")]
    years = stats.get("total_experience_years")
    title = (latest or {}).get("title") if latest else None
    employer = (latest or {}).get("employer") if latest else None
    if title and years:
        s1 = f"{title} with {years} years of experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    elif title:
        s1 = f"{title} with experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    elif years:
        s1 = f"Professional with {years} years of experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    else:
        s1 = f"Professional with a documented professional history across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    if employer and title:
        s1 += f", most recently at {employer}"
    s1 += "."

    aligned = [s for s in dict.fromkeys(supported_skills) if s][:5]
    if aligned:
        s2 = (
            f"Evidence-backed strengths include {', '.join(aligned[:-1])} and {aligned[-1]}."
            if len(aligned) > 1
            else f"Evidence-backed strength: {aligned[0]}."
        )
    else:
        listed = [
            item.get("canonical") or item.get("name")
            for item in (content.get("skills") or [])
            if item.get("canonical") and item.get("origin") == "listed"
        ]
        listed = list(dict.fromkeys([x for x in listed if x]))[:4]
        if len(listed) > 1:
            s2 = f"Existing resume strengths include {', '.join(listed[:-1])} and {listed[-1]}."
        elif listed:
            s2 = f"Existing resume strength: {listed[0]}."
        else:
            s2 = ""
    label = direction["label"]
    focus = (aligned[:1] or ([title] if title else []) or ["documented achievements"])[0]
    s3 = (
        f"Career focus: {label}, building on a comprehensive record of professional experience and measurable "
        f"contributions with emphasis on {focus}."
    )
    summary = " ".join(p for p in (s1, s2, s3) if p)
    words = summary.split()
    if len(words) > 120:
        summary = " ".join(words[:120]).rstrip(",;") + "."
    return summary


def _target_skills(direction: dict[str, Any]) -> tuple[list[str], list[str]]:
    required = [str(s) for s in (direction.get("required_skills") or []) if str(s).strip()]
    preferred_all = [str(s) for s in (direction.get("preferred_skills") or []) if str(s).strip()]
    preferred = [s for s in dict.fromkeys(preferred_all) if s not in required]
    if not required and not preferred:
        # custom direction: taxonomy skills explicitly named in the label are target skills
        skills = [str(s) for s in (direction.get("skills") or []) if str(s).strip()]
        return skills, []
    return required, preferred


def _classify_target_skills(
    required: list[str], preferred: list[str], inventory: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    by_name = {str(s["name"]).lower(): s for s in inventory.get("skills") or []}
    inv_names = [s["name"] for s in inventory.get("skills") or []]
    evidenced: list[dict[str, Any]] = []
    confirmation: list[dict[str, Any]] = []
    bridges: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    seen: set[str] = set()
    for skill in required + preferred:
        key = skill.lower()
        if key in seen:
            continue
        seen.add(key)
        importance = "essential" if skill in required else "advantage"
        entry = by_name.get(key)
        if entry is not None:
            status = str(entry.get("status") or "inferred")
            if status == "inferred":
                confirmation.append({"skill": skill, "entry": entry, "importance": importance})
            else:
                evidenced.append({"skill": skill, "status": status, "entry": entry, "importance": importance})
            continue
        related = transferable_bridges(inv_names, skill)
        if related:
            bridges.append({"skill": skill, "bridges": related[:2], "importance": importance})
            continue
        gaps.append({
            "skill": skill,
            "importance": importance,
            "reason": "not_evidenced",
            "note": "Not found in your resume, verified profile or evidence bank. It was NOT added to your resume — develop it through genuine experience, projects or learning first.",
        })
    return evidenced, confirmation, bridges, gaps


def _area(
    key: str,
    label: str,
    status: str,
    summary: str,
    findings: list[str],
) -> dict[str, Any]:
    return {"key": key, "label": label, "status": status, "summary": summary, "findings": [f for f in findings if f]}


def _build_evaluation(
    content: dict[str, Any],
    raw_text: str,
    direction: dict[str, Any],
    evidenced: list[dict[str, Any]],
    confirmation: list[dict[str, Any]],
    bridges: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    required: list[str],
    preferred: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    roles = content.get("experience") or []
    bullets: list[str] = []
    for role in roles:
        for bullet in role.get("bullets") or []:
            if bullet.get("text"):
                bullets.append(bullet["text"])
    bullet_count = len(bullets)
    summary_obj = content.get("summary")
    summary_text = (summary_obj.get("text") if isinstance(summary_obj, dict) else summary_obj) or ""
    raw_lower = (raw_text or "").lower()
    evidenced_names = [e["skill"] for e in evidenced]
    bridge_names = [b["skill"] for b in bridges]
    gap_names = [g["skill"] for g in gaps]
    content_skill_names = list(dict.fromkeys(
        str(item.get("canonical") or item.get("name") or "")
        for item in (content.get("skills") or []) + (content.get("tools") or [])
        if str(item.get("canonical") or item.get("name") or "").strip()
    ))
    content_tools = [str(item.get("canonical") or item.get("name") or "").strip() for item in (content.get("tools") or []) if str(item.get("name") or "").strip()]
    target_tools = [str(t) for t in (direction.get("tools") or []) if str(t).strip()]
    labels = list(dict.fromkeys([*evidenced_names, *content_skill_names]))
    label_text = direction.get("label") or ""

    # 1. Professional positioning & summary
    summary_words = len(summary_text.split()) if summary_text else 0
    summary_mentions_direction = bool(
        summary_text
        and (
            any(term.lower() in summary_text.lower() for term in [label_text, *required, *preferred] if term and len(str(term)) >= 3)
            or text_similarity(" ".join([label_text, *required]), summary_text) >= 0.05
        )
    )
    if summary_text and summary_words >= 25 and summary_mentions_direction:
        pos_status = "strong"
    elif summary_text:
        pos_status = "developing"
    else:
        pos_status = "gap"
    pos_findings = [
        f"Summary present ({summary_words} words)." if summary_text else "No professional summary detected.",
        "Summary already reflects career-direction terminology." if summary_mentions_direction else "A grounded career-focused summary rewrite is proposed to align positioning without adding unsupported claims.",
    ]
    area_positioning = _area(
        "positioning_summary", "Professional positioning & summary", pos_status,
        "How clearly the top of the resume positions the candidate for the selected career direction.", pos_findings,
    )

    # 2. Relevant technical experience
    query = " ".join([label_text, *required, *preferred, *(direction.get("keywords") or [])[:10]])
    relevant_bullets = sum(1 for b in bullets if text_similarity(query, b) >= 0.05)
    if roles and (relevant_bullets >= 2 or len(evidenced) >= 2):
        tech_status = "strong"
    elif roles:
        tech_status = "developing"
    else:
        tech_status = "gap"
    role_names = [f"{r.get('title') or 'Role'} at {r.get('employer')}" if r.get("employer") else (r.get("title") or "Role") for r in roles]
    tech_findings = [
        f"{len(roles)} role(s) and {bullet_count} experience bullet(s) documented in the resume.",
        f"{relevant_bullets} bullet(s) show measurable textual relevance to {label_text or 'the selected direction'}; the full professional history is preserved without job-specific compression.",
    ]
    if evidenced_names:
        tech_findings.append("Evidenced target skills: " + ", ".join(evidenced_names[:10]) + ".")
    else:
        tech_findings.append("No target skills are explicitly evidenced yet; existing roles are retained and transferable strengths are highlighted where supported.")
    area_technical = _area(
        "relevant_technical_experience", "Relevant technical experience", tech_status,
        "Coverage of hands-on technical experience relevant to the career direction.", tech_findings,
    )

    # 3. Transferable skills
    if len(bridges) >= 2:
        trans_status = "strong"
    elif len(bridges) == 1:
        trans_status = "developing"
    elif evidenced:
        trans_status = "developing"
    else:
        trans_status = "gap"
    trans_findings = [
        f"{len(evidenced)} target skill(s) are already supported by resume/profile/verified evidence; {len(bridges)} have transferable bridges."
    ]
    for b in bridges[:5]:
        top = (b.get("bridges") or [{}])[0]
        trans_findings.append(f"{top.get('from_skill', 'Existing skill')} → {b['skill']}: {top.get('why', 'transferable foundation')}")
    if not bridges:
        trans_findings.append("No direct transferable bridges were identified between existing evidenced skills and target skills; avoid claiming adjacent expertise without real experience.")
    area_transferable = _area(
        "transferable_skills", "Transferable skills", trans_status,
        "Existing strengths that transfer toward the target direction without overstating expertise.", trans_findings,
    )

    # 4. Tools & technologies
    evidenced_tools = list(dict.fromkeys(content_tools + [e["skill"] for e in evidenced if (e.get("entry") or {}).get("is_tool")]))
    tool_names_pool = list(dict.fromkeys([*content_tools, *labels, *evidenced_names]))
    matched_tools = [t for t in target_tools if t.lower() in raw_lower or any(t.lower() in n.lower() or n.lower() in t.lower() for n in tool_names_pool if len(n) >= 3)]
    missing_tools = [t for t in target_tools if t not in matched_tools]
    if evidenced_tools and (not target_tools or matched_tools):
        tools_status = "strong"
    elif evidenced_tools or matched_tools:
        tools_status = "developing"
    else:
        tools_status = "gap"
    tools_findings = [
        "Evidenced tools/technologies: " + ", ".join(evidenced_tools[:8]) + "." if evidenced_tools else "No tools or technologies are currently listed in the resume.",
    ]
    if target_tools:
        tools_findings.append(
            ("Matched direction tools: " + ", ".join(matched_tools[:6]) + ".") if matched_tools else "None of the direction's representative tools are evidenced yet; they are listed as development opportunities rather than added as claims."
        )
    area_tools = _area(
        "tools_technologies", "Technical tools & technologies", tools_status,
        "Evidence of tools and technologies used in practice.", tools_findings,
    )

    def _pattern_area(key: str, label: str, description: str, gap_detail: str) -> dict[str, Any]:
        pattern = _AREA_PATTERNS[key]
        skill_hits = sorted([n for n in list(dict.fromkeys([*labels, *evidenced_names, *bridge_names])) if re.search(pattern, n, re.I)])
        bullet_hits = [b for b in bullets if re.search(pattern, b, re.I)]
        total_hits = len(skill_hits) + len(bullet_hits)
        status = "strong" if total_hits >= 3 else "developing" if total_hits >= 1 else "gap"
        findings: list[str] = []
        if skill_hits:
            findings.append("Related evidenced skills: " + ", ".join(skill_hits[:8]) + ".")
        if bullet_hits:
            findings.append(f"{len(bullet_hits)} experience bullet(s) describe relevant work (e.g. \"{bullet_hits[0][:110]}\").")
        if not findings:
            findings.append(gap_detail)
        return _area(key, label, status, description, findings)

    area_integration = _pattern_area(
        "systems_integration", "Systems integration experience",
        "Evidence of integrating systems, interfaces, hardware/software or cross-component requirements.",
        "No direct systems-integration evidence was identified. Treat this as a development area rather than claiming integration ownership without concrete examples.",
    )
    area_validation = _pattern_area(
        "validation_testing", "Validation & testing methodologies",
        "Evidence of validation, verification, testing, quality or defect/root-cause work.",
        "No direct validation or testing methodology evidence was identified. Consider building genuine experience before adding it as expertise.",
    )
    area_leadership = _pattern_area(
        "leadership_collaboration", "Leadership & collaboration",
        "Evidence of leading, mentoring, coordinating or collaborating across teams and stakeholders.",
        "No clear leadership or collaboration evidence was identified in skills or bullets. Add real examples if you have them.",
    )

    # 8. Quantifiable achievements
    quantified_total = sum(1 for b in bullets if extract_metrics(b)) + sum(
        1 for r in roles for b in (r.get("bullets") or []) if b.get("has_metric") and not extract_metrics(b.get("text", ""))
    )
    quantified_total = min(quantified_total, bullet_count) if bullet_count else quantified_total
    ratio = (quantified_total / bullet_count) if bullet_count else 0.0
    if bullet_count and ratio >= 0.3:
        quant_status = "strong"
    elif quantified_total > 0:
        quant_status = "developing"
    else:
        quant_status = "gap"
    metric_examples = [b for b in bullets if extract_metrics(b)][:2]
    quant_findings = [
        f"{quantified_total} of {bullet_count} experience bullet(s) include a measurable result ({round(ratio * 100)}%)." if bullet_count else "No experience bullets detected to evaluate for measurable achievements.",
    ]
    for ex in metric_examples:
        quant_findings.append(f"Example metric: \"{ex[:140]}\"")
    if bullet_count and quantified_total < bullet_count:
        quant_findings.append("Futurionyx does not invent numbers. Add real metrics where you know them; unquantified bullets remain unchanged.")
    area_quantifiable = _area(
        "quantifiable_achievements", "Quantifiable accomplishments", quant_status,
        "How well achievements are supported by concrete, measurable results.", quant_findings,
    )

    # 9. Missing or underrepresented experience
    essential_gaps = [g for g in gaps if g.get("importance") == "essential"]
    advantage_gaps = [g for g in gaps if g.get("importance") != "essential"]
    if not gaps:
        missing_status = "strong"
    elif essential_gaps:
        missing_status = "gap"
    else:
        missing_status = "developing"
    missing_findings = []
    if essential_gaps:
        missing_findings.append("Essential target skills not yet evidenced: " + ", ".join(g["skill"] for g in essential_gaps[:10]) + ".")
    if advantage_gaps:
        missing_findings.append("Optional/advantage target skills not yet evidenced: " + ", ".join(g["skill"] for g in advantage_gaps[:10]) + ".")
    if confirmation:
        missing_findings.append("Skills needing your confirmation before they can be treated as explicit: " + ", ".join(c["skill"] for c in confirmation[:10]) + ".")
    if not missing_findings:
        missing_findings.append("All structured target skills for this direction are supported by evidence. Keep adding verified evidence as your experience grows.")
    if not (required or preferred):
        missing_findings.append("This custom direction has no structured role-profile skills; review the terminology and positioning findings and add verified evidence for any new focus areas.")
    area_missing = _area(
        "missing_experience", "Missing or underrepresented experience", missing_status,
        "Target skills and experience areas that are not yet supported by evidence.", missing_findings,
    )

    # 10. Industry terminology & role alignment
    terms = [str(t) for t in (direction.get("keywords") or []) if str(t).strip()]
    matched_terms = [t for t in terms if len(t) >= 2 and t.lower() in raw_lower]
    missing_terms = [t for t in terms if t not in matched_terms]
    term_ratio = (len(matched_terms) / len(terms)) if terms else 0.0
    if terms and len(matched_terms) >= 3 and term_ratio >= 0.35:
        term_status = "strong"
    elif matched_terms:
        term_status = "developing"
    else:
        term_status = "gap"
    term_findings = [
        ("Matched direction terminology: " + ", ".join(matched_terms[:12]) + ".") if matched_terms else "No direction terminology is currently reflected in the resume text.",
    ]
    if missing_terms:
        term_findings.append("Terminology not yet evidenced (never inserted without real experience): " + ", ".join(missing_terms[:12]) + ".")
    area_terms = _area(
        "terminology_alignment", "Industry terminology & role alignment", term_status,
        "Alignment of resume language with the selected career direction's terminology.", term_findings,
    )

    areas = [
        area_positioning, area_technical, area_transferable, area_tools, area_integration,
        area_validation, area_leadership, area_quantifiable, area_missing, area_terms,
    ]
    total_target = len(required) + len(preferred)
    if total_target:
        score = round(100.0 * (len(evidenced) + 0.5 * len(bridges)) / total_target, 1)
        if score >= 75:
            align_status = "strong"
        elif score >= 40:
            align_status = "developing"
        else:
            align_status = "gap"
        align_summary = (
            f"{len(evidenced)} of {total_target} target skill(s) evidenced, {len(bridges)} transferable bridge(s), "
            f"{len(gaps)} development gap(s) and {len(confirmation)} skill(s) awaiting confirmation."
        )
    else:
        score = None
        align_status = "developing"
        align_summary = "Custom career direction with no structured role-profile skills; assessment focuses on positioning, evidence strength and terminology alignment."
    overall = {
        "score": score,
        "status": align_status,
        "summary": align_summary,
        "evidenced_skills": len(evidenced),
        "confirmation_skills": len(confirmation),
        "transferable_bridges": len(bridges),
        "development_gaps": len(gaps),
        "total_target_skills": total_target,
    }
    strengths = {
        "technical_strengths": [
            {"skill": e["skill"], "status": e["status"], "importance": e["importance"], "evidence": _entry_evidence(e["entry"])}
            for e in evidenced
        ],
        "transferable_experience": [
            {
                "skill": b["skill"],
                "from": ((b.get("bridges") or [{}])[0]).get("from_skill"),
                "why": ((b.get("bridges") or [{}])[0]).get("why"),
                "strength": ((b.get("bridges") or [{}])[0]).get("strength"),
                "importance": b["importance"],
            }
            for b in bridges
        ],
        "evidenced_tools": evidenced_tools,
        "role_count": len(roles),
        "bullet_count": bullet_count,
        "quantified_bullet_count": quantified_total,
    }
    return overall, {"areas": areas, "strengths": strengths}


def _proposal_title(proposal: dict[str, Any]) -> str:
    ctype = proposal["change_type"]
    if ctype == "rewrite_summary":
        return "Career-focused professional summary"
    if ctype == "rewrite_bullet":
        return f"Strengthen bullet · {proposal.get('target_label') or 'Experience'}"
    if ctype == "add_skill":
        return f"Add evidenced skill: {proposal['proposed_text']}"
    if ctype == "confirm_skill":
        return f"Confirm inferred skill: {proposal['proposed_text']}"
    return proposal.get("target_label") or ctype


def generate_master_improvements(user_id: str, payload: MasterImprovementRequest | None = None) -> dict[str, Any]:
    """Assess the active career-targeted master resume and create reviewable proposals."""
    db = get_db()
    master = _require_master_row(user_id)
    data = _payload_dict(payload)
    direction: dict[str, Any] | None = None
    if any(str(data.get(k) or "").strip() for k in ("industry_id", "role", "custom_label")):
        direction = resolve_career_direction(data)
        direction["updated_at"] = utcnow()
        db.execute(
            "UPDATE resumes SET master_direction_json = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (json_dumps(direction), utcnow(), master["id"], user_id),
        )
    else:
        direction = _direction_from_row(master)
    if not direction:
        raise ValidationError("Select a career direction before analyzing your master resume.")
    if not master.get("active_version_id"):
        raise ValidationError("Your master resume has no active version yet. Upload or build a master resume first.")

    base = get_active_content(user_id, master["id"], master["active_version_id"])
    content = copy.deepcopy(base["content"] or {})
    raw_text = base.get("raw_text") or ""
    inventory = get_skill_inventory(user_id)
    required, preferred = _target_skills(direction)
    aliases = list(dict.fromkeys([direction.get("industry_id") and direction.get("industry_name") or "", *required, *preferred]))
    direction_target = {
        "label": direction["label"],
        "role": direction.get("role"),
        "industry_id": direction.get("industry_id"),
        "industry_name": direction.get("industry_name"),
        "skills": list(dict.fromkeys([*required, *preferred])),
        "required_skills": required,
        "preferred_skills": preferred,
        "tools": direction.get("tools") or [],
        "certifications": direction.get("certifications") or [],
        "keywords": direction.get("keywords") or [],
    }
    evidenced, confirmation_skills, bridges, gaps = _classify_target_skills(required, preferred, inventory)

    proposals: list[dict[str, Any]] = []

    def add_proposal(
        change_type: str,
        section: str,
        target_path: str,
        target_label: str | None,
        original_text: str,
        proposed_text: str,
        rationale: str,
        review_category: str = "supported",
        evidence: list[str] | None = None,
        grounding: dict[str, Any] | None = None,
        generated_by: str = "builtin",
    ) -> None:
        proposals.append({
            "change_type": change_type,
            "section": section,
            "target_path": target_path,
            "target_label": target_label,
            "original_text": original_text,
            "proposed_text": proposed_text,
            "rationale": rationale,
            "review_category": "confirmation" if review_category == "confirmation" else "supported",
            "evidence": evidence or [],
            "grounding": grounding,
            "generated_by": generated_by,
        })

    # 1. Career-focused summary rewrite (supported)
    original_summary = ((content.get("summary") or {}).get("text") if isinstance(content.get("summary"), dict) else "") or ""
    supported_names = [e["skill"] for e in evidenced]
    deterministic_summary = _rewrite_master_summary(content, direction_target, supported_names)
    if deterministic_summary.strip() != original_summary.strip():
        role_count = len([r for r in (content.get("experience") or []) if r.get("title") or r.get("employer")])
        listed_count = len([i for i in (content.get("skills") or []) if i.get("origin") == "listed"])
        derived_facts = " ".join(str(x) for x in [(content.get("stats") or {}).get("total_experience_years"), role_count, len(supported_names), listed_count] if x is not None)
        add_proposal(
            "rewrite_summary", "summary", "summary", "Professional Summary", original_summary, deterministic_summary,
            "Career-focused summary built only from facts already in your resume plus your selected career direction; it avoids job-specific wording and does not add unsupported skills or metrics.",
            evidence=[e for e in [original_summary[:220]] if e] or ["Generated from your resume's evidenced facts and selected career direction."],
            grounding=studio_service._grounding_check(deterministic_summary, [raw_text, original_summary, derived_facts]),
        )

    # 2. Deterministic bullet clarity rewrites (supported, never removals/compression)
    bullet_refs: list[tuple[int, int, str, str]] = []
    for r_idx, role in enumerate(content.get("experience") or []):
        for b_idx, bullet in enumerate(role.get("bullets") or []):
            text = (bullet.get("text") or "").strip()
            if text:
                bullet_refs.append((r_idx, b_idx, text, role.get("title") or role.get("employer") or "role"))
    rewrite_count = 0
    for r_idx, b_idx, text, role_title in bullet_refs:
        if rewrite_count >= 5:
            break
        fixed = studio_service.rewrite_bullet_deterministic(text)
        if not fixed:
            continue
        new_text, rationale = fixed
        add_proposal(
            "rewrite_bullet", "experience", f"experience.{r_idx}.bullets.{b_idx}", f"{role_title} — bullet {b_idx + 1}", text, new_text,
            rationale + " Facts and metrics are unchanged; this is a clarity improvement, not job-specific compression. Full professional history is preserved.",
            evidence=[f"Original bullet: {text[:240]}"], grounding=studio_service._grounding_check(new_text, [text]),
        )
        rewrite_count += 1

    # 3. Add target skills supported by existing resume/profile/verified evidence
    existing_names: set[str] = set()
    existing_canonical: set[str] = set()
    for item in (content.get("skills") or []) + (content.get("tools") or []):
        existing_names.add(str(item.get("name") or "").lower())
        canonical = item.get("canonical") or resolve_skill(str(item.get("name") or ""))
        if canonical:
            existing_canonical.add(str(canonical).lower())
    supported_adds = 0
    for ev in evidenced:
        skill = ev["skill"]
        if skill.lower() in existing_names or skill.lower() in existing_canonical:
            continue
        sdef = SKILLS.get(skill)
        entry = ev["entry"]
        is_tool = bool((sdef and sdef.kind in ("tool", "technology")) or entry.get("is_tool"))
        level = "tools" if is_tool else "skills"
        category = FAMILY_LABELS.get(sdef.family, "Skills") if sdef else (entry.get("family_label") or "Skills")
        evidence_text = _entry_evidence(entry)
        add_proposal(
            "add_skill", "skills", f"{level}.add", category, "", skill,
            f"Add '{skill}' to your skills section because your existing resume/profile/verified evidence supports it ({evidence_text[:160]}). It is relevant to {direction['label']}.",
            evidence=[evidence_text[:260]],
            grounding={"passed": True, "new_numbers": [], "note": "No new claims: skill is supported by existing evidence."},
        )
        existing_names.add(skill.lower())
        existing_canonical.add(skill.lower())
        supported_adds += 1
        if supported_adds >= 6:
            break

    # 4. Inferred target skills need explicit user confirmation
    confirmation_names: list[str] = []
    for conf in confirmation_skills:
        skill = conf["skill"]
        entry = conf["entry"]
        found_section = ""
        found_item: dict[str, Any] | None = None
        for key in ("skills", "tools"):
            for item in content.get(key) or []:
                names = {str(item.get("name") or "").lower(), str(item.get("canonical") or "").lower()}
                resolved = (resolve_skill(str(item.get("name") or "")) or "").lower()
                if skill.lower() in names or (resolved and resolved == skill.lower()):
                    found_section = key
                    found_item = item
                    break
            if found_item is not None:
                break
        if found_item is None:
            continue
        if found_item.get("origin") == "listed" and found_item.get("verification_status") == "explicit":
            continue
        evidence_text = _entry_evidence(entry)
        add_proposal(
            "confirm_skill", found_section or "skills", f"{found_section or 'skills'}.confirm", found_item.get("category") or "Skills",
            str(found_item.get("source_excerpt") or found_item.get("name") or ""), skill,
            f"'{skill}' appears in your resume only as an inferred skill from experience. Confirm it only if you have genuine hands-on experience; accepting marks it explicit, rejecting leaves it unconfirmed.",
            review_category="confirmation", evidence=[evidence_text[:260]],
            grounding={"passed": True, "new_numbers": [], "needs_confirmation": True, "note": "Promotes an inferred skill only after explicit user confirmation."},
        )
        confirmation_names.append(skill)
        if len(confirmation_names) >= 6:
            break

    # 5. Confirmation prompts (never auto-applied)
    prompts: list[dict[str, Any]] = []
    uncertain_roles = [
        f"{r.get('title') or 'Role'} at {r.get('employer')}" if r.get("employer") else (r.get("title") or "Role")
        for r in (content.get("experience") or []) if r.get("verification_status") == "needs_confirmation"
    ]
    if uncertain_roles:
        prompts.append({
            "kind": "role_confirmation",
            "title": "Confirm uncertain role details",
            "detail": "The parser could not fully confirm these roles: " + "; ".join(uncertain_roles[:4]) + ". Review them before relying on the extracted details.",
        })
    quantified_count = sum(1 for b in bullet_refs if extract_metrics(b[2]))
    if bullet_refs and quantified_count / len(bullet_refs) < 0.3:
        prompts.append({
            "kind": "metrics_confirmation",
            "title": "Confirm measurable outcomes",
            "detail": f"Only {quantified_count} of {len(bullet_refs)} experience bullet(s) include a measurable result. Add real metrics where you know them; Futurionyx will not invent numbers.",
        })
    if confirmation_names:
        prompts.append({
            "kind": "skill_confirmation",
            "title": "Confirm inferred skills before claiming them",
            "detail": "These target skills were inferred from your resume text but not listed explicitly: " + ", ".join(confirmation_names) + ". Confirm only the ones you can genuinely defend using the confirmation changes below.",
        })
    if bridges:
        prompts.append({
            "kind": "transferable_depth_confirmation",
            "title": "Confirm the real depth of transferable bridges",
            "detail": "Your background has transferable foundations for " + ", ".join(b["skill"] for b in bridges[:5]) + ". Describe only the aspects you have genuinely performed; transferable exposure is not the same as hands-on expertise.",
        })

    # 6. Improvement notes
    notes: list[str] = [
        "Career-targeted master resume mode preserves your comprehensive professional history: no job-description tailoring or bullet removal/compression is proposed.",
        "Nothing changes until you accept proposals and choose Generate updated master resume. Accepted changes are saved as a new version; previous versions remain intact.",
    ]
    if gaps:
        notes.append(
            f"{len(gaps)} target skill(s) are not evidenced and were deliberately NOT added: {', '.join(g['skill'] for g in gaps[:8])}. Treat them as development areas before claiming them."
        )
    if confirmation_names:
        notes.append(f"{len(confirmation_names)} inferred target skill(s) require your explicit confirmation before they can be marked explicit.")
    if not proposals:
        notes.append("There are no evidence-supported wording edits to propose for this base version; review the confirmation items and development gaps below. You can still upload an updated resume or add verified evidence and re-run the assessment.")

    overall, evaluation = _build_evaluation(
        content, raw_text, direction_target, evidenced, confirmation_skills, bridges, gaps, required, preferred,
    )
    technical_strengths = evaluation["strengths"]["technical_strengths"]
    transferable_strengths = evaluation["strengths"]["transferable_experience"]

    # Development gaps include missing target skills, missing representative tools and optional certifications.
    gap_items: list[dict[str, Any]] = []
    for g in gaps:
        gap_items.append({
            "kind": "skill_gap",
            "skill": g["skill"],
            "title": g["skill"],
            "importance": g["importance"],
            "detail": g["note"],
        })
    evidenced_tool_pool = [t.lower() for t in (evaluation["strengths"].get("evidenced_tools") or [])]
    raw_lower = raw_text.lower()
    for tool_name in direction.get("tools") or []:
        if tool_name.lower() in raw_lower or any(tool_name.lower() in t for t in evidenced_tool_pool):
            continue
        gap_items.append({
            "kind": "tool_gap",
            "skill": tool_name,
            "title": tool_name,
            "importance": "advantage",
            "detail": "Representative tool/technology for this direction that is not yet evidenced in your resume. Gain genuine experience before listing it.",
        })
    certification_opportunities: list[str] = []
    cert_corpus = raw_lower + " " + " ".join(str(c.get("name") or "").lower() for c in (content.get("certifications") or []))
    for cert in direction.get("certifications") or []:
        if cert.lower() not in cert_corpus:
            certification_opportunities.append(cert)

    # Persist change set + proposals
    now = utcnow()
    set_id = new_id("cset")
    title = f"Master resume improvement: {direction['label']}"[:160]
    keyword_gaps = [{"skill": g["skill"], "reason": g["reason"], "note": g["note"]} for g in gaps]
    db.execute(
        "INSERT INTO resume_change_sets (id, user_id, resume_id, base_version_id, target_type, target_label, target_json, title, generated_by, keyword_gaps_json, notes_json, improvement_json, applied_version_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'career_direction', ?, ?, ?, 'builtin', ?, ?, NULL, NULL, ?, ?)",
        (
            set_id, user_id, base["resume_id"], base["version_id"], direction["label"], json_dumps(direction_target),
            title, json_dumps(keyword_gaps), json_dumps(notes), now, now,
        ),
    )
    inserted: list[dict[str, Any]] = []
    for idx, p in enumerate(proposals):
        change_id = new_id("chg")
        grounding_json = json_dumps(p["grounding"]) if p.get("grounding") else None
        db.execute(
            "INSERT INTO resume_changes (id, user_id, change_set_id, order_index, change_type, section, target_path, target_label, original_text, proposed_text, generated_text, rationale, evidence_json, status, review_category, edited, grounding_json, generated_grounding_json, generated_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?, 0, ?, ?, ?, ?)",
            (
                change_id, user_id, set_id, idx, p["change_type"], p["section"], p["target_path"], p["target_label"],
                p["original_text"], p["proposed_text"], p["proposed_text"], p["rationale"], json_dumps(p["evidence"]),
                p["review_category"], grounding_json, grounding_json, p["generated_by"], now,
            ),
        )
        inserted.append({"id": change_id, "proposal": p})

    supported_items = []
    confirmation_items = []
    for row in inserted:
        p = row["proposal"]
        item = {
            "change_id": row["id"],
            "change_type": p["change_type"],
            "title": _proposal_title(p),
            "detail": p["rationale"],
            "target_label": p.get("target_label"),
            "proposed_text": p["proposed_text"],
            "evidence": p.get("evidence") or [],
        }
        if p["review_category"] == "confirmation":
            confirmation_items.append(item)
        else:
            supported_items.append(item)

    improvement = {
        "direction": direction_target,
        "base_version_id": base["version_id"],
        "generated_at": now,
        "overall_alignment": overall,
        "evaluation": evaluation,
        "strengths": evaluation["strengths"],
        "technical_strengths": technical_strengths,
        "transferable_experience": transferable_strengths,
        "categories": {
            "supported": {
                "label": "Evidence-supported improvements",
                "description": "Grounded edits supported by your existing resume, verified profile or evidence bank. Review, edit, accept or reject before generating a new master version.",
                "items": supported_items,
                "change_count": len(supported_items),
            },
            "needs_confirmation": {
                "label": "Improvements requiring your confirmation",
                "description": "Potentially valuable claims that are ambiguous or only inferred. Nothing here is treated as confirmed expertise until you explicitly accept it; prompts are guidance only and never edit the resume.",
                "items": confirmation_items,
                "prompts": prompts,
                "change_count": len(confirmation_items),
            },
            "development_gaps": {
                "label": "Career development gaps",
                "description": "Skills, tools or credentials to develop through genuine experience or learning. They are never inserted as existing expertise.",
                "items": gap_items,
                "certification_opportunities": certification_opportunities,
            },
        },
        "notes": notes,
    }
    db.execute(
        "UPDATE resume_change_sets SET improvement_json = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (json_dumps(improvement), utcnow(), set_id, user_id),
    )
    log_activity(
        user_id,
        "master_improvement_generated",
        f"Master resume assessment generated for {direction['label']}",
        f"{len(proposals)} reviewable proposal(s) · {len(evidenced)} evidenced target skill(s) · {len(bridges)} transferable bridge(s) · {len(gaps)} development gap(s) · base version v{base['version_number']}.",
        "resume",
        master["id"],
    )
    detail = studio_service.get_change_set_detail(user_id, set_id)
    detail["base_content_quality"] = base.get("quality")
    return detail
