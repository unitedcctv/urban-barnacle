import secrets
import warnings
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AnyUrl,
    BeforeValidator,
    HttpUrl,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",")]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class CDNFolder(str, Enum):
    """Enum for CDN folder types."""
    IMAGES_ITEM = "images/item"
    UPLOADS = "uploads"
    COLOUR_PICKER = "images/colour-picker"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    BACKEND_HOST: str = "http://localhost:8000"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = [
        "https://staging.urban-barnacle.io"
    ]

    @computed_field
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [
            self.FRONTEND_HOST
        ]

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""

    @computed_field
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    # TODO: update type to EmailStr when sqlmodel supports it
    EMAILS_FROM_EMAIL: str | None = None
    EMAILS_FROM_NAME: str | None = None
    # Where contact form enquiries are sent; falls back to EMAILS_FROM_EMAIL
    CONTACT_FORM_EMAIL: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    # Stripe payment settings
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_PUBLISHABLE_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None

    # NTAG 424 DNA master key (32 hex chars = 16 bytes AES-128).
    # Kept outside the database; per-tag keys are derived from it via
    # AES-CMAC diversification on the tag UID. In production this should
    # come from a secrets manager, never committed to the repo.
    NFC_MASTER_KEY: str | None = None

    @computed_field
    def nfc_enabled(self) -> bool:
        return bool(self.NFC_MASTER_KEY)

    @computed_field
    def stripe_enabled(self) -> bool:
        return bool(self.STRIPE_SECRET_KEY and self.STRIPE_PUBLISHABLE_KEY)

    # BunnyCDN storage settings
    BUNNYCDN_STORAGE_ZONE: str | None = None
    BUNNYCDN_API_KEY: str | None = None

    @computed_field
    def bunnycdn_enabled(self) -> bool:
        """
        Enable CDN only in staging/production environments.
        Development always uses local storage.
        """
        if self.ENVIRONMENT == "local":
            return False
        # Use CDN in staging/production if credentials are configured
        return bool(self.BUNNYCDN_STORAGE_ZONE and self.BUNNYCDN_API_KEY)

    # Enquiry analysis (Anthropic Claude). Disabled when no API key is set.
    ANTHROPIC_API_KEY: str | None = None
    ENQUIRY_AI_MODEL: str = "claude-sonnet-5-6"
    # USD per million tokens, used for cost logging. Override per model if needed.
    ENQUIRY_AI_INPUT_COST_PER_MTOK: float = 2.0
    ENQUIRY_AI_OUTPUT_COST_PER_MTOK: float = 10.0

    @computed_field
    def enquiry_ai_enabled(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY)

    @computed_field
    def UPLOAD_DIR(self) -> Path:
        """Get absolute path to uploads directory in backend folder."""
        # Get the directory where this config file is located (backend/app/core)
        config_dir = Path(__file__).parent
        # Go up to backend/app, then backend, then add uploads
        backend_dir = config_dir.parent.parent
        return backend_dir / "uploads"



    # TODO: update type to EmailStr when sqlmodel supports it
    EMAIL_TEST_USER: str = "test@example.com"
    # TODO: update type to EmailStr when sqlmodel supports it
    FIRST_SUPERUSER: str
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore
