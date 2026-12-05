"""Official Agent2Agent (A2A) Protocol Models & Task Store.

Implements A2A Agent Card discovery, JSON-RPC 2.0 request/response envelopes,
task lifecycle states (submitted -> working -> completed | failed | canceled),
and structured Artifact generation backed by CredNexus's underwriting engine.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class TaskState(StrEnum):
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


class JsonRpcMethod(StrEnum):
    TASKS_SEND = "tasks/send"
    MESSAGE_SEND = "message/send"
    TASKS_GET = "tasks/get"
    TASKS_CANCEL = "tasks/cancel"


class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class DataPart(BaseModel):
    type: Literal["data"] = "data"
    data: dict[str, Any]


A2APart = TextPart | DataPart


class A2AProtocolMessage(BaseModel):
    role: Literal["user", "agent"]
    parts: list[A2APart]
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskStatus(BaseModel):
    state: TaskState
    message: A2AProtocolMessage | None = None
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class Artifact(BaseModel):
    artifactId: str = Field(default_factory=lambda: f"ART_{uuid.uuid4().hex[:10].upper()}")
    name: str
    description: str | None = None
    parts: list[A2APart]
    metadata: dict[str, Any] = Field(default_factory=dict)


class A2ATask(BaseModel):
    id: str
    sessionId: str | None = None
    status: TaskStatus
    history: list[TaskStatus] = Field(default_factory=list)
    artifacts: list[Artifact] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)
    inputModes: list[str] = Field(default_factory=lambda: ["application/json", "text/plain"])
    outputModes: list[str] = Field(default_factory=lambda: ["application/json", "text/plain"])


class AgentCapabilities(BaseModel):
    streaming: bool = True
    pushNotifications: bool = False
    stateTransitionHistory: bool = True


class AgentCard(BaseModel):
    name: str
    description: str
    url: str
    version: str
    protocolVersion: str = "0.2.5"
    capabilities: AgentCapabilities = Field(default_factory=AgentCapabilities)
    defaultInputModes: list[str] = Field(default_factory=lambda: ["application/json", "text/plain"])
    defaultOutputModes: list[str] = Field(default_factory=lambda: ["application/json", "text/plain"])
    skills: list[AgentSkill] = Field(default_factory=list)


class JsonRpcRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class JsonRpcError(BaseModel):
    code: int
    message: str
    data: Any | None = None


class JsonRpcResponse(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    result: Any | None = None
    error: JsonRpcError | None = None


class A2ATaskStore:
    """In-process A2A task registry preserving full state transition history."""

    def __init__(self) -> None:
        self._tasks: dict[str, A2ATask] = {}

    def create(self, task_id: str, session_id: str | None = None, user_msg: A2AProtocolMessage | None = None) -> A2ATask:
        initial = TaskStatus(state=TaskState.SUBMITTED, message=user_msg)
        task = A2ATask(
            id=task_id,
            sessionId=session_id,
            status=initial,
            history=[initial],
        )
        self._tasks[task_id] = task
        return task

    def transition(
        self,
        task_id: str,
        state: TaskState,
        message: A2AProtocolMessage | None = None,
        artifacts: list[Artifact] | None = None,
    ) -> A2ATask:
        task = self._tasks[task_id]
        status = TaskStatus(state=state, message=message)
        task.status = status
        task.history.append(status)
        if artifacts:
            task.artifacts.extend(artifacts)
        return task

    def get(self, task_id: str) -> A2ATask | None:
        return self._tasks.get(task_id)


GLOBAL_A2A_TASK_STORE = A2ATaskStore()
