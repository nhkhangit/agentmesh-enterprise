"""Deterministic PII and secret redaction guardrail."""

from __future__ import annotations

import re
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})(?!\d)"
)
_SECRET_KV_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([A-Za-z0-9_\-.]{6,})['\"]?"
)


class PiiGuardrail:
    """Masks sensitive PII and credentials in text and nested JSON-like structures."""

    def redact_text(self, text: str) -> tuple[str, int]:
        if not text:
            return text, 0
        total = 0

        def _count_sub(pattern: re.Pattern[str], repl: str, src: str) -> str:
            nonlocal total
            out, n = pattern.subn(repl, src)
            total += n
            return out

        cleaned = _count_sub(_SECRET_KV_RE, r"\1=[REDACTED_SECRET]", text)
        cleaned = _count_sub(_EMAIL_RE, "[REDACTED_EMAIL]", cleaned)
        cleaned = _count_sub(_CARD_RE, "[REDACTED_CARD]", cleaned)
        cleaned = _count_sub(_PHONE_RE, "[REDACTED_PHONE]", cleaned)
        return cleaned, total

    def redact_obj(self, value: Any) -> tuple[Any, int]:
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, list):
            total = 0
            items = []
            for item in value:
                redacted, count = self.redact_obj(item)
                total += count
                items.append(redacted)
            return items, total
        if isinstance(value, dict):
            total = 0
            out: dict[str, Any] = {}
            for k, v in value.items():
                if str(k).lower() in {"password", "secret", "api_key", "token"}:
                    out[k] = "[REDACTED_SECRET]"
                    total += 1
                else:
                    redacted, count = self.redact_obj(v)
                    total += count
                    out[k] = redacted
            return out, total
        return value, 0
