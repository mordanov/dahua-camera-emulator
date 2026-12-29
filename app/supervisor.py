"""Container entrypoint: run MediaMTX, two FFmpeg encoders, the RTSP proxy and uvicorn.

A crashed child is restarted with backoff. If uvicorn dies the container exits, so Docker
restarts it. Run with: python -m app.supervisor
"""

import asyncio
import contextlib
import signal
import sys
import tempfile
from pathlib import Path

from app.config import Settings, get_settings
from app.logging import configure_logging, get_logger
from app.rtsp.ffmpeg import ffmpeg_cmd
from app.rtsp.mediamtx import UPSTREAM_HOST, UPSTREAM_PORT, render_config
from app.rtsp.proxy import RtspProxy
from app.services import status

log = get_logger(__name__)
BACKOFF = (1, 2, 4, 8, 10)
STABLE_AFTER = 20  # seconds of uptime that reset the backoff


class Supervisor:
    def __init__(self, s: Settings) -> None:
        self.s = s
        self.running: dict[str, bool] = {}
        self._tasks: list[asyncio.Task[None]] = []
        self._status_path = s.status_file

    def _publish(self, name: str, up: bool) -> None:
        self.running[name] = up
        if self._status_path:
            status.write(self._status_path, self.running)

    async def _run_child(self, name: str, argv: list[str], *, fatal: bool = False) -> None:
        attempt = 0
        while True:
            loop = asyncio.get_running_loop()
            started = loop.time()
            try:
                proc = await asyncio.create_subprocess_exec(*argv)
            except OSError:
                log.error("cannot start child", extra={"child": name})
                proc = None
            if proc:
                self._publish(name, True)
                code = await proc.wait()
                self._publish(name, False)
                log.warning("child exited", extra={"child": name, "code": code})
            if fatal:
                raise SystemExit(1)
            attempt = 0 if loop.time() - started > STABLE_AFTER else attempt + 1
            await asyncio.sleep(BACKOFF[min(attempt, len(BACKOFF)) - 1])

    async def _wait_for_mediamtx(self) -> None:
        for _ in range(100):
            try:
                _, w = await asyncio.open_connection(UPSTREAM_HOST, UPSTREAM_PORT)
                w.close()
                return
            except OSError:
                await asyncio.sleep(0.1)
        log.error("mediamtx did not open its port")

    async def _proxy(self) -> None:
        proxy = RtspProxy(self.s)
        await proxy.start()
        self._publish("rtsp-proxy", True)
        interval, duration = self.s.rtsp_disconnect_interval, self.s.rtsp_disconnect_duration
        try:
            while True:
                await asyncio.sleep(interval or 3600)
                if interval and duration:
                    log.warning("simulated RTSP disconnect", extra={"seconds": duration})
                    self._publish("rtsp-proxy", False)
                    await proxy.blackout(duration)
                    self._publish("rtsp-proxy", True)
        finally:
            await proxy.close()

    async def run(self) -> None:
        s = self.s
        tasks: list[asyncio.Task[None]] = []
        if s.rtsp_enabled:
            conf = Path(tempfile.gettempdir()) / "mediamtx.yml"
            conf.write_text(render_config(s))
            tasks.append(asyncio.create_task(self._run_child("mediamtx", ["mediamtx", str(conf)])))
            await self._wait_for_mediamtx()
            for stream in ("main", "sub"):
                argv = ffmpeg_cmd(s, stream)
                tasks.append(asyncio.create_task(self._run_child(f"ffmpeg-{stream}", argv)))
            tasks.append(asyncio.create_task(self._proxy()))
        host = "0.0.0.0"  # noqa: S104 - the container network is the boundary
        api = [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory"]
        api += ["--host", host, "--port", str(s.http_port), "--no-access-log"]
        tasks.append(asyncio.create_task(self._run_child("api", api, fatal=True)))
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in tasks:
            t.cancel()
        for t in done:
            t.result()  # re-raise SystemExit from the api


def main() -> None:
    s = get_settings()
    configure_logging(s.log_level)
    loop = asyncio.new_event_loop()
    main_task = loop.create_task(Supervisor(s).run())
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, main_task.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        loop.run_until_complete(main_task)


if __name__ == "__main__":
    main()
