"""Diagnostics Center routes: Live checks, API Studio, Browser Check, Reports, Approvals, & Agentic AI."""

import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    extract_client_ip,
    hash_client_ip,
    rate_limiter,
    redact_secrets,
    sanitize_csv_cell,
    strip_url_query_fragment,
)
from app.models.models import (
    ApiStudioCollection,
    ApiStudioHistory,
    DiagnosticRun,
    MonitoredService,
    RecoveryApproval,
)
from app.services.agent_service import (
    active_investigation,
    cancel_investigation,
    run_diagnostic_investigation,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import ActorContext, get_actor_context
from app.services.diagnostics_service import (
    DestinationBlockedError,
    DestinationTier,
    create_ownership_challenge,
    purge_expired_diagnostic_runs,
    resolve_effective_tier,
    run_api_studio_check,
    run_browser_diagnostics,
    validate_public_url,
    verify_ownership_challenge,
)
from app.services.probe_runner import (
    PROBE_TOOLS,
    InProcessProbeQueue,
    ProbeRateLimitError,
)
from app.services.recovery_service import (
    RECOVERY_ACTIONS,
    create_recovery_approval,
    decide_recovery_approval,
    execute_recovery_approval,
)


def limit_diagnostics_requests(request: Request) -> None:
    allowed, retry = rate_limiter.allow(f"diag:{extract_client_ip(request)}", 25, 60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Diagnostics rate limit reached.",
            headers={"Retry-After": str(retry)},
        )


router = APIRouter(
    prefix="/api/diagnostics",
    tags=["Live Diagnostics & Agentic AI"],
    dependencies=[Depends(limit_diagnostics_requests)],
)
_probe_queue = InProcessProbeQueue(validator=validate_public_url)


class InvestigateRequest(BaseModel):
    target_mode: str = Field(default="public", pattern="^(public|private_lab)$")
    url: str | None = Field(default=None, max_length=300)
    service_key: str | None = Field(default=None, max_length=60)
    goal: str = Field(default="Diagnose availability, DNS, HTTP, and TLS health.", min_length=4, max_length=500)
    provider: str = Field(default="rule_based", pattern="^(rule_based|auto|openrouter|gemini)$")
    model: str | None = Field(default=None, max_length=120)
    run_id: str | None = Field(default=None, max_length=32)
    tier: DestinationTier = Field(default=DestinationTier.guest_passive)


class ApiStudioRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=300)
    method: str = Field(default="GET", max_length=10)
    expected_status: int = Field(default=200, ge=100, le=599)
    expected_keys: list[str] = Field(default=[], max_length=15)
    tier: DestinationTier = Field(default=DestinationTier.guest_passive)


class ApiStudioCollectionCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    url: str = Field(..., min_length=8, max_length=300)
    method: str = Field(default="GET", pattern="^(GET|HEAD)$")
    expected_status: int = Field(default=200, ge=100, le=599)
    expected_keys: list[str] = Field(default=[], max_length=15)


class BrowserCheckRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=300)
    tier: DestinationTier = Field(default=DestinationTier.guest_passive)


class ProbeToolRequest(BaseModel):
    tool: str = Field(..., pattern="^(dns_lookup|tls_inspect|http_probe|redirect_trace|header_audit)$")
    url: str = Field(..., min_length=3, max_length=512)
    method: str = Field(default="GET", max_length=10)
    tier: DestinationTier = Field(default=DestinationTier.guest_passive)
    captcha_token: str | None = Field(default=None, max_length=256)


class OwnershipChallengeRequest(BaseModel):
    url: str = Field(..., min_length=3, max_length=300)


class OwnershipVerifyRequest(BaseModel):
    url: str = Field(..., min_length=3, max_length=300)
    method: str = Field(default="well_known", pattern="^(well_known|dns_txt)$")


class ApprovalCreateRequest(BaseModel):
    action_key: str = Field(..., min_length=3, max_length=60)
    service_key: str = Field(..., min_length=3, max_length=60)
    reason: str = Field(..., min_length=5, max_length=1000)
    evidence_summary: str = Field(default="", max_length=2000)
    incident_id: int | None = None


@router.get("/targets")
def list_authorized_targets(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    public_hosts = [h.strip() for h in settings.DIAGNOSTICS_PUBLIC_ALLOWLIST.split(",") if h.strip()]
    lab_services = db.query(MonitoredService).order_by(MonitoredService.id.asc()).all()
    return {
        "policy": "public_destination_policy",
        "default_tier": DestinationTier.guest_passive.value,
        "public_allowlist": public_hosts,
        "public_examples": [f"https://{h}" for h in public_hosts[:3]],
        "private_lab_targets": [{"service_key": s.service_key, "name": s.name} for s in lab_services]
        if (settings.PRIVATE_LAB_PUBLIC_ENABLED and settings.MONITORING_ENABLED and not settings.is_production)
        else [],
    }


@router.post("/ownership/challenge")
def request_ownership_challenge(
    payload: OwnershipChallengeRequest,
    actor: ActorContext = Depends(get_actor_context),
):
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    try:
        return create_ownership_challenge(actor_key, payload.url)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/ownership/verify")
def confirm_ownership_challenge(
    payload: OwnershipVerifyRequest,
    actor: ActorContext = Depends(get_actor_context),
):
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    try:
        return verify_ownership_challenge(actor_key, payload.url, method=payload.method)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/probe")
async def run_probe_tool(
    payload: ProbeToolRequest,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
):
    """Execute a typed diagnostic probe through the isolated queue and abuse controls."""
    if payload.tool not in PROBE_TOOLS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported diagnostic tool.")
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    is_admin = not actor.is_guest and actor.user.role == "admin"
    try:
        _, host, _, _ = validate_public_url(payload.url)
        effective_tier = resolve_effective_tier(
            payload.tier,
            actor_key=actor_key,
            host=host,
            is_admin=is_admin,
            captcha_token=payload.captcha_token,
        )
        return await _probe_queue.enqueue(
            tool_name=payload.tool,
            url=payload.url,
            tier=effective_tier.value,
            method=payload.method,
            session_id=actor_key,
            client_ip=hash_client_ip(extract_client_ip(request)),
        )
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=redact_secrets(str(exc))) from exc
    except ProbeRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/investigate")
def investigate_target(
    payload: InvestigateRequest,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    is_admin = not actor.is_guest and actor.user.role == "admin"
    try:
        effective_tier = payload.tier
        if payload.target_mode == "private_lab" and not get_settings().PRIVATE_LAB_PUBLIC_ENABLED:
            raise DestinationBlockedError("Private lab probes are not available on the public website.")
        if payload.target_mode == "public":
            _, host, _, _ = validate_public_url(payload.url or "")
            effective_tier = resolve_effective_tier(payload.tier, actor_key=actor_key, host=host, is_admin=is_admin)
        with active_investigation(actor_key, payload.run_id) as bound_id:
            result = run_diagnostic_investigation(
                db,
                target_mode=payload.target_mode,
                url=payload.url,
                service_key=payload.service_key,
                goal=payload.goal,
                provider_choice=payload.provider,
                model_choice=payload.model,
                run_id=bound_id,
                tier=effective_tier.value,
            )
    except DestinationBlockedError as exc:
        record_audit_log(
            db,
            actor_id=actor.user.id,
            actor_email=actor.user.email,
            action="DIAGNOSTIC_BLOCKED",
            resource_type="diagnostics",
            resource_id=payload.target_mode,
            detail=redact_secrets(str(exc)),
            ip_address=hash_client_ip(extract_client_ip(request)),
            status="BLOCKED",
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=redact_secrets(str(exc))) from exc

    purge_expired_diagnostic_runs(db)
    clean_target = strip_url_query_fragment(result["target"]) if result["target_mode"] == "public" else result["target"]
    result["target"] = clean_target
    any_failed = not result.get("observations") or any(o.get("status") in ("fail", "blocked", "blocked_or_failed") for o in result.get("observations", []))
    db.add(
        DiagnosticRun(
            run_id=result["run_id"],
            guest_session_id=actor.guest_id if actor.is_guest else None,
            target_mode=result["target_mode"],
            target=clean_target,
            investigation_mode=result["investigation_mode"],
            provider=result["provider"],
            model_name=result.get("model"),
            fallback_reason=result.get("fallback_reason"),
            duration_ms=result["duration_ms"],
            status="issues_detected" if any_failed else "healthy",
            report_json=redact_secrets(json.dumps(result, default=str)),
        )
    )
    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action="DIAGNOSTIC_COMPLETED",
        resource_type="diagnostics",
        resource_id=result["run_id"],
        detail=redact_secrets(f"Mode={result['investigation_mode']} Target={clean_target}"),
        ip_address=hash_client_ip(extract_client_ip(request)),
    )
    db.commit()
    return result


@router.post("/investigate/{run_id}/cancel")
def cancel_active_investigation(
    run_id: str,
    actor: ActorContext = Depends(get_actor_context),
):
    return {"run_id": run_id, "cancelled": cancel_investigation(actor.guest_id or f"user:{actor.user.id}", run_id)}


@router.post("/api-studio")
def run_api_studio(
    payload: ApiStudioRequest,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    is_admin = not actor.is_guest and actor.user.role == "admin"
    try:
        _, host, _, _ = validate_public_url(payload.url)
        effective_tier = resolve_effective_tier(DestinationTier.authorized, actor_key=actor_key, host=host, is_admin=is_admin)
        res = run_api_studio_check(
            payload.url,
            method=payload.method,
            expected_status=payload.expected_status,
            expected_keys=payload.expected_keys,
            tier=effective_tier,
        )
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=redact_secrets(str(exc))) from exc
    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action="API_STUDIO_CHECK",
        resource_type="diagnostics",
        resource_id=res.get("host", "api"),
        detail=redact_secrets(strip_url_query_fragment(res.get("evidence", ""))),
        ip_address=hash_client_ip(extract_client_ip(request)),
    )
    db.add(
        ApiStudioHistory(
            guest_session_id=actor.guest_id if actor.is_guest else None,
            url=strip_url_query_fragment(res.get("url", payload.url)),
            method=res.get("method", payload.method),
            status_code=res.get("status_code"),
            latency_ms=int(res.get("latency_ms") or 0),
            passed=res.get("status") == "pass",
            summary_json=redact_secrets(json.dumps({
                "status_code": res.get("status_code"),
                "expected_status": res.get("expected_status"),
                "is_json": res.get("is_json"),
                "json_valid": res.get("json_valid"),
                "schema_keys": res.get("schema_keys", []),
                "missing_keys": res.get("missing_keys", []),
            })),
        )
    )
    db.commit()
    return res


@router.get("/api-studio/collections")
def list_api_collections(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    q = db.query(ApiStudioCollection)
    q = q.filter(ApiStudioCollection.guest_session_id == actor.guest_id) if actor.is_guest else q.filter(ApiStudioCollection.guest_session_id.is_(None))
    rows = q.order_by(ApiStudioCollection.id.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "url": r.url,
            "method": r.method,
            "expected_status": r.expected_status,
            "expected_keys": json.loads(r.expected_keys_json or "[]"),
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/api-studio/collections", status_code=status.HTTP_201_CREATED)
def create_api_collection(
    payload: ApiStudioCollectionCreate,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    try:
        normalized, _, _, _ = validate_public_url(payload.url)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=redact_secrets(str(exc))) from exc
    row = ApiStudioCollection(
        guest_session_id=actor.guest_id if actor.is_guest else None,
        name=payload.name.strip(),
        url=strip_url_query_fragment(normalized),
        method=payload.method,
        expected_status=payload.expected_status,
        expected_keys_json=json.dumps([k.strip() for k in payload.expected_keys if k.strip()]),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "url": row.url}


@router.delete("/api-studio/collections/{collection_id}")
def delete_api_collection(
    collection_id: int,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    row = db.query(ApiStudioCollection).filter(ApiStudioCollection.id == collection_id).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection item not found.")
    if row.guest_session_id != actor.guest_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/api-studio/history")
def list_api_studio_history(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    q = db.query(ApiStudioHistory)
    q = q.filter(ApiStudioHistory.guest_session_id == actor.guest_id) if actor.is_guest else q.filter(ApiStudioHistory.guest_session_id.is_(None))
    rows = q.order_by(ApiStudioHistory.created_at.desc()).limit(25).all()
    return [
        {
            "id": r.id,
            "url": r.url,
            "method": r.method,
            "status_code": r.status_code,
            "latency_ms": r.latency_ms,
            "passed": r.passed,
            "summary": json.loads(r.summary_json or "{}"),
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/browser-check")
def run_browser_check(
    payload: BrowserCheckRequest,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    actor_key = actor.guest_id or f"user:{actor.user.id}"
    is_admin = not actor.is_guest and actor.user.role == "admin"
    try:
        _, host, _, _ = validate_public_url(payload.url)
        effective_tier = resolve_effective_tier(DestinationTier.authorized, actor_key=actor_key, host=host, is_admin=is_admin)
        res = run_browser_diagnostics(payload.url, tier=effective_tier)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=redact_secrets(str(exc))) from exc
    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action="BROWSER_DIAGNOSTIC_CHECK",
        resource_type="diagnostics",
        resource_id=strip_url_query_fragment(res.get("url", "page")),
        detail=redact_secrets(res.get("evidence", "")),
        ip_address=hash_client_ip(extract_client_ip(request)),
    )
    db.commit()
    return res


def _scoped_reports_query(db: Session, actor: ActorContext):
    q = db.query(DiagnosticRun)
    if actor.is_guest:
        return q.filter(DiagnosticRun.guest_session_id == actor.guest_id)
    return q.filter(DiagnosticRun.guest_session_id.is_(None))


@router.get("/reports")
def list_investigation_reports(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    if purge_expired_diagnostic_runs(db) > 0:
        db.commit()
    rows = _scoped_reports_query(db, actor).order_by(DiagnosticRun.created_at.desc()).limit(30).all()
    return [
        {
            "run_id": r.run_id,
            "target_mode": r.target_mode,
            "target": r.target,
            "investigation_mode": r.investigation_mode,
            "provider": r.provider,
            "model_name": r.model_name,
            "fallback_reason": r.fallback_reason,
            "duration_ms": r.duration_ms,
            "status": r.status,
            "created_at": r.created_at,
            "report": json.loads(r.report_json),
        }
        for r in rows
    ]


@router.get("/reports/export.csv")
def export_investigation_reports_csv(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    rows = _scoped_reports_query(db, actor).order_by(DiagnosticRun.created_at.desc()).limit(100).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Run ID", "Mode", "Target", "Engine", "Provider", "Model", "Fallback", "Status", "Duration (ms)", "Created At"])
    for r in rows:
        writer.writerow(
            [
                sanitize_csv_cell(r.run_id),
                sanitize_csv_cell(r.target_mode),
                sanitize_csv_cell(r.target),
                sanitize_csv_cell(r.investigation_mode),
                sanitize_csv_cell(r.provider),
                sanitize_csv_cell(r.model_name or ""),
                sanitize_csv_cell(r.fallback_reason or ""),
                sanitize_csv_cell(r.status),
                r.duration_ms,
                r.created_at.isoformat() if r.created_at else "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="resolvanta_investigation_reports.csv"'},
    )


@router.get("/approvals/actions")
def list_recovery_actions(actor: ActorContext = Depends(get_actor_context)):
    settings = get_settings()
    enabled = settings.MONITORING_ENABLED and not settings.is_production
    return {
        "enabled": enabled,
        "actions": [{"action_key": k, **v} for k, v in RECOVERY_ACTIONS.items()] if enabled else [],
    }


def _serialize_approval(a: RecoveryApproval) -> dict:
    return {
        "id": a.id,
        "action_key": a.action_key,
        "target_service_key": a.target_service_key,
        "reason": a.reason,
        "expected_outcome": a.expected_outcome,
        "risk_level": a.risk_level,
        "rollback_instructions": a.rollback_instructions,
        "evidence_summary": a.evidence_summary,
        "status": a.status,
        "before_status": a.before_status,
        "after_status": a.after_status,
        "execution_note": a.execution_note,
        "incident_id": a.incident_id,
        "expires_at": a.expires_at,
        "executed_at": a.executed_at,
        "created_at": a.created_at,
    }


@router.get("/approvals")
def list_approvals(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    q = db.query(RecoveryApproval)
    if actor.is_guest:
        q = q.filter(RecoveryApproval.guest_session_id == actor.guest_id)
    else:
        q = q.filter(RecoveryApproval.guest_session_id.is_(None))
    return [_serialize_approval(a) for a in q.order_by(RecoveryApproval.created_at.desc()).limit(30).all()]


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
def propose_approval(
    payload: ApprovalCreateRequest,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    try:
        row = create_recovery_approval(
            db,
            actor,
            payload.action_key,
            payload.service_key,
            payload.reason,
            payload.evidence_summary,
            payload.incident_id,
            extract_client_ip(request),
        )
        return _serialize_approval(row)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/approvals/{approval_id}/approve")
def approve_and_execute(
    approval_id: int,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    try:
        row = execute_recovery_approval(db, actor, approval_id, extract_client_ip(request))
        return _serialize_approval(row)
    except DestinationBlockedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/approvals/{approval_id}/{decision}")
def reject_or_cancel(
    approval_id: int,
    decision: str,
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    if decision not in ("reject", "cancel"):
        raise HTTPException(status_code=400, detail="Decision must be 'reject' or 'cancel'.")
    new_status = "Rejected" if decision == "reject" else "Cancelled"
    try:
        row = decide_recovery_approval(db, actor, approval_id, new_status, extract_client_ip(request))
        return _serialize_approval(row)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
