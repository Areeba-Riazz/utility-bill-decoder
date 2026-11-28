"""
logging_utils.py — Stage-mark logging with the spec's ✅/➡️ style.

Outputs structured JSON-lines to a run log file + rich-formatted stage marks to console.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

try:
    from rich.console import Console
    from rich.logging import RichHandler

    _RICH_AVAILABLE = True
    _console = Console(stderr=True)
except ImportError:
    _RICH_AVAILABLE = False
    _console = None  # type: ignore[assignment]


def setup_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    """Configure root logger with optional rich handler and JSON-lines file."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    handlers: list[logging.Handler] = []
    if _RICH_AVAILABLE:
        handlers.append(RichHandler(console=_console, show_path=False, markup=True))
    else:
        handlers.append(logging.StreamHandler(sys.stderr))

    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=numeric_level,
        format="%(message)s",
        datefmt="[%H:%M:%S]",
        handlers=handlers,
        force=True,
    )


class StageLogger:
    """Emits stage-mark messages in the spec's required format and to a JSON-lines file."""

    def __init__(self, bill_id: str, run_log_path: Path | None = None):
        self.bill_id = bill_id
        self.run_log_path = run_log_path
        self._logger = logging.getLogger("billdecoder.stage")

    def _emit(self, record: dict[str, Any]) -> None:
        record.setdefault("ts", time.time())
        record["bill_id"] = self.bill_id
        if self.run_log_path:
            self.run_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.run_log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def stage_done(
        self,
        stage: str,
        ok: bool,
        detail: str = "",
        calls: int = 0,
        issues: int = 0,
        next_stage: str = "",
        **extra: Any,
    ) -> None:
        icon = "✅" if ok else "❌"
        msg = f"{icon} {self.bill_id} · {stage}"
        if detail:
            msg += f" ({detail})"
        if next_stage:
            msg += f" → next: {next_stage}"
        self._logger.info(msg)
        self._emit(
            {
                "type": "stage_done",
                "stage": stage,
                "ok": ok,
                "detail": detail,
                "calls": calls,
                "issues": issues,
                "next_stage": next_stage,
                **extra,
            }
        )

    def info(self, msg: str, **extra: Any) -> None:
        self._logger.info(f"  ℹ️  {self.bill_id} · {msg}")
        self._emit({"type": "info", "msg": msg, **extra})

    def warn(self, msg: str, **extra: Any) -> None:
        self._logger.warning(f"  ⚠️  {self.bill_id} · {msg}")
        self._emit({"type": "warn", "msg": msg, **extra})

    def error(self, msg: str, **extra: Any) -> None:
        self._logger.error(f"  🔴 {self.bill_id} · {msg}")
        self._emit({"type": "error", "msg": msg, **extra})


def batch_progress(msg: str) -> None:
    """Print a top-level batch progress message."""
    logging.getLogger("billdecoder.batch").info(f"➡️  {msg}")
