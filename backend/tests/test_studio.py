"""Resume Studio tests: grounded rewrites, review workflow, revisions, AI guards and exports."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services.ai import providers
from app.services.documents.parsers import parse_document
from app.services.resume.extractor import extract_resume
from app.services.studio_service import _grounding_check, rewrite_bullet_deterministic, rewrite_summary_deterministic

from conftest import fixture_text

JOB_ADS = """Data / Healthcare Informatics Analyst
Requirements:
- 3+ years of experience with SQL, Python and dashboard development in Power BI or Tableau
- Experience with healthcare data, HIPAA compliance and electronic health record (EHR) reporting
- Strong data analysis and stakeholder communication skills
- Bachelor's degree in a quantitative or healthcare field
Preferred:
- Epic certification or clinical background
- Machine learning experience
"""


def _upload(client, filename="nurse.txt", fixture="nurse_resume.txt", title=None):
    res = client.post("/api/resumes/upload", files={"file": (filename, fixture_text(fixture).encode("utf-8"))}, data={"title": title} if title else None)
    assert res.status_code == 201, res.text
    return res.json()


# --------------------------------------------------------------------------- #
# Deterministic rewrite unit tests
# --------------------------------------------------------------------------- #
def test_deterministic_bullet_rewrites_preserve_facts():
    r = rewrite_bullet_deterministic("Responsible for managing vendor relationships in order to reduce delays")
    assert r is not None
    new_text, rationale = r
    assert new_text.startswith("Owned managing vendor relationships")
    assert "in order to" not in new_text.lower()
    assert "facts" in rationale.lower() or "weak opening" in rationale.lower()

    r2 = rewrite_bullet_deterministic("Used Excel to track 240 patient supply orders across various clinics")
    assert r2 is not None
    assert r2[0].startswith("Leveraged Excel to track 240 patient supply orders across clinics")
    assert "240" in r2[0] and "patient supply orders" in r2[0]

    r3 = rewrite_bullet_deterministic("Helped with weekly safety inspections on 3 production lines")
    assert r3 is not None and r3[0].startswith("Supported weekly safety inspections")

    # already-strong bullet needs no rewrite
    assert rewrite_bullet_deterministic("Reduced cycle time by 18% by automating reconciliation checks in SAP.") is None
    assert rewrite_bullet_deterministic("") is None


def test_grounding_check_detects_new_numbers():
    ok = _grounding_check("Reduced defects by 12% across 3 lines.", ["Reduced defects by 12% across 3 production lines."])
    assert ok["passed"] is True and ok["new_numbers"] == []
    bad = _grounding_check("Reduced defects by 47% across 3 lines, saving $2M.", ["Reduced defects by 12% across 3 lines."])
    assert bad["passed"] is False
    assert "47" in bad["new_numbers"] and "2" in bad["new_numbers"]


def test_deterministic_summary_uses_only_resume_facts():
    content = extract_resume(fixture_text("nurse_resume.txt"))
    summary = rewrite_summary_deterministic(content, "Registered Nurse (Med-Surg / Acute Care)", ["Patient Assessment", "Care Coordination", "Patient Care"], ["Patient Care", "Patient Assessment", "Care Coordination", "Clinical Documentation"])
    assert "Registered Nurse, Medical-Surgical Unit" in summary
    assert "years of experience" in summary
    assert "Patient Care" in summary and "Patient Assessment" in summary
    assert "Targeting Registered Nurse (Med-Surg / Acute Care) roles" in summary
    # no fabricated numbers: every number in the summary is derivable from resume facts
    derived = f"{content['stats']['total_experience_years']} {content['stats']['role_count']}"
    assert _grounding_check(summary, ["", derived])["passed"] is True or not any(ch.isdigit() for ch in summary.replace(content["stats"]["total_experience_years"].__str__(), ""))
    assert not summary.lower().startswith("i ")


# --------------------------------------------------------------------------- #
# Change set generation (built-in engine)
# --------------------------------------------------------------------------- #
def test_change_set_generation_is_reviewable_and_does_not_modify_resume(client):
    up = _upload(client)
    rid, vid = up["id"], up["active_version_id"]
    before = client.get(f"/api/resumes/{rid}/versions/{vid}").json()

    res = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}})
    assert res.status_code == 201, res.text
    cs = res.json()
    assert cs["generated_by"] == "builtin"
    assert cs["base_version"]["version_number"] == 1
    assert cs["applied_version_id"] is None
    assert cs["changes"], "expected at least a summary rewrite"
    for change in cs["changes"]:
        assert change["status"] == "proposed"
        assert change["rationale"] and change["target_path"]
        assert change["generated_by"] == "builtin"
        assert isinstance(change["evidence"], list)
        if change["change_type"] in ("rewrite_summary", "rewrite_bullet"):
            assert change["grounding"]["passed"] is True, change
            assert change["proposed_text"] != change["original_text"]
            assert change["original_text"] in before["raw_text"].replace("\n", " ") or change["original_text"][:60] in before["raw_text"]
    summary_changes = [c for c in cs["changes"] if c["change_type"] == "rewrite_summary"]
    assert len(summary_changes) == 1
    assert summary_changes[0]["proposed_text"].startswith("Registered Nurse, Medical-Surgical Unit")
    # notes disclose what was NOT done
    notes = " ".join(cs["notes"]).lower()
    assert "not add" in notes or "did not add" in notes or "no measurable" in notes or "no grounded changes" in notes
    # base resume version is untouched
    after = client.get(f"/api/resumes/{rid}/versions/{vid}").json()
    assert after["extracted"]["summary"]["text"] == before["extracted"]["summary"]["text"]
    assert after["raw_text"] == before["raw_text"]
    assert after["extracted"]["stats"] == before["extracted"]["stats"]


def test_unevidenced_keywords_are_reported_as_gaps_not_inserted(client):
    up = _upload(client)
    job = client.post("/api/jobs", json={"employer": "Example Health", "title": "Healthcare Data Analyst", "description": JOB_ADS}).json()
    cs = client.post("/api/studio/change-sets", json={"target_type": "job", "target": {"job_id": job["id"]}}).json()
    gap_names = {g["skill"] for g in cs["keyword_gaps"]}
    assert {"SQL", "Python"} <= gap_names
    assert all(g["note"] for g in cs["keyword_gaps"])
    for change in cs["changes"]:
        # SQL/Python appear nowhere as added skills, and the summary must not claim them
        assert not (change["change_type"] == "add_skill" and change["proposed_text"] in ("SQL", "Python"))
        if change["change_type"] == "rewrite_summary":
            assert "SQL" not in change["proposed_text"] and "Python" not in change["proposed_text"]
            assert "Power BI" not in change["proposed_text"] and "Tableau" not in change["proposed_text"]
            assert "HIPAA" not in change["proposed_text"]
    assert any("deliberately not added" in n.lower() or "not evidenced" in n.lower() for n in cs["notes"])


def test_add_skill_requires_supported_evidence_and_can_be_applied(client):
    up = _upload(client)
    rid = up["id"]
    # Add two skills to the profile only (not listed on the resume) → target requires both
    prof = client.get("/api/profile").json()["profile"]
    prof["technical_skills"] = list(prof.get("technical_skills") or []) + ["Regulatory Compliance"]
    prof["nontechnical_skills"] = list(prof.get("nontechnical_skills") or []) + ["Stakeholder Communication"]
    client.put("/api/profile", json=prof)

    cs = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}}).json()
    add_changes = {c["proposed_text"]: c for c in cs["changes"] if c["change_type"] == "add_skill"}
    assert "Regulatory Compliance" in add_changes
    assert "Stakeholder Communication" in add_changes
    rc = add_changes["Regulatory Compliance"]
    assert "evidence" in rc["rationale"].lower() and rc["evidence"]
    assert rc["target_label"]  # category label

    accepted = client.patch(f"/api/studio/changes/{rc['id']}", json={"action": "accept"})
    assert accepted.status_code == 200
    applied = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert applied.status_code == 200, applied.text
    version = applied.json()["version"]
    names = [s["name"] for s in version["extracted"]["skills"] + version["extracted"]["tools"]]
    assert "Regulatory Compliance" in names
    assert "Stakeholder Communication" not in names  # not accepted yet
    old = client.get(f"/api/resumes/{rid}/versions/{up['active_version_id']}").json()
    assert "Regulatory Compliance" not in [s["name"] for s in old["extracted"]["skills"]]


# --------------------------------------------------------------------------- #
# Review + apply workflow
# --------------------------------------------------------------------------- #
def test_review_edit_reject_and_apply_creates_revision_without_touching_original(client):
    up = _upload(client)
    rid, base_vid = up["id"], up["active_version_id"]
    base_version = client.get(f"/api/resumes/{rid}/versions/{base_vid}").json()

    cs = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare"}}).json()
    changes = cs["changes"]
    summary_change = next(c for c in changes if c["change_type"] == "rewrite_summary")
    bullet_changes = [c for c in changes if c["change_type"] == "rewrite_bullet"]

    # 1. edit with a fabricated metric → flagged by grounding, still user-editable and accepted with warning
    edited_summary = summary_change["proposed_text"] + " Reduced readmissions by 42% across the unit."
    r = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept", "proposed_text": edited_summary})
    assert r.status_code == 200
    ch = r.json()["change"]
    assert ch["status"] == "accepted" and ch["edited"] is True
    assert ch["grounding"]["passed"] is False and "42" in ch["grounding"]["new_numbers"]
    # reset and accept the original proposed text
    r_reset = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "reset"})
    assert r_reset.json()["change"]["status"] == "proposed" and r_reset.json()["change"]["edited"] is False
    r_ok = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept"})
    c = r_ok.json()["change"]
    assert c["status"] == "accepted" and c["edited"] is False and c["grounding"]["passed"] is True

    # 2. accept one bullet with an edit; reject another
    accepted_bullet = None
    if bullet_changes:
        b0 = bullet_changes[0]
        r_b = client.patch(f"/api/studio/changes/{b0['id']}", json={"action": "accept", "proposed_text": b0["proposed_text"] + " Documented in the unit playbook."})
        assert r_b.status_code == 200
        accepted_bullet = r_b.json()["change"]
        assert accepted_bullet["edited"] is True
        if len(bullet_changes) > 1:
            r_rej = client.patch(f"/api/studio/changes/{bullet_changes[1]['id']}", json={"action": "reject"})
            assert r_rej.json()["change"]["status"] == "rejected"

    detail_before = client.get(f"/api/studio/change-sets/{cs['id']}").json()
    assert detail_before["counts"]["accepted"] >= 1

    applied = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert applied.status_code == 200, applied.text
    body = applied.json()
    new_version = body["version"]
    set_after = body["change_set"]
    assert new_version["version_number"] == 2
    assert new_version["source"] == "generated"
    assert new_version["base_version_id"] == base_vid
    assert new_version["id"] != base_vid
    assert new_version["is_active"] is True and new_version["generation_meta"]["change_set_id"] == cs["id"]
    assert set_after["applied_version_id"] == new_version["id"]
    assert set_after["applied_version"]["version_number"] == 2
    assert set_after["applied_version"]["quality"]["score"] is not None
    assert new_version["generation_meta"]["accepted_change_ids"]

    # applied edits are present in the new version
    new_extracted = new_version["extracted"]
    assert new_extracted["summary"]["text"] == summary_change["proposed_text"]
    if accepted_bullet:
        path_parts = accepted_bullet["target_path"].split(".")
        r_idx, b_idx = int(path_parts[1]), int(path_parts[3])
        assert new_extracted["experience"][r_idx]["bullets"][b_idx]["text"] == accepted_bullet["proposed_text"]
        assert new_extracted["experience"][r_idx]["bullets"][b_idx]["revised"] is True
    # rejected changes were not applied
    rejected = [c for c in set_after["changes"] if c["status"] == "rejected"]
    for rj in rejected:
        path_parts = rj["target_path"].split(".")
        r_idx, b_idx = int(path_parts[1]), int(path_parts[3])
        assert new_extracted["experience"][r_idx]["bullets"][b_idx]["text"] == rj["original_text"]

    # original version unchanged; revision history kept; resume points at new version
    base_after = client.get(f"/api/resumes/{rid}/versions/{base_vid}").json()
    assert base_after["raw_text"] == base_version["raw_text"]
    assert base_after["extracted"] == base_version["extracted"]
    assert base_after["is_active"] is False
    resume = client.get(f"/api/resumes/{rid}").json()
    assert resume["active_version_id"] == new_version["id"]
    assert [v["version_number"] for v in resume["versions"]] == [2, 1]
    assert resume["versions"][0]["label"].startswith("Tailored:")

    # double apply and post-apply review are rejected
    again = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert again.status_code == 409
    review_after = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "reject"})
    assert review_after.status_code == 409

    # exports include the accepted edits and are parseable
    docx = client.get(f"/api/resumes/{rid}/versions/{new_version['id']}/export?format=docx")
    pdf = client.get(f"/api/resumes/{rid}/versions/{new_version['id']}/export?format=pdf")
    assert docx.status_code == 200 and pdf.status_code == 200
    assert "attachment" in docx.headers["content-disposition"] and ".docx" in docx.headers["content-disposition"]
    docx_text = parse_document(docx.content, "x.docx").text
    pdf_text = parse_document(pdf.content, "x.pdf").text
    for blob in (docx_text, pdf_text):
        assert summary_change["proposed_text"][:60] in " ".join(blob.split())
        if accepted_bullet:
            assert accepted_bullet["proposed_text"][:50] in " ".join(blob.split())
    # the generated version becomes the active resume evidence source
    inv = client.get("/api/skills/inventory").json()
    assert inv["resume_version_id"] == new_version["id"]


def test_apply_without_accepted_changes_is_rejected(client):
    _upload(client)
    cs = client.post("/api/studio/change-sets", json={"target_type": "role", "target": {"role": "Registered Nurse"}}).json()
    assert cs["changes"]
    res = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert res.status_code == 422
    assert "accept at least one" in res.json()["detail"].lower()
    assert client.get("/api/studio/change-sets/" + cs["id"]).json()["applied_version_id"] is None


def test_role_target_without_skills_requires_label_and_works(client):
    _upload(client)
    assert client.post("/api/studio/change-sets", json={"target_type": "role", "target": {}}).status_code == 422
    assert client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {}}).status_code == 422
    assert client.post("/api/studio/change-sets", json={"target_type": "job", "target": {"job_id": "missing"}}).status_code == 404
    assert client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "nope"}}).status_code == 404
    cs = client.post("/api/studio/change-sets", json={"target_type": "role", "target": {"role": "Charge Nurse"}})
    assert cs.status_code == 201
    data = cs.json()
    assert "Charge Nurse" in data["target_label"]
    listed = client.get("/api/studio/change-sets").json()["change_sets"]
    assert listed[0]["id"] == data["id"]


def test_duplicate_bullets_are_proposed_for_removal(client):
    text = """JAMIE RIVERA
jamie@example.com | (555) 010-1010 | Tampa, FL

PROFESSIONAL SUMMARY
Operations coordinator with 5 years of experience scheduling field service teams and improving dispatch response times.

PROFESSIONAL EXPERIENCE
Example Services LLC – Tampa, FL
Jan 2020 – Present
Operations Coordinator
- Scheduled 45 field technicians weekly and reduced dispatch delays by 18%.
- Scheduled 45 field technicians weekly and reduced dispatch delays by 18%.
- Built Excel trackers to monitor service-level agreements across 3 regions.

EDUCATION
B.A. in Business Administration – Example College, Tampa, FL
2019
"""
    up = client.post("/api/resumes/upload", files={"file": ("resume.txt", text.encode("utf-8"))}).json()
    cs = client.post("/api/studio/change-sets", json={"target_type": "role", "target": {"role": "Operations Coordinator"}}).json()
    removals = [c for c in cs["changes"] if c["change_type"] == "remove_bullet"]
    assert len(removals) == 1
    assert removals[0]["target_path"] == "experience.0.bullets.1"
    client.patch(f"/api/studio/changes/{removals[0]['id']}", json={"action": "accept"})
    # accept any bullet rewrite too (the duplicate's original may also have a deterministic rewrite)
    for c in cs["changes"]:
        if c["change_type"] == "rewrite_bullet" and c["target_path"] == "experience.0.bullets.1":
            client.patch(f"/api/studio/changes/{c['id']}", json={"action": "reject"})
    applied = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert applied.status_code == 200, applied.text
    bullets = applied.json()["version"]["extracted"]["experience"][0]["bullets"]
    assert len(bullets) == 2
    assert sum(1 for b in bullets if "Scheduled 45 field technicians" in b["text"]) == 1
    assert any("Excel trackers" in b["text"] for b in bullets)


# --------------------------------------------------------------------------- #
# AI provider integration & grounding guards
# --------------------------------------------------------------------------- #
def _mock_ai_client(monkeypatch, summary_text: str, bullet_text: str, calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        payload = json.loads(request.content)
        prompt = payload["messages"][-1]["content"]
        if "Write the improved summary" in prompt:
            content = json.dumps({"summary": summary_text, "rationale": "Mock AI rationale for the summary."})
        else:
            content = json.dumps({"proposed_text": bullet_text, "rationale": "Mock AI bullet rationale."})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    def factory(timeout):
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(providers, "_client", factory)


def test_ai_assisted_change_set_accepts_grounded_summary_and_rejects_fabricated_bullets(client, app_env, monkeypatch):
    _upload(client)
    calls: list[httpx.Request] = []
    # A grounded, first-person-free summary using only facts present in the nurse resume
    grounded_summary = (
        "Registered Nurse with 7.6 years of experience across 2 roles, most recently at St. Example Regional Hospital. "
        "Evidenced strengths include Patient Assessment, Care Coordination and Patient Education. "
        "Targeting Registered Nurse roles to apply Patient Assessment and deliver immediate, evidence-based contribution."
    )
    _mock_ai_client(monkeypatch, grounded_summary, "Reduced hospital costs by 95% through a secret new program.", calls)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock-model", "api_key": "sk-studio-test", "base_url": "https://mock.example/v1", "external_ai_consent": True})
    cs = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}})
    assert cs.status_code == 201, cs.text
    data = cs.json()
    assert data["generated_by"] == "ai_assisted"
    summary_changes = [c for c in data["changes"] if c["change_type"] == "rewrite_summary"]
    assert len(summary_changes) == 1
    sc = summary_changes[0]
    assert sc["generated_by"] == "openai-compatible:mock-model"
    assert sc["proposed_text"] == grounded_summary
    assert sc["grounding"]["passed"] is True
    # no AI bullet with fabricated numbers survived; deterministic rewrites remain builtin
    for c in data["changes"]:
        assert "95%" not in c["proposed_text"]
        assert "secret new program" not in c["proposed_text"]
        if c["change_type"] == "rewrite_bullet":
            assert c["grounding"]["passed"] is True
    assert len(calls) >= 1
    # export/content wasn't changed until the user accepts
    listed = client.get("/api/studio/change-sets").json()["change_sets"]
    assert listed[0]["generated_by"] == "ai_assisted"


def test_ai_hallucinated_summary_is_rejected_and_builtin_used(client, app_env, monkeypatch):
    _upload(client)
    calls: list[httpx.Request] = []
    hallucinated = "Registered Nurse with 15 years of experience who reduced hospital readmissions by 47% and saved $3M at St. Example Regional Hospital. Targeting nursing leadership roles to transform care delivery across the region."
    _mock_ai_client(monkeypatch, hallucinated, "Something with numbers 88% that is not in the original bullet at all.", calls)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock-model", "api_key": "sk-studio-test2", "base_url": "https://mock.example/v1", "external_ai_consent": True})
    data = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare"}}).json()
    summary_changes = [c for c in data["changes"] if c["change_type"] == "rewrite_summary"]
    assert summary_changes and summary_changes[0]["generated_by"] == "builtin"
    assert "47%" not in json.dumps(data) and "$3M" not in json.dumps(data) and "15 years" not in json.dumps(data)
    for c in data["changes"]:
        assert c["grounding"]["passed"] is True
        assert "88%" not in c["proposed_text"]


def test_ai_consent_not_granted_means_no_external_call_in_studio(client, app_env, monkeypatch):
    _upload(client)
    calls: list[httpx.Request] = []

    def factory(timeout):
        def handler(request):
            calls.append(request)
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(providers, "_client", factory)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock", "api_key": "sk-no-consent", "base_url": "https://mock.example/v1", "external_ai_consent": False})
    data = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare"}}).json()
    assert calls == []
    assert data["generated_by"] == "builtin"
    assert all(c["generated_by"] == "builtin" for c in data["changes"])
    assert data["changes"]
