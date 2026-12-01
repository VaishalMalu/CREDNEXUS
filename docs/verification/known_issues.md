# CredNexus Known Issues & Environment Limitations

1. **Ollama / `gpt-oss:120b` Not Installed Locally**: `http://localhost:11434/api/tags` timed out; `ollama` and `docker` are not installed on this Windows host. The application cleanly routes to `explicit_fallback` (`deterministic_rules`) and logs the fallback reason in `agent_execution_logs`.
2. **Live Supabase PostgreSQL Connection Not Tested Yet**: No live Supabase `DATABASE_URL` was present in `.env`. All backend E2E tests ran against isolated SQLite (`sqlite+aiosqlite`) using the exact same SQLAlchemy ORM models, while Supabase SQL migrations (`001`, `002`, `003`) were audited and demo bcrypt hashes fixed.
3. **Sarvam Voice & External WebRTC Video Providers**: `SARVAM_API_KEY` is unconfigured, so Voice uses the local EN/TA/HI adapter and Video uses the local consent + checklist + human-review session mechanism.
4. **Litestar 3.0 Deprecation Warnings**: `pytest` emits `LitestarDeprecationWarning` for inferred `db_session` / `data` parameter styles (safe on Litestar 2.25.0; migrate to `Annotated[..., Dependency()]` before Litestar 3.0).
5. **Demonstration Credentials**: Seeded demo users (`officer@crednexus.in`, `borrower@crednexus.in`, `admin@crednexus.in`) share password `CredNexus@2026` — rotate or remove before external deployment.
