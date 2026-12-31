"""Unit tests for MVP matching and resume skill extraction."""
from types import SimpleNamespace

from app.services.matching import score_job
from app.services.resume_parser import parse_resume_text
from app.services.skills import extract_skills_from_text


def test_extract_skills_from_text():
    skills = extract_skills_from_text("Built APIs with Python, FastAPI and PostgreSQL")
    assert "python" in skills
    assert "fastapi" in skills
    assert "postgresql" in skills


def test_parse_resume_text_extracts_core_fields():
    parsed = parse_resume_text(
        "Jane Doe\njane@example.com\n5 years of experience\nSkills: Python, Docker, AWS"
    )
    assert parsed["email"] == "jane@example.com"
    assert parsed["experience_years"] == 5
    assert "python" in parsed["skills"]


def test_score_job_rewards_matching_skills():
    job = SimpleNamespace(
        title="Python Backend Engineer",
        description="Need Python, FastAPI and PostgreSQL. 3 years experience.",
        job_type="fulltime",
        location="Bengaluru",
        is_remote=False,
        min_amount=2000000,
        max_amount=3000000,
    )
    profile = SimpleNamespace(
        skills=["python", "fastapi", "postgresql"],
        experience_years=5,
        preferred_roles=["backend engineer"],
        expected_salary=2500000,
        location="Bengaluru",
        work_mode="onsite",
    )
    result = score_job(job, profile, None)
    assert result["match_score"] >= 70
    assert "python" in result["matching_skills"]
    assert result["reason"]
