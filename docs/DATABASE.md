# Database Design — Resolvanta

Resolvanta uses **SQLAlchemy 2.0** + **Alembic** migrations targeting a local MySQL-compatible database (`resolvanta_local`), designed for seamless future migration to **TiDB Cloud** (`it_service_desk`).

## Core Tables
- `roles`, `permissions`, `role_permissions`: Role-Based Access Control (RBAC) mapping.
- `users`: User accounts with Argon2id `password_hash`, `role_id`, `department`, and `is_active`.
- `sessions`: DB-backed session tokens stored as SHA-256 `token_hash` with `expires_at` and `revoked_at`.
- `sla_policies`: Response and resolution hour targets by priority (`Critical`, `High`, `Medium`, `Low`).
- `incidents`: Core ticket records with unique `ticket_number`, `status`, `reporter_id`, `assignee_id`, `due_at`, `troubleshooting_notes`, `root_cause`, `resolution_summary`, `verification_notes`, and `reopened_count`.
- `incident_comments`: Public and internal IT comments linked to `incidents`.
- `incident_history`: Immutable status transition timeline for every ticket.
- `troubleshooting_scenarios`: 15 interactive simulated IT diagnostics labs.
- `knowledge_base_articles`: Searchable Windows/Linux/Networking support articles.
- `audit_logs`: Security and administrative event trail.
