"""
Shared JD and resume skill-item extraction helpers.
Extracted from the legacy CLI screener so API routers import from app.services.
"""

import json
import os
import re
from typing import List

from app.services.embedder import cosine_similarity, embed_single
from app.services.vector_store import parse_jd_requirements_from_text


def _is_hard_noise(text: str) -> bool:
    """
    Only filter things that are DEFINITELY not requirements.
    Keep the filter loose — better to include borderline items than miss real ones.
    """
    t = text.strip()
    if not t or len(t) < 4:
        return True
    if "@" in t and "." in t:
        return True
    if re.search(r"https?://|www\.", t, re.I):
        return True
    if sum(c.isdigit() for c in t) / len(t) > 0.5:
        return True
    if sum(c.isalpha() for c in t) / len(t) < 0.35:
        return True
    return False


def _normalize_jd_text(jd_text: str) -> str:
    """
    Pre-process JD text before sending to LLM.
    Expands contractions so apostrophe-truncation can't produce fragment tokens.
    """
    contractions = [
        (r"\byou'll\b", "you will"),
        (r"\bwe'll\b", "we will"),
        (r"\bthey'll\b", "they will"),
        (r"\bit'll\b", "it will"),
        (r"\bwe're\b", "we are"),
        (r"\byou're\b", "you are"),
        (r"\bthey're\b", "they are"),
        (r"\bwe've\b", "we have"),
        (r"\byou've\b", "you have"),
        (r"\bwe'd\b", "we would"),
        (r"\byou'd\b", "you would"),
        (r"\bwon't\b", "will not"),
        (r"\bdon't\b", "do not"),
        (r"\bcan't\b", "cannot"),
        (r"\bisn't\b", "is not"),
        (r"\baren't\b", "are not"),
        (r"\bwasn't\b", "was not"),
        (r"\bweren't\b", "were not"),
        (r"\bhasn't\b", "has not"),
        (r"\bhaven't\b", "have not"),
        (r"\bdidn't\b", "did not"),
        (r"\bdoesn't\b", "does not"),
        (r"\bbachelor's\b", "bachelor"),
        (r"\bmaster's\b", "master"),
        (r"\bcandidate's\b", "candidate"),
        (r"\bcompany's\b", "company"),
        (r"(\w{3,})'s\b", r"\1"),
    ]
    text = jd_text
    for pattern, replacement in contractions:
        text = re.sub(pattern, replacement, text, flags=re.I)
    return text


_CONTRACTION_TAILS = {
    "ll", "re", "ve", "d", "s",
    "m",
}

_SKILL_NORMALIZE = {
    "js":           "javascript",
    "ts":           "typescript",
    "nodejs":       "node.js",
    "node js":      "node.js",
    "vue.js":       "vue",
    "angular.js":   "angular",
    "reactjs":      "react",
    "react.js":     "react",
    "es6":          "javascript",
    "es2015":       "javascript",
    "expressjs":    "express",
    "express.js":   "express",
}

_SOFT_WORDS = {
    "good", "spoken", "written", "team", "collaborate", "experts",
    "interest", "passion", "eager", "willing", "ability", "understanding",
    "knowledge", "experience", "exposure", "familiarity", "competency",
    "professional", "contractual", "leading", "global", "worldwide",
    "innovative", "cutting-edge", "dynamic",
}


def _final_skill_filter(skills: List[str]) -> List[str]:
    PHRASE_NOISE_WORDS = {
        "structured", "architecture", "applications", "application",
        "development", "spoken", "written", "experts", "network",
        "worldwide", "code", "security", "scalable", "documented",
        "clean", "well-structured", "planning",
    }
    BAD_STARTS = {"ks", "rks", "nce", "ork", "ing"}

    cleaned = []
    for raw in skills:
        s = raw.lower().strip()
        s = _SKILL_NORMALIZE.get(s, s)
        words = s.split()
        if not words or len(s) < 2:
            continue
        first = words[0]
        if first in BAD_STARTS:
            continue
        if any(w in _SOFT_WORDS for w in words):
            continue
        if len(words) > 3:
            continue
        FRAGMENT_STARTERS = {
            "a", "an", "the", "in", "on", "at", "to", "for",
            "of", "with", "by", "as", "like", "from",
        }
        if first in FRAGMENT_STARTERS:
            continue
        if len(words) >= 2 and words[-1] in PHRASE_NOISE_WORDS:
            continue

        last = words[-1]
        GOOD_ENDINGS = {
            "js", "ts", "db", "ai", "ml", "go", "r", "c",
            "sql", "css", "git", "aws", "gcp", "api", "oop",
            "rest", "json", "html", "java", "ruby", "rust",
            "vue", "php", "elk", "eks", "rds", "ecs", "sns",
            "sqs", "iam", "ec2", "s3", "nlp", "cv", "py",
        }
        if 2 <= len(last) <= 7 and re.match(r"^[a-z]+$", last) and last not in GOOD_ENDINGS:
            if any(last.startswith(bad[:3]) for bad in ("framew", "netw", "archit", "applic", "platf")):
                continue

        single_char = [w for w in words if len(w) == 1 and w not in {"c", "r"}]
        if single_char:
            continue

        cleaned.append(s)

    return cleaned


def _ollama_extract_skills(jd_text: str) -> List[str]:
    import requests as _req
    OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
    clean_jd = _normalize_jd_text(jd_text)

    prompt = (
        "Extract ONLY technical skills from this job description.\n\n"
        "Rules:\n"
        "- Only tools, technologies, frameworks, programming languages\n"
        "- No sentences, no soft skills, no education requirements\n"
        "- No numbers like '30 hours' or '20 hours'\n"
        "- No degree requirements (bachelor, master, etc.)\n"
        "- No verb phrases (write, develop, build, collaborate, etc.)\n"
        "- Max 3 words per skill\n"
        "- Return a JSON array of strings ONLY, no explanation\n\n"
        f"Job Description:\n{clean_jd[:2500]}\n\n"
        "Return ONLY valid JSON array like: [\"javascript\", \"node.js\", \"react\"]"
    )
    try:
        resp = _req.post(
            OLLAMA_URL,
            json={
                "model": "gemma:7b",
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1, "num_predict": 600},
            },
            timeout=180,
        )
        resp.raise_for_status()
        raw = resp.json().get("response", "").strip()
        raw = raw.replace("```json", "").replace("```", "")
        start = raw.find("[")
        if start == -1:
            return []
        end = raw.rfind("]") + 1
        raw_array = raw[start:end] if end > start else ""
        candidates = []
        if raw_array:
            try:
                candidates = json.loads(raw_array)
            except json.JSONDecodeError:
                candidates = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"', raw[start:])
        return [str(s).strip().lower() for s in candidates if isinstance(s, str) and s.strip()]
    except Exception as e:
        print(f"[jd_extractor] Ollama skill extraction failed: {e}")
        return []


def _embedding_validate_skills(candidates: List[str]) -> List[str]:
    VALID_SHORT = {
        "js", "ts", "api", "sql", "html", "css", "aws", "gcp",
        "nlp", "llm", "llms", "db", "ci", "cd", "rest", "json",
    }
    REJECT_STARTERS = {
        "conduct", "build", "design", "develop", "work",
        "collaborate", "implement", "create", "write",
        "deliver", "ensure", "maintain", "support",
    }

    valid = []
    for skill in candidates:
        s = skill.lower().strip()
        if not s:
            continue
        words = s.split()
        if not words:
            continue
        first = words[0]
        if re.match(r"^\d+$", s):
            continue
        if first in _CONTRACTION_TAILS:
            continue
        if first in REJECT_STARTERS:
            continue
        if len(words) > 4:
            continue
        if re.search(r"\d+\s*(hours?|hrs?|days?|weeks?|months?|years?)", s):
            continue
        if re.search(r"\w\.\s+\w", s):
            continue
        if s in VALID_SHORT:
            valid.append(skill)
            continue
        if 1 <= len(words) <= 3 and any(ch.isalpha() for ch in s):
            valid.append(skill)
    return valid


def _deduplicate_skills(skills: List[str]) -> List[str]:
    unique: List[str] = []
    unique_embs: list = []
    for skill in skills:
        try:
            emb = embed_single(skill)
        except Exception:
            unique.append(skill)
            continue
        is_dup = False
        for u_emb in unique_embs:
            try:
                if cosine_similarity(emb, u_emb) > 0.85:
                    is_dup = True
                    break
            except Exception:
                pass
        if not is_dup:
            unique.append(skill)
            unique_embs.append(emb)
    return unique


def _extract_jd_requirements(jd_text: str) -> List[str]:
    """
    Dynamic 3-stage JD skill extraction pipeline with Anthropic & regex fallbacks.
    """
    candidates = _ollama_extract_skills(jd_text)

    if not candidates:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if api_key:
            try:
                import requests as _req
                payload = {
                    "model": "claude-haiku-4-5-20251001",
                    "max_tokens": 600,
                    "system": (
                        "Extract ONLY concrete atomic technical skills from the job description. "
                        "Return a JSON array of strings. Rules: max 3 words per item, no verb phrases, "
                        "no soft skills, no education/degree words, no numbers or durations. "
                        "Split compounds: 'Python and Django' → ['python','django']. "
                        "Return ONLY the JSON array, no markdown."
                    ),
                    "messages": [{"role": "user", "content": f"Extract skills:\n\n{jd_text[:3000]}"}],
                }
                resp = _req.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json=payload,
                    timeout=30,
                )
                resp.raise_for_status()
                raw = resp.json()["content"][0]["text"].strip().replace("```json", "").replace("```", "")
                candidates = json.loads(raw[raw.find("["):raw.rfind("]") + 1])
                candidates = [str(s).strip().lower() for s in candidates if isinstance(s, str) and s.strip()]
            except Exception as e:
                print(f"[jd_extractor] Anthropic API extraction failed ({e}), using regex fallback")

    if not candidates:
        return parse_jd_requirements_from_text(jd_text)

    filtered = _final_skill_filter(candidates)
    validated = _embedding_validate_skills(filtered)
    final = _deduplicate_skills(validated)

    if not final:
        return parse_jd_requirements_from_text(jd_text)

    return final


def _extract_resume_skill_items(chunks) -> List[str]:
    """
    Extract evidence items from resume skills/projects/experience sections.
    """
    items: List[str] = []
    seen: set = set()

    for priority in ("skills", "skill_item", "projects", "experience", "certifications"):
        for chunk in chunks:
            if chunk.section != priority:
                continue

            raw = re.sub(r"[•·▪▸◦\*]\s*", "\n", chunk.content)
            raw = re.sub(r"[|;]\s*", "\n", raw)

            for line in raw.splitlines():
                line = re.sub(r"^[\-–—\d\.]+\s*", "", line).strip()
                line = re.sub(r"[\.;,]+$", "", line).strip()
                if not line:
                    continue

                wc = len(line.split())
                if priority in ("skills", "skill_item"):
                    if wc < 1 or wc > 6:
                        continue
                    if len(line) < 2 or "@" in line or re.search(r"https?://", line):
                        continue
                else:
                    if wc < 2 or wc > 8:
                        continue
                    if _is_hard_noise(line):
                        continue

                key = re.sub(r"\s+", " ", line.lower())
                if key not in seen:
                    seen.add(key)
                    items.append(line)

    return items
