"""The only module that reads environment variables (D-06)."""

import ipaddress
import re
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_MAC = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


Port = Annotated[int, Field(ge=1, le=65535)]
Fps = Annotated[int, Field(ge=1, le=60)]
Bitrate = Annotated[int, Field(ge=64, le=20000)]  # kbit/s
Dimension = Annotated[int, Field(ge=16, le=7680)]
Codec = Literal["h264", "h265"]


class Settings(BaseSettings):
    """One camera. Identity values (MAC, netmask, gateway) are only reported, never applied."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"

    camera_name: str = Field(min_length=1)
    camera_model: str = "IPC-HFW2441S-S"
    camera_serial: str = Field(min_length=1)
    camera_firmware: str = "2.800.0000000.1"

    camera_ip_local: ipaddress.IPv4Address
    camera_ip_vpn: ipaddress.IPv4Address
    camera_netmask: ipaddress.IPv4Address = ipaddress.IPv4Address("255.255.255.0")
    camera_gateway: ipaddress.IPv4Address
    camera_mac: str
    network_mode: Literal["local", "vpn"] = "local"

    rtsp_port: Port = 554
    http_port: Port = 80
    camera_username: str = Field(min_length=1)
    camera_password: SecretStr = Field(min_length=1)
    rtsp_auth: bool = True
    http_auth: Literal["digest", "basic"] = "digest"

    main_width: Dimension = 1920
    main_height: Dimension = 1080
    main_fps: Fps = 15
    main_bitrate: Bitrate = 2048
    main_codec: Codec = "h264"
    sub_width: Dimension = 640
    sub_height: Dimension = 360
    sub_fps: Fps = 5
    sub_bitrate: Bitrate = 512
    sub_codec: Codec = "h264"

    image_path: Path
    image_mode: Literal["static", "motion_demo"] = "static"

    rtsp_enabled: bool = True
    onvif_enabled: bool = True
    cgi_enabled: bool = True
    camera_online: bool = True
    rtsp_disconnect_interval: int = Field(default=0, ge=0)
    rtsp_disconnect_duration: int = Field(default=0, ge=0)
    camera_timezone: str = "Europe/Moscow"
    status_file: Path | None = None  # set by the container; the supervisor writes it

    @field_validator("camera_mac")
    @classmethod
    def _mac(cls, v: str) -> str:
        if not _MAC.match(v):
            raise ValueError("must look like 02:DA:00:00:00:01")
        return v.upper()

    @field_validator("camera_timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("unknown time zone") from exc
        return v

    @model_validator(mode="after")
    def _cross_checks(self) -> "Settings":
        for stream in ("main", "sub"):
            if getattr(self, f"{stream}_width") % 2 or getattr(self, f"{stream}_height") % 2:
                raise ValueError(f"{stream} width and height must be even")
        if self.rtsp_disconnect_duration and not self.rtsp_disconnect_interval:
            raise ValueError("rtsp_disconnect_duration needs rtsp_disconnect_interval")
        if self.rtsp_disconnect_interval and (
            self.rtsp_disconnect_duration >= self.rtsp_disconnect_interval
        ):
            raise ValueError("rtsp_disconnect_duration must be smaller than the interval")
        # Fail at startup, not at the first snapshot request.
        try:
            head = self.image_path.read_bytes()[:3]
        except OSError as exc:
            raise ValueError("image_path is not readable") from exc
        if head != b"\xff\xd8\xff":
            raise ValueError("image_path is not a JPEG file")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
