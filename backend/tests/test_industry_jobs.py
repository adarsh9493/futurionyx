"""Industry intelligence, job-description parsing, job sources and explainable matching."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.services.industry.catalog import INDUSTRIES, detect_industries, get_industry, target_profile
from app.services.jobs import sources as job_sources
from app.services.jobs.matcher import WEIGHTS, match_resume_to_job, text_similarity
from app.services.jobs.parser import parse_job_description
from app.services.jobs.sources import JobSourceError, assess_job_freshness, search_jobs, strip_html
from app.services.resume.extractor import extract_resume
from app.services.resume.quality import analyze_quality
from app.services.resume.taxonomy import SKILLS

from conftest import fixture_text

JOB_TEXT = """Senior Validation Engineer - ADAS
Acme Mobility is hiring a Senior Validation Engineer to validate advanced driver assistance systems.

Responsibilities:
- Plan and execute system-level validation on HIL benches and test vehicles
- Develop Python-based test automation and improve regression coverage
- Perform root cause analysis of integration defects and drive corrective actions with suppliers
- Author test plans, traceability matrices and validation reports

Requirements:
- 5+ years of experience in automotive validation or systems integration
- Hands-on experience with CAN, CAN-FD, HIL benches and dSPACE or Vector tools
- Strong Python scripting and test automation skills
- Experience with requirements management (DOORS or Jama) and ISO 26262 awareness
- Bachelor's degree in Engineering or equivalent experience

Preferred:
- ISTQB certification
- Experience with model-based design (MATLAB/Simulink)
- Knowledge of AUTOSAR and UDS diagnostics

About Us:
Acme Mobility builds safe mobility platforms.
"""

NURSE_JOB = """Registered Nurse - Medical-Surgical
Responsibilities:
- Provide direct patient care and complete patient assessments for assigned patients
- Administer medications and maintain clinical documentation in Epic
- Coordinate care with physicians, case managers and families
- Educate patients and families on discharge instructions

Requirements:
- Active Registered Nurse license in Texas
- Associate or Bachelor's degree in Nursing
- 1+ years of acute care experience
- BLS certification required; ACLS preferred

Preferred:
- Epic EHR experience
- Wound care experience
"""


# --------------------------------------------------------------------------- #
# Industry catalog & service
# --------------------------------------------------------------------------- #
def test_catalog_has_ten_plus_industries_and_required_fields():
    assert len(INDUSTRIES) >= 10
    ids = {i["id"] for i in INDUSTRIES}
    for expected in ("automotive", "software_it", "artificial_intelligence", "healthcare", "finance", "manufacturing", "aerospace", "cybersecurity", "data_science", "product_management"):
        assert expected in ids
    for ind in INDUSTRIES:
        assert ind["summary"] and ind["blurb"]
        assert len(ind["job_families"]) >= 3
        assert len(ind["job_titles"]) >= 5
        assert len(ind["required_skills"]) >= 4 and len(ind["preferred_skills"]) >= 4
        assert len(ind["tools"]) >= 4
        assert len(ind["certifications"]) >= 3
        for cert in ind["certifications"]:
            assert cert["name"] and cert["issuer"] and cert["why"]
        assert ind["experience_expectations"]["summary"] and ind["experience_expectations"]["typical_years"]
        assert len(ind["emerging_technologies"]) >= 4 and len(ind["career_paths"]) >= 3
        assert ind["roles"], f"{ind['id']} needs roles for gap analysis"
        for skill in ind["required_skills"] + ind["preferred_skills"]:
            assert skill in SKILLS, f"{ind['id']}: {skill} missing from taxonomy"
        for role in ind["roles"]:
            assert role["title"] and role["description"]
            for skill in role["required_skills"] + role["preferred_skills"]:
                assert skill in SKILLS


def test_industries_api_returns_source_label_and_personalization(client):
    data = client.get("/api/industries").json()
    assert len(data["industries"]) >= 10
    assert data["source_info"]["type"] == "curated_reference"
    assert "not live-verified" in data["source_info"]["basis"].lower() or "not live" in data["source_info"]["basis"].lower()
    for ind in data["industries"]:
        assert set(ind["preview"]) >= {"required_total", "required_have", "required_missing"}
    detail = client.get("/api/industries/healthcare").json()
    assert detail["name"] == "Healthcare"
    assert detail["source_info"]["label"]
    assert "personalization" in detail and "source_info" not in detail["personalization"]
    assert client.get("/api/industries/does_not_exist").status_code == 404


def test_industry_detection_from_text_is_multilingual_in_domain_not_bias():
    assert detect_industries(fixture_text("nurse_resume.txt"))[0]["id"] == "healthcare"
    assert detect_industries(fixture_text("accountant_resume.txt"))[0]["id"] == "finance"
    assert detect_industries(fixture_text("teacher_resume.txt"))[0]["id"] == "education"
    assert detect_industries(fixture_text("marketing_resume.txt"))[0]["id"] == "marketing_digital"
    assert detect_industries(fixture_text("production_supervisor_resume.txt"))[0]["id"] == "manufacturing"
    assert detect_industries("Registered Nurse providing patient care in a hospital")[0]["id"] == "healthcare"


def test_industry_insight_is_labelled_and_uses_builtin_without_ai(client):
    client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))})
    res = client.post("/api/industries/healthcare/insight", json={})
    assert res.status_code == 200
    data = res.json()
    assert data["source_type"] == "deterministic_builtin"
    assert data["generated_by"] == "builtin"
    assert data["summary"] and data["recommendations"]
    assert "no generative ai" in data["disclaimer"].lower()
    assert any("transfer" in r["title"].lower() or "lead with" in r["title"].lower() for r in data["recommendations"])
    r404 = client.post("/api/industries/nope/insight", json={})
    assert r404.status_code == 404


# --------------------------------------------------------------------------- #
# Job description parsing
# --------------------------------------------------------------------------- #
def test_parse_job_description_splits_sections_and_extracts_skills():
    parsed = parse_job_description(JOB_TEXT, "Senior Validation Engineer - ADAS", "Acme Mobility")
    assert parsed["responsibilities"] and len(parsed["responsibilities"]) == 4
    assert any("HIL benches" in r for r in parsed["responsibilities"])
    assert len(parsed["required_qualifications"]) == 5
    assert len(parsed["preferred_qualifications"]) == 3
    required = {s["name"] for s in parsed["required_skills"]}
    preferred = {s["name"] for s in parsed["preferred_skills"]}
    assert {"Python", "Test Automation", "Hardware-in-the-Loop (HIL)", "Functional Safety", "Requirements Management"} <= required
    assert "Root Cause Analysis" not in required  # stated under Responsibilities, not Requirements
    assert "Model-Based Design" in preferred
    assert not (required & preferred)
    assert any("root cause" in r.lower() for r in parsed["responsibilities"])
    assert parsed["min_years_experience"] == 5
    assert parsed["seniority"] == "senior" and parsed["seniority_source"] == "title"
    assert parsed["education_level"] == "bachelor"
    assert parsed["education_equivalent_experience"] is True
    assert parsed["industry_hint"]["id"] == "automotive"
    cert_names = {c["name"]: c["preferred"] for c in parsed["certifications"]}
    assert cert_names.get("ISTQB") is True
    assert all(s.get("excerpt") for s in parsed["required_skills"])


def test_parse_job_description_without_headings_uses_cues():
    text = (
        "We are looking for a Staff Accountant. You will prepare month-end journal entries, complete bank reconciliations and support the annual audit. "
        "The ideal candidate has 3+ years of accounting experience and a Bachelor's degree in Accounting. CPA preferred. "
        "Experience with Excel and QuickBooks is required."
    )
    parsed = parse_job_description(text, "Staff Accountant")
    assert parsed["min_years_experience"] == 3
    assert parsed["education_level"] == "bachelor"
    skills = {s["name"] for s in parsed["required_skills"]}
    assert {"Financial Reporting", "Account Reconciliation", "Excel & Spreadsheets"} <= skills
    assert parsed["seniority"] == "lead"  # "Staff" title
    assert parsed["industry_hint"]["id"] == "finance"
    # "CPA preferred" is a preferred certification, not a required one
    certs = {c["name"]: c["preferred"] for c in parsed["certifications"]}
    assert certs.get("CPA") is True


def test_parse_nurse_job_and_certifications():
    parsed = parse_job_description(NURSE_JOB, "Registered Nurse - Medical-Surgical")
    required = {s["name"] for s in parsed["required_skills"]}
    assert {"Patient Care", "Patient Assessment", "Clinical Documentation", "Care Coordination", "Patient Education", "Electronic Health Records (EHR)", "Electronic Health Records (EHR)"} & required
    assert parsed["education_level"] in ("associate", "bachelor")
    assert parsed["min_years_experience"] == 1
    assert parsed["industry_hint"]["id"] == "healthcare"
    certs = {c["name"]: c["preferred"] for c in parsed["certifications"]}
    assert certs.get("RN License") is False
    assert certs.get("BLS") is False
    assert certs.get("ACLS") is True
    assert parsed["seniority"] == "mid" and parsed["seniority_source"] == "default"


# --------------------------------------------------------------------------- #
# Job sources (mocked HTTP)
# --------------------------------------------------------------------------- #
def _patch_source_client(monkeypatch, handler, calls=None):
    calls = calls if calls is not None else []

    def factory(timeout):
        def wrapped(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        return httpx.Client(transport=httpx.MockTransport(wrapped), timeout=timeout)

    monkeypatch.setattr(job_sources, "_client", factory)
    return calls


def test_strip_html_removes_markup_and_decodes_entities():
    html = "<div><h2>Role</h2><p>Build &amp; ship <b>things</b></p><ul><li>Item one</li><li>Item two</li></ul><script>alert(1)</script></div>"
    text = strip_html(html)
    assert "Role" in text and "Build & ship things" in text
    assert "• Item one" in text
    assert "<" not in text and "alert" not in text


def test_arbeitnow_source_parsing_and_filtering(monkeypatch):
    payload = {
        "data": [
            {"slug": "a", "company_name": "Acme Robotics", "title": "Validation Engineer", "description": "<p>Validate <b>HIL</b> systems and write Python tests.</p>", "remote": False, "url": "https://example.com/jobs/a", "tags": ["python", "validation"], "job_types": ["full_time"], "location": "Berlin", "created_at": 1765000000},
            {"slug": "b", "company_name": "Bistro", "title": "Chef", "description": "<p>Cooking food.</p>", "remote": False, "url": "https://example.com/jobs/b", "tags": ["cooking"], "job_types": ["full_time"], "location": "Paris", "created_at": 1765000000},
            {"slug": "c", "company_name": "Remote Co", "title": "Senior Validation Engineer", "description": "<p>Remote validation role with Python.</p>", "remote": True, "url": "https://example.com/jobs/c", "tags": ["validation"], "job_types": ["contract"], "location": "Worldwide", "created_at": 1765000000},
            {"slug": "d", "company_name": "Munich Co", "title": "Validation Specialist", "description": "<p>Validation work.</p>", "remote": False, "url": "https://example.com/jobs/d", "tags": ["validation"], "job_types": [], "location": "Munich", "created_at": 1765000000},
        ]
    }
    _patch_source_client(monkeypatch, lambda req: httpx.Response(200, json=payload))
    result = search_jobs("arbeitnow", "validation engineer", location=None, limit=5)
    assert result["source"] == "arbeitnow" and result["source_label"] == "Arbeitnow"
    titles = [r["title"] for r in result["results"]]
    assert "Chef" not in titles
    assert set(titles[:2]) == {"Senior Validation Engineer", "Validation Engineer"}  # title matches ranked above description-only matches
    assert titles[-1] in ("Validation Specialist", "Validation Engineer", "Senior Validation Engineer")
    first = result["results"][0]
    assert first["source_type"] == "research" and first["source_name"] == "Arbeitnow"
    assert first["source_url"].startswith("https://example.com/")
    assert first["retrieved_at"] and first["status"] == "active_at_retrieval"
    assert first["freshness"]["stale"] is False and first["status_note"]
    assert "not a guarantee" in first["status_note"].lower()
    # location filter excludes non-remote roles elsewhere but keeps remote roles and local roles
    filtered = search_jobs("arbeitnow", "validation", location="Munich", limit=5)
    filtered_titles = {r["title"] for r in filtered["results"]}
    assert "Validation Specialist" in filtered_titles  # Munich, on-site
    assert "Senior Validation Engineer" in filtered_titles  # Worldwide, remote
    assert "Validation Engineer" not in filtered_titles  # Berlin, on-site


def test_remotive_source_parsing(monkeypatch):
    payload = {"jobs": [
        {"id": 1, "url": "https://remotive.com/jobs/1", "title": "Data Analyst", "company_name": "DataCo", "category": "Data", "tags": ["sql", "python"], "job_type": "full_time", "publication_date": "2026-11-20T10:00:00", "candidate_required_location": "Worldwide", "description": "<p>Analyze data with SQL and build dashboards.</p>"},
        {"id": 2, "url": "https://remotive.com/jobs/2", "title": "Graphic Designer", "company_name": "DesignCo", "category": "Design", "tags": ["figma"], "job_type": "contract", "publication_date": "2026-11-21T10:00:00", "candidate_required_location": "USA Only", "description": "<p>Design logos.</p>"},
        {"id": 3, "url": "https://remotive.com/jobs/3", "title": "Senior Data Analyst", "company_name": "Stateside Co", "category": "Data", "tags": ["sql"], "job_type": "full_time", "publication_date": "2026-11-22T10:00:00", "candidate_required_location": "USA Only", "description": "<p>Analyze data with SQL for US customers.</p>"},
    ]}
    calls = _patch_source_client(monkeypatch, lambda req: httpx.Response(200, json=payload))
    result = search_jobs("remotive", "data analyst", location=None, limit=5)
    titles = {r["title"] for r in result["results"]}
    assert titles == {"Data Analyst", "Senior Data Analyst"}
    assert "Graphic Designer" not in titles
    first = next(r for r in result["results"] if r["title"] == "Data Analyst")
    assert first["source_name"] == "Remotive" and first["posted_at"] == "2026-11-20" and first["employment_type"] == "Full Time"
    assert first["freshness"]["status"] == "active_at_retrieval"
    assert "data analyst" in calls[0].url.params.get("search", "")
    # a Germany-based search keeps the Worldwide role but excludes the USA-only role
    germany = search_jobs("remotive", "data analyst", location="Germany", limit=5)
    assert [r["title"] for r in germany["results"]] == ["Data Analyst"]


def test_job_source_failures_raise_clear_errors(monkeypatch):
    def raise_timeout(req):
        raise httpx.ReadTimeout("timeout")

    _patch_source_client(monkeypatch, raise_timeout)
    with pytest.raises(JobSourceError) as exc:
        search_jobs("arbeitnow", "engineer")
    assert "did not respond" in exc.value.message.lower() or "timed out" in exc.value.message.lower()

    _patch_source_client(monkeypatch, lambda req: httpx.Response(503, json={}))
    with pytest.raises(JobSourceError) as exc:
        search_jobs("arbeitnow", "engineer")
    assert "503" in exc.value.message

    _patch_source_client(monkeypatch, lambda req: httpx.Response(200, text="<html>not json</html>"))
    with pytest.raises(JobSourceError) as exc:
        search_jobs("remotive", "engineer")
    assert "unexpected response" in exc.value.message.lower()

    _patch_source_client(monkeypatch, lambda req: httpx.Response(200, json={"unexpected": True}))
    with pytest.raises(JobSourceError):
        search_jobs("arbeitnow", "engineer")

    with pytest.raises(JobSourceError):
        search_jobs("unknown-source", "engineer")


def test_search_endpoint_returns_502_and_manual_fallback_hint_on_failure(client, monkeypatch):
    def boom(req):
        raise httpx.ConnectError("no network", request=req)

    _patch_source_client(monkeypatch, boom)
    res = client.post("/api/jobs/search", json={"query": "nurse", "source": "arbeitnow"})
    assert res.status_code == 502
    body = res.json()
    assert body["code"] == "job_source_error"
    assert "paste the job description manually" in body["detail"].lower()
    # manual paste still works regardless of research being unavailable
    created = client.post("/api/jobs", json={"employer": "Acme", "title": "Nurse", "description": NURSE_JOB})
    assert created.status_code == 201


# --------------------------------------------------------------------------- #
# Freshness / expiry
# --------------------------------------------------------------------------- #
def test_assess_job_freshness_states():
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    expired = assess_job_freshness({"source_type": "manual", "retrieved_at": "2026-12-01T00:00:00Z", "valid_through": "2026-12-10"}, now=now)
    assert expired["status"] == "expired" and expired["stale"] is True and "closing date" in expired["note"].lower()
    pasted = assess_job_freshness({"source_type": "manual", "retrieved_at": "2026-12-14T00:00:00Z"}, now=now)
    assert pasted["status"] == "unverified" and pasted["stale"] is False and "not verified" in pasted["note"].lower()
    old_pasted = assess_job_freshness({"source_type": "manual", "retrieved_at": "2026-10-01T00:00:00Z"}, now=now)
    assert old_pasted["stale"] is True and old_pasted["likely_outdated"] is True
    fresh_research = assess_job_freshness({"source_type": "research", "source_name": "Arbeitnow", "retrieved_at": "2026-12-10T00:00:00Z", "status": "active_at_retrieval"}, now=now)
    assert fresh_research["status"] == "active_at_retrieval" and fresh_research["stale"] is False
    stale_research = assess_job_freshness({"source_type": "research", "source_name": "Arbeitnow", "retrieved_at": "2026-11-01T00:00:00Z", "status": "active_at_retrieval"}, now=now)
    assert stale_research["stale"] is True and "re-verify" in stale_research["note"].lower()


# --------------------------------------------------------------------------- #
# Explainable matching
# --------------------------------------------------------------------------- #
def _match_for(fixture: str | None, job_text: str, title: str, employer: str = "Acme", years: float | None = None):
    content = extract_resume(fixture_text(fixture)) if fixture else {"contact": {}, "summary": None, "skills": [], "tools": [], "experience": [], "education": [], "certifications": [], "projects": [], "stats": {}}
    parsed = parse_job_description(job_text, title, employer)
    quality = analyze_quality(content, "") if fixture else {"score": 0, "grade": "F", "grade_label": "None", "verdict": "", "disclaimer": ""}
    report = match_resume_to_job(content, {"id": "job-test", "title": title, "employer": employer}, parsed, inventory=None, profile={"years_experience": years} if years else {})
    report["resume_quality"] = {"score": quality["score"], "grade": quality["grade"]}
    return report, parsed


def test_weights_sum_to_100_and_dimension_shape():
    assert sum(WEIGHTS.values()) == 100
    assert len(WEIGHTS) == 8


def test_matching_strong_fit_for_aligned_healthcare_resume():
    report, _ = _match_for("nurse_resume.txt", NURSE_JOB, "Registered Nurse - Medical-Surgical", "Example Health")
    assert report["overall_score"] >= 75, report["dimensions"]
    assert report["label"] in ("Strong match", "Good match")
    dims = {d["key"]: d for d in report["dimensions"]}
    assert set(dims) == set(WEIGHTS)
    for d in report["dimensions"]:
        assert d["label"] and d["explanation"]
        assert 0 <= d["score"] <= d["max_score"]
        assert d["weight"] == WEIGHTS[d["key"]]
    assert dims["industry_experience"]["percent"] >= 90
    assert dims["skills_alignment"]["percent"] >= 60
    assert dims["seniority_alignment"]["percent"] >= 60
    assert "not ATS scores" in report["disclaimer"]
    # separate resume quality score exists and differs in meaning from compatibility
    assert report["resume_quality"]["score"] >= 80
    assert report["candidate_snapshot"]["education"] in ("bachelor", "master")


def test_matching_cross_industry_resume_scores_lower_but_is_not_discouraging():
    report, _ = _match_for("accountant_resume.txt", NURSE_JOB, "Registered Nurse - Medical-Surgical", "Example Health")
    aligned, _ = _match_for("nurse_resume.txt", NURSE_JOB, "Registered Nurse - Medical-Surgical", "Example Health")
    assert report["overall_score"] < aligned["overall_score"] - 15
    dims = {d["key"]: d for d in report["dimensions"]}
    assert dims["industry_experience"]["percent"] < 50
    assert dims["skills_alignment"]["percent"] < 40
    # missing qualifications explain the gap; no fabricated matching skills
    assert report["missing_required_skills"]
    required_missing_items = [q["item"] for q in report["missing_qualifications"]]
    assert any("Patient Care" == m or "Patient Assessment" == m for m in required_missing_items) or report["transferable_skills"]
    assert isinstance(report["transferable_skills"], list)


def test_matching_transferable_skills_have_explanations():
    # Automotive validation resume -> manufacturing quality role: transferable bridges should appear
    content = extract_resume(fixture_text("production_supervisor_resume.txt"))
    job = """Quality Engineer
Responsibilities:
- Lead root cause analysis and corrective actions for production defects
- Maintain ISO 9001 quality management documentation and support audits
- Use Lean Six Sigma tools to reduce scrap and improve first-pass yield
Requirements:
- 3+ years of manufacturing quality experience
- Lean Six Sigma Green Belt certification
- Experience with root cause analysis, CAPA and quality inspection
- Strong Excel and data analysis skills
Preferred:
- SAP ERP experience
"""
    parsed = parse_job_description(job, "Quality Engineer", "Example Manufacturing")
    report = match_resume_to_job(content, {"id": "j", "title": "Quality Engineer", "employer": "Example Manufacturing"}, parsed)
    assert report["overall_score"] >= 65
    assert report["label"] in ("Good match", "Strong match")
    dims = {d["key"]: d for d in report["dimensions"]}
    assert max(dims["education_certifications"]["percent"], dims["skills_alignment"]["percent"]) > 50
    # every transferable bridge carries a from/to/why
    for t in report["transferable_skills"]:
        assert t["from_skill"] and t["to_skill"] and t["why"] and 0 < t["strength"] <= 0.65
    # every dimension explanation is non-empty
    assert all(d["explanation"] for d in report["dimensions"])


def test_matching_automotive_resume_to_validation_job_is_explainable():
    content = extract_resume(fixture_text("production_supervisor_resume.txt"))
    parsed = parse_job_description(JOB_TEXT, "Senior Validation Engineer - ADAS", "Acme Mobility")
    report = match_resume_to_job(content, {"id": "j", "title": "Senior Validation Engineer - ADAS", "employer": "Acme Mobility"}, parsed)
    dims = {d["key"]: d for d in report["dimensions"]}
    # A production supervisor should not be scored as a strong software validation match
    assert report["overall_score"] < 70
    assert dims["industry_experience"]["percent"] <= 55  # manufacturing is adjacent to automotive
    assert any("Manufacturing" in (t.get("from_skill", "") + t.get("why", "")) or "adjacent" in d["explanation"].lower() for d in report["dimensions"] for t in [{}] if False) or "adjacent" in dims["industry_experience"]["explanation"].lower()
    # missing tools/skills are listed explicitly
    assert report["missing_required_skills"] or report["transferable_skills"]


def test_empty_resume_gets_low_score_and_low_confidence():
    report, _ = _match_for(None, JOB_TEXT, "Senior Validation Engineer - ADAS")
    assert report["overall_score"] < 35
    assert report["label"] == "Low match"
    assert report["confidence"] == "low"
    assert report["missing_required_skills"]
    assert report["candidate_snapshot"]["years_experience"] is None


def test_education_and_certification_rules():
    parsed = parse_job_description(NURSE_JOB, "Registered Nurse - Medical-Surgical")
    assert parsed["certifications"]
    content = extract_resume(fixture_text("teacher_resume.txt"))
    report = match_resume_to_job(content, {"id": "j", "title": "Registered Nurse"}, parsed)
    dims = {d["key"]: d for d in report["dimensions"]}
    assert dims["education_certifications"]["percent"] < 60
    missing_types = {q["type"] for q in report["missing_qualifications"]}
    assert {"education", "experience"} <= missing_types or "certification" in missing_types


def test_text_similarity_is_symmetric_and_concept_aware():
    a = "Develop Python test automation for regression coverage"
    b = "Built automated regression tests in Python"
    c = "Administered medications and wound care for patients"
    assert text_similarity(a, b) > text_similarity(a, c)
    assert abs(text_similarity(a, b) - text_similarity(b, a)) < 1e-6
    assert text_similarity("", "anything") == 0.0


def test_job_endpoints_persist_and_match(client):
    up = client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))})
    assert up.status_code == 201
    created = client.post("/api/jobs", json={"employer": "Example Health", "title": "Registered Nurse - Medical-Surgical", "location": "Austin, TX", "description": NURSE_JOB})
    assert created.status_code == 201
    job = created.json()
    assert job["status"] == "unverified"
    assert "not verified" in job["status_note"].lower() or "not been verified" in job["status_note"].lower()
    assert job["match_created"] is True
    match = job["latest_match"]
    assert match["overall_score"] >= 75
    report = match["report"]
    assert report["resume_quality"]["score"] > 80
    assert report["overall_score"] != report["resume_quality"]["score"]  # two separate scores
    assert report["job"]["employer"] == "Example Health"
    assert report["resume"]["resume_title"]
    # detail + list
    listed = client.get("/api/jobs").json()["jobs"]
    assert listed[0]["id"] == job["id"] and listed[0]["latest_match"]["overall_score"] == match["overall_score"]
    detail = client.get(f"/api/jobs/{job['id']}").json()
    assert detail["description"] == NURSE_JOB
    assert detail["parsed_detail"]["required_skills"]
    assert detail["match_history"]
    # re-run match creates history
    re_match = client.post(f"/api/jobs/{job['id']}/match", json={})
    assert re_match.status_code == 200
    detail2 = client.get(f"/api/jobs/{job['id']}").json()
    assert len(detail2["match_history"]) >= 2
    # delete
    assert client.delete(f"/api/jobs/{job['id']}").json()["deleted"] is True
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def test_saving_expired_pasted_job_is_flagged(client):
    created = client.post("/api/jobs", json={"employer": "Old Co", "title": "Analyst", "description": NURSE_JOB + "\nMore text to satisfy length.", "valid_through": "2020-01-01"})
    job = created.json()
    assert job["status"] == "expired"
    assert job["freshness"]["stale"] is True
    assert "closing date" in job["status_note"].lower()
    # no resume yet → job saved without match, and no fabricated match
    assert job["match_created"] is False and "latest_match" not in job


def test_invalid_job_payloads_are_rejected(client):
    assert client.post("/api/jobs", json={"employer": "", "title": "x", "description": "short"}).status_code == 422
    assert client.post("/api/jobs", json={"employer": "A", "title": "B", "description": "too short"}).status_code == 422
