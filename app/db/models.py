"""SQLAlchemy ORM models for JobSpy PostgreSQL persistence."""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db.database import Base


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dedup_key = Column(String(64), unique=True, nullable=False, index=True)
    external_id = Column(String(255), nullable=True, index=True)
    site = Column(String(64), nullable=True, index=True)
    title = Column(Text, nullable=True)
    company = Column(Text, nullable=True, index=True)
    location = Column(Text, nullable=True)
    job_url = Column(Text, nullable=True)
    job_url_direct = Column(Text, nullable=True)
    job_type = Column(String(128), nullable=True)
    is_remote = Column(Boolean, nullable=True)
    date_posted = Column(Date, nullable=True, index=True)
    salary_source = Column(String(64), nullable=True)
    interval = Column(String(64), nullable=True)
    min_amount = Column(Float, nullable=True)
    max_amount = Column(Float, nullable=True)
    currency = Column(String(16), nullable=True)
    description = Column(Text, nullable=True)
    search_term = Column(Text, nullable=True)
    search_location = Column(Text, nullable=True)
    raw_data = Column(JSONB, nullable=False, default=dict)
    first_seen_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    times_seen = Column(Integer, default=1, server_default="1", nullable=False)


class SearchRun(Base):
    __tablename__ = "search_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(64), nullable=True, index=True)
    params = Column(JSONB, nullable=False, default=dict)
    total_found = Column(Integer, default=0, nullable=False)
    new_saved = Column(Integer, default=0, nullable=False)
    duplicates_skipped = Column(Integer, default=0, nullable=False)
    cached = Column(Boolean, default=False, nullable=False)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
