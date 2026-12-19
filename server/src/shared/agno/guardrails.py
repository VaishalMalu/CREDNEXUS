"""Centralized Agno BaseGuardrail implementations shared across all agents."""

from __future__ import annotations

from typing import Any

from agno.guardrails import BaseGuardrail

from shared.security.pii_masker import mask_pii
from shared.security.prompt_injection_guard import scan_untrusted_text


class PlatformPromptInjectionGuardrail(BaseGuardrail):
    """Sanitizes untrusted text entering any Agno agent against OWASP LLM01 directives."""

    def __init__(self, *, raise_on_detect: bool = False) -> None:
        self.raise_on_detect = raise_on_detect
        self.last_matched_rules: list[str] = []

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            res = scan_untrusted_text(raw, raise_on_detect=self.raise_on_detect)
            self.last_matched_rules = list(res.matched_rules)
            run_input.input_content = res.sanitized_text

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


class PlatformPIIGuardrail(BaseGuardrail):
    """Masks Indian PII (PAN, GSTIN, Aadhaar, phone, email, account) before LLM calls."""

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            run_input.input_content = mask_pii(raw)

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


def default_agno_guardrails(*, raise_on_injection: bool = False) -> list[BaseGuardrail]:
    """Return ordered pre-hook guardrails: prompt-injection check first, then PII masking."""
    return [
        PlatformPromptInjectionGuardrail(raise_on_detect=raise_on_injection),
        PlatformPIIGuardrail(),
    ]
