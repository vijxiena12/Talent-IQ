from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from pathlib import Path
import sys

# Ensure backend root directory is in path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import init_db, get_user_by_email, create_user, SessionLocal
from app.api.auth import router as auth_router, user_router
from app.api.recruiter import router as recruiter_router
from app.api.candidate import router as candidate_router
from app.api.interview import router as interview_router
from app.core.logger import logger

# Initialize Database & Demo Users
init_db()
db = SessionLocal()
try:
    if not get_user_by_email("recruiter@demo.ai"):
        create_user("recruiter@demo.ai", "password123", "RECRUITER")
        logger.info("Created demo recruiter account: recruiter@demo.ai")
    if not get_user_by_email("candidate@demo.ai"):
        create_user("candidate@demo.ai", "password123", "INDIVIDUAL")
        logger.info("Created demo candidate account: candidate@demo.ai")
finally:
    db.close()

# Create FastAPI App
app = FastAPI(
    title="TalentIQ API",
    version="3.0.0 (Modularized & Persistent)",
    description="Enterprise-ready modular API for TalentIQ AI Platform"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth_router)
app.include_router(user_router)
app.include_router(recruiter_router)
app.include_router(candidate_router)
app.include_router(interview_router)

@app.get("/api/health", tags=["health"])
def health_check():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat(), "modular": True}

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting TalentIQ Backend Server...")
    uvicorn.run(app, host="0.0.0.0", port=8000)