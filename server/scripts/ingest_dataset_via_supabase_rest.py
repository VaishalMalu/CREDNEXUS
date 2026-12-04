"""Idempotent dataset ingestion into Supabase via PostgREST HTTPS API.

Requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env, and requires
migrations/001_crednexus_supabase_schema.sql and 002_seed_roles_policies_products.sql
to be executed first in the Supabase SQL Editor.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv

TABLE_ORDER = [
    ("borrowers.csv", "borrowers"),
    ("historical_cases.csv", "historical_cases"),
    ("udyam_records.csv", "udyam_records"),
    ("kyc_records.csv", "kyc_records"),
    ("bureau_records.csv", "bureau_records"),
    ("gst_returns.csv", "gst_returns"),
    ("itr_records.csv", "itr_records"),
    ("financial_statements.csv", "financial_statements"),
    ("lending_policies.csv", "lending_policies"),
    ("evidence_repository.csv", "evidence_repository"),
    ("policy_evaluation_fixtures.csv", "policy_evaluation_fixtures"),
    ("agent_execution_logs.csv", "agent_execution_logs"),
    ("audit_trail.csv", "audit_trail"),
    ("mock_ledger.csv", "mock_ledger"),
    ("bank_transactions.csv", "bank_transactions"),
]

INT_COLUMNS = {
    "owner_age",
    "nic_division",
    "employees",
    "requested_tenure_months",
    "tenure_months",
    "credit_committee_required",
    "manual_turnaround_days",
    "rework_loops",
    "rework_loop",
    "loop_no",
    "active_credit_facilities",
    "max_dpd_12m",
    "dpd30_count_12m",
    "dpd60_count_12m",
    "dpd90_count_12m",
    "enquiries_6m",
    "written_off_flag",
    "settled_flag",
    "suit_filed_flag",
    "oldest_account_age_months",
    "voice_consent_captured",
    "pep_flag",
    "adverse_media_flag",
    "delay_days",
    "late_fee_inr",
    "presumptive_44ad",
    "tax_audit_applicable",
    "filed_by_due_date",
    "is_cheque_return",
    "page_count",
    "extracted_fields_count",
    "duration_ms",
    "retry_count",
    "tokens_in",
    "tokens_out",
    "tool_calls",
    "dpd",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def coerce_cell(col: str, val: str) -> str | int | None:
    if val == "" or val is None:
        return None
    if col in INT_COLUMNS:
        return int(float(val))
    return val


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "dataset" / "crednexus_datasets",
    )
    parser.add_argument("--limit-borrowers", type=int, default=50)
    args = parser.parse_args()

    supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not supabase_url or not service_key:
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates,return=minimal",
    }

    allowed: set[str] | None = None
    if args.limit_borrowers > 0:
        with (args.dataset_dir / "borrowers.csv").open("r", encoding="utf-8") as f:
            allowed = {row["borrower_id"] for _, row in zip(range(args.limit_borrowers), csv.DictReader(f))}

    with httpx.Client(timeout=30.0) as client:
        for fname, table in TABLE_ORDER:
            path = args.dataset_dir / fname
            if not path.exists():
                continue
            fhash = sha256_file(path)
            chk = client.get(
                f"{supabase_url}/rest/v1/dataset_import_runs",
                headers=headers,
                params={"source_file": f"eq.{fname}", "file_sha256": f"eq.{fhash}", "select": "import_id"},
            )
            if chk.status_code == 200 and chk.json():
                print(f"[SKIP] {fname} already imported")
                continue

            with path.open("r", encoding="utf-8") as f:
                rows = []
                for row in csv.DictReader(f):
                    if allowed and "borrower_id" in row and row["borrower_id"] not in allowed:
                        continue
                    rows.append({k: coerce_cell(k, v) for k, v in row.items()})

            for i in range(0, len(rows), 500):
                resp = client.post(f"{supabase_url}/rest/v1/{table}", headers=headers, json=rows[i : i + 500])
                if resp.status_code not in (200, 201, 204):
                    raise RuntimeError(f"Failed inserting into {table}: {resp.status_code} {resp.text}")

            client.post(
                f"{supabase_url}/rest/v1/dataset_import_runs",
                headers=headers,
                json={
                    "import_id": f"IMP_{uuid.uuid4().hex[:12].upper()}",
                    "source_file": fname,
                    "file_sha256": fhash,
                    "rows_read": len(rows),
                    "rows_inserted": len(rows),
                    "rows_skipped_duplicate": 0,
                    "status": "COMPLETED",
                },
            )
            print(f"[OK] {fname} -> {table}: {len(rows)} rows")


if __name__ == "__main__":
    main()
