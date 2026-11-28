"""
extract_level1.py — Level 1 extraction pipeline (Stage S2–S4).

Flow:
1. Preprocess image
2. Call A: Gemini vision → Level1LLM (lenient)
3. Normalize + PII guard
4. Validate
5. Repair pass if needed (once)
6. Return best candidate + issue list
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from billdecoder import cache as cache_mod
from billdecoder.cache import DiskCache, extract_prompt_version
from billdecoder.config import get_settings
from billdecoder.errors import BillImageError, LLMOutputError
from billdecoder.imaging import make_tiles, preprocess
from billdecoder.llm.client import GeminiClient
from billdecoder.normalize import normalize_level1
from billdecoder.pii import assert_no_pii
from billdecoder.schemas import Level1, Level1LLM
from billdecoder.validate import Issue, count_errors, count_warns, has_null_overload, validate_level1

logger = logging.getLogger("billdecoder.extract_level1")

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def _load_prompt(name: str) -> str:
    p = _PROMPTS_DIR / name
    return p.read_text(encoding="utf-8")


def _llm_to_normalized(
    raw_json: dict, bill_id: str | None
) -> tuple[dict, list[Issue]]:
    """Normalize a raw LLM dict and validate it. Returns (normalized_dict, issues)."""
    normalized = normalize_level1(raw_json, bill_id=bill_id)
    assert_no_pii(normalized)
    issues = validate_level1(normalized)
    return normalized, issues


def _should_repair(issues: list[Issue], repair_enabled: bool) -> bool:
    """Return True if a repair pass should be triggered."""
    if not repair_enabled:
        return False
    if count_errors(issues) > 0:
        return True
    if count_warns(issues) >= 2:
        return True
    if has_null_overload(issues):
        return True
    return False


def extract_level1(
    bill_path: str | Path,
    bill_id: str | None = None,
    client: GeminiClient | None = None,
    disk_cache: DiskCache | None = None,
) -> tuple[dict, list[Issue]]:
    """
    Run the full Level 1 extraction pipeline for one bill.

    Returns (normalized_level1_dict, issues).
    The dict always has all 18 keys (missing → null).
    Issues are informational only; they do NOT abort the pipeline.

    Raises BillImageError for corrupt/unsupported images.
    Raises LLMOutputError if extraction fails completely.
    """
    cfg = get_settings()
    if client is None:
        client = GeminiClient()
    if disk_cache is None:
        disk_cache = DiskCache(cfg.cache_dir, enabled=cfg.use_cache)
    if bill_id is None:
        bill_id = Path(bill_path).stem

    system_prompt = _load_prompt("level1_system.md")
    prompt_version = extract_prompt_version(system_prompt)
    label = f"{bill_id}/level1"

    # -----------------------------------------------------------------------
    # Preprocess image
    # -----------------------------------------------------------------------
    image_bytes, mime_type = preprocess(
        bill_path,
        deskew=cfg.enable_deskew,
        max_side=cfg.image_max_side_px,
    )

    # -----------------------------------------------------------------------
    # Cache check (Call A)
    # -----------------------------------------------------------------------
    cached = disk_cache.get(
        stage="level1",
        image_bytes=image_bytes,
        prompt_version=prompt_version,
        model_name=cfg.model_name,
    )
    if cached is not None:
        logger.info(f"[cache] HIT for {label}")
        normalized, issues = _llm_to_normalized(cached, bill_id)
        return Level1.model_validate(normalized), issues, False

    # -----------------------------------------------------------------------
    # Call A: Gemini vision → Level1LLM
    # -----------------------------------------------------------------------
    logger.info(f"[{label}] Calling Gemini for Level 1 extraction…")
    result_llm = client.generate_json_from_image(
        system=system_prompt,
        image_bytes=image_bytes,
        mime_type=mime_type,
        extra_prompt="Extract all Level 1 fields from this bill image. Return JSON only.",
        schema=Level1LLM,
        label=label,
    )
    raw_dict = result_llm.model_dump()

    # Cache the raw LLM output
    disk_cache.set(
        stage="level1",
        image_bytes=image_bytes,
        prompt_version=prompt_version,
        model_name=cfg.model_name,
        value=raw_dict,
    )

    # -----------------------------------------------------------------------
    # Normalize + validate first attempt
    # -----------------------------------------------------------------------
    normalized, issues = _llm_to_normalized(raw_dict, bill_id)
    first_normalized = normalized
    first_issues = issues

    logger.info(
        f"[{label}] Extraction done: {count_errors(issues)} errors, "
        f"{count_warns(issues)} warnings."
    )

    # -----------------------------------------------------------------------
    # Repair pass (if needed)
    # -----------------------------------------------------------------------
    if _should_repair(issues, cfg.enable_repair_pass):
        logger.info(f"[{label}] Triggering repair pass…")
        repair_prompt_text = _load_prompt("level1_repair.md")
        repair_version = extract_prompt_version(repair_prompt_text)

        issues_text = "\n".join(str(i) for i in issues)
        prev_json_text = json.dumps(normalized, ensure_ascii=False, indent=2)

        repair_system = repair_prompt_text.replace(
            "{{ISSUES}}", issues_text
        ).replace(
            "{{PREVIOUS_JSON}}", prev_json_text
        )

        # Build parts: full image + tiles
        from google.genai import types
        tiles = make_tiles(image_bytes)
        tile_parts = [
            types.Part.from_bytes(data=t.data, mime_type=t.mime_type)
            for t in tiles
        ]
        tile_labels = [t.label for t in tiles]

        # Cache check for repair
        repair_extra = issues_text[:200]
        cached_repair = disk_cache.get(
            stage="level1_repair",
            image_bytes=image_bytes,
            prompt_version=repair_version,
            model_name=cfg.model_name,
            extra=repair_extra,
        )

        if cached_repair is not None:
            repair_raw = cached_repair
        else:
            try:
                repair_result = client.generate_json(
                    system=repair_system,
                    parts=(
                        [types.Part.from_bytes(data=image_bytes, mime_type=mime_type)]
                        + tile_parts
                        + [f"Tiles shown above are labelled: {', '.join(tile_labels)}."]
                    ),
                    schema=Level1LLM,
                    label=f"{label}/repair",
                )
                repair_raw = repair_result.model_dump()
                disk_cache.set(
                    stage="level1_repair",
                    image_bytes=image_bytes,
                    prompt_version=repair_version,
                    model_name=cfg.model_name,
                    value=repair_raw,
                    extra=repair_extra,
                )
            except Exception as exc:
                logger.warning(f"[{label}] Repair pass failed: {exc}. Using first attempt.")
                return Level1.model_validate(first_normalized), first_issues, False

        repair_normalized, repair_issues = _llm_to_normalized(repair_raw, bill_id)
        repair_errors = count_errors(repair_issues)
        first_errors = count_errors(first_issues)
        repair_warns = count_warns(repair_issues)
        first_warns = count_warns(first_issues)

        # Choose candidate with fewer issues (tie → first attempt)
        repair_score = (repair_errors, repair_warns)
        first_score = (first_errors, first_warns)

        if repair_score < first_score:
            logger.info(
                f"[{label}] Repair improved: "
                f"({first_errors}e,{first_warns}w) → ({repair_errors}e,{repair_warns}w). "
                "Using repair result."
            )
            return Level1.model_validate(repair_normalized), repair_issues, True
        else:
            logger.info(
                f"[{label}] Repair did not improve ({repair_score} vs {first_score}). "
                "Keeping first attempt."
            )

    return Level1.model_validate(first_normalized), first_issues, False
