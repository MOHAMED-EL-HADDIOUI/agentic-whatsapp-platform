from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI

from main import create_app
from predylics.config import Settings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-only")
    monkeypatch.setenv("POSTGRES_DB", "predylics_test")


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def messaging(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "test-signature-secret")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    monkeypatch.setenv("MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("ORDERS_PHONE_ID", "100")
    monkeypatch.setenv("MEDICAL_PHONE_ID", "200")
    return Settings()
