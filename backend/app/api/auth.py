from fastapi import APIRouter, HTTPException, Header, Query, Depends
from pydantic import BaseModel
from typing import List, Optional
from app.db.database import create_user, authenticate_user, update_user_profile, SessionLocal, User, Assessment, Resume
from app.core.logger import logger
import base64
import json
import hmac
import hashlib
import os
import secrets
import time

_env_secret = os.getenv("TALENTIQ_JWT_SECRET") or os.getenv("JWT_SECRET")
if not _env_secret:
    logger.warning("TALENTIQ_JWT_SECRET / JWT_SECRET not set; generating ephemeral signing key for this process.")
    _env_secret = secrets.token_urlsafe(32)
SECRET_KEY = _env_secret
ALLOWED_ROLES = {"INDIVIDUAL", "RECRUITER"}

router = APIRouter(prefix="/api/auth", tags=["auth"])
user_router = APIRouter(prefix="/api/user", tags=["user"])

def base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('utf-8').replace('=', '')

def base64url_decode(data: str) -> bytes:
    padding = '=' * (4 - (len(data) % 4))
    return base64.urlsafe_b64decode(data + padding)

def create_jwt_token(payload: dict) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    header_json = json.dumps(header, separators=(',', ':')).encode('utf-8')
    payload_json = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    
    header_b64 = base64url_encode(header_json)
    payload_b64 = base64url_encode(payload_json)
    
    signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
    signature = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
    signature_b64 = base64url_encode(signature)
    
    return f"{header_b64}.{payload_b64}.{signature_b64}"

def decode_jwt_token(token: str) -> Optional[dict]:
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None
        header_b64, payload_b64, signature_b64 = parts
        
        signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
        expected_signature = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
        expected_signature_b64 = base64url_encode(expected_signature)
        
        if not hmac.compare_digest(signature_b64.encode('utf-8'), expected_signature_b64.encode('utf-8')):
            return None
            
        payload_bytes = base64url_decode(payload_b64)
        payload = json.loads(payload_bytes.decode('utf-8'))
        exp = payload.get("exp")
        if not isinstance(exp, (int, float)) or time.time() > float(exp):
            return None
        return payload
    except Exception:
        return None


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required.")
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid authorization header.")
    return parts[1].strip()


def get_current_user(authorization: Optional[str] = Header(None)) -> User:
    token = _extract_bearer_token(authorization)
    payload = decode_jwt_token(token)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    try:
        user_id = int(payload["user_id"])
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token subject.")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        db.expunge(user)
        return user
    finally:
        db.close()


def require_recruiter(current_user: User = Depends(get_current_user)) -> User:
    if (current_user.role or "").upper() != "RECRUITER":
        raise HTTPException(status_code=403, detail="Recruiter access required.")
    return current_user


class RegisterRequest(BaseModel):
    email: str
    password: str
    role: str
    full_name: Optional[str] = None
    name: Optional[str] = None

class LoginRequest(BaseModel):
    email: str
    password: str

class GoogleAuthRequest(BaseModel):
    email: str

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    bio: Optional[str] = None
    location: Optional[str] = None
    phone: Optional[str] = None
    headline: Optional[str] = None
    avatar_url: Optional[str] = None
    skills: Optional[List[str]] = None
    experience_years: Optional[int] = None

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

@router.post("/register")
def register(req: RegisterRequest):
    logger.info(f"Registering new user: {req.email}")
    role = (req.role or "").upper().strip()
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role. Must be INDIVIDUAL or RECRUITER.")
    try:
        full_name = req.full_name or req.name
        user = create_user(req.email, req.password, role, full_name=full_name)
        payload = {"user_id": user.id, "email": user.email, "role": user.role, "exp": int(time.time()) + 86400 * 30}
        token = create_jwt_token(payload)
        return {"id": user.id, "email": user.email, "role": user.role, "token": token}
    except Exception as e:
        logger.error(f"Registration error: {e}")
        if "UNIQUE constraint" in str(e):
            raise HTTPException(status_code=400, detail="Email already registered")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/login")
def login(req: LoginRequest):
    logger.info(f"Login attempt for: {req.email}")
    user = authenticate_user(req.email, req.password)
    if not user:
        logger.warning(f"Invalid credentials for: {req.email}")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    payload = {"user_id": user.id, "email": user.email, "role": user.role, "exp": int(time.time()) + 86400 * 30}
    token = create_jwt_token(payload)
    return {"id": user.id, "email": user.email, "role": user.role, "token": token}

@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {"id": current_user.id, "email": current_user.email, "role": current_user.role, "full_name": current_user.full_name}

@router.post("/google")
def google_auth(req: GoogleAuthRequest):
    raise HTTPException(
        status_code=501,
        detail="Google OAuth login is disabled because ID-token verification is not configured. Use email/password."
    )

@user_router.put("/profile")
def update_profile_endpoint(req: UserUpdate, current_user: User = Depends(get_current_user)):
    user_id = current_user.id
    logger.info(f"Updating profile for user_id: {user_id}")
    try:
        # Check if email is already in use by another user
        if req.email:
            db = SessionLocal()
            try:
                existing_user = db.query(User).filter(User.email == req.email, User.id != user_id).first()
                if existing_user:
                    raise HTTPException(status_code=400, detail="Email is already in use by another account")
            finally:
                db.close()
                
        user = update_user_profile(user_id, req.dict(exclude_unset=True))
        if not user:
            logger.error(f"User {user_id} not found during profile update")
            raise HTTPException(status_code=404, detail="User not found")
        return {"status": "success", "user": {
            "full_name": user.full_name,
            "email": user.email,
            "bio": user.bio,
            "location": user.location,
            "phone": user.phone,
            "headline": user.headline,
            "avatar_url": user.avatar_url,
            "skills": user.skills,
            "experience_years": user.experience_years
        }}
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error updating user profile: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@user_router.post("/change-password")
def change_password_endpoint(req: ChangePasswordRequest, current_user: User = Depends(get_current_user)):
    user_id = current_user.id
    logger.info(f"Changing password for user_id: {user_id}")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        from app.db.database import pwd_context
        if not pwd_context.verify(req.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Incorrect current password")
            
        user.password_hash = pwd_context.hash(req.new_password)
        db.commit()
        return {"status": "success", "message": "Password changed successfully"}
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error changing password for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()

@user_router.get("/dashboard")
def get_user_dashboard(current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        resolved_id = current_user.id
        user = db.query(User).filter(User.id == resolved_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
            
        from app.db.database import get_assessments_by_user, JobDescription
        from sqlalchemy.orm import joinedload

        assessments = get_assessments_by_user(resolved_id)
        assessments_data = [
            {
                "id": a.id,
                "resume_id": a.resume_id,
                "mcq_score": a.mcq_score,
                "dsa_score": (a.dsa_feedback or {}).get("score", 0.0),
                "interview_score": (a.interview_feedback or {}).get("interview_score", 0.0),
                "integrity_score": a.integrity_score,
                "overall_score": a.overall_score,
                "interview_feedback": a.interview_feedback or {},
                "behavior_summary": a.behavior_summary or {},
                "dsa_feedback": a.dsa_feedback or {},
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            }
            for a in assessments
        ]

        def get_skill_names(skills_list):
            out = []
            for s in (skills_list or []):
                if isinstance(s, dict):
                    req = s.get("requirement") or s.get("skill") or ""
                else:
                    req = str(s)
                if req:
                    out.append(req)
            return out

        # Fetch all candidate resumes separated cleanly into standalone scans vs job applications
        user_resumes = (
            db.query(Resume)
            .options(joinedload(Resume.job))
            .filter((Resume.candidate_id == resolved_id) | (Resume.candidate_email == user.email))
            .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
            .all()
        )

        resume_scans = []
        applications = []
        for r in user_resumes:
            analysis_data = r.analysis_data or {}
            ats_result = analysis_data.get("ats_result", analysis_data)
            matched_names = get_skill_names(r.matching_skills or ats_result.get("matching_skills"))
            missing_names = get_skill_names(r.missing_skills or ats_result.get("missing_skills"))
            partial_names = get_skill_names(ats_result.get("partial_matches"))
            suggestions_list = ats_result.get("suggestions") or []
            if not suggestions_list and r.missing_skills:
                suggestions_list = [
                    s.get("reason", s.get("requirement", "")) if isinstance(s, dict) else str(s)
                    for s in r.missing_skills
                ]

            scan_entry = {
                "id": r.id,
                "file_name": r.file_name,
                "job_title": ats_result.get("job_title") or (r.job.title if r.job else "Resume ATS Scan"),
                "ats_score": r.ats_score or 0.0,
                "matching_skills": matched_names,
                "missing_skills": missing_names,
                "partial_matches": partial_names,
                "breakdown": ats_result.get("breakdown") or {},
                "suggestions": suggestions_list,
                "summary": ats_result.get("summary") or "",
                "uploaded_at": r.uploaded_at.isoformat() if r.uploaded_at else None,
                "resume_url": f"/api/recruiter/resume/{r.id}/download",
            }
            if r.jd_id is None:
                resume_scans.append(scan_entry)
            else:
                applications.append({
                    **scan_entry,
                    "job_id": r.jd_id,
                    "job_title": r.job.title if r.job else scan_entry["job_title"],
                    "department": r.job.department if r.job else None,
                    "location": r.job.location if r.job else None,
                    "status": analysis_data.get("application_status") or "Screened",
                    "applied_at": r.uploaded_at.isoformat() if r.uploaded_at else None,
                })

        profile_data = {
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name or user.email.split("@")[0].title(),
            "bio": user.bio,
            "location": user.location,
            "phone": user.phone,
            "headline": user.headline,
            "avatar_url": user.avatar_url,
            "skills": user.skills or [],
            "experience_years": user.experience_years,
            "total_assessments": len(assessments_data),
            "total_scans": len(resume_scans),
            "total_applications": len(applications),
            "average_score": (
                round(sum(a["overall_score"] for a in assessments_data) / len(assessments_data), 1)
                if assessments_data
                else 0
            ),
        }

        suggestions_data = {
            "suggestions": [
                "Upload your resume and compare it with a job description.",
                "Get tailored advice on skills and format improvements.",
                "Boost ATS compatibility with clear resume structure.",
            ]
        }

        # Prefer latest standalone scan (fallback to latest resume overall) for restoring dashboard state
        latest_scan = None
        if user_resumes:
            standalone = [r for r in user_resumes if r.jd_id is None]
            latest_scan = standalone[0] if standalone else user_resumes[0]

        dashboard_state = None
        if latest_scan:
            analysis_data = latest_scan.analysis_data or {}
            ats_result = analysis_data.get("ats_result", analysis_data)
            matching_skills_names = get_skill_names(latest_scan.matching_skills or ats_result.get("matching_skills"))
            missing_skills_names = get_skill_names(latest_scan.missing_skills or ats_result.get("missing_skills"))
            partial_matches_names = get_skill_names(ats_result.get("partial_matches"))

            suggestions_list = ats_result.get("suggestions") or []
            if not suggestions_list:
                suggestions_list = [
                    s.get("reason", s.get("requirement", "")) if isinstance(s, dict) else str(s)
                    for s in (latest_scan.missing_skills or [])
                ]
            if not suggestions_list:
                suggestions_list = ["Resume analysed. Ready for next assessment."]

            suggestions_data = {
                "missing_skills": latest_scan.missing_skills or [],
                "matching_skills": latest_scan.matching_skills or [],
                "partial_matches": ats_result.get("partial_matches") or [],
                "ats_score": latest_scan.ats_score or 0.0,
                "file_name": latest_scan.file_name,
                "suggestions": suggestions_list,
            }

            raw_breakdown = ats_result.get("breakdown")
            if not raw_breakdown and latest_scan.ats_score:
                raw_breakdown = {
                    "skillMatch": int(latest_scan.ats_score),
                    "experience": None,
                    "keywords": None,
                    "formatting": None,
                }

            dashboard_state = {
                "resumeId": latest_scan.id,
                "resumeName": latest_scan.file_name,
                "resumeText": ats_result.get("resume_text") or "",
                "resumeUrl": f"/api/recruiter/resume/{latest_scan.id}/download",
                "uploadedAt": latest_scan.uploaded_at.isoformat() if latest_scan.uploaded_at else None,
                "jobTitle": ats_result.get("job_title") or "Resume ATS Scan",
                "jobDescription": ats_result.get("jd_text") or "",
                "analysisResult": {
                    "finalScore": latest_scan.ats_score or 0.0,
                    "ats_score": latest_scan.ats_score or 0.0,
                    "breakdown": raw_breakdown or {},
                    "matchingSkills": matching_skills_names,
                    "partialMatches": partial_matches_names,
                    "missingSkills": missing_skills_names,
                    "suggestions": suggestions_list,
                    "summary": ats_result.get("summary") or "",
                },
            }

        return {
            "profile": profile_data,
            "history": assessments_data,
            "assessments": assessments_data,
            "resume_scans": resume_scans,
            "applications": applications,
            "suggestions": suggestions_data,
            "dashboard_state": dashboard_state,
        }
    finally:
        db.close()
