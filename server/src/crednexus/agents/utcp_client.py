"""UTCP (Universal Tool Calling Protocol) Client & Manual Builder.

Exposes CredNexus's deterministic calculators, fraud-graph engine, and
policy evaluators as a 1-hop UTCP JSON Manual with role-based tool scoping
and client-side credential substitution (keeping secrets out of LLM context).
"""

from __future__ import annotations

from typing import Any

import httpx

from crednexus.agents.tool_registry import GLOBAL_TOOL_REGISTRY
from crednexus.shared.config import get_settings

ROLE_ALLOWED_TAGS: dict[str, set[str]] = {
    "document_agent": {"document", "kyb", "checklist"},
    "cashflow_agent": {"cashflow", "deterministic"},
    "fraud_agent": {"fraud", "graph"},
    "credit_risk_agent": {"cashflow", "risk", "deterministic"},
    "policy_agent": {"policy", "rbi", "deterministic"},
    "loan_structuring_agent": {"structuring", "rbi", "deterministic"},
}


def build_utcp_manual(base_url: str) -> dict[str, Any]:
    """Build the UTCP v1.0 discovery manual from GLOBAL_TOOL_REGISTRY + native APIs."""
    root = base_url.rstrip("/")
    tool_tags: dict[str, list[str]] = {
        "compute_financial_metrics": ["cashflow", "deterministic"],
        "investigate_fraud_graph": ["fraud", "graph"],
        "evaluate_lending_policies": ["policy", "rbi", "deterministic"],
        "propose_loan_structure": ["structuring", "rbi", "deterministic"],
        "evaluate_hdfc_checklist": ["document", "kyb", "checklist"],
    }
    tools: list[dict[str, Any]] = []
    for schema in GLOBAL_TOOL_REGISTRY.list_schemas():
        name = schema["name"]
        tools.append(
            {
                "name": name,
                "description": schema["description"],
                "tags": tool_tags.get(name, ["deterministic"]),
                "inputs": schema["parameters"],
                "tool_call_template": {
                    "call_template_type": "http",
                    "http_method": "POST",
                    "url": f"{root}/a2a",
                    "headers": {"Authorization": "Bearer ${SERVICE_TOKEN}"},
                },
            }
        )

    # Human-gated Mock Core-Banking Ledger endpoint (excluded from autonomous agents)
    tools.append(
        {
            "name": "post_sanction_to_mock_ledger",
            "description": "Post approved loan sanction to Mock Core-Banking Ledger (Human Sign-Off Required).",
            "tags": ["ledger", "human_gated_only"],
            "inputs": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "decision": {"type": "string", "enum": ["APPROVE", "REJECT"]},
                    "reason": {"type": "string"},
                },
                "required": ["case_id", "decision", "reason"],
            },
            "tool_call_template": {
                "call_template_type": "http",
                "http_method": "POST",
                "url": f"{root}/api/v1/underwriting/cases/{{case_id}}/decision",
                "headers": {"Authorization": "Bearer ${HUMAN_APPROVAL_JWT}"},
            },
        }
    )

    return {
        "utcp_version": "1.0.0",
        "manual_version": "1.0.0",
        "name": "CredNexus Underwriting UTCP Manual",
        "tools": tools,
    }


class UtcpClient:
    """1-hop UTCP client with role-based tool scoping and client-side variable substitution."""

    def __init__(self, base_url: str | None = None, env_vars: dict[str, str] | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.a2a_base_url).rstrip("/")
        self.env_vars = env_vars or {}

    async def fetch_manual(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{self.base_url}/utcp")
            resp.raise_for_status()
            return resp.json()

    def filter_tools_for_agent(self, manual: dict[str, Any], agent_role: str) -> list[dict[str, Any]]:
        """Return only tools permitted for the given specialist agent role (never ledger)."""
        allowed = ROLE_ALLOWED_TAGS.get(agent_role, set())
        scoped: list[dict[str, Any]] = []
        for tool in manual.get("tools", []):
            tags = set(tool.get("tags") or [])
            if "human_gated_only" in tags:
                continue
            if tags & allowed:
                scoped.append(tool)
        return scoped

    def resolve_headers(self, template_headers: dict[str, str]) -> dict[str, str]:
        """Inject ${VAR} secrets client-side outside the LLM context."""
        resolved: dict[str, str] = {}
        for k, v in template_headers.items():
            val = v
            for env_k, env_v in self.env_vars.items():
                val = val.replace(f"${{{env_k}}}", env_v)
            resolved[k] = val
        return resolved
