import base64
import hashlib
from xml.etree import ElementTree as ET

import httpx
import pytest

from app.services.onvif import NS

pytestmark = pytest.mark.integration
DEVICE = "/onvif/device_service"
MEDIA = "/onvif/media_service"


def soap(inner: str, header: str = "") -> str:
    return (
        f'<s:Envelope xmlns:s="{NS["s"]}" xmlns:tds="{NS["tds"]}" xmlns:trt="{NS["trt"]}" '
        f'xmlns:tt="{NS["tt"]}"><s:Header>{header}</s:Header><s:Body>{inner}</s:Body></s:Envelope>'
    )


def wsse(password: str = "test-pass") -> str:
    nonce, created = b"0123456789abcdef", "2026-12-29T10:00:00Z"
    digest = base64.b64encode(
        hashlib.sha1(nonce + created.encode() + password.encode(), usedforsecurity=False).digest()
    ).decode()
    return (
        '<wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-'
        'wssecurity-secext-1.0.xsd" xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401'
        '-wss-wssecurity-utility-1.0.xsd"><wsse:UsernameToken><wsse:Username>admin</wsse:Username>'
        '<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-'
        f'token-profile-1.0#PasswordDigest">{digest}</wsse:Password>'
        f"<wsse:Nonce>{base64.b64encode(nonce).decode()}</wsse:Nonce>"
        f"<wsu:Created>{created}</wsu:Created></wsse:UsernameToken></wsse:Security>"
    )


async def call(
    client: httpx.AsyncClient, path: str, inner: str, *, password: str | None = "test-pass"
) -> httpx.Response:
    header = wsse(password) if password is not None else ""
    return await client.post(
        path, content=soap(inner, header), headers={"Content-Type": "application/soap+xml"}
    )


def text(response: httpx.Response, path: str) -> str:
    return ET.fromstring(response.text).findtext(path, namespaces=NS) or ""  # noqa: S314


async def test_device_information(client: httpx.AsyncClient) -> None:
    r = await call(client, DEVICE, "<tds:GetDeviceInformation/>")
    assert r.status_code == 200
    assert text(r, ".//tds:SerialNumber") == "EMU000000000001"
    assert text(r, ".//tds:Model") == "IPC-HFW2441S-S"


@pytest.mark.parametrize(
    "op",
    ["GetCapabilities", "GetServices", "GetHostname", "GetNetworkInterfaces"],
)
async def test_device_ops_are_wellformed(client: httpx.AsyncClient, op: str) -> None:
    r = await call(client, DEVICE, f"<tds:{op}/>")
    assert r.status_code == 200
    ET.fromstring(r.text)  # noqa: S314


async def test_system_time_needs_no_auth(client: httpx.AsyncClient) -> None:
    r = await call(client, DEVICE, "<tds:GetSystemDateAndTime/>", password=None)
    assert r.status_code == 200
    assert text(r, ".//tt:TZ") == "Europe/Moscow"


async def test_other_ops_need_auth(client: httpx.AsyncClient) -> None:
    r = await call(client, DEVICE, "<tds:GetDeviceInformation/>", password=None)
    assert r.status_code == 401
    assert "WWW-Authenticate" in r.headers
    assert (
        await call(client, DEVICE, "<tds:GetDeviceInformation/>", password="bad")
    ).status_code == 401


async def test_http_digest_also_works(client: httpx.AsyncClient) -> None:
    client.auth = httpx.DigestAuth("admin", "test-pass")
    r = await call(client, DEVICE, "<tds:GetDeviceInformation/>", password=None)
    assert r.status_code == 200


async def test_profiles(client: httpx.AsyncClient) -> None:
    r = await call(client, MEDIA, "<trt:GetProfiles/>")
    root = ET.fromstring(r.text)  # noqa: S314
    tokens = [p.get("token") for p in root.iter(f"{{{NS['trt']}}}Profiles")]
    assert tokens == ["Profile_Main", "Profile_Sub"]
    widths = [w.text for w in root.iter(f"{{{NS['tt']}}}Width") if w.text in ("1920", "640")]
    assert "1920" in widths and "640" in widths


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("Profile_Main", "rtsp://10.20.0.101:554/cam/realmonitor?channel=1&subtype=0"),
        ("Profile_Sub", "rtsp://10.20.0.101:554/cam/realmonitor?channel=1&subtype=1"),
    ],
)
async def test_stream_uri(client: httpx.AsyncClient, token: str, expected: str) -> None:
    body = f"<trt:GetStreamUri><trt:ProfileToken>{token}</trt:ProfileToken></trt:GetStreamUri>"
    assert text(await call(client, MEDIA, body), ".//tt:Uri") == expected


async def test_stream_uri_uses_vpn_ip(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("NETWORK_MODE", "vpn")
    get_settings.cache_clear()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://t"
    ) as c:
        body = (
            "<trt:GetStreamUri><trt:ProfileToken>Profile_Main</trt:ProfileToken></trt:GetStreamUri>"
        )
        assert "192.168.60.101" in text(await call(c, MEDIA, body), ".//tt:Uri")


async def test_snapshot_uri(client: httpx.AsyncClient) -> None:
    body = (
        "<trt:GetSnapshotUri><trt:ProfileToken>Profile_Main</trt:ProfileToken></trt:GetSnapshotUri>"
    )
    assert text(await call(client, MEDIA, body), ".//tt:Uri") == (
        "http://10.20.0.101/cgi-bin/snapshot.cgi?channel=1"
    )


async def test_unknown_profile_is_fault(client: httpx.AsyncClient) -> None:
    body = "<trt:GetStreamUri><trt:ProfileToken>nope</trt:ProfileToken></trt:GetStreamUri>"
    r = await call(client, MEDIA, body)
    assert r.status_code == 400 and "NoProfile" in r.text


@pytest.mark.parametrize("op", ["GetVideoSources", "GetVideoEncoderConfigurations"])
async def test_video_ops(client: httpx.AsyncClient, op: str) -> None:
    assert (await call(client, MEDIA, f"<trt:{op}/>")).status_code == 200


async def test_unknown_op_is_fault(client: httpx.AsyncClient) -> None:
    r = await call(client, DEVICE, "<tds:Reboot/>")
    assert r.status_code == 400 and "ActionNotSupported" in r.text


async def test_xxe_is_rejected(client: httpx.AsyncClient) -> None:
    evil = (
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
        f'<s:Envelope xmlns:s="{NS["s"]}"><s:Body>&e;</s:Body></s:Envelope>'
    )
    r = await client.post(DEVICE, content=evil)
    assert r.status_code == 400 and "root:" not in r.text


async def test_garbage_body_is_fault(client: httpx.AsyncClient) -> None:
    assert (await client.post(DEVICE, content=b"not xml")).status_code == 400
