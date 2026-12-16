# Changelog — Resolvanta

## v1.0.1 — Speed, Copy & Trust Links Update (2026-12-16)
- **Performance**: Batch-seeded 26 guest tickets in one transaction (`604ms -> 341ms`), removed live OpenRouter catalog fetching from `get_command_center` (`1630ms -> 31ms`), and reused Turnstile `httpx.Client` (`2282ms -> 403ms` total guest entry).
- **Copy & Footer**: Updated sample ticket (`INC-2026-0001` Resolved), standardised `IT Service Desk` / `What's New` / `sanitised` / `CSV Exports`, added Privacy, Terms, and Security sections on `/about` with footer links, and removed duplicate footer links.

## v1.0.0 — Fresh Product Release (2026-12-16)
- **Visual System**: Retired the v2.5.5 design for a Porcelain (`#F7F6FC`), Midnight Ink (`#161B2B`), Royal Indigo (`#6156C8`), Soft Lavender (`#B9B2F5`), Slate (`#667085`), and Emerald (`#16866D`) palette with `Outfit`, `Plus Jakarta Sans`, and `DM Sans` typography.
- **Redesigned Layouts**: Centered editorial hero + metric strip, vertical-rail workflow spotlight, asymmetric bento capabilities, split Turnstile security gateway, Operations Command Center banner/bento, and full-screen mobile / expandable desktop Resolve AI.

## v2.5.5 — Responsive Experience & Stability Update (2026-12-12)
- **Full-Screen Mobile Resolve AI**: Added full-screen `100dvh` mobile drawer, expanded desktop drawer, `sessionStorage` conversation continuity, and clean single-line pill/model truncation.
- **Responsive Layout & Light/Dark Themes**: Added Light/Dark theme support across public pages, polished hero/card surfaces, and prevented horizontal table clipping across 360px–1440px viewports.

## 2026-12-12 | v2.5.0 independent release audit

Fixed v2.5.0 queue validation, version consistency, database credential encoding, workspace accessibility and deployment configuration. Retired the obsolete backend Vite fallback.

## v2.5.0 — Advanced Secure Help Desk Redesign
- **Help Desk Queues & Service Requests**: Added 6 technician queues (`General L1`, `Email & Collaboration`, `VPN & Network`, `Hardware & Requests`, `Permissions & Access`, `L2 Escalated`), `Incident` vs `Service Request` ticket types, and Alembic migration `2500010001`.
- **26 Practice Tickets & Portfolio CSV Export**: Seeded 26 realistic help desk tickets per isolated guest session and added `Ticket Type`, `Queue`, and `Resolution Summary` columns to CSV exports.
- **Modern Frontend Stack**: Added gradual TypeScript, Tailwind CSS, Radix UI / shadcn-style primitives, TanStack Table sorting, Zod validation, Recharts analytics charts, Light/Dark theme toggle, and Vitest tests.

## v2.0.0 — Secure Workspace Entry, Next.js Migration & Public Diagnostics
- **Secure Workspace Entry**: Added Cloudflare Turnstile verification (`POST /api/guest/session`) with atomic replay prevention, 5-minute token expiry, hostname/action checks, and fail-closed production defaults.
- **Next.js App Router Frontend**: Migrated the frontend to Next.js 16.5.1 with same-origin `/api/*` and `/health` rewrites to FastAPI, grouped workspace navigation, command palette, skeleton loading, and mobile-responsive drawer.
- **Backend Modernization**: Upgraded FastAPI, SQLAlchemy, Alembic, Pydantic, HTTPX, and Uvicorn; added `/health/ready`, `X-Request-ID` correlation, and bounded pagination.
- **Public Website Diagnostics**: Replaced the fixed domain list with a public-only destination policy (SSRF, DNS-rebinding, and private-IP blocking), isolated worker probe execution, and 3-tier access control (`guest_passive`, `guest_challenged`, `authorized`).
- **Service Operations & AI**: Added Problem/Change management, fictional IT asset register, service dependency map, workflow rules, observability, and transparent Resolve AI provider/fallback status (Local KB, OpenRouter free-tier, Gemini free-tier).
- **Language & Privacy**: Rewrote public copy in simple, professional Indian English and kept private practice materials strictly outside the public repository.
