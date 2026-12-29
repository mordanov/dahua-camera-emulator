import re
from pathlib import Path

import httpx
import pytest

from tests.conftest import FAKE_JPEG

pytestmark = pytest.mark.integration


def authed(client: httpx.AsyncClient) -> httpx.AsyncClient:
    client.auth = httpx.DigestAuth("admin", "test-pass")
    return client


@pytest.mark.parametrize(
    "path",
    [
        "/cgi-bin/magicBox.cgi?action=getSystemInfo",
        "/cgi-bin/configManager.cgi?action=getConfig&name=Network",
        "/cgi-bin/configManager.cgi?action=getConfig&name=Encode",
        "/cgi-bin/snapshot.cgi?channel=1",
        "/cgi-bin/global.cgi?action=getCurrentTime",
    ],
)
async def test_requires_auth_then_works(client: httpx.AsyncClient, path: str) -> None:
    response = await client.get(path)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Digest ")
    client.auth = httpx.DigestAuth("admin", "wrong")
    assert (await client.get(path)).status_code == 401
    assert (await authed(client).get(path)).status_code == 200


async def test_system_info(client: httpx.AsyncClient) -> None:
    r = await authed(client).get("/cgi-bin/magicBox.cgi?action=getSystemInfo")
    assert "serialNumber=EMU000000000001" in r.text
    assert r.headers["content-type"].startswith("text/plain")


async def test_snapshot_returns_configured_jpeg(client: httpx.AsyncClient) -> None:
    r = await authed(client).get("/cgi-bin/snapshot.cgi?channel=1")
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == FAKE_JPEG


async def test_snapshot_bad_channel_is_400(client: httpx.AsyncClient) -> None:
    assert (await authed(client).get("/cgi-bin/snapshot.cgi?channel=2")).status_code == 400


@pytest.mark.parametrize(
    "path",
    [
        "/cgi-bin/magicBox.cgi?action=reboot",
        "/cgi-bin/configManager.cgi?action=getConfig&name=Ptz",
        "/cgi-bin/configManager.cgi?action=setConfig&name=Network",
    ],
)
async def test_unsupported_commands_are_400(client: httpx.AsyncClient, path: str) -> None:
    r = await authed(client).get(path)
    assert r.status_code == 400
    assert r.text.startswith("Error")


async def test_current_time(client: httpx.AsyncClient) -> None:
    r = await authed(client).get("/cgi-bin/global.cgi?action=getCurrentTime")
    assert re.match(r"result=\d{4}-", r.text)


async def test_cgi_disabled_is_404(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("CGI_ENABLED", "false")
    get_settings.cache_clear()
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(
        transport=transport, base_url="http://t", auth=httpx.DigestAuth("admin", "test-pass")
    ) as c:
        assert (await c.get("/cgi-bin/global.cgi?action=getCurrentTime")).status_code == 404


async def test_offline_camera_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("CAMERA_ONLINE", "false")
    get_settings.cache_clear()
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(
        transport=transport, base_url="http://t", auth=httpx.DigestAuth("admin", "test-pass")
    ) as c:
        assert (await c.get("/cgi-bin/global.cgi?action=getCurrentTime")).status_code == 503
