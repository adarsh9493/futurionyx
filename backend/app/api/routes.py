"""HTTP API routes for Futurionyx (all under /api)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel

from .. import __version__
from ..branding import BRANDING
from ..config import get_settings
from ..core.utils import AppError, NotFoundError, ValidationError
from ..schemas import (
    AISettingsUpdate,
    ChangeReviewRequest,
    DeleteDataRequest,
    DiscoveryRespondRequest,
    DiscoverySessionCreate,
    EvidenceCreate,
    EvidenceUpdate,
    GapAnalysisRequest,
    JobCreateRequest,
    JobMatchRequest,
    JobSearchRequest,
    CareerDirectionRequest,
    MasterImprovementRequest,
    ProfileImportRequest,
    ProfilePayload,
    ProposalReviewRequest,
    ResumeCreateFromProfile,
    ResumeRenameRequest,
    RoadmapCreateRequest,
    RoadmapItemUpdate,
    StudioChangeSetRequest,
)
from ..services import career_service, dashboard_service, evidence_service, master_resume_service, profile_service, resume_service, studio_service
from ..services.discovery import service as discovery_service
from ..services.jobs import service as job_service
from ..services.ai.providers import public_ai_settings, test_ai_connection, update_ai_settings
from ..services.discovery import engine as discovery_engine
from ..services.industry.catalog import INDUSTRIES, SOURCE_INFO, get_industry, list_industries
from ..services.industry.insight_service import generate_industry_insight
from ..services.jobs.sources import JobSourceError
from .deps import get_current_user_id

router = APIRouter(prefix="/api")


# --------------------------------------------------------------------------- #
# Health, branding, dashboard
# --------------------------------------------------------------------------- #
@router.get("/health")
def health(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    ai = public_ai_settings(user_id)
    return {
        "status": "ok",
        "name": BRANDING["name"],
        "version": __version__,
        "ai": {"active_provider": ai["active_provider"], "active_label": ai["active_label"], "model": ai["model"], "uses_llm": ai["uses_llm"], "is_external_active": ai["is_external_active"], "external_ai_ready": ai["external_ai_ready"]},
    }


@router.get("/branding")
def branding() -> dict[str, Any]:
    return {**BRANDING, "version": __version__}


@router.get("/dashboard")
def dashboard(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return dashboard_service.get_dashboard(user_id)


# --------------------------------------------------------------------------- #
# Profile
# --------------------------------------------------------------------------- #
@router.get("/profile")
def get_profile(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return profile_service.get_profile(user_id)


@router.put("/profile")
def put_profile(payload: ProfilePayload, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return profile_service.update_profile(user_id, payload)


@router.post("/profile/import-from-resume")
def import_profile(payload: ProfileImportRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.import_profile_from_resume(user_id, payload.resume_id, payload.version_id, payload.overwrite)


# --------------------------------------------------------------------------- #
# Resumes
# --------------------------------------------------------------------------- #
@router.get("/resumes")
def get_resumes(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    resumes = resume_service.list_resumes(user_id)
    return {"resumes": resumes, "active_resume_id": next((r["id"] for r in resumes if r["is_master"]), resumes[0]["id"] if resumes else None)}


@router.post("/resumes/upload")
async def upload_resume(
    response: Response,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    user_id: str = Depends(get_current_user_id),
) -> dict[str, Any]:
    settings = get_settings()
    if title and len(title) > 120:
        raise ValidationError("Title must be 120 characters or fewer.")
    filename = file.filename or "resume"
    if not filename.lower().rsplit(".", 1)[-1:] or ("." + filename.lower().rsplit(".", 1)[-1]) not in (".pdf", ".docx", ".txt"):
        raise ValidationError("Unsupported file type. Upload a PDF, DOCX or TXT resume.")
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise ValidationError(f"The file is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
    result = resume_service.create_resume_from_upload(user_id, filename, data, title=title)
    response.status_code = 201
    return result


@router.post("/resumes/from-profile")
def resume_from_profile(payload: ResumeCreateFromProfile, response: Response, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    result = resume_service.create_resume_from_profile(user_id, title=payload.title)
    response.status_code = 201
    return result


@router.get("/resumes/{resume_id}")
def resume_detail(resume_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.get_resume_detail(user_id, resume_id)


@router.patch("/resumes/{resume_id}")
def resume_rename(resume_id: str, payload: ResumeRenameRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.rename_resume(user_id, resume_id, payload.title)


@router.delete("/resumes/{resume_id}")
def resume_delete(resume_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.delete_resume(user_id, resume_id)


@router.post("/resumes/{resume_id}/master")
def resume_set_master(resume_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.set_master_resume(user_id, resume_id)


@router.get("/resumes/{resume_id}/versions/{version_id}")
def resume_version_detail(resume_id: str, version_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.get_version_detail(user_id, resume_id, version_id)


@router.post("/resumes/{resume_id}/versions/{version_id}/activate")
def resume_version_activate(resume_id: str, version_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return resume_service.set_active_version(user_id, resume_id, version_id)


@router.get("/resumes/{resume_id}/versions/{version_id}/export")
def resume_version_export(resume_id: str, version_id: str, format: str = Query(default="docx"), user_id: str = Depends(get_current_user_id)) -> Response:
    exported = resume_service.export_version(user_id, resume_id, version_id, format)
    return Response(
        content=exported["data"],
        media_type=exported["media_type"],
        headers={"Content-Disposition": f'attachment; filename="{exported["filename"]}"', "X-Futurionyx-Filename": exported["filename"]},
    )


# --------------------------------------------------------------------------- #
# Career-targeted master resume
# --------------------------------------------------------------------------- #
def _validate_master_upload_extension(filename: str) -> None:
    if not filename.lower().rsplit(".", 1)[-1:] or ("." + filename.lower().rsplit(".", 1)[-1]) not in (".pdf", ".docx", ".txt"):
        raise ValidationError("Unsupported file type. Upload a PDF, DOCX or TXT resume.")


@router.get("/master-resume")
def master_resume_state(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return master_resume_service.get_master_resume_state(user_id)


@router.put("/master-resume/direction")
def master_resume_set_direction(payload: CareerDirectionRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return master_resume_service.set_career_direction(user_id, payload)


@router.post("/master-resume/upload-preview")
async def master_resume_upload_preview(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
) -> dict[str, Any]:
    settings = get_settings()
    filename = file.filename or "resume"
    _validate_master_upload_extension(filename)
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise ValidationError(f"The file is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
    return master_resume_service.preview_master_upload(user_id, filename, data)


@router.post("/master-resume/upload")
async def master_resume_upload_confirm(
    response: Response,
    file: UploadFile = File(...),
    confirm: str = Form(default=""),
    title: str | None = Form(default=None),
    user_id: str = Depends(get_current_user_id),
) -> dict[str, Any]:
    if (confirm or "").strip().lower() not in ("true", "1", "yes"):
        raise ValidationError("Confirm activation of the uploaded master resume before it becomes active.")
    if title and len(title) > 120:
        raise ValidationError("Title must be 120 characters or fewer.")
    settings = get_settings()
    filename = file.filename or "resume"
    _validate_master_upload_extension(filename)
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise ValidationError(f"The file is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit.")
    result = master_resume_service.commit_master_upload(user_id, filename, data, title=title)
    response.status_code = 201
    return result


@router.post("/master-resume/improvements")
def master_resume_improvements(
    response: Response,
    payload: MasterImprovementRequest | None = None,
    user_id: str = Depends(get_current_user_id),
) -> dict[str, Any]:
    result = master_resume_service.generate_master_improvements(user_id, payload)
    response.status_code = 201
    return result


# --------------------------------------------------------------------------- #
# Evidence bank & skills inventory
# --------------------------------------------------------------------------- #
@router.get("/evidence")
def get_evidence(
    category: str | None = None, status: str | None = None, q: str | None = None, source_type: str | None = None,
    user_id: str = Depends(get_current_user_id),
) -> dict[str, Any]:
    return evidence_service.list_evidence(user_id, category=category, status=status, q=q, source_type=source_type)


@router.post("/evidence")
def post_evidence(payload: EvidenceCreate, response: Response, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    item = evidence_service.create_evidence(user_id, payload, source_type="manual", verification_status="verified")
    response.status_code = 201
    return item


@router.patch("/evidence/{item_id}")
def patch_evidence(item_id: str, payload: EvidenceUpdate, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return evidence_service.update_evidence(user_id, item_id, payload)


@router.delete("/evidence/{item_id}")
def remove_evidence(item_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    evidence_service.delete_evidence(user_id, item_id)
    return {"deleted": True, "id": item_id}


@router.get("/skills/inventory")
def skills_inventory(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return evidence_service.get_skill_inventory(user_id)


# --------------------------------------------------------------------------- #
# Industry intelligence
# --------------------------------------------------------------------------- #
@router.get("/industries")
def industries(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    inv = evidence_service.get_skill_inventory(user_id)
    have = {s["name"].lower() for s in inv["skills"]}
    profile = profile_service.get_profile_data(user_id)
    out = []
    for ind in list_industries():
        required = ind["required_skills"]
        matched = [s for s in required if s.lower() in have]
        out.append({
            "id": ind["id"], "name": ind["name"], "blurb": ind["blurb"], "summary": ind["summary"],
            "job_family_count": len(ind["job_families"]), "job_title_count": len(ind["job_titles"]), "role_count": len(ind["roles"]),
            "preview": {
                "required_total": len(required), "required_have": len(matched),
                "required_matched": matched[:4], "required_missing": [s for s in required if s.lower() not in have][:4],
                "is_target": ind["id"] in (profile.get("target_industries") or []),
            },
        })
    return {"industries": out, "source_info": SOURCE_INFO, "inventory_total": inv["total"]}


@router.get("/industries/{industry_id}")
def industry_detail(industry_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    ind = get_industry(industry_id)
    if not ind:
        raise NotFoundError("Industry not found.")
    gap = career_service.analyze_gap(user_id, industry_id, None, persist=False)
    profile = profile_service.get_profile_data(user_id)
    from ..services.industry.catalog import INDUSTRIES_BY_ID
    adjacent = [{"id": a, "name": INDUSTRIES_BY_ID[a]["name"]} for a in ind.get("adjacent_industries", []) if a in INDUSTRIES_BY_ID]
    return {
        **ind,
        "source_info": SOURCE_INFO,
        "adjacent_industries_detail": adjacent,
        "personalization": {
            "readiness_score": gap["readiness_score"], "readiness_level": gap["readiness_level"], "readiness_summary": gap["readiness_summary"],
            "have": [{"skill": e["skill"], "strength": e["strength"]} for e in gap["have"]],
            "transferable": [{"skill": e["skill"], "from_skill": e["bridges"][0]["from_skill"], "why": e["explanation"]} for e in gap["transferable"]],
            "missing_essential": [e["skill"] for e in gap["missing_essential"]],
            "missing_advantage": [e["skill"] for e in gap["missing_advantage"]],
            "is_target": ind["id"] in (profile.get("target_industries") or []),
        },
    }


class IndustryInsightRequest(BaseModel):
    role: str | None = None


@router.post("/industries/{industry_id}/insight")
def industry_insight(industry_id: str, payload: IndustryInsightRequest | None = None, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return generate_industry_insight(user_id, industry_id, payload.role if payload else None)


# --------------------------------------------------------------------------- #
# Jobs & matching
# --------------------------------------------------------------------------- #
@router.get("/jobs")
def jobs(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return {"jobs": job_service.list_jobs(user_id)}


@router.post("/jobs")
def create_job(payload: JobCreateRequest, response: Response, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    result = job_service.create_job(user_id, payload)
    response.status_code = 201
    return result


@router.post("/jobs/search")
def search_jobs(payload: JobSearchRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    try:
        return job_service.search_jobs(payload.source, payload.query, payload.location, payload.limit)
    except JobSourceError as exc:
        raise AppError(exc.message, status_code=502, code="job_source_error") from exc


@router.get("/jobs/{job_id}")
def job_detail(job_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return job_service.get_job_detail(user_id, job_id)


@router.delete("/jobs/{job_id}")
def job_delete(job_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return job_service.delete_job(user_id, job_id)


@router.post("/jobs/{job_id}/match")
def job_match(job_id: str, payload: JobMatchRequest | None = None, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return job_service.run_match(user_id, job_id, payload.resume_id if payload else None, payload.version_id if payload else None)


# --------------------------------------------------------------------------- #
# Career: gap analysis & roadmaps
# --------------------------------------------------------------------------- #
@router.post("/career/gap-analysis")
def gap_analysis(payload: GapAnalysisRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return career_service.analyze_gap(user_id, payload.industry_id, payload.role, persist=True)


@router.get("/career/gap-reports")
def gap_reports(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return {"reports": career_service.list_gap_reports(user_id)}


@router.get("/career/gap-reports/{report_id}")
def gap_report_detail(report_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return career_service.get_gap_report(user_id, report_id)


@router.post("/career/roadmaps")
def create_roadmap(payload: RoadmapCreateRequest, response: Response, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    result = career_service.generate_roadmap(user_id, payload.industry_id, payload.role)
    response.status_code = 201
    return result


@router.get("/career/roadmaps")
def roadmaps(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return {"roadmaps": career_service.list_roadmaps(user_id)}


@router.get("/career/roadmaps/{roadmap_id}")
def roadmap_detail(roadmap_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return career_service.get_roadmap(user_id, roadmap_id)


@router.patch("/career/roadmaps/{roadmap_id}/items/{item_id}")
def roadmap_item_update(roadmap_id: str, item_id: str, payload: RoadmapItemUpdate, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return career_service.update_roadmap_item(user_id, roadmap_id, item_id, payload.done)


@router.delete("/career/roadmaps/{roadmap_id}")
def roadmap_delete(roadmap_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return career_service.delete_roadmap(user_id, roadmap_id)


# --------------------------------------------------------------------------- #
# Experience discovery
# --------------------------------------------------------------------------- #
@router.post("/discovery/sessions")
def discovery_start(response: Response, payload: DiscoverySessionCreate | None = None, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    detail = discovery_service.start_session(user_id, payload.target_context if payload else None)
    response.status_code = 201
    return detail


@router.get("/discovery/sessions")
def discovery_sessions(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return {"sessions": discovery_service.list_sessions(user_id), "question_count": len(discovery_engine.QUESTIONS), "coverage_labels": discovery_engine.COVERAGE_LABELS}


@router.get("/discovery/sessions/{session_id}")
def discovery_session(session_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return discovery_service.get_session_detail(user_id, session_id)


@router.post("/discovery/sessions/{session_id}/respond")
def discovery_respond(session_id: str, payload: DiscoveryRespondRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return discovery_service.respond(user_id, session_id, payload.content)


@router.post("/discovery/proposals/{proposal_id}/review")
def discovery_review(proposal_id: str, payload: ProposalReviewRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return discovery_service.review_proposal(user_id, proposal_id, payload)


# --------------------------------------------------------------------------- #
# Resume Studio
# --------------------------------------------------------------------------- #
@router.post("/studio/change-sets")
def studio_create(payload: StudioChangeSetRequest, response: Response, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    result = studio_service.create_change_set(user_id, payload)
    response.status_code = 201
    return result


@router.get("/studio/change-sets")
def studio_list(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return {"change_sets": studio_service.list_change_sets(user_id)}


@router.get("/studio/change-sets/{set_id}")
def studio_detail(set_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return studio_service.get_change_set_detail(user_id, set_id)


@router.patch("/studio/changes/{change_id}")
def studio_review(change_id: str, payload: ChangeReviewRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return studio_service.review_change(user_id, change_id, payload.action, payload.proposed_text)


@router.post("/studio/change-sets/{set_id}/apply")
def studio_apply(set_id: str, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return studio_service.apply_change_set(user_id, set_id)


# --------------------------------------------------------------------------- #
# Settings, privacy
# --------------------------------------------------------------------------- #
@router.get("/settings")
def get_settings_bundle(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    settings = get_settings()
    return {
        "ai": public_ai_settings(user_id),
        "storage": dashboard_service.storage_summary(user_id),
        "privacy": {
            "auth_mode": settings.auth_mode,
            "local_first": True,
            "data_dir": str(settings.data_dir),
            "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
            "statements": [
                "Resumes are parsed on this machine; document contents are not sent anywhere unless you configure an AI provider, grant consent and trigger an AI-assisted action.",
                "The built-in engine is the default and makes no external AI calls.",
                "Job-board searches send only your search keywords and location to the selected public job board — never your resume or profile.",
                "No API keys are stored in source code or written to logs. Locally stored keys are kept in your Futurionyx database and never returned by the API.",
                "Uploaded files are stored under the local data directory and deleted when you delete a resume or all data.",
            ],
        },
        "app": {"name": BRANDING["name"], "version": __version__, "tagline": BRANDING["tagline"], "category": BRANDING["category"]},
        "brand": BRANDING,
    }


@router.put("/settings/ai")
def put_ai_settings(payload: AISettingsUpdate, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return update_ai_settings(user_id, payload.model_dump(exclude_none=True))


@router.post("/settings/ai/test")
def test_ai(user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    return test_ai_connection(user_id)


@router.get("/settings/export")
def export_data(user_id: str = Depends(get_current_user_id)) -> Response:
    import json

    data = dashboard_service.export_user_data(user_id)
    body = json.dumps(data, ensure_ascii=False, indent=2)
    filename = f"futurionyx-export-{data['exported_at'][:10]}.json"
    return Response(content=body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/settings/delete-data")
def delete_data(payload: DeleteDataRequest, user_id: str = Depends(get_current_user_id)) -> dict[str, Any]:
    if (payload.confirm or "").strip() != "DELETE":
        raise ValidationError("Type DELETE exactly to confirm permanent deletion of all your Futurionyx data.")
    result = dashboard_service.delete_user_data(user_id)
    return result
