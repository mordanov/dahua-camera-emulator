from fastapi import Depends, HTTPException, Request

from app.config import Settings, get_settings
from app.services import auth


def require_auth(request: Request, s: Settings = Depends(get_settings)) -> None:
    uri = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if not auth.check_authorization(request.headers.get("authorization"), request.method, uri, s):
        raise HTTPException(401, "UNAUTHORIZED", headers={"WWW-Authenticate": auth.challenge(s)})
