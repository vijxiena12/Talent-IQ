import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("TALENTIQ_JWT_SECRET", "phase4-test-secret-key-min-32-chars!!")

from fastapi import UploadFile  # noqa: E402
from app.db import database  # noqa: E402
from app.api import auth, candidate, interview, recruiter  # noqa: E402
from app.schemas.models import ATSResult, MatchedSkill, MissingSkill  # noqa: E402
from app.services import extractor, profile_parser, api_utils, vector_store, jd_extractor, embedder  # noqa: E402


def _run_coro(coro):
    """Drive single-await async FastAPI endpoints without spawning asyncio sockets."""
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value


def _fake_upload(filename: str, content: bytes):
    async def _read():
        return content

    return SimpleNamespace(filename=filename, read=_read)


def _collection_dim() -> int:
    for dim in (32, 384):
        try:
            vector_store.collection.query(query_embeddings=[[0.1] * dim], n_results=1)
            return dim
        except Exception:
            continue
    return 32


def _fake_embed(text: str) -> list[float]:
    return [0.1] * _collection_dim()


def _fake_embed_batch(texts: list[str]) -> list[list[float]]:
    return [_fake_embed(t) for t in texts]


def _make_docx_bytes(lines):
    body_xml = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


class TestCandidatePhase4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database.init_db()

    def test_docx_and_txt_extraction_and_genuine_profile_parser(self):
        lines = [
            "Jane Developer",
            "Austin, TX",
            "EXPERIENCE",
            "Backend Engineer at CloudScale (Jan 2022 - Present)",
            "Built Python and FastAPI microservices.",
            "PROJECTS",
            "Telemetry Engine (2023 - 2024)",
            "Real-time monitoring dashboard in React and TypeScript.",
            "SKILLS",
            "Python, FastAPI, React, TypeScript, SQL",
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            docx_path = Path(tmpdir) / "resume.docx"
            docx_path.write_bytes(_make_docx_bytes(lines))
            txt_path = Path(tmpdir) / "resume.txt"
            txt_path.write_text("\n".join(lines), encoding="utf-8")

            docx_text = extractor.extract_resume_text(str(docx_path))
            txt_text = extractor.extract_resume_text(str(txt_path))
            self.assertIn("Backend Engineer at CloudScale", docx_text)
            self.assertIn("Telemetry Engine", txt_text)

            chunks = extractor.extract_resume(str(docx_path))
            prof = profile_parser.build_genuine_profile_data(
                user=None,
                email="jane@example.com",
                chunks=chunks,
                raw_text=docx_text,
                resume_skills=["python", "fastapi", "react"],
                ats_score=84.0,
            )
            self.assertEqual(prof["location"], "Austin, TX")
            self.assertIsNone(prof["phone"])
            self.assertEqual(len(prof["experience"]), 1)
            self.assertEqual(prof["experience"][0]["company"], "CloudScale")
            self.assertIn("Jan 2022 - Present", prof["experience"][0]["period"])
            self.assertEqual(len(prof["projects"]), 1)
            self.assertEqual(prof["projects"][0]["period"], "2023 - 2024")

    def test_no_fabricated_profile_defaults_when_resume_is_minimal(self):
        minimal_chunks = extractor.chunk_resume("SKILLS\nPython, SQL\n")
        prof = profile_parser.build_genuine_profile_data(
            user=None,
            email="minimal@example.com",
            chunks=minimal_chunks,
            raw_text="SKILLS\nPython, SQL",
            resume_skills=["python", "sql"],
        )
        self.assertIsNone(prof["phone"])
        self.assertIsNone(prof["location"])
        self.assertEqual(prof["experience"], [])
        self.assertEqual(prof["projects"], [])

    def test_apply_persists_file_and_dashboard_separates_scans_apps_assessments(self):
        cand = database.create_user(
            f"cand_p4_{os.getpid()}_{id(self)}@example.com",
            "password123",
            "INDIVIDUAL",
            full_name="Phase4 Candidate",
        )
        rec = database.create_user(
            f"rec_p4_{os.getpid()}_{id(self)}@example.com",
            "password123",
            "RECRUITER",
            full_name="Phase4 Recruiter",
        )
        job = database.create_job(
            recruiter_id=rec.id,
            title="Platform Engineer",
            raw_text="Need Python, FastAPI, Docker.",
            requirements=["python", "fastapi", "docker"],
            location="Remote",
            department="Platform",
        )

        mock_ats = ATSResult(
            ats_score=78.0,
            matching_skills=[MatchedSkill(requirement="python", resume_excerpt="Built Python microservices", similarity_score=0.95)],
            partial_matches=[MatchedSkill(requirement="fastapi", resume_excerpt="Built FastAPI services", similarity_score=0.65)],
            missing_skills=[MissingSkill(requirement="docker", similarity_score=0.2)],
            summary="Strong Python match.",
        )

        resume_txt = b"Austin, TX\nEXPERIENCE\nAPI Engineer at DataCorp (2021 - 2023)\nBuilt FastAPI services.\nSKILLS\nPython, FastAPI\n"
        upload_scan = _fake_upload("scan_resume.txt", resume_txt)
        upload_apply = _fake_upload("apply_resume.txt", resume_txt)

        with patch("app.agents.agent_3_validator.run", return_value=mock_ats), \
             patch("app.api.candidate.generate_llm_suggestions", return_value=["Highlight Docker projects."]), \
             patch.object(embedder, "embed_texts", side_effect=_fake_embed_batch), \
             patch.object(embedder, "embed_single", side_effect=_fake_embed), \
             patch.object(vector_store, "embed_texts", side_effect=_fake_embed_batch), \
             patch.object(vector_store, "embed_single", side_effect=_fake_embed), \
             patch.object(jd_extractor, "_extract_jd_requirements", return_value=["python", "fastapi", "docker"]), \
             patch.object(jd_extractor, "_extract_resume_skill_items", return_value=["python", "fastapi"]):
            scan_res = _run_coro(
                candidate.analyze_resume_endpoint(
                    resume=upload_scan,
                    jd="Need Python and FastAPI",
                    jd_text=None,
                    job_title="API Role",
                    current_user=cand,
                )
            )
            self.assertEqual(scan_res["status"], "success")
            self.assertTrue(scan_res["analysis"]["resume_text"].startswith("Austin, TX"))

            apply_res = _run_coro(
                candidate.apply_to_job(
                    job_id=job.id,
                    file=upload_apply,
                    current_user=cand,
                )
            )
            self.assertEqual(apply_res["status"], "success")

        applied_row = database.get_resume_by_id(apply_res["resume_id"])
        self.assertIsNotNone(applied_row)
        self.assertTrue(os.path.exists(applied_row.file_path), "Applied resume file must be permanently stored, not deleted!")

        apps = candidate.get_my_applications(current_user=cand)
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["job_id"], job.id)
        self.assertEqual(apps[0]["status"], "Screened")

        synced = candidate.sync_profile_from_resume(current_user=cand)
        self.assertEqual(synced["status"], "synced")
        self.assertTrue(synced["has_resume"])
        self.assertIsNone(synced["profile"]["phone"])

        edited = candidate.update_individual_profile(
            candidate.ProfileUpdateRequest(title="Senior API Engineer", location="Seattle, WA"),
            current_user=cand,
        )
        self.assertEqual(edited["profile"]["title"], "Senior API Engineer")
        self.assertEqual(edited["profile"]["location"], "Seattle, WA")

        dash = auth.get_user_dashboard(current_user=cand)
        self.assertEqual(len(dash["assessments"]), 0)
        self.assertEqual(len(dash["history"]), 0)
        self.assertGreaterEqual(len(dash["resume_scans"]), 1)
        self.assertEqual(len(dash["applications"]), 1)
        self.assertIsNotNone(dash["dashboard_state"])
        self.assertIn("analysisResult", dash["dashboard_state"])

        # Cleanup persisted test resume files
        scan_row = database.get_resume_by_id(scan_res["resume_id"])
        for row in (scan_row, applied_row):
            if row and row.file_path and os.path.exists(row.file_path):
                os.remove(row.file_path)

    def test_browser_proctor_event_logs_to_session(self):
        cand = database.create_user(
            f"proc_p4_{os.getpid()}_{id(self)}@example.com",
            "password123",
            "INDIVIDUAL",
        )
        sid = api_utils.create_session()
        api_utils.update_session(sid, "user_id", cand.id)

        resp = interview.log_browser_proctor_event(
            interview.BrowserIntegrityEventRequest(
                session_id=sid,
                event_type="Tab Switch",
                message="Candidate switched browser tab during interview.",
                score_increment=10,
            ),
            current_user=cand,
        )
        self.assertEqual(resp["status"], "logged")
        self.assertEqual(resp["suspicion_score"], 10.0)
        self.assertEqual(resp["integrity_score"], 90.0)


if __name__ == "__main__":
    unittest.main()
