"""Multi-agent Agno 3.3 Underwriting Workflow orchestrating registered agents."""

from __future__ import annotations

from typing import Any

from agno.workflow import Step, StepInput, StepOutput, Workflow

from agents.registry import AgentRegistry, get_agent_registry


def build_multi_agent_workflow(
    *,
    registry: AgentRegistry | None = None,
    agent_names: list[str] | None = None,
    name: str = "CredNexusMultiAgentUnderwritingWorkflow",
) -> Workflow:
    """Assemble an Agno `Workflow` dynamically from registered `AgentPluginSpec` entries.

    Adding a new agent under `src/agents/<name>/` with `AGENT_SPEC` (and optional
    `depends_on=("doc_verify",)`) automatically integrates it into this pipeline
    in topological order with zero restructuring.
    """
    reg = registry or get_agent_registry()
    specs = reg.execution_order(subset=agent_names)

    steps: list[Step] = []
    for spec in specs:
        if spec.run is None:
            continue

        async def _executor(
            step_input: StepInput,
            *,
            _spec=spec,
        ) -> StepOutput:
            payload = step_input.input if isinstance(step_input.input, dict) else {}
            application_id = str(payload.get("application_id") or "")
            if not application_id:
                return StepOutput(success=False, error="Missing `application_id` in workflow input.")

            # Downstream gate: if doc_verify ran and blocked Financial Analysis, halt gracefully
            prev = step_input.previous_step_outputs or {}
            doc_out = prev.get("doc_verify")
            if (
                _spec.name != "doc_verify"
                and "doc_verify" in _spec.depends_on
                and doc_out is not None
                and isinstance(doc_out.content, dict)
                and doc_out.content.get("financial_analysis_ready") is False
            ):
                return StepOutput(
                    step_name=_spec.name,
                    content={
                        "skipped": True,
                        "reason": "Blocked by doc_verify readiness gate.",
                    },
                    stop=True,
                )

            result = await _spec.run(application_id=application_id)
            serialized = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
            return StepOutput(step_name=_spec.name, content=serialized)

        steps.append(
            Step(
                name=spec.name,
                executor=_executor,
                description=spec.description,
            )
        )

    return Workflow(
        name=name,
        description="Dynamic multi-agent MSME loan underwriting workflow powered by Agno.",
        telemetry=False,
        steps=steps,
    )


async def run_underwriting_workflow(
    application_id: str,
    *,
    registry: AgentRegistry | None = None,
    agent_names: list[str] | None = None,
) -> dict[str, Any]:
    """Execute the dynamic multi-agent underwriting workflow for `application_id`."""
    workflow = build_multi_agent_workflow(registry=registry, agent_names=agent_names)
    run_output = await workflow.arun(input={"application_id": application_id})
    return {
        "application_id": application_id,
        "workflow_name": workflow.name,
        "status": str(getattr(run_output, "status", "COMPLETED")),
        "content": getattr(run_output, "content", None),
    }
