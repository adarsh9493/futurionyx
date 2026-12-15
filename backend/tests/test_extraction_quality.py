"""Structured extraction, evidence classification and resume quality tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.resume.extractor import extract_resume, segment_sections
from app.services.resume.quality import analyze_quality, grade_for
from app.services.resume.taxonomy import extract_metrics, find_skills, resolve_skill

from conftest import fixture_text, make_pdf_from_text, real_resume_path

SYNTHETIC = ["nurse_resume.txt", "accountant_resume.txt", "teacher_resume.txt", "marketing_resume.txt", "production_supervisor_resume.txt"]

SECTOR_SKILLS = {
    "nurse_resume.txt": ["Automotive Systems", "Test Automation", "Hardware-in-the-Loop (HIL)", "Software Development", "Kubernetes & Containers", "Financial Reporting"],
    "accountant_resume.txt": ["Patient Care", "Classroom Instruction", "Automotive Systems", "Embedded Systems", "Digital Marketing"],
    "teacher_resume.txt": ["Patient Care", "Account Reconciliation", "Automotive Systems", "Test Automation", "Email Marketing"],
    "marketing_resume.txt": ["Patient Care", "Classroom Instruction", "Automotive Systems", "Test Automation", "Account Reconciliation"],
    # the supervisor resume explicitly works at an automotive parts manufacturer, so "Automotive Systems" is legitimate evidence there
    "production_supervisor_resume.txt": ["Patient Care", "Classroom Instruction", "Financial Reporting", "Digital Marketing", "Software Testing"],
}


@pytest.mark.parametrize("fixture", SYNTHETIC)
def test_synthetic_resumes_extract_with_evidence(fixture: str):
    text = fixture_text(fixture)
    ex = extract_resume(text)
    # contact
    for field in ("name", "email", "phone", "linkedin", "location"):
        assert ex["contact"][field]["verification_status"] == "explicit", field
        assert ex["contact"][field]["value"]
        assert ex["contact"][field]["evidence"]
    # summary
    assert ex["summary"] and ex["summary"]["text"]
    assert ex["summary"]["source_section"] == "Summary"
    # experience
    assert ex["stats"]["role_count"] == 2
    for role in ex["experience"]:
        assert role["employer"] and role["title"] and role["start_date"] and role["end_date"]
        assert role["verification_status"] == "explicit"
        assert role["confidence"] >= 0.85
        assert role["bullets"]
        for bullet in role["bullets"]:
            assert bullet["text"] in text.replace("\n", " ") or bullet["text"][:40] in text
            assert bullet["source_excerpt"]
    assert ex["education"]
    assert ex["certifications"]
    # skills carry provenance and correct classification
    listed = [s for s in ex["skills"] + ex["tools"] if s["origin"] == "listed"]
    assert len(listed) >= 6
    for skill in listed:
        assert skill["verification_status"] == "explicit"
        assert skill["source_section"] and skill["source_excerpt"]
        assert skill["confidence"] >= 0.85
    inferred = [s for s in ex["skills"] + ex["tools"] if s["origin"] == "inferred_from_experience"]
    for skill in inferred:
        assert skill["verification_status"] == "inferred"
        assert skill["source_excerpt"]
        assert skill["confidence"] < 0.9


@pytest.mark.parametrize("fixture", SYNTHETIC)
def test_extraction_is_industry_agnostic(fixture: str):
    """A resume from one industry must not be polluted with another industry's skills."""
    ex = extract_resume(fixture_text(fixture))
    names = {s["name"] for s in ex["skills"] + ex["tools"]} | {s["canonical"] for s in ex["skills"] + ex["tools"] if s.get("canonical")}
    leaked = [s for s in SECTOR_SKILLS[fixture] if s in names]
    assert leaked == [], f"{fixture} unexpectedly contains {leaked}"


def test_sector_specific_fields_extracted_correctly():
    nurse = extract_resume(fixture_text("nurse_resume.txt"))
    assert nurse["experience"][0]["title"] == "Registered Nurse, Medical-Surgical Unit"
    assert nurse["experience"][0]["employer"] == "St. Example Regional Hospital"
    assert nurse["experience"][0]["location"] == "Austin, TX"
    assert nurse["contact"]["location"]["value"] == "Austin, TX"
    assert any(c["name"] == "Registered Nurse License" and c["issuer"] == "Texas Board of Nursing" for c in nurse["certifications"])
    assert any(s["name"] == "Patient Assessment" and s["category"] == "Clinical Care" and s["origin"] == "listed" for s in nurse["skills"])

    accountant = extract_resume(fixture_text("accountant_resume.txt"))
    tool_names = [s["name"] for s in accountant["tools"] if s["origin"] == "listed"]
    assert "QuickBooks" in tool_names
    assert "Excel (Pivot Tables, VLOOKUP)" in tool_names  # commas inside parentheses must not split the item
    assert any(c["name"] == "Certified Public Accountant (CPA)" for c in accountant["certifications"])

    teacher = extract_resume(fixture_text("teacher_resume.txt"))
    assert teacher["education"][0]["degree"] == "M.Ed. in Curriculum and Instruction"
    assert teacher["education"][0]["institution"] == "Example University"
    assert teacher["experience"][0]["title"] == "4th Grade Teacher"

    supervisor = extract_resume(fixture_text("production_supervisor_resume.txt"))
    # duplicate skill entries in the source are listed once
    excel_like = [s for s in supervisor["skills"] + supervisor["tools"] if s["name"].lower() == "microsoft excel"]
    assert len(excel_like) == 1
    assert supervisor["stats"]["total_experience_years"] > 9


def test_real_resume_extraction():
    path = real_resume_path()
    if not path.exists():
        pytest.skip("Real-world test resume not present in this environment")
    import pymupdf

    doc = pymupdf.open(str(path))
    text = "\n".join(page.get_text("text") for page in doc)
    ex = extract_resume(text)
    # generic assertions only — no personal details hardcoded in the application
    assert ex["stats"]["role_count"] == 3
    assert ex["stats"]["bullet_count"] >= 25
    assert ex["stats"]["total_experience_years"] and ex["stats"]["total_experience_years"] > 5
    first = ex["experience"][0]
    assert first["employer"] and first["title"] and first["start_date"] == "Feb 2021" and first["is_current"]
    assert len(first["assignments"]) == 3
    assert sum(len(r["assignments"]) for r in ex["experience"]) == 3
    # sub-role assignment bullets are preserved with their assignment label
    assigned = [b for b in first["bullets"] if b["assignment"]]
    assert len(assigned) == len(first["bullets"])
    assert ex["education"] and len(ex["education"]) == 3
    assert ex["contact"]["email"]["value"] and ex["contact"]["phone"]["value"] and ex["contact"]["linkedin"]["value"]
    # every bullet has evidence and every inferred skill is marked as inferred
    for role in ex["experience"]:
        for bullet in role["bullets"]:
            assert bullet["source_excerpt"]
            assert bullet["has_metric"] == bool(bullet["metric_texts"])
    assert any(s["verification_status"] == "inferred" for s in ex["skills"] + ex["tools"])
    assert "certifications" in ex["missing_sections"] and "projects" in ex["missing_sections"]
    # the resume must survive JSON serialisation for persistence
    json.dumps(ex)


def test_missing_sections_and_unknown_format_are_flagged():
    sparse = "JANE DOE\njane@example.com\n\nPROFESSIONAL EXPERIENCE\nSome role at Acme Corp\nDid various things.\n"
    ex = extract_resume(sparse)
    for section in ("summary", "skills", "education", "certifications", "projects"):
        assert section in ex["missing_sections"]
    assert ex["experience"][0]["verification_status"] == "needs_confirmation"
    assert ex["experience"][0]["confidence"] < 0.7
    assert ex["extraction_notes"]


def test_weakly_formatted_experience_uses_confirmation_not_invention():
    text = (
        "JANE DOE\njane@example.com\n\nWORK EXPERIENCE\n"
        "• Answered customer calls and resolved complaints for a retail store.\n"
        "• Restocked shelves and trained two new team members.\n"
    )
    ex = extract_resume(text)
    assert ex["stats"]["role_count"] >= 1
    role = ex["experience"][0]
    assert role["verification_status"] == "needs_confirmation"
    assert role["employer"] in (None, "Unspecified employer")
    assert len(role["bullets"]) == 2


def test_inline_heading_and_additional_sections():
    text = (
        "JANE DOE\njane@example.com\n\nPROFESSIONAL SUMMARY   Operations coordinator with five years of scheduling experience.\n\n"
        "WORK EXPERIENCE\nAcme Logistics LLC – Denver, CO\nJan 2020 – Present\nOperations Coordinator\n• Scheduled 40 weekly deliveries.\n\n"
        "AWARDS\nEmployee of the Quarter (2022)\n\nLANGUAGES\nEnglish, Spanish\n"
    )
    segmented = segment_sections(text)
    canon = [s["canonical"] for s in segmented["sections"]]
    assert canon == ["summary", "experience"]
    ex = extract_resume(text)
    assert ex["summary"]["text"].startswith("Operations coordinator")
    headings = [a["heading"] for a in ex["additional_sections"]]
    assert "AWARDS" in headings and "LANGUAGES" in headings


def test_skill_inference_from_experience_evidence_is_marked_inferred():
    text = (
        "JANE DOE\njane@example.com\n\nPROFESSIONAL SUMMARY\nStore manager focused on customer service and team development.\n\n"
        "WORK EXPERIENCE\nAcme Retail Inc. – Dallas, TX\nJan 2019 – Present\nStore Manager\n"
        "• Performed root cause analysis on inventory shrinkage and trained 12 associates on new procedures.\n• Automated weekly scheduling reports in Excel.\n\n"
        "EDUCATION\nB.A. in Business – Example University, Dallas, TX\n2018\n"
    )
    ex = extract_resume(text)
    inferred = {s["name"]: s for s in ex["skills"] + ex["tools"] if s["origin"] == "inferred_from_experience"}
    assert "Root Cause Analysis" in inferred
    assert inferred["Root Cause Analysis"]["verification_status"] == "inferred"
    assert "inventory shrinkage" in inferred["Root Cause Analysis"]["source_excerpt"]
    listed_names = {s["name"] for s in ex["skills"] + ex["tools"] if s["origin"] == "listed"}
    assert "Root Cause Analysis" not in listed_names


def test_taxonomy_resolution_uses_exact_and_longest_alias():
    assert resolve_skill("Python Test Automation") == "Test Automation"
    assert resolve_skill("ISO 26262 Functional Safety Awareness") == "Functional Safety"
    assert resolve_skill("CAN") == "Automotive Systems"
    assert resolve_skill("GitHub Copilot") == "AI Agent Workflows"
    assert resolve_skill("Data-Driven Testing (DDT)") == "Test Automation"
    assert resolve_skill("Epic") == "Electronic Health Records (EHR)"
    assert resolve_skill("something entirely unknown xyz") is None


def test_metric_detection_avoids_product_names():
    assert extract_metrics("Led validation across 5 vehicle programs")
    assert extract_metrics("Reduced cycle time by 30% and saved $45K")
    assert not extract_metrics("Worked on the F-150 Lightning platform")
    assert "14-member" in " ".join(extract_metrics("Led a distributed 14-member engineering team"))


# --------------------------------------------------------------------------- #
# Quality
# --------------------------------------------------------------------------- #
def test_quality_report_structure_and_bounds():
    text = fixture_text("nurse_resume.txt")
    q = analyze_quality(extract_resume(text), text)
    assert 0 <= q["score"] <= 100
    assert q["grade"] and q["grade_label"]
    assert len(q["dimensions"]) == 9
    assert sum(d["max_score"] for d in q["dimensions"]) == 100
    assert abs(sum(d["score"] for d in q["dimensions"]) - q["score"]) < 0.2
    for dim in q["dimensions"]:
        assert 0 <= dim["score"] <= dim["max_score"]
        assert dim["summary"]
        for finding in dim["findings"]:
            assert finding["severity"] in ("critical", "warning", "info", "strength")
            assert finding["message"] and finding["recommendation"]
    assert "not ATS scores" in q["disclaimer"]
    assert isinstance(q["priority_actions"], list)
    # weak resumes must produce prioritized actions
    weak_text = "JANE DOE\n\nWORK EXPERIENCE\nSome Co\nAnalyst\n• Handled various tasks in order to help the team.\n"
    weak_q = analyze_quality(extract_resume(weak_text), weak_text)
    assert weak_q["priority_actions"] and weak_q["priority_actions"][0]["action"] and weak_q["priority_actions"][0]["severity"]


def test_quality_rewards_quantified_evidence():
    strong_text = fixture_text("accountant_resume.txt")
    weak_text = (
        "JANE DOE\n\nSUMMARY\nHard worker who does accounting tasks and helps the team.\n\n"
        "SKILLS\nAccounting, Excel\n\nWORK EXPERIENCE\nSome Company\n"
        "Accountant\n"
        "• Responsible for various tasks in the accounting department in order to help the team with reporting.\n"
        "• Helped with a variety of duties as well as month end things and was responsible for filing.\n"
    )
    strong = analyze_quality(extract_resume(strong_text), strong_text)
    weak = analyze_quality(extract_resume(weak_text), weak_text)
    assert strong["score"] > weak["score"] + 20
    weak_dims = {d["key"]: d for d in weak["dimensions"]}
    assert weak_dims["impact_quantification"]["score"] < 5
    assert weak_dims["experience_structure"]["score"] < weak_dims["experience_structure"]["max_score"]
    assert any("measurable" in f["message"].lower() or "quantified" in f["message"].lower() for f in weak_dims["impact_quantification"]["findings"])
    # the weak bullet gets a rewrite suggestion through deterministic logic
    assert weak_dims["action_verbs"]["score"] < weak_dims["action_verbs"]["max_score"]


def test_quality_real_resume_identifies_impact_gap():
    path = real_resume_path()
    if not path.exists():
        pytest.skip("Real-world test resume not present")
    import pymupdf

    text = "\n".join(page.get_text("text") for page in pymupdf.open(str(path)))
    q = analyze_quality(extract_resume(text), text)
    dims = {d["key"]: d for d in q["dimensions"]}
    assert 55 <= q["score"] <= 88
    assert dims["impact_quantification"]["percent"] < 50
    assert dims["action_verbs"]["percent"] >= 80
    assert dims["experience_structure"]["percent"] >= 90
    assert any("measurable result" in f["message"].lower() for f in dims["impact_quantification"]["findings"])


def test_quality_grade_bands():
    assert grade_for(92)[0] == "A+"
    assert grade_for(70)[0] == "B"
    assert grade_for(10)[0] == "F"


def test_pdf_derived_resume_pipeline():
    data = make_pdf_from_text(fixture_text("teacher_resume.txt"))
    from app.services.documents.parsers import parse_document

    parsed = parse_document(data, "teacher.pdf")
    ex = extract_resume(parsed.text)
    q = analyze_quality(ex, parsed.text)
    assert ex["stats"]["role_count"] == 2
    assert q["score"] > 70
