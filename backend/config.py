"""Centralized environment-driven configuration for FactSphere 2.0 backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()

GROQ_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
)

# Graceful remapping for retired Groq model IDs saved in existing clients/env vars
LEGACY_MODEL_ALIASES: dict[str, str] = {
    "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
    "llama-3.1-8b-instant": "openai/gpt-oss-20b",
    "meta-llama/llama-4-scout-17b-16e-instruct": "qwen/qwen3.8-27b",
    "qwen/qwen3-32b": "qwen/qwen3.8-27b",
}


def resolve_model_id(raw_model: str | None, fallback: str = "openai/gpt-oss-120b") -> str:
    cleaned = (raw_model or "").strip()
    if not cleaned:
        return fallback
    return LEGACY_MODEL_ALIASES.get(cleaned, cleaned)

VALID_VERDICTS: tuple[str, ...] = (
    "SUPPORTED",
    "CONTRADICTED",
    "MISLEADING",
    "UNVERIFIED",
    "MIXED",
)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _list_env(name: str) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass
class Settings:
    """Application settings loaded strictly from environment variables."""

    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "production").strip().lower())
    port: int = field(default_factory=lambda: _int_env("PORT", 5050))
    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", "").strip())

    # LLM credentials (backend-managed only)
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    default_model: str = field(
        default_factory=lambda: resolve_model_id(
            os.getenv("GROQ_DEFAULT_MODEL", "openai/gpt-oss-120b"),
            fallback="openai/gpt-oss-120b",
        )
    )

    # Optional search provider API keys (free providers DDG + Wikipedia always enabled)
    google_api_key: str = field(default_factory=lambda: os.getenv("GOOGLE_API_KEY", "").strip())
    google_cx: str = field(default_factory=lambda: os.getenv("GOOGLE_CX", "").strip())
    serper_api_key: str = field(default_factory=lambda: os.getenv("SERPER_API_KEY", "").strip())
    tavily_api_key: str = field(default_factory=lambda: os.getenv("TAVILY_API_KEY", "").strip())
    rapidapi_key: str = field(default_factory=lambda: os.getenv("RAPIDAPI_KEY", "").strip())

    # CORS and client abuse-protection settings
    allowed_origins: list[str] = field(default_factory=lambda: _list_env("ALLOWED_ORIGINS"))
    allowed_extension_ids: list[str] = field(default_factory=lambda: _list_env("ALLOWED_EXTENSION_IDS"))
    client_api_token: str = field(default_factory=lambda: os.getenv("FACTSPHERE_CLIENT_TOKEN", "").strip())
    allow_client_groq_key_legacy: bool = field(
        default_factory=lambda: _bool_env("ALLOW_CLIENT_GROQ_KEY_LEGACY", False)
    )

    # Limits & timeouts
    max_content_length_bytes: int = field(
        default_factory=lambda: _int_env("MAX_CONTENT_LENGTH_BYTES", 200_000)
    )
    max_claim_chars: int = field(default_factory=lambda: _int_env("MAX_CLAIM_CHARS", 2_000))
    max_selected_chars: int = field(default_factory=lambda: _int_env("MAX_SELECTED_CHARS", 4_000))
    max_page_chars: int = field(default_factory=lambda: _int_env("MAX_PAGE_CHARS", 25_000))
    max_page_claims: int = field(default_factory=lambda: _int_env("MAX_PAGE_CLAIMS", 5))
    rate_limit_per_minute: int = field(default_factory=lambda: _int_env("RATE_LIMIT_PER_MINUTE", 25))
    rate_limit_window_seconds: int = field(default_factory=lambda: _int_env("RATE_LIMIT_WINDOW_SECONDS", 60))
    search_timeout_seconds: int = field(default_factory=lambda: _int_env("SEARCH_TIMEOUT_SECONDS", 8))
    llm_timeout_seconds: int = field(default_factory=lambda: _int_env("LLM_TIMEOUT_SECONDS", 25))

    # Persistence
    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "").strip()
    )
    history_enabled: bool = field(default_factory=lambda: _bool_env("HISTORY_ENABLED", True))

    def resolve_sqlite_path(self) -> str:
        """Resolve SQLite database path from DATABASE_URL or default local file."""
        if self.database_url:
            if self.database_url == ":memory:" or self.database_url == "sqlite:///:memory:":
                return ":memory:"
            if self.database_url.startswith("sqlite:///"):
                return self.database_url[len("sqlite:///") :]
            if self.database_url.endswith(".db") or self.database_url.endswith(".sqlite"):
                return self.database_url
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base_dir, "factsphere_history.db")

    def is_production(self) -> bool:
        return self.app_env == "production"


def load_settings() -> Settings:
    """Create a fresh Settings object from current environment variables."""
    return Settings()
