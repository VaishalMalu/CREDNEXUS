# CredNexus Next Execution Plan

## 1. Configure Supabase PostgreSQL
1. Open Supabase Dashboard → **SQL Editor** and run:
   - `migrations/001_crednexus_supabase_schema.sql`
   - `migrations/002_seed_roles_policies_products.sql`
2. Copy `.env.example` to `.env` and set `DATABASE_URL` to your Supabase Session Pooler URI:
   ```env
   DATABASE_URL=postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
   ```
3. Ingest the synthetic dataset idempotently:
   ```powershell
   .\.venv\Scripts\python.exe scripts/ingest_dataset_to_supabase.py --dataset-dir ../dataset/crednexus_datasets --limit-borrowers 100
   ```

## 2. Configure Ollama (`gpt-oss:120b` or Compatible Dev Model)
On a GPU/high-RAM host (or compatible Ollama server):
```bash
ollama pull gpt-oss:120b
ollama run gpt-oss:120b
```
Update `OLLAMA_BASE_URL` and `LLM_PRIMARY_MODEL` in `.env` if pointing to a remote GPU server.

## 3. Run Backend, Frontend, and Tests
```powershell
# Backend API (from crednexus-stage2/)
.\.venv\Scripts\uvicorn.exe apps.api.main:app --reload --port 8000

# Frontend Portal (from crednexus-stage2/apps/web/)
npm run dev

# Full Automated Test Suite (from crednexus-stage2/)
.\.venv\Scripts\pytest.exe -v
```
