-- Preserve fields captured from the PNB MSME Loan Application sections 1-22.
-- Run this migration once against an existing PostgreSQL/Supabase database.
ALTER TABLE loan_applications
    ADD COLUMN IF NOT EXISTS application_details JSONB NOT NULL DEFAULT '{}'::jsonb;
