"""Audit logging helper for security and compliance tracking."""


from sqlalchemy.orm import Session

from app.models.models import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str = "",
    detail: str = "",
    actor_id: int | None = None,
    actor_email: str = "system",
    ip_address: str = "127.0.0.1",
    status: str = "SUCCESS",
) -> None:
    """Persist an audit log entry in the current database transaction."""
    entry = AuditLog(
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        detail=detail[:2000],
        ip_address=ip_address,
        status=status,
    )
    db.add(entry)
