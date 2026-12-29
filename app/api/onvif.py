"""ONVIF SOAP endpoints. Auth: HTTP Digest/Basic or WS-UsernameToken; clock read is open."""

from xml.etree.ElementTree import Element

from defusedxml import ElementTree
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.deps import onvif_guard
from app.config import Settings
from app.services import auth, onvif

router = APIRouter(prefix="/onvif", dependencies=[Depends(onvif_guard)], tags=["onvif"])
_SOAP = "application/soap+xml; charset=utf-8"


def _parse(raw: bytes) -> tuple[Element, str, str]:
    try:
        root = ElementTree.fromstring(raw)
    except (ElementTree.ParseError, ValueError) as exc:  # defusedxml errors subclass ValueError
        raise onvif.SoapError("ter:InvalidArgVal", "Malformed or forbidden XML") from exc
    body = root.find("s:Body", onvif.NS)
    if body is None or len(body) == 0:
        raise onvif.SoapError("ter:InvalidArgVal", "Empty SOAP body")
    first = body[0]
    token = first.findtext("trt:ProfileToken", default="", namespaces=onvif.NS)
    if not token:  # clients may omit the prefix mapping we use; match on local name
        token = next((e.text or "" for e in first.iter() if e.tag.endswith("}ProfileToken")), "")
    return root, first.tag.rpartition("}")[2], token


def _authorized(request: Request, root: Element, s: Settings) -> bool:
    uri = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    header = request.headers.get("authorization")
    return auth.check_authorization(header, request.method, uri, s) or auth.check_wsse(root, s)


async def _serve(request: Request, ops: dict[str, onvif.Handler]) -> Response:
    s: Settings = request.app.state.settings
    try:
        root, op, token = _parse(await request.body())
        if op not in onvif.OPEN_OPS and not _authorized(request, root, s):
            raise HTTPException(
                401, "UNAUTHORIZED", headers={"WWW-Authenticate": auth.challenge(s)}
            )
        return Response(onvif.dispatch(ops, op, s, token), media_type=_SOAP)
    except onvif.SoapError as f:
        return Response(onvif.fault(f.subcode, f.reason), status_code=400, media_type=_SOAP)


@router.post("/device_service")
async def device_service(request: Request) -> Response:
    return await _serve(request, onvif.DEVICE_OPS)


@router.post("/media_service")
async def media_service(request: Request) -> Response:
    return await _serve(request, onvif.MEDIA_OPS)
