import os
import sys
import time
import unittest
from pathlib import Path
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent.parent))

os.environ.setdefault("TALENTIQ_JWT_SECRET", "test-secret-key-for-rbac-suite")

from app.db import database
from app.api import auth, recruiter


class TestAuthAndRBAC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database.init_db()

    def _register_and_token(self, email: str, role: str):
        req = auth.RegisterRequest(
            email=email,
            password="password123",
            role=role,
            full_name="Test User",
        )
        data = auth.register(req)
        return data["id"], data["token"]

    def _cleanup_user(self, user_id: int):
        db = database.SessionLocal()
        try:
            db.query(database.JobDescription).filter(database.JobDescription.recruiter_id == user_id).delete()
            db.query(database.User).filter(database.User.id == user_id).delete()
            db.commit()
        finally:
            db.close()

    def test_unauthenticated_expired_and_spoofed_tokens_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            auth.get_current_user(authorization=None)
        self.assertEqual(ctx.exception.status_code, 401)

        for bad_tok in ("demo-token-1", "google-token-1", "not.a.jwt"):
            with self.assertRaises(HTTPException) as ctx:
                auth.get_current_user(authorization=f"Bearer {bad_tok}")
            self.assertEqual(ctx.exception.status_code, 401)

        expired_tok = auth.create_jwt_token({
            "user_id": 1,
            "email": "recruiter@demo.ai",
            "role": "RECRUITER",
            "exp": int(time.time()) - 60,
        })
        with self.assertRaises(HTTPException) as ctx:
            auth.get_current_user(authorization=f"Bearer {expired_tok}")
        self.assertEqual(ctx.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx:
            auth.google_auth(auth.GoogleAuthRequest(email="hacker@gmail.com"))
        self.assertEqual(ctx.exception.status_code, 501)

        with self.assertRaises(HTTPException) as ctx:
            auth.register(auth.RegisterRequest(
                email=f"badrole_{time.time_ns()}@example.com",
                password="password123",
                role="ADMIN",
            ))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_rbac_and_ownership_isolation(self):
        ts = time.time_ns()
        cand_id, cand_tok = self._register_and_token(f"cand_{ts}@example.com", "INDIVIDUAL")
        rec1_id, rec1_tok = self._register_and_token(f"rec1_{ts}@example.com", "RECRUITER")
        rec2_id, rec2_tok = self._register_and_token(f"rec2_{ts}@example.com", "RECRUITER")

        try:
            cand_user = auth.get_current_user(authorization=f"Bearer {cand_tok}")
            rec1_user = auth.get_current_user(authorization=f"Bearer {rec1_tok}")
            rec2_user = auth.get_current_user(authorization=f"Bearer {rec2_tok}")

            # Candidate cannot pass recruiter RBAC check
            with self.assertRaises(HTTPException) as ctx:
                auth.require_recruiter(cand_user)
            self.assertEqual(ctx.exception.status_code, 403)

            # JWT drives identity for dashboard and profile updates
            dash = auth.get_user_dashboard(current_user=cand_user)
            self.assertEqual(dash["profile"]["user_id"], cand_id)

            prof = auth.update_profile_endpoint(
                auth.UserUpdate(bio="Updated own bio only"),
                current_user=cand_user,
            )
            self.assertEqual(prof["user"]["email"], f"cand_{ts}@example.com")

            # Recruiter 1 creates a job; Recruiter 2 cannot edit, view candidates, search, or delete it
            auth.require_recruiter(rec1_user)
            job = recruiter.create_job_endpoint(
                recruiter.JobCreateRequest(title="Backend Eng", raw_text="Python FastAPI", requirements=["Python"]),
                current_user=rec1_user,
            )
            job_id = job["id"]

            with self.assertRaises(HTTPException) as ctx:
                recruiter.update_job_endpoint(
                    job_id,
                    recruiter.JobCreateRequest(title="Hacked", raw_text="x", requirements=[]),
                    current_user=rec2_user,
                )
            self.assertEqual(ctx.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx:
                recruiter.get_candidates(job_id, current_user=rec2_user)
            self.assertEqual(ctx.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx:
                recruiter.search_resumes_endpoint("Python", jd_id=job_id, current_user=rec2_user)
            self.assertEqual(ctx.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx:
                recruiter.delete_job_endpoint(job_id, current_user=rec2_user)
            self.assertEqual(ctx.exception.status_code, 403)

            deleted = recruiter.delete_job_endpoint(job_id, current_user=rec1_user)
            self.assertEqual(deleted["status"], "success")
        finally:
            self._cleanup_user(cand_id)
            self._cleanup_user(rec1_id)
            self._cleanup_user(rec2_id)


if __name__ == "__main__":
    unittest.main()
