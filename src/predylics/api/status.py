from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.api.dependencies import get_session
from predylics.db.health import database_ready

router = APIRouter(tags=["operations"])


class Status(BaseModel):
    status: Literal["ok", "ready"]


@router.get("/health")
async def health() -> Status:
    return Status(status="ok")


@router.get("/ready", responses={503: {"description": "Database unavailable"}})
async def ready(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> Status:
    if not await database_ready(session, request.app.state.settings.readiness_timeout):
        raise HTTPException(status_code=503, detail="Database unavailable")
    return Status(status="ready")
