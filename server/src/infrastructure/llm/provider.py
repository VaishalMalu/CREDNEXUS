"""Configurable LLM Provider interface (Ollama GPT-OSS-120B primary + explicit fallback)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from crednexus.shared.config import get_settings
from crednexus.shared.security.pii_masker import mask_pii
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model: str
    fallback_level: str  # "primary" | "explicit_fallback"
    latency_ms: int
    tokens_in: int
    tokens_out: int
    fallback_reason: str | None = None


class LLMProviderRouter:
    """Routes LLM calls to the configured primary runtime (Ollama gpt-oss:120b)
    and falls back ONLY to an explicitly configured fallback provider while recording
    the exact reason and provider metadata.
    """

    async def check_primary_health(self) -> dict[str, Any]:
        settings = get_settings()
        if settings.llm_primary_provider == "openai_compatible":
            base_url = settings.openai_compatible_base_url.rstrip("/")
            if not base_url or not settings.openai_compatible_api_key:
                return {
                    "provider": "openai_compatible",
                    "model": settings.llm_primary_model,
                    "available": False,
                    "reason": "OPENAI_COMPATIBLE_BASE_URL or OPENAI_COMPATIBLE_API_KEY missing",
                }
            start = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        f"{base_url}/models",
                        headers={"Authorization": f"Bearer {settings.openai_compatible_api_key}"},
                    )
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    if resp.status_code != 200:
                        return {
                            "provider": "openai_compatible",
                            "model": settings.llm_primary_model,
                            "available": False,
                            "latency_ms": latency_ms,
                            "reason": f"HTTP {resp.status_code}",
                        }
                    models = [m.get("id", "") for m in resp.json().get("data", [])]
                    model_loaded = any(settings.llm_primary_model == m for m in models) or bool(models)
                    return {
                        "provider": "openai_compatible",
                        "model": settings.llm_primary_model,
                        "available": model_loaded,
                        "installed_models": models[:15],
                        "latency_ms": latency_ms,
                        "reason": None if model_loaded else f"{settings.llm_primary_model} not listed",
                    }
            except Exception as exc:
                return {
                    "provider": "openai_compatible",
                    "model": settings.llm_primary_model,
                    "available": False,
                    "reason": str(exc),
                }

        if settings.llm_primary_provider != "ollama":
            return {
                "provider": settings.llm_primary_provider,
                "model": settings.llm_primary_model,
                "available": settings.llm_primary_provider == "deterministic_rules",
            }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{settings.ollama_base_url}/api/tags")
                latency_ms = int((time.perf_counter() - start) * 1000)
                if resp.status_code != 200:
                    return {
                        "provider": "ollama",
                        "model": settings.llm_primary_model,
                        "available": False,
                        "latency_ms": latency_ms,
                        "reason": f"HTTP {resp.status_code}",
                    }
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                model_loaded = any(settings.llm_primary_model in m for m in models)
                return {
                    "provider": "ollama",
                    "model": settings.llm_primary_model,
                    "available": model_loaded,
                    "installed_models": models,
                    "latency_ms": latency_ms,
                    "reason": None if model_loaded else f"{settings.llm_primary_model} not pulled in Ollama",
                }
        except Exception as exc:
            return {
                "provider": "ollama",
                "model": settings.llm_primary_model,
                "available": False,
                "reason": str(exc),
            }

    async def generate_explanation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        deterministic_summary: str,
        task_complexity: str = "medium",
        case_token_budget: int = 8000,
    ) -> LLMResponse:
        """Generate an agent narrative explanation with token-aware complexity routing.

        PII is masked and prompt injections are sanitized before any external/local LLM call.
        Deterministic financial figures are passed in; the LLM never computes authoritative math.
        """
        settings = get_settings()
        safe_prompt = mask_pii(scan_untrusted_text(user_prompt).sanitized_text)
        tokens_in = max(1, len(safe_prompt.split()))

        # Token-aware complexity guardrail: low-complexity or budget-exhausted tasks
        # route directly to deterministic summary to conserve LLM tokens.
        if task_complexity == "low" or tokens_in > case_token_budget:
            return LLMResponse(
                content=deterministic_summary,
                provider="deterministic_rules",
                model="tier1-token-saver-v1",
                fallback_level="explicit_fallback",
                latency_ms=0,
                tokens_in=tokens_in,
                tokens_out=max(1, len(deterministic_summary.split())),
                fallback_reason="token_aware_tier1_routing",
            )

        if settings.llm_primary_provider == "openai_compatible":
            base_url = settings.openai_compatible_base_url.rstrip("/")
            if base_url and settings.openai_compatible_api_key:
                start = time.perf_counter()
                try:
                    async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                        resp = await client.post(
                            f"{base_url}/chat/completions",
                            headers={
                                "Authorization": f"Bearer {settings.openai_compatible_api_key}",
                                "Content-Type": "application/json",
                            },
                            json={
                                "model": settings.llm_primary_model,
                                "messages": [
                                    {"role": "system", "content": system_prompt},
                                    {"role": "user", "content": safe_prompt},
                                ],
                                "temperature": 0.1,
                            },
                        )
                        if resp.status_code == 200:
                            data = resp.json()
                            choices = data.get("choices") or []
                            text = str(
                                (choices[0].get("message") or {}).get("content", "") if choices else ""
                            ).strip()
                            usage = data.get("usage") or {}
                            if text:
                                return LLMResponse(
                                    content=text,
                                    provider="openai_compatible",
                                    model=settings.llm_primary_model,
                                    fallback_level="primary",
                                    latency_ms=int((time.perf_counter() - start) * 1000),
                                    tokens_in=int(usage.get("prompt_tokens", tokens_in)),
                                    tokens_out=int(usage.get("completion_tokens", len(text.split()))),
                                )
                        reason = f"OpenAI-compatible API returned HTTP {resp.status_code}: falling back to {settings.llm_fallback_provider}"
                except Exception as exc:
                    reason = f"OpenAI-compatible API unavailable ({type(exc).__name__}): falling back to {settings.llm_fallback_provider}"
            else:
                reason = f"OPENAI_COMPATIBLE_BASE_URL or API key missing: falling back to {settings.llm_fallback_provider}"
        elif settings.llm_primary_provider == "ollama":
            start = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                    resp = await client.post(
                        f"{settings.ollama_base_url}/api/generate",
                        json={
                            "model": settings.llm_primary_model,
                            "system": system_prompt,
                            "prompt": safe_prompt,
                            "stream": False,
                            "options": {"temperature": 0.1},
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        text = str(data.get("response", "")).strip()
                        if text:
                            return LLMResponse(
                                content=text,
                                provider="ollama",
                                model=settings.llm_primary_model,
                                fallback_level="primary",
                                latency_ms=int((time.perf_counter() - start) * 1000),
                                tokens_in=int(data.get("prompt_eval_count", tokens_in)),
                                tokens_out=int(data.get("eval_count", len(text.split()))),
                            )
            except Exception as exc:
                reason = f"Ollama unavailable ({type(exc).__name__}): falling back to {settings.llm_fallback_provider}"
            else:
                reason = f"Ollama returned non-200 or empty response: falling back to {settings.llm_fallback_provider}"
        else:
            reason = f"Primary provider configured as {settings.llm_primary_provider}"

        # Explicit, logged deterministic fallback (never silent)
        return LLMResponse(
            content=deterministic_summary,
            provider=settings.llm_fallback_provider,
            model=settings.llm_fallback_model,
            fallback_level="explicit_fallback",
            latency_ms=1,
            tokens_in=tokens_in,
            tokens_out=len(deterministic_summary.split()),
            fallback_reason=reason,
        )
