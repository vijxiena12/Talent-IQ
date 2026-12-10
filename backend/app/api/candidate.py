import os
import shutil
import uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Header, Query, Depends
from pydantic import BaseModel
from typing import Any, Dict, List, Optional

from app.db.database import SessionLocal, User, Assessment, JobDescription, Resume, get_assessments_by_user, create_assessment, create_resume
from app.services.api_utils import get_session, update_session
from app.sandbox.code_executor import execute_code
from app.core.dependencies import get_session_behavior_engine
from app.agents import agent_5_interview_evaluator
from app.core.logger import logger
from app.api.auth import get_current_user

router = APIRouter(prefix="/api", tags=["candidate"])

def clean_skills_list(skills_list):
    if not skills_list:
        return []
    cleaned = []
    known_skills = ["react", "node.js", "python", "tensorflow", "pytorch", "javascript", "typescript", "c++", "sql", "git", "mongodb", "aws", "docker", "kubernetes", "html", "css", "java", "php", "django", "flask", "fastapi"]
    for s in skills_list:
        s_str = str(s).strip()
        found_any = False
        s_lower = s_str.lower()
        if len(s_str) > 15 and not any(char == ' ' for char in s_str):
            for ks in known_skills:
                if ks in s_lower:
                    standard_name = ks
                    if ks == "node.js" and "node.js" not in s_str and "nodejs" in s_lower:
                        standard_name = "Node.js"
                    elif ks == "react" and "react" in s_lower:
                        standard_name = "React"
                    elif ks == "python" and "python" in s_lower:
                        standard_name = "Python"
                    elif ks == "tensorflow" and "tensorflow" in s_lower:
                        standard_name = "TensorFlow"
                    elif ks == "pytorch" and "pytorch" in s_lower:
                        standard_name = "PyTorch"
                    elif ks == "javascript" and "javascript" in s_lower:
                        standard_name = "JavaScript"
                    elif ks == "typescript" and "typescript" in s_lower:
                        standard_name = "TypeScript"
                    elif ks == "c++":
                        standard_name = "C++"
                    elif ks == "mongodb":
                        standard_name = "MongoDB"
                    
                    # Capitalize first letter of other standard skills
                    if standard_name.lower() in ["git", "docker", "kubernetes", "java", "php", "django", "flask", "fastapi"]:
                        standard_name = standard_name.title()
                    elif standard_name.lower() in ["html", "css", "sql", "aws"]:
                        standard_name = standard_name.upper()

                    if standard_name not in cleaned:
                        cleaned.append(standard_name)
                    found_any = True
        if not found_any:
            s_lower_trim = s_str.lower()
            if s_lower_trim == "react":
                s_str = "React"
            elif s_lower_trim == "node.js" or s_lower_trim == "nodejs":
                s_str = "Node.js"
            elif s_lower_trim == "python":
                s_str = "Python"
            elif s_lower_trim == "javascript":
                s_str = "JavaScript"
            elif s_lower_trim == "typescript":
                s_str = "TypeScript"
            elif s_lower_trim == "css":
                s_str = "CSS"
            elif s_lower_trim == "html":
                s_str = "HTML"
            elif s_lower_trim == "sql":
                s_str = "SQL"
            elif s_lower_trim == "aws":
                s_str = "AWS"
            elif s_lower_trim == "c++":
                s_str = "C++"
            elif s_lower_trim == "mongodb":
                s_str = "MongoDB"
            elif s_lower_trim in ["git", "docker", "kubernetes", "java", "php", "django", "flask", "fastapi"]:
                s_str = s_str.title()
            if s_str and s_str not in cleaned:
                cleaned.append(s_str)
    return cleaned

def _build_profile_response(user: User, last_resume: Optional[Resume]) -> dict:
    """Assemble genuine candidate profile from user record + latest uploaded resume."""
    analysis_data = (last_resume.analysis_data or {}) if last_resume else {}
    saved_profile = dict(analysis_data.get("profile_data") or {})

    # Scrub legacy fabricated defaults if present in older DB rows
    def _clean_legacy_val(val: Optional[str], fake_values: tuple) -> Optional[str]:
        if not val:
            return None
        if str(val).strip() in fake_values:
            return None
        return str(val).strip()

    location = user.location or _clean_legacy_val(saved_profile.get("location"), ("San Francisco, CA", "GitHub, VS"))
    phone = user.phone or _clean_legacy_val(saved_profile.get("phone"), ("+1 (555) 000-0000",))
    name = user.full_name or _clean_legacy_val(saved_profile.get("name"), ("Candidate User",))
    title = user.headline or _clean_legacy_val(saved_profile.get("title"), ("Full Stack Engineer",))
    summary = user.bio or _clean_legacy_val(saved_profile.get("summary"), ("Technical professional.",))

    raw_skills = user.skills if (user.skills and len(user.skills) > 0) else (saved_profile.get("skills") or [])
    cleaned_skills = clean_skills_list(raw_skills)

    # Filter out old fabricated fallback entries from pre-Phase-4 DB records
    raw_exp = saved_profile.get("experience") or []
    clean_exp = [
        exp for exp in raw_exp
        if isinstance(exp, dict)
        and not (exp.get("role") == "Software Developer" and exp.get("company") == "Enterprise Tech")
    ]
    raw_proj = saved_profile.get("projects") or []
    clean_proj = [
        proj for proj in raw_proj
        if isinstance(proj, dict)
        and proj.get("title") != "TalentIQ AI Platform Integration"
    ]

    profile_payload = {
        "name": name,
        "title": title,
        "location": location,
        "email": user.email,
        "phone": phone,
        "summary": summary,
        "skills": cleaned_skills,
        "experience": clean_exp,
        "projects": clean_proj,
        "experience_years": user.experience_years or saved_profile.get("experience_years") or 0,
        "ats_score": last_resume.ats_score if last_resume else None,
        "resume_id": last_resume.id if last_resume else None,
        "resume_file_name": last_resume.file_name if last_resume else None,
        "uploaded_at": last_resume.uploaded_at.isoformat() if (last_resume and last_resume.uploaded_at) else None,
        "resume_url": f"/api/recruiter/resume/{last_resume.id}/download" if last_resume else None,
    }
    return {
        "has_profile": bool(last_resume or user.full_name or user.bio or user.location or user.phone or user.headline or (user.skills and len(user.skills) > 0)),
        "has_resume": bool(last_resume),
        "profile": profile_payload,
    }


@router.get("/individual/profile")
def get_profile(current_user: User = Depends(get_current_user)):
    resolved_id = current_user.id
    logger.info(f"Fetching profile for user: {resolved_id}")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == resolved_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        last_resume = (
            db.query(Resume)
            .filter((Resume.candidate_id == resolved_id) | (Resume.candidate_email == user.email))
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .first()
        )
        return _build_profile_response(user, last_resume)
    finally:
        db.close()


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    full_name: Optional[str] = None
    title: Optional[str] = None
    location: Optional[str] = None
    phone: Optional[str] = None
    summary: Optional[str] = None
    skills: Optional[List[str]] = None
    experience_years: Optional[int] = None
    experience: Optional[List[Dict[str, Any]]] = None
    projects: Optional[List[Dict[str, Any]]] = None


@router.put("/individual/profile")
def update_individual_profile(req: ProfileUpdateRequest, current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == current_user.id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        if req.full_name is not None or req.name is not None:
            user.full_name = (req.full_name if req.full_name is not None else req.name) or None
        if req.title is not None:
            user.headline = req.title.strip() or None
        if req.location is not None:
            user.location = req.location.strip() or None
        if req.phone is not None:
            user.phone = req.phone.strip() or None
        if req.summary is not None:
            user.bio = req.summary.strip() or None
        if req.skills is not None:
            user.skills = clean_skills_list(req.skills)
        if req.experience_years is not None:
            user.experience_years = max(0, int(req.experience_years))

        last_resume = (
            db.query(Resume)
            .filter((Resume.candidate_id == user.id) | (Resume.candidate_email == user.email))
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .first()
        )
        if last_resume and (req.experience is not None or req.projects is not None or req.title is not None or req.location is not None or req.phone is not None or req.summary is not None or req.skills is not None):
            analysis = dict(last_resume.analysis_data or {})
            profile_data = dict(analysis.get("profile_data") or {})
            if req.full_name is not None or req.name is not None:
                profile_data["name"] = user.full_name
            if req.title is not None:
                profile_data["title"] = user.headline
            if req.location is not None:
                profile_data["location"] = user.location
            if req.phone is not None:
                profile_data["phone"] = user.phone
            if req.summary is not None:
                profile_data["summary"] = user.bio
            if req.skills is not None:
                profile_data["skills"] = user.skills
            if req.experience is not None:
                profile_data["experience"] = req.experience
            if req.projects is not None:
                profile_data["projects"] = req.projects
            analysis["profile_data"] = profile_data
            last_resume.analysis_data = analysis

        db.commit()
        db.refresh(user)
        if last_resume:
            db.refresh(last_resume)
        return _build_profile_response(user, last_resume)
    finally:
        db.close()


@router.post("/individual/sync-resume")
def sync_profile_from_resume(current_user: User = Depends(get_current_user)):
    """Re-parse the candidate's latest uploaded resume to refresh extracted profile fields."""
    from app.services.extractor import extract_resume_text, chunk_resume, extract_skills
    from app.services.profile_parser import build_genuine_profile_data

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == current_user.id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        last_resume = (
            db.query(Resume)
            .filter((Resume.candidate_id == user.id) | (Resume.candidate_email == user.email))
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .first()
        )
        if not last_resume:
            raise HTTPException(status_code=404, detail="No uploaded resume found to sync from. Upload a resume first.")

        raw_text = ""
        if last_resume.file_path and os.path.exists(last_resume.file_path):
            raw_text = extract_resume_text(last_resume.file_path)
        else:
            analysis = last_resume.analysis_data or {}
            raw_text = analysis.get("resume_text") or analysis.get("ats_result", {}).get("resume_text") or ""

        if not raw_text.strip():
            raise HTTPException(status_code=400, detail="Stored resume text could not be read for syncing.")

        chunks = chunk_resume(raw_text)
        extracted_skills = extract_skills(raw_text)

        # Merge parsed skills with any user-saved skills cleanly
        merged_skills = clean_skills_list(list(set(extracted_skills) | set(user.skills or [])))
        user.skills = merged_skills

        analysis = dict(last_resume.analysis_data or {})
        synced_profile = build_genuine_profile_data(
            user=user,
            email=user.email,
            chunks=chunks,
            raw_text=raw_text,
            resume_skills=merged_skills,
            ats_score=last_resume.ats_score,
            fallback_summary=analysis.get("summary"),
            job_title=analysis.get("job_title"),
        )
        # Apply newly discovered location/phone if user hasn't set them yet
        if synced_profile.get("location") and not user.location:
            user.location = synced_profile["location"]
        if synced_profile.get("phone") and not user.phone:
            user.phone = synced_profile["phone"]
        if synced_profile.get("summary") and not user.bio:
            user.bio = synced_profile["summary"]

        analysis["profile_data"] = synced_profile
        analysis["resume_text"] = raw_text
        last_resume.analysis_data = analysis

        db.commit()
        db.refresh(user)
        db.refresh(last_resume)
        return {"status": "synced", **_build_profile_response(user, last_resume)}
    finally:
        db.close()

@router.get("/individual/history")
def get_history(current_user: User = Depends(get_current_user)):
    resolved_id = current_user.id
    logger.info(f"Fetching history for user: {resolved_id}")
    assessments = get_assessments_by_user(resolved_id)
    return [
        {
            "id": a.id,
            "mcq_score": a.mcq_score,
            "integrity_score": a.integrity_score,
            "overall_score": a.overall_score,
            "interview_feedback": a.interview_feedback,
            "behavior_summary": a.behavior_summary,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None
        }
        for a in assessments
    ]

@router.get("/individual/resume-suggestions")
def get_resume_suggestions(current_user: User = Depends(get_current_user)):
    resolved_id = current_user.id
    logger.info(f"Fetching resume suggestions for user: {resolved_id}")
    # Fetch the last resume uploaded by this user
    db_session = SessionLocal()
    user = db_session.query(User).filter(User.id == resolved_id).first()
    if not user or not user.resumes:
        db_session.close()
        return {"suggestions": "Upload your resume in the assessment suite to get suggestions."}
    
    last_resume = user.resumes[-1]
    db_session.close()
    
    return {
        "missing_skills": last_resume.missing_skills,
        "matching_skills": last_resume.matching_skills,
        "ats_score": last_resume.ats_score,
        "file_name": last_resume.file_name
    }

def _run_ats_pipeline(file_path: str, jd_text: str, job_title: str, scope_prefix: str, jd_id: Optional[int] = None) -> dict:
    """Shared ATS extraction + ChromaDB indexing + breakdown scoring pipeline."""
    from app.services.extractor import extract_resume_text, chunk_resume, extract_skills
    from app.services.vector_store import store_resume_chunks, store_jd_requirements_tagged, store_skills, vector_scope
    from app.services.jd_extractor import _extract_jd_requirements, _extract_resume_skill_items
    from app.agents import agent_3_validator

    scope_id = f"{scope_prefix}-{uuid.uuid4()}"
    raw_text = extract_resume_text(file_path)
    chunks = chunk_resume(raw_text)
    with vector_scope(scope_id=scope_id, jd_id=jd_id):
        store_resume_chunks(chunks)
        jd_items = _extract_jd_requirements(jd_text)
        resume_items = _extract_resume_skill_items(chunks)
        resume_skills = extract_skills(" ".join([c.content for c in chunks]) or raw_text)
        store_skills(resume_skills, "resume")
        store_skills(jd_items, "jd")
        store_jd_requirements_tagged(jd_items, resume_items, job_title)
        ats = agent_3_validator.run(jd_text)

    scores = calculate_dynamic_scores(raw_text, ats, jd_text, job_title)
    result_data = {
        "ats_score": scores["ats_score"],
        "matching_skills": [
            {"requirement": s.requirement, "skill": s.requirement, "similarity_score": s.similarity_score}
            for s in ats.matching_skills
        ],
        "missing_skills": [
            {"requirement": s.requirement, "reason": "Missing skill requirement.", "similarity_score": s.similarity_score}
            for s in ats.missing_skills
        ],
        "partial_matches": [
            {"requirement": s.requirement, "skill": s.requirement, "similarity_score": s.similarity_score}
            for s in ats.partial_matches
        ],
        "summary": ats.summary,
        "breakdown": {
            "skillMatch": scores["skillMatch"],
            "experience": scores["experience"],
            "keywords": scores["keywords"],
            "formatting": scores["formatting"],
        },
        "suggestions": scores["suggestions"],
        "jd_text": jd_text,
        "job_title": job_title,
        "resume_text": raw_text,
    }
    return {
        "scope_id": scope_id,
        "raw_text": raw_text,
        "chunks": chunks,
        "resume_skills": resume_skills,
        "ats": ats,
        "result_data": result_data,
    }


def _persist_resume_upload(filename: Optional[str], contents: bytes) -> Path:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "resumes"
    data_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename or "resume.pdf").name
    dest_path = data_dir / f"{uuid.uuid4().hex[:12]}_{safe_name}"
    dest_path.write_bytes(contents)
    return dest_path


@router.get("/individual/applications")
def get_my_applications(current_user: User = Depends(get_current_user)):
    """Return all job applications submitted by the authenticated candidate."""
    from sqlalchemy.orm import joinedload

    db = SessionLocal()
    try:
        rows = (
            db.query(Resume)
            .options(joinedload(Resume.job))
            .filter(
                Resume.jd_id.isnot(None),
                (Resume.candidate_id == current_user.id) | (Resume.candidate_email == current_user.email),
            )
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .all()
        )
        return [
            {
                "id": r.id,
                "job_id": r.jd_id,
                "job_title": r.job.title if r.job else (r.analysis_data or {}).get("job_title", "Applied Role"),
                "department": r.job.department if r.job else None,
                "location": r.job.location if r.job else None,
                "file_name": r.file_name,
                "ats_score": r.ats_score or 0.0,
                "matching_skills": r.matching_skills or [],
                "missing_skills": r.missing_skills or [],
                "partial_matches": (r.analysis_data or {}).get("partial_matches", []),
                "breakdown": (r.analysis_data or {}).get("breakdown", {}),
                "suggestions": (r.analysis_data or {}).get("suggestions", []),
                "status": (r.analysis_data or {}).get("application_status", "Screened"),
                "applied_at": r.uploaded_at.isoformat() if r.uploaded_at else None,
                "resume_url": f"/api/recruiter/resume/{r.id}/download",
            }
            for r in rows
        ]
    finally:
        db.close()


@router.post("/jobs/{job_id}/preview-match")
async def preview_job_match(
    job_id: int,
    file: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
):
    """Calculate ATS compatibility between candidate resume (uploaded or latest saved) and a job."""
    db = SessionLocal()
    try:
        job = db.query(JobDescription).filter(JobDescription.id == job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        last_resume = (
            db.query(Resume)
            .filter((Resume.candidate_id == current_user.id) | (Resume.candidate_email == current_user.email))
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .first()
        )
    finally:
        db.close()

    temp_path: Optional[Path] = None
    try:
        if file is not None:
            contents = await file.read()
            temp_path = _persist_resume_upload(file.filename, contents)
            target_path = str(temp_path)
            used_file_name = file.filename or "resume.pdf"
        elif last_resume and last_resume.file_path and os.path.exists(last_resume.file_path):
            target_path = last_resume.file_path
            used_file_name = last_resume.file_name
        else:
            raise HTTPException(
                status_code=400,
                detail="Please upload a resume file or scan a resume on your dashboard first.",
            )

        pipeline = _run_ats_pipeline(target_path, job.raw_text, job.title, scope_prefix="preview", jd_id=job_id)
        rd = pipeline["result_data"]
        return {
            "job_id": job.id,
            "job_title": job.title,
            "file_name": used_file_name,
            "ats_score": rd["ats_score"],
            "breakdown": rd["breakdown"],
            "matching_skills": rd["matching_skills"],
            "partial_matches": rd["partial_matches"],
            "missing_skills": rd["missing_skills"],
            "suggestions": rd["suggestions"],
            "summary": rd["summary"],
        }
    finally:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass


@router.post("/individual/apply")
async def apply_to_job(
    job_id: int = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Candidate uploads their resume to apply for a specific job and persists the file permanently."""
    from app.services.vector_store import tag_scope_metadata

    user_id = current_user.id
    logger.info(f"User {user_id} applying to job {job_id} with file: {file.filename}")

    db_session = SessionLocal()
    try:
        job = db_session.query(JobDescription).filter(JobDescription.id == job_id).first()
        candidate = db_session.query(User).filter(User.id == user_id).first()
        already = db_session.query(Resume).filter(
            Resume.jd_id == job_id,
            (Resume.candidate_id == user_id) | (Resume.candidate_email == (candidate.email if candidate else current_user.email)),
        ).first()
    finally:
        db_session.close()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if not candidate:
        raise HTTPException(status_code=404, detail="User not found")
    if already:
        raise HTTPException(status_code=409, detail="You have already applied to this job.")

    contents = await file.read()
    saved_path = _persist_resume_upload(file.filename, contents)
    success = False

    try:
        pipeline = _run_ats_pipeline(str(saved_path), job.raw_text, job.title, scope_prefix="apply", jd_id=job_id)
        result_data = {**pipeline["result_data"], "application_status": "Screened"}

        resume = create_resume(
            candidate_email=candidate.email,
            file_path=str(saved_path),
            file_name=file.filename or saved_path.name,
            jd_id=job_id,
            analysis_data=result_data,
        )
        tag_scope_metadata(pipeline["scope_id"], resume_id=resume.id, jd_id=job_id)
        success = True

        return {
            "status": "success",
            "application_status": "Screened",
            "resume_id": resume.id,
            "job_id": job_id,
            "job_title": job.title,
            "file_name": resume.file_name,
            "ats_score": result_data["ats_score"],
            "breakdown": result_data["breakdown"],
            "matching_skills": result_data["matching_skills"],
            "partial_matches": result_data["partial_matches"],
            "missing_skills": result_data["missing_skills"],
            "suggestions": result_data["suggestions"],
            "matching_count": len(result_data["matching_skills"]),
            "missing_count": len(result_data["missing_skills"]),
        }
    except Exception as e:
        logger.error(f"Apply failed: {e}")
        raise HTTPException(status_code=500, detail=f"Application processing failed: {str(e)}")
    finally:
        if not success and saved_path.exists():
            try:
                saved_path.unlink()
            except Exception:
                pass


@router.post("/individual/apply-existing")
def apply_with_existing_resume(
    job_id: int = Form(...),
    resume_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """Apply to a job using the candidate's existing stored resume."""
    from app.services.vector_store import tag_scope_metadata

    db = SessionLocal()
    try:
        job = db.query(JobDescription).filter(JobDescription.id == job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        already = db.query(Resume).filter(
            Resume.jd_id == job_id,
            (Resume.candidate_id == current_user.id) | (Resume.candidate_email == current_user.email),
        ).first()
        if already:
            raise HTTPException(status_code=409, detail="You have already applied to this job.")

        if resume_id is not None:
            source = db.query(Resume).filter(
                Resume.id == resume_id,
                (Resume.candidate_id == current_user.id) | (Resume.candidate_email == current_user.email),
            ).first()
        else:
            source = db.query(Resume).filter(
                (Resume.candidate_id == current_user.id) | (Resume.candidate_email == current_user.email)
            ).order_by(Resume.uploaded_at.desc(), Resume.id.desc()).first()

        if not source or not source.file_path or not os.path.exists(source.file_path):
            raise HTTPException(status_code=404, detail="No saved resume file found. Please upload a resume file.")

        src_path = Path(source.file_path)
        src_name = source.file_name or src_path.name
    finally:
        db.close()

    copied_path = _persist_resume_upload(src_name, src_path.read_bytes())
    success = False
    try:
        pipeline = _run_ats_pipeline(str(copied_path), job.raw_text, job.title, scope_prefix="apply", jd_id=job_id)
        result_data = {**pipeline["result_data"], "application_status": "Screened"}

        resume = create_resume(
            candidate_email=current_user.email,
            file_path=str(copied_path),
            file_name=src_name,
            jd_id=job_id,
            analysis_data=result_data,
        )
        tag_scope_metadata(pipeline["scope_id"], resume_id=resume.id, jd_id=job_id)
        success = True

        return {
            "status": "success",
            "application_status": "Screened",
            "resume_id": resume.id,
            "job_id": job_id,
            "job_title": job.title,
            "file_name": resume.file_name,
            "ats_score": result_data["ats_score"],
            "breakdown": result_data["breakdown"],
            "matching_skills": result_data["matching_skills"],
            "partial_matches": result_data["partial_matches"],
            "missing_skills": result_data["missing_skills"],
            "suggestions": result_data["suggestions"],
            "matching_count": len(result_data["matching_skills"]),
            "missing_count": len(result_data["missing_skills"]),
        }
    except Exception as e:
        logger.error(f"Apply-existing failed: {e}")
        raise HTTPException(status_code=500, detail=f"Application processing failed: {str(e)}")
    finally:
        if not success and copied_path.exists():
            try:
                copied_path.unlink()
            except Exception:
                pass


class CodeExecuteRequest(BaseModel):
    code: str
    language: str
    test_cases: List[dict]
    entry_function: Optional[str] = None

@router.post("/code/execute")
def execute_code_endpoint(req: CodeExecuteRequest, current_user: User = Depends(get_current_user)):
    logger.info(f"Executing code for language: {req.language}")
    result = execute_code(req.code, req.language, req.test_cases, entry_function=req.entry_function)
    return result

class AssessmentSubmitRequest(BaseModel):
    session_id: str
    interview_answers: List[dict] = []
    resume_id: Optional[int] = 1
    user_id: Optional[int] = None
    mcq_score: float
    dsa_code: str
    dsa_feedback: dict
    integrity_score: Optional[float] = None

@router.post("/individual/submit-assessment")
def submit_assessment(req: AssessmentSubmitRequest, current_user: User = Depends(get_current_user)):
    logger.info(f"Submitting assessment for session: {req.session_id} by user {current_user.id}")
    # Evaluate interview answers using agent_5
    mock_interview_feedback = {}
    if req.interview_answers:
        try:
            mock_interview_feedback = agent_5_interview_evaluator.run(req.interview_answers)
        except Exception as e:
            logger.error(f"[submit-assessment] Interview evaluation failed: {e}")
            mock_interview_feedback = {
                "interview_score": 0.0,
                "overall_impression": "Evaluation unavailable.",
                "strengths": [],
                "areas_for_improvement": ["Unable to evaluate interview answers."],
                "technical_accuracy": "N/A"
            }

    # Authoritative integrity score from persisted session proctoring logs
    session = get_session(req.session_id)
    if session is not None:
        suspicion = float(session.get("suspicion_score") or 0.0)
        authoritative_integrity = round(max(0.0, min(100.0, 100.0 - suspicion)), 1)
    elif req.integrity_score is not None:
        authoritative_integrity = round(max(0.0, min(100.0, float(req.integrity_score))), 1)
    else:
        authoritative_integrity = 100.0

    # Get behavior summary from session-isolated rules engine (active session)
    rules_obj = get_session_behavior_engine(req.session_id)
    behavior_summary = (session.get("behavior_summary") if session else None) or rules_obj.get_behavior_summary()

    assessment = create_assessment(
        resume_id=req.resume_id or 1,
        individual_id=current_user.id,
        mcq_score=req.mcq_score,
        dsa_code=req.dsa_code,
        dsa_feedback=req.dsa_feedback,
        integrity_score=authoritative_integrity,
        behavior_summary=behavior_summary,
        interview_feedback=mock_interview_feedback
    )

    dsa_score = (assessment.dsa_feedback or {}).get("score", 0.0)
    interview_score = (assessment.interview_feedback or {}).get("interview_score", 0.0)
    scores_payload = {
        "mcq_score": assessment.mcq_score,
        "dsa_score": dsa_score,
        "interview_score": interview_score,
        "technical_score": assessment.overall_score,
        "overall_score": assessment.overall_score,
        "integrity_score": assessment.integrity_score,
    }

    if session:
        update_session(req.session_id, "mock_interview_feedback", mock_interview_feedback)
        update_session(req.session_id, "dsa_feedback", assessment.dsa_feedback)
        update_session(req.session_id, "scores", scores_payload)

    return {"status": "success", "assessment_id": assessment.id, "scores": scores_payload}

def generate_llm_suggestions(resume_text: str, jd_text: str, matching_skills: list, missing_skills: list) -> list:
    import requests
    import json
    
    prompt = f"""You are an expert career coach and technical recruiter.
Analyze the candidate's resume relative to the job description requirements.

Matched Skills: {', '.join(matching_skills)}
Missing Skills: {', '.join(missing_skills)}

Resume Content:
{resume_text[:2000]}

Job Description Content:
{jd_text[:1500]}

Generate exactly 3 to 4 actionable, highly specific recommendations for the candidate to improve their resume, cover gaps, or prepare for this role.
Rules:
- Each recommendation must be a single concrete sentence.
- Base them directly on the difference between the resume content and the job description.
- Do not mention ATS score or percentages.
- Return ONLY a JSON list of strings, e.g. ["string 1", "string 2"]. Do not return markdown, backticks, or any other explanation.
"""
    payload = {
        "model": "gemma3:4b",
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 250,
        }
    }
    try:
        resp = requests.post("http://localhost:11434/api/generate", json=payload, timeout=20)
        if resp.status_code == 200:
            raw = resp.json().get("response", "").strip()
            clean = raw.replace("```json", "").replace("```", "").strip()
            start = clean.find("[")
            end = clean.rfind("]") + 1
            if start != -1 and end > start:
                clean = clean[start:end]
            suggestions = json.loads(clean)
            if isinstance(suggestions, list) and all(isinstance(s, str) for s in suggestions):
                return suggestions
    except Exception as e:
        print(f"LLM suggestion generation failed: {e}")
    return []

def calculate_dynamic_scores(resume_text: str, ats_result, jd_text: str, job_title: str) -> dict:
    import re
    
    # 1. Skill Match Score
    matched_count = len(ats_result.matching_skills)
    partial_count = len(ats_result.partial_matches)
    missing_count = len(ats_result.missing_skills)
    total_skills = matched_count + partial_count + missing_count
    
    if total_skills > 0:
        skill_match_score = int(((matched_count + 0.5 * partial_count) / total_skills) * 100)
    else:
        skill_match_score = 70
        
    # 2. Formatting Score (Deduct for missing email, phone, links, length)
    formatting_score = 100
    if not re.search(r"[\w\.-]+@[\w\.-]+\.\w+", resume_text):
        formatting_score -= 15
    if not re.search(r"[\+\(]?\d[\d\s\-\(\)]{6,}\d", resume_text):
        formatting_score -= 15
    if not re.search(r"\b(linkedin\.com|github\.com)\b", resume_text, re.I):
        formatting_score -= 10
        
    word_count = len(resume_text.split())
    if word_count < 100:
        formatting_score -= 20
    elif word_count > 1500:
        formatting_score -= 10
        
    formatting_score = max(50, formatting_score)
    
    # 3. Keyword Score (percentage of matching skills)
    if total_skills > 0:
        keyword_score = int((matched_count / total_skills) * 100)
    else:
        keyword_score = 65
        
    # 4. Experience Relevance Score (years of experience vs seniority)
    experience_score = 75
    years_matches = re.findall(r"(\d+)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?experience", resume_text, re.I)
    resume_years = 0
    if years_matches:
        resume_years = max(int(y) for y in years_matches)
        
    required_years = 1
    job_title_lower = job_title.lower()
    if "senior" in job_title_lower or "sr." in job_title_lower:
        required_years = 5
    elif "lead" in job_title_lower or "principal" in job_title_lower:
        required_years = 8
    elif "junior" in job_title_lower or "jr." in job_title_lower:
        required_years = 0
        
    if resume_years >= required_years:
        experience_score = min(100, 85 + (resume_years - required_years) * 3)
    else:
        experience_score = max(40, 70 - (required_years - resume_years) * 10)
        
    # 5. Overall ATS Score
    ats_score = int(
        skill_match_score * 0.40 +
        keyword_score * 0.30 +
        experience_score * 0.20 +
        formatting_score * 0.10
    )
    # Blend with agent_3's raw score
    ats_score = int((ats_score + ats_result.ats_score) / 2)
    
    # 6. Suggestions
    matching_names = [m.requirement for m in ats_result.matching_skills]
    missing_names = [m.requirement for m in ats_result.missing_skills]
    
    suggestions = generate_llm_suggestions(resume_text, jd_text, matching_names, missing_names)
    
    # Fallback to heuristics if LLM failed
    if not suggestions:
        suggestions = []
        if formatting_score < 90:
            suggestions.append("Add missing contact details (email, phone, LinkedIn or GitHub) in your resume header.")
        if skill_match_score < 75:
            suggestions.append("Incorporate more matching technical skills from the job description to boost matching score.")
        if experience_score < 75:
            suggestions.append("Clarify and highlight years of professional experience corresponding to the seniority level.")
            
        for missing in ats_result.missing_skills:
            suggestions.append(f"Consider adding details or projects showcasing your experience in '{missing.requirement}'.")
            
        if not suggestions:
            suggestions.append("Format is solid! Add more metrics/quantified results to achievements.")
        
    return {
        "ats_score": ats_score,
        "skillMatch": skill_match_score,
        "formatting": formatting_score,
        "keywords": keyword_score,
        "experience": experience_score,
        "suggestions": suggestions
    }

@router.post("/assessment/analyze")
async def analyze_resume_endpoint(
    resume: UploadFile = File(...),
    jd: Optional[str] = Form(None),
    jd_text: Optional[str] = Form(None),
    job_title: str = Form("Target Role"),
    current_user: User = Depends(get_current_user),
):
    logger.info(f"Analyzing resume for job title '{job_title}'")

    user_id = current_user.id
    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    email = user.email if user else current_user.email

    contents = await resume.read()
    dest_path = _persist_resume_upload(resume.filename, contents)
    tmp_path = str(dest_path)
    success = False

    try:
        from app.services.vector_store import tag_scope_metadata
        from app.services.profile_parser import build_genuine_profile_data

        actual_jd = jd or jd_text or "General Skill Assessment"
        pipeline = _run_ats_pipeline(tmp_path, actual_jd, job_title, scope_prefix="analyze")
        ats = pipeline["ats"]
        raw_text = pipeline["raw_text"]
        chunks = pipeline["chunks"]
        resume_skills = pipeline["resume_skills"]
        result_data = dict(pipeline["result_data"])

        profile_data = build_genuine_profile_data(
            user=user,
            email=email,
            chunks=chunks,
            raw_text=raw_text,
            resume_skills=resume_skills,
            ats_score=result_data["ats_score"],
            fallback_summary=ats.summary,
            job_title=job_title,
        )
        result_data["profile_data"] = profile_data

        resume_obj = create_resume(
            candidate_email=email,
            file_path=tmp_path,
            file_name=resume.filename or dest_path.name,
            jd_id=None,
            analysis_data=result_data,
        )
        tag_scope_metadata(pipeline["scope_id"], resume_id=resume_obj.id)

        if user:
            user.skills = clean_skills_list(list(set(user.skills or []) | set(resume_skills)))
            if profile_data.get("location") and not user.location:
                user.location = profile_data["location"]
            if profile_data.get("phone") and not user.phone:
                user.phone = profile_data["phone"]
            if profile_data.get("summary") and not user.bio:
                user.bio = profile_data["summary"]
            db.commit()
            db.refresh(user)

        success = True
        return {
            "status": "success",
            "resume_id": resume_obj.id,
            "resume_url": f"/api/recruiter/resume/{resume_obj.id}/download",
            "analysis": result_data,
            "ats_result": result_data,
            "assessment": {
                "mcqs": [],
                "dsa": {
                    "title": "Coding Assessment",
                    "description": "General code optimization challenge.",
                    "base_code": "",
                },
            },
        }
    except Exception as e:
        logger.error(f"Analyze resume failed: {e}")
        import traceback
        traceback.print_exc()
        try:
            with open("error.log", "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Resume analysis failed: {str(e)}")
    finally:
        db.close()
        if not success and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
