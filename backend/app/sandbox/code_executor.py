import json
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional

DOCKER_IMAGE = "code-sandbox:latest"
TIMEOUT_SECONDS = 5


def run_docker_container(
    code: str,
    language: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute code inside an isolated, network-disabled Docker container."""
    lang_norm = language.lower()
    if lang_norm in ("py", "python"):
        lang_norm = "python"
    elif lang_norm in ("c++", "cpp"):
        lang_norm = "cpp"
    else:
        return {"success": False, "error": f"Unsupported language: {language}", "test_results": []}

    payload = json.dumps({
        "code": code,
        "language": lang_norm,
        "test_cases": test_cases,
        "entry_function": entry_function,
    })

    try:
        result = subprocess.run(
            [
                "docker", "run", "--rm", "-i",
                "--network=none",
                "--read-only",
                "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--memory=256m",
                "--cpus=1",
                "--pids-limit=64",
                DOCKER_IMAGE,
            ],
            input=payload,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS + 5,
        )

        if result.returncode == 0:
            try:
                return json.loads(result.stdout.strip())
            except json.JSONDecodeError:
                return {"success": True, "output": result.stdout, "test_results": []}

        stderr = result.stderr or ""
        if (
            "docker: error during connect" in stderr
            or "The system cannot find the file specified" in stderr
            or "Cannot connect to the Docker daemon" in stderr
            or "Unable to find image" in stderr
        ):
            return {
                "success": False,
                "error": "Isolated sandbox environment (Docker) is required and currently unavailable.",
                "sandbox_unavailable": True,
                "details": stderr.strip(),
                "test_results": [],
            }
        return {"success": False, "error": stderr.strip() or "Execution failed", "test_results": []}

    except subprocess.TimeoutExpired:
        return {"success": False, "error": f"Execution timed out after {TIMEOUT_SECONDS} seconds", "test_results": []}
    except FileNotFoundError:
        return {
            "success": False,
            "error": "Isolated sandbox environment (Docker) is not installed on this host.",
            "sandbox_unavailable": True,
            "test_results": [],
        }
    except Exception as e:
        return {"success": False, "error": str(e), "test_results": []}


def build_sandbox_image():
    """Build the sandbox Docker image."""
    repo_root = Path(__file__).resolve().parents[3]
    dockerfile_path = repo_root / "docker" / "Dockerfile.sandbox"

    try:
        subprocess.run(
            ["docker", "build", "-t", DOCKER_IMAGE, "-f", str(dockerfile_path), str(repo_root)],
            check=True,
            capture_output=True,
        )
        return True
    except subprocess.CalledProcessError as e:
        print(f"Failed to build Docker image: {e.stderr}")
        return False


def execute_python(
    code: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute Python code strictly inside the isolated Docker sandbox."""
    if "using namespace std" in code or "#include <" in code:
        return {"success": False, "error": "C++ code detected in Python runtime. Please switch to C++ mode.", "test_results": []}
    return run_docker_container(code, "python", test_cases, entry_function=entry_function)


def execute_cpp(
    code: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute C++ code strictly inside the isolated Docker sandbox."""
    return run_docker_container(code, "cpp", test_cases, entry_function=entry_function)


def execute_code(
    code: str,
    language: str,
    test_cases: Optional[List[Dict[str, Any]]] = None,
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute code in the specified language inside an isolated Docker sandbox."""
    if test_cases is None:
        test_cases = [{"input": "", "expected": ""}]

    lang_lower = language.lower()
    if lang_lower in ["python", "py"]:
        return execute_python(code, test_cases, entry_function=entry_function)
    elif lang_lower in ["cpp", "c++"]:
        return execute_cpp(code, test_cases, entry_function=entry_function)
    else:
        return {"success": False, "error": f"Unsupported language: {language}", "test_results": []}
