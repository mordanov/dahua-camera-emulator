import re

import pytest

from app.config import Settings
from app.services import dahua

pytestmark = pytest.mark.unit


def kv(text: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in text.strip().splitlines())


def test_system_info() -> None:
    d = kv(dahua.system_info(Settings(_env_file=None)))
    assert d["serialNumber"] == "EMU000000000001"
    assert d["deviceType"] == "IPC-HFW2441S-S"


def test_network_config_reflects_env() -> None:
    d = kv(dahua.get_config(Settings(_env_file=None), "Network") or "")
    assert d["table.Network.eth0.IPAddress"] == "10.20.0.101"
    assert d["table.Network.eth0.PhysicalAddress"] == "02:da:00:00:00:01"
    assert d["table.Network.eth0.DefaultGateway"] == "192.168.60.1"
    assert d["table.Network.Hostname"] == "Camera-01"


def test_encode_config_has_main_and_sub() -> None:
    d = kv(dahua.get_config(Settings(_env_file=None), "Encode") or "")
    assert d["table.Encode[0].MainFormat[0].Video.Width"] == "1920"
    assert d["table.Encode[0].MainFormat[0].Video.FPS"] == "15"
    assert d["table.Encode[0].MainFormat[0].Video.Compression"] == "H.264"
    assert d["table.Encode[0].ExtraFormat[0].Video.Height"] == "360"
    assert d["table.Encode[0].ExtraFormat[0].Video.BitRate"] == "512"


def test_unknown_config_name_is_none() -> None:
    assert dahua.get_config(Settings(_env_file=None), "Ptz") is None


def test_current_time_format_and_zone() -> None:
    out = dahua.current_time(Settings(_env_file=None))
    assert re.fullmatch(r"result=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\r?\n?", out)
