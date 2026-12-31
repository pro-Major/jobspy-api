"""Resume text extraction and structured parsing."""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict

from app.config import settings
from app.services.skills import extract_skills_from_text

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{8,}\d)")
YEARS_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)",
    re.I,
)


def extract_text_from_file(path: str, filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix in {".docx"}:
        return _extract_docx(path)
    raise ValueError("Only PDF and DOCX resumes are supported")


def _extract_pdf(path: str) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages).strip()


def _extract_docx(path: str) -> str:
    from docx import Document

    document = Document(path)
    return "\n".join(p.text for p in document.paragraphs).strip()


def parse_resume_text(text: str) -> Dict[str, Any]:
    cleaned = text or ""
    emails = EMAIL_RE.findall(cleaned)
    phones = PHONE_RE.findall(cleaned)
    years_match = YEARS_RE.search(cleaned)
    experience_years = float(years_match.group(1)) if years_match else None
    skills = extract_skills_from_text(cleaned)
    education = _extract_section_lines(cleaned, ("education", "academic"))
    experience = _extract_section_lines(cleaned, ("experience", "employment", "work history"))
    projects = _extract_section_lines(cleaned, ("projects", "project"))

    parsed = {
        "email": emails[0] if emails else None,
        "phone": phones[0].strip() if phones else None,
        "skills": skills,
        "experience_years": experience_years,
        "education": education[:8],
        "experience": experience[:12],
        "projects": projects[:8],
        "parser": "rules",
    }

    llm_parsed = _try_llm_extract(cleaned)
    if llm_parsed:
        parsed = _merge_parsed(parsed, llm_parsed)
        parsed["parser"] = "llm"
    return parsed


def _extract_section_lines(text: str, headings: tuple[str, ...]) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    capture = False
    collected: list[str] = []
    stop_headings = (
        "experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "summary",
        "employment",
    )
    for line in lines:
        lower = line.lower().rstrip(":")
        if any(lower == heading or lower.startswith(heading) for heading in headings):
            capture = True
            continue
        if capture and any(lower == heading or lower.startswith(heading + " ") for heading in stop_headings):
            if not any(lower.startswith(heading) for heading in headings):
                break
        if capture:
            collected.append(line)
    return collected


def _try_llm_extract(text: str) -> Dict[str, Any] | None:
    api_key = (settings.LLM_API_KEY or "").strip()
    if not api_key or not text.strip():
        return None

    prompt = (
        "Extract resume information as JSON with keys: "
        "skills (array of strings), experience_years (number or null), "
        "education (array of strings), experience (array of strings), "
        "projects (array of strings), email, phone. "
        "Use only facts present in the resume.\n\n"
        f"{text[:12000]}"
    )
    payload = {
        "model": settings.LLM_MODEL,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "You extract structured resume data."},
            {"role": "user", "content": prompt},
        ],
    }
    request = urllib.request.Request(
        f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        data = json.loads(content)
        return data if isinstance(data, dict) else None
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError) as exc:
        logger.warning("LLM resume extraction failed: %s", exc)
        return None


def _merge_parsed(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key in ("email", "phone", "experience_years"):
        if extra.get(key) not in (None, "", []):
            merged[key] = extra[key]
    for key in ("skills", "education", "experience", "projects"):
        extra_values = extra.get(key) or []
        if isinstance(extra_values, list) and extra_values:
            merged[key] = extra_values
    return merged
