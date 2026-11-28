"""
client.py — Gemini API wrapper with rate limiting, retry, fallback, and JSON repair.

Key features:
- Token-bucket rate limiter shared across threads
- Exponential backoff + jitter on 429/5xx/timeouts
- Automatic fallback to FALLBACK_MODEL_NAME on quota/overload errors
- JSON safety: strip fences → json.loads → pydantic validate → one re-ask on failure
- Blocks safety finish reasons with one retry then raises
- Never logs images or the API key
"""
from __future__ import annotations

import json
import logging
import random
import re
import threading
import time
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from billdecoder.config import get_settings
from billdecoder.errors import LLMOutputError, QuotaExhaustedError, RateLimitError
from billdecoder.llm.ratelimit import TokenBucketLimiter

logger = logging.getLogger("billdecoder.llm")

T = TypeVar("T", bound=BaseModel)

# Shared limiter (module-level singleton, initialized on first use)
_limiter: TokenBucketLimiter | None = None
_call_count: int = 0
_count_lock = threading.Lock()


def _get_limiter() -> TokenBucketLimiter:
    global _limiter
    if _limiter is None:
        cfg = get_settings()
        _limiter = TokenBucketLimiter(cfg.requests_per_minute)
    return _limiter


def _strip_code_fences(text: str) -> str:
    """Remove ```json ... ``` or ``` ... ``` wrappers from LLM output."""
    text = text.strip()
    # Remove leading ```json or ``` and trailing ```
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
    return text.strip()


def _is_quota_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "quota" in msg or "resource_exhausted" in msg or "rate limit" in msg


def _is_overload_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "503" in msg or "overloaded" in msg or "unavailable" in msg or "500" in msg


def _backoff(attempt: int, base: float = 1.5, max_wait: float = 60.0) -> float:
    """Exponential backoff with jitter."""
    wait = min(base ** attempt + random.uniform(0, 1), max_wait)
    return wait


class GeminiClient:
    """
    Gemini API client wrapping the google-genai SDK.

    Provides two main methods:
    - generate_json: returns a validated pydantic model instance
    - generate_text: returns a plain string
    """

    def __init__(self) -> None:
        from google import genai
        from google.genai import types  # noqa: F401

        cfg = get_settings()
        self._cfg = cfg
        self._client = genai.Client(api_key=cfg.api_key)
        self._primary_model = cfg.model_name
        self._fallback_model = cfg.fallback_model_name
        self._max_retries = cfg.max_retries
        self._timeout = cfg.request_timeout_seconds

    def _gen_config(self, extra: dict | None = None):
        """Build generation config from settings."""
        from google.genai import types

        cfg_dict: dict[str, Any] = {
            "max_output_tokens": self._cfg.max_output_tokens,
        }
        # Only set temperature if != 0 to avoid param-rejection on some models
        if self._cfg.temperature != 0.0:
            cfg_dict["temperature"] = self._cfg.temperature

        if extra:
            cfg_dict.update(extra)
        return types.GenerateContentConfig(**cfg_dict)

    @classmethod
    def get_call_count(cls) -> int:
        global _call_count
        with _count_lock:
            return _call_count

    @classmethod
    def reset_call_count(cls) -> None:
        global _call_count
        with _count_lock:
            _call_count = 0

    def _call_raw(
        self,
        model: str,
        contents: list,
        system: str,
        extra_config: dict | None = None,
    ) -> str:
        """Single raw API call. Returns the text of the first candidate."""
        from google.genai import types

        _get_limiter().acquire()

        global _call_count
        with _count_lock:
            _call_count += 1

        config = self._gen_config(extra_config)

        response = self._client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=config.max_output_tokens,
                **({"temperature": config.temperature} if hasattr(config, "temperature") and config.temperature is not None else {}),
                **(extra_config or {}),
            ),
        )

        # Check for blocked / empty response
        candidates = response.candidates or []
        if not candidates:
            raise LLMOutputError("Gemini returned no candidates (possibly safety-blocked).")

        candidate = candidates[0]
        finish = getattr(candidate, "finish_reason", None)
        if finish and str(finish).upper() in ("SAFETY", "BLOCKED"):
            raise LLMOutputError(f"Gemini response was blocked (finish_reason={finish}).")

        text = ""
        if hasattr(response, "text"):
            text = response.text or ""
        elif candidate.content and candidate.content.parts:
            text = "".join(p.text for p in candidate.content.parts if hasattr(p, "text"))

        return text

    def _call_with_retry(
        self,
        model: str,
        contents: list,
        system: str,
        label: str,
        extra_config: dict | None = None,
    ) -> tuple[str, str]:
        """
        Call with exponential backoff + fallback model.

        Returns (text, model_used).
        """
        models_to_try = [model, self._fallback_model] if model != self._fallback_model else [model]
        last_exc: Exception | None = None

        for model_name in models_to_try:
            for attempt in range(self._max_retries + 1):
                t0 = time.monotonic()
                try:
                    text = self._call_raw(model_name, contents, system, extra_config)
                    elapsed = time.monotonic() - t0
                    logger.debug(
                        f"[{label}] model={model_name} attempt={attempt} "
                        f"latency={elapsed:.2f}s"
                    )
                    return text, model_name
                except LLMOutputError:
                    # Safety block — retry once
                    if attempt == 0:
                        logger.warning(f"[{label}] Safety block on {model_name}, retrying once.")
                        continue
                    raise
                except Exception as exc:
                    last_exc = exc
                    if _is_quota_error(exc) and model_name == self._primary_model:
                        logger.warning(
                            f"[{label}] Quota/rate-limit on {model_name} (attempt {attempt}), "
                            f"backing off."
                        )
                    elif _is_overload_error(exc):
                        logger.warning(f"[{label}] Overload on {model_name} (attempt {attempt}).")
                    else:
                        logger.warning(f"[{label}] Error on {model_name}: {exc!r}")

                    if attempt < self._max_retries:
                        wait = _backoff(attempt)
                        logger.info(f"[{label}] Waiting {wait:.1f}s before retry {attempt + 1}.")
                        time.sleep(wait)
                    else:
                        logger.warning(
                            f"[{label}] Exhausted retries on {model_name}. "
                            + ("Trying fallback." if model_name == self._primary_model else "Raising.")
                        )
                        break

        raise QuotaExhaustedError(
            f"All models exhausted for [{label}]: {last_exc!r}"
        ) from last_exc

    def generate_json(
        self,
        *,
        system: str,
        parts: list,
        schema: Type[T],
        label: str,
    ) -> T:
        """
        Generate a JSON response and return a validated pydantic model instance.

        On parse/validation failure, sends one re-ask with the error; raises LLMOutputError
        if that also fails.
        """
        from google.genai import types

        # Build the response_schema from pydantic JSON schema
        # Gemini JSON mode: response_mime_type + schema
        extra_config = {
            "response_mime_type": "application/json",
        }

        # Build contents
        contents = parts

        for re_ask in range(2):
            text, model_used = self._call_with_retry(
                model=self._primary_model,
                contents=contents,
                system=system,
                label=label,
                extra_config=extra_config,
            )
            logger.debug(f"[{label}] model_used={model_used} re_ask={re_ask}")

            # Parse JSON
            raw_text = _strip_code_fences(text)
            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                if re_ask == 0:
                    logger.warning(f"[{label}] JSON parse error: {exc}. Sending re-ask.")
                    # Re-ask: add original response + error as user message
                    re_ask_prompt = (
                        f"Your previous response could not be parsed as JSON.\n"
                        f"Error: {exc}\n"
                        f"Previous response (first 500 chars): {raw_text[:500]}\n"
                        f"Please return only valid JSON matching the schema."
                    )
                    contents = parts + [re_ask_prompt]
                    continue
                raise LLMOutputError(f"JSON parse failed after re-ask: {exc}") from exc

            # Pydantic validation
            try:
                instance = schema.model_validate(data)
                return instance
            except Exception as exc:
                if re_ask == 0:
                    logger.warning(f"[{label}] Schema validation error: {exc}. Sending re-ask.")
                    re_ask_prompt = (
                        f"Your previous response failed schema validation.\n"
                        f"Error: {exc}\n"
                        f"Please return corrected JSON matching the schema exactly."
                    )
                    contents = parts + [re_ask_prompt]
                    continue
                raise LLMOutputError(f"Schema validation failed after re-ask: {exc}") from exc

        raise LLMOutputError(f"generate_json failed for [{label}] after 2 attempts.")

    def generate_text(
        self,
        *,
        system: str,
        prompt: str,
        label: str,
    ) -> str:
        """Generate a plain text response."""
        text, model_used = self._call_with_retry(
            model=self._primary_model,
            contents=[prompt],
            system=system,
            label=label,
        )
        logger.debug(f"[{label}] model_used={model_used}")
        return text

    def generate_json_from_image(
        self,
        *,
        system: str,
        image_bytes: bytes,
        mime_type: str,
        extra_prompt: str,
        schema: Type[T],
        label: str,
    ) -> T:
        """
        Convenience method: generate JSON from an image + optional text prompt.
        """
        from google.genai import types

        parts = [
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            extra_prompt,
        ]
        return self.generate_json(
            system=system,
            parts=parts,
            schema=schema,
            label=label,
        )
