"""Local-mode stack tests. They need Docker and the running compose stack:

    scripts/init-env.sh && docker compose -f compose/local.yaml up -d --build
    uv run pytest -m stack

They are skipped (never "passed") when the stack is not running.
"""

import json
import re
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.stack
ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "compose/local.yaml")]
PROBE_IMAGE = "bluenviron/mediamtx:1.23.0-ffmpeg"  # has ffprobe; used as a client on the network
CAMERAS = {i: f"10.20.0.10{i}" for i in (1, 2, 3, 4)}


def run(cmd: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def password(i: int) -> str:
    text = (ROOT / f"compose/env/camera-0{i}.env").read_text()
    return re.search(r"^CAMERA_PASSWORD=(.+)$", text, re.M).group(1)  # type: ignore[union-attr]


@pytest.fixture(scope="session", autouse=True)
def _stack_is_running() -> None:
    out = run([*COMPOSE, "ps", "--format", "json"])
    rows = [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
    if out.returncode != 0 or len(rows) != 4:
        pytest.skip("local stack is not running")
    states = {r["Service"]: r["Health"] for r in rows}
    assert all(h == "healthy" for h in states.values()), states


def ffprobe(i: int, subtype: int, pw: str | None = None) -> subprocess.CompletedProcess[str]:
    pw = password(i) if pw is None else pw
    auth = f"admin:{pw}@" if pw else ""
    url = f"rtsp://{auth}{CAMERAS[i]}:554/cam/realmonitor?channel=1&subtype={subtype}"
    return run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "cctv-emulator",
            "--entrypoint",
            "ffprobe",
            PROBE_IMAGE,
            "-v",
            "error",
            "-rtsp_transport",
            "tcp",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height,avg_frame_rate",
            "-of",
            "csv=p=0",
            url,
        ]
    )


def http(i: int, path: str, pw: str | None = None) -> tuple[int, bytes]:
    """GET through camera-01's python, so the request really crosses the Docker network."""
    code = (
        "import sys,urllib.request as u,urllib.error as e\n"
        "url,pw=sys.argv[1],sys.argv[2]\n"
        "m=u.HTTPPasswordMgrWithDefaultRealm();m.add_password(None,url,'admin',pw)\n"
        "o=u.build_opener(u.HTTPDigestAuthHandler(m))\n"
        "try:\n r=o.open(url,timeout=5);sys.stdout.buffer.write(bytes([0])+str(r.status).encode()+b'\\n'+r.read())\n"
        "except e.HTTPError as x:\n sys.stdout.buffer.write(bytes([0])+str(x.code).encode()+b'\\n')\n"
    )
    pw = password(i) if pw is None else pw
    out = subprocess.run(
        [
            "docker",
            "exec",
            "dahua-emulator-camera-01-1",
            "python",
            "-c",
            code,
            f"http://{CAMERAS[i]}{path}",
            pw,
        ],
        capture_output=True,
        timeout=30,
        check=False,
    )
    status, _, body = out.stdout.lstrip(b"\x00").partition(b"\n")
    return int(status), body


@pytest.mark.parametrize("i", CAMERAS)
def test_rtsp_main_and_sub(i: int) -> None:
    main, sub = ffprobe(i, 0), ffprobe(i, 1)
    assert main.stdout.strip().endswith("h264,1920,1080,15/1"), main.stderr
    assert sub.stdout.strip().endswith("h264,640,360,5/1"), sub.stderr


@pytest.mark.parametrize("i", CAMERAS)
def test_rtsp_auth_failure(i: int) -> None:
    assert "401" in ffprobe(i, 0, pw="wrong").stderr
    assert "401" in ffprobe(i, 1, pw="").stderr


@pytest.mark.parametrize("i", CAMERAS)
def test_http_endpoints(i: int) -> None:
    status, body = http(i, "/cgi-bin/magicBox.cgi?action=getSystemInfo")
    assert status == 200 and f"serialNumber=EMU00000000000{i}".encode() in body
    assert http(i, "/cgi-bin/magicBox.cgi?action=getSystemInfo", pw="wrong")[0] == 401
    status, jpeg = http(i, "/cgi-bin/snapshot.cgi?channel=1")
    assert status == 200
    assert jpeg == (ROOT / f"images/camera-0{i}.jpg").read_bytes()


def test_instances_have_unique_identity() -> None:
    serials, macs = set(), set()
    for i in CAMERAS:
        body = http(i, "/cgi-bin/configManager.cgi?action=getConfig&name=Network")[1].decode()
        macs.add(re.search(r"PhysicalAddress=(\S+)", body).group(1))  # type: ignore[union-attr]
        assert f"IPAddress={CAMERAS[i]}" in body
        serials.add(http(i, "/cgi-bin/magicBox.cgi?action=getSystemInfo")[1].decode())
    assert len(macs) == len(serials) == 4


@pytest.mark.parametrize("victim", ["ffmpeg", "mediamtx"])
def test_stream_recovers_after_child_is_killed(victim: str) -> None:
    kill = (
        "import os,signal\n"
        "for p in os.listdir('/proc'):\n"
        " if p.isdigit():\n"
        "  try: c=open(f'/proc/{p}/cmdline','rb').read().split(b'\\0')[0]\n"
        "  except OSError: continue\n"
        f"  if c.endswith(b'{victim}'): os.kill(int(p), signal.SIGKILL)\n"
    )
    assert (
        run(["docker", "exec", "dahua-emulator-camera-02-1", "python", "-c", kill]).returncode == 0
    )
    deadline = time.time() + 30
    ok = False
    while time.time() < deadline and not ok:
        time.sleep(2)
        ok = ffprobe(2, 0).stdout.strip().endswith("h264,1920,1080,15/1")
    assert ok, f"stream did not come back after killing {victim}"
