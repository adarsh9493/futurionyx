"""Deterministic Resume Quality analysis.

Produces the Futurionyx Resume Quality Score (0-100) with per-dimension
breakdowns, evidence-backed findings and prioritized recommendations. This is
an analytical heuristic, not an ATS score.
"""
from __future__ import annotations

import re
from typing import Any

from ...branding import BRANDING
from ...core.utils import clean_text, utcnow
from .taxonomy import STRONG_ACTION_VERBS, find_skills, starts_with_action_verb

GRADE_BANDS: list[tuple[int, str, str]] = [
    (90, "A+", "Exceptional"),
    (85, "A", "Strong"),
    (80, "A-", "Strong"),
    (75, "B+", "Solid"),
    (70, "B", "Solid"),
    (65, "B-", "Solid"),
    (60, "C+", "Developing"),
    (55, "C", "Developing"),
    (45, "D", "Needs work"),
    (0, "F", "Needs significant work"),
]


def grade_for(score: float) -> tuple[str, str]:
    for threshold, grade, label in GRADE_BANDS:
        if score >= threshold:
            return grade, label
    return "F", "Needs significant work"


def _dimension(key: str, label: str, score: float, max_score: float, summary: str, findings: list[dict], metrics: dict | None = None) -> dict:
    score = round(max(0.0, min(max_score, score)), 2)
    return {
        "key": key,
        "label": label,
        "score": score,
        "max_score": max_score,
        "percent": round(score / max_score * 100, 1) if max_score else 0.0,
        "summary": summary,
        "metrics": metrics or {},
        "findings": findings,
    }


def _finding(severity: str, message: str, recommendation: str, evidence: str | None = None) -> dict:
    return {"severity": severity, "message": message, "recommendation": recommendation, "evidence": evidence}


def _bullet_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’/+.-]*", text or ""))


def analyze_quality(extracted: dict, raw_text: str = "") -> dict:
    """Compute the Futurionix Resume Quality report from extracted content."""
    contact = extracted.get("contact", {}) or {}
    summary = extracted.get("summary")
    skills = extracted.get("skills", []) or []
    tools = extracted.get("tools", []) or []
    experience = extracted.get("experience", []) or []
    education = extracted.get("education", []) or []
    certifications = extracted.get("certifications", []) or []
    projects = extracted.get("projects", []) or []
    sections = extracted.get("sections", []) or []

    listed_explicit = [s for s in skills + tools if s.get("origin") == "listed" and s.get("verification_status") == "explicit"]
    bullets: list[dict] = []
    for role in experience:
        for b in role.get("bullets", []):
            bullets.append({**b, "_role": role.get("employer") or role.get("title") or "role"})
    total_bullets = len(bullets)
    dimensions: list[dict] = []

    # 1. Contact readiness (10)
    contact_points = 0.0
    contact_findings: list[dict] = []
    weights = {"name": 1.0, "email": 3.0, "phone": 2.5, "linkedin": 2.0, "location": 1.5}
    for field, weight in weights.items():
        value = (contact.get(field) or {}).get("value") if isinstance(contact.get(field), dict) else None
        if value:
            contact_points += weight
        else:
            label = {"name": "name", "email": "email address", "phone": "phone number", "linkedin": "LinkedIn URL", "location": "location"}[field]
            sev = "warning" if field in ("email", "phone", "name") else "info"
            rec = {
                "name": "Add your full name at the top of the resume.",
                "email": "Add a professional email address in the header.",
                "phone": "Add a phone number with country/area code in the header.",
                "linkedin": "Add your LinkedIn profile URL so recruiters can verify your background.",
                "location": "Add a 'Location: City, Region' line to the header (or ensure it is clearly stated).",
            }[field]
            contact_findings.append(_finding(sev, f"No {label} was detected in your resume header.", rec))
    if not contact_findings:
        contact_findings.append(_finding("strength", "Core contact details are present and easy to find.", "Keep the header concise and consistent across versions."))
    dimensions.append(_dimension("contact_readiness", "Contact & Header Readiness", contact_points, 10.0,
                                 f"{sum(1 for f in weights if (contact.get(f) or {}).get('value'))} of {len(weights)} contact fields detected.",
                                 contact_findings, {"fields_detected": [f for f in weights if (contact.get(f) or {}).get("value")]}))

    # 2. Summary strength (12)
    summary_findings: list[dict] = []
    if not summary or not summary.get("text"):
        summary_score = 0.0
        summary_findings.append(_finding("warning", "No professional summary was detected.",
                                         "Add a 3–5 line professional summary that states your title, years of experience and strongest evidence-backed strengths."))
        summary_words = 0
    else:
        text = summary["text"]
        summary_words = len(text.split())
        if 35 <= summary_words <= 125:
            summary_score = 8.0
        elif 20 <= summary_words < 35 or 125 < summary_words <= 180:
            summary_score = 5.5
            summary_findings.append(_finding("info", f"Your summary is {summary_words} words.",
                                             "Aim for roughly 40–110 words: enough to position you, short enough to be read."))
        else:
            summary_score = 2.5
            summary_findings.append(_finding("warning", f"Your summary is {summary_words} words, which is outside the typical 40–110 word range.",
                                             "Tighten or expand the summary so it is scannable and focused on your target role."))
        # evidence-backed keyword overlap
        summary_skill_hits = {m["name"] for m in find_skills(text)}
        listed_names = {s.get("canonical") for s in listed_explicit if s.get("canonical")}
        overlap = summary_skill_hits & listed_names if listed_names else summary_skill_hits
        if len(overlap) >= 2:
            summary_score += 4.0
        elif len(overlap) == 1:
            summary_score += 2.0
        else:
            summary_findings.append(_finding("info", "The summary does not reinforce specific skills listed elsewhere in the resume.",
                                             "Mention two or three of your strongest skills or tools so the summary and skills sections agree."))
        if re.search(r"\b(i am|i'm|my |me )\b", text, re.IGNORECASE):
            summary_score -= 0.5
            summary_findings.append(_finding("info", "The summary uses first-person wording.",
                                             "Resume summaries usually read stronger without 'I' or 'my'."))
        if 35 <= summary_words <= 125 and len(overlap) >= 2:
            summary_findings.append(_finding("strength", "The summary is well-sized and reinforces your evidenced skills.", "Tailor it to each target role without adding unsupported claims."))
        summary_score = max(0.0, min(12.0, summary_score))
    dimensions.append(_dimension("summary_strength", "Professional Summary", summary_score, 12.0,
                                 f"Summary length: {summary_words} words." if summary_words else "No summary detected.",
                                 summary_findings, {"word_count": summary_words}))

    # 3. Experience structure (16)
    exp_findings: list[dict] = []
    if not experience:
        exp_score = 0.0
        exp_findings.append(_finding("critical", "No work experience entries could be parsed.",
                                     "Use a standard 'Professional Experience' heading with employer, title, dates and bullet points for each role."))
    else:
        ratios: list[float] = []
        incomplete: list[str] = []
        for role in experience:
            # components sum to exactly 1.0, so complete scores require employer, title, dates and bullets
            r = 0.0
            if role.get("employer") and role["employer"] != "Unspecified employer":
                r += 0.25
            if role.get("title"):
                r += 0.25
            if role.get("start_date"):
                r += 0.2
            if role.get("end_date") or role.get("is_current"):
                r += 0.1
            if role.get("bullets"):
                r += 0.2
            ratios.append(min(1.0, r))
            if role.get("verification_status") == "needs_confirmation" or min(1.0, r) < 0.95:
                incomplete.append(role.get("title") or role.get("employer") or "Unnamed role")
        exp_score = 16.0 * (sum(ratios) / len(ratios))
        if incomplete:
            exp_findings.append(_finding("warning", f"{len(incomplete)} role(s) have incomplete employer, title, date or bullet information: {', '.join(incomplete[:3])}.",
                                         "Add or correct the missing details in the extracted content (or fix the source file) so recruiters and parsers see a complete history.",
                                         evidence="; ".join(incomplete[:3])))
        else:
            exp_findings.append(_finding("strength", f"All {len(experience)} roles include employer, title, dates and bullet points.",
                                         "Keep the same consistent structure when you add new roles."))
        no_bullets = [r.get("employer") or r.get("title") for r in experience if not r.get("bullets")]
        if no_bullets:
            exp_findings.append(_finding("warning", f"{len(no_bullets)} role(s) have no descriptive bullet points.",
                                         "Add 2–5 achievement-focused bullets per role."))
    dimensions.append(_dimension("experience_structure", "Experience Structure & Completeness", exp_score, 16.0,
                                 f"{len(experience)} role(s) detected; average completeness {round(exp_score / 16.0 * 100)}%." if experience else "No roles detected.",
                                 exp_findings, {"role_count": len(experience)}))

    # 4. Impact quantification (20)
    quantified = [b for b in bullets if b.get("has_metric")]
    q_ratio = len(quantified) / total_bullets if total_bullets else 0.0
    impact_score = 20.0 * min(1.0, q_ratio / 0.35)
    impact_findings: list[dict] = []
    if total_bullets == 0:
        impact_findings.append(_finding("critical", "No experience bullets were found to evaluate.",
                                        "Add bullet points describing what you did, how, and the result."))
    elif q_ratio >= 0.35:
        impact_findings.append(_finding("strength", f"{len(quantified)} of {total_bullets} bullets ({round(q_ratio * 100)}%) include measurable results.",
                                        "Keep quantifying outcomes; prefer numbers that matter to the business or customer."))
    else:
        impact_findings.append(_finding("warning" if q_ratio >= 0.15 else "critical",
                                        f"Only {len(quantified)} of {total_bullets} bullets ({round(q_ratio * 100)}%) include a measurable result.",
                                        "Aim for at least 35% of bullets to contain a number: scale (how many/how much), time saved, quality improvement, cost, or percentage change. Never invent figures — use evidence from your own work.",
                                        evidence=quantified[0]["text"][:160] if quantified else None))
    if bullets and not quantified:
        impact_findings.append(_finding("info", "No quantified bullets were detected anywhere in your experience section.",
                                        "Review each bullet and ask: how many, how much, how often, or how much better?"))
    dimensions.append(_dimension("impact_quantification", "Measurable Impact", impact_score, 20.0,
                                 f"{len(quantified)} of {total_bullets} bullets contain a measurable result ({round(q_ratio * 100)}% vs. a 35% target)." if total_bullets else "No bullets to evaluate.",
                                 impact_findings, {"bullet_count": total_bullets, "quantified_count": len(quantified), "quantified_ratio": round(q_ratio, 3)}))

    # 5. Action verbs (10)
    strong_start = [b for b in bullets if starts_with_action_verb(b.get("text", ""))]
    a_ratio = len(strong_start) / total_bullets if total_bullets else 0.0
    verb_score = 10.0 * min(1.0, a_ratio / 0.8) if total_bullets else 0.0
    verb_findings: list[dict] = []
    weak = [b for b in bullets if not starts_with_action_verb(b.get("text", ""))]
    if total_bullets:
        if a_ratio >= 0.8:
            verb_findings.append(_finding("strength", f"{len(strong_start)} of {total_bullets} bullets ({round(a_ratio * 100)}%) open with a strong action verb.",
                                          "Maintain this pattern; vary verbs across bullets."))
        else:
            verb_findings.append(_finding("warning", f"{len(weak)} of {total_bullets} bullets ({round((1 - a_ratio) * 100)}%) do not open with a strong action verb.",
                                          "Start each bullet with an action verb such as Led, Built, Improved, Delivered, Analyzed or Automated.",
                                          evidence=weak[0]["text"][:160] if weak else None))
    dimensions.append(_dimension("action_verbs", "Action-Verb Strength", verb_score, 10.0,
                                 f"{len(strong_start)} of {total_bullets} bullets start with a strong action verb." if total_bullets else "No bullets to evaluate.",
                                 verb_findings, {"strong_start_count": len(strong_start), "bullet_count": total_bullets}))

    # 6. Skills clarity (12)
    skill_findings: list[dict] = []
    listed_count = len(listed_explicit)
    categories = {s.get("category") for s in listed_explicit if s.get("category")}
    if listed_count == 0:
        skill_score = 0.0
        skill_findings.append(_finding("warning", "No explicitly listed skills were detected.",
                                       "Add a Skills section with the tools, technologies and capabilities you can evidence."))
    else:
        if listed_count <= 4:
            skill_score = 4.0
            skill_findings.append(_finding("info", f"Only {listed_count} listed skill(s) were detected.",
                                           "Expand your skills section with relevant tools and capabilities you have genuinely used."))
        elif listed_count <= 9:
            skill_score = 8.0
        elif listed_count <= 40:
            skill_score = 10.0
        else:
            skill_score = 6.0
            skill_findings.append(_finding("warning", f"{listed_count} listed skills were detected — a very dense inventory.",
                                           "For each target role, keep the most relevant skills prominent and group the rest. Dense keyword lists can read as unfocused (and do not help with real screening)."))
        if len(categories) >= 2:
            skill_score += 2.0
        elif listed_count >= 6:
            skill_findings.append(_finding("info", "Skills are not grouped into categories.",
                                           "Group skills into 3–6 named categories (e.g., Tools, Methods, Domains) to improve scannability."))
        if listed_count and 5 <= listed_count <= 40 and len(categories) >= 2:
            skill_findings.append(_finding("strength", f"{listed_count} skills are organized into {len(categories)} categories.",
                                           "Consider marking your strongest skills first in each category."))
        skill_score = min(12.0, skill_score)
    dim_skill_extra = len(categories)
    dimensions.append(_dimension("skills_clarity", "Skills Organization", skill_score, 12.0,
                                 f"{listed_count} explicitly listed skills across {dim_skill_extra} categories.",
                                 skill_findings, {"listed_count": listed_count, "category_count": dim_skill_extra}))

    # 7. Bullet quality (10)
    bullet_findings: list[dict] = []
    if not bullets:
        bullet_score = 0.0
    else:
        q_points = 0.0
        too_long: list[str] = []
        too_short: list[str] = []
        seen_norm: dict[str, int] = {}
        duplicates = 0
        for b in bullets:
            words = _bullet_words(b.get("text", ""))
            if 10 <= words <= 35:
                q_points += 1.0
            elif 6 <= words < 10 or 35 < words <= 45:
                q_points += 0.6
                (too_long if words > 35 else too_short).append(b.get("text", ""))
            else:
                q_points += 0.3
                (too_long if words > 45 else too_short).append(b.get("text", ""))
            norm = re.sub(r"[^a-z0-9 ]", "", (b.get("text") or "").lower())
            norm = re.sub(r"\s+", " ", norm).strip()
            if norm in seen_norm:
                duplicates += 1
            seen_norm[norm] = seen_norm.get(norm, 0) + 1
        bullet_score = 10.0 * (q_points / len(bullets))
        if duplicates:
            bullet_score = max(0.0, bullet_score - min(3.0, duplicates * 1.0))
            bullet_findings.append(_finding("warning", f"{duplicates} duplicate bullet(s) were detected.",
                                            "Remove or differentiate repeated bullets so every line adds new information."))
        if too_long:
            bullet_findings.append(_finding("info", f"{len(too_long)} bullet(s) are longer than 35 words.",
                                            "Split long bullets or trim filler so each bullet stays roughly 12–30 words.",
                                            evidence=too_long[0][:180]))
        if too_short:
            bullet_findings.append(_finding("info", f"{len(too_short)} bullet(s) are shorter than 10 words.",
                                            "Add the action, context and outcome so short bullets carry enough evidence.",
                                            evidence=too_short[0][:180]))
        if not too_long and not too_short and not duplicates:
            bullet_findings.append(_finding("strength", "Bullet lengths are well balanced (10–35 words) with no duplicates.", "Maintain this consistency."))
    dimensions.append(_dimension("bullet_quality", "Bullet Quality & Readability", bullet_score, 10.0,
                                 f"Average bullet length: {round(sum(_bullet_words(b.get('text', '')) for b in bullets) / len(bullets), 1) if bullets else 0} words.",
                                 bullet_findings, {"bullet_count": total_bullets}))

    # 8. Completeness (5)
    comp_findings: list[dict] = []
    comp_score = 0.0
    if summary:
        comp_score += 0.5
    if listed_explicit:
        comp_score += 0.5
    if education:
        comp_score += 1.5
    else:
        comp_findings.append(_finding("warning", "No education section was detected.",
                                      "Add an Education section (or clarify if equivalent experience should stand in its place)."))
    if certifications:
        comp_score += 1.0
    if projects:
        comp_score += 1.0
    if extracted.get("additional_sections"):
        comp_score += 0.5
    if certifications or projects:
        comp_findings.append(_finding("strength", "The resume includes sections beyond summary, skills and experience (education, certifications and/or projects).",
                                      "Keep certifications and projects current and relevant to your target roles."))
    else:
        comp_findings.append(_finding("info", "No certifications or projects were detected.",
                                      "If you have relevant certifications, courses or projects, add them — they can strengthen your evidence, especially when changing industries."))
    dimensions.append(_dimension("completeness", "Section Completeness", comp_score, 5.0,
                                 f"Education: {'yes' if education else 'no'}; certifications: {len(certifications)}; projects: {len(projects)}.",
                                 comp_findings, {"education": len(education), "certifications": len(certifications), "projects": len(projects)}))

    # 9. Formatting & extractability (5)
    fmt_findings: list[dict] = []
    fmt_score = 0.0
    if len(sections) >= 4:
        fmt_score += 3.0
    elif len(sections) >= 2:
        fmt_score += 1.5
        fmt_findings.append(_finding("info", f"Only {len(sections)} standard section headings were detected.",
                                     "Use conventional headings (Professional Summary, Skills, Professional Experience, Education) so both people and parsers can navigate the resume."))
    else:
        fmt_findings.append(_finding("warning", "Few standard section headings were detected.",
                                     "Restructure with conventional section headings and a single-column layout for reliable reading by recruiters and software."))
    text_len = len(raw_text or "")
    if 800 <= text_len <= 30000:
        fmt_score += 1.0
    first_lines = [ln.strip() for ln in (raw_text or "").split("\n") if ln.strip()][:6]
    header_text = " ".join(first_lines)
    if re.search(r"@", header_text) and (contact.get("name") or {}).get("value"):
        fmt_score += 1.0
    else:
        fmt_findings.append(_finding("info", "Name and contact details were not clearly readable in the first few lines.",
                                     "Put your name and contact details at the very top of the first page."))
    if fmt_score >= 4.5:
        fmt_findings.append(_finding("strength", "Text is cleanly extractable and standard section headings were detected.", "Keep a single-column, text-based version as your source of truth."))
    dimensions.append(_dimension("formatting_extractability", "Formatting & Extractability", fmt_score, 5.0,
                                 f"{len(sections)} standard section heading(s) detected; {text_len} characters extracted.",
                                 fmt_findings, {"section_count": len(sections), "text_chars": text_len}))

    total = round(sum(d["score"] for d in dimensions), 1)
    grade, grade_label = grade_for(total)
    # summary quality includes only contact/summary/experience etc. computed above

    strengths: list[str] = []
    priority_actions: list[dict] = []
    for dim in dimensions:
        gap = dim["max_score"] - dim["score"]
        for f in dim["findings"]:
            if f["severity"] == "strength":
                strengths.append(f["message"])
            elif f["severity"] in ("critical", "warning", "info") and gap > 0.4:
                priority = gap + (2.0 if f["severity"] == "critical" else 1.0 if f["severity"] == "warning" else 0.0)
                priority_actions.append({
                    "dimension": dim["key"],
                    "dimension_label": dim["label"],
                    "severity": f["severity"],
                    "issue": f["message"],
                    "action": f["recommendation"],
                    "potential_gain": round(min(gap, 5.0 if f["severity"] != "critical" else gap), 1),
                    "priority": round(priority, 2),
                })
    priority_actions.sort(key=lambda a: -a["priority"])
    # keep the highest-priority action per dimension first, then others
    top_actions: list[dict] = []
    used_dims: set[str] = set()
    for action in priority_actions:
        if action["dimension"] not in used_dims:
            top_actions.append(action)
            used_dims.add(action["dimension"])
    for action in priority_actions:
        if len(top_actions) >= 6:
            break
        if action not in top_actions:
            top_actions.append(action)
    top_actions = top_actions[:6]

    if total >= 85:
        verdict = "A strong, well-structured resume. Focus on tailoring per role and tightening weaker dimensions."
    elif total >= 70:
        verdict = "A solid foundation with clear opportunities to strengthen impact and targeting."
    elif total >= 55:
        verdict = "Several foundational improvements would make this resume noticeably more competitive."
    else:
        verdict = "Significant gaps were found. Start with the priority actions below — they offer the largest gains."

    return {
        "score": total,
        "grade": grade,
        "grade_label": grade_label,
        "verdict": verdict,
        "dimensions": dimensions,
        "strengths": strengths[:5],
        "priority_actions": top_actions,
        "disclaimer": BRANDING["score_disclaimer"],
        "methodology": "Nine deterministic dimensions scored against explicit, evidence-based heuristics. No external AI or employer screening system is involved.",
        "analyzed_at": utcnow(),
    }
