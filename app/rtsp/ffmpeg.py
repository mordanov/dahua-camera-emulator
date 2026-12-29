"""FFmpeg command: loop one JPEG into an H.264/H.265 RTSP publisher."""

from typing import Literal

from app.config import Settings
from app.rtsp.mediamtx import PATHS, UPSTREAM_HOST, UPSTREAM_PORT

_LIB = {"h264": "libx264", "h265": "libx265"}


def ffmpeg_cmd(s: Settings, stream: Literal["main", "sub"]) -> list[str]:
    w, h, fps, kbps, codec = (
        (s.main_width, s.main_height, s.main_fps, s.main_bitrate, s.main_codec)
        if stream == "main"
        else (s.sub_width, s.sub_height, s.sub_fps, s.sub_bitrate, s.sub_codec)
    )
    path = PATHS[0 if stream == "main" else 1]
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-re", "-loop", "1", "-framerate", str(fps), "-i", str(s.image_path),
        "-vf", f"scale={w}:{h},format=yuv420p",
        "-r", str(fps), "-fps_mode", "cfr",
        "-c:v", _LIB[codec], "-preset", "veryfast", "-tune", "zerolatency",
        "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k",
        "-g", str(fps * 2), "-bf", "0",
    ]  # fmt: skip
    if codec == "h265":
        cmd += ["-x265-params", f"keyint={fps * 2}:bframes=0:log-level=error", "-tag:v", "hvc1"]
    cmd += [
        "-f",
        "rtsp",
        "-rtsp_transport",
        "tcp",
        f"rtsp://{UPSTREAM_HOST}:{UPSTREAM_PORT}/{path}",
    ]
    return cmd
