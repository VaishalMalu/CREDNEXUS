# CredNexus API Test Report

**Test Runner:** `pytest -v` (Litestar `AsyncTestClient` over ASGI)  
**Database Harness:** Isolated per-test SQLite (`sqlite+aiosqlite`) seeded via `bootstrap_dev.py`  

| Endpoint | Method | Valid Input | Invalid / Unauthorized Input |
|---|---|---|---|
| `/api/v1/health` | `GET` | `200 OK` | N/A |
| `/api/v1/auth/login` | `POST` | `201 Created` (Officer, Borrower, Admin) | `401 Unauthorized` (bad password) |
| `/api/v1/applications/` | `GET` | `200 OK` (paginated) | `401 Unauthorized` (no token) |
| `/api/v1/applications/` | `POST` | `201 Created` | Validated via Pydantic |
| `/api/v1/applications/products` | `GET` | `200 OK` | `401 Unauthorized` |
| `/api/v1/documents/upload` | `POST` | `201 Created` (`is_duplicate` tracked) | `422` on empty file |
| `/api/v1/underwriting/cases/{id}` | `GET` | `200 OK` | `404` / `403` |
| `/api/v1/underwriting/cases/{id}/run` | `POST` | `201 Created` (Full & Delta) | `403 Forbidden` (Borrower role) |
| `/api/v1/underwriting/cases/{id}/evidence-gaps` | `POST` | `201 Created` | `403 Forbidden` (Borrower role) |
| `/api/v1/underwriting/cases/{id}/simulate` | `POST` | `201 Created` | `403 Forbidden` (Borrower role) |
| `/api/v1/underwriting/cases/{id}/decision` | `POST` | `201 Created` + Mock Ledger ID | `403 Forbidden` (Borrower role) |
| `/api/v1/underwriting/cases/{id}/cam/pdf` | `GET` | `200 OK` (`%PDF` header verified) | `404` if not generated |
| `/api/v1/voice/interact` | `POST` | `201 Created` (Tamil `ta` tested) | `401 Unauthorized` |
| `/api/v1/video/sessions` & `/review` | `POST` | `201 Created` (`VERIFIED_BY_OFFICER`) | `403 Forbidden` on borrower review |
| `/api/v1/admin/policies`, `/monitoring`, `/audit-logs`, `/users` | `GET`/`PUT` | `200 OK` (Admin) | `403 Forbidden` (Borrower role) |
