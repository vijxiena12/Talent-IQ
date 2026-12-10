import ast
import inspect
import json
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


def _discover_python_definitions(code: str) -> Tuple[List[str], Dict[str, List[str]]]:
    """Use AST to discover top-level function names and class methods defined in user code."""
    tree = ast.parse(code)
    top_funcs: List[str] = []
    class_methods: Dict[str, List[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            top_funcs.append(node.name)
        elif isinstance(node, ast.ClassDef):
            methods = [
                sub.name
                for sub in node.body
                if isinstance(sub, ast.FunctionDef) and not sub.name.startswith("_")
            ]
            class_methods[node.name] = methods
    return top_funcs, class_methods


def select_python_entrypoint(
    code: str,
    namespace: Dict[str, Any],
    entry_function: Optional[str] = None,
) -> Callable[..., Any]:
    """Select the candidate's target callable safely without picking imported symbols."""
    top_funcs, class_methods = _discover_python_definitions(code)

    if entry_function:
        if entry_function in top_funcs and callable(namespace.get(entry_function)):
            return namespace[entry_function]
        if "Solution" in class_methods and entry_function in class_methods["Solution"]:
            sol_cls = namespace.get("Solution")
            if sol_cls is not None:
                return getattr(sol_cls(), entry_function)

    if "Solution" in class_methods and class_methods["Solution"]:
        sol_cls = namespace.get("Solution")
        if sol_cls is not None:
            methods = class_methods["Solution"]
            for preferred in ("solve", "solution"):
                if preferred in methods:
                    return getattr(sol_cls(), preferred)
            return getattr(sol_cls(), methods[0])

    for preferred in ("solution", "solve", "main"):
        if preferred in top_funcs and callable(namespace.get(preferred)):
            return namespace[preferred]

    non_helpers = [f for f in top_funcs if not f.startswith("helper")]
    candidates = non_helpers or top_funcs
    for name in candidates:
        fn = namespace.get(name)
        if callable(fn):
            return fn

    raise ValueError("No function defined in code. Please define a solution function or class Solution.")


def _parse_test_args(input_val: Any, target_func: Callable[..., Any]) -> Tuple[List[Any], Dict[str, Any]]:
    if input_val == "" or input_val is None:
        return [], {}

    params = [
        p
        for p in inspect.signature(target_func).parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]

    if isinstance(input_val, str):
        try:
            parsed = json.loads(input_val)
        except Exception:
            parts = [x.strip() for x in input_val.split(",")]
            return parts, {}
    else:
        parsed = input_val

    if isinstance(parsed, dict):
        param_names = {p.name for p in params}
        if param_names and set(parsed.keys()).issubset(param_names):
            return [], parsed
        return [parsed], {}

    if isinstance(parsed, list):
        if len(params) == 1 and len(parsed) != 1:
            return [parsed], {}
        if len(params) == 1 and len(parsed) == 1 and isinstance(parsed[0], list):
            return parsed, {}
        if len(params) == 1 and len(parsed) == 1:
            return [parsed], {}
        return parsed, {}

    return [parsed], {}


def _values_match(actual: Any, expected: Any) -> bool:
    if isinstance(expected, str):
        exp_str = expected.strip()
        try:
            norm = re.sub(r"\bTrue\b", "true", exp_str)
            norm = re.sub(r"\bFalse\b", "false", norm)
            norm = re.sub(r"\bNone\b", "null", norm)
            exp_obj = json.loads(norm)
            if actual == exp_obj:
                return True
        except Exception:
            pass
        return str(actual).strip().lower() == exp_str.lower()
    return actual == expected


def run_python_tests(
    code: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute Python solution against test cases (intended to run inside isolated container)."""
    try:
        exec_globals: Dict[str, Any] = {}
        exec(compile(code, "<solution>", "exec"), exec_globals)
        target_func = select_python_entrypoint(code, exec_globals, entry_function=entry_function)
    except Exception as exc:
        return {"success": False, "error": str(exc), "trace": traceback.format_exc(), "test_results": []}

    results = []
    all_passed = True

    for i, tc in enumerate(test_cases or []):
        input_val = tc.get("input", "")
        expected = tc.get("expected", "")
        try:
            args, kwargs = _parse_test_args(input_val, target_func)
            output = target_func(*args, **kwargs)
            actual_str = json.dumps(output) if isinstance(output, (list, dict, bool)) else str(output)
            passed = _values_match(output, expected)
            if not passed:
                all_passed = False
            results.append({
                "test": i + 1,
                "input": input_val,
                "expected": str(expected),
                "actual": actual_str,
                "passed": passed,
            })
        except Exception as run_err:
            all_passed = False
            results.append({
                "test": i + 1,
                "input": input_val,
                "expected": str(expected),
                "actual": f"Runtime Error: {run_err}",
                "passed": False,
            })

    return {"success": True, "output": "Executed", "test_results": results, "all_passed": all_passed}


_CPP_METHOD_RE = re.compile(
    r"class\s+Solution\s*\{[\s\S]*?public\s*:\s*"
    r"([A-Za-z_][\w:<>\s\*&]*?)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)",
    re.MULTILINE,
)


def _strip_cpp_type(raw_type: str) -> str:
    t = raw_type.replace("const ", "").replace("&", "").replace("std::", "")
    return " ".join(t.split())


def _cpp_literal(val: Any, cpp_type: str) -> str:
    norm = _strip_cpp_type(cpp_type)
    if norm in ("int", "long", "long long"):
        return str(int(val))
    if norm in ("double", "float"):
        return str(float(val))
    if norm == "bool":
        return "true" if bool(val) else "false"
    if norm == "string":
        escaped = str(val).replace("\\", "\\\\").replace('"', '\\"')
        return f'string("{escaped}")'
    if norm.startswith("vector<vector<"):
        inner_type = norm[len("vector<"):-1]
        elems = ", ".join(_cpp_literal(x, inner_type) for x in (val or []))
        return f"{{{elems}}}"
    if norm.startswith("vector<"):
        inner_type = norm[len("vector<"):-1]
        elems = ", ".join(_cpp_literal(x, inner_type) for x in (val or []))
        return f"{{{elems}}}"
    return str(val)


def _parse_cpp_params(params_str: str) -> List[Tuple[str, str]]:
    if not params_str or params_str.strip() == "void":
        return []
    params = []
    depth = 0
    current = []
    for ch in params_str:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        if ch == "," and depth == 0:
            params.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        params.append("".join(current).strip())

    parsed = []
    for idx, p in enumerate(params):
        tokens = p.rsplit(" ", 1)
        if len(tokens) == 2:
            ptype, pname = tokens[0].strip(), tokens[1].strip().lstrip("&*")
        else:
            ptype, pname = tokens[0].strip(), f"arg{idx}"
        parsed.append((ptype, pname))
    return parsed


def generate_cpp_harness(
    code: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Tuple[str, bool]:
    """
    Return (cpp_source, is_solution_harness).
    If code defines main(), returns code unmodified with is_solution_harness=False.
    If code defines class Solution, wraps it with a typed C++17 test harness.
    """
    if re.search(r"\bint\s+main\s*\(", code):
        return code, False

    match = _CPP_METHOD_RE.search(code)
    if not match:
        raise ValueError("C++ code must define either int main() or class Solution with a public method.")

    ret_type, method_name, params_str = match.group(1).strip(), match.group(2).strip(), match.group(3).strip()
    if entry_function and entry_function != method_name:
        specific = re.search(
            rf"([A-Za-z_][\w:<>\s\*&]*?)\s+{re.escape(entry_function)}\s*\(([^)]*)\)",
            code,
        )
        if specific:
            ret_type, method_name, params_str = specific.group(1).strip(), entry_function, specific.group(2).strip()

    params = _parse_cpp_params(params_str)

    tc_blocks = []
    for idx, tc in enumerate(test_cases or []):
        raw_input = tc.get("input", "")
        if isinstance(raw_input, str) and raw_input.strip() != "":
            try:
                parsed_in = json.loads(raw_input)
            except Exception:
                parsed_in = [x.strip() for x in raw_input.split(",")]
        elif isinstance(raw_input, list):
            parsed_in = raw_input
        elif raw_input == "" or raw_input is None:
            parsed_in = []
        else:
            parsed_in = [raw_input]

        if not isinstance(parsed_in, list):
            args_list = [parsed_in]
        elif len(params) == 1 and len(parsed_in) != 1:
            args_list = [parsed_in]
        else:
            args_list = parsed_in

        arg_decls = []
        arg_names = []
        for p_idx, (ptype, _) in enumerate(params):
            val = args_list[p_idx] if p_idx < len(args_list) else 0
            clean_type = _strip_cpp_type(ptype)
            lit = _cpp_literal(val, ptype)
            var_name = f"arg_{idx}_{p_idx}"
            arg_decls.append(f"        {clean_type} {var_name} = {lit};")
            arg_names.append(var_name)

        call_args = ", ".join(arg_names)
        if _strip_cpp_type(ret_type) == "void":
            call_stmt = f"        sol.{method_name}({call_args});\n        cout << \"__TC_{idx}__:null\" << endl;"
        else:
            call_stmt = f"        auto res_{idx} = sol.{method_name}({call_args});\n        cout << \"__TC_{idx}__:\" << __to_json(res_{idx}) << endl;"

        tc_blocks.append("    {\n" + "\n".join(arg_decls) + "\n" + call_stmt + "\n    }")

    harness = f"""#include <iostream>
#include <vector>
#include <string>
#include <sstream>
#include <algorithm>
#include <unordered_map>
#include <map>
#include <set>
#include <unordered_set>
#include <queue>
#include <stack>
#include <cmath>
using namespace std;

{code}

static string __to_json(int v) {{ return to_string(v); }}
static string __to_json(long v) {{ return to_string(v); }}
static string __to_json(long long v) {{ return to_string(v); }}
static string __to_json(double v) {{ ostringstream oss; oss << v; return oss.str(); }}
static string __to_json(bool v) {{ return v ? "true" : "false"; }}
static string __to_json(const string& v) {{ return "\\"" + v + "\\""; }}
template <typename T>
static string __to_json(const vector<T>& vec) {{
    string out = "[";
    for (size_t i = 0; i < vec.size(); ++i) {{
        if (i > 0) out += ", ";
        out += __to_json(vec[i]);
    }}
    out += "]";
    return out;
}}

int main() {{
    Solution sol;
{chr(10).join(tc_blocks)}
    return 0;
}}
"""
    return harness, True


def run_cpp_tests(
    code: str,
    test_cases: List[Dict[str, Any]],
    entry_function: Optional[str] = None,
) -> Dict[str, Any]:
    """Compile and execute C++ solution against test cases (intended for container execution)."""
    try:
        cpp_source, is_harness = generate_cpp_harness(code, test_cases, entry_function=entry_function)
    except Exception as exc:
        return {"success": False, "error": str(exc), "test_results": []}

    with tempfile.TemporaryDirectory() as tmpdir:
        src_path = Path(tmpdir) / "solution.cpp"
        bin_path = Path(tmpdir) / ("solution.exe" if sys.platform == "win32" else "solution")
        src_path.write_text(cpp_source, encoding="utf-8")

        comp = subprocess.run(
            ["g++", "-std=c++17", "-O2", str(src_path), "-o", str(bin_path)],
            capture_output=True,
            text=True,
        )
        if comp.returncode != 0:
            return {"success": False, "error": "Compilation failed", "details": comp.stderr, "test_results": []}

        results = []
        all_passed = True

        if is_harness:
            try:
                proc = subprocess.run([str(bin_path)], capture_output=True, text=True, timeout=5)
            except subprocess.TimeoutExpired:
                return {"success": False, "error": "Execution timed out", "test_results": []}
            if proc.returncode != 0:
                return {"success": False, "error": proc.stderr or "Runtime error", "test_results": []}

            outputs: Dict[int, str] = {}
            for line in proc.stdout.splitlines():
                m = re.match(r"^__TC_(\d+)__:(.*)$", line.strip())
                if m:
                    outputs[int(m.group(1))] = m.group(2).strip()

            for i, tc in enumerate(test_cases or []):
                expected = str(tc.get("expected", "")).strip()
                actual = outputs.get(i, "")
                passed = _values_match(actual, expected)
                if not passed and actual != "":
                    try:
                        passed = _values_match(json.loads(actual), expected)
                    except Exception:
                        pass
                if not passed:
                    all_passed = False
                results.append({
                    "test": i + 1,
                    "input": tc.get("input", ""),
                    "expected": expected,
                    "actual": actual,
                    "passed": passed,
                })
        else:
            for i, tc in enumerate(test_cases or []):
                input_val = str(tc.get("input", ""))
                expected = str(tc.get("expected", "")).strip()
                try:
                    proc = subprocess.run(
                        [str(bin_path)],
                        input=input_val,
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    actual = proc.stdout.strip()
                    passed = actual == expected
                    if not passed:
                        all_passed = False
                    results.append({
                        "test": i + 1,
                        "input": input_val,
                        "expected": expected,
                        "actual": actual,
                        "passed": passed,
                    })
                except subprocess.TimeoutExpired:
                    all_passed = False
                    results.append({"test": i + 1, "input": input_val, "expected": expected, "actual": "Timeout", "passed": False})

        return {"success": True, "output": "Compiled and executed", "test_results": results, "all_passed": all_passed}


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        print(json.dumps({"success": False, "error": "No input provided"}))
        sys.exit(1)

    payload = json.loads(raw)
    language = str(payload.get("language", "python")).lower()
    code = payload.get("code", "")
    test_cases = payload.get("test_cases") or []
    entry_function = payload.get("entry_function")

    if language in ("python", "py"):
        res = run_python_tests(code, test_cases, entry_function=entry_function)
    elif language in ("cpp", "c++"):
        res = run_cpp_tests(code, test_cases, entry_function=entry_function)
    else:
        res = {"success": False, "error": f"Unsupported language: {language}"}

    print(json.dumps(res))


if __name__ == "__main__":
    main()
