import asyncio
import logging

from asyncpg import PostgresError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def database_ready(session: AsyncSession, deadline_seconds: float) -> bool:
    try:
        async with asyncio.timeout(deadline_seconds):
            return await session.scalar(text("SELECT 1")) == 1
    except (OSError, PostgresError, SQLAlchemyError) as exc:
        logger.warning("database_unavailable", extra={"error_type": type(exc).__name__})
        return False
