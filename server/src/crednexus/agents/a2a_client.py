"""Dynamic Runtime A2A Client.

Discovers a remote A2A Worker Agent at runtime by fetching its
``/.well-known/agent.json`` (or ``/.well-known/agent-card.json``) Agent Card,
validates capabilities and skills, and dispatches typed JSON-RPC 2.0
``tasks/send`` requests with connection reuse, correlation IDs, and retries.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx

from crednexus.agents.a2a_protocol import (
    A2AProtocolMessage,
    A2ATask,
    AgentCard,
    DataPart,
    JsonRpcMethod,
    JsonRpcRequest,
    JsonRpcResponse,
    TaskState,
    TextPart,
)
from crednexus.shared.config import get_settings


class A2ARuntimeClient:
    """HTTP client implementing dynamic Agent Card discovery + JSON-RPC 2.0 task dispatch."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        auth_token: str | None = None,
        max_retries: int = 2,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.a2a_base_url).rstrip("/")
        self.agent_card_path = settings.a2a_agent_card_path
        self.timeout_seconds = float(timeout_seconds or settings.a2a_timeout_seconds)
        self.auth_token = auth_token
        self.max_retries = max_retries

    def _build_headers(self, correlation_id: str) -> dict[str, str]:
        headers = {"X-Correlation-ID": correlation_id}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _resolve_rpc_url(self, card: AgentCard) -> str:
        parsed_card = urlparse(card.url)
        parsed_base = urlparse(self.base_url)
        if self.auth_token and parsed_base.scheme == "https" and parsed_card.scheme != "https":
            raise ValueError("Refusing to send Bearer token over non-HTTPS Agent Card URL.")
        if parsed_card.scheme in ("http", "https") and parsed_card.netloc:
            return card.url
        return f"{self.base_url}{parsed_card.path or '/a2a'}"

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        rpc_req: JsonRpcRequest,
        headers: dict[str, str],
    ) -> JsonRpcResponse:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = await client.post(url, json=rpc_req.model_dump(), headers=headers)
                if resp.status_code in (502, 503, 504) and attempt < self.max_retries:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                resp.raise_for_status()
                rpc_resp = JsonRpcResponse.model_validate(resp.json())
                if rpc_resp.error is not None:
                    raise RuntimeError(f"A2A JSON-RPC error {rpc_resp.error.code}: {rpc_resp.error.message}")
                return rpc_resp
            except httpx.TransportError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise
        raise RuntimeError(f"A2A request failed after retries: {last_exc}")

    async def discover_agent(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        correlation_id: str | None = None,
    ) -> AgentCard:
        """Fetch and validate the Agent Card from the worker at runtime."""
        url = f"{self.base_url}{self.agent_card_path}"
        headers = self._build_headers(correlation_id or f"CORR_{uuid.uuid4().hex[:10].upper()}")
        if client is not None:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return AgentCard.model_validate(resp.json())
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as local_client:
            resp = await local_client.get(url, headers=headers)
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
        correlation_id: str | None = None,
    ) -> tuple[AgentCard, A2ATask]:
        """Discover the worker Agent Card, verify skill support, and execute ``tasks/send``."""
        corr_id = correlation_id or f"CORR_{uuid.uuid4().hex[:10].upper()}"
        headers = self._build_headers(corr_id)

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            card = await self.discover_agent(client=client, correlation_id=corr_id)
            if required_skill_id and not any(s.id == required_skill_id for s in card.skills):
                raise ValueError(f"Worker '{card.name}' does not advertise required skill '{required_skill_id}'.")

            tid = task_id or f"TASK_{uuid.uuid4().hex[:10].upper()}"
            parts: list[TextPart | DataPart] = [DataPart(data=payload)]
            if prompt_text:
                parts.insert(0, TextPart(text=prompt_text))

            user_msg = A2AProtocolMessage(role="user", parts=parts)
            rpc_req = JsonRpcRequest(
                id=f"REQ_{uuid.uuid4().hex[:8].upper()}",
                method=JsonRpcMethod.TASKS_SEND.value,
                params={
                    "id": tid,
                    "sessionId": session_id or f"SESS_{uuid.uuid4().hex[:8].upper()}",
                    "message": user_msg.model_dump(),
                },
            )
            rpc_url = self._resolve_rpc_url(card)
            rpc_resp = await self._post_with_retry(client, rpc_url, rpc_req, headers)
            task = A2ATask.model_validate(rpc_resp.result)

            # Poll tasks/get briefly if worker returned a non-terminal state
            for _ in range(3):
                if task.status.state not in (TaskState.SUBMITTED, TaskState.WORKING):
                    break
                await asyncio.sleep(0.25)
                poll_req = JsonRpcRequest(
                    id=f"REQ_{uuid.uuid4().hex[:8].upper()}",
                    method=JsonRpcMethod.TASKS_GET.value,
                    params={"id": task.id},
                )
                poll_resp = await self._post_with_retry(client, rpc_url, poll_req, headers)
                task = A2ATask.model_validate(poll_resp.result)

            return card, task
