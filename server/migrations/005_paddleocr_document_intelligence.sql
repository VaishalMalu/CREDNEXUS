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

-- Supabase Storage Bucket & Policies for Borrower Documents (private bucket)
INSERT INTO storage.buckets (id, name, public)
VALUES ('crednexus-documents', 'crednexus-documents', false)
ON CONFLICT (id) DO NOTHING;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'Authenticated users can upload crednexus documents'
    ) THEN
        CREATE POLICY "Authenticated users can upload crednexus documents"
        ON storage.objects FOR INSERT TO authenticated
        WITH CHECK (bucket_id = 'crednexus-documents');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'Authenticated users can read crednexus documents'
    ) THEN
        CREATE POLICY "Authenticated users can read crednexus documents"
        ON storage.objects FOR SELECT TO authenticated
        USING (bucket_id = 'crednexus-documents');
    END IF;
END $$;
