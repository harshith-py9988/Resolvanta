# Changelog — Resolvanta

## v2.0.0 — Secure Workspace Entry, Next.js Migration & Public Diagnostics
- **Secure Workspace Entry**: Added Cloudflare Turnstile verification (`POST /api/guest/session`) with atomic replay prevention, 5-minute token expiry, hostname/action checks, and fail-closed production defaults.
- **Next.js App Router Frontend**: Migrated the frontend to Next.js 16.5.1 with same-origin `/api/*` and `/health` rewrites to FastAPI, grouped workspace navigation, command palette, skeleton loading, and mobile-responsive drawer.
- **Backend Modernization**: Upgraded FastAPI, SQLAlchemy, Alembic, Pydantic, HTTPX, and Uvicorn; added `/health/ready`, `X-Request-ID` correlation, and bounded pagination.
- **Public Website Diagnostics**: Replaced the fixed domain list with a public-only destination policy (SSRF, DNS-rebinding, and private-IP blocking), isolated worker probe execution, and 3-tier access control (`guest_passive`, `guest_challenged`, `authorized`).
- **Service Operations & AI**: Added Problem/Change management, fictional IT asset register, service dependency map, workflow rules, observability, and transparent Resolve AI provider/fallback status (Local KB, OpenRouter free-tier, Gemini free-tier).
- **Language & Privacy**: Rewrote public copy in simple, professional Indian English and kept private practice materials strictly outside the public repository.
