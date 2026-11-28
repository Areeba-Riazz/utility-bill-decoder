"""
cache.py — SHA-256 keyed on-disk cache for LLM responses.

Key = sha256(image_bytes + prompt_version + model_name + stage + extra)
Cache entries stored as JSON under CACHE_DIR/<stage>/<key>.json

Invalidated automatically when prompt version or model changes (version is
embedded in the key).
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("billdecoder.cache")

_DISABLED = False  # Can be overridden at runtime by CLI --no-cache


def _make_key(*parts: bytes | str) -> str:
    """Compute a SHA-256 hex key from all parts."""
    h = hashlib.sha256()
    for p in parts:
        if isinstance(p, str):
            h.update(p.encode("utf-8"))
        else:
            h.update(p)
    return h.hexdigest()


class DiskCache:
    """
    Simple on-disk JSON cache keyed by SHA-256 hash.

    Thread-safe for reads/writes on distinct keys (no cross-key locking).
    """

    def __init__(self, cache_dir: str | Path, enabled: bool = True):
        self._root = Path(cache_dir)
        self._enabled = enabled and not _DISABLED

    def _path(self, stage: str, key: str) -> Path:
        return self._root / stage / f"{key}.json"

    def get(
        self,
        stage: str,
        image_bytes: bytes | None,
        prompt_version: str,
        model_name: str,
        extra: str = "",
    ) -> Any | None:
        """Return cached value or None if not cached / cache disabled."""
        if not self._enabled:
            return None
        key = _make_key(
            image_bytes or b"",
            prompt_version,
            model_name,
            stage,
            extra,
        )
        p = self._path(stage, key)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                logger.debug(f"[cache] HIT stage={stage} key={key[:12]}…")
                return data
            except Exception as exc:
                logger.warning(f"[cache] Failed to read cache entry {p}: {exc}")
        return None

    def set(
        self,
        stage: str,
        image_bytes: bytes | None,
        prompt_version: str,
        model_name: str,
        value: Any,
        extra: str = "",
    ) -> None:
        """Store a value in the cache."""
        if not self._enabled:
            return
        key = _make_key(
            image_bytes or b"",
            prompt_version,
            model_name,
            stage,
            extra,
        )
        p = self._path(stage, key)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            logger.debug(f"[cache] SET stage={stage} key={key[:12]}…")
        except Exception as exc:
            logger.warning(f"[cache] Failed to write cache entry {p}: {exc}")

    def clear_stage(self, stage: str) -> int:
        """Delete all cache entries for a stage. Returns count deleted."""
        stage_dir = self._root / stage
        if not stage_dir.exists():
            return 0
        count = 0
        for f in stage_dir.glob("*.json"):
            f.unlink(missing_ok=True)
            count += 1
        return count


def extract_prompt_version(prompt_text: str, default: str = "1") -> str:
    """
    Extract the version from a prompt file's <!-- version: N --> header.
    Falls back to default if not found.
    """
    import re
    m = re.search(r"<!--\s*version:\s*(\w+)\s*-->", prompt_text)
    return m.group(1) if m else default
