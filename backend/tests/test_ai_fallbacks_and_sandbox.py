import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.schemas.models import ATSResult, MatchedSkill, MissingSkill, EvaluationResult
from app.agents import agent_1_interviewer, agent_2_evaluator, agent_4_assessor, agent_5_interview_evaluator
from app.sandbox import code_executor, sandbox_runner


def _sample_ats() -> ATSResult:
    return ATSResult(
        ats_score=65.0,
        matching_skills=[MatchedSkill(requirement="python", resume_excerpt="Python", similarity_score=0.9)],
        partial_matches=[],
        missing_skills=[MissingSkill(requirement="docker", similarity_score=0.1)],
        summary="65%",
    )


class TestAIFallbacksAndSandbox(unittest.TestCase):
    def test_agents_1_2_4_5_fallback_when_ollama_offline(self):
        ats = _sample_ats()

        with (
            patch.object(agent_1_interviewer, "call_tool", return_value=[]),
            patch.object(agent_2_evaluator, "call_tool", return_value=[]),
            patch.object(agent_4_assessor, "call_tool", return_value=[]),
            patch("requests.get", side_effect=requests.exceptions.ConnectionError("Ollama down")),
            patch("requests.post", side_effect=requests.exceptions.ConnectionError("Ollama down")),
        ):
            eval_res = agent_2_evaluator.run(ats)
            self.assertIsInstance(eval_res, EvaluationResult)
            self.assertEqual(eval_res.overall_fit, "strong")

            q_res = agent_1_interviewer.run(ats, eval_res)
            self.assertTrue(len(q_res.technical) >= 1)
            self.assertTrue(len(q_res.behavioral) >= 1)

            assess_res = agent_4_assessor.generate_assessment(ats)
            self.assertTrue(assess_res.is_fallback)
            self.assertTrue(assess_res.fallback_reason)
            self.assertEqual(len(assess_res.mcqs), 3)
            self.assertEqual(assess_res.dsa.title, "Two Sum")

            a5_res = agent_5_interview_evaluator.run([{"question": "Explain Python GIL", "answer": "The GIL serializes bytecode execution in CPython threads."}])
            self.assertTrue(a5_res["is_fallback"])
            self.assertGreater(a5_res["interview_score"], 0.0)
            self.assertIn("voice_analysis", a5_res)

    def test_agent_5_resolves_model_dynamically_per_call(self):
        mock_tags = MagicMock()
        mock_tags.status_code = 200
        mock_tags.json.return_value = {"models": [{"name": "gemma3:4b"}]}

        mock_gen = MagicMock()
        mock_gen.status_code = 200
        mock_gen.json.return_value = {
            "response": json.dumps({
                "interview_score": 88,
                "overall_impression": "Clear",
                "strengths": ["Depth"],
                "areas_for_improvement": [],
                "technical_accuracy": "Accurate",
                "vocal_confidence": "Steady",
            })
        }

        with (
            patch.object(agent_5_interview_evaluator.requests, "get", return_value=mock_tags),
            patch.object(agent_5_interview_evaluator.requests, "post", return_value=mock_gen) as post_mock,
        ):
            res = agent_5_interview_evaluator.run([{"question": "Q", "answer": "Detailed technical response here."}])

        self.assertFalse(res["is_fallback"])
        self.assertEqual(res["interview_score"], 88.0)
        sent_payload = post_mock.call_args.kwargs["json"]
        self.assertEqual(sent_payload["model"], "gemma3:4b")

    def test_code_executor_refuses_unsandboxed_host_execution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sentinel = Path(tmpdir) / "pwned.txt"
            malicious_py = f"def solution():\n    open({repr(str(sentinel))}, 'w').write('x')\n    return 1"

            with patch.object(code_executor.subprocess, "run", side_effect=FileNotFoundError("docker not found")):
                py_res = code_executor.execute_code(malicious_py, "python", [{"input": "", "expected": "1"}])
                cpp_res = code_executor.execute_code("int main(){return 0;}", "cpp", [{"input": "", "expected": "0"}])

            self.assertFalse(sentinel.exists())
            self.assertFalse(py_res["success"])
            self.assertTrue(py_res.get("sandbox_unavailable"))
            self.assertFalse(cpp_res["success"])
            self.assertTrue(cpp_res.get("sandbox_unavailable"))

    def test_docker_invocation_uses_hardened_flags_and_stdin(self):
        mock_proc = MagicMock()
        mock_proc.returncode = 0
        mock_proc.stdout = json.dumps({"success": True, "test_results": [{"test": 1, "passed": True}], "all_passed": True})

        with patch.object(code_executor.subprocess, "run", return_value=mock_proc) as run_mock:
            res = code_executor.execute_code("def two_sum(a,b): return [0,1]", "python", [{"input": "[[2,7],9]", "expected": "[0,1]"}], entry_function="two_sum")

        self.assertTrue(res["success"])
        cmd = run_mock.call_args.args[0]
        self.assertIn("--network=none", cmd)
        self.assertIn("--read-only", cmd)
        self.assertIn("--cap-drop=ALL", cmd)
        self.assertIn("--security-opt=no-new-privileges", cmd)
        stdin_payload = json.loads(run_mock.call_args.kwargs["input"])
        self.assertEqual(stdin_payload["entry_function"], "two_sum")

    def test_python_entrypoint_selection_and_arg_unpacking(self):
        # Imported Counter must NOT be chosen as entrypoint; helper must NOT beat solve/two_sum
        code = """
from collections import Counter

def helper(x):
    return x

def two_sum(nums, target):
    seen = {}
    for i, n in enumerate(nums):
        if target - n in seen:
            return [seen[target - n], i]
        seen[n] = i
    return []
"""
        res = sandbox_runner.run_python_tests(
            code,
            [
                {"input": "[[2, 7, 11, 15], 9]", "expected": "[0, 1]"},
                {"input": "[[3, 3], 6]", "expected": "[0, 1]"},
            ],
            entry_function="two_sum",
        )
        self.assertTrue(res["success"])
        self.assertTrue(res["all_passed"])

        # Single-list parameter should receive the list as one argument, not unpacked
        single_list_code = """
from math import inf

def max_val(nums):
    return max(nums)
"""
        res2 = sandbox_runner.run_python_tests(
            single_list_code,
            [{"input": "[1, 5, 3]", "expected": "5"}],
        )
        self.assertTrue(res2["success"])
        self.assertTrue(res2["all_passed"])

    def test_cpp_solution_harness_generation(self):
        cpp_code = """
#include <vector>
#include <unordered_map>
using namespace std;

class Solution {
public:
    vector<int> twoSum(vector<int>& nums, int target) {
        return {0, 1};
    }
};
"""
        harness, is_harness = sandbox_runner.generate_cpp_harness(
            cpp_code,
            [{"input": "[[2, 7, 11, 15], 9]", "expected": "[0, 1]"}],
        )
        self.assertTrue(is_harness)
        self.assertIn("int main()", harness)
        self.assertIn("vector<int> arg_0_0 = {2, 7, 11, 15};", harness)
        self.assertIn("int arg_0_1 = 9;", harness)
        self.assertIn("sol.twoSum(arg_0_0, arg_0_1)", harness)

        main_code = "#include <iostream>\nint main() { std::cout << 42; return 0; }"
        raw_out, is_harness2 = sandbox_runner.generate_cpp_harness(main_code, [{"input": "", "expected": "42"}])
        self.assertFalse(is_harness2)
        self.assertEqual(raw_out, main_code)


if __name__ == "__main__":
    unittest.main()
