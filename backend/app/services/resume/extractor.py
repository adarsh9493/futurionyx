"""Structured resume extraction with evidence provenance.

Deterministic, industry-agnostic parsing of resume text into structured data.
Every extracted item carries a source section, a verbatim excerpt, a
verification status and a confidence value. Nothing is invented: uncertain
parses are marked ``needs_confirmation`` and derived skills are marked
``inferred``.
"""
from __future__ import annotations

import re
from typing import Any

from ...core.utils import clean_text, normalize_newlines, parse_date_range, total_experience_years
from .taxonomy import (
    FAMILY_LABELS,
    SKILLS,
    extract_metrics,
    family_label,
    find_skills,
    is_tool_skill,
    resolve_skill,
)

# --------------------------------------------------------------------------- #
# Section headings
# --------------------------------------------------------------------------- #
SECTION_ALIASES: dict[str, list[str]] = {
    "summary": [
        "professional summary", "summary", "executive summary", "career summary", "summary of qualifications",
        "professional profile", "profile", "objective", "career objective", "professional objective",
        "about", "about me", "overview", "qualifications summary", "career profile", "personal statement",
    ],
    "skills": [
        "core competencies", "competencies", "key competencies", "core skills", "key skills", "skills",
        "technical skills", "skills & tools", "skills and tools", "technical proficiencies",
        "tools & technologies", "tools and technologies", "technologies", "expertise", "areas of expertise",
        "technical expertise", "skills summary", "professional skills", "skills & competencies",
        "technical skills & tools", "technical skills and tools", "skills & abilities", "core strengths",
        "technologies & tools", "core qualifications", "areas of strength", "skill highlights",
    ],
    "experience": [
        "professional experience", "work experience", "experience", "employment history", "employment",
        "work history", "career history", "relevant experience", "relevant professional experience",
        "career experience", "professional background", "experience & projects", "professional experience & projects",
        "employment experience", "work experience & internships", "industry experience",
    ],
    "education": [
        "education", "academic background", "academic qualifications", "education & training",
        "education and training", "academic credentials", "educational background", "academics",
    ],
    "certifications": [
        "certifications", "certification", "licenses & certifications", "licenses and certifications",
        "certificates", "licenses", "professional certifications", "certifications & licenses",
        "certifications and licenses", "licenses & credentials", "certifications & training",
        "certifications and training", "professional credentials",
    ],
    "projects": [
        "projects", "key projects", "selected projects", "personal projects", "academic projects",
        "technical projects", "portfolio", "selected engagements", "case studies", "project experience",
        "side projects", "research projects",
    ],
    "additional": [
        "awards", "honors", "honors & awards", "awards & honors", "awards and honors", "publications",
        "patents", "volunteer experience", "volunteering", "volunteer work", "languages", "interests",
        "activities", "leadership activities", "affiliations", "professional affiliations", "memberships",
        "professional memberships", "references", "training", "courses", "professional development",
        "additional information", "leadership", "community involvement", "hobbies", "technical publications",
        "presentations", "grants", "research",
    ],
}
_ALIAS_TO_CANONICAL: dict[str, str] = {
    alias: canonical for canonical, aliases in SECTION_ALIASES.items() for alias in aliases
}

_HEADING_CANONICAL_ORDER = ["summary", "skills", "experience", "education", "certifications", "projects"]


def _heading_key(text: str) -> str:
    key = re.sub(r"\s+", " ", (text or "").strip()).strip(":：").strip().lower()
    return re.sub(r"[^a-z& ]+", "", key)


def _is_known_heading(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 70:
        return None
    if re.search(r"@|https?://|www\.|\d{3}[-.\s]\d{3}", stripped, re.I):
        return None
    key = _heading_key(stripped)
    if key in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[key], stripped
    return None


def _looks_like_unknown_heading(line: str) -> bool:
    stripped = line.strip().rstrip(":").strip()
    if not stripped or len(stripped) > 48:
        return False
    if re.search(r"@|https?://|www\.|\d", stripped):
        return False
    words = stripped.split()
    if not (1 <= len(words) <= 6):
        return False
    letters = [c for c in stripped if c.isalpha()]
    if not letters:
        return False
    upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
    if upper_ratio < 0.85:
        return False
    # An all-caps line ending with a period is probably content, not a heading.
    if stripped.endswith(".") and len(words) > 2:
        return False
    return not stripped.startswith(("•", "-", "–", "▸", "*"))


def _split_inline_heading(line: str) -> tuple[str, str, str] | None:
    """Detect 'PROFESSIONAL SUMMARY   content...' style lines."""
    stripped = line.strip()
    for alias in sorted(_ALIAS_TO_CANONICAL.keys(), key=len, reverse=True):
        m = re.match(rf"^({re.escape(alias)})\s*(?::|\s{{2,}}|\s*[–—|-]\s+)\s*(\S.*)$", stripped, re.IGNORECASE)
        if m and len(m.group(1)) >= 4:
            # Avoid matching a normal sentence that merely starts with a heading word.
            rest = m.group(2)
            if len(rest) >= 15:
                return _ALIAS_TO_CANONICAL[alias], m.group(1), rest
    return None


def segment_sections(text: str) -> dict[str, Any]:
    """Split resume text into a header preamble and canonical sections."""
    lines = normalize_newlines(text or "").split("\n")
    preamble: list[str] = []
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        inline = _split_inline_heading(stripped) if stripped else None
        known = _is_known_heading(stripped) if stripped else None
        if inline:
            canonical, heading, remainder = inline
            current = {"canonical": canonical, "heading": heading.strip(), "lines": [remainder.strip()]}
            sections.append(current)
            continue
        if known:
            canonical, heading = known
            current = {"canonical": canonical, "heading": heading.strip(":： ").strip(), "lines": []}
            sections.append(current)
            continue
        if current is None:
            preamble.append(line)
            continue
        # unknown all-caps headings inside the document body become additional sections
        if (
            stripped
            and "▸" not in stripped
            and not stripped.startswith(("•", "▪", "-", "–", "—", "*"))
            and _looks_like_unknown_heading(stripped)
            and len(sections) >= 1
            and _heading_key(stripped) not in _ALIAS_TO_CANONICAL
        ):
            current = {"canonical": "additional", "heading": stripped.strip(": "), "lines": []}
            sections.append(current)
            continue
        current["lines"].append(line)

    # Keep every recognised section separate (e.g. "Core Competencies" and
    # "Technical Skills" are both skills sections with different formatting);
    # additional sections are collected independently.
    normalized: list[dict[str, Any]] = []
    additional: list[dict[str, Any]] = []
    for sec in sections:
        canon = sec["canonical"]
        body = "\n".join(sec["lines"]).strip("\n")
        if canon == "additional":
            if body.strip():
                additional.append({"heading": sec["heading"], "text": body.strip(), "lines": sec["lines"]})
            continue
        normalized.append({"canonical": canon, "heading": sec["heading"], "lines": list(sec["lines"]), "raw": body})
    return {
        "preamble": "\n".join(preamble).strip("\n"),
        "sections": normalized,
        "additional": additional,
    }


# --------------------------------------------------------------------------- #
# Contact details
# --------------------------------------------------------------------------- #
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}(?!\w)")
_LINKEDIN_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[A-Za-z0-9\-_%/]+", re.IGNORECASE)
_URL_RE = re.compile(r"(?:https?://|www\.)[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+", re.IGNORECASE)

# Location recognition uses explicit region names so that credentials like
# "JORDAN AVERY, RN" or "Jane Doe, CPA" in a header are never mistaken for cities.
_US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA",
    "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}
_US_STATE_NAMES = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia",
    "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland",
    "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania",
    "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington",
    "West Virginia", "Wisconsin", "Wyoming", "District of Columbia",
}
_COUNTRY_NAMES = {
    "USA", "United States", "United States of America", "India", "Canada", "UK", "United Kingdom", "Australia", "Germany",
    "Ireland", "Singapore", "France", "Netherlands", "Spain", "Italy", "Brazil", "Mexico", "Japan", "China", "New Zealand",
    "Switzerland", "Sweden", "Poland", "Philippines", "Pakistan", "Nigeria", "Kenya", "UAE", "United Arab Emirates",
    "Saudi Arabia", "South Africa", "South Korea", "Taiwan", "Israel", "Denmark", "Norway", "Finland", "Belgium", "Austria",
    "Portugal", "Czech Republic", "Romania", "Argentina", "Chile", "Colombia", "Malaysia", "Indonesia", "Vietnam", "Turkey",
    "Egypt", "Ghana", "Ukraine", "Bangladesh", "Sri Lanka", "Nepal", "Remote",
}
_REGION_ALT = "|".join(re.escape(x) for x in sorted(_US_STATES | _US_STATE_NAMES | _COUNTRY_NAMES, key=len, reverse=True))
_LOCATION_HINT_RE = re.compile(rf"^[A-Z][A-Za-z .'-]+,\s*(?:{_REGION_ALT})$")
_NAME_WORD_RE = re.compile(r"^[A-Za-z][A-Za-z.'’\-]*$")


def _field(value: Any, evidence: str | None, status: str = "explicit", confidence: float = 0.95) -> dict[str, Any]:
    return {"value": value, "evidence": evidence, "verification_status": status if value else "missing", "confidence": confidence if value else 0.0}


def _extract_contact(preamble: str, full_text: str) -> dict[str, Any]:
    header_lines = [ln.strip() for ln in normalize_newlines(preamble).split("\n") if ln.strip()]
    header_text = "\n".join(header_lines)

    email_match = _EMAIL_RE.search(header_text) or _EMAIL_RE.search(full_text)
    linkedin_match = _LINKEDIN_RE.search(header_text) or _LINKEDIN_RE.search(full_text)

    phone_value = None
    phone_evidence = None
    for source in (header_text, full_text):
        for m in _PHONE_RE.finditer(source):
            candidate = m.group(0).strip()
            digits = re.sub(r"\D", "", candidate)
            if not (8 <= len(digits) <= 15):
                continue
            # avoid date ranges and year-only tokens
            if re.fullmatch(r"(?:19|20)\d{2}(?:[\s.-](?:19|20)\d{2})?", candidate):
                continue
            if re.search(r"[–—]", candidate):
                continue
            # require at least two separator groups (phone-like formatting) to avoid random numbers
            if len(re.findall(r"[.\-()\s]", candidate)) < 2:
                continue
            phone_value, phone_evidence = re.sub(r"\s+", " ", candidate), candidate
            break
        if phone_value:
            break

    name_value = None
    name_evidence = None
    scan_lines = header_lines[:8]
    for line in scan_lines:
        if _EMAIL_RE.search(line) or _PHONE_RE.search(line) or _LINKEDIN_RE.search(line) or _URL_RE.search(line):
            continue
        candidate = line
        # "Jane Doe | Registered Nurse" or "Jane Doe, RN"
        for sep in ("|", " – ", " — ", " - "):
            if sep in candidate:
                candidate = candidate.split(sep)[0].strip()
                break
        if "," in candidate and len(candidate.split(",")) == 2 and len(candidate.split(",")[1].split()) <= 2:
            # "Doe, Jane" or "Jane Doe, RN" – keep prefix if it has >= 2 words
            prefix = candidate.split(",")[0].strip()
            if len(prefix.split()) >= 2:
                candidate = prefix
        words = candidate.split()
        if 1 <= len(words) <= 5 and all(_NAME_WORD_RE.match(w) for w in words) and not re.search(r"\d", candidate):
            if _is_known_heading(candidate):
                continue
            if all(w.isupper() for w in words if len(w) > 1) or candidate.istitle() or len(words) >= 2:
                name_value, name_evidence = candidate, line
                break

    websites: list[str] = []
    for m in _URL_RE.finditer(header_text):
        url = m.group(0).rstrip(".,;)?")
        if "linkedin.com" in url.lower():
            continue
        if url not in websites:
            websites.append(url)

    if linkedin_match:
        li = linkedin_match.group(0).rstrip(".,;)/").rstrip("/")
        if not re.match(r"^https?://", li, re.I):
            li = "https://" + (li[4:] if li.lower().startswith("www.") else "www." + li)
        linkedin = _field(li, linkedin_match.group(0))
    else:
        linkedin = _field(None, None)

    # Location: explicit "Location: ..." label or a "City, ST" segment in the header lines
    loc_match = re.search(r"^Location\s*[:\-]\s*(.+)$", header_text, re.MULTILINE | re.IGNORECASE)
    location = _field(loc_match.group(1).strip(), loc_match.group(0).strip(), confidence=0.85) if loc_match else _field(None, None)
    if not location["value"]:
        for line in header_lines[:8]:
            for part in re.split(r"\s*[|•·]\s*", line):
                candidate = part.strip().strip("()")
                if _LOCATION_HINT_RE.match(candidate) or candidate.lower() in ("remote", "hybrid"):
                    location = _field(candidate, line.strip(), confidence=0.8)
                    break
            if location["value"]:
                break

    first_nonempty = [ln for ln in normalize_newlines(full_text).split("\n") if ln.strip()]
    return {
        "name": _field(name_value, name_evidence, confidence=0.8),
        "email": _field(email_match.group(0) if email_match else None, email_match.group(0) if email_match else None),
        "phone": _field(phone_value, phone_evidence, confidence=0.9),
        "linkedin": linkedin,
        "location": location,
        "websites": websites,
        "raw_header": "\n".join(header_lines[:10]),
        "first_lines": first_nonempty[:5],
    }


# --------------------------------------------------------------------------- #
# Skills
# --------------------------------------------------------------------------- #
_TOOL_CATEGORY_RE = re.compile(
    r"tool|software|platform|technolog|programming|protocol|language|framework|equipment|device|apparatus|library|system|suite|erp|crm",
    re.IGNORECASE,
)
_BULLET_PREFIX_RE = re.compile(r"^[•▪▸▹◦‣∙·*\-–—]\s+(.*)$")
_GENERIC_SKILL_HEADINGS = {
    "skills", "technical skills", "core competencies", "competencies", "key skills", "skills & tools",
    "skills and tools", "professional skills", "areas of expertise", "expertise", "technical expertise",
    "skills summary", "skills & competencies", "core skills",
}


def _clean_skill_item(raw: str) -> str:
    item = raw.strip()
    item = re.sub(r"^[•▪▸▹◦‣∙·*\-–—]\s*", "", item)
    item = re.sub(r"^(?:and|&)\s+", "", item, flags=re.IGNORECASE)
    item = item.strip(" ,;.\u2022")
    return re.sub(r"\s+", " ", item)


def _split_top_level(text: str) -> list[str]:
    """Split on commas/semicolons/pipes that are not inside parentheses."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch in ",;|" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _split_skill_items(text: str) -> list[str]:
    parts = _split_top_level(text)
    if len(parts) == 1 and " and " in text and len(text) > 40:
        parts = re.split(r"\s+and\s+", text)
    return [p for p in (_clean_skill_item(p) for p in parts) if p]


def _tokenize_skill_lines(lines: list[str]) -> list[tuple[str | None, str, str]]:
    """Return (category_hint, item_text, excerpt_line) tuples from skill lines."""
    results: list[tuple[str | None, str, str]] = []
    text = "\n".join(lines)

    # Bullet-glyph style lists (e.g., "▸ Python  ▸ SQL  ▸ ..." possibly wrapped over lines)
    if re.search(r"[▸▪◦‣]", text):
        buffer = ""
        chunks: list[str] = []
        for raw in lines:
            if not raw.strip():
                continue
            if re.search(r"[▸▪◦‣]", raw):
                parts = re.split(r"[▸▪◦‣]", raw)
                before = parts[0].strip()
                if before:
                    buffer = (buffer + " " + before).strip() if buffer else before
                if buffer:
                    chunks.append(buffer)
                buffer = ""
                for part in parts[1:]:
                    part = part.strip()
                    if part:
                        if buffer:
                            chunks.append(buffer)
                        buffer = part
            else:
                buffer = (buffer + " " + raw.strip()).strip() if buffer else raw.strip()
        if buffer:
            chunks.append(buffer)
        for chunk in chunks:
            cleaned = _clean_skill_item(chunk)
            if cleaned and len(cleaned) <= 90:
                results.append(("Core Competencies", cleaned, cleaned))
        return results

    # Re-join wrapped lines before interpreting category labels and items.
    logical: list[dict[str, Any]] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        merged = False
        if logical and not _BULLET_PREFIX_RE.match(line):
            prev = logical[-1]["text"].rstrip()
            prev_ends_open = bool(re.search(r"(?:[,;&/–—-]|\b(?:and|or|of|for|with))$", prev, re.IGNORECASE))
            last_seg = prev.split(",")[-1].strip() if "," in prev else prev
            # a wrapped line that ends mid-phrase like "... Sensor/Signal" is joined exactly once
            seg_incomplete = (
                "," in prev
                and not prev.endswith((",", ";"))
                and not logical[-1]["seg_fixed"]
                and bool(re.search(r"/[A-Za-z][A-Za-z ()+-]*$", last_seg))
            )
            cur_continues = bool(re.match(r"^(?:&|and\b|or\b|\)|/)", line, re.IGNORECASE))
            if (prev_ends_open or seg_incomplete or cur_continues) and not _BULLET_PREFIX_RE.match(prev):
                logical[-1]["text"] = prev + " " + line
                if seg_incomplete:
                    logical[-1]["seg_fixed"] = True
                merged = True
        if not merged:
            logical.append({"text": line, "seg_fixed": False})
    logical_lines = [entry["text"] for entry in logical]

    category_re = re.compile(r"^(?P<cat>[^,:;]{2,48}?)(?::\s+|\s{2,})(?P<items>\S.*)$")
    items_line_re = re.compile(r"^(?P<prefix>[A-Z][A-Za-z&/\- ]{1,40}?)\s+(?P<last>[A-Z]{2,5}(?:-[A-Z0-9]+)?|\d+[A-Za-z]?)$")
    last_category: str | None = None
    cat_buffer: list[str] = []

    def emit_items(cat: str | None, items_text: str, excerpt: str) -> None:
        for idx, item in enumerate(_split_skill_items(items_text)):
            if 1 <= len(item) <= 90:
                results.append((cat, item, excerpt[:300] if idx == 0 else item))

    for stripped in logical_lines:
        bullet = _BULLET_PREFIX_RE.match(stripped)
        if bullet:
            body = _BULLET_PREFIX_RE.sub(r"\1", stripped)
            emit_items(last_category, body, stripped)
            continue
        has_separators = bool(re.search(r"[,;]", stripped))
        inline_cat = category_re.match(stripped)
        if inline_cat:
            cat = inline_cat.group("cat").strip(" -–—")
            items_text = inline_cat.group("items").strip()
            cat_words = cat.split()
            if items_text and 1 <= len(cat_words) <= 7 and len(cat) <= 46 and not re.search(r"[,;.]", cat):
                category = " ".join(cat_buffer + [cat]) if cat_buffer else cat
                cat_buffer = []
                last_category = category
                emit_items(category, items_text, stripped)
                continue
        is_short_label = (
            not has_separators
            and len(stripped) <= 64
            and len(stripped.split()) <= 8
            and not re.search(r"[.!?]$", stripped)
            and not re.search(r"\d{4}", stripped)
        )
        if is_short_label:
            cat_buffer.append(stripped)
            continue

        if has_separators:
            category_for_line = last_category
            items_text = stripped
            if not cat_buffer:
                # single-space merge like "Communication Protocols CAN, CAN-FD, ..."
                first, sep, rest = stripped.partition(",")
                m = items_line_re.match(first.strip())
                if m and sep and rest.strip():
                    prefix_words = m.group("prefix").split()
                    if 1 <= len(prefix_words) <= 4:
                        category_for_line = m.group("prefix").strip()
                        last_category = category_for_line
                        items_text = f"{m.group('last')}, {rest}"
            if cat_buffer:
                category_for_line = " ".join(cat_buffer)
                last_category = category_for_line
                cat_buffer = []
            emit_items(category_for_line, items_text, stripped)
            continue

        # Long single line without commas: a single item, unless it is obviously a sentence
        if cat_buffer:
            # pending labels followed by something that is not an items line: treat buffered labels as items
            for buffered in cat_buffer:
                results.append((last_category, _clean_skill_item(buffered), buffered))
            cat_buffer = []
        cleaned = _clean_skill_item(stripped)
        if 1 <= len(cleaned) <= 90:
            results.append((last_category, cleaned, stripped[:300]))

    # Trailing short lines with no following items list are plain items (e.g. one skill per line)
    for buffered in cat_buffer:
        cleaned = _clean_skill_item(buffered)
        if 1 <= len(cleaned) <= 90:
            results.append((last_category, cleaned, buffered[:300]))
    return results


def extract_skills_sections(sections: list[dict[str, Any]], full_text: str) -> tuple[list[dict], list[dict], list[str]]:
    """Extract listed skills/tools plus evidence-tagged inferred skills."""
    skills: list[dict] = []
    tools: list[dict] = []
    seen_names: set[str] = set()

    for sec in sections:
        if sec["canonical"] != "skills":
            continue
        heading = sec["heading"]
        for cat, item, excerpt in _tokenize_skill_lines(sec["lines"]):
            if len(item) < 1 or len(item) > 90:
                continue
            if re.fullmatch(r"(?:19|20)\d{2}(?:\s*[-–]\s*(?:19|20)?\d{2,4})?", item):
                continue
            canonical = resolve_skill(item)
            key = item.lower()
            if key in seen_names:
                continue
            seen_names.add(key)
            category = cat or (heading if heading.lower() not in _GENERIC_SKILL_HEADINGS else None)
            if canonical:
                category = category or FAMILY_LABELS.get(SKILLS[canonical].family, "Skills")
                if category.lower() in _GENERIC_SKILL_HEADINGS or category == "Core Competencies":
                    category = FAMILY_LABELS.get(SKILLS[canonical].family, category)
                is_tool = is_tool_skill(canonical)
            else:
                category = category or "Skills"
                is_tool = bool(_TOOL_CATEGORY_RE.search(category))
            record = {
                "name": item,
                "canonical": canonical,
                "category": category,
                "family": SKILLS[canonical].family if canonical else None,
                "kind": ("tool" if is_tool else "skill"),
                "source_section": heading,
                "source_excerpt": excerpt,
                "verification_status": "explicit",
                "confidence": 0.95 if canonical else 0.9,
                "origin": "listed",
            }
            (tools if is_tool else skills).append(record)

    # Inferred skills: found in summary / experience / projects evidence but not listed explicitly.
    listed_canonical = {s["canonical"] for s in skills + tools if s.get("canonical")}
    inferred: list[dict] = []
    for match in find_skills(full_text):
        name = match["name"]
        if name in listed_canonical:
            continue
        sdef = SKILLS[name]
        is_tool = sdef.kind in ("tool", "technology")
        record = {
            "name": name,
            "canonical": name,
            "category": family_label(sdef.family),
            "family": sdef.family,
            "kind": "tool" if is_tool else "skill",
            "source_section": "Inferred from resume text",
            "source_excerpt": match["excerpt"],
            "verification_status": "inferred",
            "confidence": 0.65,
            "origin": "inferred_from_experience",
            "matched_text": match["matched"],
        }
        inferred.append(record)
        if is_tool:
            tools.append(record)
        else:
            skills.append(record)
    return skills, tools, sorted(listed_canonical)


# --------------------------------------------------------------------------- #
# Experience
# --------------------------------------------------------------------------- #
_BULLET_MARKER_RE = re.compile(r"^(?:[•▪▸▹◦‣∙·]|[-–—*](?=\s))\s*(.*)$")
_COMPANY_SUFFIX_RE = re.compile(
    r"\b(?:inc\.?|llc|l\.l\.c\.?|corp\.?|corporation|company|co\.|technologies|technology|solutions|group|ltd\.?|limited|plc|"
    r"university|college|hospital|health|healthcare|clinic|bank|financial|insurance|school|district|academy|institute|"
    r"services|systems|partners|consulting|consultants|agency|foundation|motors|manufacturing|industries|labs?|studio|media|retail|airlines|aerospace|energy|pharma(?:ceuticals?)?|labs?)\b",
    re.IGNORECASE,
)
_TITLE_WORDS_RE = re.compile(
    r"\b(?:engineer|manager|analyst|developer|programmer|architect|administrator|specialist|coordinator|director|"
    r"consultant|associate|representative|technician|supervisor|officer|assistant|designer|scientist|accountant|auditor|"
    r"recruiter|nurse|practitioner|teacher|instructor|professor|tutor|counselor|librarian|principal|therapist|pharmacist|"
    r"physician|surgeon|technologist|writer|editor|marketer|strategist|planner|buyer|controller|treasurer|paralegal|"
    r"attorney|agent|clerk|operator|electrician|mechanic|technician|lead|head|chief|vp|vice president|president|owner|"
    r"founder|partner|intern|trainee|apprentice|associate|expert|advisor|adviser|coach|trainer|instructor|evaluator|"
    r"tester|validator|qa|sre|devops)\b",
    re.IGNORECASE,
)
_LOCATION_LIKE_RE = re.compile(
    rf"^(?:remote|hybrid|on[\s-]?site|[A-Za-z .'-]+,\s*(?:{_REGION_ALT})|"
    rf"[A-Za-z .'-]+,\s*(?:{_REGION_ALT}),\s*(?:{_REGION_ALT}))$",
    re.IGNORECASE,
)
_CONTEXT_PREFIX_RE = re.compile(r"^(?:project|client|engagement|customer|account|program)\s*:\s*(.+)$", re.IGNORECASE)
_SEPARATOR_RE = re.compile(r"\s+(?:–|—|-|\|)\s+")


def _strip_dates(text: str) -> str:
    info = parse_date_range(text)
    if not info:
        return text
    remainder = text.replace(info["span"], " ")
    remainder = re.sub(r"[\(\[]\s*[\s,;|–—-]*\s*[\)\]]", " ", remainder)
    remainder = re.sub(r"\s+", " ", remainder)
    return remainder.strip(" ,;|–—-")


def _looks_like_location(text: str) -> bool:
    return bool(_LOCATION_LIKE_RE.match((text or "").strip().rstrip(".")))


def _looks_like_company(text: str) -> bool:
    return bool(_COMPANY_SUFFIX_RE.search(text or ""))


def _looks_like_title(text: str) -> bool:
    return bool(_TITLE_WORDS_RE.search(text or ""))


def _looks_like_title_only(text: str) -> bool:
    """Title-like text with no company suffix (e.g. 'Senior Marketing Manager')."""
    return _looks_like_title(text) and not _looks_like_company(text)


def _split_company_location(text: str) -> tuple[str, str | None]:
    text = re.sub(r"\s+", " ", text).strip(" ,;|–—-")
    if not text:
        return "", None
    parts = _SEPARATOR_RE.split(text)
    if len(parts) >= 2:
        for idx in range(1, len(parts)):
            candidate = parts[idx].strip(" ,;|–—-")
            if _looks_like_location(candidate):
                # keep segments separated so callers can still tell title from employer
                head = " | ".join(parts[:idx]).strip(" ,;|–—-")
                return head, candidate
        return parts[0].strip(), " ".join(parts[1:]).strip(" ,;|–—-") or None
    # "Company, City, ST" without dash separator
    m = re.match(r"^(?P<company>.+?),\s*(?P<loc>[A-Za-z .'-]+,\s*(?:[A-Z]{2}|[A-Z][a-z]+))$", text)
    if m and _looks_like_company(m.group("company")):
        return m.group("company").strip(), m.group("loc").strip()
    return text, None


def _clean_person_role_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).strip(" ,;|–—-")


def _tokenize_experience_lines(lines: list[str]) -> list[dict[str, Any]]:
    tokens: list[dict[str, Any]] = []
    pending_bullet = False
    current_bullet: dict[str, Any] | None = None

    def flush_bullet() -> None:
        nonlocal current_bullet
        if current_bullet is not None:
            text = re.sub(r"\s+", " ", current_bullet["text"]).strip()
            if text:
                current_bullet["text"] = text
                tokens.append(current_bullet)
            current_bullet = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        m = _BULLET_MARKER_RE.match(line)
        if m:
            flush_bullet()
            pending_bullet = False
            body = m.group(1).strip()
            if body:
                current_bullet = {"kind": "bullet", "text": body, "raw": line}
            else:
                pending_bullet = True
            continue
        if pending_bullet:
            current_bullet = {"kind": "bullet", "text": line, "raw": line}
            pending_bullet = False
            continue
        if current_bullet is not None:
            prev_text = current_bullet["text"].rstrip()
            # continuation when previous line is clearly incomplete or this line starts lower-case
            prev_incomplete = not re.search(r"[.!?:;]$", prev_text)
            starts_lower = bool(re.match(r"^[a-z(,;/]", line))
            looks_like_header = bool(parse_date_range(line)) or bool(_CONTEXT_PREFIX_RE.match(line))
            if (starts_lower or prev_incomplete) and not looks_like_header and not _looks_like_location(line):
                current_bullet["text"] += " " + line
                continue
            flush_bullet()
        tokens.append({"kind": "text", "text": line, "raw": line})
    flush_bullet()
    return tokens


def _new_role() -> dict[str, Any]:
    return {
        "employer": None,
        "location": None,
        "title": None,
        "start_date": None,
        "end_date": None,
        "is_current": False,
        "start_year": None,
        "start_month": None,
        "end_year": None,
        "end_month": None,
        "assignments": [],
        "bullets": [],
        "notes": [],
        "context": None,
        "source_excerpt": "",
        "verification_status": "explicit",
        "confidence": 0.5,
        "_content_started": False,
        "_date_evidence": [],
        "_header_evidence": [],
        "_active_assignment": None,
    }


def _apply_dates(role: dict[str, Any], date_info: dict[str, Any], evidence: str) -> None:
    if role["start_date"] is None and date_info.get("start_date"):
        role["start_date"] = date_info["start_date"]
        role["end_date"] = date_info["end_date"]
        role["is_current"] = bool(date_info.get("is_current"))
        role["start_year"] = date_info.get("start_year")
        role["start_month"] = date_info.get("start_month")
        role["end_year"] = date_info.get("end_year")
        role["end_month"] = date_info.get("end_month")
        role["_date_evidence"].append(evidence)


def _fill_role_header_from_lines(role: dict[str, Any], header_lines: list[str]) -> None:
    """Assign header lines (company/location/title/context) to a role awaiting them."""
    candidates: list[str] = []
    for line in header_lines:
        text = line.strip()
        if not text:
            continue
        date_info = parse_date_range(text)
        if date_info:
            _apply_dates(role, date_info, text)
            text = _strip_dates(text)
        ctx = _CONTEXT_PREFIX_RE.match(text)
        if ctx:
            if role["context"] is None:
                role["context"] = ctx.group(1).strip()
            else:
                role["notes"].append(ctx.group(0))
            role["_header_evidence"].append(line.strip())
            continue
        if text:
            candidates.append(text)
            role["_header_evidence"].append(line.strip())

    for text in candidates:
        if role["employer"] is None:
            employer, location = _split_company_location(text)
            if location and len(employer) >= 2:
                # handle combined "Title | Employer | Location" orderings
                subparts = [p.strip() for p in _SEPARATOR_RE.split(employer) if p.strip()]
                if len(subparts) >= 2:
                    company_part = next((p for p in subparts if _looks_like_company(p) and not _looks_like_title_only(p)), None)
                    if company_part is None:
                        company_part = next((p for p in subparts if _looks_like_company(p)), None)
                    title_part = next((p for p in subparts if p != company_part and _looks_like_title(p)), None)
                    if company_part and title_part:
                        role["employer"] = _clean_person_role_text(company_part)
                        role["location"] = location
                        if role["title"] is None:
                            role["title"] = _clean_person_role_text(title_part)
                        continue
                role["employer"] = employer
                role["location"] = location
            elif _looks_like_company(text) and not (_looks_like_title(text) and role["title"] is None and len(candidates) > 1 and text is candidates[-1]):
                role["employer"] = employer
            elif role["title"] is None and _looks_like_title(text):
                role["title"] = _clean_person_role_text(text)
            elif len(candidates) == 1 and role["title"] is None:
                # single header line with no company markers: treat as title if it reads like one,
                # otherwise as employer name
                if _looks_like_title(text):
                    role["title"] = _clean_person_role_text(text)
                else:
                    role["employer"] = _clean_person_role_text(text)
            else:
                role["employer"] = _clean_person_role_text(text)
        elif role["location"] is None and _looks_like_location(text):
            role["location"] = text.strip()
        elif role["title"] is None:
            if _looks_like_title(text) or len(text) <= 80:
                role["title"] = _clean_person_role_text(text)
            else:
                role["notes"].append(text)
        else:
            role["notes"].append(text)


def extract_experience(section_lines: list[str]) -> list[dict[str, Any]]:
    tokens = _tokenize_experience_lines(section_lines)
    roles: list[dict[str, Any]] = []
    header_buffer: list[str] = []
    current: dict[str, Any] | None = None

    def finalize_header_buffer_into_new_role(anchor_text: str | None, date_info: dict | None) -> dict[str, Any]:
        nonlocal header_buffer
        role = _new_role()
        lines_for_header = list(header_buffer)
        header_buffer = []
        if anchor_text and anchor_text.strip():
            role["_header_evidence"].append(anchor_text.strip())
            lines_for_header.append(anchor_text.strip())
        if date_info:
            _apply_dates(role, date_info, anchor_text or "")
        _fill_role_header_from_lines(role, lines_for_header)
        roles.append(role)
        return role

    for token in tokens:
        if token["kind"] == "text":
            text = token["text"].strip()
            date_info = parse_date_range(text)
            if date_info:
                remainder = _strip_dates(text)
                remainder = _clean_person_role_text(remainder)
                is_anchor = False
                if current is None:
                    is_anchor = True
                elif header_buffer:
                    is_anchor = True
                else:
                    # date-bearing line directly after bullets without a company/title header line:
                    # new role only if it carries a location or a company suffix; else it is an assignment
                    rem_parts = [p.strip() for p in _SEPARATOR_RE.split(remainder) if p.strip()]
                    tail = ",".join(remainder.split(",")[-2:]).strip() if remainder.count(",") >= 1 else ""
                    has_location = bool(tail and _looks_like_location(tail)) or any(_looks_like_location(p) for p in rem_parts)
                    has_company = _looks_like_company(remainder)
                    if remainder and (has_company or has_location):
                        is_anchor = True
                if is_anchor:
                    # If the anchor line holds company/title text along with the date, parse it as a header line.
                    new_role = finalize_header_buffer_into_new_role(text, date_info)
                    if remainder:
                        _fill_role_header_from_lines(new_role, [remainder])
                    current = new_role
                else:
                    # assignment / sub-role under the current role
                    label = remainder or f"Role period {date_info['start_date']} – {date_info['end_date']}"
                    assignment = {
                        "label": label,
                        "start_date": date_info.get("start_date"),
                        "end_date": date_info.get("end_date"),
                        "is_current": bool(date_info.get("is_current")),
                    }
                    current["assignments"].append(assignment)
                    current["_active_assignment"] = label
                    current["_date_evidence"].append(text)
                    if current["_active_assignment"] and not current["_content_started"]:
                        current["_content_started"] = True
                continue
            # non-date text line
            if current is None or current["_content_started"]:
                header_buffer.append(text)
            else:
                _fill_role_header_from_lines(current, [text])
                if current["employer"] and current["title"]:
                    # subsequent header-style lines (e.g., Project:) are handled as context/notes
                    pass
            continue

        # bullet token
        bullet_text = clean_text(token["text"])
        if not bullet_text:
            continue
        if current is None:
            if header_buffer:
                placeholder = finalize_header_buffer_into_new_role(None, None)
                placeholder["verification_status"] = "needs_confirmation"
                placeholder["confidence"] = 0.45
                placeholder["notes"].append("Dates for this role were not detected; confirm the dates manually.")
                current = placeholder
            else:
                role = _new_role()
                role["employer"] = "Unspecified employer"
                role["verification_status"] = "needs_confirmation"
                role["confidence"] = 0.35
                role["notes"].append("No employer or dates were detected for these bullets; confirm manually.")
                roles.append(role)
                current = role
        else:
            # bullets right after an anchor whose header is still empty (e.g., date-only anchor)
            if current["employer"] is None and current["title"] is None and not current["_content_started"]:
                current["verification_status"] = "needs_confirmation"
                current["confidence"] = 0.5
        metrics = extract_metrics(bullet_text)
        current["bullets"].append({
            "text": bullet_text,
            "source_excerpt": token.get("raw", bullet_text)[:400],
            "assignment": current["_active_assignment"],
            "has_metric": bool(metrics),
            "metric_texts": metrics,
        })
        current["_content_started"] = True

    # Trailing header lines without a date anchor
    if header_buffer:
        if current is not None and not current["_content_started"]:
            _fill_role_header_from_lines(current, header_buffer)
            header_buffer = []
        elif current is None:
            role = finalize_header_buffer_into_new_role(None, None)
            role["verification_status"] = "needs_confirmation"
            role["notes"].append("Dates were not detected for this role; confirm manually.")
        # else: stray lines after the last role's bullets – ignore but keep as a note on the last role
        else:
            for line in header_buffer:
                if len(line) > 2:
                    current["notes"].append(line)
            header_buffer = []

    cleaned_roles: list[dict[str, Any]] = []
    for role in roles:
        if not role["bullets"] and role["employer"] is None and role["title"] is None and not role["assignments"]:
            continue
        complete = bool(role["employer"] and role["title"] and role["start_date"])
        if complete:
            role["confidence"] = max(role.get("confidence", 0.5), 0.9)
            role["verification_status"] = "explicit"
        elif role["verification_status"] != "needs_confirmation":
            if (role["employer"] or role["title"]) and role["start_date"]:
                role["verification_status"] = "explicit"
                role["confidence"] = 0.8
            else:
                role["verification_status"] = "needs_confirmation"
                role["confidence"] = 0.5
        role["source_excerpt"] = " | ".join(role["_header_evidence"])[:500] or (
            f"{role['title'] or ''} {role['employer'] or ''}".strip()[:500]
        )
        for key in ("_content_started", "_date_evidence", "_header_evidence", "_active_assignment"):
            role.pop(key, None)
        cleaned_roles.append(role)
    return cleaned_roles


# --------------------------------------------------------------------------- #
# Education, certifications, projects, summary
# --------------------------------------------------------------------------- #
_DEGREE_RE = re.compile(
    r"\b(?:bachelor(?:'?s)?|master(?:'?s)?|associate(?:'?s)?|doctor(?:ate)?|doctoral|ph\.?d|m\.?b\.?a|m\.?d\.?|j\.?d\.?|"
    r"b\.?\s?[as]\.?|m\.?s\.?|m\.?a\.?|b\.?a\.?|b\.?tech|m\.?tech|b\.?e\.?|m\.?e\.?|b\.?sc|m\.?sc|b\.?com|m\.?com|"
    r"b\.?c\.?a|m\.?c\.?a|diploma|associate degree|high school diploma|ged|d\.?d\.?s|d\.?v\.?m|pharm\.?d|d\.?n\.?p|"
    r"b\.?s\.?n|m\.?s\.?n|certificate in|licentiate|m\.?ed\.?|ed\.?d\.?|m\.?eng|b\.?eng|m\.?ph\.?|m\.?p\.?h\.?|"
    r"m\.?sw|b\.?sw|m\.?pa|m\.?pp|m\.?phil|ll\.?m|psyd|d\.?p\.?t\.?|m\.?fin|b\.?f\.?a|b\.?b\.?a|d\.?b\.?a)\b",
    re.IGNORECASE,
)
_CERT_ISSUER_RE = re.compile(
    r"(?:association|society|institute|board|department|council|foundation|commission|federation|academy|college|university|"
    r"school|inc\.?|llc|corp\.?|company|group|center|centre|office|agency|ministry|authority|alliance|chamber|guild|"
    r"american|national|international|state|texas|california|illinois|colorado|new york|washington|org)",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
_SCHOOL_RE = re.compile(
    r"\b(?:university|college|institute|school|academy|polytechnic|seminary|conservatory|universidad|universit[äa]t|iit|nit)\b",
    re.IGNORECASE,
)


def extract_education(section_lines: list[str]) -> list[dict[str, Any]]:
    lines = [ln.strip() for ln in section_lines if ln.strip()]
    if not lines:
        return []
    # group lines into entries
    groups: list[list[str]] = []
    for line in lines:
        is_degree_line = bool(_DEGREE_RE.search(line)) and len(line) > 12
        if not groups:
            groups.append([line])
            continue
        cur = groups[-1]
        cur_has_degree = any(bool(_DEGREE_RE.search(x)) and len(x) > 12 for x in cur)
        cur_has_year = any(bool(_YEAR_RE.search(x)) for x in cur)
        if is_degree_line and (cur_has_degree or len(cur) >= 2):
            groups.append([line])
        elif _SCHOOL_RE.search(line) and not is_degree_line and cur_has_degree and cur_has_year:
            groups.append([line])
        else:
            cur.append(line)

    entries: list[dict[str, Any]] = []
    for group in groups:
        original_excerpt = " | ".join(group)[:400]
        # year
        year = None
        remaining_lines: list[str] = []
        for line in group:
            years = _YEAR_RE.findall(line)
            if years and len(line) <= 60:
                m = re.search(r"\b(?:19|20)\d{2}\b", line)
                leftover = line.replace(m.group(0), "").strip(" ,;|()-–—")
                if m and (len(leftover) == 0 or re.fullmatch(r"(?:expected|graduated|graduation)?\s*[:\-]?\s*", leftover, re.I)):
                    year = m.group(0)
                    continue
            remaining_lines.append(line)
        joined = " | ".join(remaining_lines)
        # explicit year in parentheses or trailing
        ym = re.search(r"\b(?:19|20)\d{2}\b", joined)
        if ym and year is None:
            year = ym.group(0)
        degree = None
        institution = None
        location = None
        segments = [s.strip() for s in re.split(r"\s+(?:–|—|-|\|)\s+|\s+at\s+", joined) if s.strip()]
        degree_idx = next((i for i, s in enumerate(segments) if _DEGREE_RE.search(s)), None)
        school_idx = next((i for i, s in enumerate(segments) if _SCHOOL_RE.search(s)), None)
        if degree_idx is not None:
            degree = _clean_person_role_text(segments[degree_idx])
            degree = re.sub(r"[,(]\s*(?:expected\s*)?(?:19|20)\d{2}\s*\)?", "", degree).strip(" ,;")
        if school_idx is not None and school_idx != degree_idx:
            inst_text = _clean_person_role_text(segments[school_idx])
            # split "Institution, City, ST"
            parts = [p.strip() for p in inst_text.split(",") if p.strip()]
            if len(parts) >= 3:
                institution, location = parts[0], ", ".join(parts[1:])
            elif len(parts) == 2 and _looks_like_location(parts[1]):
                institution, location = parts[0], parts[1]
            elif len(parts) == 2 and re.fullmatch(r"[A-Z]{2}", parts[1]):
                institution, location = parts[0], parts[1]
            else:
                institution = inst_text
        elif degree is not None:
            others = [s for i, s in enumerate(segments) if i != degree_idx]
            if others:
                inst_text = _clean_person_role_text(others[0])
                parts = [p.strip() for p in inst_text.split(",") if p.strip()]
                if len(parts) >= 3:
                    institution, location = parts[0], ", ".join(parts[1:])
                elif len(parts) == 2 and (_looks_like_location(parts[1]) or re.fullmatch(r"[A-Z]{2}", parts[1])):
                    institution, location = parts[0], parts[1]
                else:
                    institution = inst_text
        if degree is None and institution is None:
            text = _clean_person_role_text(joined)
            if _SCHOOL_RE.search(text):
                institution = text
            elif _looks_like_company(text):
                institution = text
            else:
                degree = text
        if year is None and degree:
            ym2 = _YEAR_RE.search(degree)
            if ym2:
                year = ym2.group(0)
        confidence = 0.9 if (degree and institution) else (0.7 if (degree or institution) else 0.4)
        entries.append({
            "degree": degree,
            "institution": institution,
            "location": location,
            "year": year,
            "source_section": "Education",
            "source_excerpt": original_excerpt,
            "verification_status": "explicit" if (degree and institution) else "needs_confirmation",
            "confidence": confidence,
        })
    return entries


def extract_certifications(section_lines: list[str]) -> list[dict[str, Any]]:
    raw_lines = [ln.strip() for ln in section_lines if ln.strip()]
    # merge wrapped lines: a line continuing a previous one if previous ends with comma or line has no bullet/date and previous doesn't end with punctuation
    logical: list[str] = []
    for line in raw_lines:
        if _BULLET_MARKER_RE.match(line) or not logical:
            logical.append(line)
        elif logical[-1].rstrip().endswith((",", "and", "&", "/", "-", "–")) or re.match(r"^[a-z(]", line):
            logical[-1] = logical[-1].rstrip() + " " + line
        else:
            logical.append(line)
    entries: list[dict[str, Any]] = []
    for line in logical:
        body = re.sub(r"^[•▪▸▹◦‣∙·*\-–—]\s+", "", line).strip()
        if not body or len(body) < 3:
            continue
        if len(body) > 120 and ";" in body:
            items = [b.strip() for b in body.split(";") if b.strip()]
        else:
            items = [body]
        for item in items:
            if len(item) > 160:
                # very long paragraph-style line: split by sentences
                items2 = [s.strip() for s in re.split(r"(?<=[a-z0-9\)])\.\s+(?=[A-Z])", item) if s.strip()]
            else:
                items2 = [item]
            for it in items2:
                year_m = re.search(r"\b(?:19|20)\d{2}\b", it)
                year = year_m.group(0) if year_m else None
                name = it
                issuer = None
                separators = re.split(r"\s+[–—|]\s+|\s+-\s+|,\s+(?=(?:by|from)\s+)", it)
                cleaned_seps = [s.strip() for s in separators if s.strip()]
                if len(cleaned_seps) >= 2:
                    # Usually "Certification Name – Issuing Organization (Year)"
                    name = cleaned_seps[0]
                    issuer = re.sub(r"\b(?:19|20)\d{2}\b", "", cleaned_seps[1]).strip(" ,;()–—-")
                    if len(cleaned_seps) > 2 and not issuer:
                        issuer = cleaned_seps[1]
                    if re.search(r"^(?:issued|earned|obtained|completed)\b", name, re.I) and len(cleaned_seps[1]) > len(name):
                        name, issuer = cleaned_seps[1], None
                else:
                    name = it
                if not issuer and "," in name:
                    left, right = name.rsplit(",", 1)
                    right_clean = re.sub(r"\b(?:19|20)\d{2}\b", "", right).strip(" ,;()–—-")
                    if left.strip() and 2 <= len(right_clean) <= 60 and _CERT_ISSUER_RE.search(right_clean):
                        name, issuer = left.strip(), right_clean
                name = re.sub(r"\s*[\(,]\s*(?:19|20)\d{2}\s*\)?\s*$", "", name).strip(" ,;–—-•")
                name = re.sub(r"\s+", " ", name)
                if not name or len(name) > 140:
                    name = name[:140]
                issuer = issuer.strip(" ,;–—-") if issuer else None
                if issuer and len(issuer) > 80:
                    issuer = None
                entries.append({
                    "name": name,
                    "issuer": issuer or None,
                    "year": year,
                    "source_section": "Certifications",
                    "source_excerpt": line[:300],
                    "verification_status": "explicit",
                    "confidence": 0.85,
                })
    return entries


def extract_projects(section_lines: list[str]) -> list[dict[str, Any]]:
    tokens = _tokenize_experience_lines(section_lines)
    projects: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for token in tokens:
        if token["kind"] == "text":
            text = _clean_person_role_text(token["text"])
            if not text:
                continue
            parts = _SEPARATOR_RE.split(text, maxsplit=1)
            if len(parts) == 2 and len(parts[0]) <= 80:
                name, description = parts[0].strip(), parts[1].strip()
            elif ":" in text and len(text.split(":", 1)[0]) <= 60:
                name, description = text.split(":", 1)[0].strip(), text.split(":", 1)[1].strip()
            elif len(text) <= 70 and not re.search(r"[.!?]$", text):
                name, description = text, ""
            else:
                name, description = text[:70].rstrip() + "…", text
            current = {"name": name, "description": description, "bullets": [], "source_excerpt": text[:400], "verification_status": "explicit", "confidence": 0.85}
            projects.append(current)
        else:
            text = clean_text(token["text"])
            if not text:
                continue
            if current is None:
                current = {"name": text[:70], "description": text, "bullets": [], "source_excerpt": text[:400], "verification_status": "explicit", "confidence": 0.7}
                projects.append(current)
            else:
                metrics = extract_metrics(text)
                current["bullets"].append({"text": text, "source_excerpt": token.get("raw", text)[:400], "has_metric": bool(metrics), "metric_texts": metrics})
    # Fold bullet-only projects into descriptions? Keep structure as is.
    return projects


def _summary_from_lines(lines: list[str]) -> dict[str, Any] | None:
    text = " ".join(ln.strip() for ln in lines if ln.strip())
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    return {
        "text": text,
        "source_section": "Summary",
        "source_excerpt": text[:600],
        "verification_status": "explicit",
        "confidence": 0.95,
        "word_count": len(text.split()),
    }


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #
def extract_resume(text: str) -> dict[str, Any]:
    """Parse resume text into the canonical structured resume document."""
    text = normalize_newlines(text or "")
    segmented = segment_sections(text)
    sections = segmented["sections"]
    by_canonical: dict[str, list[dict[str, Any]]] = {}
    for sec in sections:
        by_canonical.setdefault(sec["canonical"], []).append(sec)

    contact = _extract_contact(segmented["preamble"], text)

    summary = None
    if "summary" in by_canonical:
        summary = _summary_from_lines([ln for sec in by_canonical["summary"] for ln in sec["lines"]])

    skills, tools, _listed = extract_skills_sections(sections, text)

    experience: list[dict[str, Any]] = []
    for sec in by_canonical.get("experience", []):
        experience.extend(extract_experience(sec["lines"]))

    education: list[dict[str, Any]] = []
    for sec in by_canonical.get("education", []):
        education.extend(extract_education(sec["lines"]))

    certifications: list[dict[str, Any]] = []
    for sec in by_canonical.get("certifications", []):
        certifications.extend(extract_certifications(sec["lines"]))

    projects: list[dict[str, Any]] = []
    for sec in by_canonical.get("projects", []):
        projects.extend(extract_projects(sec["lines"]))

    # accomplishments from quantified bullets and summary sentences
    accomplishments: list[dict[str, Any]] = []
    for r_idx, role in enumerate(experience):
        for b_idx, bullet in enumerate(role.get("bullets", [])):
            if bullet.get("has_metric"):
                accomplishments.append({
                    "text": bullet["text"],
                    "metric_texts": bullet.get("metric_texts", []),
                    "source_section": f"Experience — {role.get('employer') or role.get('title') or 'role'}",
                    "role_index": r_idx,
                    "bullet_index": b_idx,
                    "verification_status": "explicit",
                })
    if summary:
        for sentence in re.split(r"(?<=[.!?])\s+", summary["text"]):
            metrics = extract_metrics(sentence)
            if metrics:
                accomplishments.append({
                    "text": sentence.strip(),
                    "metric_texts": metrics,
                    "source_section": "Summary",
                    "role_index": None,
                    "bullet_index": None,
                    "verification_status": "explicit",
                })

    section_texts: dict[str, str] = {}
    for canon, secs in by_canonical.items():
        section_texts[canon] = "\n".join(s["raw"] for s in secs).strip()

    missing_sections: list[str] = []
    for canon in _HEADING_CANONICAL_ORDER:
        if canon == "summary" and not summary:
            missing_sections.append("summary")
        elif canon == "skills" and not (skills or tools):
            missing_sections.append("skills")
        elif canon == "experience" and not experience:
            missing_sections.append("experience")
        elif canon == "education" and not education:
            missing_sections.append("education")
        elif canon == "certifications" and not certifications:
            missing_sections.append("certifications")
        elif canon == "projects" and not projects:
            missing_sections.append("projects")

    bullet_count = sum(len(r.get("bullets", [])) for r in experience)
    quantified_count = sum(1 for r in experience for b in r.get("bullets", []) if b.get("has_metric"))
    total_years = total_experience_years(experience)

    return {
        "schema_version": 1,
        "source_text_chars": len(text),
        "contact": contact,
        "summary": summary,
        "skills": skills,
        "tools": tools,
        "experience": experience,
        "education": education,
        "certifications": certifications,
        "projects": projects,
        "additional_sections": segmented["additional"],
        "sections": [{"canonical": s["canonical"], "heading": s["heading"], "text": s["raw"]} for s in sections],
        "section_texts": section_texts,
        "missing_sections": missing_sections,
        "accomplishments": accomplishments,
        "stats": {
            "bullet_count": bullet_count,
            "quantified_bullet_count": quantified_count,
            "role_count": len(experience),
            "skill_count": len(skills),
            "tool_count": len(tools),
            "explicit_skill_count": sum(1 for s in skills + tools if s["verification_status"] == "explicit"),
            "inferred_skill_count": sum(1 for s in skills + tools if s["verification_status"] == "inferred"),
            "education_count": len(education),
            "certification_count": len(certifications),
            "project_count": len(projects),
            "total_experience_years": total_years,
            "accomplishment_count": len(accomplishments),
        },
        "extraction_notes": _extraction_notes(contact, summary, experience, skills, tools, education, missing_sections, segmented),
    }


def _extraction_notes(contact, summary, experience, skills, tools, education, missing_sections, segmented) -> list[str]:
    notes: list[str] = []
    if not segmented["sections"]:
        notes.append("No standard resume section headings were detected. Content may need manual confirmation.")
    for field in ("name", "email", "phone"):
        if contact.get(field, {}).get("verification_status") == "missing":
            notes.append(f"Contact field '{field}' was not detected.")
    for role in experience:
        if role.get("verification_status") == "needs_confirmation":
            notes.append(
                f"Role '{role.get('title') or role.get('employer') or 'unspecified'}' has incomplete details and needs confirmation."
            )
    if summary and len(summary.get("text", "")) > 1200:
        notes.append("The summary is unusually long and may be truncated by recruiters.")
    if not (skills or tools):
        notes.append("No skills were detected. Consider adding a skills section.")
    return notes
