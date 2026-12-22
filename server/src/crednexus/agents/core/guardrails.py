"""Agno Guardrail adapters for CredNexus PII masking and prompt-injection defense."""

from __future__ import annotations

from typing import Any

from crednexus.shared.security.pii_masker import mask_pii
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text

try:
    from agno.guardrails import BaseGuardrail  # type: ignore

    _AGNO_GUARDRAILS = True
except ImportError:
    BaseGuardrail = object  # type: ignore[assignment,misc]
    _AGNO_GUARDRAILS = False


class CredNexusPIIGuardrail(BaseGuardrail):  # type: ignore[misc]
    """Masks Indian PII (PAN, Aadhaar, GSTIN, mobile, account numbers) on Agno inputs."""

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            run_input.input_content = mask_pii(raw)

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


class CredNexusPromptInjectionGuardrail(BaseGuardrail):  # type: ignore[misc]
    """Sanitizes untrusted borrower/document text against OWASP LLM01 override attempts."""

    def check(self, run_input: Any) -> None:
        raw = getattr(run_input, "input_content", None)
        if isinstance(raw, str):
            run_input.input_content = scan_untrusted_text(raw, raise_on_detect=False).sanitized_text

    async def async_check(self, run_input: Any) -> None:
        self.check(run_input)


def default_agent_guardrails() -> list[Any]:
    """Return the standard pre-hook guardrails attached to CredNexus Agno agents."""
    if not _AGNO_GUARDRAILS:
        return []
    return [CredNexusPromptInjectionGuardrail(), CredNexusPIIGuardrail()]
