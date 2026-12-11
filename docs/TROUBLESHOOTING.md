# Troubleshooting Startup & Runtime Errors — Resolvanta

1. **Backend fails with `Can't connect to MySQL server on '127.0.0.1'`**:
   - Ensure MariaDB (`mariadbd.exe`) is running on `127.0.0.1:3306`.
   - Verify `DB_USER`, `DB_PASSWORD`, and `DB_NAME` in `backend\.env`.
2. **Frontend shows `Failed to fetch` or `500` on `/api/*`**:
   - Confirm FastAPI (`uvicorn`) is running on `http://127.0.0.1:8000/health`.
   - Confirm Next.js rewrites in `frontend/next.config.mjs` target `http://127.0.0.1:8000`.
3. **401 Unauthorized on `/workspace` or API calls**:
   - Ensure you are visiting `http://localhost:5173` (or `http://127.0.0.1:5173`), `SECURE_COOKIES=false` in local `.env`, and Turnstile verification completed.
4. **429 Too Many Requests**:
   - You triggered a rate limiter (e.g., diagnostics or AI quota). Wait for the `Retry-After` duration before retrying.
