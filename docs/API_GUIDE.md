# API Guide — Resolvanta

Interactive Swagger/OpenAPI documentation is available locally at:
`http://localhost:8000/docs`

## Key Endpoints
- **Guest Entry**: `GET /api/guest/challenge-config`, `POST /api/guest/session`, `GET /api/guest/session`, `POST /api/guest/logout`
- **Incidents**:
  - `GET /api/incidents` (supports `search`, `status`, `priority`, `category`, `sort_by`, `sort_dir`)
  - `POST /api/incidents`
  - `GET /api/incidents/{id}`
  - `POST /api/incidents/{id}/assign`
  - `PATCH /api/incidents/{id}/status`
  - `POST /api/incidents/{id}/reopen`
  - `POST /api/incidents/{id}/comments`
- **Public Diagnostics**: `POST /api/diagnostics/probe`, `POST /api/diagnostics/investigate`, `GET /api/diagnostics/reports`
- **Service Operations**: `GET /api/operations/command-center`, `GET /api/operations/digital-twin`, `GET /api/enterprise/problems`, `GET /api/enterprise/changes`, `GET /api/enterprise/assets`
- **Knowledge Base & Resolve AI**: `GET /api/kb`, `POST /api/kb`, `POST /api/ai/ask`
- **Dashboard & Analytics**: `GET /api/analytics/dashboard`, `GET /api/analytics/overview`, `GET /api/analytics/export.csv`
