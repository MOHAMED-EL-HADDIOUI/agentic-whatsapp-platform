import pytest
from pydantic import ValidationError

from predylics.config import Settings


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("POSTGRES_HOST", " "),
        ("POSTGRES_PORT", "65536"),
        ("POSTGRES_PASSWORD", ""),
        ("DB_POOL_SIZE", "0"),
        ("DB_MAX_OVERFLOW", "-1"),
        ("DB_CONNECT_TIMEOUT", "0"),
        ("DB_POOL_TIMEOUT", "0"),
        ("READINESS_TIMEOUT", "nan"),
        ("LOG_LEVEL", "UNKNOWN"),
    ],
)
def test_rejects_invalid_settings(monkeypatch: pytest.MonkeyPatch, key: str, value: str) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert error.value.errors()[0]["loc"] == (key.lower(),)


def test_password_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_PASSWORD")
    with pytest.raises(ValidationError, match="postgres_password"):
        Settings()


def test_database_url_preserves_special_characters(monkeypatch: pytest.MonkeyPatch) -> None:
    password = "test@:/%#"
    monkeypatch.setenv("POSTGRES_PASSWORD", password)
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    settings = Settings()
    assert settings.database_url.password == password
    assert settings.database_url.port == 6543
    assert settings.database_url.database == "predylics_test"
    assert password not in repr(settings)
    assert password not in str(settings.database_url)
