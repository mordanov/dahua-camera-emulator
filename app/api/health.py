"""Liveness has no dependencies. Readiness: camera online and every child process running."""

import asyncio

from fastapi import APIRouter, Response, status

from app.config import get_settings
from app.services import status as child_status

router = APIRouter(tags=["health"])


async def dependencies_ok() -> bool:
    s = get_settings()
    running = await asyncio.to_thread(
        child_status.all_running, s.status_file, rtsp_enabled=s.rtsp_enabled
    )
    return s.camera_online and running


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(response: Response) -> dict[str, str]:
    if not await dependencies_ok():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    return {"status": "ok"}


@router.get("/health")
async def health(response: Response) -> dict[str, str]:
    """Alias of /health/ready for the infra manifest health_path."""
    return await ready(response)
