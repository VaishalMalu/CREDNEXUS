"""Document Verification Agent (`src/agents/doc_verify/`)."""

from agents.doc_verify.agent import (
    build_doc_verify_agent,
    get_default_rules,
    load_rules,
    resolve_review_item,
    run_verification_workflow,
    verify_application,
)

AGENT_NAME = "doc_verify"
AGENT_VERSION = "1.0.0"

__all__ = [
    "AGENT_NAME",
    "AGENT_VERSION",
    "build_doc_verify_agent",
    "get_default_rules",
    "load_rules",
    "resolve_review_item",
    "run_verification_workflow",
    "verify_application",
]
