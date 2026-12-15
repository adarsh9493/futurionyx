"""Evidence bank and unified skill inventory.

The evidence bank stores reusable, evidence-backed statements: active resume
items (mirrored from the active resume version), user-confirmed discovery
answers and manual entries. Inferred resume skills are stored with
``verification_status = 'inferred'`` and are never presented as confirmed.
"""
from __future__ import annotations

from typing import Any

from ..core.utils import NotFoundError, json_dumps, json_loads, new_id, utcnow
from ..db import get_db, log_activity
from ..schemas import EvidenceCreate, EvidenceUpdate
from .industry.catalog import industry_name
from .resume.taxonomy import SKILLS, find_skills, is_tool_skill, resolve_skill

CATEGORY_LABELS = {
    "experience": "Experience",
    "responsibility": "Responsibility",
    "achievement": "Achievement",
    "skill": "Skill",
    "tool": "Tool",
    "technology": "Technology",
    "project": "Project",
    "metric": "Measurable result",
    "result": "Measurable result",
    "education": "Education",
    "certification": "Certification",
}

STATUS_LABELS = {
    "verified": "Verified by you",
    "explicit": "Stated on resume",
    "inferred": "Inferred (needs confirmation)",
    "needs_confirmation": "Needs confirmation",
    "rejected": "Rejected",
}

STATUS_STRENGTH = {"verified": 4, "profile": 3, "explicit": 2, "inferred": 1}


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "category": row["category"],
        "category_label": CATEGORY_LABELS.get(row["category"], row["category"].title()),
        "title": row["title"],
        "statement": row["statement"],
        "detail": row["detail"],
        "skills": json_loads(row["skills_json"], []) or [],
        "tools": json_loads(row["tools_json"], []) or [],
        "metrics_text": row["metrics_text"],
        "source_type": row["source_type"],
        "source_ref": row["source_ref"],
        "source_excerpt": row["source_excerpt"],
        "confidence": row["confidence"],
        "verification_status": row["verification_status"],
        "verification_label": STATUS_LABELS.get(row["verification_status"], row["verification_status"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_evidence(user_id: str, category: str | None = None, status: str | None = None, q: str | None = None, source_type: str | None = None, limit: int = 500) -> dict[str, Any]:
    db = get_db()
    sql = "SELECT * FROM evidence_items WHERE user_id = ?"
    params: list[Any] = [user_id]
    if category:
        sql += " AND category = ?"
        params.append(category)
    if status:
        sql += " AND verification_status = ?"
        params.append(status)
    if source_type:
        sql += " AND source_type = ?"
        params.append(source_type)
    if q:
        sql += " AND (LOWER(statement) LIKE ? OR LOWER(COALESCE(title,'')) LIKE ? OR LOWER(COALESCE(source_excerpt,'')) LIKE ?)"
        like = f"%{q.lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY CASE verification_status WHEN 'verified' THEN 0 WHEN 'explicit' THEN 1 WHEN 'inferred' THEN 2 ELSE 3 END, created_at DESC LIMIT ?"
    params.append(limit)
    rows = db.query(sql, params)
    counts: dict[str, int] = {}
    for r in db.query("SELECT verification_status, COUNT(*) AS c FROM evidence_items WHERE user_id = ? GROUP BY verification_status", (user_id,)):
        counts[r["verification_status"]] = r["c"]
    category_counts: dict[str, int] = {}
    for r in db.query("SELECT category, COUNT(*) AS c FROM evidence_items WHERE user_id = ? GROUP BY category", (user_id,)):
        category_counts[r["category"]] = r["c"]
    return {
        "items": [_serialize(r) for r in rows],
        "total": len(rows),
        "all_total": sum(counts.values()),
        "status_counts": counts,
        "category_counts": category_counts,
        "categories": [{"id": k, "label": v} for k, v in CATEGORY_LABELS.items() if k not in ("result", "technology")],
        "statuses": [{"id": k, "label": v} for k, v in STATUS_LABELS.items() if k != "rejected"],
    }


def get_evidence_item(user_id: str, item_id: str) -> dict[str, Any] | None:
    row = get_db().query_one("SELECT * FROM evidence_items WHERE id = ? AND user_id = ?", (item_id, user_id))
    return _serialize(row) if row else None


def create_evidence(
    user_id: str,
    payload: EvidenceCreate,
    *,
    source_type: str = "manual",
    verification_status: str = "verified",
    source_ref: str | None = None,
    confidence: float = 1.0,
    log: bool = True,
) -> dict[str, Any]:
    db = get_db()
    now = utcnow()
    item_id = new_id("ev")
    statement = payload.statement.strip()
    skills = [s.strip() for s in payload.skills if s and s.strip()]
    tools = [t.strip() for t in payload.tools if t and t.strip()]
    # enrich with taxonomy skills mentioned in the statement
    for match in find_skills(statement):
        if match["kind"] in ("tool", "technology") and match["name"] not in tools:
            tools.append(match["name"])
        elif match["kind"] == "skill" and match["name"] not in skills:
            skills.append(match["name"])
    metrics = payload.metrics_text.strip() if payload.metrics_text else None
    if not metrics:
        from .resume.taxonomy import extract_metrics
        found = extract_metrics(statement)
        metrics = ", ".join(found) if found else None
    db.execute(
        "INSERT INTO evidence_items (id, user_id, category, title, statement, detail, skills_json, tools_json, metrics_text, "
        "source_type, source_ref, source_excerpt, confidence, verification_status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            item_id, user_id, payload.category, (payload.title or "").strip() or None, statement,
            (payload.detail or "").strip() or None, json_dumps(skills), json_dumps(tools), metrics,
            source_type, source_ref, payload.source_excerpt, confidence, verification_status, now, now,
        ),
    )
    if log:
        log_activity(user_id, "evidence_added", "Evidence added to bank", statement[:140], "evidence", item_id)
    return get_evidence_item(user_id, item_id)  # type: ignore[return-value]


def update_evidence(user_id: str, item_id: str, payload: EvidenceUpdate) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM evidence_items WHERE id = ? AND user_id = ?", (item_id, user_id))
    if not row:
        raise NotFoundError("Evidence item not found.")
    fields: dict[str, Any] = {}
    if payload.category is not None:
        allowed = set(CATEGORY_LABELS.keys()) - {"result"}
        if payload.category not in allowed:
            raise NotFoundError("Invalid category.")
        fields["category"] = payload.category
    if payload.title is not None:
        fields["title"] = payload.title.strip() or None
    if payload.statement is not None:
        if len(payload.statement.strip()) < 3:
            raise NotFoundError("Statement is too short.")
        fields["statement"] = payload.statement.strip()
    if payload.detail is not None:
        fields["detail"] = payload.detail.strip() or None
    if payload.skills is not None:
        fields["skills_json"] = json_dumps([s.strip() for s in payload.skills if s and s.strip()])
    if payload.tools is not None:
        fields["tools_json"] = json_dumps([t.strip() for t in payload.tools if t and t.strip()])
    if payload.metrics_text is not None:
        fields["metrics_text"] = payload.metrics_text.strip() or None
    if payload.verification_status is not None:
        if payload.verification_status not in ("verified", "inferred", "needs_confirmation"):
            raise NotFoundError("Invalid verification status.")
        fields["verification_status"] = payload.verification_status
    if not fields:
        return _serialize(row)
    fields["updated_at"] = utcnow()
    sets = ", ".join(f"{k} = ?" for k in fields)
    db.execute(f"UPDATE evidence_items SET {sets} WHERE id = ? AND user_id = ?", list(fields.values()) + [item_id, user_id])
    log_activity(user_id, "evidence_updated", "Evidence updated", fields.get("statement", row["statement"])[:140], "evidence", item_id)
    return get_evidence_item(user_id, item_id)  # type: ignore[return-value]


def delete_evidence(user_id: str, item_id: str) -> None:
    db = get_db()
    row = db.query_one("SELECT id, statement FROM evidence_items WHERE id = ? AND user_id = ?", (item_id, user_id))
    if not row:
        raise NotFoundError("Evidence item not found.")
    db.execute("DELETE FROM evidence_items WHERE id = ? AND user_id = ?", (item_id, user_id))
    log_activity(user_id, "evidence_deleted", "Evidence removed", row["statement"][:140], "evidence", item_id)


# --------------------------------------------------------------------------- #
# Resume -> evidence bank sync
# --------------------------------------------------------------------------- #
def sync_resume_evidence(user_id: str, resume_id: str, version_id: str, extracted: dict[str, Any]) -> int:
    """Mirror the active resume version's evidence into the bank.

    Previous resume-sourced evidence is replaced so the bank reflects the
    currently active resume version. Discovery/manual evidence is untouched.
    """
    db = get_db()
    now = utcnow()
    db.execute("DELETE FROM evidence_items WHERE user_id = ? AND source_type = 'resume'", (user_id,))
    rows: list[tuple] = []

    def add(category: str, title: str | None, statement: str, skills: list[str], tools: list[str], metrics: str | None,
            source_ref: str, excerpt: str | None, confidence: float, status: str, detail: str | None = None) -> None:
        rows.append((
            new_id("ev"), user_id, category, title, statement, detail, json_dumps(skills), json_dumps(tools), metrics,
            "resume", source_ref, excerpt, confidence, status, now, now,
        ))

    for i, role in enumerate(extracted.get("experience") or []):
        title = role.get("title") or role.get("employer") or "Experience"
        employer = role.get("employer") or ""
        header = f"{title} at {employer}" if employer and title else (title if title != employer else title)
        dates = " – ".join(b for b in [role.get("start_date"), "Present" if role.get("is_current") else role.get("end_date")] if b)
        statement = header + (f" ({dates})" if dates else "") + (f" — {role['context']}" if role.get("context") else "")
        role_text = " ".join([header, role.get("context") or ""] + [b.get("text", "") for b in role.get("bullets", [])])
        role_skills = [m["name"] for m in find_skills(role_text)][:8]
        add("experience", header, statement, role_skills, [], None, f"resume:{version_id}:role:{i}", role.get("source_excerpt"), float(role.get("confidence") or 0.8), role.get("verification_status") or "explicit")
        for j, bullet in enumerate(role.get("bullets") or []):
            text = bullet.get("text", "").strip()
            if not text:
                continue
            found = find_skills(text)
            b_skills = [m["name"] for m in found if m["kind"] == "skill"]
            b_tools = [m["name"] for m in found if m["kind"] in ("tool", "technology")]
            category = "achievement" if bullet.get("has_metric") else "responsibility"
            label = f"{header}" + (f" — {bullet['assignment']}" if bullet.get("assignment") else "")
            add(category, label, text, b_skills, b_tools, ", ".join(bullet.get("metric_texts") or []) or None,
                f"resume:{version_id}:bullet:{i}:{j}", bullet.get("source_excerpt") or text[:300], 0.9, "explicit")

    idx = 0
    for item in (extracted.get("skills") or []) + (extracted.get("tools") or []):
        name = (item.get("name") or "").strip()
        if not name:
            continue
        idx += 1
        canonical = item.get("canonical")
        is_tool = item.get("kind") == "tool"
        category = "tool" if is_tool else "skill"
        status = "explicit" if item.get("origin") == "listed" else "inferred"
        statement = name
        if canonical and canonical != name:
            statement = f"{name} (maps to {canonical})"
        add(category, name, statement, [canonical or name], [canonical or name] if is_tool else [], None,
            f"resume:{version_id}:skill:{idx}", item.get("source_excerpt"), float(item.get("confidence") or 0.9), status,
            detail="Inferred from resume evidence — confirm this skill is accurate." if status == "inferred" else None)

    for i, edu in enumerate(extracted.get("education") or []):
        text = " — ".join(b for b in [edu.get("degree"), edu.get("institution")] if b)
        if edu.get("location"):
            text += f", {edu['location']}"
        if edu.get("year"):
            text += f" ({edu['year']})"
        add("education", edu.get("institution") or edu.get("degree"), text, [], [], None,
            f"resume:{version_id}:edu:{i}", edu.get("source_excerpt"), float(edu.get("confidence") or 0.85), edu.get("verification_status") or "explicit")

    for i, cert in enumerate(extracted.get("certifications") or []):
        text = cert.get("name") or ""
        if cert.get("issuer"):
            text += f" — {cert['issuer']}"
        if cert.get("year"):
            text += f" ({cert['year']})"
        add("certification", cert.get("name"), text, [], [], None,
            f"resume:{version_id}:cert:{i}", cert.get("source_excerpt"), float(cert.get("confidence") or 0.85), "explicit")

    for i, project in enumerate(extracted.get("projects") or []):
        text = project.get("name") or "Project"
        if project.get("description"):
            text += f" — {project['description']}"
        bullets = [b.get("text", "") for b in project.get("bullets") or []]
        if bullets:
            text += " " + " ".join(bullets)
        found = find_skills(text)
        add("project", project.get("name"), text, [m["name"] for m in found if m["kind"] == "skill"], [m["name"] for m in found if m["kind"] in ("tool", "technology")], None,
            f"resume:{version_id}:project:{i}", project.get("source_excerpt"), float(project.get("confidence") or 0.8), "explicit")

    if rows:
        db.executemany(
            "INSERT OR REPLACE INTO evidence_items (id, user_id, category, title, statement, detail, skills_json, tools_json, metrics_text, "
            "source_type, source_ref, source_excerpt, confidence, verification_status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


# --------------------------------------------------------------------------- #
# Unified skill inventory
# --------------------------------------------------------------------------- #
def get_active_resume_version(user_id: str) -> dict[str, Any] | None:
    """Return the master resume's active version (or the most recent version)."""
    db = get_db()
    row = db.query_one(
        "SELECT v.*, r.title AS resume_title, r.is_master FROM resumes r JOIN resume_versions v ON v.id = r.active_version_id "
        "WHERE r.user_id = ? AND r.is_master = 1 AND v.user_id = ? ORDER BY r.updated_at DESC LIMIT 1",
        (user_id, user_id),
    )
    if row:
        return row
    return db.query_one(
        "SELECT v.*, r.title AS resume_title, r.is_master FROM resume_versions v JOIN resumes r ON r.id = v.resume_id "
        "WHERE v.user_id = ? ORDER BY (r.is_master = 1) DESC, v.created_at DESC LIMIT 1",
        (user_id,),
    )


def get_skill_inventory(user_id: str) -> dict[str, Any]:
    """Combine profile skills, active-resume skills and verified evidence."""
    from .profile_service import get_profile_data

    inventory: dict[str, dict[str, Any]] = {}

    def add(raw_name: str, status: str, source: str, detail: str | None = None, kind_hint: str | None = None) -> None:
        raw = (raw_name or "").strip()
        if not raw:
            return
        canonical = resolve_skill(raw) or raw
        sdef = SKILLS.get(canonical)
        key = canonical.lower()
        entry = inventory.get(key)
        if entry is None:
            entry = {
                "name": canonical,
                "raw_names": [],
                "status": status,
                "sources": [],
                "family": sdef.family if sdef else None,
                "family_label": sdef.family.replace("_", " ").title() if sdef else "Other",
                "is_tool": bool(sdef and sdef.kind in ("tool", "technology")) or kind_hint == "tool",
                "known": bool(sdef),
            }
            inventory[key] = entry
        if raw not in entry["raw_names"]:
            entry["raw_names"].append(raw)
        if STATUS_STRENGTH.get(status, 0) > STATUS_STRENGTH.get(entry["status"], 0):
            entry["status"] = status
        if all(s["source"] != source or s.get("detail") != detail for s in entry["sources"]) and len(entry["sources"]) < 6:
            entry["sources"].append({"source": source, "status": status, "detail": (detail or "")[:260]})

    profile = get_profile_data(user_id)
    for raw in (profile.get("technical_skills") or []) + (profile.get("skills") or []):
        add(raw, "profile", "Profile", "Added to your profile")
    for raw in profile.get("nontechnical_skills") or []:
        add(raw, "profile", "Profile", "Added to your profile")

    active = get_active_resume_version(user_id)
    if active:
        extracted = json_loads(active.get("extracted_json"), {}) or {}
        for item in (extracted.get("skills") or []) + (extracted.get("tools") or []):
            status = "explicit" if item.get("origin") == "listed" else "inferred"
            source = "Resume (listed)" if status == "explicit" else "Resume (inferred)"
            add(item.get("name") or "", status, source, item.get("source_excerpt") or "", item.get("kind"))

    for row in get_db().query(
        "SELECT * FROM evidence_items WHERE user_id = ? AND source_type IN ('discovery', 'manual') AND verification_status IN ('verified', 'explicit')",
        (user_id,),
    ):
        statement = row["statement"]
        for raw in (json_loads(row["skills_json"], []) or []) + (json_loads(row["tools_json"], []) or []):
            add(raw, "verified", "Evidence bank", f"{row['title'] + ': ' if row['title'] else ''}{statement}")
        if row["category"] in ("skill", "tool", "technology"):
            add(row["title"] or statement, "verified", "Evidence bank", statement, "tool" if row["category"] == "tool" else None)

    skills = sorted(inventory.values(), key=lambda s: (-STATUS_STRENGTH.get(s["status"], 0), s["name"].lower()))
    for entry in skills:
        entry["raw_names"] = sorted(entry["raw_names"])
    counts: dict[str, int] = {}
    for entry in skills:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    return {
        "skills": skills,
        "canonical_names": [s["name"] for s in skills],
        "total": len(skills),
        "status_counts": counts,
        "resume_version_id": active["id"] if active else None,
        "resume_title": active["resume_title"] if active else None,
    }


def user_has_skill(inventory_names: list[str] | set[str], target: str) -> str | None:
    """Return the inventory entry name matching a canonical target skill, if any."""
    names = set(inventory_names or [])
    if target in names:
        return target
    low = target.lower()
    for name in names:
        if name.lower() == low:
            return name
    return None
