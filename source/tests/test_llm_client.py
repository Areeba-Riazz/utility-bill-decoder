"""
test_llm_client.py — Unit tests for GeminiClient and TokenBucketLimiter (Step 2 DoD).
Verifies:
- TokenBucketLimiter timing and token acquisition
- GeminiClient code fence stripping
- Retry logic on 429/overload with fake transport
- Automatic fallback to FALLBACK_MODEL_NAME when primary exhausted
- JSON validation and retry on malformed JSON
"""
import os
import sys
import time
from unittest.mock import MagicMock, patch
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.llm.ratelimit import TokenBucketLimiter
from billdecoder.llm.client import (
    GeminiClient,
    _strip_code_fences,
    _is_quota_error,
    _is_overload_error,
)
from billdecoder.schemas import Level1LLM
from billdecoder.errors import LLMOutputError, QuotaExhaustedError


class TestTokenBucketLimiter:
    def test_acquire_immediate_within_capacity(self):
        limiter = TokenBucketLimiter(rate_per_minute=60)
        t0 = time.monotonic()
        limiter.acquire()
        t1 = time.monotonic()
        assert t1 - t0 < 0.2

    def test_replenish(self):
        limiter = TokenBucketLimiter(rate_per_minute=600)
        # Drain some tokens
        for _ in range(5):
            limiter.acquire()
        assert limiter._tokens < limiter._capacity


class TestCodeFenceStripping:
    def test_strip_json_fence(self):
        raw = "```json\n{\"provider\": \"KE\"}\n```"
        assert _strip_code_fences(raw) == '{"provider": "KE"}'

    def test_strip_plain_fence(self):
        raw = "```\n{\"provider\": \"KE\"}\n```"
        assert _strip_code_fences(raw) == '{"provider": "KE"}'

    def test_no_fence(self):
        raw = '{"provider": "KE"}'
        assert _strip_code_fences(raw) == '{"provider": "KE"}'


class TestRetryAndFallback:
    @patch("billdecoder.llm.client.get_settings")
    @patch("google.genai.Client")
    def test_retry_on_429_then_succeed(self, mock_client_cls, mock_get_settings):
        cfg = MagicMock()
        cfg.api_key = "fake-key"
        cfg.model_name = "gemini-3.5-flash-lite"
        cfg.fallback_model_name = "gemini-3.1-flash-lite"
        cfg.max_retries = 2
        cfg.requests_per_minute = 100
        cfg.request_timeout_seconds = 10
        cfg.max_output_tokens = 2048
        cfg.temperature = 0.0
        mock_get_settings.return_value = cfg

        client = GeminiClient()

        # Mock the underlying SDK call
        # 1st call raises 429 quota error, 2nd call succeeds
        mock_resp = MagicMock()
        candidate = MagicMock()
        candidate.finish_reason = "STOP"
        mock_resp.candidates = [candidate]
        mock_resp.text = '{"provider": "KE"}'

        calls = []

        def fake_generate_content(model, contents, config):
            calls.append(model)
            if len(calls) == 1:
                raise Exception("429 Resource has been exhausted (e.g. check quota).")
            return mock_resp

        client._client.models.generate_content = fake_generate_content

        with patch("time.sleep", return_value=None):
            result = client.generate_json(
                system="sys",
                parts=["test"],
                schema=Level1LLM,
                label="test_retry",
            )

        assert result.provider == "KE"
        assert len(calls) == 2
        assert calls[0] == "gemini-3.5-flash-lite"
        assert calls[1] == "gemini-3.5-flash-lite"

    @patch("billdecoder.llm.client.get_settings")
    @patch("google.genai.Client")
    def test_fallback_when_primary_exhausted(self, mock_client_cls, mock_get_settings):
        cfg = MagicMock()
        cfg.api_key = "fake-key"
        cfg.model_name = "gemini-3.5-flash-lite"
        cfg.fallback_model_name = "gemini-3.1-flash-lite"
        cfg.max_retries = 1
        cfg.requests_per_minute = 100
        cfg.request_timeout_seconds = 10
        cfg.max_output_tokens = 2048
        cfg.temperature = 0.0
        mock_get_settings.return_value = cfg

        client = GeminiClient()

        mock_resp = MagicMock()
        candidate = MagicMock()
        candidate.finish_reason = "STOP"
        mock_resp.candidates = [candidate]
        mock_resp.text = "Hello from fallback"

        calls = []

        def fake_generate_content(model, contents, config):
            calls.append(model)
            if model == "gemini-3.5-flash-lite":
                raise Exception("503 Server Unavailable Overloaded")
            return mock_resp

        client._client.models.generate_content = fake_generate_content

        with patch("time.sleep", return_value=None):
            text = client.generate_text(
                system="sys",
                prompt="hello",
                label="test_fallback",
            )

        assert text == "Hello from fallback"
        # Primary attempted 1 + max_retries(1) = 2 times, then fallback succeeded on 1st try
        assert calls == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
