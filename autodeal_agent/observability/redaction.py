"""Active PII and secret redaction for memory persistence, logs, and traces."""

from __future__ import annotations

import re
from typing import Any

from google.adk.events.event import Event

_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        re.compile(r"(?<![A-Z0-9])\d{3}-\d{2}-\d{4}(?![A-Z0-9])"),
        "[REDACTED_SSN]",
    ),
    (
        re.compile(
            r"(?<![A-Z0-9$])(?:\d{4}[-\s]){3}\d{4}(?![A-Z0-9])|(?<![A-Z0-9$])\d{16}(?![A-Z0-9])"
        ),
        "[REDACTED_CREDIT_CARD]",
    ),
    (
        re.compile(
            r"(?<![A-Z0-9])(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?![A-Z0-9])"
        ),
        "[REDACTED_PHONE]",
    ),
    (
        re.compile(
            r"\b\d{1,5}\s+[A-Za-z0-9.]{2,24}(?:\s+[A-Za-z0-9.]{2,20}){0,2}\s+"
            r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Court|Ct)\b\.?",
            re.IGNORECASE,
        ),
        "[REDACTED_ADDRESS]",
    ),
    (
        re.compile(
            r"(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z]{16,}|"
            r"gh[pousr]_[0-9A-Za-z]{20,}|Bearer\s+[A-Za-z0-9._-]{16,})"
        ),
        "[REDACTED_SECRET]",
    ),
]


class PIIRedactor:
    """Scrubs sensitive PII and API credentials before memory or log storage."""

    @staticmethod
    def redact_text(text: str) -> tuple[str, int]:
        """Return (redacted_text, replacement_count) without altering VINs or prices."""
        if not text:
            return text, 0
        cleaned = text
        total_replacements = 0
        for pattern, replacement in _PII_PATTERNS:
            cleaned, count = pattern.subn(replacement, cleaned)
            total_replacements += count
        return cleaned, total_replacements

    @classmethod
    def redact_payload(cls, value: Any) -> tuple[Any, int]:
        """Recursively redact strings inside dicts, lists, and tuples."""
        if isinstance(value, str):
            return cls.redact_text(value)
        if isinstance(value, dict):
            redacted_dict: dict[Any, Any] = {}
            total = 0
            for k, v in value.items():
                rv, cnt = cls.redact_payload(v)
                redacted_dict[k] = rv
                total += cnt
            return redacted_dict, total
        if isinstance(value, list):
            redacted_list = []
            total = 0
            for item in value:
                ri, cnt = cls.redact_payload(item)
                redacted_list.append(ri)
                total += cnt
            return redacted_list, total
        if isinstance(value, tuple):
            redacted_items, cnt = cls.redact_payload(list(value))
            return tuple(redacted_items), cnt
        return value, 0

    @classmethod
    def redact_event(cls, event: Event) -> tuple[Event, int]:
        """Return a deep-copied ADK Event with text and function payloads redacted."""
        copied = event.model_copy(deep=True)
        total_redactions = 0
        if copied.content and copied.content.parts:
            for part in copied.content.parts:
                if getattr(part, "text", None):
                    redacted_text, cnt = cls.redact_text(part.text)
                    part.text = redacted_text
                    total_redactions += cnt
                fn_call = getattr(part, "function_call", None)
                if fn_call is not None and getattr(fn_call, "args", None):
                    redacted_args, cnt = cls.redact_payload(dict(fn_call.args))
                    fn_call.args = redacted_args
                    total_redactions += cnt
                fn_resp = getattr(part, "function_response", None)
                if fn_resp is not None and getattr(fn_resp, "response", None):
                    redacted_resp, cnt = cls.redact_payload(dict(fn_resp.response))
                    fn_resp.response = redacted_resp
                    total_redactions += cnt
        return copied, total_redactions
