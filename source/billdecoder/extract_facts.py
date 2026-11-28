"""
extract_facts.py — Facts extraction pipeline (Stage S5).

Extracts extra bill content for Level 2 Q&A:
usage history, billing history, line items, percent split, etc.

On failure → returns an empty Facts with unreadable_or_covered noted.
"""
from __future__ import annotations

import logging
from pathlib import Path

from billdecoder.cache import DiskCache, extract_prompt_version
from billdecoder.config import get_settings
from billdecoder.imaging import preprocess
from billdecoder.llm.client import GeminiClient
from billdecoder.normalize import to_date, to_month, to_number
from billdecoder.pii import scrub_facts_text_fields
from billdecoder.schemas import Facts

logger = logging.getLogger("billdecoder.extract_facts")

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def _load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / name).read_text(encoding="utf-8")


def _normalize_facts(facts: Facts) -> Facts:
    """Normalize numeric/date fields in Facts."""
    # Normalize usage_history
    for entry in facts.usage_history:
        if entry.month:
            entry.month = to_month(entry.month) or entry.month
        if entry.units is not None:
            entry.units = to_number(entry.units)

    # Normalize billing_history
    for entry in facts.billing_history:
        if entry.pay_date:
            entry.pay_date = to_date(entry.pay_date) or entry.pay_date
        if entry.billed_amount is not None:
            entry.billed_amount = to_number(entry.billed_amount)
        if entry.payment is not None:
            entry.payment = to_number(entry.payment)

    # Normalize line_item amounts
    for item in facts.line_items:
        if item.amount is not None:
            item.amount = to_number(item.amount)
        if item.rate is not None:
            item.rate = to_number(item.rate)
        if item.units is not None:
            item.units = to_number(item.units)

    # Normalize late payment lines
    for lpl in facts.late_payment_lines:
        if lpl.amount is not None:
            lpl.amount = to_number(lpl.amount)

    # Normalize balance lines
    for bl in facts.balance_lines:
        if bl.amount is not None:
            bl.amount = to_number(bl.amount)

    return facts


def extract_facts(
    bill_input: str | Path | bytes,
    *args,
    bill_id: str | None = None,
    mime_type: str | None = None,
    client: GeminiClient | None = None,
    disk_cache: DiskCache | None = None,
) -> Facts:
    """
    Extract Facts from a bill image or image path.

    Returns an empty Facts on any failure (the Level 2 engine degrades gracefully).
    """
    cfg = get_settings()
    if client is None:
        client = GeminiClient()
    if disk_cache is None:
        disk_cache = DiskCache(cfg.cache_dir, enabled=cfg.use_cache)

    # Compatibility for positional arguments: (bytes, mime_type, bill_id)
    if args:
        if len(args) == 2:
            mime_type, bill_id = args[0], args[1]
        elif len(args) == 1:
            if isinstance(args[0], str) and ("image" in args[0] or "/" in args[0]):
                mime_type = args[0]
            else:
                bill_id = str(args[0])

    if isinstance(bill_input, (str, Path)):
        if bill_id is None:
            bill_id = Path(bill_input).stem
        image_bytes, detected_mime = preprocess(
            bill_input,
            deskew=cfg.enable_deskew,
            max_side=cfg.image_max_side_px,
        )
        if mime_type is None:
            mime_type = detected_mime
    else:
        image_bytes = bill_input
        if mime_type is None:
            mime_type = "image/png"
        if bill_id is None:
            bill_id = "unknown"

    system_prompt = _load_prompt("facts_system.md")
    prompt_version = extract_prompt_version(system_prompt)
    label = f"{bill_id}/facts"

    # Cache check
    cached = disk_cache.get(
        stage="facts",
        image_bytes=image_bytes,
        prompt_version=prompt_version,
        model_name=cfg.model_name,
    )
    if cached is not None:
        logger.info(f"[cache] HIT for {label}")
        try:
            facts = Facts.model_validate(cached)
            facts = _normalize_facts(facts)
            scrub_facts_text_fields(facts.model_dump())
            return facts
        except Exception:
            pass

    try:
        logger.info(f"[{label}] Calling Gemini for facts extraction…")
        facts = client.generate_json_from_image(
            system=system_prompt,
            image_bytes=image_bytes,
            mime_type=mime_type,
            extra_prompt="Extract all non-identifying bill facts. Return JSON only.",
            schema=Facts,
            label=label,
        )

        # Normalize
        facts = _normalize_facts(facts)

        # PII scrub text fields
        facts_dict = facts.model_dump()
        scrub_facts_text_fields(facts_dict)
        facts = Facts.model_validate(facts_dict)

        # Cross-check: if last usage_history entry doesn't match units_consumed, note it
        # (do not alter the data)

        # Cache
        disk_cache.set(
            stage="facts",
            image_bytes=image_bytes,
            prompt_version=prompt_version,
            model_name=cfg.model_name,
            value=facts.model_dump(),
        )

        return facts

    except Exception as exc:
        logger.warning(f"[{label}] Facts extraction failed: {exc}. Returning empty Facts.")
        return Facts(unreadable_or_covered=["facts extraction failed"])
