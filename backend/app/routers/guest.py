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
    """Seed 26 synthetic help desk practice tickets across queues, SLAs, and ticket types."""
    now = datetime.now(UTC)
    slas = {s.priority: s for s in db.query(SLAPolicy).all()}
    short_id = guest_hash[:24].upper()

    # 26 synthetic Project 1 help desk tickets (Email, VPN, Network, Hardware, Permissions, Apps)
    specs = [
        ("Unable to access websites despite being connected to Wi-Fi", "Connected to office Wi-Fi with full signal, but browser shows DNS_PROBE_FINISHED_NXDOMAIN.", "Network Connectivity", "DNS", "High", "High", "Medium", "Major", "L1", "Incident", "VPN & Network", "Open", 8, 0, "", "", ""),
        ("Workstation receives 169.254.x.x APIPA address", "Ethernet port shows No Internet and cannot reach default gateway.", "Network Connectivity", "DHCP", "Medium", "Medium", "Medium", "Moderate", "L1", "Incident", "VPN & Network", "Resolved", 24, 2, "Checked ipconfig /all and DHCP scope exhaustion on VLAN 20.", "DHCP scope on VLAN 20 was exhausted by stale 7-day leases.", "Reclaimed expired leases and ran ipconfig /renew."),
        ("Outlook desktop client stuck on Trying to connect", "User receives new emails on mobile webmail, but desktop Outlook has not synced for 3 hours.", "Email & Collaboration", "Outlook Sync", "High", "High", "Medium", "Major", "L1", "Incident", "Email & Collaboration", "In Progress", 8, 3, "Verified OWA works; checking OST cache and credential manager.", "", ""),
        ("Network printer on Floor 3 showing Offline for all staff", "Print jobs stay in queue and device displays offline status on Windows print server.", "Hardware & Peripherals", "Printer", "High", "High", "Medium", "Major", "L1", "Incident", "Hardware & Requests", "Assigned", 8, 1, "Confirmed printer responds to ping; checking spooler service.", "", ""),
        ("VPN disconnects every 10 minutes on home broadband", "Corporate VPN client drops with TLS handshake timeout while on home Wi-Fi.", "Network Connectivity", "VPN", "High", "Medium", "High", "Major", "L2", "Incident", "L2 Escalated", "In Progress", 8, 4, "Tested UDP vs TCP fallback; MTU packet fragmentation suspected.", "", ""),
        ("New joiner laptop and docking station setup request", "Onboarding ticket for replacement laptop, USB-C dock, and dual-monitor cable kit.", "Hardware & Peripherals", "Laptop Provisioning", "Medium", "Medium", "Medium", "Moderate", "L1", "Service Request", "Hardware & Requests", "Open", 24, 5, "", "", ""),
        ("Shared Finance folder access permission request", "Finance analyst needs read/write access to \\\\fileserver\\Finance-FY26 after manager approval.", "Access & Permissions", "Shared Drive", "Medium", "Medium", "Low", "Moderate", "L1", "Service Request", "Permissions & Access", "Waiting for user", 24, 6, "Waiting for department manager confirmation in ticket comments.", "", ""),
        ("MFA push notification not arriving on mobile device", "User replaced phone and cannot complete Microsoft 365 MFA login.", "Access & Permissions", "MFA Reset", "High", "High", "Medium", "Major", "L1", "Incident", "Permissions & Access", "Open", 8, 1, "", "", ""),
        ("Slow Wi-Fi throughput in Conference Room B", "Video calls freeze and packet loss spikes above 12% during team standup.", "Network Connectivity", "Wi-Fi", "Medium", "Medium", "Medium", "Moderate", "L1", "Incident", "VPN & Network", "Assigned", 24, 5, "Checking 2.4GHz vs 5GHz AP channel congestion.", "", ""),
        ("External customer emails bouncing with 550 5.7.1 relay error", "Outbound emails to partner domain bounce back immediately.", "Email & Collaboration", "Mail Delivery", "Critical", "High", "High", "Critical", "L2", "Incident", "L2 Escalated", "In Progress", 4, 2, "Checking SPF/DKIM alignment and outbound connector logs.", "", ""),
        ("Request Microsoft Visio license for Operations Lead", "Standard software license request for diagramming and network topology charts.", "Software & Applications", "Software License", "Low", "Low", "Medium", "Minor", "L1", "Service Request", "Hardware & Requests", "Closed", 72, 18, "Verified manager approval and available license pool.", "Approved standard software request.", "Assigned Visio Plan 2 license and confirmed activation."),
        ("CRM web portal returning HTTP 502 Bad Gateway", "Multiple sales agents report 502 error when opening customer records.", "Software & Applications", "Web App", "Critical", "High", "High", "Critical", "L2", "Incident", "L2 Escalated", "Open", 4, 1, "", "", ""),
        ("Windows C: drive showing less than 500 MB free space", "System update fails and Temp folder has grown to 42 GB.", "Hardware & Peripherals", "Disk Space", "Medium", "Medium", "Medium", "Moderate", "L1", "Incident", "General L1", "Resolved", 24, 8, "Inspected WinSxS and user Temp directories.", "Orphaned installer logs filled C:\\Windows\\Temp.", "Cleared 38 GB of stale temp logs and verified Windows Update."),
        ("Keyboard backlight and Fn keys unresponsive after BIOS update", "Function keys stopped working on ThinkPad after overnight firmware patch.", "Hardware & Peripherals", "Firmware", "Low", "Low", "Low", "Minor", "L1", "Incident", "Hardware & Requests", "Open", 72, 9, "", "", ""),
        ("Password reset and account unlock after 5 failed attempts", "User locked out of Active Directory after returning from leave.", "Access & Permissions", "Account Lockout", "High", "Medium", "High", "Major", "L1", "Incident", "Permissions & Access", "Closed", 8, 10, "Verified employee identity via callback.", "Cached old password on mobile mail app triggered AD lockout.", "Unlocked AD account, reset password, and cleared mobile cache."),
        ("Request access to Jira Service Management project", "QA engineer needs developer role in the Support Portal Jira board.", "Access & Permissions", "App Access", "Low", "Low", "Medium", "Minor", "L1", "Service Request", "Permissions & Access", "Resolved", 72, 12, "Confirmed team lead sign-off.", "Standard onboarding permission request.", "Added user to jsm-support-qa group."),
        ("Audio crackling on USB headset during Teams calls", "Voice breaks up after 15 minutes when USB hub is connected.", "Hardware & Peripherals", "Audio", "Low", "Medium", "Low", "Minor", "L1", "Incident", "General L1", "Waiting for user", 72, 14, "Asked user to test direct USB-A port bypassing dock.", "", ""),
        ("Shared calendar permissions missing in Outlook Web", "Executive assistant cannot view manager calendar invites.", "Email & Collaboration", "Calendar", "Medium", "Medium", "Medium", "Moderate", "L1", "Incident", "Email & Collaboration", "Assigned", 24, 7, "Checking Delegate/Reviewer permission flags.", "", ""),
        ("Database reporting query timing out after 30 seconds", "Monthly SLA export page hangs when filtering 90-day range.", "Software & Applications", "Database", "High", "High", "Medium", "Major", "L2", "Incident", "L2 Escalated", "Assigned", 8, 4, "Capturing slow query plan and missing composite index.", "", ""),
        ("Request ergonomic vertical mouse and laptop stand", "Workplace ergonomics hardware request for remote workstation.", "Hardware & Peripherals", "Accessories", "Low", "Low", "Low", "Minor", "L1", "Service Request", "Hardware & Requests", "Open", 72, 20, "", "", ""),
        ("Browser shows Your connection is not private on internal wiki", "TLS certificate expired on internal staging portal.", "Network Connectivity", "SSL/TLS", "High", "High", "Medium", "Major", "L2", "Incident", "L2 Escalated", "Resolved", 8, 11, "Inspected X.509 cert expiry date.", "Intermediate certificate renewal job failed.", "Renewed TLS certificate and verified HTTPS chain."),
        ("CSV export opens with garbled characters in Excel", "UTF-8 BOM missing when opening downloaded support reports.", "Software & Applications", "Reporting", "Low", "Low", "Medium", "Minor", "L1", "Incident", "General L1", "Closed", 72, 24, "Reproduced in Excel 365.", "Missing UTF-8 BOM header on legacy export.", "Enabled UTF-8 BOM and verified clean column rendering."),
        ("Two-monitor extended display reverts to mirror mode on wake", "DisplayPort MST hub drops second monitor after sleep.", "Hardware & Peripherals", "Display", "Medium", "Medium", "Low", "Moderate", "L1", "Incident", "Hardware & Requests", "In Progress", 24, 6, "Updating Intel GPU and dock DisplayLink drivers.", "", ""),
        ("Distribution list hr-alerts@company.local missing new staff", "Two new HR coordinators are not receiving policy alerts.", "Email & Collaboration", "Distribution List", "Medium", "Low", "High", "Moderate", "L1", "Service Request", "Email & Collaboration", "Resolved", 24, 15, "Checked group membership in directory.", "HR coordinators omitted during onboarding batch.", "Added both accounts to hr-alerts distribution list."),
        ("SSH jump host connection refused on port 22", "On-call engineer cannot reach staging bastion after maintenance window.", "Network Connectivity", "SSH / Firewall", "High", "Medium", "High", "Major", "L2", "Incident", "L2 Escalated", "Open", 8, 2, "", "", ""),
        ("Request guest Wi-Fi voucher batch for client workshop", "Need 15 temporary 24-hour guest Wi-Fi passes for Tuesday training.", "Network Connectivity", "Guest Wi-Fi", "Low", "Low", "Medium", "Minor", "L1", "Service Request", "VPN & Network", "Closed", 72, 22, "Generated time-limited guest vouchers.", "Scheduled client workshop request.", "Issued 15 24-hour guest Wi-Fi passes."),
    ]

    incidents = []
    history_meta = []
    for idx, spec in enumerate(specs, start=1):
        (
            title, desc, cat, subcat, prio, imp, urg, sev, esc, ttype, qname,
            st, sla_hrs, age_hrs, t_notes, r_cause, res_sum,
        ) = spec
        sla = slas.get(prio)
        created = now - timedelta(hours=age_hrs)
        due = created + timedelta(hours=sla.resolution_hours if sla else sla_hrs)
        resolved_at = (now - timedelta(hours=max(1, age_hrs // 2))) if st in ("Resolved", "Closed") else None
        closed_at = (now - timedelta(minutes=30)) if st == "Closed" else None
        incidents.append(
            Incident(
                ticket_number=f"GST-{short_id}-{idx:02d}",
                guest_session_id=guest_hash,
                title=title,
                description=desc,
                category=cat,
                subcategory=subcat,
                priority=prio,
                impact=imp,
                urgency=urg,
                severity=sev,
                escalation_level=esc,
                ticket_type=ttype,
                queue_name=qname,
                status=st,
                reporter_id=guest_user.id,
                sla_policy_id=sla.id if sla else None,
                due_at=due,
                troubleshooting_notes=t_notes,
                root_cause=r_cause,
                resolution_summary=res_sum,
                verification_notes="Verified with reporter." if st == "Closed" else "",
                satisfaction_rating=5 if st == "Closed" else None,
                created_at=created,
                resolved_at=resolved_at,
                closed_at=closed_at,
            )
        )
        history_meta.append((st, ttype, qname))

    db.add_all(incidents)
    db.flush()
    db.add_all(
        [
            IncidentHistory(
                incident_id=inc.id,
                actor_id=guest_user.id,
                from_status=None,
                to_status=st,
                action="GUEST_SEEDED",
                note=f"Seeded {ttype} in {qname} queue.",
            )
            for inc, (st, ttype, qname) in zip(incidents, history_meta, strict=True)
        ]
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
