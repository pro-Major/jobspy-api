"""Rule-based job matching against a user profile and resume."""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.db.models import Job, Resume, UserJob, UserProfile
from app.services.skills import extract_skills_from_text, normalize_skill

YEARS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", re.I)
DEFAULT_WEIGHTS = {
    "skills": 0.35,
    "experience": 0.20,
    "salary": 0.15,
    "role": 0.10,
    "location": 0.10,
    "career": 0.10,
}


def _as_list(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def collect_user_skills(profile: Optional[UserProfile], resume: Optional[Resume]) -> List[str]:
    skills: List[str] = []
    if profile:
        skills.extend(_as_list(profile.skills))
    if resume and isinstance(resume.extracted_data, dict):
        skills.extend(_as_list(resume.extracted_data.get("skills")))
    seen = set()
    unique = []
    for skill in skills:
        key = normalize_skill(skill)
        if key and key not in seen:
            seen.add(key)
            unique.append(skill)
    return unique


def score_job(
    job: Job,
    profile: Optional[UserProfile],
    resume: Optional[Resume],
) -> Dict[str, Any]:
    user_skills = collect_user_skills(profile, resume)
    job_text = " ".join(
        part for part in [job.title or "", job.description or "", job.job_type or ""] if part
    )
    job_skills = extract_skills_from_text(job_text)
    user_skill_keys = {normalize_skill(skill) for skill in user_skills}
    matching_skills = [skill for skill in job_skills if normalize_skill(skill) in user_skill_keys]
    missing_skills = [skill for skill in job_skills if normalize_skill(skill) not in user_skill_keys]

    components: Dict[str, Optional[float]] = {
        "skills": _skills_score(job_skills, matching_skills, user_skills),
        "experience": _experience_score(job_text, profile, resume),
        "salary": _salary_score(job, profile),
        "role": _role_score(job, profile),
        "location": _location_score(job, profile),
        "career": _career_score(job, profile, matching_skills, job_skills),
    }

    weighted_total = 0.0
    weight_used = 0.0
    unknown = []
    for name, weight in DEFAULT_WEIGHTS.items():
        value = components[name]
        if value is None:
            unknown.append(name)
            continue
        weighted_total += value * weight
        weight_used += weight

    score = round((weighted_total / weight_used) * 100, 1) if weight_used else 0.0
    reason = _build_reason(score, matching_skills, missing_skills, components, unknown)
    return {
        "match_score": score,
        "matching_skills": matching_skills,
        "missing_skills": missing_skills,
        "reason": reason,
        "components": components,
        "unknown": unknown,
    }


def _skills_score(job_skills: List[str], matching: List[str], user_skills: List[str]) -> Optional[float]:
    if not job_skills:
        return None
    if not user_skills:
        return None
    return len(matching) / max(len(job_skills), 1)


def _experience_score(job_text: str, profile: Optional[UserProfile], resume: Optional[Resume]) -> Optional[float]:
    required = None
    match = YEARS_RE.search(job_text or "")
    if match:
        required = float(match.group(1))
    user_years = None
    if profile and profile.experience_years is not None:
        user_years = float(profile.experience_years)
    elif resume and isinstance(resume.extracted_data, dict):
        extracted = resume.extracted_data.get("experience_years")
        if extracted is not None:
            user_years = float(extracted)
    if required is None or user_years is None:
        return None
    if user_years >= required:
        extra = user_years - required
        return 1.0 if extra <= 4 else 0.75
    gap = required - user_years
    return max(0.2, 1.0 - (gap / max(required, 1)))


def _salary_score(job: Job, profile: Optional[UserProfile]) -> Optional[float]:
    expected = profile.expected_salary if profile else None
    if expected is None:
        return None
    low = job.min_amount
    high = job.max_amount
    if low is None and high is None:
        return None
    floor = low if low is not None else high
    ceiling = high if high is not None else low
    if floor is None or ceiling is None:
        return None
    if expected <= ceiling and expected >= (floor * 0.8):
        return 1.0
    if expected < floor:
        return 0.85
    overshoot = (expected - ceiling) / max(ceiling, 1)
    return max(0.2, 1.0 - overshoot)


def _role_score(job: Job, profile: Optional[UserProfile]) -> Optional[float]:
    roles = _as_list(profile.preferred_roles if profile else None)
    title = (job.title or "").lower()
    if not roles or not title:
        return None
    for role in roles:
        role_l = role.lower()
        if role_l in title or title in role_l:
            return 1.0
        role_tokens = set(role_l.split())
        title_tokens = set(title.split())
        if role_tokens and len(role_tokens & title_tokens) / len(role_tokens) >= 0.5:
            return 0.8
    return 0.35


def _location_score(job: Job, profile: Optional[UserProfile]) -> Optional[float]:
    if not profile:
        return None
    preferred = (profile.location or "").strip().lower()
    work_mode = (profile.work_mode or "").strip().lower()
    job_location = (job.location or "").strip().lower()
    remote_job = bool(job.is_remote) or "remote" in job_location

    scores = []
    if work_mode:
        if work_mode == "remote":
            scores.append(1.0 if remote_job else 0.3)
        elif work_mode == "hybrid":
            scores.append(0.8 if remote_job or "hybrid" in job_location else 0.6)
        elif work_mode in {"onsite", "on-site", "on_site"}:
            scores.append(0.4 if remote_job else 1.0)
    if preferred:
        if not job_location:
            pass
        elif preferred in job_location or job_location in preferred:
            scores.append(1.0)
        elif remote_job and work_mode == "remote":
            scores.append(1.0)
        else:
            scores.append(0.35)
    if not scores:
        return None
    return sum(scores) / len(scores)


def _career_score(
    job: Job,
    profile: Optional[UserProfile],
    matching_skills: List[str],
    job_skills: List[str],
) -> Optional[float]:
    role = _role_score(job, profile)
    if role is None and not job_skills:
        return None
    skill_part = (len(matching_skills) / len(job_skills)) if job_skills else None
    parts = [value for value in (role, skill_part) if value is not None]
    if not parts:
        return None
    return sum(parts) / len(parts)


def _build_reason(
    score: float,
    matching_skills: List[str],
    missing_skills: List[str],
    components: Dict[str, Optional[float]],
    unknown: List[str],
) -> str:
    bits = [f"Match score {score:.0f}/100."]
    if matching_skills:
        bits.append("Matching skills: " + ", ".join(matching_skills[:8]) + ".")
    if missing_skills:
        bits.append("Missing skills: " + ", ".join(missing_skills[:8]) + ".")
    experience = components.get("experience")
    if experience is not None:
        if experience >= 0.9:
            bits.append("Experience looks compatible.")
        elif experience < 0.6:
            bits.append("Experience may be below the role requirement.")
    if unknown:
        bits.append("Unknown factors were skipped: " + ", ".join(unknown) + ".")
    return " ".join(bits)


def get_or_create_user_job(db: Session, user_id: int, job_id: int) -> UserJob:
    row = (
        db.query(UserJob)
        .filter(UserJob.user_id == user_id, UserJob.job_id == job_id)
        .one_or_none()
    )
    if row:
        return row
    row = UserJob(user_id=user_id, job_id=job_id, matching_skills=[], missing_skills=[])
    db.add(row)
    db.flush()
    return row


def recalculate_user_matches(db: Session, user_id: int, jobs: Optional[Iterable[Job]] = None) -> int:
    profile = db.get(UserProfile, user_id)
    resume = db.query(Resume).filter(Resume.user_id == user_id).one_or_none()
    job_rows = list(jobs) if jobs is not None else db.query(Job).all()
    updated = 0
    for job in job_rows:
        result = score_job(job, profile, resume)
        row = get_or_create_user_job(db, user_id, job.id)
        row.match_score = result["match_score"]
        row.matching_skills = result["matching_skills"]
        row.missing_skills = result["missing_skills"]
        row.reason = result["reason"]
        updated += 1
    db.commit()
    return updated
