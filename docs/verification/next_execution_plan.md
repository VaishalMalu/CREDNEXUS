# CredNexus Next Execution Plan

## 1. Configure Supabase PostgreSQL
1. Open Supabase Dashboard → **SQL Editor** and run:
   - `server/migrations/001_crednexus_supabase_schema.sql`
   - `server/migrations/002_seed_roles_policies_products.sql`
2. Copy `.env.example` to `.env` and set `DATABASE_URL` to your Supabase Session Pooler URI:
   ```env
   DATABASE_URL=postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
   ```
3. Ingest the synthetic dataset idempotently:
   ```powershell
   cd server
   ..\.venv\Scripts\python.exe scripts/ingest_dataset_to_supabase.py --dataset-dir ../../dataset/crednexus_datasets --limit-borrowers 100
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
# Backend API (from server/)
..\.venv\Scripts\uvicorn.exe api.main:app --reload --port 8000

# Frontend Portal (from client/)
npm run dev

# Full Automated Test Suite (from server/)
..\.venv\Scripts\pytest.exe -v
```
