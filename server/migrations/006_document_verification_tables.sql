-- ============================================================================
-- CredNexus Document Verification Agent (Agno + FastAPI + Supabase)
-- Migration 001: Verification Results, Issues, Human Review Queue & Audit Chain
-- Safe to run multiple times (idempotent) in the Supabase SQL Editor.
-- Compatible with existing CredNexus migrations 001-005 (case_id / borrower_id).
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Top-level verification run record (idempotent per idempotency_key)
CREATE TABLE IF NOT EXISTS document_verification_runs (
    verification_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    ruleset_version TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('PASS', 'FAIL', 'MANUAL_REVIEW')),
    financial_analysis_ready BOOLEAN NOT NULL DEFAULT FALSE,
    readiness_reason TEXT NOT NULL,
    overall_confidence NUMERIC(5, 4) NOT NULL DEFAULT 0.0,
    total_documents INTEGER NOT NULL DEFAULT 0,
    valid_documents INTEGER NOT NULL DEFAULT 0,
    issue_counts JSONB NOT NULL DEFAULT '{}'::jsonb,
    document_summaries JSONB NOT NULL DEFAULT '[]'::jsonb,
    completeness_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    cross_document_checks JSONB NOT NULL DEFAULT '[]'::jsonb,
    llm_reasoning_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    handoff_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    external_verification_notice TEXT NOT NULL,
    source_snapshot_hash TEXT NOT NULL,
    deterministic_lock_verified BOOLEAN NOT NULL DEFAULT TRUE,
    llm_provider TEXT,
    llm_model TEXT,
    llm_fallback_used BOOLEAN NOT NULL DEFAULT FALSE,
    llm_fallback_reason TEXT,
    duration_ms BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Granular verification issues (LOW / MEDIUM / HIGH / CRITICAL)
CREATE TABLE IF NOT EXISTS document_verification_issues (
    issue_id TEXT PRIMARY KEY,
    verification_id TEXT NOT NULL REFERENCES document_verification_runs(verification_id) ON DELETE CASCADE,
    application_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    document_id TEXT,
    related_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    field_name TEXT,
    expected_value TEXT,
    observed_value TEXT,
    message TEXT NOT NULL,
    is_deterministic BOOLEAN NOT NULL DEFAULT TRUE,
    requires_human_review BOOLEAN NOT NULL DEFAULT FALSE,
    llm_analysis TEXT,
    recommended_action TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'WAIVED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Human-in-the-loop review queue for uncertain / ambiguous fields
CREATE TABLE IF NOT EXISTS document_human_review_queue (
    review_id TEXT PRIMARY KEY,
    verification_id TEXT NOT NULL REFERENCES document_verification_runs(verification_id) ON DELETE CASCADE,
    application_id TEXT NOT NULL,
    document_id TEXT,
    field_name TEXT NOT NULL,
    extracted_value TEXT,
    ocr_confidence NUMERIC(5, 4),
    reason TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    suggested_action TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW' CHECK (
        review_status IN ('PENDING_REVIEW', 'APPROVED', 'CORRECTED', 'REJECTED', 'ESCALATED')
    ),
    reviewer_id TEXT,
    reviewer_notes TEXT,
    resolved_value TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMPTZ
);

-- 4. Tamper-evident hash-chained audit trail for verification events
CREATE TABLE IF NOT EXISTS document_verification_audit_logs (
    event_id TEXT PRIMARY KEY,
    verification_id TEXT,
    application_id TEXT NOT NULL,
    borrower_id TEXT,
    event_ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_ref TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    payload_hash TEXT NOT NULL,
    prev_event_hash TEXT,
    event_hash TEXT NOT NULL
);

-- Indexes for fast operational queries
CREATE INDEX IF NOT EXISTS ix_doc_verify_runs_app_ts
    ON document_verification_runs (application_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_doc_verify_runs_decision
    ON document_verification_runs (decision, financial_analysis_ready);
CREATE INDEX IF NOT EXISTS ix_doc_verify_issues_app_sev
    ON document_verification_issues (application_id, severity, status);
CREATE INDEX IF NOT EXISTS ix_doc_verify_issues_run
    ON document_verification_issues (verification_id);
CREATE INDEX IF NOT EXISTS ix_doc_review_queue_status
    ON document_human_review_queue (review_status, severity, created_at ASC);
CREATE INDEX IF NOT EXISTS ix_doc_review_queue_app
    ON document_human_review_queue (application_id);
CREATE INDEX IF NOT EXISTS ix_doc_verify_audit_app_ts
    ON document_verification_audit_logs (application_id, event_ts ASC);

-- 5. Enable Row Level Security (backend uses SUPABASE_SERVICE_ROLE_KEY, which bypasses RLS).
--    Blocks direct access from anon/authenticated client keys unless explicit policies are added.
ALTER TABLE document_verification_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_verification_issues ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_human_review_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_verification_audit_logs ENABLE ROW LEVEL SECURITY;
