"""Deterministic job description parsing."""
from __future__ import annotations

import re
from typing import Any

from ...core.utils import clean_text, normalize_newlines
from ..industry.catalog import detect_industries
from ..resume.taxonomy import FAMILY_LABELS, SKILLS, find_skills

SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("preferred", re.compile(r"^(?:preferred|desired|nice[\s-]to[\s-]have|good[\s-]to[\s-]have|bonus(?:\s+points?)?|preferred\s+(?:skills|qualifications|experience)|additional\s+(?:skills|qualifications)|stand[\s-]out\s+candidates?|great\s+to\s+have)\b", re.I)),
    ("required", re.compile(r"^(?:requirements?|required\s+(?:skills|qualifications|experience)|minimum\s+qualifications|basic\s+qualifications|must[\s-]haves?|what\s+(?:we(?:'| a)re\s+looking\s+for|you(?:'| wi)ll\s+need|you\s+need|you\s+bring)|who\s+you\s+are|qualifications?|skills?\s*(?:&|and)\s*(?:experience|qualifications)|your\s+(?:profile|background|experience)|candidate\s+(?:profile|requirements)|what\s+you\s+bring)\b", re.I)),
    ("responsibilities", re.compile(r"^(?:responsibilities|key\s+responsibilities|responsibilities?\s*(?:&|and)\s*(?:accountabilities|duties)|what\s+you(?:'| wi)ll\s+do|what\s+you(?:'|ll)\s+be\s+doing|the\s+(?:role|opportunity|job|position)|role\s+(?:overview|description|purpose)|your\s+(?:role|impact|mission|responsibilities)|day[\s-]to[\s-]day|duties|key\s+duties|accountabilities|about\s+the\s+role|position\s+summary|job\s+summary|scope\s+of\s+(?:role|work))\b", re.I)),
    ("company", re.compile(r"^(?:about\s+(?:us|the\s+company|our\s+team)|who\s+we\s+are|our\s+(?:company|mission|story)|company\s+overview|benefits?|perks|what\s+we\s+offer|why\s+(?:join|work)|compensation|salary|equal\s+opportunity|eeo|diversity|our\s+culture|life\s+at)\b", re.I)),
]

CERT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ISTQB", re.compile(r"\bISTQB\b", re.I)),
    ("CPA", re.compile(r"\bCPA\b|certified public accountant", re.I)),
    ("CFA", re.compile(r"\bCFA\b", re.I)),
    ("CMA", re.compile(r"\bCMA\b", re.I)),
    ("CIA", re.compile(r"\bCIA\b", re.I)),
    ("PMP", re.compile(r"\bPMP\b|project management professional", re.I)),
    ("CISSP", re.compile(r"\bCISSP\b", re.I)),
    ("CISA", re.compile(r"\bCISA\b", re.I)),
    ("CompTIA Security+", re.compile(r"security\+|comptia security", re.I)),
    ("CompTIA CySA+", re.compile(r"cysa\+", re.I)),
    ("OSCP", re.compile(r"\bOSCP\b", re.I)),
    ("CCSP", re.compile(r"\bCCSP\b", re.I)),
    ("CSPO", re.compile(r"\bCSPO\b|certified scrum product owner", re.I)),
    ("CSM", re.compile(r"\bCSM\b|certified scrum ?master", re.I)),
    ("PSM", re.compile(r"\bPSM\b|professional scrum master", re.I)),
    ("Six Sigma", re.compile(r"six sigma", re.I)),
    ("CQE", re.compile(r"\bCQE\b|certified quality engineer", re.I)),
    ("INCOSE", re.compile(r"\bINCOSE\b|\bASEP\b|\bCSEP\b", re.I)),
    ("RHIA", re.compile(r"\bRHIA\b", re.I)),
    ("CCM", re.compile(r"\bCCM\b|certified case manager", re.I)),
    ("CPC", re.compile(r"\bCPC\b|certified professional coder", re.I)),
    ("BLS", re.compile(r"\bBLS\b", re.I)),
    ("ACLS", re.compile(r"\bACLS\b", re.I)),
    ("RN License", re.compile(r"active\s+(?:rn|registered nurse)\s+licen[sc]e|registered nurse licen[sc]e|\brn\s+licen[sc]e", re.I)),
    ("AWS Certification", re.compile(r"aws certified|aws certification", re.I)),
    ("Azure Certification", re.compile(r"azure (?:administrator|ai engineer|fundamentals|solutions architect)|microsoft certified", re.I)),
    ("Google Cloud Certification", re.compile(r"google (?:cloud )?(?:professional|associate) (?:machine learning|data|cloud|architect)", re.I)),
    ("Series 7", re.compile(r"series\s*7\b", re.I)),
    ("CAPP", re.compile(r"\bCAPP\b|certified accounts payable", re.I)),
    ("CHDA", re.compile(r"\bCHDA\b", re.I)),
    ("PHR/SPHR", re.compile(r"\b(?:PHR|SPHR|SHRM-CP|SHRM-SCP)\b", re.I)),
]

_SENIORITY_TITLE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("executive", re.compile(r"\b(?:chief|cto|cio|ceo|coo|cfo|vp|vice president|svp|evp|head of)\b", re.I)),
    ("director", re.compile(r"\bdirector\b", re.I)),
    ("manager", re.compile(r"\b(?:people manager|engineering manager|marketing manager|finance manager|nurse manager|plant manager|program manager|project manager|product manager|account manager|case manager|hiring manager|manager)\b", re.I)),
    ("lead", re.compile(r"\b(?:lead|principal|staff|architect|supervisor|superintendent)\b", re.I)),
    ("senior", re.compile(r"\b(?:senior|sr\.?|iii)\b", re.I)),
    ("entry", re.compile(r"\b(?:intern|internship|entry[\s-]level|junior|jr\.?|graduate|trainee|apprentice|associate)\b", re.I)),
]

SENIORITY_LEVELS = {"intern": 0, "entry": 1, "mid": 2, "senior": 3, "lead": 4, "manager": 4, "director": 5, "executive": 6}
SENIORITY_LABELS = {"intern": "Intern", "entry": "Entry level", "mid": "Mid level", "senior": "Senior", "lead": "Lead / Principal", "manager": "Manager", "director": "Director", "executive": "Executive"}

_EDU_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("doctorate", re.compile(r"\b(?:ph\.?\s?d|doctorate|doctoral|m\.?d\.?|ed\.?d\.?|d\.?d\.?s|d\.?v\.?m)\b", re.I)),
    ("master", re.compile(r"\b(?:master(?:'s)?(?:\s+degree)?|m\.?s\.?|m\.?a\.?|m\.?b\.?a\.?|msc|meng|m\.?ed\.?|m\.?p\.?h\.?|graduate degree)\b", re.I)),
    ("bachelor", re.compile(r"\b(?:bachelor(?:'s)?(?:\s+degree)?|b\.?s\.?|b\.?a\.?|b\.?sc|b\.?tech|b\.?e\.?|b\.?eng|undergraduate degree|four[\s-]year degree|4[\s-]year degree)\b", re.I)),
    ("associate", re.compile(r"\b(?:associate(?:'s)?\s+degree|associate degree|diploma)\b", re.I)),
    ("high_school", re.compile(r"\b(?:high school diploma|ged|high school equivalency)\b", re.I)),
]
EDU_LEVELS = {"high_school": 1, "associate": 2, "bachelor": 3, "master": 4, "doctorate": 5}
EDU_LABELS = {"high_school": "High school diploma", "associate": "Associate degree", "bachelor": "Bachelor's degree", "master": "Master's degree", "doctorate": "Doctorate"}


def _match_heading(line: str) -> tuple[str, str] | None:
    stripped = line.strip().strip("*_# ").strip()
    if not stripped or len(stripped) > 90:
        return None
    cleaned = stripped.rstrip(":：").strip()
    cleaned = re.sub(r"^[•▪▸\-–—*]\s*", "", cleaned)
    # Allow "Heading: content" on one line by checking only the prefix before a colon
    for kind, pattern in SECTION_PATTERNS:
        if pattern.match(cleaned):
            # ensure it is not an ordinary long requirement sentence
            words = cleaned.split()
            if len(words) <= 12:
                return kind, stripped
    return None


def _clause_bounds(text: str, pos: int) -> tuple[int, int]:
    """Bounds of the clause (sentence/bullet/semicolon segment) containing pos."""
    left = max(text.rfind(ch, 0, pos) for ch in "\n.;•")
    rights = [i for i in (text.find(ch, pos) for ch in "\n.;•") if i != -1]
    right = min(rights) if rights else len(text)
    return left + 1, right


def _section_at(text: str, pos: int) -> str:
    """Which detected section a character position belongs to."""
    section = "general"
    offset = 0
    for line in text.split("\n"):
        heading = _match_heading(line)
        if heading:
            section = heading[0]
        if offset + len(line) >= pos:
            return section
        offset += len(line) + 1
    return section


def _lines_to_items(lines: list[str]) -> list[str]:
    items: list[str] = []
    current = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            if current:
                items.append(current)
                current = ""
            continue
        bullet = re.match(r"^(?:[•▪▸▹◦‣∙·*]|[-–—](?=\s)|\d+[.)](?=\s))\s*(.*)$", line)
        if bullet:
            if current:
                items.append(current)
            current = bullet.group(1).strip()
        elif current and (not re.search(r"[.!?:;]$", current) or re.match(r"^[a-z(]", line)):
            current = current + " " + line
        else:
            if current:
                items.append(current)
            current = line
    if current:
        items.append(current)
    cleaned: list[str] = []
    for item in items:
        text = clean_text(item).strip(" •-–—*")
        if len(text) >= 8:
            cleaned.append(text[:600])
    return cleaned


def parse_job_description(description: str, title: str = "", employer: str = "") -> dict[str, Any]:
    text = normalize_newlines(description or "")
    lines = text.split("\n")
    sections: dict[str, list[str]] = {"required": [], "preferred": [], "responsibilities": [], "company": [], "general": []}
    section_heads: list[str] = []
    current = "general"
    found_any_heading = False
    for line in lines:
        heading = _match_heading(line)
        if heading:
            kind, raw = heading
            found_any_heading = True
            section_heads.append(raw)
            # handle "Heading: inline content"
            stripped = line.strip().strip("*_# ").strip()
            remainder = ""
            if ":" in stripped:
                after = stripped.split(":", 1)[1].strip()
                if after and len(after.split()) > 2:
                    remainder = after
            current = kind
            if remainder:
                sections[current].append(remainder)
            continue
        sections[current].append(line)

    required_q = _lines_to_items(sections["required"])
    preferred_q = _lines_to_items(sections["preferred"])
    responsibilities = _lines_to_items(sections["responsibilities"])
    general_items = _lines_to_items(sections["general"])

    # Without explicit headings, classify sentences by cue words.
    if not found_any_heading or (not required_q and not preferred_q and not responsibilities):
        unclassified = general_items if not found_any_heading else general_items + required_q + preferred_q + responsibilities
        if not found_any_heading:
            required_q, preferred_q, responsibilities = [], [], []
        else:
            required_q, preferred_q, responsibilities = list(required_q), list(preferred_q), list(responsibilities)
        for item in general_items:
            low = item.lower()
            if re.search(r"\b(?:preferred|nice to have|a plus|is a plus|bonus|desirable|good to have)\b", low):
                preferred_q.append(item)
            elif re.search(r"\b(?:required|must have|must be|minimum|at least \d+|\d+\+?\s*years|proven experience|strong experience|hands-on experience|degree in|bachelor|master|ph\.?d|certification)\b", low):
                required_q.append(item)
            elif re.match(r"^(?:you will|own|lead|build|design|develop|manage|support|drive|deliver|create|maintain|collaborate|partner|analy[sz]e|plan|execute|coordinate|conduct|ensure|define|implement)\b", low):
                responsibilities.append(item)
            else:
                required_q.append(item) if len(required_q) < 8 and len(responsibilities) >= 3 else responsibilities.append(item)

    required_q = required_q[:30]
    preferred_q = preferred_q[:25]
    responsibilities = responsibilities[:25]

    req_text = "\n".join(required_q)
    pref_text = "\n".join(preferred_q)
    resp_text = "\n".join(responsibilities)
    full_text = "\n".join([title or "", description or ""])

    all_matches = find_skills(full_text)
    by_name = {m["name"]: m for m in all_matches}
    req_names: list[str] = []
    pref_names: list[str] = []
    if req_text:
        req_names = [m["name"] for m in find_skills(req_text)]
    if pref_text:
        pref_names = [m["name"] for m in find_skills(pref_text) if m["name"] not in req_names]
    if not req_names and not found_any_heading:
        # no structure at all: treat detected skills that appear in preferred sentences as preferred
        pref_names_from_cues = set()
        for sent in re.split(r"(?<=[.!?])\s+|\n+", description or ""):
            if re.search(r"\b(?:preferred|nice to have|a plus|bonus|desirable)\b", sent, re.I):
                pref_names_from_cues.update(m["name"] for m in find_skills(sent))
        req_names = [n for n in by_name if n not in pref_names_from_cues]
        pref_names = [n for n in by_name if n in pref_names_from_cues]
    elif not req_names and pref_names:
        # only preferred section matched skills explicitly; still surface other detected skills as required
        req_names = [n for n in by_name if n not in pref_names and n not in req_text]
    if not pref_names and found_any_heading:
        # preferred skills sometimes live inside requirement bullets with "plus/preferred" phrasing
        for item in required_q + general_items:
            if re.search(r"\b(?:preferred|nice to have|a plus|is a plus|bonus|desirable)\b", item, re.I):
                for m in find_skills(item):
                    if m["name"] not in req_names and m["name"] not in pref_names:
                        pref_names.append(m["name"])

    def skill_entry(name: str) -> dict[str, Any]:
        sdef = SKILLS[name]
        return {"name": name, "family": sdef.family, "family_label": FAMILY_LABELS.get(sdef.family, sdef.family), "kind": sdef.kind, "excerpt": (by_name.get(name) or {}).get("excerpt", "")}

    required_skills = [skill_entry(n) for n in req_names if n in SKILLS]
    preferred_skills = [skill_entry(n) for n in pref_names if n in SKILLS and n not in req_names]
    tool_names: list[str] = []
    for entry in required_skills + preferred_skills:
        if entry["kind"] in ("tool", "technology"):
            tool_names.append(entry["name"])
    tools = [{"name": n, "required": any(e["name"] == n for e in required_skills)} for n in tool_names]

    # Years of experience
    min_years = None
    years_source = ""
    search_texts = [req_text, resp_text, description or ""]
    year_re = re.compile(r"(\d{1,2})\s*(?:\+|plus|–|-|to)?\s*(?:\d{1,2}\s*)?(?:years?|yrs?)\b(?:\s+of)?(?:\s+(?:relevant|professional|industry|hands[\s-]on|related|progressive|work|full[\s-]time))?", re.I)
    for src in search_texts:
        candidates: list[int] = []
        for m in year_re.finditer(src or ""):
            try:
                val = int(m.group(1))
            except ValueError:
                continue
            if 0 < val <= 30:
                candidates.append(val)
        if candidates:
            min_years = min(candidates)
            years_source = "required qualifications" if src == req_text and req_text else ("description" if src is description or src == description else "responsibilities")
            break

    # Education
    education_level = None
    education_equivalent = False
    edu_source_text = req_text or description or ""
    for level, pattern in _EDU_PATTERNS:
        matched = False
        for m in pattern.finditer(edu_source_text):
            section = _section_at(edu_source_text, m.start())
            ls, le = _clause_bounds(edu_source_text, m.start())
            clause = edu_source_text[ls:le + 1].lower()
            # ignore "master's degree preferred" unless it sits in a required-qualifications clause
            if section != "required" and re.search(r"preferred|nice to have|a plus|bonus|desirable", clause) and not re.search(r"required|must have", clause):
                continue
            education_level = level
            matched = True
            break
        if matched:
            break
    if re.search(r"or equivalent (?:work )?experience|equivalent combination of education|degree (?:is )?(?:not required|preferred)", (description or ""), re.I):
        education_equivalent = True

    # Certifications (preferred when they sit under a Preferred heading or in a preferred clause)
    certifications: list[dict[str, Any]] = []
    for name, pattern in CERT_PATTERNS:
        m = pattern.search(full_text)
        if not m:
            continue
        section = _section_at(full_text, m.start())
        ls, le = _clause_bounds(full_text, m.start())
        clause = full_text[ls:le + 1].lower()
        after = full_text[m.end():le + 1].lower()
        pref_cue = bool(re.search(r"preferred|nice to have|a plus|bonus|desirable", clause))
        req_cue = bool(re.search(r"required|must have|minimum", clause))
        if section == "preferred":
            preferred = True
        elif pref_cue and not req_cue:
            preferred = True
        elif pref_cue and req_cue:
            # e.g. "BLS required; ACLS preferred" — decide by the cue closest after the match
            preferred = bool(re.search(r"preferred|nice to have|a plus|bonus", after)) and not bool(re.search(r"required|must have", after))
        else:
            preferred = False
        certifications.append({"name": name, "preferred": preferred})

    # Seniority from title
    seniority = "mid"
    seniority_source = "default"
    if title:
        for level, pattern in _SENIORITY_TITLE_PATTERNS:
            if pattern.search(title):
                seniority = level
                seniority_source = "title"
                break

    industry_hints = detect_industries(f"{title} {employer} {description or ''}", limit=1)
    industry_hint = {"id": industry_hints[0]["id"], "name": industry_hints[0]["name"], "score": industry_hints[0]["score"]} if industry_hints else None

    return {
        "schema_version": 1,
        "detected_sections": section_heads,
        "responsibilities": responsibilities,
        "required_qualifications": required_q,
        "preferred_qualifications": preferred_q,
        "general_qualifications": general_items[:12],
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "tools": tools,
        "min_years_experience": min_years,
        "years_source": years_source,
        "education_level": education_level,
        "education_equivalent_experience": education_equivalent,
        "certifications": certifications,
        "seniority": seniority,
        "seniority_label": SENIORITY_LABELS.get(seniority, seniority.title()),
        "seniority_source": seniority_source,
        "industry_hint": industry_hint,
        "stats": {
            "required_skill_count": len(required_skills),
            "preferred_skill_count": len(preferred_skills),
            "responsibility_count": len(responsibilities),
            "required_qualification_count": len(required_q),
            "preferred_qualification_count": len(preferred_q),
        },
    }
