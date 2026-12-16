"""Experience discovery, proposal review, evidence bank and AI grounding tests."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services.ai import providers
from app.services.discovery import engine
from app.services.evidence_service import get_skill_inventory

from conftest import fixture_text


# --------------------------------------------------------------------------- #
# Engine unit tests
# --------------------------------------------------------------------------- #
def test_analyze_answer_extracts_grounded_proposals():
    answer = (
        "I led a safety audit across 3 plants that reduced recordable incidents by 40%. "
        "I also trained 8 supervisors on incident investigation and root cause analysis. "
        "It was a team effort."
    )
    proposals = engine.analyze_answer(answer, "measurable_result")
    assert len(proposals) >= 2
    statements = " ".join(p["statement"] for p in proposals)
    assert "safety audit" in statements and "40%" in statements
    first = proposals[0]
    assert first["category"] == "achievement"
    assert "40%" in (first["metrics_text"] or "")
    assert "Root Cause Analysis" in proposals[1]["skills"] or "Audit" in first["skills"]
    assert proposals[1]["tools"] == [] or isinstance(proposals[1]["tools"], list)
    # every statement is taken verbatim from the user's answer (grounding)
    for p in proposals:
        assert p["statement"].rstrip(".").lower() in answer.lower()
        assert p["confidence"] > 0.5
        assert p["generated_by"] == "builtin"


def test_analyze_answer_ignores_trivial_answers():
    assert engine.analyze_answer("yes") == []
    assert engine.analyze_answer("") == []


def test_ground_ai_proposals_rejects_hallucinated_numbers_and_keeps_user_words():
    answer = "I led a safety audit that reduced incidents by 40% across 3 plants."
    ai_props = [
        {"category": "achievement", "title": "Fabricated", "statement": "I led a safety audit that cut incidents by 60% across 5 plants.", "skills": [], "tools": []},
        {"category": "achievement", "title": "Grounded", "statement": "I led a safety audit that reduced incidents by 40% across 3 plants.", "skills": ["Audit"], "tools": [], "metrics_text": "40%", "confidence": 0.88},
    ]
    grounded = engine.ground_ai_proposals(answer, ai_props, "measurable_result")
    assert len(grounded) == 1
    g = grounded[0]
    assert "60%" not in g["statement"] and "5 plants" not in g["statement"]
    assert g["statement"] == answer
    assert "Audit" in g["skills"]
    assert g["generated_by"] == "ai"


def test_ground_ai_proposals_never_stores_silently_unsupported_claims():
    answer = "I improved onboarding for new hires in my department."
    ai_props = [{"category": "achievement", "title": "Invented", "statement": "I improved onboarding by 75% and saved $2M annually.", "skills": ["HR Operations"], "tools": []}]
    assert engine.ground_ai_proposals(answer, ai_props, "initiative") == []


def test_question_selection_is_adaptive_and_one_at_a_time():
    empty_coverage = {k: False for k in engine.COVERAGE_LABELS}
    full_coverage = {k: True for k in engine.COVERAGE_LABELS}
    key, rationale = engine.select_next_question([], empty_coverage, last_answer=None, last_question_key=None)
    assert key in engine.QUESTION_BY_KEY and rationale
    # after an answer about testing, the case follow-up is selected next
    follow_key, follow_why = engine.select_next_question(empty_coverage_asked := [key], empty_coverage, last_answer="I tested valve assemblies and validated CAN signals on benches.", last_question_key=key)
    assert follow_key == "followup_case" and "follow-up" in follow_why
    # follow-ups are not repeated and do not chain forever
    next_key, _ = engine.select_next_question(empty_coverage_asked + [follow_key], empty_coverage, last_answer="I validated CAN signals again and found a wiring defect.", last_question_key=follow_key)
    assert next_key != follow_key
    # with full coverage, remaining uncovered core questions are still offered until exhausted
    cover = dict(full_coverage)
    asked = [q["key"] for q in engine.QUESTIONS[:-1]]
    k, _ = engine.select_next_question(asked, cover)
    assert k == engine.QUESTIONS[-1]["key"]
    done_key, done_why = engine.select_next_question(asked + [k], cover)
    assert done_key is None and done_why is None
    # questions are unique and non-empty
    texts = [q["text"] for q in engine.QUESTIONS]
    assert len(texts) == len(set(texts)) and all(len(t) > 40 for t in texts)
    # question bank is not engineering-specific
    joined = " ".join(texts).lower()
    assert "patient" in joined and "student" in joined and "supplier" in joined and "budget" in joined


def test_compute_coverage_uses_resume_and_evidence():
    extracted = {
        "skills": [{"name": "Team Leadership", "canonical": "Team Leadership"}, {"name": "Data Analysis", "canonical": "Data Analysis"}],
        "stats": {"bullet_count": 10, "quantified_bullet_count": 4},
        "projects": [],
    }
    cov = engine.compute_coverage(extracted, [])
    assert cov["metrics"] is True and cov["leadership"] is True and cov["data"] is True
    assert cov["compliance"] is False and cov["projects"] is False
    cov2 = engine.compute_coverage({"skills": [], "stats": {}}, [{"statement": "Led a compliance audit", "category": "project", "metrics_text": None}])
    assert cov2["compliance"] is True and cov2["projects"] is True and cov2["metrics"] is False


# --------------------------------------------------------------------------- #
# API / service flow
# --------------------------------------------------------------------------- #
def _discovery_bank_count(client) -> int:
    return client.get("/api/evidence?source_type=discovery").json()["total"]


def test_discovery_flow_requires_explicit_approval_before_evidence_bank(client):
    data = client.get("/api/evidence").json()
    assert data["total"] == 0
    start = client.post("/api/discovery/sessions", json={"target_context": "Operations leadership"})
    assert start.status_code == 201
    session = start.json()
    sid = session["id"]
    assert session["status"] == "active"
    assert session["current_question"] and session["current_topic"]
    assistant_msgs = [m for m in session["messages"] if m["role"] == "assistant"]
    assert len(assistant_msgs) == 1, "exactly one question is asked at a time"
    assert assistant_msgs[0]["content"] == session["current_question"]
    assert _discovery_bank_count(client) == 0

    answer = "I organized a cross-functional safety committee that reduced recordable incidents by 35% across 2 warehouses. I also built a training program for 25 new hires."
    r = client.post(f"/api/discovery/sessions/{sid}/respond", json={"content": answer})
    assert r.status_code == 200
    detail = r.json()
    proposals = detail["last_proposals"]
    assert len(proposals) >= 2
    assert all(p["status"] == "proposed" for p in proposals), "proposals must never be auto-approved"
    assert all(p["generated_by"] == "builtin" for p in proposals)
    assert any("35%" in (p["metrics_text"] or "") for p in proposals)
    # nothing entered the evidence bank yet
    assert _discovery_bank_count(client) == 0
    # the next question is adaptive and only one new question was added
    question_msgs = [m for m in detail["messages"] if m["role"] == "assistant" and (m["meta"] or {}).get("kind") == "question"]
    assert len(question_msgs) == 2
    assert detail["current_question"] and detail["current_topic"]

    # reject the first proposal; approve the second with an edit
    first, second = proposals[0], proposals[1]
    rej = client.post(f"/api/discovery/proposals/{first['id']}/review", json={"action": "reject"})
    assert rej.status_code == 200
    assert rej.json()["proposal"]["status"] == "rejected" and rej.json()["evidence_item"] is None

    edited_statement = second["statement"].replace("25 new hires", "25 new warehouse hires")
    appr = client.post(f"/api/discovery/proposals/{second['id']}/review", json={"action": "approve", "edited": {"statement": edited_statement, "category": "achievement", "skills": ["Training & Mentoring"], "tools": []}})
    assert appr.status_code == 200
    body = appr.json()
    assert body["proposal"]["status"] == "approved"
    item = body["evidence_item"]
    assert item["verification_status"] == "verified"
    assert item["source_type"] == "discovery"
    assert item["statement"] == edited_statement
    assert "Training & Mentoring" in item["skills"]
    assert item["metrics_text"]  # metrics detected from the edited statement

    bank = client.get("/api/evidence?source_type=discovery").json()
    assert bank["total"] == 1
    assert bank["items"][0]["statement"] == edited_statement
    assert bank["status_counts"].get("verified") == 1

    # rejected proposal is not in the bank and cannot be reviewed again
    again = client.post(f"/api/discovery/proposals/{first['id']}/review", json={"action": "approve"})
    assert again.status_code == 409
    # rejected statement text is absent from evidence bank
    all_statements = " ".join(i["statement"] for i in bank["items"])
    assert first["statement"][:40] not in all_statements

    detail2 = client.get(f"/api/discovery/sessions/{sid}").json()
    assert detail2["counts"]["pending"] == 0
    assert detail2["counts"]["approved"] == 1 and detail2["counts"]["rejected"] == 1
    sessions = client.get("/api/discovery/sessions").json()
    assert sessions["sessions"][0]["id"] == sid and sessions["question_count"] == len(engine.QUESTIONS)


def test_discovery_session_runs_to_completion_one_question_at_a_time(client):
    session = client.post("/api/discovery/sessions", json={}).json()
    sid = session["id"]
    answers = [
        "I analyze monthly sales data in Excel and built a dashboard that leaders review in weekly meetings.",
        "I automated a manual reporting process with Python scripts, saving about 6 hours per week for 3 analysts.",
        "I collaborate with vendors and internal teams to resolve delivery delays and keep customers informed.",
        "I trained 5 new team members on our reporting tools and wrote standard operating procedures.",
        "I do not have budget responsibility but I track project expenses against forecasts.",
    ]
    last = None
    previous_pending = 0
    for i in range(30):
        if last and last.get("status") == "completed":
            break
        answer = answers[i % len(answers)] + f" This example is number {i + 1} of my experience notes."
        r = client.post(f"/api/discovery/sessions/{sid}/respond", json={"content": answer})
        assert r.status_code == 200, r.text
        last = r.json()
        assert last["counts"]["pending"] > previous_pending, "every answer must create at least one pending proposal awaiting review"
        previous_pending = last["counts"]["pending"]
    assert last["status"] == "completed"
    assert last["current_question"] is None
    # cannot respond after completion
    r = client.post(f"/api/discovery/sessions/{sid}/respond", json={"content": "One more thing about leading a team of 4 people."})
    assert r.status_code == 409
    # question asked keys are unique
    assert len(last["asked_keys"]) == len(set(last["asked_keys"]))


def test_discovery_uses_ai_provider_with_grounding_when_configured(client, app_env, monkeypatch):
    calls: list[httpx.Request] = []
    ai_payload = {
        "proposals": [
            {"category": "achievement", "title": "Exaggerated audit", "statement": "I led a safety audit that cut incidents by 60% across 5 plants.", "skills": ["Audit"], "tools": [], "metrics_text": "60%", "confidence": 0.9},
            {"category": "achievement", "title": "Safety audit impact", "statement": "I led a safety audit that reduced incidents by 40% across 3 plants.", "skills": ["Audit", "Risk Management"], "tools": [], "metrics_text": "40%", "confidence": 0.9},
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(ai_payload)}}]})

    def factory(timeout):
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(providers, "_client", factory)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock-model", "api_key": "sk-discovery-test", "base_url": "https://mock.example/v1", "external_ai_consent": True})
    session = client.post("/api/discovery/sessions", json={}).json()
    answer = "I led a safety audit that reduced incidents by 40% across 3 plants."
    r = client.post(f"/api/discovery/sessions/{session['id']}/respond", json={"content": answer})
    assert r.status_code == 200
    detail = r.json()
    props = detail["last_proposals"]
    assert len(calls) == 1, "consent + configured provider should result in one AI call"
    assert detail["generated_by"] == "openai-compatible:mock-model"
    assert len(props) == 1, "the proposal with invented numbers must be rejected"
    assert "60%" not in json.dumps(props) and "5 plants" not in json.dumps(props)
    assert props[0]["category"] == "achievement"
    assert props[0]["generated_by"] == "openai-compatible:mock-model"
    assert props[0]["statement"] == answer
    assert "Audit" in props[0]["skills"]
    assert "sk-discovery-test" not in r.text


def test_discovery_falls_back_when_ai_provider_fails(client, app_env, monkeypatch):
    def factory(timeout):
        def handler(request):
            raise httpx.ConnectError("down", request=request)
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(providers, "_client", factory)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock", "api_key": "sk-fallback-test", "base_url": "https://mock.example/v1", "external_ai_consent": True})
    session = client.post("/api/discovery/sessions", json={}).json()
    r = client.post(f"/api/discovery/sessions/{session['id']}/respond", json={"content": "I resolved 12 escalated customer complaints each week and documented the fixes."})
    assert r.status_code == 200
    detail = r.json()
    assert detail["last_proposals"] and detail["generated_by"] == "builtin"
    assert "12" in (detail["last_proposals"][0]["metrics_text"] or "")


# --------------------------------------------------------------------------- #
# Evidence bank CRUD + resume sync
# --------------------------------------------------------------------------- #
def test_evidence_bank_crud_and_validation(client):
    created = client.post("/api/evidence", json={"category": "achievement", "statement": "Reduced onboarding time by 25% by redesigning the checklist.", "skills": ["Training & Mentoring"], "tools": []})
    assert created.status_code == 201
    item = created.json()
    assert item["verification_status"] == "verified" and item["source_type"] == "manual"
    assert item["category"] == "achievement"
    assert "25%" in (item["metrics_text"] or "")
    # automatic skill enrichment from the statement
    assert "Training & Mentoring" in item["skills"]
    eid = item["id"]

    patched = client.patch(f"/api/evidence/{eid}", json={"statement": "Reduced onboarding time by 30% across 4 regions.", "title": "Onboarding redesign"})
    assert patched.status_code == 200
    assert patched.json()["title"] == "Onboarding redesign" and "30%" in patched.json()["statement"]

    listed = client.get("/api/evidence?category=achievement&q=onboarding").json()
    assert any(i["id"] == eid for i in listed["items"])
    assert client.get("/api/evidence?category=skill").json()["total"] == 0

    assert client.post("/api/evidence", json={"category": "invalid-cat", "statement": "Something long enough"}).status_code == 422
    assert client.post("/api/evidence", json={"category": "skill", "statement": "x"}).status_code == 422
    assert client.patch("/api/evidence/nope", json={"statement": "Updated text here"}).status_code == 404

    inventory = client.get("/api/skills/inventory").json()
    assert any(s["name"] == "Training & Mentoring" and s["status"] == "verified" for s in inventory["skills"])

    deleted = client.delete(f"/api/evidence/{eid}")
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert client.delete(f"/api/evidence/{eid}").status_code == 404


def test_resume_evidence_sync_preserves_user_evidence(client):
    up = client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))})
    assert up.status_code == 201
    bank = client.get("/api/evidence?source_type=resume&limit=500").json()
    assert bank["total"] > 15
    statuses = {i["verification_status"] for i in bank["items"]}
    assert "explicit" in statuses
    assert all(i["source_ref"].startswith("resume:") for i in bank["items"])
    # resume-sourced skills remain explicit/inferred, never "verified" by default
    assert "verified" not in statuses

    manual = client.post("/api/evidence", json={"category": "achievement", "statement": "Mentored 6 new graduate nurses through their first year.", "skills": ["Training & Mentoring"]}).json()
    discovery_session = client.post("/api/discovery/sessions", json={}).json()
    resp = client.post(f"/api/discovery/sessions/{discovery_session['id']}/respond", json={"content": "I built a discharge checklist that reduced readmissions by 12% for 200 patients."}).json()
    approved = client.post(f"/api/discovery/proposals/{resp['last_proposals'][0]['id']}/review", json={"action": "approve"}).json()

    # uploading a second resume does not touch the master resume's evidence
    client.post("/api/resumes/upload", files={"file": ("other.txt", fixture_text("accountant_resume.txt").encode("utf-8"), "text/plain")}, data={"title": "Accountant Resume"})
    after = client.get("/api/evidence?limit=500").json()
    assert any(i["id"] == manual["id"] for i in after["items"])
    assert any(i["id"] == approved["evidence_item"]["id"] for i in after["items"])
    assert any(i["source_type"] == "resume" and "Nurse" in (i["statement"] or "") or "JORDAN" in (i["source_excerpt"] or "") for i in after["items"])

    # making the accountant resume the master swaps resume-sourced evidence but keeps user evidence
    resumes = client.get("/api/resumes").json()["resumes"]
    accountant = next(r for r in resumes if "accountant" in r["title"].lower())
    client.post(f"/api/resumes/{accountant['id']}/master")
    swapped = client.get("/api/evidence?limit=500").json()
    resume_items = [i for i in swapped["items"] if i["source_type"] == "resume"]
    assert resume_items
    assert not any("Patient Assessment" in i["statement"] or "St. Example Regional Hospital" in i["statement"] for i in resume_items)
    assert any("Financial Reporting" in i["statement"] or "Senior Accountant" in i["statement"] for i in resume_items)
    assert any(i["id"] == manual["id"] for i in swapped["items"])
    assert any(i["id"] == approved["evidence_item"]["id"] for i in swapped["items"])


def test_inventory_combines_profile_resume_and_verified_evidence(client):
    up = client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))}).json()
    inv1 = client.get("/api/skills/inventory").json()
    assert inv1["resume_version_id"] == up["active_version_id"]
    names = {s["name"]: s for s in inv1["skills"]}
    assert names["Patient Care"]["status"] == "explicit"
    assert names["Care Coordination"]["origin" if False else "status"] == "explicit"
    # profile-only skill is added with profile status
    prof = client.get("/api/profile").json()["profile"]
    prof["technical_skills"] = list(prof.get("technical_skills") or []) + ["Bilingual Spanish Communication"]
    client.put("/api/profile", json=prof)
    inv2 = client.get("/api/skills/inventory").json()
    entry = next(s for s in inv2["skills"] if s["name"].lower() == "bilingual spanish communication")
    assert entry["status"] == "profile"
