import ast
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from main import create_app
from predylics.api.dependencies import get_session
from predylics.config import Settings
from predylics.worker import build_handlers

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_IMPORTS = ("predylics.ai", "nvidia", "tokenrouter", "faster_whisper", "openai")


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_medical_and_storage_modules_never_import_ai_or_llm_providers() -> None:
    targets = list((ROOT / "src" / "predylics" / "prescriptions").glob("*.py")) + list(
        (ROOT / "src" / "predylics" / "storage").glob("*.py")
    )
    targets.extend(
        [
            ROOT / "src" / "predylics" / "api" / "medical.py",
            ROOT / "src" / "predylics" / "api" / "doctor_session.py",
            ROOT / "src" / "predylics" / "api" / "doctor_console.py",
        ]
    )
    assert targets
    for file_path in targets:
        imports = _imported_modules(file_path)
        for mod in imports:
            for forbidden in FORBIDDEN_IMPORTS:
                assert forbidden not in mod, f"{file_path.name} must not import {mod}"


def test_build_handlers_isolates_medical_workflow_from_ai_providers(messaging: Settings) -> None:
    fake_llm = object()
    fake_speech = object()
    handlers = build_handlers(
        messaging,
        provider=fake_llm,  # type: ignore[arg-type]
        speech=fake_speech,  # type: ignore[arg-type]
        sessions=AsyncMock(),
        media_fetcher=None,
    )
    medical_handler = handlers["prescriptions"]
    keywords = getattr(medical_handler, "keywords", {})
    assert "provider" not in keywords
    assert "transcribe" not in keywords
    assert fake_llm not in keywords.values()
    assert fake_speech not in keywords.values()


@pytest.mark.asyncio
async def test_doctor_endpoints_reject_unauthenticated_and_invalid_tokens(
    messaging: Settings,
) -> None:
    app = create_app(messaging.model_copy(update={"doctor_bootstrap_token": None}))
    mock_session = AsyncMock(spec=AsyncSession)
    mock_session.scalar.return_value = None
    app.dependency_overrides[get_session] = lambda: mock_session

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.get("/api/medical/patients")).status_code == 401
        assert (
            await client.get(
                "/api/medical/patients", headers={"Authorization": "Bearer invalid-patient-token"}
            )
        ).status_code == 401
        assert (await client.get("/api/medical/deliveries")).status_code == 401
        assert (await client.get("/api/medical/audit")).status_code == 401
        assert (
            await client.post(
                "/api/medical/doctors",
                json={"username": "dr.unauth", "display_name": "Unauthorized"},
                headers={"X-Bootstrap-Token": "wrong"},
            )
        ).status_code == 403
