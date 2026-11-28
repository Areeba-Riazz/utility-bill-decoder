"""
errors.py — Custom exception types for the billdecoder pipeline.
"""


class BillDecoderError(Exception):
    """Base exception for all billdecoder errors."""


class BillImageError(BillDecoderError):
    """Raised when a bill image cannot be opened or is unsupported/corrupt."""


class LLMOutputError(BillDecoderError):
    """Raised when the LLM returns invalid/unrecoverable JSON or schema errors."""


class QuotaExhaustedError(BillDecoderError):
    """Raised when the daily API quota is exhausted."""


class RateLimitError(BillDecoderError):
    """Raised on 429 rate-limit responses."""


class ConfigError(BillDecoderError):
    """Raised for bad configuration at startup."""


class CalculationError(BillDecoderError):
    """Raised when safe-calc evaluator rejects an expression."""


class PIIError(BillDecoderError):
    """Raised when PII is detected in output that should be clean."""
