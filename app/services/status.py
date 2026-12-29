"""Child-process status shared by the supervisor (writer) and the health endpoint (reader)."""

import json
from pathlib import Path

REQUIRED = ("mediamtx", "ffmpeg-main", "ffmpeg-sub", "rtsp-proxy")


def write(path: Path, running: dict[str, bool]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(running))
    tmp.replace(path)  # atomic: readers never see a partial file


def all_running(path: Path | None, *, rtsp_enabled: bool) -> bool:
    if path is None or not rtsp_enabled:
        return True  # no supervisor (tests, bare uvicorn) or RTSP switched off
    try:
        running = json.loads(path.read_text())
    except (OSError, ValueError):
        return False
    return all(running.get(name) for name in REQUIRED)
