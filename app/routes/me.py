"""Authenticated user APIs for the job management MVP."""
from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.db.database import get_db
from app.db.models import (
    Application,
    ApplicationStatusHistory,
    Job,
    Resume,
    User,
    UserJob,
    UserProfile,
)
from app.db.repository import serialize_job
from app.services.matching import get_or_create_user_job, recalculate_user_matches
from app.services.resume_parser import extract_text_from_file, parse_resume_text

router = APIRouter()
MATCH_WINDOW = 50

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EXPERIENCE_RANGE_RE = re.compile(
    r"(?P<start>\d+(?:\.\d+)?)\s*(?:\+|plus)?\s*(?:-|–|—|to)\s*(?P<end>\d+(?:\.\d+)?)\s*\+?\s*(?P<unit>months?|mos?|years?|yrs?|yr)\b",
    re.I,
)
EXPERIENCE_PLUS_RE = re.compile(
    r"(?P<start>\d+(?:\.\d+)?)\s*\+\s*(?P<unit>years?|yrs?|yr)\b",
    re.I,
)
EXPERIENCE_SINGLE_RE = re.compile(
    r"(?P<start>\d+(?:\.\d+)?)\s*(?P<unit>years?|yrs?|yr)\b",
    re.I,
)
EXPERIENCE_MONTHS_RE = re.compile(
    r"(?:exp(?:erience)?[:\s]+)?(?P<start>\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(?P<end>\d+(?:\.\d+)?)\s*(?P<unit>months?|mos?)\b",
    re.I,
)
EXPERIENCE_MONTHS_SPAN_RE = re.compile(
    r"(?P<start>\d+(?:\.\d+)?)\s*(?:months?|mos?)\s*(?:-|–|—|to)\s*(?P<end>\d+(?:\.\d+)?)\s*(?:months?|mos?)\b",
    re.I,
)
URL_EXPERIENCE_RANGE_RE = re.compile(
    r"(?P<start>\d+(?:\.\d+)?)-(?:to-)?(?P<end>\d+(?:\.\d+)?)-(?P<unit>months?|years?)",
    re.I,
)
ALLOWED_RESUME_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}
APPLICATION_STATUSES = [
    "shortlisted",
    "ready_to_apply",
    "applied",
    "recruiter_responded",
    "hr_screening",
    "technical_interview",
    "final_interview",
    "offer_received",
    "offer_accepted",
    "joined",
    "rejected",
    "on_hold",
    "withdrawn",
    "no_response",
    "offer_declined",
]


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    full_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    skills: Optional[List[str]] = None
    experience_years: Optional[float] = None
    preferred_roles: Optional[List[str]] = None
    expected_salary: Optional[float] = None
    current_salary: Optional[float] = None
    location: Optional[str] = None
    notice_period_days: Optional[int] = None
    work_mode: Optional[str] = None
    employment_type: Optional[str] = None


class JobActionRequest(BaseModel):
    shortlisted: Optional[bool] = None
    ignored: Optional[bool] = None


class ApplicationCreate(BaseModel):
    job_id: Optional[int] = None
    title: Optional[str] = None
    company: Optional[str] = None
    job_url: Optional[str] = None
    status: str = "shortlisted"
    notes: Optional[str] = None
    follow_up_date: Optional[dt.date] = None
    source: Optional[str] = None


class ApplicationUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    follow_up_date: Optional[dt.date] = None
    title: Optional[str] = None
    company: Optional[str] = None
    job_url: Optional[str] = None
    archived: Optional[bool] = None
    note: Optional[str] = None


def _normalize_email(email: str) -> str:
    value = (email or "").strip().lower()
    if not EMAIL_RE.match(value):
        raise HTTPException(status_code=400, detail="Invalid email address")
    return value


def _ensure_profile(db: Session, user: User) -> UserProfile:
    profile = db.get(UserProfile, user.id)
    if profile:
        return profile
    profile = UserProfile(user_id=user.id, skills=[], preferred_roles=[])
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def _serialize_user(user: User) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _serialize_profile(profile: UserProfile) -> Dict[str, Any]:
    return {
        "full_name": profile.full_name,
        "skills": profile.skills or [],
        "experience_years": profile.experience_years,
        "preferred_roles": profile.preferred_roles or [],
        "expected_salary": profile.expected_salary,
        "current_salary": profile.current_salary,
        "location": profile.location,
        "notice_period_days": profile.notice_period_days,
        "work_mode": profile.work_mode,
        "employment_type": profile.employment_type,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


def _serialize_resume(resume: Resume) -> Dict[str, Any]:
    return {
        "id": resume.id,
        "filename": resume.filename,
        "extracted_data": resume.extracted_data or {},
        "updated_at": resume.updated_at.isoformat() if resume.updated_at else None,
    }


def _raw_text(raw: Dict[str, Any], key: str) -> Optional[str]:
    value = raw.get(key)
    if value in (None, "", [], {}):
        return None
    if isinstance(value, list):
        text = ", ".join(str(item).strip() for item in value if str(item).strip())
        return text or None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if text.endswith(".0") and text.replace(".", "", 1).replace("-", "", 1).isdigit():
        return text[:-2]
    return text or None


def _normalize_experience_unit(unit: str) -> str:
    unit = unit.lower()
    if unit.startswith("mo"):
        return "months"
    return "years"


def _format_experience(start: str, end: Optional[str] = None, unit: str = "years", plus: bool = False) -> str:
    label = _normalize_experience_unit(unit)
    if end:
        return f"{start}-{end} {label}"
    if plus:
        return f"{start}+ {label}"
    return f"{start} {label}"


def _extract_experience(text: str) -> Optional[str]:
    if not text:
        return None
    match = EXPERIENCE_RANGE_RE.search(text)
    if match:
        unit = match.group("unit").lower()
        nearby = text[max(0, match.start() - 24) : match.end() + 16].lower()
        if unit.startswith("mo") and "contract" in nearby and "exp" not in nearby:
            pass
        else:
            return _format_experience(match.group("start"), match.group("end"), match.group("unit"))
    match = EXPERIENCE_MONTHS_SPAN_RE.search(text)
    if match and "contract" not in text[max(0, match.start() - 24) : match.end() + 16].lower():
        return _format_experience(match.group("start"), match.group("end"), "months")
    match = EXPERIENCE_MONTHS_RE.search(text)
    if match and "contract" not in text[max(0, match.start() - 24) : match.end() + 16].lower():
        return _format_experience(match.group("start"), match.group("end"), match.group("unit"))
    match = EXPERIENCE_PLUS_RE.search(text)
    if match:
        return _format_experience(match.group("start"), unit=match.group("unit"), plus=True)
    match = EXPERIENCE_SINGLE_RE.search(text)
    if match:
        return _format_experience(match.group("start"), unit=match.group("unit"))
    return None


def _job_experience(job: Job, raw: Dict[str, Any]) -> Optional[str]:
    experience = _raw_text(raw, "experience_range")
    if experience:
        return experience
    for source in (job.title, job.description):
        extracted = _extract_experience(source or "")
        if extracted:
            return extracted
    url = job.job_url or ""
    match = URL_EXPERIENCE_RANGE_RE.search(url)
    if match:
        return _format_experience(match.group("start"), match.group("end"), match.group("unit"))
    return None


def _serialize_user_job(job: Job, row: Optional[UserJob]) -> Dict[str, Any]:
    raw = job.raw_data if isinstance(job.raw_data, dict) else {}
    data = serialize_job(job)
    data.update(
        {
            "match_score": row.match_score if row else None,
            "matching_skills": (row.matching_skills if row else []) or [],
            "missing_skills": (row.missing_skills if row else []) or [],
            "reason": row.reason if row else None,
            "shortlisted": bool(row.shortlisted) if row else False,
            "ignored": bool(row.ignored) if row else False,
            "experience": _job_experience(job, raw),
            "job_skills": _raw_text(raw, "skills"),
            "job_level": _raw_text(raw, "job_level"),
            "job_function": _raw_text(raw, "job_function"),
            "work_from_home_type": _raw_text(raw, "work_from_home_type"),
            "listing_type": _raw_text(raw, "listing_type"),
            "vacancy_count": _raw_text(raw, "vacancy_count"),
            "company_industry": _raw_text(raw, "company_industry"),
            "company_num_employees": _raw_text(raw, "company_num_employees"),
            "company_rating": _raw_text(raw, "company_rating"),
            "company_revenue": _raw_text(raw, "company_revenue"),
            "company_reviews_count": _raw_text(raw, "company_reviews_count"),
            "company_url": _raw_text(raw, "company_url"),
            "company_url_direct": _raw_text(raw, "company_url_direct"),
            "company_addresses": _raw_text(raw, "company_addresses"),
            "company_description": _raw_text(raw, "company_description"),
            "company_logo": _raw_text(raw, "company_logo"),
            "emails": _raw_text(raw, "emails"),
        }
    )
    return data


def _serialize_application(application: Application, include_history: bool = False) -> Dict[str, Any]:
    data = {
        "id": application.id,
        "job_id": application.job_id,
        "title": application.title,
        "company": application.company,
        "job_url": application.job_url,
        "status": application.status,
        "notes": application.notes,
        "follow_up_date": application.follow_up_date.isoformat() if application.follow_up_date else None,
        "source": application.source,
        "applied_at": application.applied_at.isoformat() if application.applied_at else None,
        "archived": application.archived,
        "created_at": application.created_at.isoformat() if application.created_at else None,
        "updated_at": application.updated_at.isoformat() if application.updated_at else None,
    }
    if include_history:
        data["history"] = [
            {
                "id": item.id,
                "from_status": item.from_status,
                "to_status": item.to_status,
                "note": item.note,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in application.history
        ]
    return data


def _get_owned_application(db: Session, user: User, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None or application.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def _refresh_recent_matches(db: Session, user_id: int) -> int:
    jobs = db.query(Job).order_by(Job.last_seen_at.desc()).limit(MATCH_WINDOW).all()
    if not jobs:
        return 0
    return recalculate_user_matches(db, user_id, jobs=jobs)


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = _normalize_email(payload.email)
    if db.query(User).filter(User.email == email).one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=email, password_hash=hash_password(payload.password), is_active=True)
    db.add(user)
    db.flush()
    profile = UserProfile(
        user_id=user.id,
        full_name=payload.full_name,
        skills=[],
        preferred_roles=[],
    )
    db.add(profile)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return {"token": token, "user": _serialize_user(user), "profile": _serialize_profile(profile)}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = _normalize_email(payload.email)
    user = db.query(User).filter(User.email == email).one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")
    profile = _ensure_profile(db, user)
    token = create_access_token(user.id, user.email)
    return {"token": token, "user": _serialize_user(user), "profile": _serialize_profile(profile)}


@router.get("/auth/me")
def auth_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = _ensure_profile(db, user)
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    return {
        "user": _serialize_user(user),
        "profile": _serialize_profile(profile),
        "resume": _serialize_resume(resume) if resume else None,
    }


@router.post("/auth/logout")
def logout(user: User = Depends(get_current_user)):
    return {"status": "ok"}


@router.get("/me/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_profile(_ensure_profile(db, user))


@router.put("/me/profile")
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _ensure_profile(db, user)
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    _refresh_recent_matches(db, user.id)
    return _serialize_profile(profile)


@router.get("/me/resume")
def get_resume(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if resume is None:
        raise HTTPException(status_code=404, detail="No resume uploaded")
    return _serialize_resume(resume)


@router.post("/me/resume")
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or "resume"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Upload a PDF or DOCX resume")

    upload_root = Path(settings.UPLOAD_DIR)
    user_dir = upload_root / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_path = user_dir / f"resume{suffix}"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    stored_path.write_bytes(content)

    try:
        text = extract_text_from_file(str(stored_path), filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read resume: {exc}") from exc

    extracted = parse_resume_text(text)
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if resume is None:
        resume = Resume(
            user_id=user.id,
            filename=filename,
            content_type=file.content_type,
            file_path=str(stored_path),
            extracted_text=text,
            extracted_data=extracted,
        )
        db.add(resume)
    else:
        resume.filename = filename
        resume.content_type = file.content_type
        resume.file_path = str(stored_path)
        resume.extracted_text = text
        resume.extracted_data = extracted
    db.commit()
    db.refresh(resume)

    profile = _ensure_profile(db, user)
    changed = False
    if not profile.skills and extracted.get("skills"):
        profile.skills = extracted["skills"]
        changed = True
    if profile.experience_years is None and extracted.get("experience_years") is not None:
        profile.experience_years = extracted["experience_years"]
        changed = True
    if changed:
        db.commit()
    _refresh_recent_matches(db, user.id)
    return _serialize_resume(resume)


@router.delete("/me/resume")
def delete_resume(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if resume is None:
        raise HTTPException(status_code=404, detail="No resume uploaded")
    if resume.file_path and os.path.exists(resume.file_path):
        os.remove(resume.file_path)
    db.delete(resume)
    db.commit()
    _refresh_recent_matches(db, user.id)
    return {"status": "deleted"}


@router.post("/me/matches/recalculate")
def recalc_matches(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    count = recalculate_user_matches(db, user.id)
    return {"updated": count}


def _clean_filter(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _distinct_values(values: List[Optional[str]]) -> List[str]:
    unique = {value.strip() for value in values if value and str(value).strip()}
    return sorted(unique, key=lambda item: item.lower())


def _job_matches_filters(
    job: Job,
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    site: Optional[str] = None,
    job_type: Optional[str] = None,
    experience: Optional[str] = None,
    work_mode: Optional[str] = None,
    industry: Optional[str] = None,
) -> bool:
    raw = job.raw_data if isinstance(job.raw_data, dict) else {}
    if title and job.title != title:
        return False
    if company and job.company != company:
        return False
    if location and job.location != location:
        return False
    if site and (job.site or "").lower() != site.lower():
        return False
    if job_type and job.job_type != job_type:
        return False
    if experience and _job_experience(job, raw) != experience:
        return False
    if work_mode and _raw_text(raw, "work_from_home_type") != work_mode:
        return False
    if industry and _raw_text(raw, "company_industry") != industry:
        return False
    return True


def _filtered_jobs(
    db: Session,
    jobs: Optional[List[Job]] = None,
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    site: Optional[str] = None,
    job_type: Optional[str] = None,
    experience: Optional[str] = None,
    work_mode: Optional[str] = None,
    industry: Optional[str] = None,
) -> List[Job]:
    source = jobs if jobs is not None else db.query(Job).order_by(Job.last_seen_at.desc()).all()
    filters = {
        "title": _clean_filter(title),
        "company": _clean_filter(company),
        "location": _clean_filter(location),
        "site": _clean_filter(site),
        "job_type": _clean_filter(job_type),
        "experience": _clean_filter(experience),
        "work_mode": _clean_filter(work_mode),
        "industry": _clean_filter(industry),
    }
    if not any(filters.values()):
        return source
    return [job for job in source if _job_matches_filters(job, **filters)]


@router.get("/me/jobs/filters")
def list_job_filters(
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    site: Optional[str] = None,
    job_type: Optional[str] = None,
    experience: Optional[str] = None,
    work_mode: Optional[str] = None,
    industry: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    selected = {
        "title": title,
        "company": company,
        "location": location,
        "site": site,
        "job_type": job_type,
        "experience": experience,
        "work_mode": work_mode,
        "industry": industry,
    }
    all_jobs = db.query(Job).order_by(Job.last_seen_at.desc()).all()

    def jobs_without(field: str) -> List[Job]:
        params = dict(selected)
        params[field] = None
        return _filtered_jobs(db, jobs=all_jobs, **params)

    title_jobs = jobs_without("title")
    company_jobs = jobs_without("company")
    location_jobs = jobs_without("location")
    site_jobs = jobs_without("site")
    job_type_jobs = jobs_without("job_type")
    experience_jobs = jobs_without("experience")
    work_mode_jobs = jobs_without("work_mode")
    industry_jobs = jobs_without("industry")
    return {
        "titles": _distinct_values([job.title for job in title_jobs]),
        "companies": _distinct_values([job.company for job in company_jobs]),
        "locations": _distinct_values([job.location for job in location_jobs]),
        "sites": _distinct_values([job.site for job in site_jobs]),
        "job_types": _distinct_values([job.job_type for job in job_type_jobs]),
        "experiences": _distinct_values(
            [_job_experience(job, job.raw_data if isinstance(job.raw_data, dict) else {}) for job in experience_jobs]
        ),
        "work_modes": _distinct_values(
            [_raw_text(job.raw_data if isinstance(job.raw_data, dict) else {}, "work_from_home_type") for job in work_mode_jobs]
        ),
        "industries": _distinct_values(
            [_raw_text(job.raw_data if isinstance(job.raw_data, dict) else {}, "company_industry") for job in industry_jobs]
        ),
    }


@router.get("/me/jobs")
def list_my_jobs(
    q: Optional[str] = None,
    title: Optional[str] = None,
    location: Optional[str] = None,
    company: Optional[str] = None,
    site: Optional[str] = None,
    job_type: Optional[str] = None,
    experience: Optional[str] = None,
    work_mode: Optional[str] = None,
    industry: Optional[str] = None,
    min_score: Optional[float] = Query(None, ge=0, le=100),
    shortlisted: Optional[bool] = None,
    ignored: Optional[bool] = Query(False),
    sort: str = Query("match_score"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jobs = _filtered_jobs(
        db,
        title=title,
        company=company,
        location=location,
        site=site,
        job_type=job_type,
        experience=experience,
        work_mode=work_mode,
        industry=industry,
    )
    if q:
        like = q.strip().lower()
        jobs = [
            job
            for job in jobs
            if like in (job.title or "").lower()
            or like in (job.company or "").lower()
            or like in (job.description or "").lower()
        ]

    total = len(jobs)
    jobs = jobs[offset : offset + limit]
    if jobs:
        existing_ids = {
            row.job_id
            for row in db.query(UserJob.job_id)
            .filter(UserJob.user_id == user.id, UserJob.job_id.in_([job.id for job in jobs]))
            .all()
        }
        missing = [job for job in jobs if job.id not in existing_ids]
        if missing:
            recalculate_user_matches(db, user.id, jobs=missing)

    rows = {
        row.job_id: row
        for row in db.query(UserJob)
        .filter(UserJob.user_id == user.id, UserJob.job_id.in_([job.id for job in jobs] or [0]))
        .all()
    }
    items = []
    for job in jobs:
        row = rows.get(job.id)
        if ignored is False and row and row.ignored:
            continue
        if ignored is True and not (row and row.ignored):
            continue
        if shortlisted is True and not (row and row.shortlisted):
            continue
        if min_score is not None and (row is None or (row.match_score or 0) < min_score):
            continue
        items.append(_serialize_user_job(job, row))

    if sort == "match_score":
        items.sort(key=lambda item: item.get("match_score") or 0, reverse=True)
    elif sort == "date_posted":
        items.sort(key=lambda item: item.get("date_posted") or "", reverse=True)

    return {"total": total, "count": len(items), "limit": limit, "offset": offset, "jobs": items}


@router.get("/me/jobs/{job_id}")
def get_my_job(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    row = (
        db.query(UserJob)
        .filter(UserJob.user_id == user.id, UserJob.job_id == job_id)
        .one_or_none()
    )
    if row is None or row.match_score is None:
        recalculate_user_matches(db, user.id, jobs=[job])
        row = (
            db.query(UserJob)
            .filter(UserJob.user_id == user.id, UserJob.job_id == job_id)
            .one_or_none()
        )
        if row is None:
            row = get_or_create_user_job(db, user.id, job_id)
            db.commit()
            db.refresh(row)
    data = _serialize_user_job(job, row)
    data["description"] = job.description
    return data


@router.post("/me/jobs/{job_id}/actions")
def update_job_actions(
    job_id: int,
    payload: JobActionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    row = get_or_create_user_job(db, user.id, job_id)
    if payload.shortlisted is not None:
        row.shortlisted = payload.shortlisted
        if payload.shortlisted:
            row.ignored = False
    if payload.ignored is not None:
        row.ignored = payload.ignored
        if payload.ignored:
            row.shortlisted = False
    db.commit()
    db.refresh(row)
    return _serialize_user_job(job, row)


@router.get("/me/applications")
def list_applications(
    status_filter: Optional[str] = Query(None, alias="status"),
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Application).filter(Application.user_id == user.id)
    if not include_archived:
        query = query.filter(Application.archived.is_(False))
    if status_filter:
        query = query.filter(Application.status == status_filter)
    applications = query.order_by(Application.updated_at.desc()).all()
    return {
        "statuses": APPLICATION_STATUSES,
        "count": len(applications),
        "applications": [_serialize_application(item) for item in applications],
    }


@router.post("/me/applications")
def create_application(
    payload: ApplicationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.status not in APPLICATION_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid application status")

    job = None
    if payload.job_id is not None:
        job = db.get(Job, payload.job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        existing = (
            db.query(Application)
            .filter(Application.user_id == user.id, Application.job_id == payload.job_id)
            .one_or_none()
        )
        if existing:
            raise HTTPException(status_code=409, detail="You already have an application for this job")

    title = payload.title or (job.title if job else None)
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")

    application = Application(
        user_id=user.id,
        job_id=payload.job_id,
        title=title,
        company=payload.company or (job.company if job else None),
        job_url=payload.job_url or (job.job_url if job else None),
        status=payload.status,
        notes=payload.notes,
        follow_up_date=payload.follow_up_date,
        source=payload.source or (job.site if job else "manual"),
        applied_at=dt.datetime.now(dt.timezone.utc) if payload.status == "applied" else None,
    )
    db.add(application)
    db.flush()
    db.add(
        ApplicationStatusHistory(
            application_id=application.id,
            from_status=None,
            to_status=application.status,
            note="Application created",
        )
    )
    if payload.job_id is not None:
        row = get_or_create_user_job(db, user.id, payload.job_id)
        row.shortlisted = True
        row.ignored = False
    db.commit()
    db.refresh(application)
    return _serialize_application(application, include_history=True)


@router.get("/me/applications/{application_id}")
def get_application(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    application = _get_owned_application(db, user, application_id)
    return _serialize_application(application, include_history=True)


@router.patch("/me/applications/{application_id}")
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    application = _get_owned_application(db, user, application_id)
    if payload.status is not None:
        if payload.status not in APPLICATION_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid application status")
        if payload.status != application.status:
            db.add(
                ApplicationStatusHistory(
                    application_id=application.id,
                    from_status=application.status,
                    to_status=payload.status,
                    note=payload.note,
                )
            )
            application.status = payload.status
            if payload.status == "applied" and application.applied_at is None:
                application.applied_at = dt.datetime.now(dt.timezone.utc)
    if payload.notes is not None:
        application.notes = payload.notes
    if payload.follow_up_date is not None:
        application.follow_up_date = payload.follow_up_date
    if payload.title is not None:
        application.title = payload.title
    if payload.company is not None:
        application.company = payload.company
    if payload.job_url is not None:
        application.job_url = payload.job_url
    if payload.archived is not None:
        application.archived = payload.archived
    db.commit()
    db.refresh(application)
    return _serialize_application(application, include_history=True)


@router.get("/me/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs_total = db.query(Job).count()
    recent_jobs = db.query(Job).order_by(Job.last_seen_at.desc()).limit(50).all()
    if recent_jobs:
        scored_ids = {
            row.job_id
            for row in db.query(UserJob.job_id)
            .filter(
                UserJob.user_id == user.id,
                UserJob.job_id.in_([job.id for job in recent_jobs]),
                UserJob.match_score.isnot(None),
            )
            .all()
        }
        missing = [job for job in recent_jobs if job.id not in scored_ids]
        if missing:
            recalculate_user_matches(db, user.id, jobs=missing)
    user_jobs = db.query(UserJob).filter(UserJob.user_id == user.id).all()
    high_matches = [row for row in user_jobs if (row.match_score or 0) >= 70 and not row.ignored]
    applications = (
        db.query(Application)
        .filter(Application.user_id == user.id, Application.archived.is_(False))
        .all()
    )
    status_breakdown: Dict[str, int] = {}
    for application in applications:
        status_breakdown[application.status] = status_breakdown.get(application.status, 0) + 1

    today = dt.date.today()
    pending_follow_ups = [
        _serialize_application(item)
        for item in applications
        if item.follow_up_date and item.follow_up_date <= today
        and item.status not in {"rejected", "withdrawn", "joined", "offer_declined"}
    ]
    recommended_rows = sorted(
        [row for row in user_jobs if not row.ignored],
        key=lambda row: row.match_score or 0,
        reverse=True,
    )[:5]
    recommended = []
    for row in recommended_rows:
        job = db.get(Job, row.job_id)
        if job:
            recommended.append(_serialize_user_job(job, row))

    recent_activity = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.updated_at.desc())
        .limit(8)
        .all()
    )
    next_actions = []
    profile = db.get(UserProfile, user.id)
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not profile or not (profile.skills or profile.preferred_roles):
        next_actions.append("Complete your profile skills and preferred roles.")
    if resume is None:
        next_actions.append("Upload a resume so matching can use your background.")
    if pending_follow_ups:
        next_actions.append(f"Follow up on {len(pending_follow_ups)} application(s).")
    if high_matches:
        next_actions.append("Review highly matched jobs and shortlist the strongest ones.")
    if not next_actions:
        next_actions.append("Search for new jobs and keep application statuses up to date.")

    return {
        "jobs_discovered": jobs_total,
        "highly_matched_jobs": len(high_matches),
        "shortlisted_jobs": len([row for row in user_jobs if row.shortlisted]),
        "applications_total": len(applications),
        "status_breakdown": status_breakdown,
        "pending_follow_ups": pending_follow_ups,
        "recommended_jobs": recommended,
        "recent_activity": [_serialize_application(item) for item in recent_activity],
        "next_actions": next_actions,
    }
