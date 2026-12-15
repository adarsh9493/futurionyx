"""Explainable job matching.

Every dimension returns a score, a weight, a plain-language explanation and
the evidence used. The result is a Futurionyx analytical score — not an ATS
score and not a prediction of hiring outcomes.
"""
from __future__ import annotations

import re
from typing import Any

from ...branding import BRANDING
from ...core.utils import utcnow
from ..industry.catalog import INDUSTRIES_BY_ID, detect_industries, get_industry
from ..resume.taxonomy import (
    SKILLS,
    find_skills,
    resolve_skill,
    transferable_bridges,
)
from .parser import EDU_LEVELS, EDU_LABELS, SENIORITY_LABELS, SENIORITY_LEVELS

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "will", "have", "has", "had", "not",
    "but", "you", "your", "our", "their", "they", "them", "who", "what", "when", "where", "which", "while", "into",
    "onto", "over", "under", "across", "through", "about", "within", "using", "used", "use", "including", "include",
    "includes", "such", "than", "then", "also", "more", "most", "other", "others", "all", "any", "can", "may", "might",
    "must", "should", "would", "could", "able", "ability", "work", "working", "works", "role", "team", "teams",
    "experience", "experienced", "years", "year", "strong", "excellent", "good", "great", "knowledge", "skills",
    "skill", "required", "require", "requirements", "preferred", "plus", "etc", "new", "well", "help", "helps",
    "make", "makes", "made", "ensure", "ensuring", "support", "supporting", "related", "relevant", "based", "like",
    "per", "via", "day", "daily", "end", "etc", "job", "position", "company", "candidate", "candidates", "ideal",
    "responsibilities", "responsibility", "qualifications", "qualification", "minimum", "least", "one", "two", "three",
    "how", "why", "its", "it's", "as", "at", "by", "in", "of", "on", "or", "to", "is", "be", "an", "a", "we", "i",
}

WEIGHTS = {
    "skills_alignment": 24,
    "relevant_experience": 18,
    "responsibility_alignment": 14,
    "industry_experience": 8,
    "tools_technology": 9,
    "seniority_alignment": 7,
    "education_certifications": 6,
    "transferable_skills": 14,
}
DIMENSION_LABELS = {
    "skills_alignment": "Skills Alignment",
    "relevant_experience": "Relevant Experience",
    "responsibility_alignment": "Responsibility Alignment",
    "industry_experience": "Industry Experience",
    "tools_technology": "Tools & Technologies",
    "seniority_alignment": "Seniority Alignment",
    "education_certifications": "Education & Certifications",
    "transferable_skills": "Transferable Skills",
}


_IRREGULAR_STEMS = {
    "analysis": "analyze", "analyzes": "analyze", "analyzing": "analyze", "analyzed": "analyze",
    "analysed": "analyze", "analysing": "analyze", "analyses": "analyze", "analytical": "analyze",
    "matrices": "matrix", "duties": "duty", "strategies": "strategy", "deliveries": "delivery",
    "queries": "query", "policies": "policy", "technologies": "technology", "companies": "company",
    "specifications": "specify", "specified": "specify", "specifies": "specify",
}


def _stem(token: str) -> str:
    if token in _IRREGULAR_STEMS:
        return _IRREGULAR_STEMS[token]
    t = token
    if len(t) > 6 and t.endswith("ation"):
        return t[:-5] + "at"
    if len(t) > 5 and t.endswith("ated"):
        return t[:-2]
    if len(t) > 5 and t.endswith("ate"):
        return t[:-1]
    if len(t) > 5 and t.endswith("ing"):
        base = t[:-3]
        if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    if len(t) > 4 and t.endswith("ied"):
        return t[:-3] + "y"
    if len(t) > 4 and t.endswith("ed"):
        base = t[:-2]
        if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    if len(t) > 4 and t.endswith(("ches", "shes", "sses", "xes", "zes")):
        return t[:-2]
    if len(t) > 4 and t.endswith("es"):
        return t[:-1]
    if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z0-9+#]*(?:[./-][a-z0-9+#]+)*", (text or "").lower())
    out: set[str] = set()
    for w in words:
        parts = [w]
        if "/" in w or "-" in w:
            # keep the parts of compound tokens (e.g. "python-based" -> python + base)
            parts = [p for p in re.split(r"[/-]", w) if p]
        for part in parts:
            if part in STOPWORDS or len(part) < 2:
                continue
            out.add(_stem(part))
            if part.endswith((".js", ".net")):
                out.add(part)
    return out


def _concepts(text: str) -> set[str]:
    return {m["name"] for m in find_skills(text or "")}


def text_similarity(a: str, b: str) -> float:
    """Semantic-ish similarity combining tokens, taxonomy concepts and containment."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    jaccard = inter / len(ta | tb)
    containment = inter / min(len(ta), len(tb))
    ca, cb = _concepts(a), _concepts(b)
    concept = (len(ca & cb) / len(ca | cb)) if (ca and cb) else 0.0
    use_concept = 0.30 if (ca and cb) else 0.0
    base = 1.0 - use_concept
    return round(min(1.0, base * (0.6 * jaccard + 0.4 * containment) + use_concept * concept), 4)


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip() for p in parts if len(p.strip()) > 25]


def _build_user_skills(content: dict[str, Any], inventory: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """canonical-or-raw lower name -> {name, strength, status, evidence}"""
    user: dict[str, dict[str, Any]] = {}

    def add(raw: str, strength: float, status: str, evidence: str) -> None:
        raw = (raw or "").strip()
        if not raw or len(raw) > 90:
            return
        canonical = resolve_skill(raw) or raw
        key = canonical.lower()
        existing = user.get(key)
        if existing is None or strength > existing["strength"]:
            user[key] = {"name": canonical, "strength": strength, "status": status, "evidence": evidence[:220], "raw": raw}
        if raw.lower() != key and raw.lower() not in user:
            user[raw.lower()] = {"name": canonical, "strength": min(strength, 0.95), "status": status, "evidence": evidence[:220], "raw": raw}

    for item in (content.get("skills") or []) + (content.get("tools") or []):
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        if item.get("verification_status") == "inferred" or item.get("origin") == "inferred_from_experience":
            add(name, 0.7, "inferred", f"Inferred from: {item.get('source_excerpt', '')}")
        else:
            add(name, 1.0, "explicit", f"Listed on resume: {name}")
    if inventory:
        status_map = {"verified": (1.0, "verified"), "profile": (1.0, "profile"), "explicit": (1.0, "explicit"), "inferred": (0.7, "inferred")}
        for entry in inventory.get("skills") or []:
            strength, status = status_map.get(entry.get("status"), (0.7, "inferred"))
            source_detail = ""
            if entry.get("sources"):
                src = entry["sources"][0]
                source_detail = src.get("detail") or src.get("source") or ""
            add(entry["name"], strength, status, source_detail or f"From {status}")
    return user


def _match_skill(target: str, user_skills: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    key = target.lower()
    entry = user_skills.get(key)
    if entry and entry["name"].lower() == key:
        return entry
    # raw-name fallback (covers listed labels that did not canonicalise identically)
    if entry and entry["strength"] >= 0.7:
        return entry
    canonical = resolve_skill(target)
    if canonical and canonical.lower() != key:
        alt = user_skills.get(canonical.lower())
        if alt:
            return alt
    return None


def _candidate_seniority(content: dict[str, Any], years: float | None) -> dict[str, Any]:
    roles = content.get("experience") or []
    latest_title = next((str(r.get("title") or "") for r in roles if r.get("title")), "")
    level = None
    source = ""
    low = latest_title.lower()
    if re.search(r"\b(?:chief|cto|cio|ceo|coo|cfo|vp|vice president|head of)\b", low):
        level, source = "executive", f"title '{latest_title}'"
    elif "director" in low:
        level, source = "director", f"title '{latest_title}'"
    elif re.search(r"\b(?:engineering manager|marketing manager|finance manager|nurse manager|plant manager|program manager|project manager|account manager|case manager|manager)\b", low):
        level, source = "manager", f"title '{latest_title}'"
    elif re.search(r"\b(?:lead|principal|staff|architect|supervisor|superintendent)\b", low):
        level, source = "lead", f"title '{latest_title}'"
    elif re.search(r"\b(?:senior|sr\.?|iii)\b", low):
        level, source = "senior", f"title '{latest_title}'"
    elif re.search(r"\b(?:intern|internship|trainee|apprentice)\b", low):
        level, source = "intern", f"title '{latest_title}'"
    elif re.search(r"\b(?:junior|jr\.?|entry|associate|graduate)\b", low):
        level, source = "entry", f"title '{latest_title}'"
    if level is None:
        if years is None:
            return {"level": None, "key": None, "label": "Unknown", "source": "insufficient information"}
        if years >= 9:
            level, source = "lead", f"~{years} years of experience"
        elif years >= 6:
            level, source = "senior", f"~{years} years of experience"
        elif years >= 3:
            level, source = "mid", f"~{years} years of experience"
        else:
            level, source = "entry", f"~{years} years of experience"
    return {"level": SENIORITY_LEVELS.get(level), "key": level, "label": SENIORITY_LABELS.get(level, level.title()), "source": source}


def _education_level_from_content(content: dict[str, Any]) -> tuple[str | None, list[str]]:
    best = None
    found: list[str] = []
    for edu in content.get("education") or []:
        text = f"{edu.get('degree') or ''} {edu.get('field_of_study') or ''}".lower()
        lvl = None
        for key, pattern in (
            ("doctorate", r"\b(?:ph\.?\s?d|doctorate|doctoral|m\.?d\.?|ed\.?d\.?|d\.?d\.?s|d\.?v\.?m)\b"),
            ("master", r"\b(?:master|m\.?s\.?|m\.?a\.?|m\.?b\.?a\.?|msc|meng|m\.?ed\.?|m\.?p\.?h\.?|m\.?tech)\b"),
            ("bachelor", r"\b(?:bachelor|b\.?s\.?|b\.?a\.?|b\.?sc|b\.?tech|b\.?e\.?|b\.?eng|b\.?com|b\.?c\.?a)\b"),
            ("associate", r"\b(?:associate|diploma)\b"),
            ("high_school", r"\b(?:high school|ged)\b"),
        ):
            if re.search(pattern, text):
                lvl = key
                break
        if lvl:
            found.append(EDU_LABELS[lvl])
            if best is None or EDU_LEVELS[lvl] > EDU_LEVELS[best]:
                best = lvl
    return best, found


def _dimension(key: str, score_ratio: float, explanation: str, evidence: list[dict[str, Any]] | None = None, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
    weight = WEIGHTS[key]
    ratio = max(0.0, min(1.0, score_ratio))
    score = round(weight * ratio, 2)
    return {
        "key": key,
        "label": DIMENSION_LABELS[key],
        "weight": weight,
        "score": score,
        "max_score": weight,
        "percent": round(ratio * 100, 1),
        "explanation": explanation,
        "evidence": evidence or [],
        "metrics": metrics or {},
    }


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def match_resume_to_job(content: dict[str, Any], job: dict[str, Any], parsed_job: dict[str, Any], inventory: dict[str, Any] | None = None, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Produce a fully explained compatibility report."""
    profile = profile or {}
    user_skills = _build_user_skills(content, inventory)
    resume_bullets: list[dict[str, str]] = []
    for role in content.get("experience") or []:
        for bullet in role.get("bullets") or []:
            text = (bullet.get("text") or "").strip()
            if text:
                resume_bullets.append({"text": text, "source": f"{role.get('title') or 'Role'} — {role.get('employer') or ''}".strip(" —")})
    summary_text = ((content.get("summary") or {}).get("text") if isinstance(content.get("summary"), dict) else content.get("summary")) or ""
    summary_sentences = _split_sentences(summary_text)
    evidence_pool: list[dict[str, str]] = list(resume_bullets) + [{"text": s, "source": "Summary"} for s in summary_sentences]
    for row in (inventory or {}).get("skills", []):
        for src in row.get("sources", []):
            if src.get("source") == "Evidence bank" and src.get("detail") and len(src["detail"]) > 40:
                evidence_pool.append({"text": src["detail"], "source": "Evidence bank (verified)"})
    # de-duplicate evidence statements
    seen_ev: set[str] = set()
    pool: list[dict[str, str]] = []
    for ev in evidence_pool:
        k = ev["text"].strip().lower()[:120]
        if k and k not in seen_ev:
            seen_ev.add(k)
            pool.append(ev)

    required_skills = [s["name"] for s in parsed_job.get("required_skills", [])]
    preferred_skills = [s["name"] for s in parsed_job.get("preferred_skills", [])]
    all_job_skills = required_skills + preferred_skills

    def status_of(entry: dict[str, Any]) -> str:
        return {"explicit": "Listed on your resume", "verified": "Confirmed in your evidence bank", "profile": "In your profile", "inferred": "Inferred from your resume"}.get(entry["status"], entry["status"])

    # ---------------- 1. Skills alignment ----------------
    matched_required: list[dict[str, Any]] = []
    missing_required: list[str] = []
    for skill in required_skills:
        hit = _match_skill(skill, user_skills)
        if hit:
            matched_required.append({"skill": skill, "matched_via": hit["name"], "status": hit["status"], "status_label": status_of(hit), "evidence": hit["evidence"], "strength": hit["strength"]})
        else:
            missing_required.append(skill)
    matched_preferred: list[dict[str, Any]] = []
    missing_preferred: list[str] = []
    for skill in preferred_skills:
        hit = _match_skill(skill, user_skills)
        if hit:
            matched_preferred.append({"skill": skill, "matched_via": hit["name"], "status": hit["status"], "status_label": status_of(hit), "evidence": hit["evidence"], "strength": hit["strength"]})
        else:
            missing_preferred.append(skill)
    if required_skills:
        req_ratio = len(matched_required) / len(required_skills)
        pref_ratio = (len(matched_preferred) / len(preferred_skills)) if preferred_skills else req_ratio
        skills_ratio = 0.8 * req_ratio + 0.2 * pref_ratio
        skills_expl = (
            f"{len(matched_required)} of {len(required_skills)} required skills and {len(matched_preferred)} of {len(preferred_skills)} preferred skills "
            f"are evidenced in your resume or evidence bank. Required skills carry 80% of this dimension, preferred skills 20%."
        )
    elif preferred_skills:
        skills_ratio = len(matched_preferred) / len(preferred_skills)
        skills_expl = f"No explicit required-skill list was found; {len(matched_preferred)} of {len(preferred_skills)} preferred skills are evidenced."
    elif all_job_skills:
        skills_ratio = 0.6
        skills_expl = "Skills were identified but could not be split into required vs. preferred; this dimension is scored neutral."
    else:
        skills_ratio = 0.6
        skills_expl = "No specific skills could be extracted from this job description, so skills alignment is scored neutral (60%)."
    skills_evidence = (
        [{"text": f"Matched: {m['skill']}", "detail": f"{m['status_label']} — {m['evidence']}"} for m in matched_required] +
        [{"text": f"Matched (preferred): {m['skill']}", "detail": f"{m['status_label']} — {m['evidence']}"} for m in matched_preferred] +
        [{"text": f"Missing required: {s}", "detail": "No direct evidence found in your resume or evidence bank."} for s in missing_required]
    )
    dim_skills = _dimension("skills_alignment", skills_ratio, skills_expl, skills_evidence, {"required_matched": len(matched_required), "required_total": len(required_skills), "preferred_matched": len(matched_preferred), "preferred_total": len(preferred_skills)})

    # ---------------- 2. Relevant experience ----------------
    stats = content.get("stats") or {}
    years = stats.get("total_experience_years")
    years_source = "resume dates"
    if years is None and profile.get("years_experience") is not None:
        years = float(profile["years_experience"])
        years_source = "profile"
    required_years = parsed_job.get("min_years_experience")
    if required_years:
        if years is None:
            years_ratio = 0.5
            years_expl = f"The job asks for {required_years}+ years, but your resume does not show dated roles. Add dates so this can be assessed fairly."
        else:
            years_ratio = min(1.0, years / float(required_years))
            years_expl = f"The job asks for {required_years}+ years; your resume evidences about {years} years ({years_source})."
    else:
        years_ratio = 0.75
        years_expl = "The job description does not state a minimum number of years; a neutral baseline is used."
    coverage_items = (parsed_job.get("responsibilities") or [])[:6] + (parsed_job.get("required_qualifications") or [])[:4]
    coverage_matches: list[dict[str, Any]] = []
    if coverage_items and pool:
        for item in coverage_items:
            best_ev, best_sim = None, 0.0
            for ev in pool:
                sim = text_similarity(item, ev["text"])
                if sim > best_sim:
                    best_ev, best_sim = ev, sim
            if best_ev:
                coverage_matches.append({"item": item[:200], "evidence": best_ev["text"][:240], "source": best_ev["source"], "similarity": best_sim})
        coverage_matches.sort(key=lambda m: -m["similarity"])
        strong = [m for m in coverage_matches if m["similarity"] >= 0.40]
        partial = [m for m in coverage_matches if 0.24 <= m["similarity"] < 0.40]
        coverage_ratio = min(1.0, (len(strong) + 0.5 * len(partial)) / max(1, len(coverage_matches)))
        coverage_expl = f"{len(strong)} of {len(coverage_matches)} job requirements/responsibilities have strong support in your experience evidence and {len(partial)} have partial support."
    else:
        coverage_ratio = 0.6
        coverage_expl = "Not enough job requirements or resume evidence was available to assess domain coverage; a neutral baseline is used."
    if required_years:
        exp_ratio = 0.55 * years_ratio + 0.45 * coverage_ratio
    else:
        exp_ratio = 0.35 * years_ratio + 0.65 * coverage_ratio
    exp_expl = f"{years_expl} {coverage_expl} Weighting: {'55% years, 45% evidence coverage' if required_years else '35% years baseline, 65% evidence coverage'}."
    dim_exp = _dimension("relevant_experience", exp_ratio, exp_expl, [{"text": m["item"], "detail": f"Supported by ({m['source']}): {m['evidence']} [similarity {round(m['similarity'] * 100)}%]"} for m in coverage_matches[:5]], {"years": years, "required_years": required_years, "years_ratio": round(years_ratio, 3), "coverage_ratio": round(coverage_ratio, 3)})

    # ---------------- 3. Responsibility alignment ----------------
    resp_items = (parsed_job.get("responsibilities") or [])[:10]
    if not resp_items:
        resp_items = (parsed_job.get("required_qualifications") or [])[:8]
    resp_rows: list[dict[str, Any]] = []
    if resp_items and pool:
        covered_units = 0.0
        for item in resp_items:
            best_ev, best_sim = None, 0.0
            for ev in pool:
                sim = text_similarity(item, ev["text"])
                if sim > best_sim:
                    best_ev, best_sim = ev, sim
            covered_units += min(1.0, best_sim / 0.42)
            resp_rows.append({"item": item[:220], "evidence": (best_ev or {}).get("text", "")[:260], "source": (best_ev or {}).get("source", ""), "similarity": round(best_sim, 3)})
        resp_ratio = covered_units / len(resp_items)
        strong_resp = sum(1 for r in resp_rows if r["similarity"] >= 0.42)
        resp_expl = f"{strong_resp} of {len(resp_items)} listed responsibilities are strongly mirrored by your experience bullets, and partial matches receive proportional credit (a 42% similarity counts as full coverage for that item)."
    else:
        resp_ratio = 0.55
        resp_expl = "No responsibility statements were identified in the job description; this dimension is scored with a neutral baseline."
    resp_rows_sorted = sorted(resp_rows, key=lambda r: -r["similarity"])
    dim_resp = _dimension("responsibility_alignment", resp_ratio, resp_expl,
                          [{"text": f"Job: {r['item']}", "detail": f"Your evidence ({r['source']}): {r['evidence']} [similarity {round(r['similarity'] * 100)}%]"} for r in resp_rows_sorted if r["similarity"] > 0.08][:6],
                          {"responsibility_count": len(resp_items)})

    # ---------------- 4. Industry experience ----------------
    job_industry = (parsed_job.get("industry_hint") or {}).get("id")
    user_industry_ids: list[str] = []
    for ind in (profile.get("industries_worked") or []):
        from ..industry.catalog import find_industry_by_name
        found = find_industry_by_name(str(ind))
        if found and found["id"] not in user_industry_ids:
            user_industry_ids.append(found["id"])
    corpus_text = " ".join([summary_text] + [f"{r.get('title','')} {r.get('employer','')} {' '.join(b.get('text','') for b in r.get('bullets', []))}" for r in (content.get('experience') or [])] + [i.get("name", "") for i in (content.get("skills") or []) + (content.get("tools") or [])])
    detected = detect_industries(corpus_text, limit=3)
    if detected:
        # Only count detected industries with meaningful signal (at least half the
        # strongest industry's keyword score and a minimum of 3 hits) so that a
        # single incidental keyword ("automotive parts", "compliance") does not
        # claim industry experience the candidate has not really shown.
        top_score = detected[0]["score"]
        for d in detected:
            if d["score"] >= max(3, top_score * 0.5) and d["id"] not in user_industry_ids:
                user_industry_ids.append(d["id"])
    user_industry_names = [INDUSTRIES_BY_ID[i]["name"] for i in user_industry_ids if i in INDUSTRIES_BY_ID]
    ind_evidence: list[dict[str, Any]] = []
    if job_industry and job_industry in INDUSTRIES_BY_ID:
        job_ind = INDUSTRIES_BY_ID[job_industry]
        job_ind_name = job_ind["name"]
        if job_industry in user_industry_ids:
            ind_ratio = 1.0
            ind_expl = f"Your experience shows direct evidence of the {job_ind_name} industry."
            ind_evidence.append({"text": f"{job_ind_name} experience", "detail": f"Detected from: {', '.join(user_industry_names)}"})
            if detected and detected[0]["id"] == job_industry:
                ind_evidence.append({"text": "Resume industry signals", "detail": f"Matched keywords: {', '.join(detected[0]['matched_keywords'][:6])}"})
        else:
            adjacent = set(job_ind.get("adjacent_industries", []))
            for uid in user_industry_ids:
                other = INDUSTRIES_BY_ID.get(uid)
                if other and (uid in adjacent or job_industry in other.get("adjacent_industries", [])):
                    adjacent.add(uid)
            adjacent_user = [u for u in user_industry_ids if u in adjacent]
            if adjacent_user:
                ind_ratio = 0.55
                names = ", ".join(INDUSTRIES_BY_ID[u]["name"] for u in adjacent_user if u in INDUSTRIES_BY_ID)
                ind_expl = f"The job appears to sit in {job_ind_name}. You have not shown direct experience in {job_ind_name}, but your experience in {names} is adjacent and has meaningful overlap."
                ind_evidence.append({"text": f"Adjacent industry: {names}", "detail": f"{names} and {job_ind_name} share transferable practices."})
            elif user_industry_ids:
                ind_ratio = 0.25
                ind_expl = f"The job appears to sit in {job_ind_name}, while your experience is in {', '.join(user_industry_names)}. No direct or adjacent link was established by this analysis."
            else:
                ind_ratio = 0.4
                ind_expl = f"The job appears to sit in {job_ind_name}, but no industry experience could be detected from your resume or profile."
        ind_evidence.append({"text": "Job industry signals", "detail": f"Detected: {job_ind_name} (from job title/description keywords)"})
    else:
        ind_ratio = 0.6
        ind_expl = "The job's industry could not be determined from the description, so industry experience is scored neutral (60%)."
        job_ind_name = None
    dim_ind = _dimension("industry_experience", ind_ratio, ind_expl, ind_evidence, {"job_industry": job_industry, "job_industry_name": job_ind_name, "user_industries": user_industry_ids})

    # ---------------- 5. Tools & technology ----------------
    job_tools: list[str] = []
    for s in parsed_job.get("required_skills", []) + parsed_job.get("preferred_skills", []):
        if s.get("kind") in ("tool", "technology"):
            job_tools.append(s["name"])
    for t in parsed_job.get("tools", []):
        if t.get("name") not in job_tools:
            job_tools.append(t["name"])
    tool_matched: list[dict[str, Any]] = []
    tool_missing: list[str] = []
    if job_tools:
        weighted = 0.0
        for tool in job_tools:
            hit = _match_skill(tool, user_skills)
            if hit:
                weighted += 1.0 if hit["strength"] >= 0.85 else 0.7
                tool_matched.append({"skill": tool, "matched_via": hit["name"], "status": hit["status"], "status_label": status_of(hit), "evidence": hit["evidence"], "strength": hit["strength"]})
            else:
                tool_missing.append(tool)
        tools_ratio = weighted / len(job_tools)
        tools_expl = f"{len(tool_matched)} of {len(job_tools)} specific tools/technologies named in the job are evidenced in your profile, resume or evidence bank (inferred evidence counts 70%)."
    else:
        tools_ratio = 0.6
        tools_expl = "No specific tools or technologies were named in the job description, so this dimension is scored neutral (60%)."
    dim_tools = _dimension("tools_technology", tools_ratio, tools_expl,
                           [{"text": f"Matched tool: {m['skill']}", "detail": f"{m['status_label']} — {m['evidence']}"} for m in tool_matched] + [{"text": f"Tool not evidenced: {t}", "detail": "Not found in your resume, profile or evidence bank."} for t in tool_missing],
                           {"matched": len(tool_matched), "total": len(job_tools)})

    # ---------------- 6. Seniority alignment ----------------
    job_level_key = parsed_job.get("seniority") or "mid"
    job_level = SENIORITY_LEVELS.get(job_level_key, 2)
    cand = _candidate_seniority(content, years)
    if parsed_job.get("seniority_source") == "default" and not required_years:
        sen_ratio = 0.65
        sen_expl = f"No seniority signal was found in the job title; your experience reads as {cand['label']} ({cand['source']}). A neutral baseline is used."
    elif cand["level"] is None:
        sen_ratio = 0.5
        sen_expl = f"The job reads as {SENIORITY_LABELS.get(job_level_key, job_level_key)}, but your seniority could not be determined from your resume. Add dated roles and clear titles."
    else:
        diff = abs(job_level - cand["level"])
        sen_ratio = 1.0 if diff == 0 else (0.75 if diff == 1 else (0.4 if diff == 2 else 0.15))
        sen_expl = f"The job reads as {SENIORITY_LABELS.get(job_level_key, job_level_key)} and your profile reads as {cand['label']} ({cand['source']}). "
        if diff == 0:
            sen_expl += "The levels align."
        elif diff == 1:
            sen_expl += "A one-level difference is common in successful applications and receives 75% credit."
        else:
            sen_expl += f"A {diff}-level difference reduces this dimension; consider whether the role is a stretch or a step down."
    dim_sen = _dimension("seniority_alignment", sen_ratio, sen_expl, [
        {"text": f"Job seniority: {SENIORITY_LABELS.get(job_level_key, job_level_key)}", "detail": f"Inferred from job title ({parsed_job.get('seniority_source', 'default')})."},
        {"text": f"Your seniority: {cand['label']}", "detail": f"Inferred from {cand['source']}."},
    ], {"job_seniority": job_level_key, "candidate_seniority": cand.get("key")})

    # ---------------- 7. Education & certifications ----------------
    job_edu = parsed_job.get("education_level")
    cand_edu, cand_edu_labels = _education_level_from_content(content)
    edu_evidence: list[dict[str, Any]] = []
    if job_edu:
        job_edu_level = EDU_LEVELS.get(job_edu, 3)
        if cand_edu:
            cand_level = EDU_LEVELS.get(cand_edu, 0)
            if cand_level >= job_edu_level:
                edu_ratio = 1.0
                edu_expl = f"The job requests {EDU_LABELS.get(job_edu, job_edu)}; your resume shows {EDU_LABELS.get(cand_edu, cand_edu)} or higher."
            elif parsed_job.get("education_equivalent_experience"):
                edu_ratio = 0.6
                edu_expl = f"The job requests {EDU_LABELS.get(job_edu, job_edu)} (or equivalent experience); your highest detected credential is {EDU_LABELS.get(cand_edu, cand_edu)}. Equivalent experience may be accepted — partial credit."
            else:
                edu_ratio = 0.25
                edu_expl = f"The job requests {EDU_LABELS.get(job_edu, job_edu)}; your highest detected credential is {EDU_LABELS.get(cand_edu, cand_edu)}. Highlight equivalent experience if the employer accepts it."
        else:
            edu_ratio = 0.5 if parsed_job.get("education_equivalent_experience") else 0.35
            edu_expl = f"The job requests {EDU_LABELS.get(job_edu, job_edu)}, but no education was detected in your resume."
        edu_evidence.append({"text": f"Education requirement: {EDU_LABELS.get(job_edu, job_edu)}", "detail": edu_expl})
    else:
        edu_ratio = 0.75
        edu_expl = "No explicit education requirement was found in the job description; a 75% neutral baseline is used."
        edu_evidence.append({"text": "No explicit education requirement found", "detail": "Scored with a neutral baseline."})

    job_certs = parsed_job.get("certifications") or []
    required_certs = [c for c in job_certs if not c.get("preferred")]
    preferred_certs = [c for c in job_certs if c.get("preferred")]
    cert_corpus = " ".join(
        [c.get("name", "") for c in content.get("certifications") or []] +
        [summary_text] +
        [f"{r.get('title','')} {r.get('employer','')} {' '.join(b.get('text','') for b in r.get('bullets', []))}" for r in content.get("experience") or []] +
        [i.get("name", "") for i in (content.get("skills") or []) + (content.get("tools") or [])] +
        [src.get("detail", "") for row in (inventory or {}).get("skills", []) for src in row.get("sources", [])]
    ).lower()
    cert_matched: list[str] = []
    cert_missing: list[str] = []
    for cert in job_certs:
        name = cert["name"]
        aliases = [name.lower()]
        if name == "CompTIA Security+":
            aliases += ["security+", "comptia security"]
        if name == "Six Sigma":
            aliases += ["six sigma", "green belt", "black belt"]
        if name == "RN License":
            aliases += ["registered nurse", "rn license", "active rn"]
        hit = any(a in cert_corpus for a in aliases)
        (cert_matched if hit else cert_missing).append(f"{name}{' (preferred)' if cert.get('preferred') else ''}")
    if job_certs:
        cert_units = 0.0
        for cert in job_certs:
            hit = any(a in cert_corpus for a in ([cert["name"].lower()] + (["security+", "comptia security"] if cert["name"] == "CompTIA Security+" else []) + (["six sigma", "green belt", "black belt"] if cert["name"] == "Six Sigma" else [])))
            cert_units += 1.0 if hit else (0.3 if cert.get("preferred") else 0.0)
        cert_ratio = cert_units / len(job_certs)
        cert_expl = f"{len(cert_matched)} of {len(job_certs)} certifications mentioned in the job were found in your resume or evidence bank."
    else:
        cert_ratio = 1.0
        cert_expl = "The job description does not mention specific certifications."
    edu_cert_ratio = 0.5 * edu_ratio + 0.5 * cert_ratio
    edu_evidence.append({"text": "Certifications", "detail": cert_expl})
    for c in cert_matched:
        edu_evidence.append({"text": f"Certification evidenced: {c}", "detail": "Found in your resume, profile or evidence bank."})
    for c in cert_missing:
        edu_evidence.append({"text": f"Certification not evidenced: {c}", "detail": "Not found in your resume or evidence bank."})
    dim_edu = _dimension("education_certifications", edu_cert_ratio, f"{edu_expl} {cert_expl}", edu_evidence, {"job_education": job_edu, "candidate_education": cand_edu, "cert_matched": len(cert_matched), "cert_total": len(job_certs)})

    # ---------------- 8. Transferable skills ----------------
    user_skill_names = [entry["name"] for entry in user_skills.values()]
    transferable: list[dict[str, Any]] = []
    if required_skills:
        units = 0.0
        for skill in required_skills:
            hit = _match_skill(skill, user_skills)
            if hit:
                units += 1.0
                continue
            bridges = transferable_bridges(user_skill_names, skill)
            # prefer verified / explicit sources by strength
            best_bridge = None
            best_score = 0.0
            for b in bridges:
                entry = user_skills.get(b["from_skill"].lower())
                if entry is None:
                    continue
                score = b["strength"] * (1.0 if entry["strength"] >= 0.85 else 0.85)
                if score > best_score:
                    best_score, best_bridge = score, b
            if best_bridge:
                units += min(0.65, best_score)
                transferable.append({**best_bridge, "strength": round(min(0.65, best_score), 2)})
        transfer_ratio = units / len(required_skills)
        transfer_expl = (
            f"Of {len(required_skills)} required skills, {len(matched_required)} are directly evidenced and {len(transferable)} more are supported by closely related skills you already have. "
            "Transferable bridges receive partial credit (45–65%); missing skills with no bridge receive none."
        )
    else:
        transfer_ratio = 0.6
        transfer_expl = "No required skills were extracted, so transferable-skill bridging is scored with a neutral baseline (60%)."
    dim_transfer = _dimension("transferable_skills", transfer_ratio, transfer_expl,
                              [{"text": f"{t['from_skill']} → {t['to_skill']}", "detail": t["why"] + f" Credit: {round(t['strength'] * 100)}%."} for t in transferable[:8]],
                              {"direct_matches": len(matched_required), "bridge_count": len(transferable), "required_total": len(required_skills)})

    dimensions = [dim_skills, dim_exp, dim_resp, dim_ind, dim_tools, dim_sen, dim_edu, dim_transfer]
    overall = round(sum(d["score"] for d in dimensions), 1)
    if overall >= 80:
        label = "Strong match"
    elif overall >= 65:
        label = "Good match"
    elif overall >= 50:
        label = "Moderate match"
    else:
        label = "Low match"

    # Confidence: depends on how much structure the job description yielded AND
    # how much evidence the resume contains. An empty resume is always low confidence.
    job_points = 0.0
    job_points += 1 if len(required_skills) >= 3 else (0.5 if required_skills else 0)
    job_points += 1 if len(parsed_job.get("responsibilities") or []) >= 2 else (0.5 if parsed_job.get("responsibilities") else 0)
    job_points += 1 if (parsed_job.get("min_years_experience") or parsed_job.get("education_level")) else 0
    resume_points = 0.0
    resume_points += 1 if (stats.get("bullet_count") or 0) >= 3 else 0
    resume_points += 1 if (content.get("skills") or content.get("tools")) else 0
    info_points = job_points + resume_points
    if info_points >= 4 and resume_points >= 1.5 and job_points >= 2:
        confidence = "high"
    elif info_points >= 2.5 and resume_points >= 1 and job_points >= 1.5:
        confidence = "medium"
    else:
        confidence = "low"
    confidence_note = (
        f"Confidence is {confidence}: the job yielded {len(required_skills)} required skill(s) and {len(parsed_job.get('responsibilities') or [])} responsibility statement(s); "
        f"your resume yielded {len(user_skills)} identifiable skills and {stats.get('bullet_count', 0)} bullet(s)."
    )

    # Missing qualifications
    missing: list[dict[str, Any]] = []
    bridge_by_target = {t["to_skill"]: t for t in transferable}
    for skill in missing_required:
        bridge = bridge_by_target.get(skill)
        if bridge:
            continue  # bridged skills are shown under transferable skills, not as hard gaps
        missing.append({"type": "skill", "item": skill, "importance": "required", "why": "Listed as required in the job description and no direct or closely related evidence was found in your resume or evidence bank."})
    for skill in missing_preferred:
        missing.append({"type": "skill", "item": skill, "importance": "preferred", "why": "Listed as preferred/nice-to-have; not evidenced in your resume or evidence bank."})
    if required_years and years is not None and years < required_years:
        missing.append({"type": "experience", "item": f"{required_years}+ years of experience", "importance": "required", "why": f"Your resume evidences about {years} years ({years_source}). Highlight relevant scope and outcomes even if total years are lower."})
    if required_years and years is None:
        missing.append({"type": "experience", "item": f"{required_years}+ years of experience (unverified)", "importance": "required", "why": "Your resume does not include dated roles, so the years requirement could not be verified."})
    if job_edu and (cand_edu is None or EDU_LEVELS.get(cand_edu, 0) < EDU_LEVELS.get(job_edu, 3)):
        missing.append({"type": "education", "item": EDU_LABELS.get(job_edu, job_edu), "importance": "required", "why": f"Requested in the job description; highest detected credential: {EDU_LABELS.get(cand_edu, cand_edu) if cand_edu else 'none detected'}.{' Equivalent experience may be accepted.' if parsed_job.get('education_equivalent_experience') else ''}"})
    matched_cert_names = [m.replace(" (preferred)", "") for m in cert_matched]
    for c in required_certs:
        if c["name"] not in matched_cert_names:
            missing.append({"type": "certification", "item": c["name"], "importance": "required", "why": "Mentioned as a required or expected certification; not found in your resume, profile or evidence bank."})
    for c in preferred_certs:
        if c["name"] not in matched_cert_names:
            missing.append({"type": "certification", "item": c["name"], "importance": "preferred", "why": "Mentioned as a preferred or nice-to-have certification; not found in your resume, profile or evidence bank."})
    for tool in tool_missing:
        missing.append({"type": "tool", "item": tool, "importance": "preferred" if tool in preferred_skills else "required", "why": "Named in the job description; not evidenced in your resume or evidence bank. Add it only if you have genuinely used it."})

    return {
        "schema_version": 1,
        "overall_score": overall,
        "label": label,
        "confidence": confidence,
        "confidence_note": confidence_note,
        "dimensions": dimensions,
        "matched_skills": {"required": matched_required, "preferred": matched_preferred},
        "missing_required_skills": missing_required,
        "missing_preferred_skills": missing_preferred,
        "transferable_skills": sorted(transferable, key=lambda t: -t["strength"]),
        "missing_qualifications": missing,
        "candidate_snapshot": {
            "years_experience": years, "seniority": cand.get("key"), "seniority_label": cand["label"],
            "education": cand_edu, "education_labels": cand_edu_labels, "industries": user_industry_ids,
            "industry_names": user_industry_names, "skill_count": len(user_skills),
        },
        "job_snapshot": {
            "required_years": required_years, "seniority": job_level_key, "education_level": job_edu,
            "industry": job_industry, "industry_name": job_ind_name, "tools": job_tools,
            "required_skills": required_skills, "preferred_skills": preferred_skills,
        },
        "disclaimer": BRANDING["score_disclaimer"],
        "methodology": (
            "Eight weighted dimensions: skills alignment (24), relevant experience (18), transferable skills (14), responsibility alignment (14), "
            "tools & technologies (9), industry experience (8), seniority alignment (7), education & certifications (6). "
            "Matches use a canonical skills taxonomy with alias resolution, related-skill bridges, concept-aware text similarity and structured seniority/education rules. "
            "No generative AI is required for matching; results are deterministic and reproducible."
        ),
        "generated_at": utcnow(),
    }
