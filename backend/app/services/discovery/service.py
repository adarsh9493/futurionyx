"""Discovery session orchestration + proposal review persistence."""
from __future__ import annotations

from typing import Any

from ...core.utils import AppError, NotFoundError, json_dumps, json_loads, new_id, utcnow
from ...db import get_db, log_activity
from ...schemas import EvidenceCreate, ProposalReviewRequest
from ..ai.providers import try_llm_json
from ..evidence_service import create_evidence, get_evidence_item, get_skill_inventory
from ..resume.taxonomy import find_skills
from . import engine

AI_EXTRACT_SYSTEM = (
    "You structure a professional's own description of their work into evidence items. "
    "RULES: (1) Never invent facts, numbers, tools, employers, titles or outcomes that are not explicitly in the user's answer. "
    "(2) Each statement must be taken from the user's own words. (3) Only classify and tag existing content. "
    "(4) Return JSON only with this shape: {\"proposals\":[{\"category\":\"experience|responsibility|achievement|skill|tool|project|metric\","
    "\"title\":\"short label\",\"statement\":\"the user's own sentence\",\"skills\":[\"canonical skills\"],\"tools\":[\"tools/technologies\"],"
    "\"metrics_text\":\"metrics exactly as the user stated them or null\",\"confidence\":0.0-0.9}]}"
)


def _coverage_context(user_id: str) -> dict[str, Any]:
    db = get_db()
    from ..resume_service import get_active_content

    resume_extracted: dict[str, Any] | None = None
    try:
        resume_extracted = get_active_content(user_id)["content"]
    except NotFoundError:
        resume_extracted = None
    evidence_items = db.query(
        "SELECT * FROM evidence_items WHERE user_id = ? AND (source_type != 'resume' OR verification_status = 'explicit')", (user_id,)
    )
    coverage = engine.compute_coverage(resume_extracted, evidence_items)
    return {"coverage": coverage, "resume_extracted": resume_extracted}


def _proposal_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "message_id": row["message_id"],
        "category": row["category"],
        "title": row["title"],
        "statement": row["statement"],
        "detail": row["detail"],
        "skills": json_loads(row["skills_json"], []) or [],
        "tools": json_loads(row["tools_json"], []) or [],
        "metrics_text": row["metrics_text"],
        "confidence": row["confidence"],
        "status": row["status"],
        "generated_by": row["generated_by"],
        "evidence_item_id": row["evidence_item_id"],
        "created_at": row["created_at"],
        "reviewed_at": row["reviewed_at"],
    }


def _message_public(row: dict[str, Any], proposals_by_message: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "question_key": row["question_key"],
        "meta": json_loads(row.get("meta_json"), {}) or {},
        "proposals": proposals_by_message.get(row["id"], []),
        "created_at": row["created_at"],
    }


def get_session_detail(user_id: str, session_id: str) -> dict[str, Any]:
    db = get_db()
    session = db.query_one("SELECT * FROM discovery_sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
    if not session:
        raise NotFoundError("Discovery session not found.")
    messages = db.query("SELECT * FROM discovery_messages WHERE user_id = ? AND session_id = ? ORDER BY created_at, rowid", (user_id, session_id))
    proposals = db.query("SELECT * FROM discovery_proposals WHERE user_id = ? AND session_id = ? ORDER BY created_at, rowid", (user_id, session_id))
    by_msg: dict[str, list[dict[str, Any]]] = {}
    for p in proposals:
        by_msg.setdefault(p["message_id"], []).append(_proposal_public(p))
    asked = json_loads(session["asked_keys_json"], []) or []
    pending = sum(1 for p in proposals if p["status"] == "proposed")
    approved = sum(1 for p in proposals if p["status"] == "approved")
    rejected = sum(1 for p in proposals if p["status"] == "rejected")
    return {
        "id": session["id"],
        "title": session["title"],
        "target_context": session["target_context"],
        "status": session["status"],
        "generated_by": session["generated_by"],
        "current_question_key": session["current_question_key"],
        "current_question": engine.question_text(session["current_question_key"]),
        "current_topic": engine.question_topic(session["current_question_key"]),
        "asked_keys": asked,
        "messages": [_message_public(m, by_msg) for m in messages],
        "counts": {"messages": len(messages), "proposals": len(proposals), "pending": pending, "approved": approved, "rejected": rejected},
        "bank_total": db.query_one("SELECT COUNT(*) AS c FROM evidence_items WHERE user_id = ?", (user_id,))["c"],
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
    }


def list_sessions(user_id: str) -> list[dict[str, Any]]:
    db = get_db()
    rows = db.query("SELECT * FROM discovery_sessions WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
    out = []
    for s in rows:
        counts = db.query_one("SELECT COUNT(*) AS total, SUM(CASE WHEN status = 'proposed' THEN 1 ELSE 0 END) AS pending, SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved FROM discovery_proposals WHERE user_id = ? AND session_id = ?", (user_id, s["id"])) or {}
        out.append({
            "id": s["id"], "title": s["title"], "target_context": s["target_context"], "status": s["status"],
            "created_at": s["created_at"], "updated_at": s["updated_at"],
            "proposals_total": counts.get("total") or 0, "proposals_pending": counts.get("pending") or 0, "proposals_approved": counts.get("approved") or 0,
        })
    return out


def start_session(user_id: str, target_context: str | None = None) -> dict[str, Any]:
    db = get_db()
    ctx = _coverage_context(user_id)
    session_id = new_id("disc")
    now = utcnow()
    # Opening question: prioritise a gap, otherwise start with scope/outcomes
    first_key, rationale = engine.select_next_question([], ctx["coverage"])
    if first_key is None:
        first_key = "scope_outcomes"
    if not any(not ctx["coverage"].get(flag, False) for flag in engine.QUESTION_BY_KEY[first_key]["gap_when"]):
        first_key, rationale = "scope_outcomes", "an open question to start the conversation"
    title = (target_context or "").strip()[:80] or "Experience discovery session"
    db.execute(
        "INSERT INTO discovery_sessions (id, user_id, title, target_context, status, current_question_key, asked_keys_json, generated_by, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', ?, ?, 'builtin', ?, ?)",
        (session_id, user_id, title, (target_context or "").strip() or None, first_key, json_dumps([first_key]), now, now),
    )
    question = engine.question_text(first_key)
    meta = {"kind": "question", "rationale": rationale, "topic": engine.question_topic(first_key)}
    content = f"{question}"
    db.execute(
        "INSERT INTO discovery_messages (id, user_id, session_id, role, content, question_key, meta_json, created_at) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?)",
        (new_id("dmsg"), user_id, session_id, content, first_key, json_dumps(meta), now),
    )
    log_activity(user_id, "discovery_started", "Experience discovery session started", f"First question topic: {engine.question_topic(first_key)}", "discovery", session_id)
    return get_session_detail(user_id, session_id)


def _extract_proposals_with_ai(user_id: str, answer: str, question_key: str | None) -> tuple[list[dict[str, Any]], str]:
    q_text = engine.question_text(question_key) or "Describe your experience."
    prompt = (
        f"Question asked: {q_text}\n\nUser's answer (verbatim):\n\"\"\"{answer}\"\"\"\n\n"
        "Extract evidence proposals using ONLY the user's own words. Keep each statement as a sentence or near-verbatim clause from the answer. "
        "Tag relevant skills/tools. Do not add anything the user did not say."
    )
    result = try_llm_json(user_id, AI_EXTRACT_SYSTEM, prompt, max_tokens=1100)
    if result.get("ok") and isinstance(result.get("data"), dict):
        ai_list = result["data"].get("proposals") or []
        grounded = engine.ground_ai_proposals(answer, ai_list, question_key)
        if grounded:
            for p in grounded:
                p["generated_by"] = result["generated_by"]
            return grounded, result["generated_by"]
        return engine.analyze_answer(answer, question_key), "builtin"
    if result.get("skipped"):
        return engine.analyze_answer(answer, question_key), "builtin"
    fallback = engine.analyze_answer(answer, question_key)
    for p in fallback:
        p["generated_by"] = "builtin"
    return fallback, "builtin"


def respond(user_id: str, session_id: str, content: str) -> dict[str, Any]:
    db = get_db()
    session = db.query_one("SELECT * FROM discovery_sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
    if not session:
        raise NotFoundError("Discovery session not found.")
    if session["status"] != "active":
        raise AppError("This discovery session is no longer active. Start a new session to continue.", 409, "session_closed")
    answer = content.strip()
    if not answer:
        raise AppError("Your answer cannot be empty.", 422, "validation_error")
    question_key = session["current_question_key"]
    now = utcnow()

    # 1. store the user's answer and decide generation mode before persisting assistant reply
    answer_msg_id = new_id("dmsg")
    db.execute(
        "INSERT INTO discovery_messages (id, user_id, session_id, role, content, question_key, meta_json, created_at) VALUES (?, ?, ?, 'user', ?, ?, NULL, ?)",
        (answer_msg_id, user_id, session_id, answer, question_key, now),
    )
    proposals, generated_by = _extract_proposals_with_ai(user_id, answer, question_key)

    # 2. persist proposals (status proposed — NEVER auto-approved)
    proposal_rows: list[dict[str, Any]] = []
    for p in proposals:
        pid = new_id("prop")
        db.execute(
            "INSERT INTO discovery_proposals (id, user_id, session_id, message_id, category, title, statement, detail, skills_json, tools_json, metrics_text, confidence, status, generated_by, evidence_item_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?, NULL, ?)",
            (pid, user_id, session_id, answer_msg_id, p["category"], p.get("title"), p["statement"], p.get("detail"), json_dumps(p.get("skills") or []), json_dumps(p.get("tools") or []), p.get("metrics_text"), float(p.get("confidence") or 0.75), p.get("generated_by") or generated_by, utcnow()),
        )
        proposal_rows.append(db.query_one("SELECT * FROM discovery_proposals WHERE id = ? AND user_id = ?", (pid, user_id)))

    # 3. assistant summary message for the proposals
    summary_text = "Thanks — I captured the points below from what you wrote. Nothing is added to your evidence bank until you approve each item."
    if not proposal_rows:
        summary_text = "I couldn't extract a concrete experience statement from that answer. Could you add a little more detail about what you did and what happened?"
    summary_meta = {"kind": "proposals", "count": len(proposal_rows), "question_key": question_key, "generated_by": generated_by}
    db.execute(
        "INSERT INTO discovery_messages (id, user_id, session_id, role, content, question_key, meta_json, created_at) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?)",
        (new_id("dmsg"), user_id, session_id, summary_text, question_key, json_dumps(summary_meta), utcnow()),
    )

    # 4. choose the next question (adaptive, one at a time)
    asked = json_loads(session["asked_keys_json"], []) or []
    refreshed = _coverage_context(user_id)["coverage"]
    next_key, rationale = engine.select_next_question(asked, refreshed, last_answer=answer, last_question_key=question_key)
    now2 = utcnow()
    if next_key:
        if next_key not in asked:
            asked.append(next_key)
        next_text = engine.question_text(next_key)
        db.execute(
            "INSERT INTO discovery_messages (id, user_id, session_id, role, content, question_key, meta_json, created_at) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?)",
            (new_id("dmsg"), user_id, session_id, next_text, next_key, json_dumps({"kind": "question", "rationale": rationale, "topic": engine.question_topic(next_key)}), now2),
        )
        db.execute("UPDATE discovery_sessions SET current_question_key = ?, asked_keys_json = ?, updated_at = ? WHERE id = ? AND user_id = ?", (next_key, json_dumps(asked), now2, session_id, user_id))
    else:
        db.execute(
            "INSERT INTO discovery_messages (id, user_id, session_id, role, content, question_key, meta_json, created_at) VALUES (?, ?, ?, 'assistant', ?, NULL, ?, ?)",
            (new_id("dmsg"), user_id, session_id, "You've worked through all of the discovery prompts in this session. Review any pending proposals above — approved items are saved to your evidence bank and can be reused in your resume, gap analysis and job matches.", json_dumps({"kind": "complete"}), now2),
        )
        db.execute("UPDATE discovery_sessions SET current_question_key = NULL, asked_keys_json = ?, status = 'completed', updated_at = ? WHERE id = ? AND user_id = ?", (json_dumps(asked), now2, session_id, user_id))
    log_activity(user_id, "discovery_answered", "Discovery answer analysed", f"{len(proposal_rows)} proposal(s) awaiting your review.", "discovery", session_id)
    detail = get_session_detail(user_id, session_id)
    detail["last_proposals"] = [_proposal_public(r) for r in proposal_rows]
    detail["generated_by"] = generated_by
    return detail


def review_proposal(user_id: str, proposal_id: str, payload: ProposalReviewRequest) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM discovery_proposals WHERE id = ? AND user_id = ?", (proposal_id, user_id))
    if not row:
        raise NotFoundError("Proposal not found.")
    if row["status"] != "proposed":
        raise AppError(f"This proposal was already {row['status']}.", 409, "already_reviewed")
    now = utcnow()
    if payload.action == "reject":
        db.execute("UPDATE discovery_proposals SET status = 'rejected', reviewed_at = ? WHERE id = ? AND user_id = ?", (now, proposal_id, user_id))
        log_activity(user_id, "proposal_rejected", "Discovery proposal rejected", row["statement"][:140], "discovery", row["session_id"])
        updated = db.query_one("SELECT * FROM discovery_proposals WHERE id = ? AND user_id = ?", (proposal_id, user_id))
        return {"proposal": _proposal_public(updated), "evidence_item": None}
    # approve (with optional edits)
    category = row["category"]
    title = row["title"]
    statement = row["statement"]
    detail = row["detail"]
    skills = json_loads(row["skills_json"], []) or []
    tools = json_loads(row["tools_json"], []) or []
    metrics = row["metrics_text"]
    edited = False
    if payload.edited:
        e = payload.edited
        edited = True
        if e.category:
            allowed = {"experience", "achievement", "responsibility", "skill", "tool", "technology", "project", "metric", "result"}
            if e.category not in allowed:
                raise AppError("Invalid proposal category.", 422, "validation_error")
            category = e.category
        if e.title is not None:
            title = e.title.strip()[:160] or title
        if e.statement is not None:
            st = e.statement.strip()
            if len(st) < 3:
                raise AppError("The edited statement is too short.", 422, "validation_error")
            statement = st
        if e.detail is not None:
            detail = e.detail.strip() or detail
        if e.skills is not None:
            skills = [s.strip() for s in e.skills if s and s.strip()]
        if e.tools is not None:
            tools = [t.strip() for t in e.tools if t and t.strip()]
        if e.metrics_text is not None:
            metrics = e.metrics_text.strip() or None
    # If statement changed, refresh detected skills/tools unless explicitly provided
    if edited and payload.edited and payload.edited.statement is not None and payload.edited.skills is None:
        matches = find_skills(statement)
        detected_skills = [m["name"] for m in matches if m["kind"] == "skill"]
        detected_tools = [m["name"] for m in matches if m["kind"] in ("tool", "technology")]
        skills = list(dict.fromkeys(detected_skills + [s for s in skills if s in detected_skills])) if detected_skills else []
        tools = list(dict.fromkeys(detected_tools + [t for t in tools if t in detected_tools])) if detected_tools else []
    item = create_evidence(
        user_id,
        EvidenceCreate(category=category, title=title, statement=statement, detail=detail, skills=skills, tools=tools, metrics_text=metrics, source_excerpt=statement[:400]),
        source_type="discovery",
        verification_status="verified",
        source_ref=f"discovery:{row['session_id']}:{proposal_id}",
        confidence=max(0.85, float(row["confidence"] or 0.8)),
        log=False,
    )
    db.execute(
        "UPDATE discovery_proposals SET category = ?, title = ?, statement = ?, detail = ?, skills_json = ?, tools_json = ?, metrics_text = ?, status = 'approved', evidence_item_id = ?, reviewed_at = ? WHERE id = ? AND user_id = ?",
        (category, title, statement, detail, json_dumps(skills), json_dumps(tools), metrics, item["id"], now, proposal_id, user_id),
    )
    log_activity(user_id, "proposal_approved", "Discovery experience verified & saved to evidence bank", statement[:140], "evidence", item["id"])
    updated = db.query_one("SELECT * FROM discovery_proposals WHERE id = ? AND user_id = ?", (proposal_id, user_id))
    return {"proposal": _proposal_public(updated), "evidence_item": get_evidence_item(user_id, item["id"])}
