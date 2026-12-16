"""Skills gap analysis and career transition planning."""
from __future__ import annotations

from typing import Any

from ..core.utils import NotFoundError, json_dumps, json_loads, new_id, utcnow
from ..db import get_db, log_activity
from .evidence_service import get_active_resume_version, get_skill_inventory
from .industry.catalog import (
    CATALOG_VERSION,
    SOURCE_INFO,
    get_industry,
    industry_name,
    target_profile,
)
from .jobs.matcher import text_similarity
from .resume.taxonomy import (
    FAMILY_LABELS,
    SKILLS,
    family_label,
    project_ideas_for_skill,
    resolve_skill,
    resources_for_skill,
    transferable_bridges,
)

STATUS_LABELS = {"have": "You have this", "transferable": "Transferable foundation", "missing": "Not yet evidenced"}


def _inventory_maps(user_id: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    inv = get_skill_inventory(user_id)
    by_name = {s["name"].lower(): s for s in inv["skills"]}
    return inv, by_name


def _evaluate_skill(skill: str, inv_names: list[str], by_name: dict[str, dict[str, Any]], user_evidence_text: str) -> dict[str, Any]:
    key = skill.lower()
    entry = by_name.get(key)
    if entry is None:
        # raw label match fallback
        for s in by_name.values():
            if skill.lower() in [r.lower() for r in s.get("raw_names", [])]:
                entry = s
                break
    if entry is not None:
        strong = entry["status"] in ("verified", "profile", "explicit")
        return {
            "skill": skill,
            "status": "have",
            "status_label": STATUS_LABELS["have"],
            "strength": "strong" if strong else "partial",
            "evidence_status": entry["status"],
            "sources": entry.get("sources", [])[:2],
            "explanation": (
                f"You already evidence {skill} ({'confirmed or listed' if strong else 'inferred from your resume — confirm it'})."
                if strong else f"{skill} appears to be inferred from your resume. Confirm it in your evidence bank to count it as strong evidence."
            ),
            "bridges": [],
        }
    bridges = transferable_bridges(inv_names, skill)
    if bridges:
        return {
            "skill": skill,
            "status": "transferable",
            "status_label": STATUS_LABELS["transferable"],
            "strength": "partial",
            "evidence_status": "bridge",
            "sources": [],
            "explanation": f"You do not list {skill} directly, but {bridges[0]['from_skill']} gives you a closely related foundation.",
            "bridges": bridges,
        }
    return {
        "skill": skill,
        "status": "missing",
        "status_label": STATUS_LABELS["missing"],
        "strength": "none",
        "evidence_status": "missing",
        "sources": [],
        "explanation": f"No direct or closely related evidence for {skill} was found in your profile, resume or evidence bank yet.",
        "bridges": [],
    }


def _relevant_experience(user_id: str, target_skills: list[str]) -> list[dict[str, Any]]:
    """Find resume bullets / verified evidence most related to the target skills."""
    active = get_active_resume_version(user_id)
    pool: list[dict[str, str]] = []
    if active:
        extracted = json_loads(active.get("extracted_json"), {}) or {}
        for role in extracted.get("experience") or []:
            for b in role.get("bullets") or []:
                text = (b.get("text") or "").strip()
                if text:
                    pool.append({"text": text, "source": f"{role.get('employer') or 'Resume'} — {role.get('title') or 'role'}"})
    for row in get_db().query("SELECT * FROM evidence_items WHERE user_id = ? AND source_type IN ('discovery', 'manual') AND verification_status = 'verified'", (user_id,)):
        pool.append({"text": row["statement"], "source": f"Evidence bank ({row['title'] or row['category']})"})
    if not pool or not target_skills:
        return []
    query = " ".join(target_skills)
    scored: list[tuple[float, dict[str, str]]] = []
    seen: set[str] = set()
    for item in pool:
        key = item["text"].lower()[:100]
        if key in seen:
            continue
        seen.add(key)
        sim = text_similarity(query, item["text"])
        if sim > 0.05:
            scored.append((sim, item))
    scored.sort(key=lambda pair: -pair[0])
    return [{"text": item["text"], "source": item["source"], "relevance": round(sim * 100)} for sim, item in scored[:4]]


def _cert_already_held(cert: dict[str, Any], corpus: str) -> bool:
    name = cert["name"].lower()
    corpus_low = corpus.lower()
    if name in corpus_low:
        return True
    for token in ["cpa", "cfa", "cma", "cia", "pmp", "cissp", "cisa", "oscp", "ccsp", "cspo", "csm", "psm", "cqe", "rhia", "ccm", "cpc", "capp", "chda", "fache", "six sigma", "security+", "cysa+", "acls", "bls", "csmrn", "asq", "incose", "asep", "csep", "as9100", "phr", "sphr", "series 7", "ea"]:
        if token in name and (f" {token} " in f" {corpus_low} " or f"{token}," in corpus_low or f"{token}." in corpus_low or f"{token})" in corpus_low or f"({token}" in corpus_low):
            return True
    return False


def analyze_gap(user_id: str, industry_id: str, role: str | None = None, persist: bool = True) -> dict[str, Any]:
    target = target_profile(industry_id, role)
    if not target:
        raise NotFoundError(f"Industry '{industry_id}' was not found in the Futurionyx catalog.")
    ind = target["industry"]
    inv, by_name = _inventory_maps(user_id)
    inv_names = [s["name"] for s in inv["skills"]]

    active = get_active_resume_version(user_id)
    corpus_parts: list[str] = []
    if active:
        extracted = json_loads(active.get("extracted_json"), {}) or {}
        corpus_parts.append(json_dumps(extracted.get("certifications") or []))
        corpus_parts.append(extracted.get("raw_text") or "")
        for role_item in extracted.get("experience") or []:
            for b in role_item.get("bullets") or []:
                corpus_parts.append(b.get("text") or "")
    from .profile_service import get_profile_data
    profile = get_profile_data(user_id)
    corpus_parts.append(" ".join(c.get("name", "") for c in profile.get("certifications") or []))
    corpus_parts.append(" ".join(s.get("detail", "") for s in inv["skills"] for s in s.get("sources", [])))
    corpus = " ".join(corpus_parts)

    required_eval = [_evaluate_skill(s, inv_names, by_name, corpus) for s in target["required_skills"]]
    preferred_eval = [_evaluate_skill(s, inv_names, by_name, corpus) for s in target["preferred_skills"]]

    def credit(status: str) -> float:
        return 1.0 if status == "have" else (0.5 if status == "transferable" else 0.0)

    req_score = sum(credit(e["status"]) for e in required_eval) / max(1, len(required_eval))
    pref_score = sum((1.0 if e["status"] == "have" else (0.6 if e["status"] == "transferable" else 0.0)) for e in preferred_eval) / max(1, len(preferred_eval)) if preferred_eval else None
    readiness = round(100 * (0.75 * req_score + 0.25 * pref_score if pref_score is not None else req_score), 1)
    if readiness >= 80:
        level, level_summary = "strong", "Strong readiness — target these roles now and close the small remaining gaps."
    elif readiness >= 60:
        level, level_summary = "good", "Good readiness — a few focused steps will make your candidacy noticeably stronger."
    elif readiness >= 40:
        level, level_summary = "building", "Building readiness — you have a real transferable foundation; plan focused learning over the next 1–3 months."
    else:
        level, level_summary = "early", "Early stage — treat this as a 3–6 month development path starting with the essentials. Your existing experience still counts."

    have_req = [e for e in required_eval if e["status"] == "have"]
    transferable_req = [e for e in required_eval if e["status"] == "transferable"]
    missing_req = [e for e in required_eval if e["status"] == "missing"]
    have_pref = [e for e in preferred_eval if e["status"] == "have"]
    transferable_pref = [e for e in preferred_eval if e["status"] == "transferable"]
    missing_pref = [e for e in preferred_eval if e["status"] == "missing"]

    # consolidated transferable skills list
    transferable_skills: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for ev in required_eval + preferred_eval:
        for b in ev.get("bridges", []):
            pair = (b["from_skill"], b["to_skill"])
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            transferable_skills.append({**b, "importance": "essential" if ev in required_eval else "advantage", "strength_label": "Strong bridge" if b["strength"] >= 0.6 else "Moderate bridge"})

    # recommended technologies
    recommended_technologies: list[dict[str, Any]] = []
    for tool in target["tools"]:
        resolved = resolve_skill(tool) or tool
        if resolved.lower() in by_name or any(tool.lower() in r.lower() for s in inv["skills"] for r in s.get("raw_names", [])):
            continue
        # also check tokens directly in resume corpus
        core = [w for w in tool.lower().replace("/", " ").replace("(", " ").replace(")", " ").split() if len(w) > 2]
        if core and all(w in corpus.lower() for w in core[:1]) and any(w in corpus.lower() for w in core):
            continue
        recommended_technologies.append({
            "name": tool,
            "resolved_skill": resolved if resolved in SKILLS else None,
            "why": f"{tool} appears frequently in {ind['name']} job descriptions. Add it only after you have genuine hands-on practice with it.",
        })
        if len(recommended_technologies) >= 6:
            break

    # recommended certifications (not already held)
    held_certs: list[str] = []
    recommended_certs: list[dict[str, Any]] = []
    for cert in target["certifications"]:
        if _cert_already_held(cert, corpus):
            held_certs.append(cert["name"])
            continue
        recommended_certs.append({
            "name": cert["name"], "issuer": cert.get("issuer"), "level": cert.get("level"),
            "why": cert.get("why") or "Role-relevant credential in the Futurionyx catalog.",
            "cost_note": "Verify current fees, eligibility and exam availability with the issuing body.",
        })
    recommended_certs = recommended_certs[:4]

    # project ideas & resources driven by the biggest gaps
    gap_skills = [e["skill"] for e in missing_req] + [e["skill"] for e in transferable_req] + [e["skill"] for e in missing_pref] + [e["skill"] for e in have_req[:2]]
    unique_gap_skills = list(dict.fromkeys(gap_skills))
    project_ideas: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for skill in unique_gap_skills[:4]:
        for idea in project_ideas_for_skill(skill):
            if idea["title"] in seen_titles:
                continue
            seen_titles.add(idea["title"])
            project_ideas.append({**idea, "skill": skill, "why_it_matters": f"Builds visible evidence for {skill}, which matters for {target['role_title'] or ind['name']} roles. {idea['why']}"})
            if len(project_ideas) >= 3:
                break
        if len(project_ideas) >= 3:
            break
    if not project_ideas:
        project_ideas.append({
            "title": f"{ind['name']} portfolio case study",
            "description": "Document a real or simulated project end to end: problem, approach, decisions, measurable outcome and what you would improve.",
            "skill": required_eval[0]["skill"] if required_eval else None,
            "why": "A concrete case study gives hiring managers reviewable proof of your capability.",
            "why_it_matters": "Demonstrates applied capability in a way hiring managers can evaluate.",
        })

    learning_resources: list[dict[str, Any]] = []
    resource_skills = [e["skill"] for e in missing_req] + [e["skill"] for e in transferable_req] + [e["skill"] for e in missing_pref[:1]]
    if not resource_skills:
        resource_skills = [e["skill"] for e in have_req[:2]]
    for skill in list(dict.fromkeys(resource_skills))[:4]:
        res = resources_for_skill(skill, 2)
        learning_resources.append({
            "skill": skill,
            "why": f"Strengthens {skill} for {target['role_title'] or ind['name']} roles.",
            "resources": res,
        })

    essential_next = [
        {"skill": e["skill"], "status": e["status"], "why": e["explanation"]} for e in required_eval if e["status"] != "have"
    ]
    target_roles = [target["role_title"]] if target["role_title"] else ind["job_titles"][:6]

    report = {
        "id": new_id("gap"),
        "target": {
            "industry_id": ind["id"], "industry_name": ind["name"], "role": target["role_title"],
            "role_level": target["role_level"], "role_description": target["role_description"],
            "label": f"{target['role_title']} · {ind['name']}" if target["role_title"] else ind["name"],
        },
        "readiness_score": readiness,
        "readiness_level": level,
        "readiness_summary": level_summary,
        "readiness_formula": "75% weight on required skills (direct evidence = 1.0, transferable bridge = 0.5, missing = 0) and 25% on preferred skills (direct = 1.0, transferable = 0.6) when preferred skills exist.",
        "required_skills": required_eval,
        "preferred_skills": preferred_eval,
        "have": [e for e in required_eval + preferred_eval if e["status"] == "have"],
        "transferable": [e for e in required_eval + preferred_eval if e["status"] == "transferable"],
        "missing_essential": missing_req,
        "missing_advantage": missing_pref,
        "transferable_skills": sorted(transferable_skills, key=lambda t: -t["strength"])[:10],
        "relevant_experience": _relevant_experience(user_id, target["required_skills"] + target["preferred_skills"]),
        "recommended_technologies": recommended_technologies,
        "recommended_certifications": recommended_certs,
        "held_certifications": held_certs,
        "project_ideas": project_ideas,
        "learning_resources": learning_resources,
        "target_job_titles": target_roles,
        "target_roles": target_roles,
        "essential_next": essential_next,
        "counts": {
            "required_total": len(required_eval), "required_have": len(have_req), "required_transferable": len(transferable_req), "required_missing": len(missing_req),
            "preferred_total": len(preferred_eval), "preferred_have": len(have_pref), "preferred_transferable": len(transferable_pref), "preferred_missing": len(missing_pref),
        },
        "source_info": SOURCE_INFO,
        "catalog_version": CATALOG_VERSION,
        "disclaimer": "Gap results compare your recorded evidence (profile, active resume and evidence bank) with Futurionyx curated reference data. Missing evidence does not mean missing ability — add verified evidence and re-run the analysis. No AI is required for this analysis.",
        "created_at": utcnow(),
    }
    if persist:
        get_db().execute(
            "INSERT INTO gap_reports (id, user_id, industry_id, role_title, readiness_score, report_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (report["id"], user_id, ind["id"], target["role_title"], readiness, json_dumps(report), report["created_at"]),
        )
        log_activity(user_id, "gap_analysis", f"Skills gap analysis: {report['target']['label']}", f"Readiness {readiness}% · {len(missing_req)} essential gap(s), {len(transferable_req)} transferable bridge(s).", "gap_report", report["id"])
    return report


def list_gap_reports(user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    rows = get_db().query("SELECT * FROM gap_reports WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit))
    out = []
    for r in rows:
        report = json_loads(r["report_json"], {}) or {}
        out.append({"id": r["id"], "industry_id": r["industry_id"], "role_title": r["role_title"], "readiness_score": r["readiness_score"], "target": report.get("target"), "created_at": r["created_at"]})
    return out


def get_gap_report(user_id: str, report_id: str) -> dict[str, Any]:
    row = get_db().query_one("SELECT * FROM gap_reports WHERE id = ? AND user_id = ?", (report_id, user_id))
    if not row:
        raise NotFoundError("Gap report not found.")
    return json_loads(row["report_json"], {}) or {}


# --------------------------------------------------------------------------- #
# Roadmaps
# --------------------------------------------------------------------------- #
def _compute_progress(roadmap: dict[str, Any]) -> dict[str, Any]:
    items = [it for ph in roadmap.get("phases", []) for it in ph.get("items", [])]
    done = sum(1 for it in items if it.get("done"))
    total = len(items)
    phases = []
    for ph in roadmap.get("phases", []):
        pitems = ph.get("items", [])
        pdone = sum(1 for it in pitems if it.get("done"))
        phases.append({"phase": ph["phase"], "title": ph["title"], "days": ph["days"], "done": pdone, "total": len(pitems), "percent": round(100 * pdone / len(pitems)) if pitems else 0})
    return {"total": total, "done": done, "percent": round(100 * done / total) if total else 0, "phases": phases}


def _serialize_roadmap(row: dict[str, Any]) -> dict[str, Any]:
    roadmap = json_loads(row["roadmap_json"], {}) or {}
    roadmap["id"] = row["id"]
    roadmap["progress"] = _compute_progress(roadmap)
    return roadmap


def _make_item(counter: list[int], title: str, description: str, item_type: str, skill: str | None, effort_hours: float, why: str, phase: int, resource: dict | None = None) -> dict[str, Any]:
    counter[0] += 1
    return {
        "id": f"rm_{counter[0]:02d}", "title": title, "description": description, "type": item_type, "skill": skill,
        "effort_hours": effort_hours, "why": why, "phase": phase, "done": False, "resource": resource, "completed_at": None,
    }


def generate_roadmap(user_id: str, industry_id: str, role: str | None = None) -> dict[str, Any]:
    gap = analyze_gap(user_id, industry_id, role=role, persist=True)
    ind = get_industry(industry_id)
    assert ind is not None
    target = gap["target"]
    counter = [0]
    phases: list[dict[str, Any]] = []
    missing_ess = gap["missing_essential"]
    transferable_req = [e for e in gap["required_skills"] if e["status"] == "transferable"]
    missing_pref = gap["missing_advantage"]
    projects = gap["project_ideas"]
    resources = {r["skill"]: r["resources"] for r in gap["learning_resources"]}
    certs = gap["recommended_certifications"]

    def learn_item(skill: str, phase: int, effort: float = 10) -> dict[str, Any]:
        res_list = resources.get(skill) or resources_for_skill(skill, 1)
        res = res_list[0] if res_list else None
        title = f"Build foundations in {skill}"
        resource = {"title": res["title"], "url": res["url"], "provider": res["provider"], "cost": res["cost"]} if res else None
        desc = (
            f"Complete '{res['title']}' ({res['provider']}, {res['cost']}) and write a one-page summary of how it applies to {target['label']}."
            if res else f"Study {skill} fundamentals and document your learning in a one-page summary."
        )
        return _make_item(counter, title, desc, "learn", skill, effort, f"{skill} is a required capability for {target['label']} that is not yet evidenced in your profile.", phase, resource)

    # ---------------- Phase 1: Days 1–30 — Foundations ----------------
    p1: list[dict[str, Any]] = []
    p1_skills = [e["skill"] for e in missing_ess[:2]] or [e["skill"] for e in transferable_req[:2]] or [e["skill"] for e in gap["required_skills"][:2]]
    for skill in p1_skills[:2]:
        p1.append(learn_item(skill, 1))
    if projects:
        pr = projects[0]
        p1.append(_make_item(counter, f"Project 1: {pr['title']}", pr["description"] + f" Focus skill: {pr.get('skill')}.", "project", pr.get("skill"), 12, pr["why_it_matters"], 1))
    p1.append(_make_item(counter, "Audit and enrich your evidence bank", f"Add at least three verified, quantified achievements from your past work that relate to {target['label']}. Use Experience Discovery and approve only what is accurate.", "portfolio", None, 2, "Strong evidence is the raw material for every tailored resume, match and interview answer.", 1))
    phases.append({"phase": 1, "title": "Foundations", "days": "Days 1–30", "start_day": 1, "end_day": 30,
                   "focus": "Close the first essential gaps and start producing visible evidence.",
                   "milestone": "One foundational course completed and a project underway.", "items": p1})

    # ---------------- Phase 2: Days 31–60 — Applied depth ----------------
    p2: list[dict[str, Any]] = []
    remaining_ess = [e["skill"] for e in missing_ess[2:5]]
    for skill in remaining_ess[:2]:
        p2.append(learn_item(skill, 2))
    if len(missing_ess) > 4:
        p2.append(learn_item(missing_ess[4]["skill"], 2, effort=8))
    if transferable_req and len(p2) < 2:
        for e in transferable_req[:2]:
            if len(p2) >= 2:
                break
            p2.append(_make_item(counter, f"Turn {e['skill']} bridge into demonstrated strength", f"Apply your existing {e['bridges'][0]['from_skill']} experience to a {e['skill']} task or project, then document the result with a concrete example and any metric.", "project", e["skill"], 6, e["explanation"], 2))
    if len(projects) > 1:
        pr = projects[1]
        p2.append(_make_item(counter, f"Project 2: {pr['title']}", pr["description"] + f" Focus skill: {pr.get('skill')}.", "project", pr.get("skill"), 12, pr["why_it_matters"], 2))
    if not p2 or len(p2) < 2:
        extra_skills = [e["skill"] for e in missing_pref[:2]] or [e["skill"] for e in gap["preferred_skills"] if e["status"] == "have"][:1]
        for skill in extra_skills[: 2 - len(p2)]:
            p2.append(learn_item(skill, 2, effort=6))
    if certs:
        c = certs[0]
        p2.append(_make_item(counter, f"Prepare for {c['name']}", f"Review the official exam objectives, complete a practice assessment and schedule the exam if it fits your budget and goals (issuer: {c.get('issuer') or 'see issuer'}).", "certification", None, 20, c["why"] + " Scheduling and exam fees are your choice — verify costs with the issuer.", 2, {"title": c["name"], "url": "", "provider": c.get("issuer") or "", "cost": "Paid exam (verify)"}))
    p2.append(_make_item(counter, f"Connect with 3 people working in {ind['name']}", "Reach out for short informational conversations (15–20 minutes) and ask what skills and evidence matter most in their hiring process.", "networking", None, 3, "Informational conversations surface real hiring expectations and referrals that no course can replace.", 2))
    phases.append({"phase": 2, "title": "Applied Depth", "days": "Days 31–60", "start_day": 31, "end_day": 60,
                   "focus": "Close remaining essential gaps, prove transferable skills and start certification preparation.",
                   "milestone": "Second project or bridge project completed; certification exam scheduled; three conversations held.", "items": p2})

    # ---------------- Phase 3: Days 61–90 — Position & Transition ----------------
    p3: list[dict[str, Any]] = []
    if projects:
        pr = projects[0] if len(projects) == 1 else projects[min(2, len(projects) - 1)]
        p3.append(_make_item(counter, "Publish your project case study", f"Write a concise case study for '{pr['title']}' (problem, approach, result, what you would improve) and add the approved version to your resume, portfolio and LinkedIn.", "portfolio", pr.get("skill"), 6, "Hiring managers need reviewable proof; a case study turns a project into credible evidence.", 3))
    if len(certs) > 1:
        c = certs[1]
        p3.append(_make_item(counter, f"Optional advantage: prepare for {c['name']}", f"Decide whether this credential is worth the cost for your target roles, then complete preparation and schedule the exam if so. Issuer: {c.get('issuer') or 'see issuer'}.", "certification", None, 16, c["why"], 3))
    if not certs and len(certs) == 0:
        p3.append(_make_item(counter, "Update your professional profile and portfolio links", "Refresh your LinkedIn headline and portfolio to reflect the target role and your verified, quantified evidence.", "portfolio", None, 3, "Recruiters verify your profile before interviews; it should reinforce the tailored resume.", 3))
    titles = gap["target_job_titles"][:3]
    p3.append(_make_item(counter, "Tailor your resume and apply to 10 roles", f"Use Resume Studio to tailor your master resume for {', '.join(titles)} roles, then apply to at least 10 well-matched openings. Track responses and iterate on your materials.", "application", None, 8, "Tailored applications that foreground verified evidence consistently outperform generic submissions.", 3))
    p3.append(_make_item(counter, "Practice your transition story and mock interviews", f"Prepare a 90-second answer to 'Why this role?' that links your transferable skills to {target['label']}. Run two mock interviews focusing on the essential skills you have been building.", "interview", None, 4, "A clear, evidence-based transition narrative reduces hiring-manager risk and builds confidence.", 3))
    phases.append({"phase": 3, "title": "Position & Transition", "days": "Days 61–90", "start_day": 61, "end_day": 90,
                   "focus": "Convert learning into visible proof, tailored applications and interview readiness.",
                   "milestone": "Case study published, 10 tailored applications submitted and interview practice completed.", "items": p3})

    roadmap = {
        "title": f"90-day transition plan: {target['label']}",
        "target": target,
        "gap_report_id": gap["id"],
        "readiness_score": gap["readiness_score"],
        "readiness_level": gap["readiness_level"],
        "readiness_summary": gap["readiness_summary"],
        "summary": f"A 30/60/90-day plan built from your gap analysis for {target['label']}. It prioritises {len(missing_ess)} essential gap(s), leverages {len(transferable_req)} transferable bridge(s) and ignores optional advantages until the essentials are covered.",
        "phases": phases,
        "notes": [
            "Effort estimates are indicative; adjust them around your available time.",
            "Optional advantages (additional certifications, nice-to-have tools) are separated so they never delay essential skills.",
            "Certifications cost money and time — verify fees, eligibility and current relevance with the issuing body before committing.",
            "Re-run your gap analysis after adding new evidence or completing items; Futurionyx does not auto-mark learning as verified experience.",
        ],
        "source_info": SOURCE_INFO,
        "disclaimer": "This plan combines your recorded evidence with Futurionyx curated reference data and deterministic planning rules. It is guidance, not a guarantee of employment outcomes.",
        "created_at": utcnow(),
    }
    roadmap_id = new_id("rmap")
    now = utcnow()
    get_db().execute(
        "INSERT INTO roadmaps (id, user_id, industry_id, role_title, title, gap_report_id, roadmap_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (roadmap_id, user_id, ind["id"], target["role"], roadmap["title"], gap["id"], json_dumps(roadmap), now, now),
    )
    log_activity(user_id, "roadmap_created", f"Transition plan created: {target['label']}", f"{len(phases)} phases · {sum(len(p['items']) for p in phases)} actions · readiness {gap['readiness_score']}%.", "roadmap", roadmap_id)
    row = get_db().query_one("SELECT * FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
    result = _serialize_roadmap(row)
    result["gap_report"] = gap
    return result


def list_roadmaps(user_id: str) -> list[dict[str, Any]]:
    rows = get_db().query("SELECT * FROM roadmaps WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
    out = []
    for r in rows:
        rm = _serialize_roadmap(r)
        out.append({
            "id": rm["id"], "title": rm["title"], "target": rm["target"], "readiness_score": rm.get("readiness_score"),
            "progress": rm["progress"], "created_at": r["created_at"], "updated_at": r["updated_at"],
        })
    return out


def get_roadmap(user_id: str, roadmap_id: str) -> dict[str, Any]:
    row = get_db().query_one("SELECT * FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
    if not row:
        raise NotFoundError("Roadmap not found.")
    rm = _serialize_roadmap(row)
    rm["gap_report_id"] = row["gap_report_id"]
    rm["created_at"] = row["created_at"]
    rm["updated_at"] = row["updated_at"]
    return rm


def update_roadmap_item(user_id: str, roadmap_id: str, item_id: str, done: bool) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
    if not row:
        raise NotFoundError("Roadmap not found.")
    roadmap = json_loads(row["roadmap_json"], {}) or {}
    found = False
    for ph in roadmap.get("phases", []):
        for it in ph.get("items", []):
            if it["id"] == item_id:
                it["done"] = bool(done)
                it["completed_at"] = utcnow() if done else None
                found = True
    if not found:
        raise NotFoundError("Roadmap item not found.")
    now = utcnow()
    db.execute("UPDATE roadmaps SET roadmap_json = ?, updated_at = ? WHERE id = ? AND user_id = ?", (json_dumps(roadmap), now, roadmap_id, user_id))
    updated = get_roadmap(user_id, roadmap_id)
    if done:
        log_activity(user_id, "roadmap_progress", "Transition plan item completed", f"{updated['progress']['done']} of {updated['progress']['total']} actions done ({updated['progress']['percent']}%).", "roadmap", roadmap_id)
    return updated


def delete_roadmap(user_id: str, roadmap_id: str) -> dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT id, title FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
    if not row:
        raise NotFoundError("Roadmap not found.")
    db.execute("DELETE FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
    return {"deleted": True, "roadmap_id": roadmap_id}
