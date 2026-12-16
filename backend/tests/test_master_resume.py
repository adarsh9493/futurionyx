"""Tests for career-targeted master resume management (upload/versioning,
career direction, evidence-grounded improvement assessment and iterative refinement)."""
from __future__ import annotations

from conftest import fixture_text, make_docx_from_text, make_pdf_from_text

NURSE = fixture_text("nurse_resume.txt")
NURSE_TARGET = {"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}
ADAS_TARGET = {"industry_id": "automotive", "role": "ADAS / Autonomous Systems Test Engineer"}


def _preview(client, filename: str, data: bytes):
    return client.post("/api/master-resume/upload-preview", files={"file": (filename, data)})


def _commit(client, filename: str, data: bytes, confirm: str = "true", title: str | None = None):
    form = {"confirm": confirm}
    if title is not None:
        form["title"] = title
    return client.post("/api/master-resume/upload", files={"file": (filename, data)}, data=form)


def _setup_master(client, filename: str = "nurse_resume.docx", data: bytes | None = None, title: str = "Nurse Master"):
    payload = data if data is not None else make_docx_from_text(NURSE)
    res = _commit(client, filename, payload, confirm="true", title=title)
    assert res.status_code == 201, res.text
    return res.json()


def _set_direction(client, payload: dict):
    res = client.put("/api/master-resume/direction", json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def _master_state(client) -> dict:
    res = client.get("/api/master-resume")
    assert res.status_code == 200, res.text
    return res.json()


def _generate(client, payload: dict | None = None):
    res = client.post("/api/master-resume/improvements", json=payload or {})
    return res


# --------------------------------------------------------------------------- #
#  Upload, preview, confirmation and version management
# --------------------------------------------------------------------------- #
def test_master_upload_preview_requires_confirmation_and_creates_versions(client, app_env):
    state0 = _master_state(client)
    assert state0["has_master"] is False and state0["versions"] == [] and state0["career_direction"] is None

    docx = make_docx_from_text(NURSE)
    preview = _preview(client, "nurse_resume.docx", docx)
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["mode"] == "create_master" and p["next_version_number"] == 1 and p["current_active_version"] is None
    assert p["filename"] == "nurse_resume.docx" and p["file_type"] == "docx" and p["file_size"] == len(docx)
    assert p["quality"]["score"] > 60 and p["quality"]["grade"]
    assert p["extracted"]["summary"] and "Registered Nurse" in p["extracted"]["summary"]
    assert len(p["extracted"]["experience"]) == 2
    assert p["extracted"]["experience"][0]["bullets"]
    assert len(p["extracted"]["skills"]) >= 6
    assert p["extracted"]["contact"]["name"] and p["extracted"]["contact"]["email"]
    assert p["extracted"]["stats"]["role_count"] == 2
    assert "warnings" in p and isinstance(p["warnings"], list)
    assert p["preservation"]["does_not_activate_until_confirmed"] is True
    # Preview must be completely read-only: nothing persisted yet.
    assert _master_state(client)["has_master"] is False
    assert client.get("/api/resumes").json()["resumes"] == []
    uploads_dir = app_env / "uploads"
    assert not uploads_dir.exists() or not any(uploads_dir.rglob("*"))

    # Explicit confirmation is required before activation.
    for bad_confirm in ("false", "no", ""):
        res = _commit(client, "nurse_resume.docx", docx, confirm=bad_confirm, title="Nurse Master")
        assert res.status_code == 422, res.text
        assert "Confirm activation" in res.json()["detail"]
    assert _master_state(client)["has_master"] is False

    created = _commit(client, "nurse_resume.docx", docx, confirm="true", title="Nurse Master")
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["has_master"] is True
    result = data["upload_result"]
    assert result["created_new_master"] is True and result["version_number"] == 1
    assert result["activated"] is True and result["previous_version_id"] is None
    assert result["preserved_version_count"] == 0 and result["filename"] == "nurse_resume.docx"
    master = data["master_resume"]
    assert master["title"] == "Nurse Master" and master["version_count"] == 1
    active = data["active_version"]
    assert active["version_number"] == 1 and active["original_filename"] == "nurse_resume.docx"
    assert active["created_at"] and active["is_active"] is True and active["has_file"] is True
    assert active["quality_score"] == p["quality"]["score"]
    assert len(data["versions"]) == 1
    v1_id = active["id"]

    resume_list = client.get("/api/resumes").json()
    assert resume_list["active_resume_id"] == master["id"]
    assert resume_list["resumes"][0]["is_master"] is True
    assert resume_list["resumes"][0]["career_direction"] is None

    # A previously modified resume is previewed as a new version and confirmed explicitly.
    modified_text = NURSE.replace("Compassionate Registered Nurse", "Senior Registered Nurse")
    pdf_bytes = make_pdf_from_text(modified_text)
    preview2 = _preview(client, "nurse_modified.pdf", pdf_bytes)
    assert preview2.status_code == 200, preview2.text
    p2 = preview2.json()
    assert p2["mode"] == "new_version" and p2["next_version_number"] == 2
    assert p2["current_active_version"]["id"] == v1_id and p2["current_active_version"]["version_number"] == 1
    assert p2["master_resume"]["id"] == master["id"]
    assert "Senior Registered Nurse" in p2["extracted"]["summary"]
    # Previewing a new version must not change the active version yet.
    assert _master_state(client)["active_version"]["id"] == v1_id

    committed = _commit(client, "nurse_modified.pdf", pdf_bytes, confirm="true")
    assert committed.status_code == 201, committed.text
    state2 = committed.json()
    r2 = state2["upload_result"]
    assert r2["created_new_master"] is False and r2["version_number"] == 2
    assert r2["previous_version_id"] == v1_id and r2["preserved_version_count"] == 1
    assert r2["filename"] == "nurse_modified.pdf"
    assert state2["active_version"]["version_number"] == 2 and state2["active_version"]["id"] != v1_id
    assert "Senior Registered Nurse" in state2["active_version"]["original_filename"] or state2["active_version"]["original_filename"] == "nurse_modified.pdf"
    assert len(state2["versions"]) == 2
    v2_id = state2["active_version"]["id"]

    # Historical version remains intact and retrievable; files are never overwritten.
    v1_detail = client.get(f"/api/resumes/{master['id']}/versions/{v1_id}").json()
    assert v1_detail["version_number"] == 1 and v1_detail["has_file"] is True
    assert "Compassionate Registered Nurse" in v1_detail["extracted"]["summary"]["text"]
    assert v1_detail["is_active"] is False
    v2_detail = client.get(f"/api/resumes/{master['id']}/versions/{v2_id}").json()
    assert v2_detail["is_active"] is True and "Senior Registered Nurse" in v2_detail["extracted"]["summary"]["text"]
    files = [p for p in (app_env / "uploads").rglob("*") if p.is_file()]
    assert len(files) >= 2  # both uploaded files preserved separately

    # Rollback to the previous version; both versions remain retrievable.
    rollback = client.post(f"/api/resumes/{master['id']}/versions/{v1_id}/activate")
    assert rollback.status_code == 200, rollback.text
    state3 = _master_state(client)
    assert state3["active_version"]["id"] == v1_id and state3["active_version"]["version_number"] == 1
    assert state3["active_version"]["original_filename"] == "nurse_resume.docx"
    assert len(state3["versions"]) == 2
    assert client.get(f"/api/resumes/{master['id']}/versions/{v2_id}").json()["is_active"] is False
    assert client.get(f"/api/resumes/{master['id']}/versions/{v2_id}").json()["has_file"] is True
    # Re-activate the newer version.
    assert client.post(f"/api/resumes/{master['id']}/versions/{v2_id}/activate").status_code == 200
    assert _master_state(client)["active_version"]["id"] == v2_id


def test_master_upload_validation_and_parser_failures_leave_no_state(client, app_env):
    master_data = make_docx_from_text(NURSE)
    assert _preview(client, "malware.exe", b"not a resume").status_code == 422
    assert _commit(client, "malware.exe", b"not a resume", confirm="true").status_code == 422
    assert _master_state(client)["has_master"] is False

    bad_pdf = _preview(client, "broken.pdf", b"this is not a real pdf")
    assert bad_pdf.status_code in (400, 422), bad_pdf.text
    assert bad_pdf.json()["detail"]
    bad_docx = _preview(client, "broken.docx", b"not a zip/docx")
    assert bad_docx.status_code in (400, 422), bad_docx.text
    assert _commit(client, "broken.docx", b"not a zip/docx", confirm="true").status_code in (400, 422)

    too_long_title = _commit(client, "ok.docx", master_data, confirm="true", title="x" * 121)
    assert too_long_title.status_code == 422, too_long_title.text
    assert _master_state(client)["has_master"] is False
    assert client.get("/api/resumes").json()["resumes"] == []

    uploads_dir = app_env / "uploads"
    assert not uploads_dir.exists() or not any(p.is_file() for p in uploads_dir.rglob("*"))
    # Valid preview still doesn't create anything on disk/DB.
    assert _preview(client, "ok.docx", master_data).status_code == 200
    assert _master_state(client)["has_master"] is False
    assert not uploads_dir.exists() or not any(p.is_file() for p in uploads_dir.rglob("*"))


# --------------------------------------------------------------------------- #
#  Career direction selection
# --------------------------------------------------------------------------- #
def test_career_direction_selection_validation_and_persistence(client):
    # No master resume yet.
    assert client.put("/api/master-resume/direction", json=NURSE_TARGET).status_code == 422
    assert _generate(client, NURSE_TARGET).status_code == 422
    assert _generate(client, {}).status_code == 422

    _setup_master(client)
    saved = _set_direction(client, NURSE_TARGET)
    direction = saved["career_direction"]
    assert direction["industry_id"] == "healthcare" and direction["industry_name"] == "Healthcare"
    assert direction["role"] == "Registered Nurse (Med-Surg / Acute Care)"
    assert "Registered Nurse" in direction["label"] and "Healthcare" in direction["label"]
    assert "Patient Assessment" in direction["required_skills"]
    assert direction["preferred_skills"] and direction["keywords"]
    assert saved["master_resume"]["career_direction"]["label"] == direction["label"]
    assert _master_state(client)["career_direction"]["label"] == direction["label"]
    assert client.get("/api/resumes").json()["resumes"][0]["career_direction"]["label"] == direction["label"]

    # Custom display label keeps curated role-profile skills.
    relabeled = _set_direction(client, {**NURSE_TARGET, "custom_label": "Acute Care Nursing"})
    assert relabeled["career_direction"]["label"] == "Acute Care Nursing"
    assert relabeled["career_direction"]["required_skills"] == direction["required_skills"]

    # Fully custom direction without a catalog profile.
    custom = _set_direction(client, {"custom_label": "ADAS Validation Engineer"})
    cd = custom["career_direction"]
    assert cd["label"] == "ADAS Validation Engineer" and cd["industry_id"] is None
    assert cd["required_skills"] == [] and cd["preferred_skills"] == []
    assert _master_state(client)["career_direction"]["label"] == "ADAS Validation Engineer"

    # Invalid inputs.
    assert client.put("/api/master-resume/direction", json={"industry_id": "does_not_exist"}).status_code == 404
    assert client.put("/api/master-resume/direction", json={"custom_label": ""}).status_code == 422
    assert client.put("/api/master-resume/direction", json={"custom_label": "x" * 121}).status_code == 422
    # Custom direction assessment works without a job description or structured skills.
    res = _generate(client, {})
    assert res.status_code == 201, res.text
    detail = res.json()
    assert detail["target_type"] == "career_direction" and detail["base_version_id"]
    assert detail["improvement"]["overall_alignment"]["score"] is None
    assert detail["improvement"]["direction"]["label"] == "ADAS Validation Engineer"
    assert len(detail["improvement"]["evaluation"]["areas"]) == 10


# --------------------------------------------------------------------------- #
#  Improvement engine: categories, truthfulness, edit/review/apply, iteration
# --------------------------------------------------------------------------- #
def test_master_assessment_without_job_description_and_reviewable_categories(client):
    _setup_master(client)
    _set_direction(client, NURSE_TARGET)
    assert client.get("/api/jobs").json()["jobs"] == []  # no job description involved
    res = _generate(client, {})
    assert res.status_code == 201, res.text
    detail = res.json()
    assert detail["target_type"] == "career_direction"
    assert detail["target_label"] == _master_state(client)["career_direction"]["label"]
    assert detail["title"].startswith("Master resume improvement:")
    assert detail["resume_id"] == _master_state(client)["master_resume"]["id"]
    master = _master_state(client)
    assert detail["base_version_id"] == master["active_version"]["id"]
    assert detail["applied_version_id"] is None
    assert detail["improvement"] and detail["improvement"]["overall_alignment"]["total_target_skills"] >= 8

    improvement = detail["improvement"]
    assert improvement["base_version_id"] == master["active_version"]["id"]
    assert improvement["direction"]["label"] == detail["target_label"]
    alignment = improvement["overall_alignment"]
    assert alignment["score"] is not None and alignment["status"] in ("strong", "developing", "gap")
    assert alignment["evidenced_skills"] + alignment["confirmation_skills"] <= alignment["total_target_skills"]
    areas = improvement["evaluation"]["areas"]
    assert len(areas) == 10
    assert {a["key"] for a in areas} == {
        "positioning_summary", "relevant_technical_experience", "transferable_skills", "tools_technologies",
        "systems_integration", "validation_testing", "leadership_collaboration", "quantifiable_achievements",
        "missing_experience", "terminology_alignment",
    }
    for area in areas:
        assert area["status"] in ("strong", "developing", "gap")
        assert area["summary"] and area["findings"]
    assert improvement["evaluation"]["strengths"]["technical_strengths"]

    changes = detail["changes"]
    assert changes == sorted(changes, key=lambda c: c["order_index"])
    assert detail["counts"]["total"] == len(changes) and detail["counts"]["proposed"] == len(changes)
    assert all(c["review_category"] in ("supported", "confirmation") for c in changes)
    assert all(c["change_type"] != "remove_bullet" for c in changes)  # no job-specific compression/removal
    assert all(c["status"] == "proposed" for c in changes)
    for c in changes:
        if c["grounding"] is not None:
            assert c["grounding"]["passed"] is True, c
            assert c["grounding"]["new_numbers"] == []

    supported = improvement["categories"]["supported"]
    needs_conf = improvement["categories"]["needs_confirmation"]
    gaps_cat = improvement["categories"]["development_gaps"]
    assert supported["label"] and needs_conf["label"] and gaps_cat["label"]
    supported_ids = [c["id"] for c in changes if c["review_category"] == "supported"]
    confirmation_ids = [c["id"] for c in changes if c["review_category"] == "confirmation"]
    assert supported["change_count"] == len(supported_ids) == len(supported["items"])
    assert needs_conf["change_count"] == len(confirmation_ids) == len(needs_conf["items"])
    assert [i["change_id"] for i in supported["items"]] == supported_ids
    assert [i["change_id"] for i in needs_conf["items"]] == confirmation_ids

    # Evidence-supported summary rewrite exists and is career-direction focused (not job-specific).
    summary_changes = [c for c in changes if c["change_type"] == "rewrite_summary"]
    assert len(summary_changes) == 1
    sc = summary_changes[0]
    assert sc["review_category"] == "supported" and sc["target_path"] == "summary"
    assert sc["original_text"] and sc["proposed_text"] != sc["original_text"]
    assert "Career focus:" in sc["proposed_text"] and NURSE_TARGET["role"].split(" (")[0] in sc["proposed_text"] or "Healthcare" in sc["proposed_text"]
    assert sc["grounding"]["passed"] is True and sc["grounding"]["new_numbers"] == []

    # Inferred target skills require explicit confirmation (confirm_skill changes), never auto-applied.
    confirmation_changes = [c for c in changes if c["review_category"] == "confirmation"]
    assert confirmation_changes, "expected inferred target skills awaiting confirmation in the nurse fixture"
    base_version = client.get(f"/api/resumes/{master['master_resume']['id']}/versions/{master['active_version']['id']}").json()
    base_skill_items = {str(i.get("name") or "").lower(): i for i in (base_version["extracted"].get("skills") or []) + (base_version["extracted"].get("tools") or [])}
    for c in confirmation_changes:
        assert c["change_type"] == "confirm_skill"
        assert "confirm" in c["rationale"].lower() or "inferred" in c["rationale"].lower()
        assert c["proposed_text"].lower() in base_skill_items
        item = base_skill_items[c["proposed_text"].lower()]
        assert item.get("origin") != "listed" or item.get("verification_status") != "explicit"
    assert any(p["kind"] == "skill_confirmation" for p in needs_conf["prompts"])

    # Development gaps are never inserted as proposed skill additions.
    gap_items = [i for i in gaps_cat["items"] if i["kind"] == "skill_gap"]
    assert gap_items, "expected missing target skills to be reported as development gaps"
    gap_skills = {i["skill"].lower() for i in gap_items}
    proposed_skills = {c["proposed_text"].lower() for c in changes if c["change_type"] in ("add_skill", "confirm_skill")}
    assert gap_skills.isdisjoint(proposed_skills)
    assert any(k["skill"].lower() in gap_skills for k in detail["keyword_gaps"])
    assert isinstance(gaps_cat.get("certification_opportunities"), list)

    # List endpoint shows the change set and the detail exposes the improvement report.
    listed = client.get("/api/studio/change-sets").json()["change_sets"]
    assert listed[0]["id"] == detail["id"] and listed[0]["target_type"] == "career_direction"
    refetched = client.get(f"/api/studio/change-sets/{detail['id']}").json()
    assert refetched["improvement"]["overall_alignment"] == alignment
    assert refetched["target_type"] == "career_direction"


def test_master_improvement_never_fabricates_adas_experience(client):
    _setup_master(client)
    _set_direction(client, ADAS_TARGET)
    res = _generate(client, {})
    assert res.status_code == 201, res.text
    detail = res.json()
    improvement = detail["improvement"]
    changes = detail["changes"]
    # The nurse fixture contains no genuine ADAS/autonomous engineering experience.
    forbidden_additions = {
        "Validation & Verification", "Automotive Systems", "Python", "Machine Learning", "Statistical Analysis",
        "Model-Based Design", "Hardware-in-the-Loop (HIL)", "Test Automation", "Systems Engineering",
        "Technical Documentation", "Root Cause Analysis", "Data Analysis", "Functional Safety", "Defect Triage",
    }
    for c in changes:
        if c["change_type"] in ("add_skill", "confirm_skill"):
            assert c["proposed_text"] not in forbidden_additions
        for token in ("Machine Learning", "Hardware-in-the-Loop", "Automotive Systems", "Model-Based Design", "Functional Safety"):
            assert token not in c["proposed_text"], f"unsupported claim leaked into proposal: {token}"
        if c["grounding"] is not None:
            assert c["grounding"]["passed"] is True and c["grounding"]["new_numbers"] == []
    assert all(c["change_type"] != "remove_bullet" for c in changes)
    gap_items = [i for i in improvement["categories"]["development_gaps"]["items"] if i["kind"] == "skill_gap"]
    gap_skills = {i["skill"] for i in gap_items}
    assert {"Validation & Verification", "Automotive Systems"} <= gap_skills
    assert improvement["evaluation"]["areas"][8]["key"] == "missing_experience"
    assert improvement["evaluation"]["areas"][8]["status"] == "gap"
    assert improvement["categories"]["needs_confirmation"]["change_count"] == 0 or all(
        c["review_category"] == "confirmation" for c in changes if c["review_category"] == "confirmation"
    )
    # Overall alignment reflects evidenced skills + graded transferable bridges, not fabricated claims.
    alignment = improvement["overall_alignment"]
    assert alignment["score"] is not None and alignment["score"] < 60
    assert alignment["development_gaps"] >= 2
    # No evidence-supported skill addition should exist for the nurse resume targeting ADAS.
    assert not [c for c in changes if c["change_type"] == "add_skill" and c["review_category"] == "supported"]


def test_master_review_confirm_apply_creates_new_version_and_iterates(client):
    master_state = _setup_master(client)
    master_id = master_state["master_resume"]["id"]
    v1_id = master_state["active_version"]["id"]
    _set_direction(client, NURSE_TARGET)
    detail = _generate(client, {}).json()
    set_id = detail["id"]
    changes = detail["changes"]
    summary_change = next(c for c in changes if c["change_type"] == "rewrite_summary")
    conf_changes = [c for c in changes if c["change_type"] == "confirm_skill"]
    assert len(conf_changes) >= 2, "nurse fixture should have at least two inferred target skills"
    accept_conf, reject_conf = conf_changes[0], conf_changes[1]

    # Edit and accept the summary proposal (grounding is re-checked, no new numbers).
    edited_summary = summary_change["proposed_text"] + " Focused on continuous improvement."
    reviewed = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept", "proposed_text": edited_summary})
    assert reviewed.status_code == 200, reviewed.text
    accepted_change = reviewed.json()["change"]
    assert accepted_change["status"] == "accepted" and accepted_change["edited"] is True
    assert accepted_change["proposed_text"] == edited_summary
    assert accepted_change["review_category"] == "supported"
    assert accepted_change["grounding"]["passed"] is True and accepted_change["grounding"]["new_numbers"] == []

    # User confirms one inferred skill and rejects the other; rejected/unsupported claims are not applied.
    conf_res = client.patch(f"/api/studio/changes/{accept_conf['id']}", json={"action": "accept"})
    assert conf_res.status_code == 200 and conf_res.json()["change"]["status"] == "accepted"
    rej_res = client.patch(f"/api/studio/changes/{reject_conf['id']}", json={"action": "reject"})
    assert rej_res.status_code == 200 and rej_res.json()["change"]["status"] == "rejected"
    # Rejected items can be reset back to proposed, then rejected again.
    reset_res = client.patch(f"/api/studio/changes/{reject_conf['id']}", json={"action": "reset"})
    assert reset_res.status_code == 200 and reset_res.json()["change"]["status"] == "proposed"
    assert client.patch(f"/api/studio/changes/{reject_conf['id']}", json={"action": "reject"}).status_code == 200
    # The base version is still untouched before applying.
    v1_before = client.get(f"/api/resumes/{master_id}/versions/{v1_id}").json()
    assert v1_before["extracted"]["summary"]["text"] != edited_summary

    applied = client.post(f"/api/studio/change-sets/{set_id}/apply", json={})
    assert applied.status_code == 200, applied.text
    payload = applied.json()
    new_version = payload["version"]
    v2_id = new_version["id"]
    assert new_version["version_number"] == 2 and new_version["source"] == "generated"
    assert new_version["label"] == f"Master update: {detail['target_label']}"[:120]
    assert new_version["base_version_id"] == v1_id
    assert new_version["generation_meta"]["origin"] == "master_resume_improvement"
    assert new_version["generation_meta"]["target_type"] == "career_direction"
    assert new_version["is_active"] is True
    assert new_version["extracted"]["summary"]["text"] == edited_summary
    # Confirmed inferred skill is promoted to explicit; rejected inferred skill remains unconfirmed.
    new_items = {str(i.get("name") or "").lower(): i for i in (new_version["extracted"].get("skills") or []) + (new_version["extracted"].get("tools") or [])}
    accepted_item = new_items.get(accept_conf["proposed_text"].lower())
    assert accepted_item and accepted_item.get("verification_status") == "explicit" and accepted_item.get("origin") == "listed"
    rejected_item = new_items.get(reject_conf["proposed_text"].lower())
    assert rejected_item and (rejected_item.get("verification_status") != "explicit" or rejected_item.get("origin") != "listed")
    assert payload["change_set"]["applied_version_id"] == v2_id
    # The historical base version is unchanged and remains active-version independent.
    v1_after = client.get(f"/api/resumes/{master_id}/versions/{v1_id}").json()
    assert v1_after["extracted"]["summary"]["text"] != edited_summary
    assert v1_after["is_active"] is False and v1_after["has_file"] is True
    state_after = _master_state(client)
    assert state_after["active_version"]["id"] == v2_id and len(state_after["versions"]) == 2
    # Evidence bank was resynced to the new version's resume evidence; manual/discovery sources untouched.
    resume_evidence = client.get("/api/evidence?source_type=resume&limit=500").json()["items"]
    assert resume_evidence and all(v2_id in str(item.get("source_ref") or "") for item in resume_evidence)
    # Re-applying a locked change set is rejected; its proposals remain immutable.
    assert client.post(f"/api/studio/change-sets/{set_id}/apply", json={}).status_code == 409
    assert client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "reject"}).status_code == 409

    # Iterative refinement: assessment on the newly generated active master version.
    res2 = _generate(client, {})
    assert res2.status_code == 201, res2.text
    detail2 = res2.json()
    assert detail2["id"] != set_id
    assert detail2["base_version_id"] == v2_id
    assert detail2["target_type"] == "career_direction"
    assert detail2["improvement"]["base_version_id"] == v2_id
    assert len(client.get("/api/studio/change-sets").json()["change_sets"]) == 2


def test_generated_master_resume_can_be_reuploaded_and_refined(client):
    master_state = _setup_master(client)
    master_id = master_state["master_resume"]["id"]
    _set_direction(client, NURSE_TARGET)
    detail = _generate(client, {}).json()
    summary_change = next(c for c in detail["changes"] if c["change_type"] == "rewrite_summary")
    edited = summary_change["proposed_text"] + " Committed to evidence-based practice."
    assert client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept", "proposed_text": edited}).status_code == 200
    applied = client.post(f"/api/studio/change-sets/{detail['id']}/apply", json={})
    assert applied.status_code == 200, applied.text
    v2 = applied.json()["version"]
    v2_id = v2["id"]
    v1_id = master_state["active_version"]["id"]

    export = client.get(f"/api/resumes/{master_id}/versions/{v2_id}/export?format=docx")
    assert export.status_code == 200 and len(export.content) > 1000
    preview = _preview(client, "Futurionyx_Master_Enhanced.docx", export.content)
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["mode"] == "new_version" and p["next_version_number"] == 3
    assert p["current_active_version"]["id"] == v2_id
    assert "Committed to evidence-based practice." in p["extracted"]["summary"]
    assert len(p["extracted"]["experience"]) >= 2

    committed = _commit(client, "Futurionyx_Master_Enhanced.docx", export.content, confirm="true")
    assert committed.status_code == 201, committed.text
    state = committed.json()
    v3_id = state["active_version"]["id"]
    assert state["active_version"]["version_number"] == 3 and state["active_version"]["original_filename"] == "Futurionyx_Master_Enhanced.docx"
    assert state["upload_result"]["previous_version_id"] == v2_id
    assert state["upload_result"]["preserved_version_count"] == 2
    assert len(state["versions"]) == 3
    # Previous generated and original versions remain available.
    assert client.get(f"/api/resumes/{master_id}/versions/{v1_id}").status_code == 200
    assert client.get(f"/api/resumes/{master_id}/versions/{v2_id}").status_code == 200
    v2_detail = client.get(f"/api/resumes/{master_id}/versions/{v2_id}").json()
    assert "Committed to evidence-based practice." in v2_detail["extracted"]["summary"]["text"]
    # Career direction survives upload and continues to drive iterative improvement.
    assert state["career_direction"]["label"] == detail["target_label"]
    res3 = _generate(client, {})
    assert res3.status_code == 201, res3.text
    d3 = res3.json()
    assert d3["base_version_id"] == v3_id and d3["target_type"] == "career_direction"
    assert d3["improvement"]["direction"]["label"] == detail["target_label"]


def test_master_workflow_preserves_evidence_profile_jobs_and_approved_answers(client):
    profile_payload = {
        "full_name": "Alex Example",
        "email": "alex.example@example.com",
        "summary": "Operations professional with experience coordinating teams and improving processes.",
        "career_objectives": "Move into healthcare operations leadership.",
        "target_industries": ["healthcare"],
        "target_job_titles": ["Registered Nurse"],
        "technical_skills": ["Process Improvement"],
        "nontechnical_skills": ["Team Leadership"],
        "work_experience": [{
            "employer": "Example Org", "title": "Coordinator", "location": "Austin, TX",
            "start_date": "Jan 2020", "end_date": "Present", "is_current": True,
            "bullets": ["Coordinated schedules and improved on-time completion by 12%."],
        }],
    }
    prof_res = client.put("/api/profile", json=profile_payload)
    assert prof_res.status_code == 200, prof_res.text

    # Manual evidence Bank item.
    manual = client.post("/api/evidence", json={"category": "achievement", "statement": "Implemented a patient reminder workflow that cut no-shows by 9%.", "skills": ["Process Improvement"]})
    assert manual.status_code == 201, manual.text
    manual_id = manual.json()["id"]

    # Discovery session with an approved proposal (approved answer).
    sess = client.post("/api/discovery/sessions", json={"target_context": "Nursing leadership"}).json()
    responded = client.post(f"/api/discovery/sessions/{sess['id']}/respond", json={"content": "I led a falls-prevention initiative that reduced falls by 22% on a 32-bed unit."}).json()
    proposal = responded["last_proposals"][0]
    review = client.post(f"/api/discovery/proposals/{proposal['id']}/review", json={"action": "approve"})
    assert review.status_code == 200, review.text
    reviewed_proposal = review.json()["proposal"]
    assert reviewed_proposal["status"] == "approved" and review.json()["evidence_item"]
    session_before = client.get(f"/api/discovery/sessions/{sess['id']}").json()
    session_proposals_before = [p for m in session_before["messages"] for p in (m.get("proposals") or [])]
    assert session_proposals_before and session_proposals_before[0]["status"] == "approved"

    # Create master resume, generate a new version via Studio workflow, then create a job match before updating/rolling back.
    master_state = _setup_master(client)
    master_id = master_state["master_resume"]["id"]
    _set_direction(client, NURSE_TARGET)
    detail = _generate(client, {}).json()
    summary_change = next(c for c in detail["changes"] if c["change_type"] == "rewrite_summary")
    assert client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept"}).status_code == 200
    applied = client.post(f"/api/studio/change-sets/{detail['id']}/apply", json={})
    assert applied.status_code == 200, applied.text
    generated_version = applied.json()["version"]
    generated_id = generated_version["id"]

    # Saved job + job match (attached to the current master resume).
    job_text = "Registered Nurse\nRequirements:\n- Provide patient care and patient assessment\n- 2+ years of nursing experience\n- BLS certification\n- Experience with Epic electronic health records and clinical documentation\n"
    job = client.post("/api/jobs", json={"employer": "Example Health", "title": "Registered Nurse", "description": job_text}).json()
    match = client.post(f"/api/jobs/{job['id']}/match", json={})
    assert match.status_code == 200, match.text

    profile_before = client.get("/api/profile").json()
    evidence_before = client.get("/api/evidence?limit=500").json()["items"]
    manual_before = next(i for i in evidence_before if i["id"] == manual_id)
    approved_before = [i for i in evidence_before if i["source_type"] == "discovery"]
    jobs_before = client.get("/api/jobs").json()

    updated_pdf = make_pdf_from_text(NURSE.replace("Compassionate Registered Nurse", "Lead Registered Nurse"))
    committed = _commit(client, "nurse_updated.pdf", updated_pdf, confirm="true")
    assert committed.status_code == 201, committed.text
    assert committed.json()["active_version"]["version_number"] == 3
    assert committed.json()["career_direction"]["label"] == detail["target_label"]
    # Roll back to the previously generated master version.
    assert client.post(f"/api/resumes/{master_id}/versions/{generated_id}/activate").status_code == 200
    assert _master_state(client)["active_version"]["id"] == generated_id

    profile_after = client.get("/api/profile").json()
    assert profile_after["profile"] == profile_before["profile"]
    assert profile_after["completeness"] == profile_before["completeness"]
    evidence_after = client.get("/api/evidence?limit=500").json()["items"]
    manual_after = next(i for i in evidence_after if i["id"] == manual_id)
    assert manual_after["statement"] == manual_before["statement"]
    assert manual_after["verification_status"] == manual_before["verification_status"]
    approved_after = [i for i in evidence_after if i["source_type"] == "discovery"]
    assert [i["id"] for i in approved_after] == [i["id"] for i in approved_before]
    assert [i["statement"] for i in approved_after] == [i["statement"] for i in approved_before]
    # Approved discovery answer remains approved and accessible.
    session_after = client.get(f"/api/discovery/sessions/{sess['id']}").json()
    session_proposals_after = [p for m in session_after["messages"] for p in (m.get("proposals") or [])]
    assert session_proposals_after[0]["status"] == "approved"
    assert session_proposals_after[0]["statement"] == session_proposals_before[0]["statement"]
    # Jobs and matches remain accessible unchanged.
    jobs_after = client.get("/api/jobs").json()
    assert jobs_after == jobs_before
    assert jobs_after["jobs"][0]["latest_match"]["overall_score"] == match.json()["overall_score"]
    # Previously generated master version remains accessible and exportable.
    gen_detail = client.get(f"/api/resumes/{master_id}/versions/{generated_id}").json()
    assert gen_detail["label"].startswith("Master update:") and gen_detail["has_file"] is False
    assert client.get(f"/api/resumes/{master_id}/versions/{generated_id}/export?format=docx").status_code == 200
    # All master versions remain available.
    assert len(_master_state(client)["versions"]) == 3


def test_existing_job_tailoring_workflow_remains_separate(client):
    master_state = _setup_master(client)
    _set_direction(client, NURSE_TARGET)
    master_detail = _generate(client, {}).json()
    assert master_detail["target_type"] == "career_direction"

    job_text = "Registered Nurse\nRequirements:\n- Provide patient care and patient assessment\n- 2+ years of nursing experience\n- BLS certification\n- Experience with Epic electronic health records and clinical documentation\n"
    job = client.post("/api/jobs", json={"employer": "Example Health", "title": "Registered Nurse", "description": job_text}).json()
    tailoring = client.post("/api/studio/change-sets", json={"target_type": "job", "target": {"job_id": job["id"]}, "instructions": "Emphasise patient assessment."})
    assert tailoring.status_code == 201, tailoring.text
    t = tailoring.json()
    assert t["target_type"] == "job" and t["title"].startswith("Tailoring for")
    assert t["improvement"] is None
    assert t["keyword_gaps"] is not None  # existing contract preserved
    assert all(c["review_category"] == "supported" for c in t["changes"])
    # Job-specific proposals still include job wording and can be applied to a new version labelled as tailored.
    changes = t["changes"]
    assert changes, "expected grounded job-tailoring proposals"
    first = changes[0]
    patch_res = client.patch(f"/api/studio/changes/{first['id']}", json={"action": "accept"})
    assert patch_res.status_code == 200, patch_res.text
    applied = client.post(f"/api/studio/change-sets/{t['id']}/apply", json={})
    assert applied.status_code == 200, applied.text
    version = applied.json()["version"]
    assert version["label"].startswith("Tailored: ") and version["generation_meta"]["origin"] == "studio"
    # Master improvement and job tailoring stay separate records under the same master resume.
    sets = client.get("/api/studio/change-sets").json()["change_sets"]
    by_id = {s["id"]: s for s in sets}
    assert by_id[master_detail["id"]]["target_type"] == "career_direction"
    assert by_id[t["id"]]["target_type"] == "job" and by_id[t["id"]]["applied_version_id"] == version["id"]
    # Role/industry targets also still work unchanged.
    role_set = client.post("/api/studio/change-sets", json={"target_type": "role", "target": {"role": "Data Analyst"}, "resume_id": master_state["master_resume"]["id"]})
    assert role_set.status_code == 201, role_set.text
    assert role_set.json()["target_type"] == "role"


def test_master_resume_isolation_between_users(client_factory):
    alice = client_factory("alice-master")
    bob = client_factory("bob-master")
    res = _setup_master(alice)
    master_id = res["master_resume"]["id"]
    v1_id = res["active_version"]["id"]
    assert _set_direction(alice, NURSE_TARGET)["career_direction"]["label"]
    assert _generate(alice, {}).status_code == 201
    # Bob sees no master resume, cannot set a direction, and cannot inspect Alice's master version through master state.
    bob_state = bob.get("/api/master-resume").json()
    assert bob_state["has_master"] is False and bob_state["versions"] == []
    assert bob.put("/api/master-resume/direction", json=NURSE_TARGET).status_code == 422
    assert bob.get(f"/api/resumes/{master_id}/versions/{v1_id}").status_code == 404
    assert bob.get("/api/studio/change-sets").json()["change_sets"] == []
    # Bob's independent master flow works without touching Alice's data.
    bob_master = _setup_master(bob, filename="bob.docx", data=make_docx_from_text(fixture_text("teacher_resume.txt")), title="Bob Master")
    assert bob_master["master_resume"]["id"] != master_id
    assert _master_state(alice)["active_version"]["id"] == v1_id and len(_master_state(alice)["versions"]) == 1
