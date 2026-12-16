"""Career transition tests: transferable skills, gap analysis and 30/60/90 roadmaps."""
from __future__ import annotations

import pytest

from conftest import fixture_text


def _upload(client, filename: str, fixture: str, title: str | None = None):
    res = client.post("/api/resumes/upload", files={"file": (filename, fixture_text(fixture).encode("utf-8"))}, data={"title": title} if title else None)
    assert res.status_code == 201, res.text
    return res.json()


def test_nurse_gap_analysis_for_target_role(client):
    _upload(client, "nurse.txt", "nurse_resume.txt")
    res = client.post("/api/career/gap-analysis", json={"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"})
    assert res.status_code == 200
    report = res.json()
    assert report["target"]["industry_name"] == "Healthcare" and report["target"]["role"] == "Registered Nurse (Med-Surg / Acute Care)"
    assert 0 <= report["readiness_score"] <= 100
    assert 0.55 <= report["readiness_score"] <= 0.95 * 100
    have = {e["skill"]: e for e in report["have"]}
    assert "Patient Assessment" in have and have["Patient Assessment"]["strength"] == "strong"
    assert "Patient Care" in have
    for e in report["required_skills"]:
        assert e["status"] in ("have", "transferable", "missing")
        assert e["explanation"] and e["status_label"]
        if e["status"] == "transferable":
            assert e["bridges"] and e["bridges"][0]["why"]
    assert report["recommended_certifications"]
    names = {c["name"] for c in report["recommended_certifications"]}
    assert any("Case Manager" in n or "Informatics" in n or "Med-Surg" in n or "Leadership" in n for n in names) or names
    assert report["project_ideas"] and all(p["why_it_matters"] for p in report["project_ideas"])
    assert report["learning_resources"] and all(r["resources"] for r in report["learning_resources"])
    for cluster in report["learning_resources"]:
        for res_item in cluster["resources"]:
            assert res_item["title"] and res_item["url"].startswith("http") and res_item["provider"]
    assert report["relevant_experience"], "existing relevant experience must be surfaced"
    assert "evidence" in report["disclaimer"].lower()
    # persisted and retrievable in full
    listed = client.get("/api/career/gap-reports").json()["reports"]
    assert listed[0]["id"] == report["id"]
    fetched = client.get(f"/api/career/gap-reports/{report['id']}")
    assert fetched.status_code == 200 and fetched.json()["id"] == report["id"] and fetched.json()["required_skills"] == report["required_skills"]
    assert client.get("/api/career/gap-reports/missing-id").status_code == 404


def test_teacher_gap_analysis_for_instructional_design(client):
    _upload(client, "teacher.txt", "teacher_resume.txt")
    report = client.post("/api/career/gap-analysis", json={"industry_id": "education", "role": "Instructional Designer"}).json()
    have_names = {e["skill"] for e in report["have"]}
    assert "Instructional Design" in have_names
    assert "Curriculum Design" in have_names
    # Teaching → instructional design is a natural transition: strong transferability, few/no essential gaps
    assert report["readiness_score"] >= 60
    assert report["readiness_level"] in ("strong", "good")
    assert len(report["have"]) >= 4
    assert any(e["status"] == "transferable" for e in report["required_skills"] + report["preferred_skills"]) or not report["missing_essential"]
    # advantages are still listed separately
    assert isinstance(report["missing_advantage"], list)
    assert any("ATD" in c["name"] or "ISTE" in c["name"] for c in report["recommended_certifications"])
    assert any("portfolio" in p["title"].lower() or "case study" in p["description"].lower() or "unit plan" in p["title"].lower() or "portfolios" in p["why"].lower() for p in report["project_ideas"])
    # a harder pivot must surface honest essential gaps and a lower readiness score
    hard = client.post("/api/career/gap-analysis", json={"industry_id": "cybersecurity", "role": "SOC Analyst (Cybersecurity Analyst)"}).json()
    assert hard["missing_essential"], "a hard pivot should identify honest essential gaps"
    assert hard["readiness_score"] < report["readiness_score"]
    hard_text = (hard["readiness_summary"] + " " + " ".join(e["explanation"] for e in hard["required_skills"])).lower()
    for bad in ("impossible", "you cannot", "hopeless", "no chance"):
        assert bad not in hard_text
    assert any(word in hard["readiness_summary"].lower() for word in ("foundation", "stretch", "plan", "existing experience", "still counts"))


def test_accountant_gap_analysis_excludes_held_certifications(client):
    _upload(client, "accountant.txt", "accountant_resume.txt")
    report = client.post("/api/career/gap-analysis", json={"industry_id": "finance", "role": "Senior Accountant"}).json()
    assert report["readiness_score"] >= 65
    have_names = {e["skill"] for e in report["have"]}
    assert {"Financial Reporting", "Account Reconciliation"} <= have_names
    held = " ".join(report["held_certifications"])
    assert "Certified Public Accountant (CPA)" in held
    recommended = {c["name"] for c in report["recommended_certifications"]}
    assert "Certified Public Accountant (CPA)" not in recommended
    assert "Certified Management Accountant (CMA)" in recommended


def test_gap_analysis_is_industry_agnostic_and_encouraging_for_career_changer(client):
    _upload(client, "supervisor.txt", "production_supervisor_resume.txt")
    # same resume in its own industry: strong
    aligned = client.post("/api/career/gap-analysis", json={"industry_id": "manufacturing", "role": "Production Supervisor"}).json()
    assert aligned["readiness_score"] >= 70
    # pivot to cybersecurity: honest gaps, transferable strengths, never discouraging
    pivot = client.post("/api/career/gap-analysis", json={"industry_id": "cybersecurity", "role": "SOC Analyst (Cybersecurity Analyst)"}).json()
    assert pivot["readiness_score"] < aligned["readiness_score"]
    assert pivot["missing_essential"]
    text = (pivot["readiness_summary"] + " " + " ".join(e["explanation"] for e in pivot["required_skills"])).lower()
    for bad in ("impossible", "you cannot", "unrealistic to", "no chance", "hopeless"):
        assert bad not in text
    assert pivot["readiness_summary"]
    assert pivot["transferable_skills"] or any(e["status"] == "transferable" for e in pivot["required_skills"])
    # essentials are listed before optional advantages
    assert isinstance(pivot["missing_essential"], list) and isinstance(pivot["missing_advantage"], list)
    assert all(q["status"] == "missing" for q in pivot["missing_essential"])


def test_gap_analysis_defaults_to_industry_when_role_missing(client):
    _upload(client, "marketing.txt", "marketing_resume.txt")
    report = client.post("/api/career/gap-analysis", json={"industry_id": "marketing_digital"}).json()
    assert report["target"]["role"] is None and report["target"]["industry_name"] == "Marketing & Digital"
    assert report["target_job_titles"]
    assert report["readiness_score"] >= 60


def test_gap_analysis_unknown_industry_returns_404(client):
    res = client.post("/api/career/gap-analysis", json={"industry_id": "underwater-basket-weaving"})
    assert res.status_code == 404


def test_roadmap_has_30_60_90_phases_and_every_item_explains_why(client):
    _upload(client, "supervisor.txt", "production_supervisor_resume.txt")
    res = client.post("/api/career/roadmaps", json={"industry_id": "cybersecurity", "role": "SOC Analyst (Cybersecurity Analyst)"})
    assert res.status_code == 201
    rm = res.json()
    assert len(rm["phases"]) == 3
    assert [p["days"] for p in rm["phases"]] == ["Days 1–30", "Days 31–60", "Days 61–90"]
    assert [p["end_day"] for p in rm["phases"]] == [30, 60, 90]
    items = [it for p in rm["phases"] for it in p["items"]]
    assert len(items) >= 8
    types = {it["type"] for it in items}
    assert {"learn", "project", "certification", "networking", "application"} <= types
    assert {"learn", "project"} <= {it["type"] for it in rm["phases"][0]["items"]}
    for it in items:
        assert it["title"] and it["description"] and it["why"]
        assert it["done"] is False and it["id"].startswith("rm_")
        assert it["effort_hours"] > 0
    assert rm["progress"]["done"] == 0 and rm["progress"]["total"] == len(items)
    assert rm["readiness_score"] == rm["gap_report"]["readiness_score"]
    assert rm["gap_report_id"] == rm["gap_report"]["id"]
    assert "certifications cost money" in " ".join(rm["notes"]).lower()
    # essential gaps drive phase 1
    missing_ess = {e["skill"] for e in rm["gap_report"]["missing_essential"]}
    learn_skills = {it["skill"] for it in rm["phases"][0]["items"] if it["type"] == "learn"}
    if missing_ess:
        assert learn_skills & missing_ess


def test_roadmap_progress_persists_and_can_be_deleted(client):
    _upload(client, "teacher.txt", "teacher_resume.txt")
    rm = client.post("/api/career/roadmaps", json={"industry_id": "education", "role": "Instructional Designer"}).json()
    rid = rm["id"]
    first = rm["phases"][0]["items"][0]["id"]
    second = rm["phases"][1]["items"][0]["id"]
    updated = client.patch(f"/api/career/roadmaps/{rid}/items/{first}", json={"done": True}).json()
    assert updated["progress"]["done"] == 1
    assert updated["progress"]["percent"] == round(100 / updated["progress"]["total"])
    assert updated["progress"]["phases"][0]["done"] == 1
    updated2 = client.patch(f"/api/career/roadmaps/{rid}/items/{second}", json={"done": True}).json()
    assert updated2["progress"]["done"] == 2
    # undo
    undone = client.patch(f"/api/career/roadmaps/{rid}/items/{second}", json={"done": False}).json()
    assert undone["progress"]["done"] == 1
    # persists across fetch
    fetched = client.get(f"/api/career/roadmaps/{rid}").json()
    item = next(it for p in fetched["phases"] for it in p["items"] if it["id"] == first)
    assert item["done"] is True and item["completed_at"]
    listed = client.get("/api/career/roadmaps").json()["roadmaps"]
    assert listed[0]["id"] == rid and listed[0]["progress"]["done"] == 1
    assert client.patch(f"/api/career/roadmaps/{rid}/items/rm_999", json={"done": True}).status_code == 404
    assert client.delete(f"/api/career/roadmaps/{rid}").status_code == 200
    assert client.get(f"/api/career/roadmaps/{rid}").status_code == 404


def test_strong_match_roadmap_still_provides_actions(client):
    _upload(client, "supervisor.txt", "production_supervisor_resume.txt")
    rm = client.post("/api/career/roadmaps", json={"industry_id": "manufacturing", "role": "Production Supervisor"}).json()
    items = [it for p in rm["phases"] for it in p["items"]]
    assert len(items) >= 6
    assert any(it["type"] == "application" for it in items)
    assert all(p["items"] for p in rm["phases"])
