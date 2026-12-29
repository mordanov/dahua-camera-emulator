import pytest

from app.config import Settings
from app.services import identity

pytestmark = pytest.mark.unit


def test_local_mode_uses_local_ip() -> None:
    s = Settings(_env_file=None)
    assert identity.advertised_ip(s) == "10.20.0.101"
    assert identity.rtsp_url(s, 1) == "rtsp://10.20.0.101:554/cam/realmonitor?channel=1&subtype=1"
    assert identity.snapshot_url(s) == "http://10.20.0.101/cgi-bin/snapshot.cgi?channel=1"


def test_vpn_mode_uses_vpn_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETWORK_MODE", "vpn")
    s = Settings(_env_file=None)
    assert identity.rtsp_url(s, 0).startswith("rtsp://192.168.60.101:554/")


def test_url_without_auth_has_no_credentials() -> None:
    assert "test-pass" not in identity.rtsp_url(Settings(_env_file=None), 0)


def test_auth_url_escapes_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAMERA_PASSWORD", "p@ss/word")
    url = identity.rtsp_url(Settings(_env_file=None), 0, with_auth=True)
    assert "admin:p%40ss%2Fword@" in url


def test_bad_subtype_rejected() -> None:
    with pytest.raises(ValueError, match="subtype"):
        identity.rtsp_url(Settings(_env_file=None), 2)
