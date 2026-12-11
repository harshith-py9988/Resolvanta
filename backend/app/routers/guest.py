"""Anonymous Guest Workspace session initialization, expiry cleanup, and reset."""

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    derive_csrf_token,
    extract_client_ip,
    hash_client_ip,
    hash_session_token,
    rate_limiter,
)
from app.models.models import Incident, IncidentHistory, SLAPolicy, User, UserSession
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    ActorContext,
    active_guest_session,
    get_actor_context,
)
from app.services.seed_service import seed_database
from app.services.turnstile_service import (
    TurnstileVerificationError,
    verify_turnstile_token,
)

router = APIRouter(prefix="/api/guest", tags=["Guest Workspace"])


class GuestSessionInitRequest(BaseModel):
    turnstile_token: str | None = Field(default=None, max_length=2048)


@router.get("/challenge-config")
def get_guest_challenge_config():
    """Return non-secret Turnstile widget configuration for workspace entry."""
    settings = get_settings()
    return {
        "enabled": bool(settings.TURNSTILE_ENABLED),
        "site_key": settings.TURNSTILE_SITE_KEY if settings.TURNSTILE_ENABLED else "",
        "action": settings.TURNSTILE_EXPECTED_ACTION,
    }


def cleanup_expired_guest_data(db: Session) -> int:
    """Delete anonymous guest incidents older than GUEST_SESSION_TTL_HOURS."""
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(hours=settings.GUEST_SESSION_TTL_HOURS)
    expired = (
        db.query(Incident)
        .filter(
            Incident.guest_session_id.is_not(None),
            Incident.guest_session_id != "DEMO_SHARED",
            Incident.updated_at < cutoff,
        )
        .all()
    )
    count = len(expired)
    for inc in expired:
        db.delete(inc)
    if count:
        db.commit()
    return count


def _seed_guest_samples(db: Session, guest_hash: str, guest_user: User) -> None:
    now = datetime.now(UTC)
    sla_high = db.query(SLAPolicy).filter(SLAPolicy.priority == "High").first()
    sla_med = db.query(SLAPolicy).filter(SLAPolicy.priority == "Medium").first()
    short_id = guest_hash[:24].upper()
    samples = [
        Incident(
            ticket_number=f"GST-{short_id}-01",
            guest_session_id=guest_hash,
            title="Unable to access websites despite being connected to Wi-Fi",
            description="Connected to office Wi-Fi with full signal, but browser shows DNS_PROBE_FINISHED_NXDOMAIN.",
            category="Network Connectivity",
            subcategory="DNS",
            priority="High",
            impact="High",
            urgency="Medium",
            severity="Major",
            escalation_level="L1",
            status="Open",
            reporter_id=guest_user.id,
            sla_policy_id=sla_high.id if sla_high else None,
            due_at=now + timedelta(hours=8),
        ),
        Incident(
            ticket_number=f"GST-{short_id}-02",
            guest_session_id=guest_hash,
            title="Workstation receives 169.254.x.x APIPA address",
            description="Ethernet port shows No Internet and cannot reach default gateway.",
            category="Network Connectivity",
            subcategory="DHCP",
            priority="Medium",
            impact="Medium",
            urgency="Medium",
            severity="Moderate",
            escalation_level="L1",
            status="Resolved",
            reporter_id=guest_user.id,
            sla_policy_id=sla_med.id if sla_med else None,
            due_at=now - timedelta(hours=2) + timedelta(hours=sla_med.resolution_hours if sla_med else 24),
            troubleshooting_notes="Checked ipconfig /all and DHCP scope exhaustion on VLAN 20.",
            root_cause="DHCP scope on VLAN 20 was exhausted by stale 7-day leases.",
            resolution_summary="Reclaimed expired leases and ran ipconfig /renew.",
            created_at=now - timedelta(hours=2),
            resolved_at=now - timedelta(hours=1),
        ),
    ]
    for inc in samples:
        db.add(inc)
        db.flush()
        db.add(
            IncidentHistory(
                incident_id=inc.id,
                actor_id=guest_user.id,
                from_status=None,
                to_status=inc.status,
                action="GUEST_SEEDED",
                note="Initial isolated guest workspace incident.",
            )
        )


@router.get("/session")
def get_existing_guest_session(
    request: Request,
    db: Session = Depends(get_db),
):
    """Resume an already-verified guest session without re-challenging Turnstile."""
    settings = get_settings()
    raw_guest = request.cookies.get("resolvanta_guest", "")
    session = active_guest_session(db, raw_guest)
    if session is None:
        raise HTTPException(status_code=401, detail="No active verified guest session.")
    return {
        "mode": "guest",
        "role": "Guest Analyst",
        "full_name": "Guest Workspace",
        "email": "guest-session@local",
        "ttl_hours": settings.GUEST_SESSION_TTL_HOURS,
    }


@router.post("/logout")
def logout_guest_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Revoke and clear the current guest session cookie."""
    raw_guest = request.cookies.get("resolvanta_guest", "")
    session = active_guest_session(db, raw_guest)
    if session is not None:
        session.revoked_at = datetime.now(UTC)
        db.commit()
    response.delete_cookie(key="resolvanta_guest", path="/")
    response.delete_cookie(key="resolvanta_csrf", path="/")
    return {"message": "Guest session closed."}


@router.post("/session")
def init_guest_session(
    request: Request,
    response: Response,
    payload: GuestSessionInitRequest | None = None,
    db: Session = Depends(get_db),
):
    """Initialize or resume an isolated anonymous guest workspace session."""
    settings = get_settings()
    if request.cookies.get(settings.SESSION_COOKIE_NAME):
        raise HTTPException(status_code=409, detail="Staff session is already active.")
    allowed, retry_after = rate_limiter.allow(
        f"guest-init:{extract_client_ip(request)}", 20, 300
    )
    if not allowed:
        raise HTTPException(status_code=429, detail="Guest initialization rate limit reached.",
                            headers={"Retry-After": str(retry_after)})
    cleanup_expired_guest_data(db)
    guest_user = db.query(User).filter(User.email == "guest@resolvanta.local").first()
    if not guest_user:
        seed_database(db)
        guest_user = db.query(User).filter(User.email == "guest@resolvanta.local").first()

    raw_guest = request.cookies.get("resolvanta_guest", "")
    session = active_guest_session(db, raw_guest)
    now = datetime.now(UTC)
    newly_verified = False
    if session is None:
        if settings.is_production and not settings.TURNSTILE_ENABLED:
            raise HTTPException(status_code=403, detail="Workspace verification unavailable.")
        if settings.TURNSTILE_ENABLED:
            token = payload.turnstile_token if payload else None
            try:
                verify_turnstile_token(
                    token,
                    remote_ip=extract_client_ip(request),
                    expected_action=settings.TURNSTILE_EXPECTED_ACTION,
                )
            except TurnstileVerificationError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
        # Rotate to a fresh random guest session on verification
        raw_guest = secrets.token_hex(32)
        session = UserSession(token_hash=hash_session_token(raw_guest), user_id=guest_user.id,
                              expires_at=now + timedelta(hours=settings.GUEST_SESSION_TTL_HOURS))
        db.add(session)
        newly_verified = True
    guest_hash = session.token_hash
    is_secure = (
        settings.SECURE_COOKIES
        or request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    expires = session.expires_at.replace(tzinfo=UTC)
    ttl_seconds = max(1, int((expires - now).total_seconds()))
    response.set_cookie(
        key="resolvanta_guest",
        value=raw_guest,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        max_age=ttl_seconds,
        path="/",
    )
    response.set_cookie(
        key="resolvanta_csrf",
        value=derive_csrf_token(guest_hash),
        httponly=False,
        samesite="lax",
        secure=is_secure,
        max_age=ttl_seconds,
        path="/",
    )

    existing_count = db.query(Incident).filter(Incident.guest_session_id == guest_hash).count()
    if existing_count == 0 and guest_user:
        _seed_guest_samples(db, guest_hash, guest_user)
    if newly_verified and guest_user:
        record_audit_log(
            db,
            action="GUEST_VERIFIED_ENTRY",
            resource_type="guest_session",
            resource_id=guest_hash[:12],
            detail="Anonymous guest workspace initialized after Turnstile verification.",
            actor_id=guest_user.id,
            actor_email="guest-session@local",
            ip_address=hash_client_ip(extract_client_ip(request)),
        )
    db.commit()

    return {
        "mode": "guest",
        "role": "Guest Analyst",
        "full_name": "Guest Workspace",
        "email": "guest-session@local",
        "ttl_hours": settings.GUEST_SESSION_TTL_HOURS,
    }


@router.post("/reset")
def reset_guest_workspace(
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Reset the current visitor's isolated guest incidents back to initial samples."""
    if not actor.is_guest or not actor.guest_id:
        return {"message": "Only anonymous guest workspaces can be reset."}

    guest_incidents = db.query(Incident).filter(Incident.guest_session_id == actor.guest_id).all()
    for inc in guest_incidents:
        db.delete(inc)
    db.flush()

    _seed_guest_samples(db, actor.guest_id, actor.user)
    record_audit_log(
        db,
        action="GUEST_WORKSPACE_RESET",
        resource_type="guest_session",
        resource_id=actor.guest_id[:12],
        detail="Visitor reset their anonymous guest workspace.",
        actor_id=actor.user.id,
        actor_email="guest-session@local",
        ip_address=hash_client_ip(extract_client_ip(request)),
    )
    db.commit()
    return {"message": "Guest workspace reset cleanly."}
