"""Intelligence, Adaptive Troubleshooting, Log Analyzer, and Incident Replay routes."""


from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import extract_client_ip, rate_limiter
from app.models.models import Incident, IncidentComment, IncidentHistory
from app.routers.analytics import _scoped_analytics_incidents
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    ActorContext,
    check_incident_access,
    get_actor_context,
    get_optional_actor_context,
)
from app.services.intelligence_service import (
    analyze_log_text,
    compute_predictive_analytics,
    review_resolution_quality,
    run_adaptive_troubleshoot,
    suggest_triage,
)


def limit_intelligence_requests(request: Request) -> None:
    settings = get_settings()
    allowed, retry = rate_limiter.allow(f"intelligence:{extract_client_ip(request)}",
                                        settings.API_RATE_LIMIT, settings.API_RATE_WINDOW_SECONDS)
    if not allowed:
        raise HTTPException(status_code=429, detail="Request limit reached.", headers={"Retry-After": str(retry)})


router = APIRouter(prefix="/api/intelligence", tags=["Intelligence & Diagnostics"], dependencies=[Depends(limit_intelligence_requests)])


class AdaptiveRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    symptoms: str = Field(default="", max_length=2000)
    observed_evidence: list[str] = []
    current_step: int = Field(default=0, ge=0, le=20)


class TriageRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=4000)


class ResolutionReviewRequest(BaseModel):
    troubleshooting_notes: str = ""
    root_cause: str = ""
    resolution_summary: str = ""
    verification_notes: str = ""


class LogAnalyzeRequest(BaseModel):
    log_text: str = Field(..., min_length=5, max_length=4000)


@router.post("/adaptive-troubleshoot")
def adaptive_troubleshoot(payload: AdaptiveRequest):
    return run_adaptive_troubleshoot(
        category=payload.category,
        symptoms=payload.symptoms,
        observed_evidence=payload.observed_evidence,
        current_step=payload.current_step,
    )


@router.post("/triage-suggest")
def triage_suggest(payload: TriageRequest, db: Session = Depends(get_db)):
    return suggest_triage(db, payload.title, payload.description)


@router.post("/resolution-review")
def resolution_review(payload: ResolutionReviewRequest):
    return review_resolution_quality(
        payload.troubleshooting_notes,
        payload.root_cause,
        payload.resolution_summary,
        payload.verification_notes,
    )


@router.post("/analyze-log")
def analyze_log(
    payload: LogAnalyzeRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext | None = Depends(get_optional_actor_context),
):
    client_ip = extract_client_ip(request)
    allowed, retry_after = rate_limiter.allow(f"log:{client_ip}", limit=20, window_seconds=300)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
    result = analyze_log_text(payload.log_text)
    record_audit_log(
        db,
        action="LOG_ANALYZED",
        resource_type="intelligence",
        resource_id=result["error_type"][:60],
        detail="Sanitized log analyzed locally",
        actor_id=actor.user.id if actor else None,
        actor_email="guest-session@local" if (actor and actor.is_guest) else (actor.user.email if actor else "public-visitor"),
        ip_address=client_ip,
    )
    db.commit()
    return result


@router.get("/incident/{incident_id}/replay")
def incident_replay(
    incident_id: int,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Chronological replay of an incident's lifecycle from actual recorded DB events."""
    inc = (
        db.query(Incident)
        .options(
            joinedload(Incident.history).joinedload(IncidentHistory.actor),
            joinedload(Incident.comments).joinedload(IncidentComment.author),
        )
        .filter(Incident.id == incident_id)
        .first()
    )
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    check_incident_access(inc, actor)

    events = []
    for h in sorted(inc.history, key=lambda row: row.id):
        events.append({
            "timestamp": h.created_at.isoformat(),
            "event_type": h.action,
            "actor": h.actor.full_name if h.actor else "System",
            "status_transition": f"{h.from_status or 'NEW'} -> {h.to_status}",
            "detail": h.note,
        })
    for c in sorted(inc.comments, key=lambda row: row.id):
        role_name = actor.user.role.name if actor.user.role else "Employee"
        if c.is_internal and not actor.is_guest and role_name == "Employee":
            continue
        events.append({
            "timestamp": c.created_at.isoformat(),
            "event_type": "COMMENT",
            "actor": c.author.full_name if c.author else "Unknown",
            "status_transition": "",
            "detail": c.body,
        })

    events.sort(key=lambda e: e["timestamp"])
    return {
        "ticket_number": inc.ticket_number,
        "title": inc.title,
        "current_status": inc.status,
        "events": events,
    }


@router.get("/predictive-analytics")
def predictive_analytics(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    return compute_predictive_analytics(db, _scoped_analytics_incidents(db, actor))
