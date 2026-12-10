import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import database
from app.services import api_utils
from app.api import candidate, interview


class TestAssessmentScoring(unittest.TestCase):
    def test_dsa_and_technical_score_calculations(self):
        self.assertEqual(database.compute_dsa_score({"success": False, "not_run": True, "test_results": []}), 0.0)
        self.assertEqual(
            database.compute_dsa_score({
                "success": True,
                "test_results": [{"passed": True}, {"passed": True}, {"passed": False}],
            }),
            66.7,
        )
        tech = database.compute_technical_score(mcq_score=80.0, dsa_score=100.0, interview_score=60.0, has_interview=True)
        # 80*0.35 + 100*0.40 + 60*0.25 = 28 + 40 + 15 = 83.0
        self.assertEqual(tech, 83.0)

    def test_submit_uses_authoritative_session_integrity_and_matches_results(self):
        database.init_db()
        session_id = api_utils.create_session()
        api_utils.log_integrity_event(session_id, "Suspicious", "Phone usage detected", 40)

        fake_eval = {
            "interview_score": 80.0,
            "overall_impression": "Solid",
            "strengths": ["Clear"],
            "areas_for_improvement": [],
            "technical_accuracy": "Good",
        }

        req = candidate.AssessmentSubmitRequest(
            session_id=session_id,
            interview_answers=[{"question": "Q1", "answer": "Detailed answer about systems."}],
            resume_id=1,
            user_id=2,
            mcq_score=100.0,
            dsa_code="def sol(): pass",
            dsa_feedback={"success": True, "test_results": [{"passed": True}, {"passed": False}]},
            integrity_score=95.0,  # Should be ignored in favor of SessionLog suspicion_score=40
        )

        fake_user = database.User(id=2, email="scoring_test@example.com", role="INDIVIDUAL")
        with patch.object(candidate.agent_5_interview_evaluator, "run", return_value=fake_eval):
            submit_resp = candidate.submit_assessment(req, current_user=fake_user)

        scores = submit_resp["scores"]
        self.assertEqual(scores["integrity_score"], 60.0)
        self.assertEqual(scores["mcq_score"], 100.0)
        self.assertEqual(scores["dsa_score"], 50.0)
        self.assertEqual(scores["interview_score"], 80.0)
        # 100*0.35 + 50*0.40 + 80*0.25 = 35 + 20 + 20 = 75.0
        self.assertEqual(scores["technical_score"], 75.0)
        self.assertEqual(scores["overall_score"], 75.0)

        results_resp = interview.get_results(session_id, current_user=fake_user)
        self.assertEqual(results_resp["integrity_score"], 60.0)
        self.assertEqual(results_resp["scores"]["technical_score"], 75.0)
        self.assertEqual(results_resp["scores"]["dsa_score"], 50.0)
        self.assertEqual(results_resp["scores"]["interview_score"], 80.0)

        # Clean up test DB rows
        db = database.SessionLocal()
        try:
            db.query(database.Assessment).filter(database.Assessment.id == submit_resp["assessment_id"]).delete()
            db.query(database.SessionLog).filter(database.SessionLog.session_id == session_id).delete()
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
