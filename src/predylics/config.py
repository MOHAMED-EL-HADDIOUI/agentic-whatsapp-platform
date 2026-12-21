"""Validated process configuration shared by the API and Alembic."""

from pathlib import Path
from typing import Literal, Self

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    postgres_host: str = Field(default="127.0.0.1", pattern=r"^\S+$")
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_user: str = Field(default="predylics", pattern=r"^\S+$")
    postgres_db: str = Field(default="predylics", pattern=r"^\S+$")
    postgres_password: SecretStr = Field(min_length=1)
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=5, ge=0, le=100)
    db_pool_timeout: int = Field(default=5, ge=1, le=60)
    db_connect_timeout: int = Field(default=5, ge=1, le=60)
    readiness_timeout: float = Field(default=2, gt=0, le=30)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    whatsapp_app_secret: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_access_token: SecretStr | None = None
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_api_version: str = Field(default="v22.0", pattern=r"^v[0-9]+\.[0-9]+$")
    whatsapp_api_base_url: str = Field(default="https://graph.facebook.com")
    whatsapp_webhook_base_url: str = ""
    whatsapp_request_timeout: float = Field(default=15.0, gt=0, le=120)
    whatsapp_audio_max_bytes: int = Field(default=4194304, ge=1024, le=16777216)
    whatsapp_live_tests: bool = False
    whatsapp_test_recipient: str = ""

    orders_phone_id: str = ""
    medical_phone_id: str = ""
    message_encryption_key: SecretStr | None = None
    webhook_max_bytes: int = Field(default=1048576, ge=1, le=8388608)
    worker_max_attempts: int = Field(default=3, ge=1, le=10)
    worker_lease_seconds: int = Field(default=60, ge=5, le=600)

    medical_storage_dir: Path = Field(default=Path("storage/medical"))
    medical_storage_backend: Literal["local", "gcs"] = "local"
    medical_storage_bucket: str = ""
    medical_pdf_max_bytes: int = Field(default=5242880, ge=1024, le=20971520)
    medical_pdf_max_pages: int = Field(default=20, ge=1, le=200)
    medical_media_dir: Path | None = None
    doctor_bootstrap_token: SecretStr | None = None

    @staticmethod
    def _valid_numeric_id(value: str) -> bool:
        return bool(value) and value.isascii() and value.isdigit() and len(value) <= 128

    @property
    def effective_orders_phone_id(self) -> str:
        return self.orders_phone_id or self.whatsapp_phone_number_id

    @property
    def effective_medical_phone_id(self) -> str:
        return self.medical_phone_id or self.whatsapp_phone_number_id

    @model_validator(mode="after")
    def validate_messaging(self) -> Self:
        if self.medical_storage_backend == "gcs" and not self.medical_storage_bucket.strip():
            raise ValueError("Configure medical_storage_bucket for GCS storage")
        base_url = self.whatsapp_api_base_url.strip().rstrip("/")
        if not base_url.startswith("https://"):
            raise ValueError("WHATSAPP_API_BASE_URL must use HTTPS")
        if self.whatsapp_webhook_base_url:
            webhook_url = self.whatsapp_webhook_base_url.strip()
            if not webhook_url.startswith("https://"):
                raise ValueError("WHATSAPP_WEBHOOK_BASE_URL must use HTTPS")
        if self.whatsapp_phone_number_id and not self._valid_numeric_id(
            self.whatsapp_phone_number_id
        ):
            raise ValueError("WHATSAPP_PHONE_NUMBER_ID must be a numeric ID")
        if self.whatsapp_business_account_id and not self._valid_numeric_id(
            self.whatsapp_business_account_id
        ):
            raise ValueError("WHATSAPP_BUSINESS_ACCOUNT_ID must be a numeric ID")

        secret, token, key = (
            self.whatsapp_app_secret,
            self.whatsapp_verify_token,
            self.message_encryption_key,
        )
        any_messaging = any(
            (
                secret,
                token,
                key,
                self.orders_phone_id,
                self.medical_phone_id,
                self.whatsapp_access_token,
                self.whatsapp_phone_number_id,
            )
        )
        if not any_messaging:
            return self
        if not secret or not token or not key:
            raise ValueError(
                "Messaging requires an app secret, verification token and encryption key"
            )
        if secret.get_secret_value() == token.get_secret_value():
            raise ValueError("Use separate webhook credentials")
        if self.whatsapp_access_token and self.whatsapp_access_token.get_secret_value() in {
            secret.get_secret_value(),
            token.get_secret_value(),
        }:
            raise ValueError("Use a separate WhatsApp access token")
        if self.doctor_bootstrap_token and self.doctor_bootstrap_token.get_secret_value() in {
            secret.get_secret_value(),
            token.get_secret_value(),
        }:
            raise ValueError("Use a separate doctor bootstrap token")
        Fernet(key.get_secret_value())

        # Split-number mode requires two distinct numeric IDs; single-number mode uses
        # WHATSAPP_PHONE_NUMBER_ID and dispatches by message type (text/audio vs PDF).
        if self.orders_phone_id or self.medical_phone_id:
            ids = (self.orders_phone_id, self.medical_phone_id)
            if ids[0] == ids[1] or not all(self._valid_numeric_id(value) for value in ids):
                raise ValueError("Configure distinct numeric business phone IDs")
        elif not self._valid_numeric_id(self.whatsapp_phone_number_id):
            raise ValueError(
                "Configure WHATSAPP_PHONE_NUMBER_ID or distinct ORDERS_PHONE_ID / MEDICAL_PHONE_ID"
            )
        return self

    def require_cloud_api(self) -> None:
        """Fail fast with a clear message before attempting WhatsApp Cloud API requests."""
        missing: list[str] = []
        if not self.whatsapp_access_token or not self.whatsapp_access_token.get_secret_value():
            missing.append("WHATSAPP_ACCESS_TOKEN")
        if not (self.whatsapp_phone_number_id or (self.orders_phone_id and self.medical_phone_id)):
            missing.append("WHATSAPP_PHONE_NUMBER_ID")
        if not self.whatsapp_app_secret:
            missing.append("WHATSAPP_APP_SECRET")
        if not self.whatsapp_verify_token:
            missing.append("WHATSAPP_VERIFY_TOKEN")
        if not self.message_encryption_key:
            missing.append("MESSAGE_ENCRYPTION_KEY")
        if missing:
            raise ValueError("Incomplete WhatsApp Cloud API settings: " + ", ".join(missing))

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
