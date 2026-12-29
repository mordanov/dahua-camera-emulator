from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

pytestmark = pytest.mark.unit


def load() -> Settings:
    return Settings(_env_file=None)


def test_valid_env_loads() -> None:
    s = load()
    assert s.camera_mac == "02:DA:00:00:00:01"
    assert s.main_width == 1920 and s.sub_fps == 5
    assert s.http_auth == "digest"


@pytest.mark.parametrize(
    ("name", "value", "field"),
    [
        ("CAMERA_MAC", "not-a-mac", "camera_mac"),
        ("CAMERA_IP_LOCAL", "10.20.0.999", "camera_ip_local"),
        ("MAIN_FPS", "0", "main_fps"),
        ("MAIN_WIDTH", "1921", "Value error"),
        ("IMAGE_MODE", "motion", "image_mode"),
        ("HTTP_AUTH", "none", "http_auth"),
        ("MAIN_CODEC", "vp9", "main_codec"),
        ("CAMERA_TIMEZONE", "Mars/Base", "camera_timezone"),
        ("CAMERA_PASSWORD", "", "camera_password"),
        ("RTSP_DISCONNECT_DURATION", "5", "Value error"),
    ],
)
def test_invalid_values_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, field: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=field):
        load()


def test_missing_image_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_PATH", "/nonexistent.jpg")
    with pytest.raises(ValidationError, match="not readable"):
        load()


def test_non_jpeg_image_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bad = tmp_path / "x.png"
    bad.write_bytes(b"\x89PNG....")
    monkeypatch.setenv("IMAGE_PATH", str(bad))
    with pytest.raises(ValidationError, match="not a JPEG"):
        load()


def test_password_is_not_in_repr() -> None:
    assert "test-pass" not in repr(load())
