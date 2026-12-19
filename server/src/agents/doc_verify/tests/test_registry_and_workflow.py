"""Tests for dynamic AgentRegistry discovery and multi-agent Agno workflow orchestration."""

from __future__ import annotations

import pytest

from agents.registry import AgentRegistry
from shared.contracts.plugin import AgentPluginSpec
from workflows.underwriting import build_multi_agent_workflow


def test_registry_discovers_doc_verify_plugin():
    reg = AgentRegistry()
    specs = reg.discover()
    names = [s.name for s in specs]
    assert "doc_verify" in names
    doc_spec = reg.get("doc_verify")
    assert doc_spec is not None
    assert doc_spec.route_prefix == "/agents/doc-verify"
    assert doc_spec.build_router is not None
    assert doc_spec.run is not None


def test_registry_topological_ordering_and_cycle_detection():
    reg = AgentRegistry()
    reg.register(
        AgentPluginSpec(
            name="risk_assessment",
            version="1.0.0",
            description="risk",
            route_prefix="/agents/risk",
            depends_on=("financial_analysis",),
        )
    )
    reg.register(
        AgentPluginSpec(
            name="financial_analysis",
            version="1.0.0",
            description="fin",
            route_prefix="/agents/fin",
            depends_on=("doc_verify",),
        )
    )
    reg.register(
        AgentPluginSpec(
            name="doc_verify",
            version="1.0.0",
            description="doc",
            route_prefix="/agents/doc-verify",
            depends_on=(),
        )
    )
    order = [s.name for s in reg.execution_order()]
    assert order == ["doc_verify", "financial_analysis", "risk_assessment"]

    cyc = AgentRegistry()
    cyc.register(AgentPluginSpec(name="a", version="1", description="a", route_prefix="/a", depends_on=("b",)))
    cyc.register(AgentPluginSpec(name="b", version="1", description="b", route_prefix="/b", depends_on=("a",)))
    with pytest.raises(ValueError, match="Circular agent dependency"):
        cyc.execution_order()


@pytest.mark.asyncio
async def test_multi_agent_workflow_gates_downstream_agent():
    called: list[str] = []

    async def fake_doc_verify(application_id: str):
        called.append("doc_verify")
        return {"application_id": application_id, "financial_analysis_ready": False}

    async def fake_financial_analysis(application_id: str):
        called.append("financial_analysis")
        return {"application_id": application_id, "dscr": 1.4}

    reg = AgentRegistry()
    reg.register(
        AgentPluginSpec(
            name="doc_verify",
            version="1.0.0",
            description="doc verify",
            route_prefix="/agents/doc-verify",
            run=fake_doc_verify,
        )
    )
    reg.register(
        AgentPluginSpec(
            name="financial_analysis",
            version="1.0.0",
            description="financial analysis",
            route_prefix="/agents/financial-analysis",
            depends_on=("doc_verify",),
            run=fake_financial_analysis,
        )
    )
    wf = build_multi_agent_workflow(registry=reg)
    await wf.arun(input={"application_id": "APP_GATE_1"})
    assert called == ["doc_verify"]
