import asyncio
import json
from pathlib import Path

import pytest

from app.config import Settings
from app.rtsp import mediamtx, proxy
from app.rtsp.ffmpeg import ffmpeg_cmd
from app.services import status

pytestmark = pytest.mark.unit


def test_mediamtx_config_is_loopback_tcp_with_both_paths() -> None:
    conf = json.loads(mediamtx.render_config(Settings(_env_file=None)))
    assert conf["rtspAddress"].startswith("127.0.0.1:")
    assert conf["rtspTransports"] == ["tcp"]
    assert set(conf["paths"]) == {"cam/main", "cam/sub"}


def test_ffmpeg_main_uses_configured_values() -> None:
    cmd = ffmpeg_cmd(Settings(_env_file=None), "main")
    assert "scale=1920:1080,format=yuv420p" in cmd
    assert cmd[cmd.index("-b:v") + 1] == "2048k"
    assert cmd[cmd.index("-g") + 1] == "30"
    assert cmd[cmd.index("-c:v") + 1] == "libx264"
    assert cmd[-1] == "rtsp://127.0.0.1:8554/cam/main"


def test_ffmpeg_motion_demo_moves_a_rectangle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_MODE", "motion_demo")
    cmd = ffmpeg_cmd(Settings(_env_file=None), "sub")
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "scale=640:360" in graph
    assert "overlay=x='mod(t,30)*640/8'" in graph
    assert "color=c=red:s=80x90:r=5" in cmd


def test_ffmpeg_sub_h265(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUB_CODEC", "h265")
    cmd = ffmpeg_cmd(Settings(_env_file=None), "sub")
    assert "scale=640:360,format=yuv420p" in cmd
    assert cmd[cmd.index("-c:v") + 1] == "libx265"
    assert cmd[-1].endswith("/cam/sub")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            b"DESCRIBE rtsp://h:554/cam/realmonitor?channel=1&subtype=0 RTSP/1.0",
            b"DESCRIBE rtsp://h:554/cam/main RTSP/1.0",
        ),
        (
            b"SETUP rtsp://h/cam/realmonitor?channel=1&subtype=1/trackID=0 RTSP/1.0",
            b"SETUP rtsp://h/cam/sub/trackID=0 RTSP/1.0",
        ),
        (
            b"SETUP rtsp://h/cam/main/trackID=0 RTSP/1.0",
            b"SETUP rtsp://h/cam/main/trackID=0 RTSP/1.0",
        ),
        (b"OPTIONS * RTSP/1.0", b"OPTIONS * RTSP/1.0"),
        (b"DESCRIBE rtsp://h/cam/realmonitor?channel=1&subtype=2 RTSP/1.0", None),
        (b"DESCRIBE rtsp://h/cam/realmonitor?channel=2&subtype=0 RTSP/1.0", None),
        (b"DESCRIBE rtsp://h/other RTSP/1.0", None),
        (b"garbage", None),
    ],
)
def test_rewrite_request_line(line: bytes, expected: bytes | None) -> None:
    assert proxy.rewrite_request_line(line) == expected


def test_status_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    assert not status.all_running(path, rtsp_enabled=True)  # missing file
    status.write(path, dict.fromkeys(status.REQUIRED, True))
    assert status.all_running(path, rtsp_enabled=True)
    status.write(path, {**dict.fromkeys(status.REQUIRED, True), "ffmpeg-sub": False})
    assert not status.all_running(path, rtsp_enabled=True)
    assert status.all_running(path, rtsp_enabled=False)
    assert status.all_running(None, rtsp_enabled=True)


# ---- proxy behaviour against a fake upstream ----------------------------------------------


async def _fake_upstream() -> tuple[asyncio.Server, list[bytes]]:
    seen: list[bytes] = []

    async def handle(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        while True:
            try:
                req = await r.readuntil(b"\r\n\r\n")
            except asyncio.IncompleteReadError:
                break
            seen.append(req.split(b"\r\n")[0])
            w.write(b"RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n")
            await w.drain()
        w.close()

    return await asyncio.start_server(handle, "127.0.0.1", 0), seen


async def _roundtrip(request: bytes, s: Settings) -> tuple[bytes, list[bytes]]:
    up, seen = await _fake_upstream()
    p = proxy.RtspProxy(s, ("127.0.0.1", up.sockets[0].getsockname()[1]))
    port = await p.start("127.0.0.1", 0)
    try:
        r, w = await asyncio.open_connection("127.0.0.1", port)
        w.write(request)
        reply = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 3)
        w.close()
        return reply, seen
    finally:
        await p.close()
        up.close()


URL = "rtsp://h:554/cam/realmonitor?channel=1&subtype=1"


async def test_proxy_rejects_unauthenticated_request() -> None:
    reply, seen = await _roundtrip(
        f"DESCRIBE {URL} RTSP/1.0\r\nCSeq: 2\r\n\r\n".encode(), Settings(_env_file=None)
    )
    assert reply.startswith(b"RTSP/1.0 401")
    assert b"WWW-Authenticate: Digest" in reply and b"CSeq: 2" in reply
    assert seen == []  # nothing reached MediaMTX


async def test_proxy_rejects_wrong_password() -> None:
    from tests.unit.test_auth import digest_header

    s = Settings(_env_file=None)
    bad = digest_header(s, URL, password="nope")
    reply, seen = await _roundtrip(
        f"DESCRIBE {URL} RTSP/1.0\r\nCSeq: 2\r\nAuthorization: {bad}\r\n\r\n".encode(), s
    )
    assert reply.startswith(b"RTSP/1.0 401") and seen == []


async def test_proxy_forwards_authenticated_request_with_rewritten_path() -> None:
    from tests.unit.test_auth import digest_header

    s = Settings(_env_file=None)
    auth_header = digest_header(s, URL, method="DESCRIBE")
    reply, seen = await _roundtrip(
        f"DESCRIBE {URL} RTSP/1.0\r\nCSeq: 2\r\nAuthorization: {auth_header}\r\n\r\n".encode(), s
    )
    assert reply.startswith(b"RTSP/1.0 200")
    assert seen == [b"DESCRIBE rtsp://h:554/cam/sub RTSP/1.0"]


async def test_proxy_without_rtsp_auth_forwards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RTSP_AUTH", "false")
    reply, seen = await _roundtrip(
        f"DESCRIBE {URL} RTSP/1.0\r\nCSeq: 1\r\n\r\n".encode(), Settings(_env_file=None)
    )
    assert reply.startswith(b"RTSP/1.0 200") and len(seen) == 1


async def test_proxy_unknown_path_is_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RTSP_AUTH", "false")
    reply, seen = await _roundtrip(
        b"DESCRIBE rtsp://h/other RTSP/1.0\r\nCSeq: 1\r\n\r\n", Settings(_env_file=None)
    )
    assert reply.startswith(b"RTSP/1.0 404") and seen == []
