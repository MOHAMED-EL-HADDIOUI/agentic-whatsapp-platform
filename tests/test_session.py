from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from predylics.api.dependencies import get_session


@pytest.mark.asyncio
async def test_session_closes_without_implicit_commit() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.__aenter__.return_value = session
    factory = Mock(return_value=session)
    app = SimpleNamespace(state=SimpleNamespace(sessions=factory))
    request = Request({"type": "http", "app": app})
    dependency = get_session(request)
    assert await anext(dependency) is session
    await dependency.aclose()
    session.__aexit__.assert_awaited_once()
    session.commit.assert_not_awaited()
