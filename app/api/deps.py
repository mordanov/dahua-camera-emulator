from fastapi import Depends, HTTPException, Request

from app.config import Settings, get_settings
from app.services import auth


def require_auth(request: Request, s: Settings = Depends(get_settings)) -> None:
    uri = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if not auth.check_authorization(request.headers.get("authorization"), request.method, uri, s):
        raise HTTPException(401, "UNAUTHORIZED", headers={"WWW-Authenticate": auth.challenge(s)})


def _guard(enabled: bool, s: Settings) -> None:
    if not enabled:
        raise HTTPException(404, "NOT_FOUND")
    if not s.camera_online:
        raise HTTPException(503, "CAMERA_OFFLINE")


def cgi_guard(_: None = Depends(require_auth), s: Settings = Depends(get_settings)) -> None:
    _guard(s.cgi_enabled, s)


def onvif_guard(s: Settings = Depends(get_settings)) -> None:
    _guard(s.onvif_enabled, s)
