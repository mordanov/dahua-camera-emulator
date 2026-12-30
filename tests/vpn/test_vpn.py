"""VPN-lab tests. They need the lab running on a LOCAL Docker host:

    lab/vpn/up.sh up && VPN_LAB=1 uv run pytest -m vpn

Skipped (never "passed") unless VPN_LAB=1 and the lab is up. Each test restores the lab state.
"""

import os
import re
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.vpn
LAB = Path(__file__).resolve().parents[2] / "lab/vpn"
CAM = "192.168.60.101"


def compose(*args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    cmd = ["docker", "compose", "-f", str(LAB / "compose.yaml"), "--env-file", str(LAB / ".env")]
    return subprocess.run(
        [*cmd, *args], capture_output=True, text=True, timeout=timeout, check=False
    )


def sim(*args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return compose("exec", "-T", "frigate-sim", *args, timeout=timeout)


def impair(*args: str) -> None:
    out = subprocess.run(
        [str(LAB / "impair.sh"), *args], capture_output=True, text=True, check=False
    )
    assert out.returncode == 0, out.stderr


def password() -> str:
    text = (LAB.parents[1] / "compose/env/camera-01.env").read_text()
    return re.search(r"^CAMERA_PASSWORD=(.+)$", text, re.M).group(1)  # type: ignore[union-attr]


def ping_ok(count: int = 2, wait: int = 2) -> bool:
    return sim("ping", "-c", str(count), "-W", str(wait), CAM).returncode == 0


def probe(pw: str | None = None, subtype: int = 0) -> subprocess.CompletedProcess[str]:
    url = f"rtsp://admin:{pw or password()}@{CAM}:554/cam/realmonitor?channel=1&subtype={subtype}"
    return sim(
        "ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-timeout", "8000000", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "csv=p=0", url,
    )  # fmt: skip


@pytest.fixture(scope="module", autouse=True)
def _lab_is_up() -> None:
    if os.environ.get("VPN_LAB") != "1":
        pytest.skip("set VPN_LAB=1 and start lab/vpn/up.sh to run VPN tests")
    if sim("true").returncode != 0:
        pytest.skip("VPN lab is not running")
    deadline = time.time() + 60
    while time.time() < deadline and not ping_ok(1, 1):
        time.sleep(2)


@pytest.fixture(autouse=True)
def _clean_impairment() -> Iterator[None]:
    yield
    impair("clear")


def test_ike_sa_and_child_sa_are_up() -> None:
    sas = compose("exec", "-T", "gw", "swanctl", "--list-sas").stdout
    assert "ESTABLISHED" in sas and "INSTALLED, TUNNEL" in sas
    assert "192.168.60.0/24" in sas and "10.20.0.0/24" in sas


def test_cameras_are_not_on_the_frigate_network() -> None:
    nets = subprocess.run(
        ["docker", "inspect", "-f", "{{json .NetworkSettings.Networks}}", "dahua-vpn-lab-camera-01-1"],
        capture_output=True, text=True, check=False,
    ).stdout  # fmt: skip
    assert "frigate" not in nets and "10.20.0." not in nets


def test_streams_are_reachable_through_the_tunnel_and_use_esp() -> None:
    before = compose("exec", "-T", "gw", "swanctl", "--list-sas").stdout
    main, sub = probe(subtype=0), probe(subtype=1)
    assert main.stdout.strip().endswith("1920,1080"), main.stderr
    assert sub.stdout.strip().endswith("640,360"), sub.stderr
    after = compose("exec", "-T", "gw", "swanctl", "--list-sas").stdout

    def out_bytes(text: str) -> int:
        return int(re.search(r"out\s+\w+,\s+(\d+) bytes", text).group(1))  # type: ignore[union-attr]

    assert out_bytes(after) > out_bytes(before)


def test_wrong_password_fails_through_the_tunnel() -> None:
    assert "401" in probe(pw="wrong").stderr


def test_onvif_advertises_the_vpn_address() -> None:
    body = (
        '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:tds="http://www.onvif.org/ver10/device/wsdl"><s:Body><tds:GetSystemDateAndTime/>'
        "</s:Body></s:Envelope>"
    )
    out = sim("wget", "-qO-", "--post-data", body, f"http://{CAM}/onvif/device_service")
    assert out.returncode == 0 and "Europe/Moscow" in out.stdout


def test_latency_is_added_and_removed() -> None:
    impair("delay", "100", "10")
    rtt = sim("ping", "-c", "3", "-W", "3", CAM).stdout
    avg = float(re.search(r"= [\d.]+/([\d.]+)/", rtt).group(1))  # type: ignore[union-attr]
    assert avg > 150  # 100 ms each way on the WAN link
    impair("clear")
    rtt = sim("ping", "-c", "3", "-W", "3", CAM).stdout
    assert float(re.search(r"= [\d.]+/([\d.]+)/", rtt).group(1)) < 50  # type: ignore[union-attr]


def test_packet_loss_is_visible() -> None:
    impair("loss", "50")
    out = sim("ping", "-c", "30", "-i", "0.2", "-W", "1", CAM, timeout=90).stdout
    loss = int(re.search(r"(\d+)% packet loss", out).group(1))  # type: ignore[union-attr]
    assert 10 <= loss <= 95  # two lossy hops at 50% each: statistical, wide bounds on purpose


def test_gateway_disconnect_and_recovery() -> None:
    assert ping_ok()
    impair("down")
    time.sleep(2)
    assert not ping_ok(1, 2)  # no path except the tunnel
    impair("up")
    deadline = time.time() + 90
    recovered = False
    while time.time() < deadline and not recovered:
        recovered = ping_ok(1, 2)
        time.sleep(2)
    assert recovered, "tunnel did not recover within 90 s"
    # Ping is back, but a new RTSP session may need a few tries while the SA settles.
    for _ in range(6):
        result = probe()
        if result.stdout.strip().endswith("1920,1080"):
            return
        time.sleep(3)
    sas = compose("exec", "-T", "gw", "swanctl", "--list-sas").stdout
    pytest.fail(f"no stream after recovery. last stderr: {result.stderr!r}\nSAs:\n{sas}")
