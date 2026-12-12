"""Incident Management endpoints with strict RBAC and lifecycle enforcement."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import extract_client_ip
from app.models.models import (
    Asset,
    Incident,
    IncidentComment,
    IncidentHistory,
    SLAPolicy,
    User,
)
from app.schemas.schemas import (
    CommentCreate,
    CommentOut,
    HistoryOut,
    IncidentAssign,
    IncidentCreate,
    IncidentDetailOut,
    IncidentEscalate,
    IncidentOut,
    IncidentRatingRequest,
    IncidentReopenRequest,
    IncidentStatusUpdate,
    MajorIncidentRequest,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    ActorContext,
    check_incident_access,
    get_actor_context,
)

router = APIRouter(prefix="/api/incidents", tags=["Incidents"])

ALLOWED_TRANSITIONS = {
    "Open": {"Assigned"},
    "Assigned": {"In Progress", "Waiting for user"},
    "In Progress": {"Waiting for user", "Resolved"},
    "Waiting for user": {"In Progress", "Resolved"},
    "Resolved": {"Closed"},
    "Closed": set(),
}

IMPACT_URGENCY_MATRIX = {
    ("High", "High"): "Critical",
    ("High", "Medium"): "High",
    ("Medium", "High"): "High",
    ("High", "Low"): "Medium",
    ("Medium", "Medium"): "Medium",
    ("Low", "High"): "Medium",
    ("Medium", "Low"): "Low",
    ("Low", "Medium"): "Low",
    ("Low", "Low"): "Low",
}


def compute_priority(impact: str, urgency: str, explicit_priority: str | None) -> str:
    if explicit_priority:
        return explicit_priority
    return IMPACT_URGENCY_MATRIX.get((impact, urgency), "Medium")


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _is_overdue(inc: Incident) -> bool:
    if inc.status in ("Resolved", "Closed", "Waiting for user") or not inc.due_at:
        return False
    return _ensure_utc(inc.due_at) < datetime.now(UTC)


def _serialize_incident(inc: Incident) -> IncidentOut:
    return IncidentOut(
        id=inc.id,
        ticket_number=inc.ticket_number,
        title=inc.title,
        description=inc.description,
        category=inc.category,
        subcategory=inc.subcategory,
        priority=inc.priority,
        impact=inc.impact,
        urgency=inc.urgency,
        severity=inc.severity,
        escalation_level=inc.escalation_level,
        ticket_type=inc.ticket_type or "Incident",
        queue_name=inc.queue_name or "General L1",
        status=inc.status,
        reporter_id=inc.reporter_id,
        reporter_name=inc.reporter.full_name if inc.reporter else "Unknown",
        assignee_id=inc.assignee_id,
        assignee_name=inc.assignee.full_name if inc.assignee else None,
        due_at=inc.due_at,
        sla_paused_at=inc.sla_paused_at,
        sla_paused_seconds=inc.sla_paused_seconds,
        is_overdue=_is_overdue(inc),
        troubleshooting_notes=inc.troubleshooting_notes,
        root_cause=inc.root_cause,
        resolution_summary=inc.resolution_summary,
        verification_notes=inc.verification_notes,
        satisfaction_rating=inc.satisfaction_rating,
        resolved_at=inc.resolved_at,
        closed_at=inc.closed_at,
        reopened_count=inc.reopened_count,
        asset_id=inc.asset_id,
        problem_id=inc.problem_id,
        is_major_incident=inc.is_major_incident,
        acknowledged_at=inc.acknowledged_at,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
    )


def _lock_incident(db: Session, incident_id: int) -> Incident:
    incident = db.query(Incident).filter_by(id=incident_id).with_for_update().first()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return incident


def _get_incident_with_relations(db: Session, incident_id: int) -> Incident:
    inc = (
        db.query(Incident)
        .options(
            joinedload(Incident.reporter),
            joinedload(Incident.assignee),
            joinedload(Incident.comments).joinedload(IncidentComment.author).joinedload(User.role),
            joinedload(Incident.history).joinedload(IncidentHistory.actor),
        )
        .filter(Incident.id == incident_id)
        .first()
    )
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    return inc


@router.get("", response_model=list[IncidentOut])
def list_incidents(
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    ticket_type: str | None = Query(default=None),
    queue_name: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    query = db.query(Incident).options(joinedload(Incident.reporter), joinedload(Incident.assignee))
    if actor.is_guest:
        query = query.filter(Incident.guest_session_id == actor.guest_id)
    else:
        query = query.filter(Incident.guest_session_id.is_(None))
        role_name = actor.user.role.name if actor.user.role else "Employee"
        if role_name == "Employee":
            query = query.filter(Incident.reporter_id == actor.user.id)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Incident.ticket_number.ilike(term),
                Incident.title.ilike(term),
                Incident.description.ilike(term),
            )
        )
    if status_filter:
        query = query.filter(Incident.status == status_filter)
    if priority:
        query = query.filter(Incident.priority == priority)
    if category:
        query = query.filter(Incident.category == category)
    if ticket_type:
        query = query.filter(Incident.ticket_type == ticket_type)
    if queue_name:
        query = query.filter(Incident.queue_name == queue_name)

    sort_col = {
        "created_at": Incident.created_at,
        "priority": Incident.priority,
        "status": Incident.status,
        "due_at": Incident.due_at,
        "ticket_number": Incident.ticket_number,
    }.get(sort_by, Incident.created_at)

    query = query.order_by(asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)).offset(offset).limit(limit)
    return [_serialize_incident(inc) for inc in query.all()]


@router.post("", response_model=IncidentDetailOut, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    if payload.asset_id is not None and not db.query(Asset).filter(Asset.id == payload.asset_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")

    effective_priority = compute_priority(payload.impact, payload.urgency, payload.priority)
    sla = db.query(SLAPolicy).filter(SLAPolicy.priority == effective_priority).first()
    due_at = datetime.now(UTC) + timedelta(hours=sla.resolution_hours if sla else 24)

    inc = Incident(
        ticket_number=uuid4().hex,
        guest_session_id=actor.guest_id if actor.is_guest else None,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        subcategory=payload.subcategory.strip(),
        priority=effective_priority,
        impact=payload.impact,
        urgency=payload.urgency,
        severity=payload.severity,
        escalation_level="L1",
        ticket_type=payload.ticket_type,
        queue_name=payload.queue_name.strip(),
        status="Open",
        reporter_id=actor.user.id,
        sla_policy_id=sla.id if sla else None,
        due_at=due_at,
        asset_id=payload.asset_id,
    )
    db.add(inc)
    db.flush()
    inc.ticket_number = f"INC-{datetime.now(UTC).year}-{inc.id:04d}"

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=None,
            to_status="Open",
            action="CREATED",
            note=f"Incident created with priority {effective_priority} (Impact: {payload.impact}, Urgency: {payload.urgency}).",
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_CREATED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"Created incident '{inc.title}'",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)



@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _get_incident_with_relations(db, incident_id)
    check_incident_access(inc, actor)
    role_name = actor.user.role.name if actor.user.role else "Employee"

    comments = [
        CommentOut(
            id=c.id,
            incident_id=c.incident_id,
            author_id=c.author_id,
            author_name=c.author.full_name if c.author else "Unknown",
            author_role=c.author.role.name if (c.author and c.author.role) else "Employee",
            body=c.body,
            is_internal=c.is_internal,
            created_at=c.created_at,
        )
        for c in inc.comments
        if not (c.is_internal and role_name == "Employee" and not actor.is_guest)
    ]
    history = [
        HistoryOut(
            id=h.id,
            incident_id=h.incident_id,
            actor_id=h.actor_id,
            actor_name=h.actor.full_name if h.actor else "System",
            from_status=h.from_status,
            to_status=h.to_status,
            action=h.action,
            note=h.note,
            created_at=h.created_at,
        )
        for h in inc.history
    ]
    base = _serialize_incident(inc)
    return IncidentDetailOut(**base.model_dump(), comments=comments, history=history)


@router.post("/{incident_id}/assign", response_model=IncidentDetailOut)
def assign_incident(
    incident_id: int,
    payload: IncidentAssign,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)

    if actor.is_guest:
        assignee = actor.user
    else:
        role_name = actor.user.role.name if actor.user.role else ""
        if role_name not in ("Support Engineer", "Administrator"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        if role_name == "Support Engineer":
            if inc.assignee_id is not None and inc.assignee_id != actor.user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only Administrators can reassign an incident already owned by another engineer.",
                )
            if payload.assignee_id != actor.user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Support Engineers may only assign unassigned incidents to themselves.",
                )

        assignee = db.query(User).options(joinedload(User.role)).filter(User.id == payload.assignee_id).first()
        if not assignee or not assignee.is_active or (assignee.role and assignee.role.name not in ("Support Engineer", "Administrator")):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid support engineer selected.")

    prev_status = inc.status
    inc.assignee_id = assignee.id
    if inc.acknowledged_at is None:
        inc.acknowledged_at = datetime.now(UTC)
    if inc.status == "Open":
        inc.status = "Assigned"

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=prev_status,
            to_status=inc.status,
            action="ASSIGNED",
            note=f"Assigned to {assignee.full_name}",
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_ASSIGNED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"Assigned to {assignee.email}",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)



@router.patch("/{incident_id}/status", response_model=IncidentDetailOut)
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)
    role_name = actor.user.role.name if actor.user.role else "Employee"

    if not actor.is_guest:
        # Employees can only close a Resolved incident (verification) via this endpoint
        if role_name == "Employee":
            if not (inc.status == "Resolved" and payload.status == "Closed"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employees can only verify and close Resolved incidents.",
                )
            if any(
                v is not None
                for v in (payload.troubleshooting_notes, payload.root_cause, payload.resolution_summary)
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Employees cannot modify troubleshooting notes, root cause, or resolution summary.",
                )
        elif role_name == "Support Engineer" and inc.assignee_id != actor.user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Support Engineers can only update incidents currently assigned to them.",
            )

    if payload.status != inc.status and payload.status not in ALLOWED_TRANSITIONS.get(inc.status, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid lifecycle transition from '{inc.status}' to '{payload.status}'.",
        )

    if payload.status == "Resolved":
        root_cause = (payload.root_cause if payload.root_cause is not None else inc.root_cause).strip()
        resolution = (payload.resolution_summary if payload.resolution_summary is not None else inc.resolution_summary).strip()
        if not root_cause or not resolution:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Root cause and resolution summary are required to resolve an incident.",
            )

    prev_status = inc.status
    if actor.is_guest or role_name in ("Support Engineer", "Administrator"):
        if payload.troubleshooting_notes is not None:
            inc.troubleshooting_notes = payload.troubleshooting_notes.strip()
        if payload.root_cause is not None:
            inc.root_cause = payload.root_cause.strip()
        if payload.resolution_summary is not None:
            inc.resolution_summary = payload.resolution_summary.strip()
    if payload.verification_notes is not None:
        inc.verification_notes = payload.verification_notes.strip()

    inc.status = payload.status
    now = datetime.now(UTC)

    # SLA Clock Pause / Resume when entering or leaving 'Waiting for user'
    if payload.status == "Waiting for user" and prev_status != "Waiting for user":
        inc.sla_paused_at = now
    elif prev_status == "Waiting for user" and payload.status != "Waiting for user" and inc.sla_paused_at:
        paused_delta = max(0, int((now - _ensure_utc(inc.sla_paused_at)).total_seconds()))
        inc.sla_paused_seconds += paused_delta
        if inc.due_at:
            inc.due_at = _ensure_utc(inc.due_at) + timedelta(seconds=paused_delta)
        inc.sla_paused_at = None

    if payload.status == "Resolved" and prev_status != "Resolved":
        inc.resolved_at = now
    elif payload.status == "Closed" and prev_status != "Closed":
        inc.closed_at = now

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=prev_status,
            to_status=inc.status,
            action="STATUS_UPDATED",
            note=(payload.note or f"Status changed from {prev_status} to {inc.status}").strip(),
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_STATUS_CHANGED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"{prev_status} -> {inc.status}",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)



@router.post("/{incident_id}/reopen", response_model=IncidentDetailOut)
def reopen_incident(
    incident_id: int,
    payload: IncidentReopenRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)
    role_name = actor.user.role.name if actor.user.role else "Employee"
    if not actor.is_guest and role_name == "Support Engineer" and inc.assignee_id != actor.user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Support Engineers can only reopen incidents assigned to them.",
        )
    if inc.status not in ("Resolved", "Closed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Resolved or Closed incidents can be reopened.",
        )

    settings = get_settings()
    ref_time = _ensure_utc(inc.closed_at or inc.resolved_at)
    if ref_time and (datetime.now(UTC) - ref_time) > timedelta(days=settings.REOPEN_WINDOW_DAYS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Reopen window of {settings.REOPEN_WINDOW_DAYS} days has expired.",
        )

    prev_status = inc.status
    inc.status = "Open"
    inc.reopened_count += 1
    inc.resolved_at = None
    inc.closed_at = None

    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=prev_status,
            to_status="Open",
            action="REOPENED",
            note=payload.reason.strip(),
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_REOPENED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=payload.reason.strip(),
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)



@router.post("/{incident_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    incident_id: int,
    payload: CommentCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)
    role_name = actor.user.role.name if actor.user.role else "Employee"
    is_internal = payload.is_internal if (not actor.is_guest and role_name != "Employee") else False

    comment = IncidentComment(
        incident_id=inc.id,
        author_id=actor.user.id,
        body=payload.body.strip(),
        is_internal=is_internal,
    )
    db.add(comment)
    db.flush()
    record_audit_log(
        db,
        action="INCIDENT_COMMENT_ADDED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail="Added comment",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return CommentOut(
        id=comment.id,
        incident_id=comment.incident_id,
        author_id=actor.user.id,
        author_name=actor.user.full_name,
        author_role="Guest Analyst" if actor.is_guest else role_name,
        body=comment.body,
        is_internal=comment.is_internal,
        created_at=comment.created_at,
    )


@router.post("/{incident_id}/escalate", response_model=IncidentDetailOut)
def escalate_incident(
    incident_id: int,
    payload: IncidentEscalate,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)
    role_name = actor.user.role.name if actor.user.role else "Employee"
    if not actor.is_guest and role_name == "Employee":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Employees cannot escalate incidents.")

    prev_level = inc.escalation_level
    inc.escalation_level = payload.escalation_level
    if payload.escalation_level in ("L2", "L3"):
        inc.queue_name = "L2 Escalated"
    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=inc.status,
            to_status=inc.status,
            action="ESCALATED",
            note=f"Escalated {prev_level} -> {payload.escalation_level}: {payload.reason.strip()}",
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_ESCALATED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"{prev_level} -> {payload.escalation_level}",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)



@router.post("/{incident_id}/rating", response_model=IncidentDetailOut)
def rate_incident(
    incident_id: int,
    payload: IncidentRatingRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = _lock_incident(db, incident_id)
    check_incident_access(inc, actor)
    if inc.status not in ("Resolved", "Closed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Satisfaction rating can only be submitted for Resolved or Closed incidents.",
        )

    inc.satisfaction_rating = payload.rating
    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=inc.status,
            to_status=inc.status,
            action="RATED",
            note=f"Satisfaction rating recorded: {payload.rating}/5",
        )
    )
    record_audit_log(
        db,
        action="INCIDENT_RATED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"Rating={payload.rating}/5",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)


@router.post("/{incident_id}/major", response_model=IncidentDetailOut)
def toggle_major_incident(
    incident_id: int,
    payload: MajorIncidentRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).with_for_update().first()
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    check_incident_access(inc, actor)
    if actor.is_guest and inc.guest_session_id == "DEMO_SHARED":
        raise HTTPException(status_code=403, detail="Shared demonstration incidents are read-only for guests.")

    if not actor.is_guest and not (actor.user.role.name == "Administrator" or (actor.user.role.name == "Support Engineer" and inc.assignee_id == actor.user.id)):
        raise HTTPException(status_code=403, detail="Major incident updates require incident ownership.")
    inc.is_major_incident = payload.is_major_incident
    if payload.is_major_incident and inc.severity != "Critical":
        inc.severity = "Critical"
    update_msg = f"[SIMULATED STAKEHOLDER UPDATE] {payload.stakeholder_update.strip()}"
    db.add(IncidentComment(incident_id=inc.id, author_id=actor.user.id, body=update_msg, is_internal=False))
    db.add(
        IncidentHistory(
            incident_id=inc.id,
            actor_id=actor.user.id,
            from_status=inc.status,
            to_status=inc.status,
            action="MAJOR_INCIDENT_UPDATE",
            note=f"Major={inc.is_major_incident}: {payload.stakeholder_update.strip()}",
        )
    )
    record_audit_log(
        db,
        action="MAJOR_INCIDENT_UPDATED",
        resource_type="incident",
        resource_id=inc.ticket_number,
        detail=f"Major={inc.is_major_incident} (simulated stakeholder notification recorded)",
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    return get_incident(inc.id, db, actor)
