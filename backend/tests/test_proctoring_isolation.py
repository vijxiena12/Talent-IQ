import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core import dependencies
from app.proctoring.logic.rules import BehaviorEngine


class TestProctoringIsolation(unittest.TestCase):
    def setUp(self):
        dependencies._session_states.clear()

    def tearDown(self):
        dependencies._session_states.clear()

    def test_sessions_are_isolated(self):
        eng_a = dependencies.get_session_behavior_engine("sess-a")
        eng_b = dependencies.get_session_behavior_engine("sess-b")
        self.assertIsNot(eng_a, eng_b)

        fake_face_center = [{
            "eye_contact_pct": 92,
            "pose": {"direction": "center", "pitch_ratio": 0.5, "yaw_ratio": 0.5},
            "landmarks": [SimpleNamespace(y=0.35), SimpleNamespace(y=0.35)],
        }]
        default_pose = {"posture_score": 0, "confidence_level": "unknown"}

        # Session A triggers phone violation (+40)
        res_a = eng_a.analyze([{"label": "cell phone", "conf": 0.9, "bbox": [0, 0, 10, 10]}], fake_face_center, default_pose)
        self.assertEqual(res_a["suspicion_score"], 40)
        self.assertEqual(res_a["status"], "Suspicious")
        self.assertEqual(res_a["alerts"], ["Phone usage detected"])
        self.assertEqual(res_a["new_events"][0]["score_increment"], 40)

        # Session B must remain completely clean (0 suspicion, Normal, confident fallback)
        res_b = eng_b.analyze([{"label": "person", "conf": 0.9, "bbox": [0, 0, 10, 10]}], fake_face_center, default_pose)
        self.assertEqual(res_b["suspicion_score"], 0)
        self.assertEqual(res_b["status"], "Normal")
        self.assertEqual(res_b["alerts"], [])
        self.assertEqual(res_b["behavior"]["confidence_level"], "confident")
        self.assertEqual(res_b["behavior"]["posture_score"], 85)

        summary_a = eng_a.get_behavior_summary()
        summary_b = eng_b.get_behavior_summary()
        self.assertEqual(summary_b["overall_confidence"], "confident")
        self.assertEqual(len(eng_b.get_logs()), 0)
        self.assertEqual(len(eng_a.get_logs()), 1)

    def test_session_ttl_cleanup(self):
        eng = dependencies.get_session_behavior_engine("sess-expired")
        self.assertIn("sess-expired", dependencies._session_states)

        # Simulate expired timestamp
        dependencies._session_states["sess-expired"]["last_access"] = time.time() - (dependencies.SESSION_TTL_SECONDS + 10)
        dependencies.get_session_behavior_engine("sess-fresh")

        self.assertNotIn("sess-expired", dependencies._session_states)
        self.assertIn("sess-fresh", dependencies._session_states)

        dependencies.cleanup_session_proctoring("sess-fresh")
        self.assertNotIn("sess-fresh", dependencies._session_states)


if __name__ == "__main__":
    unittest.main()
