"""
Agent 5 — Interview Evaluator
Generates qualitative feedback based on candidate's answers to the interview questions.
"""

import json
import os
import requests
import re
from typing import List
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

def _analyze_filler_words(answers: List[dict]) -> dict:
    fillers = ["um", "ah", "uh", "like", "you know", "actually", "basically"]
    count = 0
    total_words = 0
    detected = {}
    
    for item in answers:
        text = item.get("answer", "").lower()
        words = text.split()
        total_words += len(words)
        for f in fillers:
            # Use regex for word boundary matching
            matches = len(re.findall(rf"\b{f}\b", text))
            count += matches
            if matches > 0:
                detected[f] = detected.get(f, 0) + matches
    
    filler_rate = (count / total_words * 100) if total_words > 0 else 0
    
    return {
        "filler_count": count,
        "filler_rate": round(filler_rate, 2),
        "detected_fillers": detected,
        "total_words": total_words
    }


def _ollama_generate(prompt: str, model: str | None = None) -> str:
    target_model = model or _resolve_model()
    payload = {
        "model": target_model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 512,
        },
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=300)
        if resp.status_code == 404:
            raise RuntimeError(f"[agent_5] Model '{target_model}' not found. Run: ollama pull {target_model}")
        resp.raise_for_status()
        return resp.json().get("response", "").strip()
    except requests.exceptions.ConnectionError:
        raise RuntimeError("[agent_5] Ollama is not running. Start it with: ollama serve")

def _build_prompt(answers: List[dict]) -> str:
    context = ""
    for idx, item in enumerate(answers):
        context += f"Q{idx+1}: {item.get('question')}\nA{idx+1}: {item.get('answer')}\n\n"

    return f"""You are a technical interviewer evaluating a candidate's responses.

Candidate's Answers:
{context}

Based on these answers, provide constructive feedback on the candidate's performance. Return ONLY valid JSON, no extra text, directly parseable by json.loads().

{{
  "interview_score": 75,
  "overall_impression": "1-2 sentence overall impression.",
  "strengths": ["strength 1", "strength 2"],
  "areas_for_improvement": ["area 1", "area 2"],
  "technical_accuracy": "A brief comment on technical accuracy.",
  "vocal_confidence": "Comment on clarity, pacing, and use of filler words."
}}

interview_score must be an integer from 0 to 100 reflecting technical depth, relevance, and clarity."""


def _heuristic_interview_score(answers: List[dict], voice_stats: dict) -> float:
    """Compute a bounded fallback score (0-100) from answer completeness and filler rate."""
    if not answers:
        return 0.0
    answered = [a for a in answers if str(a.get("answer", "")).strip()]
    if not answered:
        return 0.0
    avg_words = sum(len(str(a.get("answer", "")).split()) for a in answered) / len(answers)
    completeness = min(1.0, len(answered) / len(answers))
    depth = min(1.0, avg_words / 25.0)
    filler_penalty = min(15.0, float(voice_stats.get("filler_rate", 0.0)) * 0.5)
    raw = (completeness * 45.0) + (depth * 50.0) - filler_penalty
    return round(max(10.0, min(95.0, raw)), 1)


def run(answers: List[dict]) -> dict:
    if not answers:
        return {
            "interview_score": 0.0,
            "overall_impression": "No answers provided.",
            "strengths": [],
            "areas_for_improvement": ["Please provide answers during the interview."],
            "technical_accuracy": "N/A",
            "voice_analysis": _analyze_filler_words([]),
        }

    voice_stats = _analyze_filler_words(answers)
    prompt = _build_prompt(answers)
    model = _resolve_model()
    logger.info(f"Evaluating interview answers via {model}...")
    
    try:
        raw = _ollama_generate(prompt, model=model)
        clean = raw.replace("```json", "").replace("```", "").strip()
        start = clean.find("{")
        end = clean.rfind("}") + 1
        if start != -1 and end > start:
            clean = clean[start:end]

        data = json.loads(clean)
        raw_score = data.get("interview_score")
        try:
            score = float(raw_score)
            score = round(max(0.0, min(100.0, score)), 1)
        except (TypeError, ValueError):
            score = _heuristic_interview_score(answers, voice_stats)

        data["interview_score"] = score
        data["voice_analysis"] = voice_stats
        data["is_fallback"] = False
        return data

    except Exception as e:
        logger.warning(f"Parse failed ({e}), using fallback evaluation")
        return {
            "interview_score": _heuristic_interview_score(answers, voice_stats),
            "overall_impression": "The candidate provided answers, but the detailed evaluation could not be completed.",
            "strengths": ["Communicated during the interview"],
            "areas_for_improvement": ["Need more detailed technical responses"],
            "technical_accuracy": "Evaluation unavailable (fallback scoring applied).",
            "voice_analysis": voice_stats,
            "is_fallback": True,
        }
