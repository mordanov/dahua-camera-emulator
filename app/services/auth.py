"""HTTP Digest (RFC 2617, qop=auth) and opt-in Basic. Stateless: the nonce is signed."""

import base64
import binascii
import hashlib
import hmac
import os
import re
import time

from app.config import Settings

_NONCE_TTL = 300
_KEY = os.urandom(32)  # per process; nonces die with the container
_PARAM = re.compile(r'(\w+)=(?:"([^"]*)"|([^\s,]+))')


def realm(s: Settings) -> str:
    return f"Login to {s.camera_serial}"


def _md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def _sign(ts: str) -> str:
    return hmac.new(_KEY, ts.encode(), hashlib.sha256).hexdigest()[:32]


def _make_nonce() -> str:
    ts = str(int(time.time()))
    return f"{ts}-{_sign(ts)}"


def _nonce_valid(nonce: str) -> bool:
    ts, _, sig = nonce.partition("-")
    if not ts.isdigit() or not hmac.compare_digest(sig, _sign(ts)):
        return False
    return 0 <= time.time() - int(ts) <= _NONCE_TTL


def challenge(s: Settings) -> str:
    if s.http_auth == "basic":
        return f'Basic realm="{realm(s)}"'
    return f'Digest realm="{realm(s)}", qop="auth", nonce="{_make_nonce()}", algorithm=MD5'


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def _check_basic(value: str, s: Settings) -> bool:
    try:
        user, _, password = base64.b64decode(value, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False
    return _same(user, s.camera_username) and _same(password, s.camera_password.get_secret_value())


def _check_digest(value: str, method: str, uri: str, s: Settings) -> bool:
    p = {k: (q or u) for k, q, u in _PARAM.findall(value)}
    needed = ("username", "nonce", "uri", "response", "nc", "cnonce")
    if any(k not in p for k in needed) or p.get("qop") != "auth":
        return False
    if p["uri"] != uri or not _nonce_valid(p["nonce"]):
        return False
    ha1 = _md5(f"{s.camera_username}:{realm(s)}:{s.camera_password.get_secret_value()}")
    ha2 = _md5(f"{method}:{uri}")
    expected = _md5(f"{ha1}:{p['nonce']}:{p['nc']}:{p['cnonce']}:auth:{ha2}")
    return _same(p["username"], s.camera_username) and _same(p["response"], expected)


def check_authorization(header: str | None, method: str, uri: str, s: Settings) -> bool:
    if not header:
        return False
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "basic" and s.http_auth == "basic":
        return _check_basic(value.strip(), s)
    if scheme.lower() == "digest" and s.http_auth == "digest":
        return _check_digest(value, method, uri, s)
    return False
