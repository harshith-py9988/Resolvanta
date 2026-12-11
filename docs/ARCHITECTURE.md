# Architecture Guide — Resolvanta

## System Architecture Diagram
```mermaid
flowchart LR
    U[Visitor Browser localhost:5173] -->|Next.js App Router /api rewrite| API[FastAPI Backend localhost:8000]
    API --> SEC[SecurityMiddleware: CSP, 413 Cap, Origin & HMAC CSRF]
    SEC --> R[Routers: Guest, Incidents, Diagnostics, Operations, KB, Analytics, AI]
    R --> ORM[SQLAlchemy 2.0 ORM + Alembic]
    ORM --> DB[(MariaDB resolvanta_local / SQLite Tests)]
```

## Entity-Relationship Diagram
```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    USERS ||--o{ INCIDENTS : reports
    SLA_POLICIES ||--o{ INCIDENTS : governs
    INCIDENTS ||--o{ INCIDENT_COMMENTS : has
    INCIDENTS ||--o{ INCIDENT_HISTORY : tracks
```

## Module Overview
- **Frontend (`frontend/src/`)**: Public homepage (`/`), isolated guest workspace (`/workspace*`), public `/knowledge-base`, `/faq`, `/changelog`, `/about`, and floating `FloatingResolveAi.jsx`.
- **Backend (`backend/app/`)**: FastAPI routers (`guest.py`, `incidents.py`, `troubleshooting_lab.py`, `knowledge_base.py`, `analytics.py`, `ai.py`), services (`auth_service.py`, `ai_service.py`, `seed_service.py`, `seed_demo_data.py`), and `SecurityMiddleware`.
- **Single-Origin Production Support**: FastAPI mounts `frontend/dist/assets` and serves `index.html` when built.
