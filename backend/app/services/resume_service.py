"""Resume document service: uploads, versions, master resume, import/export."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..core.utils import (
    AppError,
    NotFoundError,
    ValidationError,
    clean_text,
    json_dumps,
    json_loads,
    new_id,
    parse_date_range,
    utcnow,
)
from ..db import get_db, log_activity
from ..schemas import ProfilePayload
from .documents.exporter import build_docx, build_pdf, render_resume_text
from .documents.parsers import DocumentParseError, parse_document
from .evidence_service import get_active_resume_version, get_skill_inventory, sync_resume_evidence
from .profile_service import get_profile_data, import_profile_from_resume as _import_profile, save_profile_data
from .resume.extractor import extract_resume
from .resume.quality import analyze_quality
from .resume.taxonomy import (
    FAMILY_LABELS,
    SKILLS,
    extract_metrics,
    find_skills,
    is_tool_skill,
    resolve_skill,
)


def _safe_user_dir(user_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", user_id)[:64] or "user"


def _safe_filename(value: str, fallback: str = "resume") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", value or "").strip(" .")
    cleaned = re.sub(r"\s+", "_", cleaned)
    return (cleaned or fallback)[:80]


def _display_filename(user_id: str, name: str, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9 _-]+", "", name or "").strip() or "Resume"
    return f"{base[:60].replace(' ', '_')}.{ext}"


def _version_row_to_summary(row: dict[str, Any]) -> dict[str, Any]:
    quality = json_loads(row.get("quality_json"), {}) or {}
    extracted = json_loads(row.get("extracted_json"), {}) or {}
    return {
        "id": row["id"],
        "resume_id": row["resume_id"],
        "version_number": row["version_number"],
        "label": row["label"],
        "source": row["source"],
        "original_filename": row["original_filename"],
        "file_type": row["file_type"],
        "file_size": row["file_size"],
        "base_version_id": row["base_version_id"],
        "generation_meta": json_loads(row.get("generation_meta_json"), None),
        "created_at": row["created_at"],
        "quality_score": quality.get("score"),
        "quality_grade": quality.get("grade"),
        "stats": extracted.get("stats", {}),
    }


def _create_version_record(
    user_id: str,
    resume_id: str,
    *,
    label: str,
    source: str,
    raw_text: str,
    extracted: dict[str, Any],
    quality: dict[str, Any],
    original_filename: str | None = None,
    file_type: str | None = None,
    file_path: str | None = None,
    file_size: int | None = None,
    checksum: str | None = None,
    base_version_id: str | None = None,
    generation_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    db = get_db()
    now = utcnow()
    version_id = new_id("ver")
    existing = db.query_one("SELECT COALESCE(MAX(version_number), 0) AS n FROM resume_versions WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
    version_number = int(existing["n"]) + 1 if existing else 1
    db.execute(
        "INSERT INTO resume_versions (id, resume_id, user_id, version_number, label, source, original_filename, file_type, file_path, file_size, "
        "checksum, raw_text, extracted_json, quality_json, base_version_id, generation_meta_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            version_id, resume_id, user_id, version_number, label, source, original_filename, file_type, file_path, file_size,
            checksum, raw_text, json_dumps(extracted), json_dumps(quality), base_version_id,
            json_dumps(generation_meta) if generation_meta else None, now,
        ),
    )
    db.execute(
        "INSERT INTO quality_reports (id, user_id, resume_id, version_id, score, grade, report_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (new_id("qr"), user_id, resume_id, version_id, float(quality.get("score", 0)), str(quality.get("grade", "F")), json_dumps(quality), now),
    )
    return db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (version_id, user_id))  # type: ignore[return-value]


# --------------------------------------------------------------------------- #
# Upload pipeline
# --------------------------------------------------------------------------- #
def create_resume_from_upload(user_id: str, filename: str, data: bytes, title: str | None = None) -> dict[str, Any]:
    settings = get_settings()
    settings.ensure_dirs()
    display_filename = Path(filename or "resume").name[:200]
    parsed = parse_document(data, display_filename, max_bytes=settings.max_upload_bytes, max_chars=settings.max_text_chars)
    extracted = extract_resume(parsed.text)
    quality = analyze_quality(extracted, parsed.text)
    db = get_db()
    resume_id = new_id("res")
    version_id = new_id("ver")
    now = utcnow()
    rel_path = f"uploads/{_safe_user_dir(user_id)}/{version_id}.{parsed.file_type}"
    abs_path = settings.data_dir / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(data)
    checksum = hashlib.sha256(data).hexdigest()
    has_any = db.query_one("SELECT COUNT(*) AS c FROM resumes WHERE user_id = ?", (user_id,))["c"] > 0
    is_master = 0 if has_any else 1
    clean_title = (title or "").strip() or re.sub(r"[_]+", " ", Path(display_filename).stem).strip() or "My Resume"
    try:
        db.execute(
            "INSERT INTO resumes (id, user_id, title, is_master, active_version_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (resume_id, user_id, clean_title[:120], is_master, version_id, now, now),
        )
        db.execute(
            "INSERT INTO resume_versions (id, resume_id, user_id, version_number, label, source, original_filename, file_type, file_path, file_size, "
            "checksum, raw_text, extracted_json, quality_json, base_version_id, generation_meta_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'upload', ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?)",
            (
                version_id, resume_id, user_id, 1, "Original upload", display_filename, parsed.file_type, rel_path, len(data),
                checksum, parsed.text, json_dumps(extracted), json_dumps(quality), now,
            ),
        )
        db.execute(
            "INSERT INTO quality_reports (id, user_id, resume_id, version_id, score, grade, report_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (new_id("qr"), user_id, resume_id, version_id, float(quality["score"]), quality["grade"], json_dumps(quality), now),
        )
    except Exception:
        abs_path.unlink(missing_ok=True)
        db.execute("DELETE FROM resume_versions WHERE id = ? AND user_id = ?", (version_id, user_id))
        db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))
        raise
    if is_master:
        sync_resume_evidence(user_id, resume_id, version_id, extracted)
    db.execute("UPDATE resumes SET active_version_id = ? WHERE id = ? AND user_id = ?", (version_id, resume_id, user_id))
    log_activity(
        user_id, "resume_uploaded", f"Resume uploaded: {clean_title}",
        f"{display_filename} · quality score {quality['score']} ({quality['grade']}) · {extracted['stats']['role_count']} role(s), {extracted['stats']['bullet_count']} bullet(s).",
        "resume", resume_id,
    )
    detail = get_resume_detail(user_id, resume_id)
    detail["warnings"] = parsed.warnings + extracted.get("extraction_notes", [])
    return detail


def create_resume_from_profile(user_id: str, title: str | None = None) -> dict[str, Any]:
    profile = get_profile_data(user_id)
    evidence = get_db().query(
        "SELECT * FROM evidence_items WHERE user_id = ? AND source_type IN ('discovery', 'manual') AND verification_status = 'verified' ORDER BY created_at",
        (user_id,),
    )
    has_content = bool(
        profile.get("full_name") or profile.get("summary") or profile.get("work_experience")
        or profile.get("technical_skills") or profile.get("nontechnical_skills") or evidence
    )
    if not has_content:
        raise ValidationError("Your profile is empty. Upload a resume or complete your profile first, then build a master resume.")
    content = content_from_profile(profile, evidence)
    raw_text = render_resume_text(content)
    quality = analyze_quality(content, raw_text)
    extracted = content  # content already uses the canonical extracted schema
    db = get_db()
    resume_id = new_id("res")
    now = utcnow()
    has_any = db.query_one("SELECT COUNT(*) AS c FROM resumes WHERE user_id = ?", (user_id,))["c"] > 0
    is_master = 0 if has_any else 1
    clean_title = (title or "").strip() or "Master Resume (from profile)"
    db.execute(
        "INSERT INTO resumes (id, user_id, title, is_master, active_version_id, created_at, updated_at) VALUES (?, ?, ?, ?, NULL, ?, ?)",
        (resume_id, user_id, clean_title[:120], is_master, now, now),
    )
    row = _create_version_record(
        user_id, resume_id, label="Built from profile", source="profile", raw_text=raw_text,
        extracted=extracted, quality=quality, generation_meta={"origin": "profile"},
    )
    db.execute("UPDATE resumes SET active_version_id = ?, updated_at = ? WHERE id = ? AND user_id = ?", (row["id"], now, resume_id, user_id))
    if is_master:
        sync_resume_evidence(user_id, resume_id, row["id"], extracted)
    log_activity(user_id, "resume_created", f"Resume built from profile: {clean_title}", f"Quality score {quality['score']} ({quality['grade']}).", "resume", resume_id)
    return get_resume_detail(user_id, resume_id)


def content_from_profile(profile: dict[str, Any], evidence_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Build canonical resume content from profile fields and verified evidence only."""
    def f(value: Any, evidence: str | None = None, confidence: float = 0.95) -> dict[str, Any]:
        v = str(value or "").strip() or None
        return {"value": v, "evidence": evidence, "verification_status": "explicit" if v else "missing", "confidence": confidence if v else 0.0}

    contact = {
        "name": f(profile.get("full_name"), "From profile"),
        "email": f(profile.get("email"), "From profile"),
        "phone": f(profile.get("phone"), "From profile"),
        "linkedin": f(profile.get("linkedin_url"), "From profile"),
        "location": f(profile.get("location"), "From profile"),
        "websites": [profile["website"]] if profile.get("website") else [],
        "raw_header": "",
        "first_lines": [],
    }
    summary_text = str(profile.get("summary") or "").strip()
    summary = {"text": summary_text, "source_section": "Summary", "source_excerpt": summary_text[:600], "verification_status": "explicit", "confidence": 0.9, "word_count": len(summary_text.split())} if summary_text else None

    skills: list[dict[str, Any]] = []
    tools: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_skill(raw: str, category: str, status: str = "explicit", origin: str = "listed", excerpt: str = "From profile") -> None:
        raw = (raw or "").strip()
        if not raw or raw.lower() in seen:
            return
        seen.add(raw.lower())
        canonical = resolve_skill(raw) or raw
        is_tool = is_tool_skill(canonical) if canonical in SKILLS else False
        if category == "Tools & Technologies":
            is_tool = True
        record = {
            "name": raw, "canonical": canonical, "category": category,
            "family": SKILLS[canonical].family if canonical in SKILLS else None,
            "kind": "tool" if is_tool else "skill", "source_section": "Profile",
            "source_excerpt": excerpt[:300], "verification_status": status,
            "confidence": 0.95 if status == "explicit" else 0.8, "origin": origin,
        }
        (tools if is_tool else skills).append(record)

    for raw in profile.get("technical_skills") or []:
        add_skill(raw, "Technical Skills")
    for raw in profile.get("nontechnical_skills") or []:
        add_skill(raw, "Non-technical Skills")
    for raw in profile.get("skills") or []:
        add_skill(raw, "Skills")
    for row in evidence_rows or []:
        for raw in json_loads(row["skills_json"], []) or []:
            canonical = resolve_skill(raw)
            category = FAMILY_LABELS.get(SKILLS[canonical].family, "Evidence-Based Skills") if canonical in SKILLS else "Evidence-Based Skills"
            add_skill(raw, category, status="explicit", origin="evidence", excerpt=row["statement"])
        for raw in json_loads(row["tools_json"], []) or []:
            add_skill(raw, "Tools & Technologies", status="explicit", origin="evidence", excerpt=row["statement"])

    experience: list[dict[str, Any]] = []
    for role in profile.get("work_experience") or []:
        employer = str(role.get("employer") or "").strip()
        title = str(role.get("title") or "").strip()
        if not (employer or title):
            continue
        start = str(role.get("start_date") or "").strip()
        end = "Present" if role.get("is_current") else str(role.get("end_date") or "").strip()
        date_info = parse_date_range(f"{start} – {end or 'Present'}") if start else None
        if start and not date_info:
            # tolerate plain year strings
            date_info = parse_date_range(f"{start} – {end or 'Present'}") if re.search(r"(19|20)\d{2}", start) else None
        bullets = []
        for text in role.get("bullets") or []:
            clean = clean_text(str(text))
            if not clean:
                continue
            metrics = extract_metrics(clean)
            bullets.append({"text": clean, "source_excerpt": clean[:400], "assignment": None, "has_metric": bool(metrics), "metric_texts": metrics})
        header_text = " | ".join(b for b in [title, employer, role.get("location") or ""] if b)
        experience.append({
            "employer": employer or None,
            "location": str(role.get("location") or "").strip() or None,
            "title": title or None,
            "start_date": date_info.get("start_date") if date_info else (start or None),
            "end_date": date_info.get("end_date") if date_info else (end or None),
            "is_current": bool(date_info.get("is_current")) if date_info else bool(role.get("is_current")),
            "start_year": date_info.get("start_year") if date_info else None,
            "start_month": date_info.get("start_month") if date_info else None,
            "end_year": date_info.get("end_year") if date_info else None,
            "end_month": date_info.get("end_month") if date_info else None,
            "assignments": [],
            "bullets": bullets,
            "notes": [],
            "context": str(role.get("summary") or "").strip() or None,
            "source_excerpt": header_text[:400],
            "verification_status": "explicit" if (employer and title and date_info) else "needs_confirmation",
            "confidence": 0.9 if (employer and title and date_info) else 0.7,
        })

    education = []
    for edu in profile.get("education") or []:
        if not (edu.get("degree") or edu.get("institution")):
            continue
        sec = " | ".join(b for b in [edu.get("degree"), edu.get("institution"), edu.get("location"), edu.get("year")] if b)
        education.append({
            "degree": str(edu.get("degree") or "").strip() or None,
            "institution": str(edu.get("institution") or "").strip() or None,
            "location": str(edu.get("location") or "").strip() or None,
            "year": str(edu.get("year") or "").strip() or None,
            "source_section": "Education", "source_excerpt": sec[:400],
            "verification_status": "explicit" if (edu.get("degree") and edu.get("institution")) else "needs_confirmation",
            "confidence": 0.9 if (edu.get("degree") and edu.get("institution")) else 0.7,
        })
    certifications = []
    for cert in profile.get("certifications") or []:
        name = str(cert.get("name") or "").strip()
        if not name:
            continue
        certifications.append({
            "name": name, "issuer": str(cert.get("issuer") or "").strip() or None, "year": str(cert.get("year") or "").strip() or None,
            "source_section": "Certifications", "source_excerpt": " | ".join(b for b in [name, cert.get("issuer"), cert.get("year")] if b)[:300],
            "verification_status": "explicit", "confidence": 0.9,
        })

    additional: list[dict[str, Any]] = []
    if evidence_rows:
        lines = []
        for row in evidence_rows:
            if row["category"] in ("achievement", "experience", "project", "responsibility", "metric", "result"):
                statement = row["statement"].strip()
                if statement:
                    lines.append(f"• {statement}")
        if lines:
            additional.append({"heading": "Selected Experience & Achievements", "text": "\n".join(lines)})

    accomplishments = []
    for r_idx, role in enumerate(experience):
        for b_idx, bullet in enumerate(role["bullets"]):
            if bullet["has_metric"]:
                accomplishments.append({"text": bullet["text"], "metric_texts": bullet["metric_texts"], "source_section": f"Experience — {role.get('employer') or role.get('title') or 'role'}", "role_index": r_idx, "bullet_index": b_idx, "verification_status": "explicit"})

    sections = []
    if summary:
        sections.append({"canonical": "summary", "heading": "Professional Summary", "text": summary_text})
    if skills or tools:
        sections.append({"canonical": "skills", "heading": "Skills & Tools", "text": ""})
    if experience:
        sections.append({"canonical": "experience", "heading": "Professional Experience", "text": ""})
    if education:
        sections.append({"canonical": "education", "heading": "Education", "text": ""})
    if certifications:
        sections.append({"canonical": "certifications", "heading": "Certifications", "text": ""})
    missing = []
    if not summary:
        missing.append("summary")
    if not (skills or tools):
        missing.append("skills")
    if not experience:
        missing.append("experience")
    if not education:
        missing.append("education")
    if not certifications:
        missing.append("certifications")
    missing.append("projects")

    from ..core.utils import total_experience_years
    bullet_count = sum(len(r["bullets"]) for r in experience)
    quantified = sum(1 for r in experience for b in r["bullets"] if b["has_metric"])
    return {
        "schema_version": 1,
        "source_text_chars": len(summary_text),
        "contact": contact,
        "summary": summary,
        "skills": skills,
        "tools": tools,
        "experience": experience,
        "education": education,
        "certifications": certifications,
        "projects": [],
        "additional_sections": additional,
        "sections": sections,
        "section_texts": {"summary": summary_text} if summary else {},
        "missing_sections": missing,
        "accomplishments": accomplishments,
        "stats": {
            "bullet_count": bullet_count, "quantified_bullet_count": quantified, "role_count": len(experience),
            "skill_count": len(skills), "tool_count": len(tools),
            "explicit_skill_count": len(skills) + len(tools), "inferred_skill_count": 0,
            "education_count": len(education), "certification_count": len(certifications), "project_count": 0,
            "total_experience_years": total_experience_years(experience), "accomplishment_count": len(accomplishments),
        },
        "extraction_notes": ["This resume was built from your profile and verified evidence bank — no AI-generated claims were added."],
        "built_from": "profile",
    }


# --------------------------------------------------------------------------- #
# Read / manage
# --------------------------------------------------------------------------- #
def list_resumes(user_id: str) -> list[dict[str, Any]]:
    db = get_db()
    resumes = db.query("SELECT * FROM resumes WHERE user_id = ? ORDER BY is_master DESC, updated_at DESC", (user_id,))
    out: list[dict[str, Any]] = []
    for r in resumes:
        versions = db.query("SELECT * FROM resume_versions WHERE user_id = ? AND resume_id = ? ORDER BY version_number DESC", (user_id, r["id"]))
        summaries = [_version_row_to_summary(v) for v in versions]
        active = next((s for s in summaries if s["id"] == r["active_version_id"]), summaries[0] if summaries else None)
        out.append({
            "id": r["id"], "title": r["title"], "is_master": bool(r["is_master"]),
            "active_version_id": r["active_version_id"], "career_direction": json_loads(r.get("master_direction_json"), None),
            "created_at": r["created_at"], "updated_at": r["updated_at"],
            "version_count": len(summaries), "active_version": active,
            "versions": summaries,
            "latest_quality_score": active["quality_score"] if active else None,
            "latest_quality_grade": active["quality_grade"] if active else None,
        })
    return out


def _get_resume_row(user_id: str, resume_id: str) -> dict[str, Any]:
    row = get_db().query_one("SELECT * FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))
    if not row:
        raise NotFoundError("Resume not found.")
    return row


def _get_version_row(user_id: str, resume_id: str, version_id: str) -> dict[str, Any]:
    row = get_db().query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ? AND resume_id = ?", (version_id, user_id, resume_id))
    if not row:
        raise NotFoundError("Resume version not found.")
    return row


def get_resume_detail(user_id: str, resume_id: str) -> dict[str, Any]:
    db = get_db()
    r = _get_resume_row(user_id, resume_id)
    versions = db.query("SELECT * FROM resume_versions WHERE user_id = ? AND resume_id = ? ORDER BY version_number DESC", (user_id, resume_id))
    return {
        "id": r["id"], "title": r["title"], "is_master": bool(r["is_master"]),
        "active_version_id": r["active_version_id"], "career_direction": json_loads(r.get("master_direction_json"), None),
        "created_at": r["created_at"], "updated_at": r["updated_at"],
        "versions": [_version_row_to_summary(v) for v in versions],
    }


def get_version_detail(user_id: str, resume_id: str, version_id: str) -> dict[str, Any]:
    row = _get_version_row(user_id, resume_id, version_id)
    r = _get_resume_row(user_id, resume_id)
    return {
        **_version_row_to_summary(row),
        "is_active": r["active_version_id"] == version_id,
        "is_master_resume": bool(r["is_master"]),
        "resume_title": r["title"],
        "raw_text": row["raw_text"],
        "extracted": json_loads(row["extracted_json"], {}) or {},
        "quality": json_loads(row["quality_json"], {}) or {},
        "has_file": bool(row["file_path"]),
    }


def set_active_version(user_id: str, resume_id: str, version_id: str) -> dict[str, Any]:
    db = get_db()
    _get_resume_row(user_id, resume_id)
    row = _get_version_row(user_id, resume_id, version_id)
    db.execute("UPDATE resumes SET active_version_id = ?, updated_at = ? WHERE id = ? AND user_id = ?", (version_id, utcnow(), resume_id, user_id))
    if db.query_one("SELECT is_master FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))["is_master"]:
        sync_resume_evidence(user_id, resume_id, version_id, json_loads(row["extracted_json"], {}) or {})
    log_activity(user_id, "resume_version_activated", "Resume version activated", f"Version {row['version_number']}: {row['label']}", "resume", resume_id)
    return get_version_detail(user_id, resume_id, version_id)


def set_master_resume(user_id: str, resume_id: str) -> dict[str, Any]:
    db = get_db()
    _get_resume_row(user_id, resume_id)
    now = utcnow()
    db.execute("UPDATE resumes SET is_master = 0 WHERE user_id = ?", (user_id,))
    db.execute("UPDATE resumes SET is_master = 1, updated_at = ? WHERE id = ? AND user_id = ?", (now, resume_id, user_id))
    r = _get_resume_row(user_id, resume_id)
    version_id = r["active_version_id"]
    if version_id:
        v = _get_version_row(user_id, resume_id, version_id)
        sync_resume_evidence(user_id, resume_id, version_id, json_loads(v["extracted_json"], {}) or {})
    log_activity(user_id, "master_resume_set", f"Master resume set: {r['title']}", "Future analysis and evidence bank sync use this resume.", "resume", resume_id)
    return get_resume_detail(user_id, resume_id)


def rename_resume(user_id: str, resume_id: str, title: str) -> dict[str, Any]:
    _get_resume_row(user_id, resume_id)
    get_db().execute("UPDATE resumes SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?", (title.strip()[:120], utcnow(), resume_id, user_id))
    return get_resume_detail(user_id, resume_id)


def delete_resume(user_id: str, resume_id: str) -> dict[str, Any]:
    db = get_db()
    settings = get_settings()
    r = _get_resume_row(user_id, resume_id)
    versions = db.query("SELECT * FROM resume_versions WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
    for v in versions:
        if v.get("file_path"):
            try:
                path = (settings.data_dir / v["file_path"]).resolve()
                if str(path).startswith(str(settings.data_dir.resolve())):
                    path.unlink(missing_ok=True)
            except OSError:
                pass
    db.execute("DELETE FROM resume_change_sets WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
    db.execute("DELETE FROM resume_changes WHERE user_id = ? AND change_set_id NOT IN (SELECT id FROM resume_change_sets WHERE user_id = ?)", (user_id, user_id))
    db.execute("DELETE FROM quality_reports WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
    db.execute("DELETE FROM resume_versions WHERE user_id = ? AND resume_id = ?", (user_id, resume_id))
    db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))
    promoted = None
    if r["is_master"]:
        remaining = db.query_one("SELECT id FROM resumes WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1", (user_id,))
        if remaining:
            db.execute("UPDATE resumes SET is_master = 1 WHERE id = ? AND user_id = ?", (remaining["id"], user_id))
            promoted_resume = _get_resume_row(user_id, remaining["id"])
            if promoted_resume.get("active_version_id"):
                v = db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (promoted_resume["active_version_id"], user_id))
                if v:
                    sync_resume_evidence(user_id, remaining["id"], v["id"], json_loads(v["extracted_json"], {}) or {})
                    promoted = remaining["id"]
        else:
            db.execute("DELETE FROM evidence_items WHERE user_id = ? AND source_type = 'resume'", (user_id,))
    log_activity(user_id, "resume_deleted", f"Resume deleted: {r['title']}", "Resume versions, files and quality reports were removed.", "resume", resume_id)
    return {"deleted": True, "resume_id": resume_id, "promoted_master_resume_id": promoted}


def import_profile_from_resume(user_id: str, resume_id: str | None = None, version_id: str | None = None, overwrite: bool = False) -> dict[str, Any]:
    row: dict[str, Any] | None = None
    if resume_id:
        _get_resume_row(user_id, resume_id)
        if version_id:
            row = _get_version_row(user_id, resume_id, version_id)
        else:
            r = _get_resume_row(user_id, resume_id)
            row = _get_version_row(user_id, resume_id, r["active_version_id"])
    else:
        row = get_active_resume_version(user_id)
    if not row:
        raise NotFoundError("No resume found to import from. Upload a resume first.")
    extracted = json_loads(row["extracted_json"], {}) or {}
    result = _import_profile(user_id, extracted, overwrite=overwrite)
    result["source_resume_id"] = row["resume_id"]
    result["source_version_id"] = row["id"]
    return result


def export_version(user_id: str, resume_id: str, version_id: str, fmt: str) -> dict[str, Any]:
    fmt = (fmt or "").lower()
    if fmt not in ("docx", "pdf"):
        raise ValidationError("Export format must be 'docx' or 'pdf'.")
    row = _get_version_row(user_id, resume_id, version_id)
    r = _get_resume_row(user_id, resume_id)
    content = json_loads(row["extracted_json"], {}) or {}
    contact = content.get("contact") or {}
    name = ((contact.get("name") or {}).get("value") if isinstance(contact.get("name"), dict) else contact.get("name")) or r["title"]
    base = f"{name}_{r['title']}_v{row['version_number']}"
    if fmt == "pdf":
        data = build_pdf(content)
        media_type = "application/pdf"
        filename = _display_filename(user_id, base, "pdf")
    else:
        data = build_docx(content)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = _display_filename(user_id, base, "docx")
    log_activity(user_id, "resume_exported", f"Resume exported as {fmt.upper()}", f"{r['title']} · version {row['version_number']}", "resume", resume_id)
    return {"data": data, "media_type": media_type, "filename": filename}


def get_active_content(user_id: str, resume_id: str | None = None, version_id: str | None = None) -> dict[str, Any]:
    """Resolve content for analysis: explicit version, master resume, or latest."""
    db = get_db()
    if resume_id:
        _get_resume_row(user_id, resume_id)
        if version_id:
            row = _get_version_row(user_id, resume_id, version_id)
        else:
            r = _get_resume_row(user_id, resume_id)
            row = _get_version_row(user_id, resume_id, r["active_version_id"])
        resume_title = _get_resume_row(user_id, resume_id)["title"]
        return {
            "resume_id": row["resume_id"], "version_id": row["id"], "version_number": row["version_number"],
            "resume_title": resume_title, "content": json_loads(row["extracted_json"], {}) or {},
            "quality": json_loads(row["quality_json"], {}) or {}, "raw_text": row["raw_text"],
        }
    row = get_active_resume_version(user_id)
    if not row:
        raise NotFoundError("No resume found. Upload a resume or build one from your profile first.")
    if version_id and row["id"] != version_id:
        v = db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (version_id, user_id))
        if not v:
            raise NotFoundError("Resume version not found.")
        row = {**v, "resume_title": row["resume_title"], "is_master": row["is_master"]}
    return {
        "resume_id": row["resume_id"], "version_id": row["id"], "version_number": row["version_number"],
        "resume_title": row["resume_title"], "content": json_loads(row["extracted_json"], {}) or {},
        "quality": json_loads(row["quality_json"], {}) or {}, "raw_text": row["raw_text"],
    }


def delete_all_resume_files(user_id: str) -> None:
    settings = get_settings()
    folder = settings.uploads_dir / _safe_user_dir(user_id)
    if folder.exists():
        for path in folder.glob("*"):
            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                pass
        try:
            folder.rmdir()
        except OSError:
            pass
