"""Dahua CGI text bodies. Unsupported commands are a 400 (see docs/configuration.md)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from app.services.identity import advertised_ip

ERROR_BODY = "Error\r\nBad Request!\r\n"
_COMPRESSION = {"h264": "H.264", "h265": "H.265"}


def _lines(pairs: list[tuple[str, str | int]]) -> str:
    return "".join(f"{k}={v}\r\n" for k, v in pairs)


def system_info(s: Settings) -> str:
    return _lines(
        [
            ("serialNumber", s.camera_serial),
            ("deviceType", s.camera_model),
            ("updateSerial", s.camera_model),
            ("hardwareVersion", "1.00"),
            ("processor", "SSC335"),
            ("firmwareVersion", s.camera_firmware),
        ]
    )


def _network(s: Settings) -> str:
    p = "table.Network"
    return _lines(
        [
            (f"{p}.DefaultInterface", "eth0"),
            (f"{p}.Domain", ""),
            (f"{p}.Hostname", s.camera_name),
            (f"{p}.eth0.DefaultGateway", str(s.camera_gateway)),
            (f"{p}.eth0.DhcpEnable", "false"),
            (f"{p}.eth0.IPAddress", advertised_ip(s)),
            (f"{p}.eth0.PhysicalAddress", s.camera_mac.lower()),
            (f"{p}.eth0.SubnetMask", str(s.camera_netmask)),
        ]
    )


def _video(
    prefix: str, w: int, h: int, fps: int, kbps: int, codec: str
) -> list[tuple[str, str | int]]:
    v = f"{prefix}.Video"
    return [
        (f"{v}.BitRate", kbps),
        (f"{v}.BitRateControl", "CBR"),
        (f"{v}.Compression", _COMPRESSION[codec]),
        (f"{v}.FPS", fps),
        (f"{v}.GOP", fps * 2),
        (f"{v}.Height", h),
        (f"{v}.Width", w),
        (f"{prefix}.VideoEnable", "true"),
    ]


def _encode(s: Settings) -> str:
    base = "table.Encode[0]"
    return _lines(
        _video(
            f"{base}.MainFormat[0]",
            s.main_width,
            s.main_height,
            s.main_fps,
            s.main_bitrate,
            s.main_codec,
        )
        + _video(
            f"{base}.ExtraFormat[0]",
            s.sub_width,
            s.sub_height,
            s.sub_fps,
            s.sub_bitrate,
            s.sub_codec,
        )
    )


def get_config(s: Settings, name: str) -> str | None:
    return {"Network": _network, "Encode": _encode}.get(name, lambda _: None)(s)


def current_time(s: Settings) -> str:
    now = datetime.now(ZoneInfo(s.camera_timezone))
    return f"result={now:%Y-%m-%d %H:%M:%S}\r\n"
