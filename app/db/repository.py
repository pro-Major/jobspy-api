"""Repository helpers for deduplicated job persistence and querying."""
import datetime as dt
import decimal
import hashlib
import logging
import math
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import pandas as pd
from sqlalchemy import asc, desc, func, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.database import SessionLocal, is_db_configured
from app.db.models import Job, SearchRun

logger = logging.getLogger(__name__)

# Query parameters that identify a specific job listing across boards
IMPORTANT_QUERY_PARAMS = {
    "jk",
    "vjk",
    "jobid",
    "job_id",
    "gh_jid",
    "currentjobid",
    "id",
    "vacancy_id",
}

SORT_COLUMNS = {
    "last_seen_at": Job.last_seen_at,
    "first_seen_at": Job.first_seen_at,
    "date_posted": Job.date_posted,
    "min_amount": Job.min_amount,
    "max_amount": Job.max_amount,
    "id": Job.id,
}


def sanitize_value(value: Any) -> Any:
    """Convert pandas/numpy/date/decimal values into JSON-safe Python primitives."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return [sanitize_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): sanitize_value(v) for k, v in value.items()}
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        try:
            return sanitize_value(value.item())
        except Exception:
            pass
    return value


def sanitize_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return a JSON-safe copy of a job record dict."""
    return {str(k): sanitize_value(v) for k, v in record.items()}


def _clean_str(value: Any, max_len: Optional[int] = None) -> Optional[str]:
    val = sanitize_value(value)
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    return s[:max_len] if max_len else s


def _clean_float(value: Any) -> Optional[float]:
    val = sanitize_value(value)
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _clean_bool(value: Any) -> Optional[bool]:
    val = sanitize_value(value)
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
        return None
    return bool(val)


def _clean_date(value: Any) -> Optional[dt.date]:
    val = sanitize_value(value)
    if val is None or val == "":
        return None
    if isinstance(val, dt.datetime):
        return val.date()
    if isinstance(val, dt.date):
        return val
    if isinstance(val, str):
        try:
            return dt.date.fromisoformat(val[:10])
        except ValueError:
            return None
    return None


def normalize_url(url: str) -> str:
    """Normalize a job URL by removing tracking query params and fragments."""
    try:
        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower() or "https"
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/")
        kept_params = [
            (k.lower(), v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() in IMPORTANT_QUERY_PARAMS
        ]
        kept_params.sort()
        query = urlencode(kept_params)
        return urlunparse((scheme, netloc, path, "", query, ""))
    except Exception:
        return url.strip().lower().rstrip("/")


def compute_dedup_key(record: Dict[str, Any]) -> str:
    """Build a deterministic SHA-256 deduplication key for a job record."""
    site = (_clean_str(record.get("site")) or "unknown").lower()
    external_id = _clean_str(record.get("id"))
    job_url = _clean_str(record.get("job_url"))

    if external_id:
        raw_key = f"{site}:id:{external_id}"
    elif job_url:
        raw_key = f"{site}:url:{normalize_url(job_url)}"
    else:
        title = (_clean_str(record.get("title")) or "").lower()
        company = (_clean_str(record.get("company")) or "").lower()
        location = (_clean_str(record.get("location")) or "").lower()
        raw_key = f"{site}:fp:{title}|{company}|{location}"

    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _record_to_row(
    record: Dict[str, Any],
    search_term: Optional[str] = None,
    search_location: Optional[str] = None,
) -> Dict[str, Any]:
    clean = sanitize_record(record)
    return {
        "dedup_key": compute_dedup_key(clean),
        "external_id": _clean_str(clean.get("id"), 255),
        "site": (_clean_str(clean.get("site"), 64) or "").lower() or None,
        "title": _clean_str(clean.get("title")),
        "company": _clean_str(clean.get("company")),
        "location": _clean_str(clean.get("location")),
        "job_url": _clean_str(clean.get("job_url")),
        "job_url_direct": _clean_str(clean.get("job_url_direct")),
        "job_type": _clean_str(clean.get("job_type"), 128),
        "is_remote": _clean_bool(clean.get("is_remote")),
        "date_posted": _clean_date(clean.get("date_posted")),
        "salary_source": _clean_str(clean.get("salary_source"), 64),
        "interval": _clean_str(clean.get("interval"), 64),
        "min_amount": _clean_float(clean.get("min_amount")),
        "max_amount": _clean_float(clean.get("max_amount")),
        "currency": _clean_str(clean.get("currency"), 16),
        "description": _clean_str(clean.get("description")),
        "search_term": _clean_str(search_term),
        "search_location": _clean_str(search_location),
        "raw_data": clean,
    }


def save_search_results(
    records: List[Dict[str, Any]],
    search_params: Dict[str, Any],
    request_id: Optional[str] = None,
    cached: bool = False,
    duration_ms: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """
    Upsert job records into PostgreSQL with deduplication and record the search run.

    Returns summary counts or None if the database is not configured.
    """
    if not is_db_configured():
        return None

    search_term = search_params.get("search_term") or search_params.get(
        "google_search_term"
    )
    search_location = search_params.get("location")
    safe_params = sanitize_record(search_params)

    # Deduplicate within this batch so ON CONFLICT never hits the same key twice
    deduped_rows: Dict[str, Dict[str, Any]] = {}
    in_batch_dups = 0
    for rec in records:
        row = _record_to_row(
            rec,
            search_term=search_term,
            search_location=search_location,
        )
        if row["dedup_key"] in deduped_rows:
            in_batch_dups += 1
        else:
            deduped_rows[row["dedup_key"]] = row

    rows = list(deduped_rows.values())
    new_saved = 0
    existing_updated = 0

    db = SessionLocal()
    try:
        if rows:
            stmt = pg_insert(Job).values(rows)
            excluded = stmt.excluded

            # Update metadata on conflict without overwriting existing non-null fields with NULL
            update_cols = {
                "external_id": func.coalesce(excluded.external_id, Job.external_id),
                "site": func.coalesce(excluded.site, Job.site),
                "title": func.coalesce(excluded.title, Job.title),
                "company": func.coalesce(excluded.company, Job.company),
                "location": func.coalesce(excluded.location, Job.location),
                "job_url": func.coalesce(excluded.job_url, Job.job_url),
                "job_url_direct": func.coalesce(
                    excluded.job_url_direct, Job.job_url_direct
                ),
                "job_type": func.coalesce(excluded.job_type, Job.job_type),
                "is_remote": func.coalesce(excluded.is_remote, Job.is_remote),
                "date_posted": func.coalesce(excluded.date_posted, Job.date_posted),
                "salary_source": func.coalesce(
                    excluded.salary_source, Job.salary_source
                ),
                "interval": func.coalesce(excluded.interval, Job.interval),
                "min_amount": func.coalesce(excluded.min_amount, Job.min_amount),
                "max_amount": func.coalesce(excluded.max_amount, Job.max_amount),
                "currency": func.coalesce(excluded.currency, Job.currency),
                "description": func.coalesce(excluded.description, Job.description),
                "raw_data": excluded.raw_data,
                "last_seen_at": func.now(),
                "times_seen": Job.times_seen + 1,
            }

            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=[Job.dedup_key],
                set_=update_cols,
            ).returning(Job.id, text("(xmax = 0) AS inserted"))

            results = db.execute(upsert_stmt).fetchall()
            for _, inserted in results:
                if inserted:
                    new_saved += 1
                else:
                    existing_updated += 1

        duplicates_skipped = existing_updated + in_batch_dups

        run = SearchRun(
            request_id=request_id,
            params=safe_params,
            total_found=len(records),
            new_saved=new_saved,
            duplicates_skipped=duplicates_skipped,
            cached=cached,
            duration_ms=duration_ms,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        logger.info(
            f"Saved search run #{run.id}: total={len(records)}, "
            f"new={new_saved}, duplicates={duplicates_skipped}"
        )
        return {
            "search_run_id": run.id,
            "total": len(records),
            "new": new_saved,
            "duplicates": duplicates_skipped,
        }
    except Exception as exc:
        db.rollback()
        logger.exception(f"Failed to persist search results to PostgreSQL: {exc}")
        return {"error": str(exc), "total": len(records), "new": 0, "duplicates": 0}
    finally:
        db.close()


def serialize_job(job: Job, include_raw: bool = False) -> Dict[str, Any]:
    """Convert a Job ORM object to a JSON-serializable dict."""
    data = {
        "id": job.id,
        "dedup_key": job.dedup_key,
        "external_id": job.external_id,
        "site": job.site,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "job_url": job.job_url,
        "job_url_direct": job.job_url_direct,
        "job_type": job.job_type,
        "is_remote": job.is_remote,
        "date_posted": job.date_posted.isoformat() if job.date_posted else None,
        "salary_source": job.salary_source,
        "interval": job.interval,
        "min_amount": job.min_amount,
        "max_amount": job.max_amount,
        "currency": job.currency,
        "description": job.description,
        "search_term": job.search_term,
        "search_location": job.search_location,
        "first_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else None,
        "last_seen_at": job.last_seen_at.isoformat() if job.last_seen_at else None,
        "times_seen": job.times_seen,
    }
    if include_raw:
        data["raw_data"] = job.raw_data
    return data


def list_jobs(
    db: Session,
    site: Optional[str] = None,
    company: Optional[str] = None,
    search_term: Optional[str] = None,
    location: Optional[str] = None,
    is_remote: Optional[bool] = None,
    since: Optional[dt.datetime] = None,
    limit: int = 50,
    offset: int = 0,
    sort_by: str = "last_seen_at",
    sort_order: str = "desc",
) -> Tuple[int, List[Job]]:
    """Query saved jobs with optional filters, sorting, and pagination."""
    query = db.query(Job)

    if site:
        query = query.filter(Job.site == site.strip().lower())
    if company:
        query = query.filter(Job.company.ilike(f"%{company.strip()}%"))
    if search_term:
        term = f"%{search_term.strip()}%"
        query = query.filter(
            Job.title.ilike(term)
            | Job.search_term.ilike(term)
            | Job.description.ilike(term)
        )
    if location:
        query = query.filter(Job.location.ilike(f"%{location.strip()}%"))
    if is_remote is not None:
        query = query.filter(Job.is_remote == is_remote)
    if since is not None:
        query = query.filter(Job.last_seen_at >= since)

    total = query.count()
    col = SORT_COLUMNS.get(sort_by, Job.last_seen_at)
    order_fn = asc if sort_order.lower() == "asc" else desc
    items = query.order_by(order_fn(col).nulls_last(), desc(Job.id)).offset(offset).limit(limit).all()
    return total, items


def get_job_by_id(db: Session, job_id: int) -> Optional[Job]:
    return db.query(Job).filter(Job.id == job_id).first()


def list_search_runs(
    db: Session, limit: int = 20, offset: int = 0
) -> Tuple[int, List[SearchRun]]:
    query = db.query(SearchRun)
    total = query.count()
    items = (
        query.order_by(desc(SearchRun.created_at), desc(SearchRun.id))
        .offset(offset)
        .limit(limit)
        .all()
    )
    return total, items


def get_dashboard_stats(
    db: Session, top_limit: int = 10, recent_runs_limit: int = 10
) -> Dict[str, Any]:
    """Aggregate dashboard metrics from jobs and search_runs tables."""
    now = dt.datetime.now(dt.timezone.utc)
    t_1h = now - dt.timedelta(hours=1)
    t_24h = now - dt.timedelta(hours=24)
    t_7d = now - dt.timedelta(days=7)

    total_unique_jobs = db.query(func.count(Job.id)).scalar() or 0
    new_last_1h = (
        db.query(func.count(Job.id)).filter(Job.first_seen_at >= t_1h).scalar() or 0
    )
    new_last_24h = (
        db.query(func.count(Job.id)).filter(Job.first_seen_at >= t_24h).scalar() or 0
    )
    new_last_7d = (
        db.query(func.count(Job.id)).filter(Job.first_seen_at >= t_7d).scalar() or 0
    )
    remote_jobs = (
        db.query(func.count(Job.id)).filter(Job.is_remote.is_(True)).scalar() or 0
    )
    jobs_with_salary = (
        db.query(func.count(Job.id))
        .filter((Job.min_amount.isnot(None)) | (Job.max_amount.isnot(None)))
        .scalar()
        or 0
    )

    run_totals = db.query(
        func.count(SearchRun.id),
        func.coalesce(func.sum(SearchRun.total_found), 0),
        func.coalesce(func.sum(SearchRun.new_saved), 0),
        func.coalesce(func.sum(SearchRun.duplicates_skipped), 0),
        func.max(SearchRun.created_at),
    ).one()
    total_calls, total_scraped, total_new_saved, total_dups, last_run_at = run_totals
    total_scraped = int(total_scraped)
    total_dups = int(total_dups)
    dup_rate = round((total_dups / total_scraped) * 100, 1) if total_scraped > 0 else 0.0

    # Unique jobs per site (including new in last 24h)
    site_job_rows = (
        db.query(
            Job.site,
            func.count(Job.id),
            func.count(Job.id).filter(Job.first_seen_at >= t_24h),
        )
        .group_by(Job.site)
        .order_by(desc(func.count(Job.id)))
        .all()
    )
    by_site_map: Dict[str, Dict[str, Any]] = {}
    for site, count, new_24 in site_job_rows:
        key = site or "unknown"
        by_site_map[key] = {
            "site": key,
            "jobs": int(count),
            "new_last_24h": int(new_24),
            "calls": 0,
            "total_found": 0,
            "new_saved": 0,
            "duplicates_skipped": 0,
        }

    # Aggregate calls/new/dups per site (for single-site runs) & per search term
    by_term_map: Dict[str, Dict[str, Any]] = {}
    all_runs = db.query(SearchRun).all()
    for r in all_runs:
        params = r.params or {}
        sites = params.get("site_name") or []
        if isinstance(sites, str):
            sites = [sites]
        if len(sites) == 1:
            sk = str(sites[0]).lower()
            entry = by_site_map.setdefault(
                sk,
                {
                    "site": sk,
                    "jobs": 0,
                    "new_last_24h": 0,
                    "calls": 0,
                    "total_found": 0,
                    "new_saved": 0,
                    "duplicates_skipped": 0,
                },
            )
            entry["calls"] += 1
            entry["total_found"] += int(r.total_found or 0)
            entry["new_saved"] += int(r.new_saved or 0)
            entry["duplicates_skipped"] += int(r.duplicates_skipped or 0)

        term = params.get("search_term") or params.get("google_search_term") or "unspecified"
        t_entry = by_term_map.setdefault(
            term,
            {
                "search_term": term,
                "jobs": 0,
                "calls": 0,
                "new_saved": 0,
                "duplicates_skipped": 0,
            },
        )
        t_entry["calls"] += 1
        t_entry["new_saved"] += int(r.new_saved or 0)
        t_entry["duplicates_skipped"] += int(r.duplicates_skipped or 0)

    term_job_rows = (
        db.query(Job.search_term, func.count(Job.id))
        .group_by(Job.search_term)
        .all()
    )
    for term, count in term_job_rows:
        tk = term or "unspecified"
        t_entry = by_term_map.setdefault(
            tk,
            {
                "search_term": tk,
                "jobs": 0,
                "calls": 0,
                "new_saved": 0,
                "duplicates_skipped": 0,
            },
        )
        t_entry["jobs"] = int(count)

    top_company_rows = (
        db.query(Job.company, func.count(Job.id))
        .filter(Job.company.isnot(None))
        .group_by(Job.company)
        .order_by(desc(func.count(Job.id)))
        .limit(top_limit)
        .all()
    )

    recent_runs = (
        db.query(SearchRun)
        .order_by(desc(SearchRun.created_at), desc(SearchRun.id))
        .limit(recent_runs_limit)
        .all()
    )

    return {
        "generated_at": now.isoformat(),
        "summary": {
            "total_unique_jobs": int(total_unique_jobs),
            "new_last_1h": int(new_last_1h),
            "new_last_24h": int(new_last_24h),
            "new_last_7d": int(new_last_7d),
            "total_calls": int(total_calls),
            "total_scraped_rows": total_scraped,
            "total_new_saved": int(total_new_saved),
            "total_duplicates_skipped": total_dups,
            "duplicate_rate_pct": dup_rate,
            "remote_jobs": int(remote_jobs),
            "onsite_or_unknown_jobs": int(total_unique_jobs - remote_jobs),
            "jobs_with_salary": int(jobs_with_salary),
            "last_run_at": last_run_at.isoformat() if last_run_at else None,
        },
        "by_site": sorted(by_site_map.values(), key=lambda x: x["jobs"], reverse=True),
        "by_search_term": sorted(
            by_term_map.values(), key=lambda x: x["jobs"], reverse=True
        ),
        "top_companies": [
            {"company": c, "jobs": int(n)} for c, n in top_company_rows
        ],
        "recent_runs": [
            {
                "id": r.id,
                "sites": (r.params or {}).get("site_name"),
                "search_term": (r.params or {}).get("search_term")
                or (r.params or {}).get("google_search_term"),
                "location": (r.params or {}).get("location"),
                "total_found": r.total_found,
                "new_saved": r.new_saved,
                "duplicates_skipped": r.duplicates_skipped,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in recent_runs
        ],
    }
