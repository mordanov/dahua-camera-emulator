import base64
import hashlib
import re
import time

import pytest

from app.config import Settings
from app.services import auth

pytestmark = pytest.mark.unit


def md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def digest_header(
    s: Settings,
    uri: str,
    password: str = "test-pass",
    nonce: str | None = None,
    method: str = "GET",
) -> str:
    challenge = auth.challenge(s)
    nonce = nonce or re.search(r'nonce="([^"]+)"', challenge).group(1)  # type: ignore[union-attr]
    ha1 = md5(f"admin:{auth.realm(s)}:{password}")
    ha2 = md5(f"{method}:{uri}")
    nc, cnonce = "00000001", "abc"
    resp = md5(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}")
    return (
        f'Digest username="admin", realm="{auth.realm(s)}", nonce="{nonce}", uri="{uri}", '
        f'qop=auth, nc={nc}, cnonce="{cnonce}", response="{resp}"'
    )


def test_missing_header_rejected() -> None:
    assert not auth.check_authorization(None, "GET", "/x", Settings(_env_file=None))


def test_correct_digest_accepted() -> None:
    s = Settings(_env_file=None)
    assert auth.check_authorization(digest_header(s, "/x?a=1"), "GET", "/x?a=1", s)


def test_wrong_password_rejected() -> None:
    s = Settings(_env_file=None)
    assert not auth.check_authorization(digest_header(s, "/x", password="nope"), "GET", "/x", s)


def test_uri_mismatch_rejected() -> None:
    s = Settings(_env_file=None)
    assert not auth.check_authorization(digest_header(s, "/other"), "GET", "/x", s)


def test_forged_nonce_rejected() -> None:
    s = Settings(_env_file=None)
    assert not auth.check_authorization(digest_header(s, "/x", nonce="forged"), "GET", "/x", s)


def test_expired_nonce_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    s = Settings(_env_file=None)
    header = digest_header(s, "/x")
    monkeypatch.setattr(time, "time", lambda: 10**10)
    assert not auth.check_authorization(header, "GET", "/x", s)


def test_basic_rejected_in_digest_mode() -> None:
    s = Settings(_env_file=None)
    token = base64.b64encode(b"admin:test-pass").decode()
    assert not auth.check_authorization(f"Basic {token}", "GET", "/x", s)


def test_basic_accepted_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_AUTH", "basic")
    s = Settings(_env_file=None)
    good = base64.b64encode(b"admin:test-pass").decode()
    bad = base64.b64encode(b"admin:wrong").decode()
    assert auth.check_authorization(f"Basic {good}", "GET", "/x", s)
    assert not auth.check_authorization(f"Basic {bad}", "GET", "/x", s)
    assert auth.challenge(s).startswith("Basic ")
