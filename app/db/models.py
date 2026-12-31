"""SQLAlchemy ORM models for JobSpy PostgreSQL persistence."""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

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


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, server_default="true", nullable=False)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    profile = relationship("UserProfile", back_populates="user", uselist=False)
    resume = relationship("Resume", back_populates="user", uselist=False)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name = Column(String(255), nullable=True)
    skills = Column(JSONB, nullable=False, default=list)
    experience_years = Column(Float, nullable=True)
    preferred_roles = Column(JSONB, nullable=False, default=list)
    expected_salary = Column(Float, nullable=True)
    current_salary = Column(Float, nullable=True)
    location = Column(String(255), nullable=True)
    notice_period_days = Column(Integer, nullable=True)
    work_mode = Column(String(32), nullable=True)
    employment_type = Column(String(64), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User", back_populates="profile")


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=True)
    file_path = Column(Text, nullable=False)
    extracted_text = Column(Text, nullable=True)
    extracted_data = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User", back_populates="resume")


class UserJob(Base):
    __tablename__ = "user_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_user_jobs_user_job"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id = Column(
        Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_score = Column(Float, nullable=True)
    matching_skills = Column(JSONB, nullable=False, default=list)
    missing_skills = Column(JSONB, nullable=False, default=list)
    reason = Column(Text, nullable=True)
    shortlisted = Column(Boolean, default=False, server_default="false", nullable=False)
    ignored = Column(Boolean, default=False, server_default="false", nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_applications_user_job"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    title = Column(Text, nullable=False)
    company = Column(Text, nullable=True)
    job_url = Column(Text, nullable=True)
    status = Column(String(64), nullable=False, default="shortlisted", index=True)
    notes = Column(Text, nullable=True)
    follow_up_date = Column(Date, nullable=True, index=True)
    source = Column(String(64), nullable=True)
    applied_at = Column(DateTime(timezone=True), nullable=True)
    archived = Column(Boolean, default=False, server_default="false", nullable=False)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    history = relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.created_at",
    )


class ApplicationStatusHistory(Base):
    __tablename__ = "application_status_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    application_id = Column(
        Integer,
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status = Column(String(64), nullable=True)
    to_status = Column(String(64), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    application = relationship("Application", back_populates="history")
