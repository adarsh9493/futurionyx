"""Conversational experience discovery: question bank, adaptive selection and
proposal extraction.

Design rules:
* One meaningful question at a time.
* Questions adapt to previous answers and to gaps in the existing resume/evidence.
* Answers become *proposals* only; nothing enters the evidence bank without
  explicit user approval.
* Deterministic by default; when an external/local LLM is configured it may
  re-structure the user's own words, but statements are grounding-checked so
  numbers and claims the user did not make are never introduced.
"""
from __future__ import annotations

import re
from typing import Any

from ...core.utils import clean_text
from ..resume.taxonomy import extract_metrics, find_skills

# Coverage flags derived from the user's existing resume + evidence bank.
COVERAGE_LABELS = {
    "metrics": "Measurable results",
    "process": "Automation / process improvement",
    "collaboration": "Cross-functional / external collaboration",
    "compliance": "Compliance, quality or safety requirements",
    "leadership": "Leadership, mentoring or coordination",
    "data": "Data, reporting or measurement",
    "tools": "Tools and technologies beyond the resume",
    "customers": "Customers, patients, students or stakeholders",
    "budget": "Budget, inventory or resource ownership",
    "risk": "Risk, safety or failure prevention",
    "projects": "Projects or initiatives beyond the job description",
    "teaching": "Teaching, training or coaching",
}

# Each question: key, text, topic, gap_when (coverage flags that make this a priority when missing)
QUESTIONS: list[dict[str, Any]] = [
    {"key": "scope_outcomes", "topic": "Scope & outcomes", "gap_when": ["metrics"],
     "text": "Think about a typical week in your most recent role. What outcomes or results were you responsible for, and who benefited from them?"},
    {"key": "difficult_problem", "topic": "Problem solving", "gap_when": ["risk", "metrics"],
     "text": "What is the most difficult problem you investigated or resolved in the last couple of years? What was going wrong, what did you do, and what happened?"},
    {"key": "measurable_result", "topic": "Measurable results", "gap_when": ["metrics"],
     "text": "Describe a time your work produced a measurable result — for example, saved time, reduced errors or cost, increased revenue, or improved quality. What changed, and by how much?"},
    {"key": "process_improvement", "topic": "Process improvement", "gap_when": ["process"],
     "text": "Which repetitive or manual task in your work did you automate, simplify, or reorganise? What was the before-and-after?"},
    {"key": "collaboration", "topic": "Collaboration", "gap_when": ["collaboration"],
     "text": "Who outside your immediate team did you work with regularly — suppliers, customers, other departments, agencies or external partners? What did you need to align on?"},
    {"key": "tools_systems", "topic": "Tools & systems", "gap_when": ["tools"],
     "text": "Which tools, systems, software or equipment do you use confidently that might not appear on your resume yet? What do you do with them?"},
    {"key": "compliance", "topic": "Compliance & standards", "gap_when": ["compliance"],
     "text": "Did your work have to meet regulations, standards, safety rules or audit requirements (for example ISO, HIPAA, SOX, safety or quality standards)? What did you personally do to meet them?"},
    {"key": "leadership", "topic": "Leadership", "gap_when": ["leadership"],
     "text": "Have you ever led a project, trained someone, or coordinated people without a formal manager title? What did you own and what changed because of it?"},
    {"key": "stakeholder_communication", "topic": "Communication", "gap_when": ["customers"],
     "text": "Describe a time you had to explain something complex to a customer, patient, student, client, executive or other non-specialist. How did you make it clear, and what happened?"},
    {"key": "data_decisions", "topic": "Data & decisions", "gap_when": ["data"],
     "text": "What data, reports, dashboards or metrics did you use to make decisions or track performance? What did you actually do with them?"},
    {"key": "quality_improvement", "topic": "Quality", "gap_when": ["compliance", "process"],
     "text": "What did you do to improve quality, accuracy or consistency in your work — even something small that others might overlook?"},
    {"key": "mentoring", "topic": "Mentoring", "gap_when": ["teaching", "leadership"],
     "text": "Have you trained, mentored or onboarded a colleague, student or team member? What did you teach, and how did you know it worked?"},
    {"key": "initiative", "topic": "Initiative", "gap_when": ["projects"],
     "text": "Tell me about something you started or proposed that was not in your job description. Why did you start it, and what came of it?"},
    {"key": "resources_budget", "topic": "Resources", "gap_when": ["budget"],
     "text": "Have you managed a budget, cost target, inventory, schedule or other resources (time, people, supplies)? What was the scope?"},
    {"key": "risk_prevention", "topic": "Risk & safety", "gap_when": ["risk"],
     "text": "Did you ever spot a risk, safety concern or potential failure before it happened? What did you do about it?"},
    {"key": "change_adaptation", "topic": "Change", "gap_when": ["leadership", "projects"],
     "text": "Describe a change at work or school you had to adapt to or help others through — a new system, process, restructure or policy. What was your role?"},
    {"key": "outside_projects", "topic": "Projects beyond the job", "gap_when": ["projects"],
     "text": "What project outside your formal job duties (volunteer, community, freelance, coursework or family business) are you proud of? What did you organise, build or improve?"},
    {"key": "hidden_skills", "topic": "Overlooked skills", "gap_when": ["customers", "collaboration"],
     "text": "Which skills do you use so often that you almost forget to mention them — for example scheduling, writing, negotiating, teaching, planning or de-escalating conflict?"},
]
QUESTION_BY_KEY = {q["key"]: q for q in QUESTIONS}

# Adaptive follow-up rules, checked in order against the latest answer.
FOLLOWUP_RULES: list[dict[str, Any]] = [
    {"key": "followup_case", "pattern": r"\b(?:test(?:ed|ing)?|validat\w*|inspect\w*|audit\w*|troubleshoot\w*|debug\w*|defect|failure|root cause|diagnos\w*)\b",
     "text": "You mentioned investigating or checking something. Walk me through one specific case: what was the situation, what did you check or try, and what was the outcome?"},
    {"key": "followup_people", "pattern": r"\b(?:led|leading|managed|supervis\w*|mentor\w*|trained|taught|coached|coordinated|team of)\b",
     "text": "You mentioned leading, teaching or coordinating people. How many people were involved, for how long, and what changed because of your involvement?"},
    {"key": "followup_tools", "pattern": r"\b(?:excel|sql|python|sap|salesforce|epic|cerner|jira|figma|tableau|power bi|autocad|solidworks|simulink|matlab|canalyzer|canoe|labview|quickbooks|workday|hubspot|canvas|sharepoint|servicenow|aws|azure|docker|kubernetes|git|jenkins|linux|pytest|playwright|siem|splunk|wireshark)\b",
     "text": "You mentioned a specific tool or system. What did you build, fix or deliver with it, and how would you describe your level of expertise?"},
    {"key": "followup_improvement", "pattern": r"\b(?:automat\w*|streamlin\w*|simplif\w*|reduc\w*|efficien\w*|manual|repetitive|hours? (?:saved|per week)|faster)\b",
     "text": "You mentioned improving or automating a process. Roughly how much time, effort or cost did that save — and who else benefited?"},
    {"key": "followup_stakeholders", "pattern": r"\b(?:customer|client|patient|student|parent|supplier|vendor|stakeholder|executive|manager|regulator|auditor|physician|user)s?\b",
     "text": "You mentioned working with a group of stakeholders. What was a difficult situation you handled with them, and what was the result?"},
    {"key": "followup_result", "pattern": r"^(?!.*\b(?:\d[\d,.]*\s*(?:%|percent|hours?|days?|weeks?|people|members?|clients?|patients?|students?|customers?|tickets?|cases?|projects?|dollars|k\b|\$))\b).{20,}",
     "text": "Is there a number you can attach to that — how many, how much time, what percentage, or what changed for the business, customer or team? A reasonable estimate is fine if you say it is an estimate."},
]
FOLLOWUP_BY_KEY = {r["key"]: r for r in FOLLOWUP_RULES}

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_ACTION_RE = re.compile(
    r"\b(?:led|lead|managed|built|created|developed|designed|implemented|improved|reduced|increased|saved|automated|"
    r"organized|organised|coordinated|trained|taught|mentored|coached|analyzed|analysed|resolved|fixed|troubleshot|"
    r"validated|tested|inspected|audited|launched|delivered|owned|ran|supervised|supported|helped|assisted|handled|"
    r"maintained|prepared|planned|wrote|presented|negotiated|sourced|recruited|onboarded|answered|served|processed|"
    r"reconciled|forecasted|budgeted|scheduled|monitored|investigated|diagnosed|configured|install\w*|repair\w*|"
    r"cared for|administered|documented|educated|counsel\w*|assessed|treatment|care for)\b",
    re.IGNORECASE,
)
_ACHIEVEMENT_RE = re.compile(r"\b(?:result\w*|outcome\w*|achiev\w*|improv\w*|reduc\w*|increas\w*|sav\w*|won|award\w*|growth|grew|cut|eliminat\w*|boost\w*|exceed\w*|complet\w*|deliver\w*|launch\w*)\b", re.IGNORECASE)


def _tidy_sentence(sentence: str) -> str:
    text = clean_text(sentence).strip(" -•*")
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text


def analyze_answer(answer: str, question_key: str | None = None) -> list[dict[str, Any]]:
    """Turn a user's answer into evidence proposals (verbatim-grounded)."""
    text = clean_text(answer)
    if not text:
        return []
    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    proposals: list[dict[str, Any]] = []
    # Merge very short fragments into the previous sentence; keep substantive sentences.
    merged: list[str] = []
    for s in sentences:
        if merged and len(s.split()) < 4 and not re.match(r"^(?:I|we)\b", s, re.IGNORECASE):
            merged[-1] = merged[-1].rstrip() + " " + s
        elif len(s.split()) >= 4:
            merged.append(s)
    if not merged and len(text.split()) >= 4:
        merged = [text]
    for sentence in merged[:5]:
        statement = _tidy_sentence(sentence)
        if len(statement.split()) < 4 or len(statement) > 600:
            continue
        matches = find_skills(statement)
        skills = [m["name"] for m in matches if m["kind"] == "skill"]
        tools = [m["name"] for m in matches if m["kind"] in ("tool", "technology")]
        metrics = extract_metrics(statement)
        has_action = bool(_ACTION_RE.search(statement))
        has_achievement = bool(_ACHIEVEMENT_RE.search(statement))
        if metrics and (has_action or has_achievement or len(statement.split()) >= 8):
            category = "achievement"
        elif has_action:
            category = "responsibility" if re.search(r"\b(?:responsible for|duties|tasked with|handled|maintained|supported|helped|assisted)\b", statement, re.IGNORECASE) and not has_achievement else "experience"
        elif metrics:
            category = "metric"
        else:
            category = "experience"
        top = (skills or tools or [None])[0]
        label = {"achievement": "Achievement", "responsibility": "Responsibility", "experience": "Experience statement", "metric": "Measurable result"}.get(category, "Experience")
        title = f"{label}" + (f" — {top}" if top else "")
        confidence = 0.85 if (metrics or matches) else (0.8 if has_action else 0.7)
        detail = f"Captured from your answer to: “{(QUESTION_BY_KEY.get(question_key or '') or FOLLOWUP_BY_KEY.get(question_key or '') or {}).get('text', 'experience discovery question')}”"
        proposals.append({
            "category": category,
            "title": title,
            "statement": statement,
            "detail": detail,
            "skills": skills[:8],
            "tools": tools[:8],
            "metrics_text": ", ".join(metrics) if metrics else None,
            "confidence": confidence,
            "generated_by": "builtin",
        })
    return proposals


def ground_ai_proposals(answer: str, ai_proposals: list[dict[str, Any]], question_key: str | None = None) -> list[dict[str, Any]]:
    """Validate LLM-extracted proposals against the user's actual words.

    The statement shown to the user is always the user's own sentence; the LLM
    may only classify it and tag skills/tools. Any proposal whose statement
    introduces facts (e.g. numbers) not present in the answer is discarded.
    """
    answer_clean = clean_text(answer)
    answer_sentences = [s.strip() for s in _SENTENCE_SPLIT.split(answer_clean) if len(s.strip().split()) >= 4]
    answer_numbers = set(extract_metrics(answer_clean))
    answer_lower = answer_clean.lower()
    allowed_categories = {"experience", "responsibility", "achievement", "skill", "tool", "project", "metric", "result"}
    grounded: list[dict[str, Any]] = []
    for raw in ai_proposals or []:
        if not isinstance(raw, dict):
            continue
        ai_statement = clean_text(str(raw.get("statement") or ""))
        category = str(raw.get("category") or "experience").lower().strip()
        if category not in allowed_categories:
            category = "experience"
        if category == "result":
            category = "metric"
        if not ai_statement:
            continue
        ai_numbers = set(extract_metrics(ai_statement))
        new_numbers = ai_numbers - answer_numbers
        if new_numbers:
            continue  # would introduce metrics the user never mentioned
        # choose the user's sentence that overlaps most with the AI statement
        ai_tokens = {w for w in re.findall(r"[a-z0-9]+", ai_statement.lower()) if len(w) > 2}
        best_sentence, best_overlap = None, 0.0
        for s in answer_sentences:
            s_tokens = {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2}
            if not s_tokens:
                continue
            overlap = len(ai_tokens & s_tokens) / max(1, min(len(ai_tokens), len(s_tokens))) if ai_tokens else 0.0
            if overlap > best_overlap:
                best_overlap, best_sentence = overlap, s
        statement = _tidy_sentence(best_sentence) if (best_sentence and best_overlap >= 0.45) else _tidy_sentence(ai_statement)
        # final grounding guard: statement must be (nearly) verbatim from the user's answer
        st_lower = statement.lower()
        if st_lower not in answer_lower:
            # allow only token-subsequence check; otherwise fall back to the user's own sentence
            if answer_sentences:
                statement = _tidy_sentence(answer_sentences[0])
            else:
                continue
        matches = find_skills(statement)
        skills = list(dict.fromkeys([m["name"] for m in matches if m["kind"] == "skill"] + [str(s) for s in (raw.get("skills") or []) if isinstance(s, str) and s][:6]))
        tools = list(dict.fromkeys([m["name"] for m in matches if m["kind"] in ("tool", "technology")] + [str(t) for t in (raw.get("tools") or []) if isinstance(t, str) and t][:6]))
        metrics = extract_metrics(statement)
        grounded.append({
            "category": category,
            "title": clean_text(str(raw.get("title") or ""))[:120] or "Experience statement",
            "statement": statement,
            "detail": f"Structured from your answer to: “{(QUESTION_BY_KEY.get(question_key or '') or FOLLOWUP_BY_KEY.get(question_key or '') or {}).get('text', 'experience discovery question')}”",
            "skills": skills[:8],
            "tools": tools[:8],
            "metrics_text": ", ".join(metrics) if metrics else None,
            "confidence": max(0.5, min(0.9, float(raw.get("confidence") or 0.8))),
            "generated_by": "ai",
        })
    return grounded


def compute_coverage(resume_extracted: dict[str, Any] | None, evidence_items: list[dict[str, Any]]) -> dict[str, bool]:
    """Which discovery themes are already covered by resume/evidence?"""
    content = resume_extracted or {}
    canonical: set[str] = set()
    for item in (content.get("skills") or []) + (content.get("tools") or []):
        if item.get("canonical"):
            canonical.add(item["canonical"])
        elif item.get("name"):
            canonical.add(item["name"])
    evidence_text_parts: list[str] = []
    evidence_categories: set[str] = set()
    has_metrics = False
    for ev in evidence_items:
        evidence_text_parts.append(ev.get("statement") or "")
        evidence_categories.add(ev.get("category") or "")
        if ev.get("metrics_text"):
            has_metrics = True
    ev_text = " ".join(evidence_text_parts).lower()
    for m in find_skills(ev_text):
        canonical.add(m["name"])
    stats = content.get("stats") or {}
    bullets = stats.get("bullet_count") or 0
    quantified = stats.get("quantified_bullet_count") or 0
    if bullets and quantified / max(1, bullets) >= 0.25:
        has_metrics = True

    def has_any(names: set[str]) -> bool:
        return bool(canonical & names)

    return {
        "metrics": has_metrics,
        "process": has_any({"Process Improvement", "Automation", "Lean Six Sigma", "Workflow Orchestration"}),
        "collaboration": has_any({"Stakeholder Communication", "Vendor & Supplier Management", "Negotiation", "Team Leadership"}),
        "compliance": has_any({"Regulatory Compliance", "Quality Assurance", "Quality Management", "Healthcare Compliance", "Security Compliance", "Functional Safety", "Audit"}),
        "leadership": has_any({"Team Leadership", "Project Management", "Program Management", "Training & Mentoring", "Change Management"}),
        "data": has_any({"Data Analysis", "Reporting & Dashboards", "Excel & Spreadsheets", "SQL", "Business Intelligence", "Statistical Analysis"}),
        "tools": len(canonical) >= 8,
        "customers": has_any({"Customer Service", "Stakeholder Communication", "Patient Care", "Patient Education", "Student & Family Communication", "Sales & Business Development"}),
        "budget": has_any({"Budgeting & Forecasting", "Financial Analysis", "Operations Management", "Inventory Management"}),
        "risk": has_any({"Risk Management", "Functional Safety", "Troubleshooting", "Incident Response", "Reliability Engineering"}),
        "projects": "project" in evidence_categories or bool(content.get("projects")),
        "teaching": has_any({"Training & Mentoring", "Classroom Instruction", "Instructional Design", "Curriculum Design", "Learning & Development"}),
    }


def _next_after_followup(asked_keys: list[str], coverage: dict[str, bool]) -> tuple[str | None, str | None]:
    asked = set(asked_keys)
    # 1. coverage-driven core questions first
    for q in QUESTIONS:
        if q["key"] in asked:
            continue
        if any(not coverage.get(flag, False) for flag in q["gap_when"]):
            return q["key"], "chosen because it addresses a gap in your current resume and evidence bank"
    # 2. any remaining core question
    for q in QUESTIONS:
        if q["key"] not in asked:
            return q["key"], "next uncovered topic in the discovery sequence"
    return None, None


def select_next_question(asked_keys: list[str], coverage: dict[str, bool], last_answer: str | None = None, last_question_key: str | None = None) -> tuple[str | None, str | None]:
    """Return (question_key, rationale) or (None, None) when exhausted."""
    asked = set(asked_keys)
    if last_answer:
        last_is_followup = bool(last_question_key and (last_question_key.startswith("followup_")))
        if not last_is_followup:
            for rule in FOLLOWUP_RULES:
                if rule["key"] in asked:
                    continue
                try:
                    if re.search(rule["pattern"], last_answer, re.IGNORECASE | re.DOTALL):
                        return rule["key"], "follow-up based on your previous answer"
                except re.error:
                    continue
    return _next_after_followup(list(asked), coverage)


def question_text(key: str | None) -> str | None:
    if not key:
        return None
    if key in QUESTION_BY_KEY:
        return QUESTION_BY_KEY[key]["text"]
    if key in FOLLOWUP_BY_KEY:
        return FOLLOWUP_BY_KEY[key]["text"]
    return None


def question_topic(key: str | None) -> str:
    if not key:
        return ""
    if key in QUESTION_BY_KEY:
        return QUESTION_BY_KEY[key]["topic"]
    if key in FOLLOWUP_BY_KEY:
        return "Follow-up"
    return ""
