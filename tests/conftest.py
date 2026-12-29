from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest

from app.config import get_settings
from app.main import create_app

# Smallest byte string that passes the JPEG signature check; not a decodable image.
FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"emulator-test" + b"\xff\xd9"

CAMERA_ENV = {
    "ENVIRONMENT": "test",
    "CAMERA_NAME": "Camera-01",
    "CAMERA_SERIAL": "EMU000000000001",
    "CAMERA_IP_LOCAL": "10.20.0.101",
    "CAMERA_IP_VPN": "192.168.60.101",
    "CAMERA_GATEWAY": "192.168.60.1",
    "CAMERA_MAC": "02:DA:00:00:00:01",
    "CAMERA_USERNAME": "admin",
    "CAMERA_PASSWORD": "test-pass",
}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    image = tmp_path / "camera.jpg"
    image.write_bytes(FAKE_JPEG)
    for key, value in {**CAMERA_ENV, "IMAGE_PATH": str(image)}.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
