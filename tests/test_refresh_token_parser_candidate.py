"""Independent offline refresh-token parser tests."""
import pytest
from backend.auth.refresh_rotation_candidate import parse_refresh_token


@pytest.mark.parametrize("raw", [
    None, True, False, 123, b"getman_rt1.id.secret",
    "", "invalid", "wrong.id.secret",
    "getman_rt1..secret", "getman_rt1.id.",
    "getman_rt1.id.secret.extra",
    "getman_rt1." + "A" * 129 + ".secret",
    "getman_rt1.id." + "A" * 499,
    "getman_rt1.bad id.secret",
    "getman_rt1.id.bad secret",
    "getman_rt1." + chr(233) + ".secret",
    "getman_rt1.id." + chr(233),
    "getman_rt1.id.secret" + chr(10),
    "getman_rt1.id.secret=",
    "getman_rt1.id.secret+",
    "getman_rt1.id.secret/",
    "getman_rt1.id." + chr(0),
])
def test_parser_rejects_invalid_format(raw):
    assert parse_refresh_token(raw) is None


@pytest.mark.parametrize("token_id,secret", [
    ("A", "B"),
    ("A" * 128, "B"),
    ("id", "B" * 498),
    ("Az09_-", "Zz90_-"),
])
def test_parser_accepts_valid_boundaries(token_id, secret):
    raw = f"getman_rt1.{token_id}.{secret}"
    assert len(raw) <= 512
    assert parse_refresh_token(raw) == (token_id, secret)
