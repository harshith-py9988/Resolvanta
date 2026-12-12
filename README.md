# Resolvanta — IT Service Desk, Incident Management & Live Diagnostics

**Resolvanta (v2.0.0)** is a local-first, privacy-focused IT Service Desk, Incident Management, Public Website Diagnostics, Knowledge Base, and SLA Analytics platform built with **Next.js (App Router)**, **FastAPI**, and **MariaDB/SQLite**.

## Key Features
- **Login-Free Guest Workspace**: Visitors launch `/workspace` through a **Cloudflare Turnstile** security check and get an isolated anonymous guest session with `HttpOnly` cookies and `X-CSRF-Token` protection.
- **Incident Management**: Full lifecycle (`Open -> Assigned -> In Progress -> Waiting for user -> Resolved -> Closed`, plus `Reopen`), `Impact x Urgency` priority matrix, SLA pause/breach tracking, escalation levels (`L1/L2/L3`), and formula-safe CSV export.
- **Public Website Diagnostics**: Read-only DNS, HTTP, TLS certificate, and redirect checks on validated public websites inside an isolated worker (`10s` timeout, `1 MB` limit, `5` redirects max) with SSRF, DNS-rebinding, and private-IP blocking.
- **Resolve AI & Knowledge Base**: Searchable Windows, Linux, and Networking troubleshooting guides, log analysis with secret redaction, and AI-assisted triage using Local KB by default, with optional OpenRouter or Google Gemini free-tier integration.
- **Service Operations & Analytics**: Problem and change tracking, fictional IT asset inventory, service dependency map, workflow rules, observability, and SQL-backed SLA metrics.

## Tech Stack
- **Frontend**: Next.js 16.5.1 (App Router, JavaScript/JSX), React 18, custom dark-theme CSS.
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic, HTTPX.
- **Database**: MariaDB / MySQL (local) or SQLite (isolated tests).

## Quick Start & Reproducible Tests
See [docs/SETUP.md](docs/SETUP.md) for local setup, database migrations, environment configuration, and test commands.

## Security & Privacy
- See [docs/SECURITY.md](docs/SECURITY.md) and [docs/SECURITY_NOTES.md](docs/SECURITY_NOTES.md) for threat controls, SSRF/CSRF protections, and Turnstile fail-closed defaults.
- Visitors do not create accounts or submit personal details. API keys stay strictly on the backend.

## Known Limitations
- **External AI & Cloudflare Turnstile**: Live OpenRouter, Gemini, and Cloudflare Siteverify calls require your own API keys in `backend/.env` (localhost uses Cloudflare's official test keys by default).
- **Browser Check**: Full headless browser checks require Playwright; when not installed, Resolvanta falls back to safe HTTP asset checks.
- **React 18 Notice**: Next.js 16.5.1 logs a deprecation notice for React 18 during builds; upgrading to React 19 is planned for a future release.

## Author & License
Built by **Harshith**. Licensed under the [MIT License](LICENSE) (`© 2026 Harshith`).
