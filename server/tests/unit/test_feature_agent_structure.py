"""Architectural tests verifying the refactored server layout and standardized contracts."""

from __future__ import annotations

from pathlib import Path

from agents import (
    CashFlowAnalysisAgent,
    CashFlowToolkit,
    DocVerifyAgent,
    build_cashflow_agent,
    build_doc_verify_agent,
)
from agents.doc_verify.tools import DocumentVerificationToolkit
from infrastructure.security import default_agent_guardrails
from orchestration import (
    AGNO_AVAILABLE,
    ALL_AGENT_NAMES,
    PIPELINE_ORDER,
    BaseUnderwritingAgent,
    MasterUnderwritingOrchestrator,
    build_underwriting_team,
    build_underwriting_workflow,
)


def test_server_layout_and_consolidated_packages() -> None:
    src_root = Path(__file__).resolve().parents[2] / "src"
    agents_root = src_root / "agents"
    orch_root = src_root / "orchestration"
    infra_root = src_root / "infrastructure"

    # Legacy duplicate dirs removed
    assert not (src_root / "shared").exists()
    assert not (src_root / "database").exists()
    assert not (agents_root / "core").exists()
    assert not (agents_root / "orchestrator.py").exists()

    # Single entrypoint & config
    assert (src_root / "config.py").is_file()
    assert (src_root / "main.py").is_file()

    # Consolidated orchestration layer
    for fname in (
        "__init__.py",
        "base.py",
        "contract.py",
        "memory.py",
        "models.py",
        "orchestrator.py",
        "tool_registry.py",
    ):
        assert (orch_root / fname).is_file()

    for proto_file in ("__init__.py", "a2a_protocol.py", "utcp_client.py"):
        assert (orch_root / "protocols" / proto_file).is_file()

    # Consolidated database & security layers
    assert (infra_root / "database" / "supabase.py").is_file()
    assert (infra_root / "database" / "doc_verify_store.py").is_file()
    assert (infra_root / "security" / "guardrails.py").is_file()
    assert (infra_root / "security" / "__init__.py").is_file()

    # Active specialist agents follow standardized workflow-driven layout
    for agent_name in ("doc_verify", "cashflow_analysis"):
        agent_dir = agents_root / agent_name
        for fname in (
            "__init__.py",
            "agent.py",
            "workflow.py",
            "prompts.py",
            "schemas.py",
            "tools.py",
            "rules.yaml",
            "rules.py",
        ):
            assert (agent_dir / fname).is_file(), f"Missing {agent_name}/{fname}"

        steps_dir = agent_dir / "steps"
        assert steps_dir.is_dir(), f"Missing {agent_name}/steps/"
        for step_file in (
            "__init__.py",
            "security.py",
            "deterministic.py",
            "reasoning.py",
            "finalization.py",
        ):
            assert (steps_dir / step_file).is_file(), f"Missing {agent_name}/steps/{step_file}"

        # Keep agent.py and workflow.py concise and readable
        assert len((agent_dir / "agent.py").read_text(encoding="utf-8").splitlines()) <= 320
        assert len((agent_dir / "workflow.py").read_text(encoding="utf-8").splitlines()) <= 220

    # Monolithic legacy files removed
    assert not (agents_root / "doc_verify" / "validators.py").exists()
    assert not (agents_root / "cashflow_analysis" / "transaction_analyzer.py").exists()


def test_standardized_agent_contracts_and_agno_wiring() -> None:
    assert PIPELINE_ORDER == ["doc_verify_agent", "cashflow_agent"]
    assert ALL_AGENT_NAMES == ["doc_verify_agent", "cashflow_agent"]

    assert issubclass(DocVerifyAgent, BaseUnderwritingAgent)
    assert issubclass(CashFlowAnalysisAgent, BaseUnderwritingAgent)
    assert build_doc_verify_agent is not None
    assert build_cashflow_agent is not None

    for tk in (DocumentVerificationToolkit(), CashFlowToolkit()):
        assert tk.name
        assert len(tk.tools) >= 1

    orch = MasterUnderwritingOrchestrator()
    assert list(orch.agents.keys()) == ["doc_verify_agent", "cashflow_agent"]
    assert list(orch.all_agents.keys()) == ["doc_verify_agent", "cashflow_agent"]

    if AGNO_AVAILABLE:
        assert len(default_agent_guardrails()) == 2
        assert orch.agno_team is not None
        assert len(orch.agno_team.members) == 2
        assert orch.agno_workflow is not None
        assert len(orch.agno_workflow.steps) == 2
        assert build_underwriting_team(orch.all_agents) is not None
        assert build_underwriting_workflow(orch.agents) is not None
