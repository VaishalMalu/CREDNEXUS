"""Dynamic Runtime A2A Client.

Discovers a remote A2A Worker Agent at runtime by fetching its
``/.well-known/agent.json`` Agent Card, validates capabilities and skills,
and dispatches JSON-RPC 2.0 ``tasks/send`` requests to the discovered ``url``.
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from crednexus.agents.a2a_protocol import (
    A2ATask,
    AgentCard,
    JsonRpcRequest,
    JsonRpcResponse,
)
from crednexus.shared.config import get_settings


class A2ARuntimeClient:
    """HTTP client implementing dynamic Agent Card discovery + JSON-RPC 2.0 task dispatch."""

    def __init__(self, base_url: str | None = None, timeout_seconds: float | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.a2a_base_url).rstrip("/")
        self.agent_card_path = settings.a2a_agent_card_path
        self.timeout_seconds = float(timeout_seconds or settings.a2a_timeout_seconds)

    async def discover_agent(self) -> AgentCard:
        """Fetch and validate ``/.well-known/agent.json`` from the worker at runtime."""
        url = f"{self.base_url}{self.agent_card_path}"
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return AgentCard.model_validate(resp.json())

    async def send_task(
        self,
        *,
        payload: dict[str, Any],
        prompt_text: str | None = None,
        task_id: str | None = None,
        session_id: str | None = None,
        required_skill_id: str | None = None,
    ) -> tuple[AgentCard, A2ATask]:
        """Discover the worker Agent Card, verify skill support, and execute ``tasks/send``."""
        card = await self.discover_agent()
        if required_skill_id and not any(s.id == required_skill_id for s in card.skills):
            raise ValueError(f"Worker '{card.name}' does not advertise required skill '{required_skill_id}'.")

        tid = task_id or f"TASK_{uuid.uuid4().hex[:10].upper()}"
        parts: list[dict[str, Any]] = [{"type": "data", "data": payload}]
        if prompt_text:
            parts.insert(0, {"type": "text", "text": prompt_text})

        rpc_req = JsonRpcRequest(
            id=f"REQ_{uuid.uuid4().hex[:8].upper()}",
            method="tasks/send",
            params={
                "id": tid,
                "sessionId": session_id or f"SESS_{uuid.uuid4().hex[:8].upper()}",
                "message": {
                    "role": "user",
                    "parts": parts,
                },
            },
        )
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(card.url, json=rpc_req.model_dump())
            resp.raise_for_status()
            rpc_resp = JsonRpcResponse.model_validate(resp.json())
            if rpc_resp.error is not None:
                raise RuntimeError(f"A2A JSON-RPC error {rpc_resp.error.code}: {rpc_resp.error.message}")
            return card, A2ATask.model_validate(rpc_resp.result)
