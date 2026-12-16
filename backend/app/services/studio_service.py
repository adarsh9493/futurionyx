"""Resume Studio: tailored change proposals, review workflow and revisions.

Guarantees:
* Original resume versions are never overwritten — applying accepted changes
  creates a new version with revision history.
* Every proposed change is reviewable (accept / reject / edit) with rationale
  and supporting evidence.
* Numbers (metrics) in AI-proposed text must already exist in the source text.
  Otherwise the AI proposal is discarded and deterministic logic is used.
"""
from __future__ import annotations

import copy
import re
from typing import Any

from ..core.utils import (
    AppError,
    NotFoundError,
    ValidationError,
    json_dumps,
    json_loads,
    new_id,
    utcnow,
)
from ..db import get_db, log_activity
from ..schemas import StudioChangeSetRequest
from .ai.providers import try_llm_json
from .documents.exporter import render_resume_text
from .evidence_service import get_skill_inventory, sync_resume_evidence
from .industry.catalog import get_industry, target_profile
from .jobs.matcher import text_similarity
from .resume.quality import analyze_quality
from .resume.taxonomy import (
    FAMILY_LABELS,
    SKILLS,
    WEAK_LEAD_INS,
    extract_metrics,
    find_skills,
    is_tool_skill,
    resolve_skill,
    transferable_bridges,
)
from .resume_service import _create_version_record, get_active_content, get_version_detail

# --------------------------------------------------------------------------- #
# Grounding utilities
# --------------------------------------------------------------------------- #
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?")


def _numbers(text: str) -> set[str]:
    out: set[str] = set()
    for n in _NUM_RE.findall(text or ""):
        out.add(n.replace(",", "").rstrip("%"))
    return out


def _grounding_check(proposed: str, sources: list[str]) -> dict[str, Any]:
    source_numbers: set[str] = set()
    for s in sources:
        source_numbers |= _numbers(s)
    proposed_numbers = _numbers(proposed)
    new_numbers = sorted(proposed_numbers - source_numbers)
    return {"passed": len(new_numbers) == 0, "new_numbers": new_numbers, "source_numbers": sorted(source_numbers), "proposed_numbers": sorted(proposed_numbers)}


_COMMON_CAPITALIZED = {
    "The", "This", "That", "These", "Those", "And", "For", "With", "Across", "While", "Using", "Led", "Owned",
    "Built", "Managed", "Developed", "Delivered", "Designed", "Improved", "Reduced", "Increased", "Supported",
    "Contributed", "Drove", "Created", "Implemented", "Automated", "Streamlined", "Achieved", "Aimed", "Targeting",
    "Seeking", "Experienced", "Professional", "Evidence", "Evidenced", "Evidence-based", "Additional", "Also", "Strong",
    "Hands", "Hands-on", "Results-driven", "Data-driven", "Detail-oriented", "Cross-functional", "Proven", "Skilled",
    "Experienced", "Track", "Record", "Known", "Focused", "Passionate", "Dedicated", "Accomplished", "Seasoned",
}


def _new_proper_nouns(proposed: str, source: str) -> list[str]:
    """Capitalised mid-sentence tokens in the proposal that do not appear in the source.

    Sentence-initial words and common resume adjectives are ignored so that
    normal prose (e.g. "Evidenced strengths include ...") is not flagged, while
    invented employers, tools, certifications or place names are caught.
    """
    src_low = (source or "").lower()
    out: list[str] = []
    for m in re.finditer(r"\b[A-Z][A-Za-z0-9+#./-]{1,}\b", proposed or ""):
        tok = m.group(0)
        if tok in _COMMON_CAPITALIZED:
            continue
        # skip sentence-initial capitalisation
        prefix = (proposed or "")[:m.start()].rstrip()
        if not prefix or prefix[-1] in ".!?:;\n-–—•(\"":
            continue
        parts = [p for p in re.split(r"[-/]", tok) if p]
        if parts and all(p.lower() in src_low for p in parts):
            continue
        if tok.lower() in src_low:
            continue
        if tok not in out:
            out.append(tok)
    return out


# --------------------------------------------------------------------------- #
# Deterministic rewrite helpers
# --------------------------------------------------------------------------- #
_FILLER_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bin order to\b", re.I), "to"),
    (re.compile(r"\bsuccessfully\b", re.I), ""),
    (re.compile(r"\bvarious\b", re.I), ""),
    (re.compile(r"\ba variety of\b", re.I), "several"),
    (re.compile(r"\butili[sz]ed\b", re.I), "used"),
    (re.compile(r"\bon a daily basis\b", re.I), "daily"),
    (re.compile(r"\bin collaboration with\b", re.I), "with"),
    (re.compile(r"\bfor the purpose of\b", re.I), "to"),
    (re.compile(r"\bas well as\b", re.I), "and"),
    (re.compile(r"\bwas able to\b", re.I), ""),
    (re.compile(r"\bin charge of\b", re.I), "owning"),
]


def rewrite_bullet_deterministic(text: str) -> tuple[str, str] | None:
    """Apply safe, meaning-preserving improvements. Returns (new_text, rationale) or None."""
    original = re.sub(r"\s+", " ", (text or "").strip())
    if not original:
        return None
    new_text = original
    reasons: list[str] = []
    for pattern, replacement in WEAK_LEAD_INS:
        m = re.match(pattern, new_text, re.IGNORECASE)
        if m:
            rest = new_text[m.end():].strip()
            candidate = (replacement + rest).strip()
            if candidate:
                if candidate and candidate[0].islower():
                    candidate = candidate[0].upper() + candidate[1:]
                new_text = candidate
                reasons.append("replaced a weak opening phrase with a stronger, ownership-oriented lead-in")
            break
    for pattern, replacement in _FILLER_REPLACEMENTS:
        if pattern.search(new_text):
            updated = pattern.sub(replacement, new_text)
            if updated != new_text:
                new_text = updated
                reasons.append("removed filler wording without changing the facts")
    new_text = re.sub(r"\s{2,}", " ", new_text).strip()
    new_text = re.sub(r"\s+([,.;:])", r"\1", new_text)
    if new_text and new_text[0].islower():
        new_text = new_text[0].upper() + new_text[1:]
    if new_text.rstrip(".") == original.rstrip(".") or not reasons:
        return None
    return new_text, "; ".join(dict.fromkeys(reasons)).capitalize() + "."


def _latest_role(content: dict[str, Any]) -> dict[str, Any] | None:
    for role in content.get("experience") or []:
        if role.get("title") or role.get("employer"):
            return role
    return None


def rewrite_summary_deterministic(content: dict[str, Any], target_label: str, supported_skills: list[str], target_skills: list[str]) -> str:
    """Build a grounded, target-tailored summary from resume facts only."""
    latest = _latest_role(content)
    stats = content.get("stats") or {}
    roles = [r for r in (content.get("experience") or []) if r.get("title") or r.get("employer")]
    years = stats.get("total_experience_years")
    title = (latest or {}).get("title") if latest else None
    employer = (latest or {}).get("employer") if latest else None

    # sentence 1: who you are, from resume facts
    if title and years:
        s1 = f"{title} with {years} years of experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    elif title:
        s1 = f"{title} with experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    elif years:
        s1 = f"Professional with {years} years of experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    else:
        s1 = f"Professional with experience across {len(roles)} role{'s' if len(roles) != 1 else ''}"
    if employer and title:
        s1 += f", most recently at {employer}"
    s1 += "."

    # sentence 2: evidenced strengths aligned to the target
    target_set = set(target_skills)
    supported_unique = [s for s in dict.fromkeys(supported_skills) if s]
    if supported_unique:
        aligned = [s for s in supported_unique if s in target_set][:5] or supported_unique[:5]
        s2 = f"Evidenced strengths include {', '.join(aligned[:-1])}{' and ' if len(aligned) > 1 else ''}{aligned[-1]}." if len(aligned) > 1 else f"Evidenced strength: {aligned[0]}."
    else:
        # fall back to strongest listed skills from the resume
        listed = [item["canonical"] or item["name"] for item in (content.get("skills") or []) if item.get("canonical") and item.get("origin") == "listed"]
        listed = list(dict.fromkeys(listed))[:4]
        s2 = f"Evidenced strengths include {', '.join(listed[:-1])}{' and ' if len(listed) > 1 else ''}{listed[-1]}." if len(listed) > 1 else (f"Core skill: {listed[0]}." if listed else "")

    # sentence 3: target intent
    focus = (supported_unique[:1] or [s for s in target_skills if s in target_set][:1] or [title or "this experience"])[0]
    if target_label:
        s3 = f"Targeting {target_label} roles to apply {focus} and deliver immediate, evidence-based contribution."
    else:
        s3 = f"Focused on delivering measurable results through {focus}."

    parts = [p for p in (s1, s2, s3) if p]
    summary = " ".join(parts)
    # keep it scannable
    words = summary.split()
    if len(words) > 118:
        summary = " ".join(words[:118]).rstrip(",;") + "."
    return summary


def _extract_target(user_id: str, payload: StudioChangeSetRequest) -> dict[str, Any]:
    db = get_db()
    t = payload.target
    if payload.target_type == "job":
        if not t.job_id:
            raise ValidationError("Select a saved job to tailor for.")
        job = db.query_one("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (t.job_id, user_id))
        if not job:
            raise NotFoundError("Job not found.")
        parsed = json_loads(job["extracted_json"], {}) or {}
        skills = [s["name"] for s in parsed.get("required_skills", [])] + [s["name"] for s in parsed.get("preferred_skills", [])]
        label = f"{job['title']} at {job['employer']}"
        return {
            "type": "job", "label": label, "job_id": job["id"], "job_title": job["title"], "employer": job["employer"],
            "skills": skills, "required_skills": [s["name"] for s in parsed.get("required_skills", [])],
            "preferred_skills": [s["name"] for s in parsed.get("preferred_skills", [])],
            "responsibilities": parsed.get("responsibilities", [])[:8], "industry_hint": parsed.get("industry_hint"),
            "industry_id": (parsed.get("industry_hint") or {}).get("id"),
        }
    if payload.target_type == "industry":
        if not t.industry_id:
            raise ValidationError("Select an industry to tailor for.")
        tp = target_profile(t.industry_id, t.role)
        if not tp:
            raise NotFoundError("Industry not found.")
        label = f"{tp['role_title']} · {tp['industry']['name']}" if tp["role_title"] else tp["industry"]["name"]
        return {
            "type": "industry", "label": label, "industry_id": tp["industry"]["id"], "industry_name": tp["industry"]["name"],
            "role": tp["role_title"], "skills": tp["required_skills"] + tp["preferred_skills"],
            "required_skills": tp["required_skills"], "preferred_skills": tp["preferred_skills"],
            "responsibilities": [], "industry_hint": {"id": tp["industry"]["id"], "name": tp["industry"]["name"]},
        }
    # role
    role = (t.role or "").strip()
    label = (t.label or "").strip() or role
    skills: list[str] = []
    required: list[str] = []
    preferred: list[str] = []
    industry_id = t.industry_id
    if industry_id:
        tp = target_profile(industry_id, role or None)
        if tp:
            skills = tp["required_skills"] + tp["preferred_skills"]
            required, preferred = tp["required_skills"], tp["preferred_skills"]
            if not label:
                label = tp["role_title"] or tp["industry"]["name"]
    if not label:
        raise ValidationError("Enter a target role title (for example 'Data Analyst') or choose an industry.")
    return {"type": "role", "label": label, "role": role or label, "industry_id": industry_id, "skills": skills, "required_skills": required, "preferred_skills": preferred, "responsibilities": [], "industry_hint": None}


def _supported_and_gaps(target: dict[str, Any], content: dict[str, Any], inventory: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify target skills: evidenced (supported), transferable bridge, or keyword gap."""
    by_name = {s["name"].lower(): s for s in inventory["skills"]}
    inv_names = [s["name"] for s in inventory["skills"]]
    # text corpus for excerpt lookup
    bullet_texts: list[str] = []
    for role in content.get("experience") or []:
        for b in role.get("bullets") or []:
            if b.get("text"):
                bullet_texts.append(b["text"])
    summary_text = (content.get("summary") or {}).get("text") if isinstance(content.get("summary"), dict) else ""
    corpus = " ".join(bullet_texts + [summary_text or ""])
    supported: list[dict[str, Any]] = []
    bridges: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for skill in list(dict.fromkeys(target.get("skills") or [])):
        entry = by_name.get(skill.lower())
        if entry is not None:
            excerpt = ""
            for src in entry.get("sources", []):
                if src.get("detail"):
                    excerpt = src["detail"]
                    break
            if not excerpt:
                for b in bullet_texts:
                    if any(m["name"] == skill for m in find_skills(b)):
                        excerpt = b
                        break
            supported.append({"skill": skill, "status": entry["status"], "evidence": excerpt or f"Evidenced as: {entry['name']}", "via": entry["name"]})
            continue
        related = transferable_bridges(inv_names, skill)
        if related:
            bridges.append({"skill": skill, "bridges": related[:2], "why": related[0]["why"]})
            continue
        gaps.append({"skill": skill, "reason": "not_evidenced", "note": "Not found in your resume, profile or evidence bank. It was NOT added to your resume — only add it after you have genuine experience or coursework."})
    return supported, bridges, gaps


# --------------------------------------------------------------------------- #
# AI augmentation (grounded, optional)
# --------------------------------------------------------------------------- #
def _ai_rewrite_summary(user_id: str, original: str, target: dict[str, Any], supported: list[dict[str, Any]], content: dict[str, Any], raw_text: str) -> tuple[dict[str, Any] | None, bool]:
    """Returns (accepted_proposal_or_None, provider_available)."""
    system = (
        "You are a resume editor. Rewrite the professional summary for a specific target role using ONLY facts evidenced in the provided resume data. "
        "Do not invent employers, titles, technologies, certifications, years of experience, metrics or achievements. "
        "Do not add any number that does not already appear in the source facts. Keep it 45–110 words, no first-person pronouns. "
        "Return JSON only: {\"summary\": \"...\", \"rationale\": \"one sentence\"}"
    )
    facts = {
        "current_summary": original,
        "latest_title": (_latest_role(content) or {}).get("title"),
        "latest_employer": (_latest_role(content) or {}).get("employer"),
        "years_experience_evidenced": (content.get("stats") or {}).get("total_experience_years"),
        "roles_evidenced": len([r for r in (content.get("experience") or []) if r.get("title") or r.get("employer")]),
        "evidenced_skills_aligned_with_target": [s["skill"] for s in supported][:8],
        "other_listed_skills": [i.get("name") for i in (content.get("skills") or []) if i.get("origin") == "listed"][:20],
        "target_label": target["label"],
    }
    prompt = f"Target role: {target['label']}\nResume facts (JSON):\n{json_dumps(facts)}\n\nWrite the improved summary."
    result = try_llm_json(user_id, system, prompt, max_tokens=700)
    if not result.get("ok") or not isinstance(result.get("data"), dict):
        return None, False
    summary = str(result["data"].get("summary") or "").strip()
    if not summary or len(summary.split()) < 25 or len(summary.split()) > 150:
        return None, True
    if re.search(r"\b(I|I'm|my|me)\b", summary):
        return None, True
    fact_numbers = " ".join(str(x) for x in [facts.get("years_experience_evidenced"), facts.get("roles_evidenced"), len(facts["evidenced_skills_aligned_with_target"]), len(facts["other_listed_skills"])] if x is not None)
    grounding = _grounding_check(summary, [raw_text, original, fact_numbers])
    if not grounding["passed"]:
        return None, True
    new_proper = _new_proper_nouns(summary, " ".join([raw_text, target["label"]]))
    if new_proper:
        return None, True
    rationale = str(result["data"].get("rationale") or "Rewritten to foreground evidence-backed strengths relevant to the target role.")[:400]
    return {"summary": summary, "rationale": rationale, "generated_by": result["generated_by"], "grounding": grounding}, True


def _ai_rewrite_bullet(user_id: str, bullet: str, target: dict[str, Any], role_title: str | None) -> tuple[dict[str, Any] | None, bool]:
    """Returns (accepted_proposal_or_None, provider_available)."""
    system = (
        "You are a resume editor. Rewrite ONE experience bullet so it is clearer, starts with a strong action verb and emphasises the aspects most relevant to the target role. "
        "STRICT RULES: keep every fact from the original bullet; never add numbers, tools, employers, titles, degrees or outcomes that are not in the original bullet; "
        "do not add new proper nouns; keep it under 38 words. Return JSON only: {\"proposed_text\": \"...\", \"rationale\": \"one sentence\"}"
    )
    prompt = f"Target role: {target['label']}\nRole: {role_title or 'not specified'}\nOriginal bullet: {bullet}\n\nRewrite the bullet."
    result = try_llm_json(user_id, system, prompt, max_tokens=400)
    if not result.get("ok") or not isinstance(result.get("data"), dict):
        return None, False
    proposed = re.sub(r"\s+", " ", str(result["data"].get("proposed_text") or "").strip())
    if not proposed or proposed.rstrip(".") == bullet.rstrip("."):
        return None, True
    if len(proposed.split()) > max(38, len(bullet.split()) + 10) or len(proposed) > 420:
        return None, True
    grounding = _grounding_check(proposed, [bullet])
    if not grounding["passed"]:
        return None, True
    new_proper = _new_proper_nouns(proposed, bullet)
    if new_proper:
        return None, True
    if not re.match(r"^[A-Z][a-z]+", proposed):
        return None, True
    rationale = str(result["data"].get("rationale") or "Reworked for clarity and relevance to the target role.")[:400]
    return {"proposed_text": proposed, "rationale": rationale, "generated_by": result["generated_by"], "grounding": grounding}, True


# --------------------------------------------------------------------------- #
# Change set generation
# --------------------------------------------------------------------------- #
def _change_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "change_set_id": row["change_set_id"],
        "order_index": row["order_index"],
        "change_type": row["change_type"],
        "section": row["section"],
        "target_path": row["target_path"],
        "target_label": row["target_label"],
        "original_text": row["original_text"],
        "proposed_text": row["proposed_text"],
        "generated_text": row.get("generated_text") if row.get("generated_text") is not None else row["proposed_text"],
        "rationale": row["rationale"],
        "evidence": json_loads(row["evidence_json"], []) or [],
        "status": row["status"],
        "review_category": row.get("review_category") or "supported",
        "edited": bool(row["edited"]),
        "grounding": json_loads(row["grounding_json"], None),
        "generated_grounding": json_loads(row.get("generated_grounding_json"), None),
        "generated_by": row["generated_by"],
        "created_at": row["created_at"],
        "reviewed_at": row["reviewed_at"],
    }


def get_change_set_detail(user_id: str, set_id: str) -> dict[str, Any]:
    db = get_db()
    cs = db.query_one("SELECT * FROM resume_change_sets WHERE id = ? AND user_id = ?", (set_id, user_id))
    if not cs:
        raise NotFoundError("Change set not found.")
    changes = db.query("SELECT * FROM resume_changes WHERE user_id = ? AND change_set_id = ? ORDER BY order_index", (user_id, set_id))
    public_changes = [_change_public(c) for c in changes]
    counts = {"total": len(public_changes), "proposed": sum(1 for c in public_changes if c["status"] == "proposed"), "accepted": sum(1 for c in public_changes if c["status"] == "accepted"), "rejected": sum(1 for c in public_changes if c["status"] == "rejected"), "edited": sum(1 for c in public_changes if c["edited"])}
    base = db.query_one("SELECT version_number, label, source, created_at FROM resume_versions WHERE id = ? AND user_id = ?", (cs["base_version_id"], user_id))
    applied = None
    if cs["applied_version_id"]:
        v = db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (cs["applied_version_id"], user_id))
        if v:
            applied = {"id": v["id"], "version_number": v["version_number"], "label": v["label"], "created_at": v["created_at"], "quality": json_loads(v.get("quality_json"), {}) or {}}
            applied["quality"] = {"score": applied["quality"].get("score"), "grade": applied["quality"].get("grade")}
    resume = db.query_one("SELECT title FROM resumes WHERE id = ? AND user_id = ?", (cs["resume_id"], user_id))
    return {
        "id": cs["id"], "resume_id": cs["resume_id"], "resume_title": resume["title"] if resume else None,
        "base_version_id": cs["base_version_id"], "base_version": base,
        "target_type": cs["target_type"], "target_label": cs["target_label"], "target": json_loads(cs["target_json"], {}) or {},
        "title": cs["title"], "generated_by": cs["generated_by"],
        "keyword_gaps": json_loads(cs["keyword_gaps_json"], []) or [], "notes": json_loads(cs["notes_json"], []) or [],
        "improvement": json_loads(cs.get("improvement_json"), None),
        "applied_version_id": cs["applied_version_id"], "applied_version": applied,
        "changes": public_changes, "counts": counts, "created_at": cs["created_at"], "updated_at": cs["updated_at"],
    }


def create_change_set(user_id: str, payload: StudioChangeSetRequest) -> dict[str, Any]:
    db = get_db()
    base = get_active_content(user_id, payload.resume_id, payload.version_id)
    content = base["content"]
    raw_text = base["raw_text"]
    target = _extract_target(user_id, payload)
    inventory = get_skill_inventory(user_id)
    supported, bridges, gaps = _supported_and_gaps(target, content, inventory)

    target_skills = target.get("skills") or []
    supported_names = [s["skill"] for s in supported]
    proposals: list[dict[str, Any]] = []
    notes: list[str] = []

    def add_proposal(change_type: str, section: str, target_path: str, target_label: str | None, original_text: str, proposed_text: str, rationale: str, evidence: list[str] | None = None, grounding: dict | None = None, generated_by: str = "builtin") -> None:
        proposals.append({
            "change_type": change_type, "section": section, "target_path": target_path, "target_label": target_label,
            "original_text": original_text, "proposed_text": proposed_text, "rationale": rationale,
            "evidence": evidence or [], "grounding": grounding, "generated_by": generated_by,
        })

    # ---------- 1. Professional summary ----------
    original_summary = ((content.get("summary") or {}).get("text") if isinstance(content.get("summary"), dict) else "") or ""
    deterministic_summary = rewrite_summary_deterministic(content, target["label"], supported_names, target_skills)
    summary_candidate = None
    ai_used = False
    provider_ok = False
    if original_summary or content.get("experience"):
        ai_sum, provider_ok = _ai_rewrite_summary(user_id, original_summary, target, supported, content, raw_text)
        if ai_sum and ai_sum["summary"].strip() != original_summary.strip():
            summary_candidate = ai_sum
            ai_used = True
    if summary_candidate is None:
        if deterministic_summary.strip() != original_summary.strip():
            role_count = len([r for r in (content.get("experience") or []) if r.get("title") or r.get("employer")])
            derived_facts = " ".join(str(x) for x in [(content.get("stats") or {}).get("total_experience_years"), role_count, len(supported_names)] if x is not None)
            summary_candidate = {
                "summary": deterministic_summary,
                "rationale": "Reworked to foreground your most recent title, total experience and the evidence-backed strengths that match the target. Only facts already in your resume were used.",
                "generated_by": "builtin",
                "grounding": _grounding_check(deterministic_summary, [raw_text, original_summary, derived_facts]),
            }
    if summary_candidate:
        add_proposal(
            "rewrite_summary", "summary", "summary", "Professional Summary", original_summary, summary_candidate["summary"],
            summary_candidate["rationale"], evidence=[e for e in [original_summary[:220]] if e] or ["Generated from your resume's evidenced facts."],
            grounding=summary_candidate.get("grounding"), generated_by=summary_candidate["generated_by"],
        )

    # ---------- 2. Bullet rewrites ----------
    bullet_refs: list[tuple[int, int, str, str]] = []  # role_idx, bullet_idx, text, role title
    for r_idx, role in enumerate(content.get("experience") or []):
        for b_idx, bullet in enumerate(role.get("bullets") or []):
            text = (bullet.get("text") or "").strip()
            if text:
                bullet_refs.append((r_idx, b_idx, text, role.get("title") or role.get("employer") or "role"))

    target_query = " ".join(target_skills + (target.get("responsibilities") or [])[:4]) or target["label"]
    relevance_ranked = sorted(
        [(text_similarity(target_query, text), r_idx, b_idx, text, role_title) for r_idx, b_idx, text, role_title in bullet_refs],
        key=lambda x: -x[0],
    )
    # 2a. AI-tailored rewrites for the most target-relevant bullets (grounded); at most 3
    ai_bullet_paths: set[str] = set()
    if provider_ok:
        for sim, r_idx, b_idx, text, role_title in relevance_ranked[:3]:
            if sim <= 0.05:
                break
            ai_b, still_ok = _ai_rewrite_bullet(user_id, text, target, role_title)
            if not still_ok:
                break  # provider became unavailable → deterministic path
            if not ai_b:
                continue  # this rewrite failed grounding; try the next relevant bullet
            ai_used = True
            ai_bullet_paths.add(f"experience.{r_idx}.bullets.{b_idx}")
            grounding = ai_b.get("grounding") or {}
            add_proposal(
                "rewrite_bullet", "experience", f"experience.{r_idx}.bullets.{b_idx}", f"{role_title} — bullet {b_idx + 1}", text, ai_b["proposed_text"],
                ai_b["rationale"] + " Numbers and named entities were checked against the original bullet.",
                evidence=[f"Original bullet: {text[:240]}"] + ([f"Target alignment: {target['label']}"] if target["label"] else []),
                grounding=grounding, generated_by=ai_b["generated_by"],
            )
    # 2b. deterministic weak-lead-in / filler fixes for other bullets
    for r_idx, b_idx, text, role_title in bullet_refs:
        path = f"experience.{r_idx}.bullets.{b_idx}"
        if path in ai_bullet_paths:
            continue
        fixed = rewrite_bullet_deterministic(text)
        if fixed:
            new_text, rationale = fixed
            add_proposal(
                "rewrite_bullet", "experience", path, f"{role_title} — bullet {b_idx + 1}", text, new_text,
                rationale + " The facts and metrics in your original bullet are unchanged.",
                evidence=[f"Original bullet: {text[:240]}"], grounding=_grounding_check(new_text, [text]), generated_by="builtin",
            )
        if len([p for p in proposals if p["change_type"] == "rewrite_bullet"]) >= 5:
            break

    # ---------- 3. Remove duplicate bullets ----------
    seen_norm: dict[str, str] = {}
    for r_idx, b_idx, text, role_title in bullet_refs:
        norm = re.sub(r"[^a-z0-9 ]", "", text.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        if not norm:
            continue
        if norm in seen_norm:
            add_proposal(
                "remove_bullet", "experience", f"experience.{r_idx}.bullets.{b_idx}", f"{role_title} — bullet {b_idx + 1}", text, "",
                f"Duplicate of a bullet already used in {seen_norm[norm]}. Removing it avoids repetition and frees space for distinct evidence.",
                evidence=[f"Original bullet: {text[:240]}"], generated_by="builtin",
            )
        else:
            seen_norm[norm] = role_title

    # ---------- 4. Add evidenced target skills that are missing from the skills section ----------
    listed_canonical: set[str] = set()
    listed_raw: set[str] = set()
    for item in (content.get("skills") or []) + (content.get("tools") or []):
        listed_raw.add(str(item.get("name") or "").lower())
        canonical = item.get("canonical") or resolve_skill(str(item.get("name") or ""))
        if canonical:
            listed_canonical.add(canonical.lower())
    skill_adds = 0
    for s in supported:
        skill = s["skill"]
        if skill.lower() in listed_canonical or skill.lower() in listed_raw:
            continue
        if s["status"] not in ("explicit", "verified", "profile"):
            continue  # don't add merely inferred skills as explicit claims
        sdef = SKILLS.get(skill)
        if sdef is None:
            continue
        category = FAMILY_LABELS.get(sdef.family, "Skills")
        level = "tools" if sdef.kind in ("tool", "technology") else "skills"
        add_proposal(
            "add_skill", "skills", f"{level}.add", category, "", skill,
            f"Add '{skill}' to your skills section because your evidence already supports it ({s['evidence'][:160]}). It is required or preferred for the target role.",
            evidence=[s["evidence"][:260]], grounding={"passed": True, "new_numbers": [], "note": "No new claims: skill is supported by existing evidence."}, generated_by="builtin",
        )
        listed_canonical.add(skill.lower())
        skill_adds += 1
        if skill_adds >= 5:
            break

    # ---------- 5. Notes (not edits) ----------
    no_metric = [1 for r_idx, b_idx, text, _ in bullet_refs if not extract_metrics(text)]
    if no_metric:
        notes.append(f"{len(no_metric)} of {len(bullet_refs)} bullets contain no measurable result. Futurionyx did not add numbers — add real metrics where you can, or approve other changes and enrich the bullets yourself.")
    if gaps:
        notes.append(f"{len(gaps)} target skill(s) are not evidenced in your profile, resume or evidence bank and were deliberately NOT added to your resume: {', '.join(g['skill'] for g in gaps[:8])}. Consider learning them (see Skills Gap Analysis) before claiming them.")
    if bridges:
        notes.append(f"{len(bridges)} target skill(s) have transferable bridges in your experience: {', '.join(b['skill'] + ' ← ' + b['bridges'][0]['from_skill'] for b in bridges[:5])}. Use them in interviews and cover letters rather than overstating them on the resume.")
    if payload.instructions:
        notes.append("Your extra instruction was: “" + payload.instructions.strip()[:300] + "”. Built-in suggestions ignore free-form instructions; connect an AI provider for instruction-aware rewrites.")
    if not target_skills:
        notes.append("No structured skill requirements were available for this target, so the summary and bullets were improved for clarity and relevance rather than optimised against a specific skills list. Choose an industry or save a job for deeper tailoring.")
    if not [p for p in proposals if p["change_type"] in ("rewrite_summary", "rewrite_bullet", "add_skill", "remove_bullet")]:
        notes.append("Your resume already looks well aligned for this target: no grounded changes were generated. Try a different target or add richer evidence to your evidence bank.")

    # persist
    now = utcnow()
    set_id = new_id("cset")
    generated_by = "builtin" if not ai_used else "ai_assisted"
    title = f"Tailoring for {target['label']}"
    keyword_gaps = [{"skill": g["skill"], "reason": g["reason"], "note": g["note"]} for g in gaps]
    db.execute(
        "INSERT INTO resume_change_sets (id, user_id, resume_id, base_version_id, target_type, target_label, target_json, title, generated_by, keyword_gaps_json, notes_json, applied_version_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
        (set_id, user_id, base["resume_id"], base["version_id"], payload.target_type, target["label"], json_dumps(target), title[:160], generated_by, json_dumps(keyword_gaps), json_dumps(notes), now, now),
    )
    for idx, p in enumerate(proposals):
        grounding_json = json_dumps(p["grounding"]) if p.get("grounding") else None
        db.execute(
            "INSERT INTO resume_changes (id, user_id, change_set_id, order_index, change_type, section, target_path, target_label, original_text, proposed_text, generated_text, rationale, evidence_json, status, edited, grounding_json, generated_grounding_json, generated_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', 0, ?, ?, ?, ?)",
            (new_id("chg"), user_id, set_id, idx, p["change_type"], p["section"], p["target_path"], p["target_label"], p["original_text"], p["proposed_text"], p["proposed_text"], p["rationale"], json_dumps(p["evidence"]), grounding_json, grounding_json, p["generated_by"], now),
        )
    log_activity(
        user_id, "studio_generated", f"Tailoring proposals generated for {target['label']}",
        f"{len(proposals)} reviewable change(s) proposed · {skill_adds} skill addition(s) · {len(gaps)} unevidenced keyword(s) excluded · engine: {generated_by}.",
        "resume", base["resume_id"],
    )
    detail = get_change_set_detail(user_id, set_id)
    detail["base_content_quality"] = base.get("quality")
    return detail


def list_change_sets(user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    rows = get_db().query("SELECT * FROM resume_change_sets WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit))
    out = []
    for r in rows:
        counts = get_db().query_one("SELECT COUNT(*) AS total, SUM(CASE WHEN status = 'accepted' THEN 1 ELSE 0 END) AS accepted, SUM(CASE WHEN status = 'proposed' THEN 1 ELSE 0 END) AS proposed FROM resume_changes WHERE user_id = ? AND change_set_id = ?", (user_id, r["id"])) or {}
        out.append({
            "id": r["id"], "resume_id": r["resume_id"], "title": r["title"], "target_type": r["target_type"], "target_label": r["target_label"],
            "base_version_id": r["base_version_id"], "applied_version_id": r["applied_version_id"], "generated_by": r["generated_by"],
            "counts": {"total": counts.get("total") or 0, "accepted": counts.get("accepted") or 0, "proposed": counts.get("proposed") or 0},
            "created_at": r["created_at"], "updated_at": r["updated_at"],
        })
    return out


def review_change(user_id: str, change_id: str, action: str, proposed_text: str | None = None) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM resume_changes WHERE id = ? AND user_id = ?", (change_id, user_id))
    if not row:
        raise NotFoundError("Proposed change not found.")
    cs = db.query_one("SELECT * FROM resume_change_sets WHERE id = ? AND user_id = ?", (row["change_set_id"], user_id))
    if not cs:
        raise NotFoundError("Change set not found.")
    if cs["applied_version_id"]:
        raise AppError("This change set has already been applied to a new resume version and can no longer be modified.", 409, "change_set_applied")
    now = utcnow()
    generated_text = row.get("generated_text") if row.get("generated_text") is not None else row["proposed_text"]
    generated_grounding = json_loads(row.get("generated_grounding_json"), None)
    if action == "accept":
        locked_text = row["change_type"] in ("remove_bullet", "confirm_skill")
        text = row["proposed_text"] if (locked_text or proposed_text is None) else proposed_text.strip()
        if row["change_type"] != "remove_bullet" and len(text) < 3:
            raise ValidationError("The proposed text cannot be empty. Edit it or reject the change instead.")
        if len(text) > 6000:
            raise ValidationError("The proposed text is too long.")
        if row["change_type"] == "rewrite_summary" and len(text.split()) < 15:
            raise ValidationError("A professional summary should be at least 15 words. Edit the text or reject the change.")
        edited = 1 if text != generated_text else 0
        if row["change_type"] in ("remove_bullet", "confirm_skill"):
            grounding = json_loads(row.get("grounding_json"), None)
        elif text == generated_text:
            # unchanged from the generated proposal → keep its original grounding report
            grounding = generated_grounding if generated_grounding is not None else json_loads(row.get("grounding_json"), None)
        else:
            # user-edited text → recompute grounding against the source facts
            original_sources = [row["original_text"], generated_text]
            if row["change_type"] == "rewrite_summary":
                # summary edits may reference numbers that exist anywhere in the base resume or are derived stats
                base = db.query_one("SELECT raw_text, extracted_json FROM resume_versions WHERE id = ? AND user_id = ?", (cs["base_version_id"], user_id))
                original_sources.append((base or {}).get("raw_text", ""))
                extracted = json_loads((base or {}).get("extracted_json"), {}) or {}
                stats = extracted.get("stats") or {}
                roles_count = len(extracted.get("experience") or [])
                original_sources.append(" ".join(str(x) for x in [stats.get("total_experience_years"), stats.get("role_count"), roles_count] if x is not None))
            grounding = _grounding_check(text, original_sources)
        db.execute(
            "UPDATE resume_changes SET status = 'accepted', proposed_text = ?, edited = ?, grounding_json = ?, reviewed_at = ? WHERE id = ? AND user_id = ?",
            (text, edited, json_dumps(grounding) if grounding else None, now, change_id, user_id),
        )
    elif action == "reject":
        db.execute("UPDATE resume_changes SET status = 'rejected', reviewed_at = ? WHERE id = ? AND user_id = ?", (now, change_id, user_id))
    else:  # reset → discard edits and restore the originally generated proposal
        db.execute("UPDATE resume_changes SET status = 'proposed', proposed_text = ?, edited = 0, grounding_json = ?, reviewed_at = NULL WHERE id = ? AND user_id = ?", (generated_text, json_dumps(generated_grounding) if generated_grounding is not None else None, change_id, user_id))
    db.execute("UPDATE resume_change_sets SET updated_at = ? WHERE id = ? AND user_id = ?", (now, row["change_set_id"], user_id))
    updated = db.query_one("SELECT * FROM resume_changes WHERE id = ? AND user_id = ?", (change_id, user_id))
    detail = get_change_set_detail(user_id, row["change_set_id"])
    return {"change": _change_public(updated), "counts": detail["counts"]}


def _apply_change_to_content(content: dict[str, Any], change: dict[str, Any]) -> bool:
    path = change["target_path"]
    ctype = change["change_type"]
    if ctype == "rewrite_summary" or path == "summary":
        old = content.get("summary") or {}
        base = dict(old) if isinstance(old, dict) else {}
        base.update({
            "text": change["proposed_text"], "source_section": "Summary", "source_excerpt": change["proposed_text"][:600],
            "verification_status": "explicit", "confidence": 0.85, "word_count": len(change["proposed_text"].split()),
            "origin": "studio_revision", "change_id": change["id"],
        })
        content["summary"] = base
        return True
    if ctype == "rewrite_bullet":
        m = re.match(r"^experience\.(\d+)\.bullets\.(\d+)$", path)
        if not m:
            return False
        r_idx, b_idx = int(m.group(1)), int(m.group(2))
        roles = content.get("experience") or []
        if r_idx >= len(roles) or b_idx >= len(roles[r_idx].get("bullets") or []):
            return False
        bullet = roles[r_idx]["bullets"][b_idx]
        bullet["text"] = change["proposed_text"]
        bullet["source_excerpt"] = change["proposed_text"][:400]
        metrics = extract_metrics(change["proposed_text"])
        bullet["has_metric"] = bool(metrics)
        bullet["metric_texts"] = metrics
        bullet["revised"] = True
        bullet["change_id"] = change["id"]
        return True
    if ctype == "add_skill":
        skill = change["proposed_text"].strip()
        if not skill:
            return False
        canonical = resolve_skill(skill) or skill
        existing = {str(i.get("name") or "").lower() for i in (content.get("skills") or []) + (content.get("tools") or [])}
        existing_canon = {(i.get("canonical") or "").lower() for i in (content.get("skills") or []) + (content.get("tools") or [])}
        if skill.lower() in existing or canonical.lower() in existing_canon:
            return False
        sdef = SKILLS.get(canonical)
        is_tool = bool(sdef and sdef.kind in ("tool", "technology"))
        category = change.get("target_label") or (FAMILY_LABELS.get(sdef.family, "Skills") if sdef else "Skills")
        record = {
            "name": skill, "canonical": canonical if sdef else None, "category": category,
            "family": sdef.family if sdef else None, "kind": "tool" if is_tool else "skill",
            "source_section": "Resume Studio", "source_excerpt": f"Added from evidence: {change['rationale'][:240]}",
            "verification_status": "explicit", "confidence": 0.9, "origin": "listed", "added_by_studio": True,
        }
        (content.setdefault("tools", []) if is_tool else content.setdefault("skills", [])).append(record)
        return True
    if ctype == "confirm_skill":
        # Explicit user confirmation of an inferred skill that already exists in the resume.
        skill = (change.get("proposed_text") or "").strip()
        if not skill:
            return False
        target = skill.lower()
        for key in ("skills", "tools"):
            for item in content.get(key) or []:
                names = {
                    str(item.get("name") or "").lower(),
                    str(item.get("canonical") or "").lower(),
                }
                resolved = (resolve_skill(str(item.get("name") or "")) or "").lower()
                if target in names or (resolved and resolved == target):
                    if item.get("verification_status") == "explicit" and item.get("origin") == "listed":
                        return False
                    item["verification_status"] = "explicit"
                    item["origin"] = "listed"
                    item["confirmed_by_user"] = True
                    item["confidence"] = max(float(item.get("confidence") or 0.0), 0.9)
                    item["source_excerpt"] = (str(item.get("source_excerpt") or item.get("name") or ""))[:400]
                    return True
        return False
    return False


def apply_change_set(user_id: str, set_id: str) -> dict[str, Any]:
    db = get_db()
    cs = db.query_one("SELECT * FROM resume_change_sets WHERE id = ? AND user_id = ?", (set_id, user_id))
    if not cs:
        raise NotFoundError("Change set not found.")
    if cs["applied_version_id"]:
        raise AppError("This change set has already been applied. Generate a new set to make further edits.", 409, "change_set_applied")
    changes = db.query("SELECT * FROM resume_changes WHERE user_id = ? AND change_set_id = ? ORDER BY order_index", (user_id, set_id))
    accepted = [c for c in changes if c["status"] == "accepted"]
    if not accepted:
        raise ValidationError("Accept at least one proposed change before applying. Nothing was changed.")
    base = db.query_one("SELECT * FROM resume_versions WHERE id = ? AND user_id = ?", (cs["base_version_id"], user_id))
    if not base:
        raise NotFoundError("Base resume version no longer exists.")
    content = copy.deepcopy(json_loads(base["extracted_json"], {}) or {})
    applied_ids: list[str] = []
    skipped: list[str] = []
    # Non-removal edits first
    for change in accepted:
        if change["change_type"] == "remove_bullet":
            continue
        try:
            ok = _apply_change_to_content(content, change)
        except Exception:
            ok = False
        (applied_ids if ok else skipped).append(change["id"])
    # Removals last, descending per role so indices stay valid
    removals: list[tuple[int, int, dict[str, Any]]] = []
    for change in accepted:
        if change["change_type"] != "remove_bullet":
            continue
        m = re.match(r"^experience\.(\d+)\.bullets\.(\d+)$", change["target_path"])
        if m:
            removals.append((int(m.group(1)), int(m.group(2)), change))
    for r_idx, b_idx, change in sorted(removals, key=lambda t: (-t[0], -t[1])):
        roles = content.get("experience") or []
        if r_idx < len(roles) and b_idx < len(roles[r_idx].get("bullets") or []):
            roles[r_idx]["bullets"].pop(b_idx)
            applied_ids.append(change["id"])
        else:
            skipped.append(change["id"])
    if not applied_ids:
        raise ValidationError("None of the accepted changes could be applied to the base version (the content may have changed). Generate a new set and try again.")

    # Recompute derived fields on the new content snapshot
    roles = content.get("experience") or []
    accomplishments: list[dict[str, Any]] = []
    for r_idx, role in enumerate(roles):
        for b_idx, bullet in enumerate(role.get("bullets") or []):
            metrics = extract_metrics(bullet.get("text", ""))
            bullet["has_metric"] = bool(metrics)
            bullet["metric_texts"] = metrics
            if metrics:
                accomplishments.append({
                    "text": bullet["text"], "metric_texts": metrics,
                    "source_section": f"Experience — {role.get('employer') or role.get('title') or 'role'}",
                    "role_index": r_idx, "bullet_index": b_idx, "verification_status": "explicit",
                })
    summary = content.get("summary")
    if isinstance(summary, dict) and summary.get("text"):
        for sentence in re.split(r"(?<=[.!?])\s+", summary["text"]):
            metrics = extract_metrics(sentence)
            if metrics:
                accomplishments.append({"text": sentence.strip(), "metric_texts": metrics, "source_section": "Summary", "role_index": None, "bullet_index": None, "verification_status": "explicit"})
    content["accomplishments"] = accomplishments
    stats = content.setdefault("stats", {})
    bullets_all = [b for r in roles for b in r.get("bullets") or []]
    stats["bullet_count"] = len(bullets_all)
    stats["quantified_bullet_count"] = sum(1 for b in bullets_all if b.get("has_metric"))
    stats["role_count"] = len(roles)
    stats["skill_count"] = len(content.get("skills") or [])
    stats["tool_count"] = len(content.get("tools") or [])
    stats["explicit_skill_count"] = sum(1 for s in (content.get("skills") or []) + (content.get("tools") or []) if s.get("verification_status") == "explicit")
    stats["inferred_skill_count"] = sum(1 for s in (content.get("skills") or []) + (content.get("tools") or []) if s.get("verification_status") == "inferred")
    stats["accomplishment_count"] = len(accomplishments)
    missing = []
    if not content.get("summary"):
        missing.append("summary")
    if not (content.get("skills") or content.get("tools")):
        missing.append("skills")
    if not roles:
        missing.append("experience")
    if not content.get("education"):
        missing.append("education")
    if not content.get("certifications"):
        missing.append("certifications")
    if not content.get("projects"):
        missing.append("projects")
    content["missing_sections"] = missing

    raw_text = render_resume_text(content)
    quality = analyze_quality(content, raw_text)
    is_master_improvement = cs["target_type"] == "career_direction"
    if is_master_improvement:
        label = f"Master update: {cs['target_label']}"[:120]
        meta = {
            "change_set_id": set_id, "target_type": cs["target_type"], "target_label": cs["target_label"],
            "accepted_change_ids": applied_ids, "skipped_change_ids": skipped, "generated_by": cs["generated_by"],
            "generated_from_version_id": cs["base_version_id"], "origin": "master_resume_improvement",
            "career_direction": cs["target_label"],
        }
    else:
        label = f"Tailored: {cs['target_label']}"[:120]
        meta = {
            "change_set_id": set_id, "target_type": cs["target_type"], "target_label": cs["target_label"],
            "accepted_change_ids": applied_ids, "skipped_change_ids": skipped, "generated_by": cs["generated_by"],
            "generated_from_version_id": cs["base_version_id"], "origin": "studio",
        }
    version_row = _create_version_record(
        user_id, cs["resume_id"], label=label, source="generated", raw_text=raw_text,
        extracted=content, quality=quality, base_version_id=cs["base_version_id"], generation_meta=meta,
    )
    now = utcnow()
    db.execute("UPDATE resumes SET active_version_id = ?, updated_at = ? WHERE id = ? AND user_id = ?", (version_row["id"], now, cs["resume_id"], user_id))
    db.execute("UPDATE resume_change_sets SET applied_version_id = ?, updated_at = ? WHERE id = ? AND user_id = ?", (version_row["id"], now, set_id, user_id))
    resume = db.query_one("SELECT is_master, title FROM resumes WHERE id = ? AND user_id = ?", (cs["resume_id"], user_id))
    if resume and resume["is_master"]:
        sync_resume_evidence(user_id, cs["resume_id"], version_row["id"], content)
    applied_title = f"Updated master resume generated: {resume['title'] if resume else 'resume'}" if is_master_improvement else f"Accepted changes applied: {resume['title'] if resume else 'resume'}"
    applied_detail = (
        f"New master version v{version_row['version_number']} created from {len(applied_ids)} accepted change(s) toward {cs['target_label']}; base version untouched. Quality score {quality['score']} ({quality['grade']})."
        if is_master_improvement
        else f"New version v{version_row['version_number']} created from {len(applied_ids)} accepted change(s); base version untouched. Quality score {quality['score']} ({quality['grade']})."
    )
    log_activity(user_id, "studio_applied", applied_title, applied_detail, "resume", cs["resume_id"])
    detail = get_change_set_detail(user_id, set_id)
    version_detail = get_version_detail(user_id, cs["resume_id"], version_row["id"])
    return {"change_set": detail, "version": version_detail}
