"""Resolve AI router: status and safe troubleshooting assistant."""


import hashlib
import time
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import extract_client_ip, hash_client_ip, rate_limiter
from app.models.models import Incident
from app.services.ai_service import (
    generate_ai_reply,
    get_ai_catalog,
    get_provider_quota_summary,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    ActorContext,
    check_incident_access,
    get_optional_actor_context,
)

router = APIRouter(prefix="/api/ai", tags=["Resolve AI"])


class HistoryMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=1000)


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)
    incident_id: int | None = None
    provider: str = Field(default="auto", pattern="^(auto|openrouter|gemini|local)$")
    model: str | None = Field(default=None, max_length=120)
    reasoning: str = Field(default="Instant", pattern="^(Instant|Medium|High|Extra High)$")
    history: list[HistoryMessage] = Field(default=[], max_length=6)


class AIReference(BaseModel):
    type: str
    title: str
    category: str


class ActionTraceItem(BaseModel):
    tool: str
    status: str
    detail: str


class AIChatResponse(BaseModel):
    reply: str
    mode: str
    provider: str
    provider_attempts: list[dict] = Field(default_factory=list)
    response_source: str = "Local KB"
    model_name: str | None = None
    reasoning_level: str | None = None
    latency_ms: int | None = None
    token_usage: dict[str, int] | None = None
    http_status: int | None = None
    provider_error: str | None = None
    fallback_reason: str | None = None
    references: list[AIReference] = []
    action_trace: list[ActionTraceItem] = []
    draft_payload: dict | None = None


@router.get("/status")
def ai_status():
    settings = get_settings()
    openrouter_ready = bool(settings.OPENROUTER_API_KEY)
    gemini_ready = bool(settings.GEMINI_API_KEY and settings.GEMINI_UNBILLED_PROJECT_CONFIRMED)
    external_enabled = bool(
        settings.AI_EXTERNAL_ENABLED
        and settings.AI_PROVIDER in ("openrouter", "gemini")
    )
    provider_ready = (
        openrouter_ready if settings.AI_PROVIDER == "openrouter"
        else gemini_ready if settings.AI_PROVIDER == "gemini"
        else False
    )
    if not external_enabled:
        ai_state = "disabled"
    elif provider_ready:
        ai_state = "enabled"
    else:
        ai_state = "unavailable"
    catalog = get_ai_catalog(settings)
    active_model = (
        settings.OPENROUTER_MODEL if settings.AI_PROVIDER == "openrouter"
        else settings.GEMINI_MODEL if settings.AI_PROVIDER == "gemini"
        else None
    )
    listed = [m["id"] for m in catalog.get(settings.AI_PROVIDER, [])]
    if active_model not in listed:
        active_model = "openrouter/free" if settings.AI_PROVIDER == "openrouter" and "openrouter/free" in listed else next(iter(listed), None)
    if ai_state == "enabled" and not listed:
        ai_state = "unavailable"
    return {
        "status": ai_state,
        "external_enabled": ai_state == "enabled",
        "configured_provider": settings.AI_PROVIDER,
        "active_model": active_model or None,
        "active_mode": "external_ai" if ai_state == "enabled" else "local_kb_fallback",
        "providers_configured": {
            "openrouter": openrouter_ready,
            "gemini": gemini_ready,
            "local_kb_fallback": True,
        },
        "catalog": catalog,
        "provider_quota": get_provider_quota_summary(settings),
        "third_party_disclosure": "Approved external AI requests are processed by third-party providers (OpenRouter/Gemini). Disabled by default.",
        "rate_limit": settings.AI_RATE_LIMIT,
        "window_seconds": settings.AI_RATE_WINDOW_SECONDS,
    }


_IN_FLIGHT_LOCK = Lock()
_IN_FLIGHT_HASHES: dict[str, float] = {}


@router.post("/chat", response_model=AIChatResponse)
def ai_chat(
    payload: AIChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext | None = Depends(get_optional_actor_context),
):
    settings = get_settings()
    client_ip = extract_client_ip(request)
    rate_key = f"ai:user:{actor.user.id}" if (actor and not actor.is_guest) else f"ai:ip:{client_ip}"
    allowed, retry_after = rate_limiter.allow(
        rate_key,
        limit=settings.AI_RATE_LIMIT,
        window_seconds=settings.AI_RATE_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"AI rate limit reached. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    dedup_key = hashlib.sha256(f"{rate_key}|{payload.provider}|{payload.model}|{payload.reasoning}|{payload.message}".encode()).hexdigest()
    if actor and actor.is_guest:
        dedup_key = hashlib.sha256(f"{actor.guest_id}|{dedup_key}|{payload.incident_id}".encode()).hexdigest()
    with _IN_FLIGHT_LOCK:
        now_ts = time.time()
        if dedup_key in _IN_FLIGHT_HASHES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Duplicate AI request already in progress; please wait.",
                headers={"Retry-After": "2"},
            )
        _IN_FLIGHT_HASHES[dedup_key] = now_ts
    try:
        incident: Incident | None = None
        if payload.incident_id is not None:
            if not actor:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session required for incident context.")
            incident = db.query(Incident).filter(Incident.id == payload.incident_id).first()
            if not incident:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
            check_incident_access(incident, actor)

        turnstile_gated = actor is None and settings.TURNSTILE_ENABLED
        result = generate_ai_reply(
            db,
            payload.message,
            incident,
            provider_choice="local" if turnstile_gated else payload.provider,
            model_choice=payload.model,
            reasoning_level=payload.reasoning,
            history=[{"role": h.role, "content": h.content} for h in payload.history],
        )
        if turnstile_gated and payload.provider != "local" and result.get("mode") == "local_kb_fallback" and not result.get("fallback_reason"):
            result["fallback_reason"] = "verification_required"
    finally:
        with _IN_FLIGHT_LOCK:
            _IN_FLIGHT_HASHES.pop(dedup_key, None)
    record_audit_log(
        db,
        action="AI_CHAT_QUERY",
        resource_type="ai",
        resource_id=str(incident.ticket_number if incident else "general"),
        detail=f"Mode={result['mode']} Provider={result['provider']}",
        actor_id=actor.user.id if actor else None,
        actor_email=actor.user.email if actor else "public-visitor",
        ip_address=hash_client_ip(client_ip),
    )
    db.commit()
    return AIChatResponse(**result)
