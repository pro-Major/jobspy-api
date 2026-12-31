"""Rate limiter path exemption tests."""
from app.middleware.rate_limiter import is_rate_limit_exempt


def test_exact_and_child_paths_are_exempt():
    assert is_rate_limit_exempt("/app")
    assert is_rate_limit_exempt("/app/jobs")
    assert is_rate_limit_exempt("/static/app.js")
    assert is_rate_limit_exempt("/api/v1/auth/login")
    assert is_rate_limit_exempt("/api/v1/me")
    assert is_rate_limit_exempt("/api/v1/me/jobs")


def test_lookalike_prefixes_are_not_exempt():
    assert not is_rate_limit_exempt("/apple")
    assert not is_rate_limit_exempt("/staticfoo")
    assert not is_rate_limit_exempt("/api/v1/me_something_malicious")
    assert not is_rate_limit_exempt("/api/v1/authz")
    assert not is_rate_limit_exempt("/api/v1/jobs")
