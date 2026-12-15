"""End-to-end validation: real-world resume flow, multi-industry synthetic users and privacy scan."""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import REPO_ROOT, fixture_text, real_resume_path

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
"""


@pytest.mark.skipif(not real_resume_path().exists(), reason="Real-world test resume is not present in this environment")
def test_real_resume_full_product_flow(client):
    data = real_resume_path().read_bytes()
    # 1. Upload & extraction
    up = client.post("/api/resumes/upload", files={"file": ("Adarsh_resume.pdf", data, "application/pdf")})
    assert up.status_code == 201, up.text
    resume = up.json()
    rid, vid = resume["id"], resume["active_version_id"]
    assert resume["is_master"] is True and len(resume["versions"]) == 1
    version = client.get(f"/api/resumes/{rid}/versions/{vid}").json()
    stats = version["stats"]
    assert stats["role_count"] == 3 and stats["bullet_count"] >= 25 and stats["education_count"] == 3
    assert version["quality"]["score"] >= 55
    assert version["is_active"] is True

    # 2. Profile import & targets
    imp = client.post("/api/profile/import-from-resume", json={"resume_id": rid}).json()
    assert "work_experience" in imp["imported_fields"] and "skills" in imp["imported_fields"]
    assert imp["suggested_industries"][0]["id"] == "automotive"
    prof = client.get("/api/profile").json()["profile"]
    prof["target_industries"] = ["automotive"]
    prof["target_job_titles"] = ["Senior Validation Engineer"]
    prof["career_objectives"] = "Grow into a senior systems validation or simulation-focused engineering role."
    saved = client.put("/api/profile", json=prof).json()
    assert saved["completeness"]["percent"] >= 80

    # 3. Industry detail + insight
    detail = client.get("/api/industries/automotive").json()
    assert detail["personalization"]["readiness_score"] >= 80
    insight = client.post("/api/industries/automotive/insight", json={}).json()
    assert insight["source_type"] == "deterministic_builtin" and insight["recommendations"]

    # 4. Job paste + matching
    job = client.post("/api/jobs", json={"employer": "Acme Mobility", "title": "Senior Validation Engineer - ADAS", "location": "Detroit, MI", "employment_type": "Full-time", "description": JOB_TEXT}).json()
    match = job["latest_match"]
    report = match["report"]
    assert report["overall_score"] >= 70, [d["explanation"] for d in report["dimensions"]]
    assert report["confidence"] in ("high", "medium")
    dims = {d["key"]: d for d in report["dimensions"]}
    assert dims["skills_alignment"]["percent"] >= 70
    assert dims["responsibility_alignment"]["percent"] >= 50
    assert dims["industry_experience"]["percent"] == 100
    assert report["resume_quality"]["score"] == version["quality"]["score"]
    assert any(q["item"] == "ISTQB" for q in report["missing_qualifications"])
    # No fabricated claims: missing skills must not appear as matched
    matched_required = {m["skill"] for m in report["matched_skills"]["required"]}
    assert not (set(report["missing_required_skills"]) & matched_required)

    # 5. Skills gap + roadmap
    gap = client.post("/api/career/gap-analysis", json={"industry_id": "artificial_intelligence", "role": "AI / LLM Application Engineer"}).json()
    assert gap["target"]["industry_name"] == "Artificial Intelligence"
    assert gap["have"] and (gap["transferable"] or gap["missing_essential"] or gap["missing_advantage"])
    ai_insight = client.post("/api/industries/artificial_intelligence/insight", json={}).json()
    assert ai_insight["summary"]
    roadmap = client.post("/api/career/roadmaps", json={"industry_id": "artificial_intelligence", "role": "AI / LLM Application Engineer"}).json()
    assert len(roadmap["phases"]) == 3 and roadmap["progress"]["total"] >= 8
    first_item = roadmap["phases"][0]["items"][0]["id"]
    progress = client.patch(f"/api/career/roadmaps/{roadmap['id']}/items/{first_item}", json={"done": True}).json()
    assert progress["progress"]["done"] == 1

    # 6. Experience discovery: proposal → approval → evidence bank
    session = client.post("/api/discovery/sessions", json={"target_context": "Systems validation leadership"}).json()
    answer = (
        "I led a cross-functional team that standardized HIL test setup across 4 benches, cutting setup time by 25% and reducing bench-related defects by 12%. "
        "I also mentored 3 junior engineers on root cause analysis and CAN signal debugging."
    )
    resp = client.post(f"/api/discovery/sessions/{session['id']}/respond", json={"content": answer}).json()
    proposals = resp["last_proposals"]
    assert proposals and all(p["status"] == "proposed" for p in proposals)
    approved = client.post(f"/api/discovery/proposals/{proposals[0]['id']}/review", json={"action": "approve"}).json()
    assert approved["evidence_item"]["verification_status"] == "verified"
    if len(proposals) > 1:
        rej = client.post(f"/api/discovery/proposals/{proposals[1]['id']}/review", json={"action": "reject"}).json()
        assert rej["proposal"]["status"] == "rejected"

    # 7. Resume Studio: generate → accept one with edit, accept summary → apply → new version → exports
    cs = client.post("/api/studio/change-sets", json={"target_type": "job", "target": {"job_id": job["id"]}}).json()
    assert cs["changes"] and all(c["status"] == "proposed" for c in cs["changes"])
    summary_change = next(c for c in cs["changes"] if c["change_type"] == "rewrite_summary")
    assert summary_change["grounding"]["passed"] is True
    assert "Targeting Senior Validation Engineer - ADAS at Acme Mobility roles" in summary_change["proposed_text"]
    r = client.patch(f"/api/studio/changes/{summary_change['id']}", json={"action": "accept"})
    assert r.status_code == 200
    accepted = 1
    for c in cs["changes"]:
        if c["id"] == summary_change["id"] or c["change_type"] == "remove_bullet":
            continue
        rr = client.patch(f"/api/studio/changes/{c['id']}", json={"action": "accept"})
        if rr.status_code == 200:
            accepted += 1
        if accepted >= 2:
            break
    applied = client.post(f"/api/studio/change-sets/{cs['id']}/apply")
    assert applied.status_code == 200, applied.text
    new_version = applied.json()["version"]
    assert new_version["version_number"] == 2 and new_version["base_version_id"] == vid
    assert new_version["extracted"]["summary"]["text"] == summary_change["proposed_text"]
    # original PDF version untouched
    original = client.get(f"/api/resumes/{rid}/versions/{vid}").json()
    assert original["raw_text"] == version["raw_text"] and original["is_active"] is False

    # 8. Exports
    for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF-")):
        exp = client.get(f"/api/resumes/{rid}/versions/{new_version['id']}/export?format={fmt}")
        assert exp.status_code == 200 and exp.content[:len(magic)] == magic
        assert "attachment" in exp.headers["content-disposition"]

    # 9. Dashboard reflects everything
    dash = client.get("/api/dashboard").json()
    assert dash["resume"]["master_resume"]["id"] == rid
    assert dash["resume"]["quality"]["score"] == new_version["quality"]["score"]
    assert dash["recent_matches"][0]["job_id"] == job["id"]
    assert dash["evidence"]["verified"] >= 1 and dash["evidence"]["approved_proposals"] >= 1
    assert dash["transition"]["percent"] > 0
    assert dash["targets"]["industries"][0]["name"] == "Automotive"
    assert 1 <= len(dash["recommended_actions"]) <= 5
    assert any(a["kind"] in ("studio", "gap", "discovery", "job", "profile", "quality") for a in dash["recommended_actions"])


@pytest.mark.parametrize(
    "fixture,industry_id,role,min_readiness",
    [
        ("nurse_resume.txt", "healthcare", "Registered Nurse (Med-Surg / Acute Care)", 65),
        ("accountant_resume.txt", "finance", "Senior Accountant", 65),
        ("teacher_resume.txt", "education", "Instructional Designer", 35),
        ("marketing_resume.txt", "marketing_digital", "Marketing Manager", 60),
        ("production_supervisor_resume.txt", "manufacturing", "Production Supervisor", 65),
    ],
)
def test_each_industry_resume_works_end_to_end_in_its_own_target(client_factory, fixture, industry_id, role, min_readiness):
    c = client_factory(f"e2e-{industry_id}")
    up = c.post("/api/resumes/upload", files={"file": (fixture, fixture_text(fixture).encode("utf-8"), "text/plain")})
    assert up.status_code == 201, up.text
    rid = up.json()["id"]
    version = c.get(f"/api/resumes/{rid}/versions/{up.json()['active_version_id']}").json()
    assert version["quality"]["score"] >= 70
    assert version["stats"]["role_count"] == 2
    imp = c.post("/api/profile/import-from-resume", json={"resume_id": rid}).json()
    assert imp["suggested_industries"][0]["id"] == industry_id
    gap = c.post("/api/career/gap-analysis", json={"industry_id": industry_id, "role": role}).json()
    assert gap["readiness_score"] >= min_readiness, (fixture, gap["readiness_score"], [e["skill"] for e in gap["missing_essential"]])
    assert len(gap["have"]) >= 3
    roadmap = c.post("/api/career/roadmaps", json={"industry_id": industry_id, "role": role}).json()
    assert len(roadmap["phases"]) == 3 and all(p["items"] for p in roadmap["phases"])
    studio = c.post("/api/studio/change-sets", json={"target_type": "industry", "target": {"industry_id": industry_id, "role": role}}).json()
    assert studio["changes"], f"{fixture}: expected at least a grounded summary rewrite"
    summary = next((ch for ch in studio["changes"] if ch["change_type"] == "rewrite_summary"), None)
    assert summary is not None and summary["grounding"]["passed"] is True
    # the tailored summary never claims skills from another industry
    for foreign in ("Kubernetes", "CAN-FD", "Automotive", "Patient Care", "Classroom", "Payroll", "SEO"):
        if foreign.lower() not in (fixture_text(fixture) + role).lower():
            assert foreign.lower() not in summary["proposed_text"].lower(), (fixture, foreign)


def _scan_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    exts = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".html", ".css", ".md"}
    return [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts and "node_modules" not in p.parts and "dist" not in p.parts and "__pycache__" not in p.parts]


@pytest.mark.skipif(not real_resume_path().exists(), reason="Real-world test resume is not present")
def test_application_source_contains_no_personal_test_resume_data():
    """The test resume's personal details must never be hardcoded into the product.

    Identifying tokens (name words, email, phone, LinkedIn slug, employer names)
    are derived from the test document at runtime — none of them are written in
    this test file or anywhere in the source tree.
    """
    import re

    import pymupdf

    text = "\n".join(page.get_text("text") for page in pymupdf.open(str(real_resume_path())))
    tokens: list[str] = []

    for pattern in (
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        r"\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}",
        r"linkedin\.com/in/[A-Za-z0-9\-_%]+",
    ):
        match = re.search(pattern, text)
        if match:
            tokens.append(match.group(0).strip())

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    # name words: taken from the first line of the document
    if lines:
        tokens.extend(w for w in lines[0].split() if len(w) >= 4 and w.isalpha())

    # employer names: header lines followed by a "Mon YYYY – Mon YYYY / Present" line
    month = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    date_range = re.compile(rf"{month}\s*[–—\-]\s*(?:Present|{month})")
    for i, line in enumerate(lines[:-1]):
        if date_range.search(line) or line.isupper():
            continue  # date lines and ALL-CAPS section headings are not employer names
        if i > 0 and date_range.search(lines[i - 1]):
            continue  # a job title following the role's date line is not an employer header
        if not date_range.search(lines[i + 1]):
            continue  # employer header lines are directly followed by the role's date range
        head = re.split(r"\s+[–—]\s+|\s+-\s+", line)[0]
        head = re.sub(r"\s*\(.*?\)", "", head).strip()
        if 3 <= len(head) <= 60 and head[0].isupper() and len(head.split()) <= 6:
            tokens.append(head)

    sensitive: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        key = tok.lower()
        if key and key not in seen and key in text.lower():
            seen.add(key)
            sensitive.append(tok)
    assert len(sensitive) >= 4, "expected several identifying tokens to be derived from the test document"

    scan_roots = [REPO_ROOT / "backend" / "app", REPO_ROOT / "frontend" / "src"]
    hits: list[str] = []
    for root in scan_roots:
        for path in _scan_files(root):
            content = path.read_text(encoding="utf-8", errors="ignore").lower()
            for token in sensitive:
                if token.lower() in content:
                    hits.append(f"{path.relative_to(REPO_ROOT)} contains a personal token from the test resume")
    assert hits == [], f"Personal test-resume data found in application source: {hits}"


def test_branding_is_centralized_and_consistent(client):
    branding = client.get("/api/branding").json()
    assert branding["name"] == "Futurionyx"
    assert branding["tagline"] == "Your experience. Your next evolution."
    assert branding["category"] == "AI Career Intelligence Platform"
    assert "trademark" in branding["legal_note"].lower()
    settings = client.get("/api/settings").json()
    assert settings["app"]["name"] == "Futurionyx" and settings["brand"]["tagline"] == branding["tagline"]
    health = client.get("/api/health").json()
    assert health["name"] == "Futurionyx" and health["status"] == "ok"
    from app.branding import BRANDING

    assert BRANDING["tagline"] == branding["tagline"]
