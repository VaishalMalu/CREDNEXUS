-- Migration 005: PaddleOCR-VL-1.6 Document Intelligence Provenance & Extraction Persistence
-- Safe to run multiple times (idempotent) in Supabase SQL Editor.

ALTER TABLE IF EXISTS documents
    ADD COLUMN IF NOT EXISTS detected_doc_type VARCHAR(64),
    ADD COLUMN IF NOT EXISTS ocr_engine VARCHAR(64) DEFAULT 'paddleocr_vl',
    ADD COLUMN IF NOT EXISTS model_version VARCHAR(32) DEFAULT 'v1.6',
    ADD COLUMN IF NOT EXISTS processing_time_ms DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS fallback_used BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS fallback_reason TEXT,
    ADD COLUMN IF NOT EXISTS error_message TEXT,
    ADD COLUMN IF NOT EXISTS extracted_payload JSONB DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS validation_results JSONB DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

CREATE TABLE IF NOT EXISTS document_field_evidence (
    evidence_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id VARCHAR(64) NOT NULL,
    file_checksum VARCHAR(128) NOT NULL,
    field_name VARCHAR(128) NOT NULL,
    original_text TEXT,
    normalized_value JSONB,
    page_number INTEGER NOT NULL DEFAULT 1,
    bbox JSONB,
    polygon JSONB,
    ocr_engine VARCHAR(64) NOT NULL,
    model_version VARCHAR(32) NOT NULL,
    field_confidence DOUBLE PRECISION,
    validation_status VARCHAR(32) NOT NULL DEFAULT 'NOT_VERIFIED',
    missing_reason TEXT,
    extraction_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_doc_field_evidence_doc_id
    ON document_field_evidence (document_id);

CREATE INDEX IF NOT EXISTS idx_documents_case_status
    ON documents (case_id, processing_status);
