"""
Agent 2 — Qualitative Evaluator
Uses Gemma 7B via Ollama for local, private, narrative evaluation.
Takes the ATSResult + resume context and produces human-readable feedback.
"""

import json
import os
import requests
from typing import List

from app.schemas.models import ATSResult, EvaluationResult
from app.agents.mcp_tools import call_tool
from app.core.logger import logger

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")

def _resolve_model():
    import requests
    default_model = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
    fallback_model = "gemma3:4b"
    try:
        tags_url = OLLAMA_URL.replace("/api/generate", "/api/tags")
        resp = requests.get(tags_url, timeout=3)
        if resp.status_code == 200:
            models = [m["name"] for m in resp.json().get("models", [])]
            if default_model in models or any(m.startswith(default_model) for m in models):
                return default_model
            if fallback_model in models or any(m.startswith(fallback_model) for m in models):
                return fallback_model
            if models:
                return models[0]
    except Exception:
        pass
    return default_model

def _ollama_generate(prompt: str, model: str) -> str:
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 400,  # smaller budget for Gemma 7B to reduce timeout risk
        },
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=300)
        if resp.status_code == 404:
            raise RuntimeError(f"[agent_2] Model '{model}' not found. Run: ollama pull {model}")
        resp.raise_for_status()
        return resp.json().get("response", "").strip()
    except requests.exceptions.ConnectionError:
        raise RuntimeError("[agent_2] Ollama is not running. Start it with: ollama serve")


def _build_prompt(ats: ATSResult, resume_context: List[dict]) -> str:
    matched = [m.requirement for m in ats.matching_skills[:4]]
    missing = [m.requirement for m in ats.missing_skills[:3]]
    partial = [m.requirement for m in ats.partial_matches[:2]]
    context_text = "\n---\n".join([r["content"] for r in resume_context[:4]])

    return f"""You are an expert technical recruiter evaluating a candidate.

ATS Score: {ats.ats_score}%
Matched: {', '.join(matched) or 'None'}
Partial: {', '.join(partial) or 'None'}
Missing: {', '.join(missing) or 'None'}

Resume context:
{context_text or 'Not available'}

Return ONLY valid JSON, no extra text, directly parseable by json.loads().

{{
  "qualitative_feedback": "2-3 sentence assessment referencing specific skills",
  "strengths": ["strength 1", "strength 2", "strength 3"],
  "gaps": ["gap 1", "gap 2", "gap 3"],
  "will_be_probed": ["specific question or area to probe 1", "area 2"],
  "overall_fit": "strong"
}}

overall_fit must be exactly: "strong" (score>=65%), "moderate" (35-64%), or "weak" (<35%)"""


def run(ats_result: ATSResult) -> EvaluationResult:
    # Build query from both missing and matched skills for context
    missing_query = " ".join([m.requirement for m in ats_result.missing_skills[:3]])
    matched_query = " ".join([m.requirement for m in ats_result.matching_skills[:2]])
    query = f"{missing_query} {matched_query}".strip() or "experience skills projects"

    # Section-filtered retrieval
    skills_context = call_tool("query_resume", query=query, section="skills", n_results=2)
    exp_context = call_tool("query_resume", query=query, section="experience", n_results=2)
    resume_context = skills_context + exp_context

    if not resume_context:
        resume_context = call_tool("query_resume", query=query, n_results=4)

    prompt = _build_prompt(ats_result, resume_context)

    model = _resolve_model()
    logger.info(f"Calling {model} via Ollama...")

    try:
        raw_response = _ollama_generate(prompt, model)
        clean = raw_response.replace("```json", "").replace("```", "").strip()
        start = clean.find("{")
        end = clean.rfind("}") + 1
        if start != -1 and end > start:
            clean = clean[start:end]

        data = json.loads(clean)
        fit = data.get("overall_fit", "moderate").lower().strip()
        if fit not in ("strong", "moderate", "weak"):
            fit = "strong" if ats_result.ats_score >= 65 else (
                "moderate" if ats_result.ats_score >= 35 else "weak"
            )

        strengths = data.get("strengths", []) or [m.requirement for m in ats_result.matching_skills[:3]]
        gaps = data.get("gaps", []) or [m.requirement for m in ats_result.missing_skills[:3]]
        probes = data.get("will_be_probed", []) or [f"Probe expertise in {g}" for g in gaps[:2]]

        logger.info(f"Done — fit: {fit}, strengths: {len(strengths)}, gaps: {len(gaps)}")

        return EvaluationResult(
            qualitative_feedback=data.get("qualitative_feedback", ""),
            strengths=strengths,
            gaps=gaps,
            will_be_probed=probes,
            overall_fit=fit,
        )

    except Exception as e:
        logger.warning(f"LLM unavailable or parse failed ({e}), using ATS-based fallback")
        fit = "strong" if ats_result.ats_score >= 65 else (
            "moderate" if ats_result.ats_score >= 35 else "weak"
        )
        gaps = [m.requirement for m in ats_result.missing_skills[:3]]
        return EvaluationResult(
            qualitative_feedback=f"ATS score: {ats_result.ats_score}%. "
                                  f"Matched {len(ats_result.matching_skills)} requirements, "
                                  f"missing {len(ats_result.missing_skills)}.",
            strengths=[m.requirement for m in ats_result.matching_skills[:3]],
            gaps=gaps,
            will_be_probed=[f"Verify knowledge of {g}" for g in gaps[:2]],
            overall_fit=fit,
        )
