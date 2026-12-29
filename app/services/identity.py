"""Addresses and URLs the camera advertises. Pure functions of the settings."""

from urllib.parse import quote

from app.config import Settings

RTSP_PATH = "/cam/realmonitor?channel=1&subtype={subtype}"


def advertised_ip(s: Settings) -> str:
    return str(s.camera_ip_vpn if s.network_mode == "vpn" else s.camera_ip_local)


def http_base(s: Settings) -> str:
    port = "" if s.http_port == 80 else f":{s.http_port}"
    return f"http://{advertised_ip(s)}{port}"


def rtsp_url(s: Settings, subtype: int, *, with_auth: bool = False) -> str:
    if subtype not in (0, 1):
        raise ValueError("subtype must be 0 (main) or 1 (sub)")
    auth = ""
    if with_auth:
        user = quote(s.camera_username, safe="")
        password = quote(s.camera_password.get_secret_value(), safe="")
        auth = f"{user}:{password}@"
    return f"rtsp://{auth}{advertised_ip(s)}:{s.rtsp_port}{RTSP_PATH.format(subtype=subtype)}"


def snapshot_url(s: Settings) -> str:
    return f"{http_base(s)}/cgi-bin/snapshot.cgi?channel=1"
