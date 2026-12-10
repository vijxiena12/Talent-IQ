"""
MCP tool definitions — these are the structured tools the LLM calls
to interact with ChromaDB. No raw text queries; everything is a typed tool call.
"""

from typing import Any, Callable, Dict, List
from app.services.vector_store import query_resume, get_all_jd_requirements

# ── Tool registry ─────────────────────────────────────────────────────────────

TOOLS: Dict[str, Callable] = {}


def tool(name: str):
    """Decorator to register a function as an MCP tool."""
    def decorator(fn: Callable) -> Callable:
        TOOLS[name] = fn
        return fn
    return decorator


def call_tool(name: str, **kwargs) -> Any:
    """Dispatch a tool call by name."""
    if name not in TOOLS:
        raise ValueError(f"Unknown tool: {name}. Available: {list(TOOLS.keys())}")
    return TOOLS[name](**kwargs)


# ── Tool definitions ──────────────────────────────────────────────────────────

@tool("query_resume")
def tool_query_resume(query: str, n_results: int = 5, section: str = None) -> List[dict]:
    """
    Semantic search over the stored resume.
    Args:
        query:     Natural language query (e.g. "Python experience", "machine learning projects")
        n_results: How many chunks to return
        section:   Optional filter — "skills" | "experience" | "education" | "projects"
    Returns list of {content, section, similarity_score}
    """
    return query_resume(query_text=query, n_results=n_results, section_filter=section)


@tool("get_all_requirements")
def tool_get_all_requirements() -> List[str]:
    """
    Returns every requirement from the job description.
    Used by Agent 3 to do a full ATS scan (checks every requirement against resume).
    """
    return get_all_jd_requirements()
