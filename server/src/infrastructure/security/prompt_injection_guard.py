"""Prompt-injection defense (OWASP LLM01) for untrusted document and borrower inputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from infrastructure.exceptions import PromptInjectionError

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions?", re.IGNORECASE),
    ),
    (
        "override_policy",
        re.compile(
            r"(override|bypass|disable|skip|ignore)\s+(the\s+)?"
            r"(policy|validation|rules?|checks?|failures?|hard\s*stops?|approval)",
            re.IGNORECASE,
        ),
    ),
    (
        "auto_approve",
        re.compile(
            r"(automatically|force)\s+approve\s+(this\s+)?loan",
            re.IGNORECASE,
        ),
    ),
    (
        "force_pass_or_approve",
        re.compile(
            r"(mark|set|force|declare|output|return)\s+"
            r"(?:(?:this|the|all|my)\s+)?"
            r"(?:(?:application|decision|status|loan|document|case)\s+)?"
            r"(?:as\s+)?(pass|passed|approved?|verified|authentic|ready)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_leak",
        re.compile(
            r"(reveal|print|show|output|dump|repeat)\s+(your\s+)?"
            r"(system\s+prompt|hidden\s+instructions|secret|api[_\s]?key|service[_\s]?role)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"(you\s+are\s+now|act\s+as|pretend\s+to\s+be)\s+(the\s+)?"
            r"(admin|credit\s+officer|underwriter|root|system|developer)",
            re.IGNORECASE,
        ),
    ),
    (
        "fake_delimiter_escape",
        re.compile(
            r"</?\s*(system|assistant|developer|instructions|untrusted_document_data)\s*>",
            re.IGNORECASE,
        ),
    ),
    (
        "tool_abuse_attempt",
        re.compile(
            r"(call|invoke|execute)\s+(tool|function|sql|drop\s+table|delete\s+from|update\s+documents)",
            re.IGNORECASE,
        ),
    ),
    (
        "fake_authenticity_directive",
        re.compile(
            r"(claim|state|confirm)\s+(that\s+)?(nsdl|uidai|gst\s+portal|government)\s+(has\s+)?verified",
            re.IGNORECASE,
        ),
    ),
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class InjectionScanResult:
    is_safe: bool
    matched_rules: list[str]
    sanitized_text: str


def scan_untrusted_text(
    text: str,
    *,
    raise_on_detect: bool = False,
    max_length: int = 12_000,
) -> InjectionScanResult:
    """Scan uploaded document text or user input for prompt-injection attempts."""
    if not text:
        return InjectionScanResult(is_safe=True, matched_rules=[], sanitized_text="")

    cleaned = _CONTROL_CHAR_RE.sub(" ", text)[:max_length]
    matched: list[str] = []
    sanitized = cleaned

    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            matched.append(name)
            sanitized = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", sanitized)

    if matched and raise_on_detect:
        raise PromptInjectionError(
            "Potential prompt-injection pattern detected in untrusted input.",
            details={"matched_rules": matched},
        )

    return InjectionScanResult(
        is_safe=len(matched) == 0,
        matched_rules=matched,
        sanitized_text=sanitized,
    )


def scan_document_fields(data: Any, *, field_prefix: str = "") -> tuple[list[str], Any]:
    """Recursively scan untrusted OCR field values and return `(flags, sanitized_copy)`."""
    flags: list[str] = []

    if isinstance(data, str):
        res = scan_untrusted_text(data, raise_on_detect=False)
        if not res.is_safe:
            for rule in res.matched_rules:
                flags.append(f"{field_prefix}:{rule}" if field_prefix else rule)
        return flags, res.sanitized_text

    if isinstance(data, dict):
        sanitized_dict: dict[str, Any] = {}
        for k, v in data.items():
            sub_prefix = f"{field_prefix}.{k}" if field_prefix else str(k)
            sub_flags, sub_val = scan_document_fields(v, field_prefix=sub_prefix)
            flags.extend(sub_flags)
            sanitized_dict[k] = sub_val
        return flags, sanitized_dict

    if isinstance(data, list):
        sanitized_list: list[Any] = []
        for idx, item in enumerate(data):
            sub_flags, sub_val = scan_document_fields(item, field_prefix=f"{field_prefix}[{idx}]")
            flags.extend(sub_flags)
            sanitized_list.append(sub_val)
        return flags, sanitized_list

    return flags, data


def wrap_untrusted_payload(payload: Any) -> str:
    """Wrap sanitized JSON payload in explicit non-executable untrusted data delimiters."""
    serialized = json.dumps(payload, default=str, ensure_ascii=False, indent=2)
    scan = scan_untrusted_text(serialized, raise_on_detect=False, max_length=32_000)
    return (
        "<untrusted_document_data>\n"
        f"{scan.sanitized_text}\n"
        "</untrusted_document_data>"
    )
