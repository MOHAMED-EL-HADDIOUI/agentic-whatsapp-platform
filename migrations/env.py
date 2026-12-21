"""Use application settings at runtime. Never store credentials in alembic.ini."""

import asyncio

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from predylics.audit import models as audit_models
from predylics.config import Settings
from predylics.db.base import Base
from predylics.messaging import models as messaging_models
from predylics.orders import models as order_models
from predylics.prescriptions import models as medical_models

# Import each mapped module before Alembic inspects the shared metadata.
__all__ = ["audit_models", "messaging_models", "order_models", "medical_models"]


def run_offline() -> None:
    context.configure(
        url=Settings().database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    settings = Settings()
    engine = create_async_engine(
        settings.database_url,
        poolclass=pool.NullPool,
        connect_args={"timeout": settings.db_connect_timeout},
        hide_parameters=True,
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_offline()
elif connection := context.config.attributes.get("connection"):
    run_migrations(connection)
else:
    asyncio.run(run_online())
