"""Shared skill vocabulary used for resume parsing and job matching."""

SKILL_CATALOG = [
    "python", "java", "javascript", "typescript", "go", "golang", "rust", "c++", "c#",
    "ruby", "php", "kotlin", "swift", "scala", "r", "matlab", "sql", "nosql",
    "react", "angular", "vue", "next.js", "node.js", "nodejs", "express", "django",
    "flask", "fastapi", "spring", "spring boot", ".net", "dotnet", "laravel",
    "html", "css", "tailwind", "redux", "graphql", "rest", "grpc",
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ansible",
    "linux", "git", "ci/cd", "jenkins", "github actions",
    "postgresql", "postgres", "mysql", "mongodb", "redis", "elasticsearch",
    "kafka", "rabbitmq", "spark", "hadoop", "airflow", "dbt",
    "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "machine learning",
    "deep learning", "nlp", "computer vision", "llm", "openai",
    "data analysis", "data engineering", "etl", "tableau", "power bi",
    "android", "ios", "react native", "flutter",
    "selenium", "cypress", "pytest", "junit",
    "jira", "agile", "scrum", "microservices", "system design",
    "figma", "product management",
]


def normalize_skill(value: str) -> str:
    return " ".join((value or "").strip().lower().replace("_", " ").split())


def extract_skills_from_text(text: str) -> list[str]:
    haystack = f" {(text or '').lower()} "
    found = []
    for skill in SKILL_CATALOG:
        needle = skill.lower()
        token = f" {needle} "
        if token in haystack or f" {needle}," in haystack or f" {needle}." in haystack:
            found.append(skill)
        elif needle in haystack and len(needle) > 3:
            found.append(skill)
    # Preserve order and uniqueness
    seen = set()
    unique = []
    for skill in found:
        key = normalize_skill(skill)
        if key not in seen:
            seen.add(key)
            unique.append(skill)
    return unique
