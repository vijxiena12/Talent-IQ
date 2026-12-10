import hashlib
import math
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.schemas.models import ResumeChunk
from app.services import vector_store
from app.agents import agent_3_validator


def _deterministic_embed(text: str) -> list[float]:
    vec = [0.0] * 32
    tokens = str(text).lower().replace(",", " ").split()
    for tok in tokens:
        idx = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16) % 32
        vec[idx] += 1.0
    mag = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / mag for v in vec]


def _deterministic_embed_batch(texts: list[str]) -> list[list[float]]:
    return [_deterministic_embed(t) for t in texts]


class TestChromaDBIsolation(unittest.TestCase):
    def test_chromadb_concurrent_scope_isolation(self):
        scope_a = f"test-scope-a-{uuid.uuid4()}"
        scope_b = f"test-scope-b-{uuid.uuid4()}"

        with (
            patch.object(vector_store, "embed_texts", side_effect=_deterministic_embed_batch),
            patch.object(vector_store, "embed_single", side_effect=_deterministic_embed),
            patch.object(agent_3_validator, "embed_single", side_effect=_deterministic_embed),
        ):
            try:
                def run_candidate(scope_id, skills, jd_items, jd_text, resume_id, jd_id):
                    with vector_store.vector_scope(scope_id=scope_id, jd_id=jd_id):
                        chunks = [
                            ResumeChunk(
                                chunk_id=f"{scope_id}-0",
                                section="skills",
                                content=f"Core skills: {', '.join(skills)}",
                            )
                        ]
                        vector_store.store_resume_chunks(chunks)
                        vector_store.store_skills(skills, "resume")
                        vector_store.store_skills(jd_items, "jd")
                        vector_store.store_jd_requirements_tagged(jd_items, skills, "Role")

                        got_resume_skills = vector_store.get_skills("resume")
                        got_jd_skills = vector_store.get_skills("jd")
                        got_chunks = vector_store.query_resume("skills", n_results=5)
                        ats = agent_3_validator.run(jd_text, verbose=False)
                        vector_store.tag_scope_metadata(scope_id, resume_id=resume_id, jd_id=jd_id)
                        return got_resume_skills, got_jd_skills, got_chunks, ats

                with ThreadPoolExecutor(max_workers=2) as pool:
                    fut_a = pool.submit(
                        run_candidate,
                        scope_a,
                        ["Python", "FastAPI", "PostgreSQL"],
                        ["Python", "FastAPI"],
                        "Looking for Python and FastAPI developer.",
                        101,
                        11,
                    )
                    fut_b = pool.submit(
                        run_candidate,
                        scope_b,
                        ["React", "TypeScript", "Tailwind"],
                        ["React", "TypeScript", "Docker"],
                        "Looking for React, TypeScript, and Docker engineer.",
                        102,
                        12,
                    )
                    res_a = fut_a.result()
                    res_b = fut_b.result()

                r_skills_a, j_skills_a, chunks_a, ats_a = res_a
                r_skills_b, j_skills_b, chunks_b, ats_b = res_b

                self.assertEqual(set(r_skills_a), {"Python", "FastAPI", "PostgreSQL"})
                self.assertEqual(set(j_skills_a), {"Python", "FastAPI"})
                self.assertTrue(all("React" not in c["content"] for c in chunks_a))
                self.assertEqual(ats_a.ats_score, 100.0)

                self.assertEqual(set(r_skills_b), {"React", "TypeScript", "Tailwind"})
                self.assertEqual(set(j_skills_b), {"React", "TypeScript", "Docker"})
                self.assertTrue(all("FastAPI" not in c["content"] for c in chunks_b))
                self.assertEqual(len(ats_b.matching_skills), 2)
                self.assertEqual([m.requirement for m in ats_b.missing_skills], ["docker"])

                # Historical cross-resume search across all persisted scopes
                hits = vector_store.search_historical_resumes("FastAPI PostgreSQL", jd_id=11, k=5)
                self.assertTrue(any(h["resume_id"] == 101 and "FastAPI" in h["content"] for h in hits))
                self.assertTrue(all(h["resume_id"] != 102 for h in hits))
            finally:
                vector_store.clear_scope(scope_a)
                vector_store.clear_scope(scope_b)


if __name__ == "__main__":
    unittest.main()
