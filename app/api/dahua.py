"""Dahua CGI subset. Responses are text/plain key=value, like the real firmware."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import cgi_guard
from app.services import dahua

router = APIRouter(prefix="/cgi-bin", dependencies=[Depends(cgi_guard)], tags=["dahua"])


def _text(body: str, status: int = 200) -> Response:
    return Response(body, status_code=status, media_type="text/plain")


def _bad() -> Response:
    return _text(dahua.ERROR_BODY, 400)


@router.get("/magicBox.cgi")
async def magic_box(request: Request, action: str = "") -> Response:
    if action == "getSystemInfo":
        return _text(dahua.system_info(request.app.state.settings))
    return _bad()


@router.get("/configManager.cgi")
async def config_manager(request: Request, action: str = "", name: str = "") -> Response:
    body = dahua.get_config(request.app.state.settings, name) if action == "getConfig" else None
    return _text(body) if body is not None else _bad()


@router.get("/global.cgi")
async def global_cgi(request: Request, action: str = "") -> Response:
    if action == "getCurrentTime":
        return _text(dahua.current_time(request.app.state.settings))
    return _bad()


@router.get("/snapshot.cgi")
async def snapshot(request: Request, channel: int = 1) -> Response:
    if channel != 1:
        return _bad()
    return Response(request.app.state.snapshot, media_type="image/jpeg")
