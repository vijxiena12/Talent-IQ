"""Genuine resume profile parser — extracts real contact details, experience,
projects, and date ranges without fabricating fallback defaults.
"""

import re
from typing import Any, Dict, List, Optional

_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_YEAR = r"(?:19|20)\d{2}"
_DATE_TOKEN = rf"(?:{_MONTH}\.?\s+{_YEAR}|{_YEAR})"
_DATE_RANGE_RE = re.compile(
    rf"({_DATE_TOKEN}\s*(?:[-–—]|to)\s*(?:{_DATE_TOKEN}|Present|Current|Now|Ongoing))",
    re.I,
)
_SINGLE_DATE_RE = re.compile(rf"\b({_MONTH}\.?\s+{_YEAR}|{_YEAR})\b", re.I)

_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-\.]?)?(?:\(\d{2,4}\)|\d{2,4})[\s\-\.]?\d{3,4}[\s\-\.]?\d{3,4}")
_LOCATION_RE = re.compile(
    r"\b([A-Z][a-zA-Z \.]{1,22},\s*(?:[A-Z]{2}|[A-Z][a-zA-Z \.]{1,22}))\b"
)

_TECH_NOISE = (
    "github", "linkedin", "vscode", "vs code", "visual studio", "api", "framework", "library",
    "python", "numpy", "pandas", "react", "node", "skills", "tools", "languages",
    "sql", "typescript", "javascript", "c++", "c#", "java", "html", "css", "git", "docker",
    "kubernetes", "aws", "gcp", "azure", "database", "mongodb", "postgresql", "mysql",
    "pytorch", "tensorflow", "fastapi", "django", "flask", "tailwind",
)


def extract_date_period(text: str) -> Optional[str]:
    """Extract an explicit date range or year/month from a block, or None if absent."""
    if not text:
        return None
    m = _DATE_RANGE_RE.search(text)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    m_single = _SINGLE_DATE_RE.search(text)
    if m_single:
        return re.sub(r"\s+", " ", m_single.group(1)).strip()
    return None


def _clean_block_lines(block: str) -> List[str]:
    return [line.strip() for line in block.split("\n") if line.strip()]


def _strip_date_tokens(text: str) -> str:
    cleaned = _DATE_RANGE_RE.sub("", text)
    cleaned = re.sub(r"\(\s*\)|\[\s*\]", "", cleaned)
    return cleaned.strip(" |-–—,")


def parse_experience_chunks(chunks: List[Any]) -> List[Dict[str, Optional[str]]]:
    """Extract real experience entries and dates from experience chunks."""
    items: List[Dict[str, Optional[str]]] = []
    for c in chunks:
        if getattr(c, "section", None) != "experience":
            continue
        blocks = [b.strip() for b in c.content.split("\n\n") if b.strip()]
        if not blocks and c.content.strip():
            blocks = [c.content.strip()]
        for b in blocks:
            lines = _clean_block_lines(b)
            if not lines:
                continue
            period = extract_date_period(b)
            header = lines[0]
            # Remove embedded period and empty date parentheses for cleaner role/company extraction
            header_clean = _strip_date_tokens(header)
            company: Optional[str] = None
            role = header_clean[:80] if header_clean else lines[0][:80]

            if " at " in header_clean.lower():
                parts = re.split(r"\s+at\s+", header_clean, maxsplit=1, flags=re.I)
                role = parts[0].strip()[:80]
                company = parts[1].strip()[:80] or None
            elif " | " in header_clean:
                parts = [p.strip() for p in header_clean.split(" | ", 1)]
                role = parts[0][:80]
                company = parts[1][:80] if len(parts) > 1 and parts[1] else None
            elif len(lines) > 1:
                second = _strip_date_tokens(lines[1])
                if second and not second.startswith(("-", "•", "*")) and len(second) <= 80:
                    company = second

            desc_start = 2 if (company and len(lines) > 1 and company in lines[1]) else 1
            description = "\n".join(lines[desc_start:]).strip() if len(lines) > desc_start else ""
            items.append({
                "role": role,
                "company": company,
                "period": period,
                "description": description or None,
            })
    return items


def parse_project_chunks(chunks: List[Any]) -> List[Dict[str, Optional[str]]]:
    """Extract real project entries and optional dates from project chunks."""
    items: List[Dict[str, Optional[str]]] = []
    for c in chunks:
        if getattr(c, "section", None) != "projects":
            continue
        blocks = [b.strip() for b in c.content.split("\n\n") if b.strip()]
        if not blocks and c.content.strip():
            blocks = [c.content.strip()]
        for b in blocks:
            lines = _clean_block_lines(b)
            if not lines:
                continue
            period = extract_date_period(lines[0]) or extract_date_period(b)
            title_clean = _strip_date_tokens(lines[0])
            title = (title_clean or lines[0])[:80]
            description = "\n".join(lines[1:]).strip() if len(lines) > 1 else ""
            items.append({
                "title": title,
                "period": period,
                "description": description or None,
            })
    return items


def extract_phone(raw_text: str) -> Optional[str]:
    if not raw_text:
        return None
    for m in _PHONE_RE.finditer(raw_text):
        val = m.group(0).strip()
        digits = re.sub(r"\D", "", val)
        # Avoid matching pure year ranges like 2021-2024
        if 8 <= len(digits) <= 15:
            return val
    return None


def extract_location(raw_text: str) -> Optional[str]:
    if not raw_text:
        return None
    # Inspect header / top 20 lines individually to avoid matching across line breaks
    for line in raw_text.splitlines()[:20]:
        line_clean = line.strip()
        if not line_clean:
            continue
        for m in _LOCATION_RE.finditer(line_clean):
            loc_candidate = re.sub(r"\s+", " ", m.group(1)).strip()
            loc_lower = loc_candidate.lower()
            if not any(term in loc_lower for term in _TECH_NOISE):
                return loc_candidate
    return None


def build_genuine_profile_data(
    *,
    user: Any,
    email: str,
    chunks: List[Any],
    raw_text: str,
    resume_skills: List[str],
    ats_score: Optional[float] = None,
    fallback_summary: Optional[str] = None,
    job_title: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble genuine candidate profile data from extracted resume content and user profile."""
    summary_text = fallback_summary or None
    for c in chunks:
        if getattr(c, "section", None) == "summary" and c.content.strip():
            summary_text = c.content.strip()
            break

    extracted_phone = extract_phone(raw_text)
    extracted_location = extract_location(raw_text)
    experience_items = parse_experience_chunks(chunks)
    project_items = parse_project_chunks(chunks)

    name = (user.full_name if user and getattr(user, "full_name", None) else None) or None
    title = (user.headline if user and getattr(user, "headline", None) else None) or job_title or None
    location = (user.location if user and getattr(user, "location", None) else None) or extracted_location
    phone = (user.phone if user and getattr(user, "phone", None) else None) or extracted_phone
    bio = (user.bio if user and getattr(user, "bio", None) else None) or summary_text

    return {
        "name": name,
        "title": title,
        "location": location,
        "email": email,
        "phone": phone,
        "summary": bio,
        "skills": resume_skills,
        "experience": experience_items,
        "projects": project_items,
        "ats_score": ats_score,
        "experience_years": getattr(user, "experience_years", None) if user else None,
    }
