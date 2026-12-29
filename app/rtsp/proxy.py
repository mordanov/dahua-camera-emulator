"""RTSP front proxy.

MediaMTX routes by path and ignores the query string, so `?subtype=0` and `?subtype=1` would hit
the same stream. This proxy accepts the Dahua URLs, checks credentials (same rules as HTTP), maps
them to internal paths and forwards the bytes. After PLAY it only copies bytes (TCP interleaved).
"""

import asyncio
import contextlib
import re

from app.config import Settings
from app.logging import get_logger
from app.rtsp.mediamtx import PATHS, UPSTREAM_HOST, UPSTREAM_PORT
from app.services import auth

log = get_logger(__name__)

_DAHUA = re.compile(
    rb"^(?P<scheme>rtsp://[^/\s]+)/cam/realmonitor\?channel=1&subtype=(?P<st>[01])(?P<rest>\S*)$"
)
_INTERNAL = re.compile(rb"^rtsp://[^/\s]+/cam/(main|sub)(/\S*)?$")
_MAX_HEAD = 16384


def map_url(url: bytes) -> bytes | None:
    """Dahua URL -> internal URL. Internal URLs pass unchanged. Anything else -> None (404)."""
    m = _DAHUA.match(url)
    if m:
        path = PATHS[int(m["st"])].encode()
        return m["scheme"] + b"/" + path + m["rest"]
    return url if _INTERNAL.match(url) else None


def rewrite_request_line(line: bytes) -> bytes | None:
    parts = line.split(b" ")
    if len(parts) != 3:
        return None
    if parts[1] == b"*":  # OPTIONS *
        return line
    mapped = map_url(parts[1])
    return None if mapped is None else b" ".join([parts[0], mapped, parts[2]])


def _reply(code: int, reason: str, cseq: str, extra: str = "") -> bytes:
    return f"RTSP/1.0 {code} {reason}\r\nCSeq: {cseq}\r\n{extra}\r\n".encode()


class RtspProxy:
    def __init__(self, s: Settings, upstream: tuple[str, int] = (UPSTREAM_HOST, UPSTREAM_PORT)):
        self._s = s
        self._upstream = upstream
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._blackout = False

    async def start(self, host: str = "0.0.0.0", port: int | None = None) -> int:  # noqa: S104
        self._server = await asyncio.start_server(
            self._handle, host, self._s.rtsp_port if port is None else port
        )
        return int(self._server.sockets[0].getsockname()[1])

    async def close(self) -> None:
        if self._server:
            self._server.close()
        self._drop_all()

    async def blackout(self, seconds: float) -> None:
        """Simulate a camera that drops off the network: drop sessions, refuse new ones."""
        self._blackout = True
        self._drop_all()
        await asyncio.sleep(seconds)
        self._blackout = False

    def _drop_all(self) -> None:
        for w in list(self._writers):
            w.close()
        self._writers.clear()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._blackout:
            writer.close()
            return
        self._writers.add(writer)
        up_writer: asyncio.StreamWriter | None = None
        try:
            up_reader, up_writer = await asyncio.open_connection(*self._upstream)
            self._writers.add(up_writer)
            back = asyncio.create_task(self._copy(up_reader, writer))
            try:
                await self._requests(reader, writer, up_writer)
            finally:
                back.cancel()
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass  # client left, upstream down, or oversized header: just close
        finally:
            for w in (writer, up_writer):
                if w is not None:
                    self._writers.discard(w)
                    with contextlib.suppress(Exception):
                        w.close()

    @staticmethod
    async def _copy(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
        with contextlib.suppress(OSError):
            while data := await src.read(65536):
                dst.write(data)
                await dst.drain()
        dst.close()

    async def _requests(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, up: asyncio.StreamWriter
    ) -> None:
        authed = not self._s.rtsp_auth
        while True:
            first = await reader.readexactly(1)
            if first == b"$":  # interleaved RTP/RTCP from the client: pass through
                head = await reader.readexactly(3)
                up.write(first + head + await reader.readexactly(int.from_bytes(head[1:], "big")))
                await up.drain()
                continue
            raw = first + await reader.readuntil(b"\r\n\r\n")
            if len(raw) > _MAX_HEAD:
                return
            lines = raw[:-4].split(b"\r\n")
            headers = {
                k.strip().lower(): v.strip() for k, _, v in (ln.partition(b":") for ln in lines[1:])
            }
            cseq = headers.get(b"cseq", b"0").decode("ascii", "replace")
            method, _, rest = lines[0].partition(b" ")
            url = rest.split(b" ")[0].decode("ascii", "replace")
            body = b""
            if b"content-length" in headers and headers[b"content-length"].isdigit():
                body = await reader.readexactly(int(headers[b"content-length"]))

            if not authed and method != b"OPTIONS":
                header = headers.get(b"authorization", b"").decode("latin-1") or None
                if auth.check_authorization(header, method.decode(), url, self._s):
                    authed = True  # one good request authenticates the connection
                else:
                    wa = f"WWW-Authenticate: {auth.challenge(self._s)}\r\n"
                    writer.write(_reply(401, "Unauthorized", cseq, wa))
                    await writer.drain()
                    continue
            new_line = rewrite_request_line(lines[0])
            if new_line is None:
                writer.write(_reply(404, "Not Found", cseq))
                await writer.drain()
                continue
            up.write(b"\r\n".join([new_line, *lines[1:]]) + b"\r\n\r\n" + body)
            await up.drain()
