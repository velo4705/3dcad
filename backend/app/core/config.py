"""Application configuration.

The `.env` file is loaded explicitly with python-dotenv (in addition to pydantic-settings'
own env_file handling) so that running uvicorn from any working directory works.
Every setting has an offline-safe default: with zero Azure variables configured the
application runs in ``local-demo`` mode.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ directory (this file is backend/app/core/config.py).
BACKEND_ROOT = Path(__file__).resolve().parents[2]

# Explicit dotenv load: process env always wins over file values.
load_dotenv(dotenv_path=BACKEND_ROOT / ".env", override=False)
load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)

DEFAULT_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def _resolve_path(value: Path | str) -> Path:
    """Resolve a possibly relative path against the backend root."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BACKEND_ROOT / path
    return path.resolve()


class Settings(BaseSettings):
    """Validated runtime settings, populated from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MFG VisualIQ"
    version: str = "0.1.0"

    data_dir: Path = Field(
        default=BACKEND_ROOT / "data",
        validation_alias=AliasChoices("VISUALIQ_DATA_DIR", "DATA_DIR"),
    )
    database_url: str = Field(
        default=f"sqlite:///{BACKEND_ROOT / 'data' / 'visualiq.db'}",
        validation_alias=AliasChoices("VISUALIQ_DATABASE_URL", "DATABASE_URL"),
    )
    cors_origins: list[str] = Field(
        default=DEFAULT_ORIGINS,
        validation_alias=AliasChoices("VISUALIQ_CORS_ORIGINS", "CORS_ORIGINS"),
    )
    max_upload_mb: int = Field(
        default=10,
        validation_alias=AliasChoices("VISUALIQ_MAX_UPLOAD_MB", "MAX_UPLOAD_MB"),
    )

    # Optional Azure OpenAI. All three core values must be present to switch modes.
    azure_openai_endpoint: str | None = Field(default=None, alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_api_key: str | None = Field(default=None, alias="AZURE_OPENAI_API_KEY")
    azure_openai_deployment: str | None = Field(default=None, alias="AZURE_OPENAI_DEPLOYMENT")
    azure_openai_api_version: str = Field(
        default="2024-08-01-preview", alias="AZURE_OPENAI_API_VERSION"
    )

    # Optional Azure AI Search stub adapter.
    azure_search_endpoint: str | None = Field(default=None, alias="AZURE_SEARCH_ENDPOINT")
    azure_search_key: str | None = Field(default=None, alias="AZURE_SEARCH_KEY")
    azure_search_index: str | None = Field(default=None, alias="AZURE_SEARCH_INDEX")
    photogrammetry_worker_url: str = Field(
        default="http://127.0.0.1:8010", alias="PHOTOGRAMMETRY_WORKER_URL"
    )

    # Optional AI second opinion on burns: any OpenAI-compatible vision
    # endpoint (local Ollama/llama.cpp/vLLM or hosted). Unset model = off.
    ai_vision_model: str | None = Field(default=None, alias="AI_VISION_MODEL")
    ai_vision_base_url: str = Field(
        default="http://127.0.0.1:11434/v1", alias="AI_VISION_BASE_URL"
    )
    ai_vision_api_key: str | None = Field(default=None, alias="AI_VISION_API_KEY")
    ai_vision_timeout_seconds: float = Field(
        default=120.0, ge=1, alias="AI_VISION_TIMEOUT_SECONDS"
    )

    # Optional Gemini Vision for reading a raster drawing into a polygon spec.
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(
        default="gemini-3.8-flash", alias="GEMINI_MODEL"
    )
    gemini_fallback_model: str | None = Field(
        default="gemini-3.5-flash-lite", alias="GEMINI_FALLBACK_MODEL"
    )
    gemini_fallback_models: str | None = Field(
        default=None,
        alias="GEMINI_FALLBACK_MODELS",
        description="Comma-separated fallback model chain, tried in order",
    )
    gemini_min_interval_seconds: float = Field(
        default=0.2,
        ge=0,
        alias="GEMINI_MIN_INTERVAL_SECONDS",
        description="Minimum gap between Gemini requests",
    )
    gemini_retry_delay_seconds: float = Field(
        default=0.5,
        ge=0,
        alias="GEMINI_RETRY_DELAY_SECONDS",
        description="Cooldown before trying the next model",
    )
    gemini_request_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        alias="GEMINI_REQUEST_TIMEOUT_SECONDS",
        description="Per-model Gemini request timeout",
    )
    gemini_total_budget_seconds: float = Field(
        default=25.0,
        gt=0,
        alias="GEMINI_TOTAL_BUDGET_SECONDS",
        description="Total time budget for the Gemini fallback chain",
    )

    @model_validator(mode="after")
    def _normalize_paths(self) -> Settings:
        # Vercel serverless has a read-only app directory; only /tmp is writable.
        # If the operator has not supplied durable paths explicitly, fall back to
        # /tmp there. This keeps the stateless convert-and-download flow working.
        on_vercel = bool(os.getenv("VERCEL"))
        explicit_data = os.getenv("VISUALIQ_DATA_DIR") or os.getenv("DATA_DIR")
        explicit_db = os.getenv("VISUALIQ_DATABASE_URL") or os.getenv("DATABASE_URL")
        if on_vercel and not explicit_data:
            self.data_dir = Path("/tmp/visualiq")
        else:
            self.data_dir = _resolve_path(self.data_dir)
        if on_vercel and not explicit_db:
            self.database_url = "sqlite:////tmp/visualiq/visualiq.db"
        elif self.database_url.startswith("sqlite:///./"):
            relative = self.database_url[len("sqlite:///") :]
            self.database_url = f"sqlite:///{_resolve_path(relative)}"
        return self

    @property
    def on_vercel(self) -> bool:
        return bool(os.getenv("VERCEL"))

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    @property
    def is_azure_configured(self) -> bool:
        return bool(
            self.azure_openai_endpoint and self.azure_openai_api_key and self.azure_openai_deployment
        )

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def is_azure_search_configured(self) -> bool:
        return bool(
            self.azure_search_endpoint and self.azure_search_key and self.azure_search_index
        )

    @property
    def mode(self) -> Literal["local-demo", "azure"]:
        return "azure" if self.is_azure_configured else "local-demo"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings singleton."""
    return Settings()


settings = get_settings()
