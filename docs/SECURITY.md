# Security Threat Model, Permissions & OWASP Mapping — Resolvanta

## Permission Table
| Action | Guest Analyst (Isolated Session) | Employee (Auth) | Support Engineer (Auth) | Administrator (Auth) |
|--------|----------------------------------|-----------------|-------------------------|----------------------|
| View/Create Own Incidents | Own `guest_session_id` only | Own `reporter_id` only | All non-guest | All non-guest |
| Assign / Escalate (`L1/L2/L3`) | Own guest ticket | Denied (`403`) | Unassigned/Assigned to self | Any non-guest |
| Update Troubleshooting / Resolve | Own guest ticket | Denied (`403`) | Assigned to self only | Any non-guest |
| Close & Rate (`1–5`) | Own guest ticket | Own `Resolved` ticket | Assigned to self | Any non-guest |
| View Analytics & Export CSV | Own guest session only | Denied (`403`) | Non-guest dataset | Non-guest dataset |
| Admin Users & Audit Logs | Denied (`401`/`403`) | Denied (`403`) | Denied (`403`) | Allowed |

## OWASP Top 10 Mapping
- **A01 Broken Access Control**: Backend `check_incident_access`, strict `guest_session_id` filtering, and `require_roles` on admin routes.
- **A02 Cryptographic Failures**: Argon2id password hashing, SHA-256 hashed session tokens, HMAC-SHA256 CSRF tokens, `HttpOnly` + `SameSite=Lax` cookies (`Secure` in HTTPS).
- **A03 Injection**: SQLAlchemy parameterized queries, CSV formula-injection neutralization (`sanitize_csv_cell`), and zero OS command execution in Lab/AI.
- **A05 Security Misconfiguration**: `verify_production_config()` fails closed if `ENABLE_DOCS=true`, `DEBUG=true`, `SECURE_COOKIES=false`, wildcard CORS, or weak `SECRET_KEY`.
- **A07 Identification & Authentication Failures**: Sliding-window rate limiting (`429` + `Retry-After`) and session expiration/cleanup.
- **A09 Security Logging & Monitoring Failures**: Append-only `audit_logs` table + `redact_secrets()` on error handling.
