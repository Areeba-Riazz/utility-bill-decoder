"""
config.py — Single source of truth for all environment configuration.

Reads from .env (via python-dotenv) and exposes a frozen Settings dataclass.
Validates model allowlist, numeric values, and API key presence at startup.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Allowlist — MUST contain only Flash-Lite models (hard rule H1)
# ---------------------------------------------------------------------------
ALLOWED_MODELS: dict[str, set[str]] = {
    "google": {"gemini-3.5-flash-lite", "gemini-3.1-flash-lite"},
}

_PLACEHOLDER_KEY = "your-api-key-here"


def _load_env() -> None:
    """Load .env from source/ directory or repo root regardless of cwd."""
    candidates = [
        Path(__file__).resolve().parent.parent / ".env",
        Path(__file__).resolve().parent.parent.parent / ".env",
        Path.cwd() / "source" / ".env",
        Path.cwd() / ".env",
    ]
    for env_path in candidates:
        if env_path.is_file():
            load_dotenv(dotenv_path=env_path, override=False)
            break
    else:
        load_dotenv(override=False)


def _require(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None:
        raise EnvironmentError(f"Required env variable '{name}' is not set.")
    return val


def _parse_int(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        return int(raw)
    except ValueError:
        raise EnvironmentError(f"Env variable '{name}' must be an integer; got: {raw!r}")


def _parse_float(name: str, default: float) -> float:
    raw = os.environ.get(name, str(default))
    try:
        return float(raw)
    except ValueError:
        raise EnvironmentError(f"Env variable '{name}' must be a float; got: {raw!r}")


def _parse_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, str(default)).strip().lower()
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    raise EnvironmentError(f"Env variable '{name}' must be true/false; got: {raw!r}")


@dataclass(frozen=True)
class Settings:
    # Model
    model_provider: str
    model_name: str
    fallback_model_name: str
    api_key: str  # never logged in full

    # Generation
    temperature: float
    max_output_tokens: int

    # Reliability
    requests_per_minute: int
    max_concurrency: int
    max_retries: int
    request_timeout_seconds: int

    # Pipeline
    use_cache: bool
    cache_dir: str
    enable_repair_pass: bool
    enable_deskew: bool
    image_max_side_px: int
    log_level: str
    runs_dir: str

    @property
    def api_key_masked(self) -> str:
        """Safe representation for logs — never expose the real key."""
        k = self.api_key
        if len(k) > 8:
            return k[:4] + "...****"
        return "****"


def load_settings() -> Settings:
    """Load, validate, and return a frozen Settings instance."""
    _load_env()

    provider = _require("MODEL_PROVIDER", "google").strip().lower()
    model_name = _require("MODEL_NAME", "gemini-3.5-flash-lite").strip()
    fallback_model = _require("FALLBACK_MODEL_NAME", "gemini-3.1-flash-lite").strip()
    api_key = _require("API_KEY", _PLACEHOLDER_KEY).strip()

    # -----------------------------------------------------------------------
    # Hard validation — disqualification protection
    # -----------------------------------------------------------------------
    if provider not in ALLOWED_MODELS:
        raise EnvironmentError(
            f"MODEL_PROVIDER must be 'google'; got {provider!r}. "
            f"Using any other provider = disqualification."
        )

    allowed = ALLOWED_MODELS[provider]
    if model_name not in allowed:
        raise EnvironmentError(
            f"MODEL_NAME {model_name!r} is not in the allowed Flash-Lite list {sorted(allowed)}. "
            f"Using a non-listed or Pro model = disqualification."
        )
    if fallback_model not in allowed:
        raise EnvironmentError(
            f"FALLBACK_MODEL_NAME {fallback_model!r} is not in the allowed Flash-Lite list {sorted(allowed)}."
        )

    if api_key == _PLACEHOLDER_KEY or not api_key:
        raise EnvironmentError(
            "API_KEY is not set or is still the placeholder value. "
            "Copy .env.example to .env and set your real Google AI Studio key."
        )

    rpm = _parse_int("REQUESTS_PER_MINUTE", 12)
    if rpm > 15:
        raise EnvironmentError(
            f"REQUESTS_PER_MINUTE must be ≤ 15 (free-tier cap); got {rpm}."
        )

    return Settings(
        model_provider=provider,
        model_name=model_name,
        fallback_model_name=fallback_model,
        api_key=api_key,
        temperature=_parse_float("TEMPERATURE", 0.0),
        max_output_tokens=_parse_int("MAX_OUTPUT_TOKENS", 8192),
        requests_per_minute=rpm,
        max_concurrency=_parse_int("MAX_CONCURRENCY", 3),
        max_retries=_parse_int("MAX_RETRIES", 4),
        request_timeout_seconds=_parse_int("REQUEST_TIMEOUT_SECONDS", 90),
        use_cache=_parse_bool("USE_CACHE", True),
        cache_dir=os.environ.get("CACHE_DIR", ".cache"),
        enable_repair_pass=_parse_bool("ENABLE_REPAIR_PASS", True),
        enable_deskew=_parse_bool("ENABLE_DESKEW", True),
        image_max_side_px=_parse_int("IMAGE_MAX_SIDE_PX", 2400),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        runs_dir=os.environ.get("RUNS_DIR", "runs"),
    )


# Module-level singleton — imported once by all other modules
settings: Settings | None = None


def get_settings() -> Settings:
    """Return the module-level Settings singleton, loading it on first call."""
    global settings
    if settings is None:
        settings = load_settings()
    return settings
