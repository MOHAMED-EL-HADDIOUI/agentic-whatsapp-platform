import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from asyncpg import InvalidPasswordError
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from predylics.api.dependencies import get_session
from predylics.config import Settings

pytestmark = pytest.mark.asyncio


@asynccontextmanager
async def api_client(app: FastAPI, *, raise_errors: bool = True) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=raise_errors)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


async def test_lifespan_and_liveness(app: FastAPI, settings: Settings) -> None:
    with patch.object(AsyncEngine, "dispose", autospec=True) as dispose:
        async with api_client(app) as client:
            assert app.state.settings is settings
            engine = app.state.sessions.kw["bind"]
            assert engine.dialect.driver == "asyncpg"
            assert engine.pool.size() == settings.db_pool_size
            assert (await client.get("/health")).json() == {"status": "ok"}
            assert engine.pool.checkedout() == 0
            dispose.assert_not_called()
        dispose.assert_awaited_once_with(engine)


@pytest.fixture
def session(app: FastAPI) -> AsyncMock:
    mock = AsyncMock(spec=AsyncSession)
    app.dependency_overrides[get_session] = lambda: mock
    return mock


async def test_ready_when_query_succeeds(app: FastAPI, session: AsyncMock) -> None:
    session.scalar.return_value = 1
    async with api_client(app) as client:
        response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    session.scalar.assert_awaited_once()
    assert str(session.scalar.await_args.args[0]) == "SELECT 1"


@pytest.mark.parametrize(
    "error",
    [
        InvalidPasswordError("private"),
        ConnectionRefusedError("private"),
        OperationalError("private", {}, Exception("private")),
    ],
)
async def test_unavailable_does_not_break_liveness(
    app: FastAPI, session: AsyncMock, error: Exception, capsys: pytest.CaptureFixture[str]
) -> None:
    session.scalar.side_effect = error
    async with api_client(app) as client:
        response = await client.get("/ready")
        assert (await client.get("/health")).status_code == 200
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    logs = capsys.readouterr().err
    assert "private" not in logs
    assert any(json.loads(line)["event"] == "database_unavailable" for line in logs.splitlines())


async def test_readiness_deadline(app: FastAPI, session: AsyncMock, settings: Settings) -> None:
    async def hang(query: object) -> None:
        await asyncio.Event().wait()

    session.scalar.side_effect = hang
    async with api_client(app) as client:
        app.state.settings = settings.model_copy(update={"readiness_timeout": 0.02})
        assert (await client.get("/ready")).status_code == 503


async def test_server_error_hides_internal_details(
    app: FastAPI, session: AsyncMock, capsys: pytest.CaptureFixture[str]
) -> None:
    session.scalar.side_effect = RuntimeError("private")
    async with api_client(app, raise_errors=False) as client:
        response = await client.get("/ready")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "private" not in capsys.readouterr().err


async def test_http_and_validation_errors(app: FastAPI) -> None:
    @app.get("/test-validation")
    async def validate(count: int) -> int:
        return count

    async with api_client(app) as client:
        assert (await client.get("/missing")).status_code == 404
        response = await client.post("/health")
        assert response.status_code == 405
        assert "GET" in response.headers["allow"]
        response = await client.get("/test-validation", params={"count": "private"})
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid request"}


async def test_request_id_header_propagates_and_sanitizes(app: FastAPI) -> None:
    async with api_client(app) as client:
        r1 = await client.get("/health", headers={"X-Request-ID": "trace-abc-42"})
        assert r1.headers["x-request-id"] == "trace-abc-42"
        r2 = await client.get("/health", headers={"X-Request-ID": "bad\r\ninjection"})
        assert r2.headers["x-request-id"] != "bad\r\ninjection"
        assert len(r2.headers["x-request-id"]) == 36
