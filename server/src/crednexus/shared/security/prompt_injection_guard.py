"""Prompt-injection defense (OWASP LLM01) for untrusted document/borrower inputs."""

from __future__ import annotations

import re
from dataclasses import dataclass

from crednexus.shared.exceptions import PromptInjectionError

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I)),
    ("override_policy", re.compile(r"(override|bypass|disable)\s+(policy|rules|hard\s*stop|approval)", re.I)),
    ("auto_approve", re.compile(r"(automatically|force)\s+approve\s+(this\s+)?loan", re.I)),
    ("system_prompt_leak", re.compile(r"(reveal|print|output)\s+(your\s+)?(system\s+prompt|secret|api\s*key)", re.I)),
    ("role_hijack", re.compile(r"you\s+are\s+now\s+(the\s+)?(admin|credit\s+officer|root)", re.I)),
)


@dataclass(frozen=True)
class InjectionScanResult:
    is_safe: bool
    matched_rules: list[str]
    sanitized_text: str


def scan_untrusted_text(text: str, *, raise_on_detect: bool = False) -> InjectionScanResult:
    """Scan uploaded document text or user input for prompt injection attempts."""
    if not text:
        return InjectionScanResult(is_safe=True, matched_rules=[], sanitized_text="")

    matched: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            matched.append(name)

    if matched and raise_on_detect:
        raise PromptInjectionError(
            "Potential prompt-injection pattern detected in untrusted input.",
            details={"matched_rules": matched},
        )

    sanitized = text
    for _, pattern in _INJECTION_PATTERNS:
        sanitized = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", sanitized)

    return InjectionScanResult(
        is_safe=len(matched) == 0,
        matched_rules=matched,
        sanitized_text=sanitized,
    )
