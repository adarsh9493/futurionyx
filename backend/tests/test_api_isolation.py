"""Persistence, validation, data isolation, privacy and security tests."""
from __future__ import annotations

import json

import pytest

from conftest import fixture_text


def _seed_user(client) -> dict:
    """Create a realistic set of resources for one user and return identifiers."""
    up = client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"), "text/plain")}, data={"title": "Nurse Resume"})
    assert up.status_code == 201
    resume = up.json()
    rid, vid = resume["id"], resume["active_version_id"]
    job_text = "Registered Nurse\nRequirements:\n- Provide patient care and patient assessment\n- 2+ years of nursing experience\n- BLS certification\n- Experience with Epic electronic health records and clinical documentation\n"
    job = client.post("/api/jobs", json={"employer": "Example Health", "title": "Registered Nurse", "description": job_text}).json()
    cs = client.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": "healthcare"}}).json()
    disc = client.post("/api/discovery/sessions", json={"target_context": "Nursing leadership"}).json()
    resp = client.post(f"/api/discovery/sessions/{disc['id']}/respond", json={"content": "I led a falls-prevention initiative that reduced falls by 22% on a 32-bed unit."}).json()
    proposal = resp["last_proposals"][0]
    client.post(f"/api/discovery/proposals/{proposal['id']}/review", json={"action": "approve"})
    gap = client.post("/api/career/gap-analysis", json={"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}).json()
    rm = client.post("/api/career/roadmaps", json={"industry_id": "healthcare", "role": "Registered Nurse (Med-Surg / Acute Care)"}).json()
    ev = client.post("/api/evidence", json={"category": "achievement", "statement": "Precepted 4 new graduate nurses and improved unit retention."}).json()
    probe = client.post("/api/evidence", json={"category": "achievement", "statement": "Alpha private note: led the unit safety huddle redesign."}).json()
    return {"resume_id": rid, "version_id": vid, "job_id": job["id"], "change_set_id": cs["id"], "change_id": cs["changes"][0]["id"], "session_id": disc["id"], "proposal_id": proposal["id"], "gap_id": gap["id"], "roadmap_id": rm["id"], "item_id": rm["phases"][0]["items"][0]["id"], "evidence_id": ev["id"], "private_evidence_id": probe["id"]}


def test_new_user_starts_with_empty_data(client):
    assert client.get("/api/resumes").json()["resumes"] == []
    assert client.get("/api/jobs").json()["jobs"] == []
    assert client.get("/api/evidence").json()["total"] == 0
    assert client.get("/api/profile").json()["profile"]["full_name"] == ""
    assert client.get("/api/career/roadmaps").json()["roadmaps"] == []
    assert client.get("/api/discovery/sessions").json()["sessions"] == []
    assert client.get("/api/studio/change-sets").json()["change_sets"] == []
    dash = client.get("/api/dashboard").json()
    assert dash["resume"]["has_resume"] is False
    assert dash["recommended_actions"][0]["title"] == "Upload your resume"
    assert dash["match_overview"]["has_matches"] is False and dash["match_overview"]["best"] is None
    assert dash["gap"] == {"available": False}


def test_user_data_is_strictly_isolated_between_users(client_factory):
    alpha = client_factory("user-alpha")
    beta = client_factory("user-beta")
    ids = _seed_user(alpha)
    # sanity: alpha sees own data
    assert len(alpha.get("/api/resumes").json()["resumes"]) == 1
    assert alpha.get(f"/api/resumes/{ids['resume_id']}").status_code == 200

    # beta's listings are empty
    assert beta.get("/api/resumes").json()["resumes"] == []
    assert beta.get("/api/jobs").json()["jobs"] == []
    assert beta.get("/api/evidence").json()["total"] == 0
    assert beta.get("/api/profile").json()["profile"]["full_name"] == ""
    assert beta.get("/api/career/roadmaps").json()["roadmaps"] == []
    assert beta.get("/api/career/gap-reports").json()["reports"] == []
    assert beta.get("/api/discovery/sessions").json()["sessions"] == []
    assert beta.get("/api/studio/change-sets").json()["change_sets"] == []
    assert beta.get("/api/skills/inventory").json()["total"] == 0
    dash_b = beta.get("/api/dashboard").json()
    assert dash_b["resume"]["has_resume"] is False and dash_b["recent_matches"] == [] and dash_b["evidence"]["total"] == 0

    # direct access to alpha's resources returns 404 (not 403, to avoid resource enumeration)
    probes = [
        ("get", f"/api/resumes/{ids['resume_id']}", None),
        ("get", f"/api/resumes/{ids['resume_id']}/versions/{ids['version_id']}", None),
        ("post", f"/api/resumes/{ids['resume_id']}/versions/{ids['version_id']}/activate", None),
        ("post", f"/api/resumes/{ids['resume_id']}/master", None),
        ("patch", f"/api/resumes/{ids['resume_id']}", {"title": "Hijacked"}),
        ("get", f"/api/resumes/{ids['resume_id']}/versions/{ids['version_id']}/export?format=docx", None),
        ("delete", f"/api/resumes/{ids['resume_id']}", None),
        ("get", f"/api/jobs/{ids['job_id']}", None),
        ("post", f"/api/jobs/{ids['job_id']}/match", {}),
        ("delete", f"/api/jobs/{ids['job_id']}", None),
        ("get", f"/api/studio/change-sets/{ids['change_set_id']}", None),
        ("patch", f"/api/studio/changes/{ids['change_id']}", {"action": "accept"}),
        ("post", f"/api/studio/change-sets/{ids['change_set_id']}/apply", None),
        ("get", f"/api/discovery/sessions/{ids['session_id']}", None),
        ("post", f"/api/discovery/sessions/{ids['session_id']}/respond", {"content": "Trying to read another user's session content."}),
        ("post", f"/api/discovery/proposals/{ids['proposal_id']}/review", {"action": "reject"}),
        ("get", f"/api/career/roadmaps/{ids['roadmap_id']}", None),
        ("patch", f"/api/career/roadmaps/{ids['roadmap_id']}/items/{ids['item_id']}", {"done": True}),
        ("delete", f"/api/career/roadmaps/{ids['roadmap_id']}", None),
        ("patch", f"/api/evidence/{ids['evidence_id']}", {"statement": "Overwritten by beta user."}),
        ("delete", f"/api/evidence/{ids['evidence_id']}", None),
    ]
    for method, url, body in probes:
        fn = getattr(beta, method)
        res = fn(url, json=body) if body is not None else fn(url)
        assert res.status_code == 404, f"{method.upper()} {url} returned {res.status_code}: {res.text[:200]}"
        assert "Alpha private note" not in res.text and "falls-prevention" not in res.text

    # import from resume is scoped too
    imp = beta.post("/api/profile/import-from-resume", json={"resume_id": ids["resume_id"]})
    assert imp.status_code == 404

    # alpha's data is intact after beta's attempts
    assert alpha.get(f"/api/resumes/{ids['resume_id']}").status_code == 200
    job = alpha.get(f"/api/jobs/{ids['job_id']}").json()
    assert job["title"] == "Registered Nurse" and job["latest_match"]["overall_score"] > 0
    assert alpha.get(f"/api/discovery/sessions/{ids['session_id']}").json()["counts"]["approved"] == 1
    rm = alpha.get(f"/api/career/roadmaps/{ids['roadmap_id']}").json()
    assert rm["progress"]["done"] == 0
    evidence = alpha.get("/api/evidence?source_type=manual").json()
    assert evidence["total"] == 2
    # export contains only alpha's data
    export_alpha = alpha.get("/api/settings/export").json()
    export_beta = beta.get("/api/settings/export").json()
    assert "Alpha private note" in json.dumps(export_alpha)
    assert "Alpha private note" not in json.dumps(export_beta)
    assert export_beta["data"]["resumes"] == [] and export_beta["data"]["jobs"] == []


def test_persistence_across_cache_reset_and_new_client(app_env):
    from fastapi.testclient import TestClient
    from app.api.deps import get_current_user_id
    from app.config import get_settings
    from app.db import reset_db_cache
    from app.main import app

    app.dependency_overrides[get_current_user_id] = lambda: "persist-user"
    with TestClient(app) as c1:
        ids = _seed_user(c1)
        prof = c1.get("/api/profile").json()["profile"]
        prof["full_name"] = "Persistent Professional"
        prof["target_industries"] = ["healthcare"]
        c1.put("/api/profile", json=prof)
    # simulate a full restart: clear settings + DB caches, create a new app client
    get_settings.cache_clear()
    reset_db_cache()
    app.dependency_overrides[get_current_user_id] = lambda: "persist-user"
    with TestClient(app) as c2:
        assert c2.get("/api/profile").json()["profile"]["full_name"] == "Persistent Professional"
        resumes = c2.get("/api/resumes").json()["resumes"]
        assert resumes[0]["id"] == ids["resume_id"] and resumes[0]["version_count"] == 1
        assert c2.get(f"/api/jobs/{ids['job_id']}").json()["latest_match"]["overall_score"] > 0
        assert c2.get(f"/api/discovery/sessions/{ids['session_id']}").json()["counts"]["approved"] == 1
        assert c2.get(f"/api/career/roadmaps/{ids['roadmap_id']}").json()["progress"]["total"] >= 8
        assert c2.get("/api/evidence").json()["total"] > 10
        # uploaded file still exists on disk under the data dir and is never in the repo
        files = list((app_env / "uploads" / "persist-user").glob("*"))
        assert len(files) == 1 and files[0].suffix == ".txt"
    app.dependency_overrides.clear()


def test_header_auth_mode_isolates_users(app_env, monkeypatch):
    """The development auth seam (X-User-Id) also enforces ownership checks."""
    from fastapi.testclient import TestClient
    from app.config import get_settings
    from app.main import app

    monkeypatch.setenv("FUTURIONYX_AUTH_MODE", "header")
    get_settings.cache_clear()
    with TestClient(app) as c:
        r = c.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))}, headers={"X-User-Id": "tenant-a"})
        assert r.status_code == 201
        rid = r.json()["id"]
        assert c.get(f"/api/resumes/{rid}", headers={"X-User-Id": "tenant-a"}).status_code == 200
        assert c.get(f"/api/resumes/{rid}", headers={"X-User-Id": "tenant-b"}).status_code == 404
        assert c.get("/api/resumes", headers={"X-User-Id": "tenant-b"}).json()["resumes"] == []
        # invalid user identifiers are rejected
        assert c.get("/api/profile", headers={"X-User-Id": "../../etc/passwd"}).status_code == 422


def test_validation_errors_are_friendly(client):
    r = client.put("/api/profile", json={"email": "not-an-email"})
    assert r.status_code == 422 and "email" in r.json()["detail"].lower()
    r = client.put("/api/profile", json={"years_experience": 200})
    assert r.status_code == 422 and "years" in r.json()["detail"].lower()
    r = client.post("/api/resumes/upload", files={"file": ("resume.exe", b"MZ binary", "application/octet-stream")})
    assert r.status_code == 422
    r = client.post("/api/resumes/upload", files={"file": ("resume.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422 and "not a valid PDF" in r.json()["detail"]
    r = client.post("/api/resumes/from-profile", json={})
    assert r.status_code == 422 and "profile is empty" in r.json()["detail"].lower()
    r = client.post("/api/settings/delete-data", json={"confirm": "yes"})
    assert r.status_code == 422 and "DELETE" in r.json()["detail"]
    r = client.get("/api/career/roadmaps/does-not-exist")
    assert r.status_code == 404
    r = client.get("/api/resumes/does-not-exist")
    assert r.status_code == 404
    r = client.patch("/api/studio/changes/does-not-exist", json={"action": "accept"})
    assert r.status_code == 404
    r = client.get("/api/resumes/does-not-exist/versions/x/export?format=pdf")
    assert r.status_code == 404


def test_resume_management_master_rename_delete_and_exports(client):
    first = client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"), "text/plain")}, data={"title": "Nurse Resume"}).json()
    assert first["is_master"] is True
    second = client.post("/api/resumes/upload", files={"file": ("accountant.txt", fixture_text("accountant_resume.txt").encode("utf-8"), "text/plain")}).json()
    assert second["is_master"] is False and second["title"].lower().startswith("accountant")
    assert len(client.get("/api/resumes").json()["resumes"]) == 2

    renamed = client.patch(f"/api/resumes/{second['id']}", json={"title": "Finance Master"})
    assert renamed.json()["title"] == "Finance Master"
    assert client.patch(f"/api/resumes/{second['id']}", json={"title": ""}).status_code == 422

    # export both formats
    vid = first["active_version_id"]
    docx = client.get(f"/api/resumes/{first['id']}/versions/{vid}/export?format=docx")
    pdf = client.get(f"/api/resumes/{first['id']}/versions/{vid}/export?format=pdf")
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    assert client.get(f"/api/resumes/{first['id']}/versions/{vid}/export?format=exe").status_code == 422

    # the list endpoint exposes per-resume version summaries (needed by Studio's version picker)
    listed = {r["id"]: r for r in client.get("/api/resumes").json()["resumes"]}
    assert [v["version_number"] for v in listed[first["id"]]["versions"]] == [1]
    assert listed[first["id"]]["versions"][0]["id"] == first["active_version_id"]
    assert listed[first["id"]]["versions"][0]["quality_score"] == first["versions"][0]["quality_score"]

    # promote second to master; evidence follows
    client.post(f"/api/resumes/{second['id']}/master")
    resumes = {r["id"]: r for r in client.get("/api/resumes").json()["resumes"]}
    assert resumes[second["id"]]["is_master"] is True and resumes[first["id"]]["is_master"] is False
    inv = client.get("/api/skills/inventory").json()
    assert inv["resume_version_id"] == second["active_version_id"]

    # delete the master → other resume is promoted and files are removed
    data_dir = None
    res = client.delete(f"/api/resumes/{second['id']}").json()
    assert res["deleted"] is True
    remaining = client.get("/api/resumes").json()["resumes"]
    assert len(remaining) == 1 and remaining[0]["id"] == first["id"] and remaining[0]["is_master"] is True
    inv2 = client.get("/api/skills/inventory").json()
    assert inv2["resume_version_id"] == vid
    # deleting the last resume clears resume-sourced evidence
    client.delete(f"/api/resumes/{first['id']}")
    assert client.get("/api/resumes").json()["resumes"] == []
    assert client.get("/api/evidence").json()["total"] == 0
    assert client.get("/api/dashboard").json()["resume"]["has_resume"] is False


def test_profile_update_import_and_from_profile_resume(client):
    prof = client.get("/api/profile").json()["profile"]
    prof.update({
        "full_name": "Casey Example", "email": "casey@example.com", "current_title": "Operations Coordinator",
        "years_experience": 5, "summary": "Operations coordinator with five years of scheduling and vendor coordination experience.",
        "career_objectives": "Move into healthcare operations leadership within two years.",
        "target_industries": ["Healthcare"], "target_job_titles": ["Operations Manager"],
        "technical_skills": ["Excel", "Scheduling"], "nontechnical_skills": ["Vendor Management"],
        "work_experience": [{"employer": "Example Clinic", "title": "Operations Coordinator", "location": "Tampa, FL", "start_date": "Jan 2020", "end_date": "Present", "is_current": True, "bullets": ["Scheduled 30 clinical staff weekly and reduced overtime by 14%."]}],
        "education": [{"institution": "Example College", "degree": "B.A. in Business", "year": "2019"}],
    })
    saved = client.put("/api/profile", json=prof)
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["profile"]["target_industries"] == ["healthcare"]  # normalised to catalog id
    assert body["completeness"]["percent"] >= 80
    assert any(c["key"] == "summary" and c["complete"] for c in body["completeness"]["checks"])

    built = client.post("/api/resumes/from-profile", json={"title": "Profile Resume"})
    assert built.status_code == 201, built.text
    resume = built.json()
    assert resume["is_master"] is True and resume["versions"][0]["source"] == "profile"
    detail = client.get(f"/api/resumes/{resume['id']}/versions/{resume['active_version_id']}").json()
    assert detail["extracted"]["experience"][0]["employer"] == "Example Clinic"
    assert any("reduced overtime by 14%" in b["text"] for b in detail["extracted"]["experience"][0]["bullets"])
    assert detail["extracted"]["stats"]["total_experience_years"] >= 5
    # adding verified discovery evidence then rebuilding includes it as an additional section, never invented
    client.post("/api/evidence", json={"category": "project", "statement": "Implemented a patient reminder workflow that cut no-shows by 9%."})
    built2 = client.post("/api/resumes/from-profile", json={"title": "Profile Resume 2"}).json()
    d2 = client.get(f"/api/resumes/{built2['id']}/versions/{built2['active_version_id']}").json()
    assert any("no-shows" in a["text"] for a in d2["extracted"]["additional_sections"])

    # import from an uploaded resume into profile (explicit resume id)
    teacher_upload = client.post("/api/resumes/upload", files={"file": ("teacher.txt", fixture_text("teacher_resume.txt").encode("utf-8"), "text/plain")}).json()
    assert teacher_upload["is_master"] is False  # the profile-built resume stays master
    imp_res = client.post("/api/profile/import-from-resume", json={"overwrite": False, "resume_id": teacher_upload["id"]})
    assert imp_res.status_code == 200
    imp = imp_res.json()
    assert "full_name" not in imp["imported_fields"]  # existing values are preserved unless overwrite=True
    assert "suggested_industries" in imp and imp["suggested_industries"][0]["id"] == "education"
    imp_over = client.post("/api/profile/import-from-resume", json={"overwrite": True, "resume_id": teacher_upload["id"]}).json()
    assert imp_over["profile"]["full_name"] == "TAYLOR MORGAN"
    assert "education" in imp_over["imported_fields"]
    # importing with no resume at all uses the active master resume and reports its industry
    imp_master = client.post("/api/profile/import-from-resume", json={"overwrite": False}).json()
    assert imp_master["source_resume_id"] == resume["id"]


def test_data_export_and_deletion(client, app_env):
    ids = _seed_user(client)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m", "api_key": "sk-export-secret-0000"})
    export_res = client.get("/api/settings/export")
    assert export_res.status_code == 200
    assert "attachment" in export_res.headers["content-disposition"]
    data = export_res.json()
    assert data["format"] == "futurionyx-export" and data["format_version"] == 1
    assert data["data"]["resumes"] and data["data"]["resume_versions"] and data["data"]["jobs"] and data["data"]["job_matches"]
    assert data["data"]["evidence_items"] and data["data"]["roadmaps"] and data["data"]["discovery_sessions"] and data["data"]["resume_change_sets"]
    assert data["data"]["stored_files"] and data["data"]["stored_files"][0]["bytes"] > 0
    assert "sk-export-secret" not in export_res.text
    assert all("api_key" not in row for row in data["data"]["ai_settings"])
    # raw JSON columns are exported as parsed structures
    assert "extracted" in data["data"]["resume_versions"][0]

    # wrong confirmation does not delete anything
    bad = client.post("/api/settings/delete-data", json={"confirm": "delete"})
    assert bad.status_code == 422
    assert client.get("/api/resumes").json()["resumes"]

    deleted = client.post("/api/settings/delete-data", json={"confirm": "DELETE"})
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    # everything is gone
    assert client.get("/api/resumes").json()["resumes"] == []
    assert client.get("/api/jobs").json()["jobs"] == []
    assert client.get("/api/evidence").json()["total"] == 0
    assert client.get("/api/profile").json()["profile"]["full_name"] == ""
    assert client.get("/api/career/roadmaps").json()["roadmaps"] == []
    assert client.get("/api/discovery/sessions").json()["sessions"] == []
    assert client.get("/api/studio/change-sets").json()["change_sets"] == []
    assert client.get("/api/settings").json()["ai"]["active_provider"] == "builtin"
    # files removed from disk
    upload_dir = app_env / "uploads" / "test-user"
    assert not upload_dir.exists() or not any(upload_dir.iterdir())


def test_dashboard_aggregates_real_state(client):
    dash0 = client.get("/api/dashboard").json()
    assert dash0["resume"]["has_resume"] is False
    assert dash0["recommended_actions"][0]["route"] == "/resume"

    ids = _seed_user(client)
    # add targets via profile
    prof = client.get("/api/profile").json()["profile"]
    prof["target_industries"] = ["healthcare"]
    prof["target_job_titles"] = ["Registered Nurse"]
    client.put("/api/profile", json=prof)

    dash = client.get("/api/dashboard").json()
    assert dash["resume"]["has_resume"] is True
    assert dash["resume"]["master_resume"]["id"] == ids["resume_id"]
    assert dash["resume"]["quality"]["score"] > 80
    assert len(dash["resume"]["quality"]["dimensions"]) == 9
    assert dash["targets"]["industries"] == [{"id": "healthcare", "name": "Healthcare"}]
    assert dash["targets"]["job_titles"] == ["Registered Nurse"]
    assert dash["recent_matches"] and dash["recent_matches"][0]["title"] == "Registered Nurse"
    assert dash["recent_matches"][0]["overall_score"] > 0
    # job compatibility overview (latest match per saved job)
    overview = dash["match_overview"]
    assert overview["has_matches"] is True and overview["jobs_matched"] == 1
    assert overview["best"]["job_id"] == ids["job_id"] and overview["best"]["title"] == "Registered Nurse"
    assert overview["best"]["overall_score"] == overview["average_score"] == dash["recent_matches"][0]["overall_score"]
    assert sum(overview["distribution"].values()) == 1 and overview["latest_at"]
    # skills gap overview payload mirrors the latest persisted gap report
    latest_gap = client.get("/api/career/gap-reports").json()["reports"][0]
    assert dash["gap"]["available"] is True and dash["gap"]["id"] == latest_gap["id"]
    assert "required_missing" in dash["gap"]["counts"]
    assert isinstance(dash["gap"]["top_gaps"], list) and isinstance(dash["gap"]["top_transferable"], list)
    assert dash["gap"]["readiness_score"] == latest_gap["readiness_score"]
    assert dash["gap"]["target"] == latest_gap["target"]
    assert dash["skills_needing_improvement"]
    assert dash["transition"] and dash["transition"]["roadmap_id"] == ids["roadmap_id"]
    assert dash["transition"]["total"] >= 8 and dash["transition"]["current_phase"]
    assert dash["evidence"]["total"] > 10 and dash["evidence"]["approved_proposals"] == 1
    assert dash["recent_activity"] and len(dash["recent_activity"]) <= 10
    kinds = [a["kind"] for a in dash["recent_activity"]]
    assert any(k in kinds for k in ("resume_uploaded", "job_matched", "roadmap_created", "proposal_approved"))
    actions = dash["recommended_actions"]
    assert 1 <= len(actions) <= 5
    valid_routes = {"/profile", "/resume", "/discovery", "/industry", "/jobs", "/gaps", "/planner", "/studio", "/settings"}
    assert all(a["title"] and a["description"] and a["route"] in valid_routes for a in actions), [a["route"] for a in actions]
    # actionable, state-driven recommendations (e.g. pending proposals / tailoring / profile completion)
    titles = " | ".join(a["title"].lower() for a in actions)
    assert "profile" in titles or "tailor" in titles or "gap" in titles or "transition" in titles or "pending" in titles or "job" in titles


def test_production_guards_no_personal_data_in_logs_or_errors(client, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m", "api_key": "sk-log-secret-123"})
    client.post("/api/resumes/upload", files={"file": ("nurse.txt", fixture_text("nurse_resume.txt").encode("utf-8"))})
    # trigger a 404 and a validation error
    client.get("/api/resumes/missing")
    client.put("/api/profile", json={"email": "bad"})
    log_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "sk-log-secret-123" not in log_text
    assert "JORDAN AVERY" not in log_text
    assert "jordan.avery@example.com" not in log_text
