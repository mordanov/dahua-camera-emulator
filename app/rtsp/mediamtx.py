"""MediaMTX config. It listens on loopback only; the front proxy owns the public port."""

import json

from app.config import Settings

UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 8554
PATHS = {0: "cam/main", 1: "cam/sub"}


def render_config(_: Settings) -> str:
    """JSON is valid YAML, so no YAML library is needed. Auth is done by the proxy."""
    config = {
        "logLevel": "warn",
        "rtspAddress": f"{UPSTREAM_HOST}:{UPSTREAM_PORT}",
        # UDP would send RTP to the proxy's loopback address, so only TCP works behind it.
        "rtspTransports": ["tcp"],
        "rtmp": False,
        "hls": False,
        "webrtc": False,
        "srt": False,
        "api": False,
        "metrics": False,
        "pprof": False,
        "playback": False,
        "paths": {path: {} for path in PATHS.values()},
    }
    return json.dumps(config, indent=2)
