"""
test_config_allowlist.py — Verifies that config.py enforces the model allowlist.
No network calls, no real API key required.
"""
import os
import sys
import pytest

# Allow importing billdecoder from source/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _env(**overrides):
    """Return a minimal valid env dict merged with overrides."""
    base = {
        "MODEL_PROVIDER": "google",
        "MODEL_NAME": "gemini-3.5-flash-lite",
        "FALLBACK_MODEL_NAME": "gemini-3.1-flash-lite",
        "API_KEY": "AIzaFakeKeyForTestingOnly1234567890abc",
        "TEMPERATURE": "0",
        "MAX_OUTPUT_TOKENS": "8192",
        "REQUESTS_PER_MINUTE": "12",
        "MAX_CONCURRENCY": "3",
        "MAX_RETRIES": "4",
        "REQUEST_TIMEOUT_SECONDS": "90",
        "USE_CACHE": "false",
        "CACHE_DIR": ".cache",
        "ENABLE_REPAIR_PASS": "true",
        "ENABLE_DESKEW": "true",
        "IMAGE_MAX_SIDE_PX": "2400",
        "LOG_LEVEL": "INFO",
        "RUNS_DIR": "runs",
    }
    base.update(overrides)
    return base


def _load_with_env(env_dict):
    """Reset config singleton and reload settings with the given env dict."""
    import billdecoder.config as cfg
    cfg.settings = None  # reset singleton
    old_env = {k: os.environ.get(k) for k in env_dict}
    try:
        for k, v in env_dict.items():
            os.environ[k] = v
        # Prevent loading from real .env file by ensuring load_dotenv is a no-op
        # (the real key in env_dict overrides anyway because override=False in dotenv)
        return cfg.load_settings()
    finally:
        # Restore environment
        for k, old_v in old_env.items():
            if old_v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old_v
        cfg.settings = None


class TestAllowedModels:
    def test_valid_primary_model_accepted(self):
        s = _load_with_env(_env(MODEL_NAME="gemini-3.5-flash-lite"))
        assert s.model_name == "gemini-3.5-flash-lite"

    def test_valid_fallback_model_accepted(self):
        s = _load_with_env(_env(FALLBACK_MODEL_NAME="gemini-3.1-flash-lite"))
        assert s.fallback_model_name == "gemini-3.1-flash-lite"

    def test_pro_model_rejected(self):
        """Any Pro model must raise EnvironmentError."""
        with pytest.raises(EnvironmentError, match="allowed Flash-Lite list"):
            _load_with_env(_env(MODEL_NAME="gemini-1.5-pro"))

    def test_gemini_pro_rejected(self):
        with pytest.raises(EnvironmentError, match="allowed Flash-Lite list"):
            _load_with_env(_env(MODEL_NAME="gemini-pro"))

    def test_gpt4_rejected(self):
        """Non-Google provider must raise EnvironmentError."""
        with pytest.raises(EnvironmentError, match="MODEL_PROVIDER"):
            _load_with_env(_env(MODEL_PROVIDER="openai", MODEL_NAME="gpt-4o"))

    def test_anthropic_provider_rejected(self):
        with pytest.raises(EnvironmentError, match="MODEL_PROVIDER"):
            _load_with_env(_env(MODEL_PROVIDER="anthropic", MODEL_NAME="claude-3-opus"))

    def test_azure_provider_rejected(self):
        with pytest.raises(EnvironmentError, match="MODEL_PROVIDER"):
            _load_with_env(_env(MODEL_PROVIDER="azure"))

    def test_pro_fallback_rejected(self):
        with pytest.raises(EnvironmentError, match="FALLBACK_MODEL_NAME"):
            _load_with_env(_env(FALLBACK_MODEL_NAME="gemini-1.5-pro"))

    def test_placeholder_key_rejected(self):
        with pytest.raises(EnvironmentError, match="API_KEY"):
            _load_with_env(_env(API_KEY="your-api-key-here"))

    def test_empty_key_rejected(self):
        with pytest.raises(EnvironmentError, match="API_KEY"):
            _load_with_env(_env(API_KEY=""))

    def test_rpm_over_15_rejected(self):
        with pytest.raises(EnvironmentError, match="REQUESTS_PER_MINUTE"):
            _load_with_env(_env(REQUESTS_PER_MINUTE="16"))

    def test_rpm_15_accepted(self):
        s = _load_with_env(_env(REQUESTS_PER_MINUTE="15"))
        assert s.requests_per_minute == 15

    def test_api_key_never_logged(self):
        s = _load_with_env(_env())
        masked = s.api_key_masked
        assert s.api_key not in masked
        assert "****" in masked

    def test_settings_are_frozen(self):
        s = _load_with_env(_env())
        with pytest.raises((AttributeError, TypeError)):
            s.model_name = "hacked"  # type: ignore[misc]
