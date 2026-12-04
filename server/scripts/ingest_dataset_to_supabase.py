"""Idempotent, provenance-tracked dataset ingestion pipeline for Supabase PostgreSQL.

Usage:
    python scripts/ingest_dataset_to_supabase.py --dataset-dir ../dataset/crednexus_datasets --limit-borrowers 100

Set DATABASE_URL in .env or environment (use standard postgresql:// or postgresql+asyncpg://).
Never overwrites original source CSVs; records SHA-256 file provenance in dataset_import_runs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import uuid
from pathlib import Path

import psycopg
from dotenv import load_dotenv


TABLE_LOAD_ORDER: list[tuple[str, str]] = [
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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_dsn(database_url: str) -> str:
    return database_url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )


def ingest_csv_table(
    conn: psycopg.Connection,
    csv_path: Path,
    table_name: str,
    allowed_borrowers: set[str] | None = None,
) -> tuple[int, int]:
    file_hash = sha256_file(csv_path)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT status FROM dataset_import_runs WHERE source_file = %s AND file_sha256 = %s",
            (csv_path.name, file_hash),
        )
        if cur.fetchone():
            print(f"[SKIP] {csv_path.name} already imported (sha256={file_hash[:12]})")
            return 0, 0

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        rows = []
        for row in reader:
            if allowed_borrowers and "borrower_id" in row and row["borrower_id"] not in allowed_borrowers:
                continue
            rows.append([None if row[c] == "" else row[c] for c in columns])

    if not rows:
        return 0, 0

    col_list = ", ".join(columns)
    placeholders = ", ".join(["%s"] * len(columns))
    insert_sql = f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"

    inserted = 0
    batch_size = 2000
    with conn.cursor() as cur:
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            cur.executemany(insert_sql, batch)
            inserted += len(batch)

        cur.execute(
            """
            INSERT INTO dataset_import_runs
                (import_id, source_file, file_sha256, rows_read, rows_inserted, rows_skipped_duplicate, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_file, file_sha256) DO NOTHING
            """,
            (
                f"IMP_{uuid.uuid4().hex[:12].upper()}",
                csv_path.name,
                file_hash,
                len(rows),
                inserted,
                max(0, len(rows) - inserted),
                "COMPLETED",
            ),
        )
    conn.commit()
    print(f"[OK] {csv_path.name} -> {table_name}: {len(rows)} rows processed")
    return len(rows), inserted


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Ingest CredNexus CSV datasets into Supabase PostgreSQL")
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "dataset" / "crednexus_datasets",
    )
    parser.add_argument("--limit-borrowers", type=int, default=0, help="0 = load all 1000 borrowers")
    args = parser.parse_args()

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise SystemExit("DATABASE_URL environment variable is required.")

    dsn = normalize_dsn(db_url)
    allowed_borrowers: set[str] | None = None
    if args.limit_borrowers > 0:
        borrowers_csv = args.dataset_dir / "borrowers.csv"
        with borrowers_csv.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            allowed_borrowers = {row["borrower_id"] for _, row in zip(range(args.limit_borrowers), reader)}
        print(f"Filtering ingestion to {len(allowed_borrowers)} borrowers")

    with psycopg.connect(dsn) as conn:
        for filename, table_name in TABLE_LOAD_ORDER:
            path = args.dataset_dir / filename
            if path.exists():
                ingest_csv_table(conn, path, table_name, allowed_borrowers)
            else:
                print(f"[WARN] Missing dataset file: {path}")

        # Sync loan_applications and businesses from loaded historical_cases
        sync_sql = Path(__file__).resolve().parents[1] / "migrations" / "003_supabase_dataset_load.sql"
        if sync_sql.exists():
            sql_text = sync_sql.read_text(encoding="utf-8")
            # Run only INSERT statements from 003
            for stmt in sql_text.split(";"):
                s = stmt.strip()
                if s.upper().startswith("INSERT INTO"):
                    conn.execute(s)
            conn.commit()
            print("[OK] Synchronized loan_applications and businesses tables.")


if __name__ == "__main__":
    main()
