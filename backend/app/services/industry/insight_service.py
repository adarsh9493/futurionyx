"""Industry insight generation — clearly distinguishes curated data, built-in
deterministic recommendations and AI-generated recommendations."""
from __future__ import annotations

from typing import Any

from ...core.utils import NotFoundError, json_dumps, utcnow
from ..ai.providers import try_llm_json
from ..career_service import analyze_gap
from ..evidence_service import get_skill_inventory
from .catalog import get_industry, target_profile

AI_SYSTEM = (
    "You are a career strategist. Using ONLY the supplied industry reference data, the user's evidenced skills and the gap analysis, "
    "write a concise, encouraging, practical insight explaining how the user can position themselves for this industry. "
    "Never invent experience, employers, certifications the user holds, or metrics. Distinguish clearly between skills they have and gaps. "
    "Do not discourage the user because of their current job title. Return JSON only: "
    "{\"summary\": \"2-3 sentences\", \"recommendations\": [{\"title\": \"short action\", \"why\": \"one sentence\"}]} (3-5 recommendations)."
)


def generate_industry_insight(user_id: str, industry_id: str, role: str | None = None) -> dict[str, Any]:
    ind = get_industry(industry_id)
    if not ind:
        raise NotFoundError("Industry not found.")
    gap = analyze_gap(user_id, industry_id, role=role, persist=False)
    inventory = get_skill_inventory(user_id)
    evidenced = [s["name"] for s in inventory["skills"]][:25]

    # ---- try configured LLM (only reached when provider + consent are active) ----
    llm_note = None
    if not role:
        payload = {
            "industry": {"name": ind["name"], "summary": ind["summary"]},
            "user_evidenced_skills": evidenced,
            "have_skills": [e["skill"] for e in gap["have"]][:12],
            "transferable_bridges": [f"{t['from_skill']} -> {t['to_skill']}" for t in gap["transferable_skills"][:6]],
            "missing_essential": [e["skill"] for e in gap["missing_essential"]],
            "missing_advantage": [e["skill"] for e in gap["missing_advantage"]][:6],
            "recommended_certifications": [c["name"] for c in gap["recommended_certifications"][:3]],
            "emerging_technologies": ind["emerging_technologies"][:5],
            "readiness_score": gap["readiness_score"],
        }
        result = try_llm_json(user_id, AI_SYSTEM, "Data (JSON):\n" + json_dumps(payload), max_tokens=800)
        if result.get("ok") and isinstance(result.get("data"), dict):
            data = result["data"]
            summary = str(data.get("summary") or "").strip()
            recs_raw = data.get("recommendations") or []
            recs: list[dict[str, str]] = []
            for r in recs_raw[:5]:
                if isinstance(r, dict) and str(r.get("title") or "").strip():
                    recs.append({"title": str(r["title"]).strip()[:160], "why": str(r.get("why") or "").strip()[:400]})
            if summary and recs:
                return _result(industry_id, ind["name"], role, "ai_generated", result["generated_by"], summary, recs, None, gap, ind)
        elif not result.get("skipped"):
            llm_note = result.get("note")

    # ---- deterministic built-in insight ----
    recs: list[dict[str, str]] = []
    for t in gap["transferable_skills"][:2]:
        recs.append({"title": f"Lead with your {t['from_skill']} experience when targeting {t['to_skill']}", "why": t["why"]})
    for e in gap["missing_essential"][:2]:
        recs.append({"title": f"Build practical evidence for {e['skill']}", "why": f"{e['skill']} is consistently requested in {ind['name']} roles and is not yet evidenced in your profile."})
    if gap["recommended_certifications"]:
        c = gap["recommended_certifications"][0]
        recs.append({"title": f"Evaluate the {c['name']} credential", "why": f"{c['why']} (Issuer: {c.get('issuer') or 'see issuer'}.)"})
    if gap["project_ideas"]:
        p = gap["project_ideas"][0]
        recs.append({"title": f"Start a portfolio project: {p['title']}", "why": p["why"]})
    if len(recs) < 4:
        recs.append({"title": "Track emerging technologies in this industry", "why": f"Watch how {ind['emerging_technologies'][0].lower()} evolves — it is reshaping expectations for {ind['name']} teams."})
    if gap["readiness_score"] >= 75:
        summary = f"Your profile already evidences strong overlap with {ind['name']} roles (readiness {gap['readiness_score']}%). Focus on making your matching evidence visible and closing a small number of targeted gaps."
    elif gap["readiness_score"] >= 50:
        summary = f"You have a credible foundation for {ind['name']} (readiness {gap['readiness_score']}%). Your transferable skills reduce the distance — prioritise the essential gaps and create one or two pieces of visible evidence."
    else:
        summary = f"{ind['name']} is a stretch from your current evidence today (readiness {gap['readiness_score']}%), but not an unrealistic one. Treat it as a focused 60–90 day plan: build the essentials, use your transferable strengths and prove capability with a project."
    return _result(industry_id, ind["name"], role, "deterministic_builtin", "builtin", summary, recs[:5], llm_note, gap, ind)


def _result(industry_id, industry_name, role, source_type, generated_by, summary, recommendations, note, gap, ind) -> dict[str, Any]:
    return {
        "industry_id": industry_id,
        "industry_name": industry_name,
        "role": gap["target"]["role"],
        "source_type": source_type,
        "source_label": "AI-generated recommendation" if source_type == "ai_generated" else "Built-in deterministic recommendation",
        "generated_by": generated_by,
        "summary": summary,
        "recommendations": recommendations,
        "readiness_score": gap["readiness_score"],
        "note": note,
        "disclaimer": (
            "AI-generated recommendations are suggestions based only on your recorded evidence and the curated industry reference; verify before acting."
            if source_type == "ai_generated"
            else "These recommendations are generated by deterministic rules over your recorded evidence and the curated industry reference — no generative AI was used and no external data was sent."
        ),
        "generated_at": utcnow(),
    }
