"""Dashboard KPIs, Service Desk Analytics, and CSV Export (computed from live DB records)."""

import csv
import io
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import extract_client_ip, sanitize_csv_cell
from app.models.models import (
    Asset,
    AutomationExecution,
    ChangeRequest,
    DiagnosticRun,
    Incident,
    IncidentHistory,
    KnowledgeBaseArticle,
    Problem,
    RecoveryApproval,
    ServiceHealthCheck,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import ActorContext, get_actor_context

router = APIRouter(prefix="/api/analytics", tags=["Dashboard & Analytics"])


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _sla_metrics(resolved: list[Incident]) -> tuple[float, int]:
    measured = [i for i in resolved if i.due_at and i.resolved_at]
    breaches = sum(_ensure_utc(i.resolved_at) > _ensure_utc(i.due_at) for i in measured)
    percentage = round(100 * (len(measured) - breaches) / len(measured), 1) if measured else 100.0
    return percentage, breaches


def _compute_overview(incidents: list[Incident]) -> dict:
    total = len(incidents)
    resolved = [i for i in incidents if i.status in ("Resolved", "Closed")]
    resolution_rate_pct = round((len(resolved) / total) * 100, 1) if total else 0.0

    durations_hours: list[float] = []
    for i in resolved:
        if i.resolved_at and i.created_at:
            delta = _ensure_utc(i.resolved_at) - _ensure_utc(i.created_at)
            durations_hours.append(max(0.0, delta.total_seconds() / 3600.0))
    mttr_hours = round(sum(durations_hours) / len(durations_hours), 2) if durations_hours else 0.0
    sla_compliance_pct, sla_breaches = _sla_metrics(resolved)

    by_category = [{"name": k, "count": v} for k, v in Counter(i.category for i in incidents).most_common()]
    by_priority = [{"name": k, "count": v} for k, v in Counter(i.priority for i in incidents).items()]
    by_escalation = [{"level": k, "count": v} for k, v in Counter(i.escalation_level for i in incidents).items()]

    monthly_map: dict[str, int] = defaultdict(int)
    for i in incidents:
        if i.created_at:
            monthly_map[i.created_at.strftime("%Y-%m")] += 1
    monthly_trends = [{"month": m, "count": monthly_map[m]} for m in sorted(monthly_map.keys())]

    eng_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"assigned": 0, "resolved": 0})
    for i in incidents:
        if i.assignee:
            name = i.assignee.full_name
            eng_stats[name]["assigned"] += 1
            if i.status in ("Resolved", "Closed"):
                eng_stats[name]["resolved"] += 1
    engineer_performance = [{"engineer": k, **v} for k, v in eng_stats.items()]

    return {
        "total_incidents": total,
        "resolution_rate_pct": resolution_rate_pct,
        "avg_resolution_hours": mttr_hours,
        "mttr_hours": mttr_hours,
        "sla_compliance_pct": sla_compliance_pct,
        "sla_breaches": sla_breaches,
        "by_category": by_category,
        "by_priority": by_priority,
        "by_escalation": by_escalation,
        "monthly_trends": monthly_trends,
        "engineer_performance": engineer_performance,
    }


@router.get("/dashboard")
def get_dashboard(
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    query = db.query(Incident)
    if actor.is_guest:
        query = query.filter(Incident.guest_session_id == actor.guest_id)
        is_scoped = True
    else:
        query = query.filter(Incident.guest_session_id.is_(None))
        role_name = actor.user.role.name if actor.user.role else "Employee"
        is_scoped = role_name == "Employee"
        if is_scoped:
            query = query.filter(Incident.reporter_id == actor.user.id)

    incidents = query.all()
    now = datetime.now(UTC)

    status_counts = Counter(i.status for i in incidents)
    overdue_count = sum(
        1
        for i in incidents
        if i.status not in ("Resolved", "Closed", "Waiting for user")
        and i.due_at
        and _ensure_utc(i.due_at) < now
    )

    resolved_or_closed = [i for i in incidents if i.status in ("Resolved", "Closed")]
    sla_compliance_pct, _ = _sla_metrics(resolved_or_closed)

    hist_query = db.query(IncidentHistory).options(
        joinedload(IncidentHistory.actor), joinedload(IncidentHistory.incident)
    )
    own_ids = [i.id for i in incidents]
    hist_rows = (
        hist_query.filter(IncidentHistory.incident_id.in_(own_ids))
        .order_by(IncidentHistory.created_at.desc())
        .limit(10)
        .all()
        if own_ids
        else []
    )

    recent_activity = [
        {
            "id": h.id,
            "ticket_number": h.incident.ticket_number if h.incident else "",
            "actor_name": h.actor.full_name if h.actor else "System",
            "action": h.action,
            "to_status": h.to_status,
            "note": h.note,
            "created_at": h.created_at.isoformat(),
        }
        for h in hist_rows
    ]

    return {
        "total_incidents": len(incidents),
        "open_incidents": status_counts.get("Open", 0),
        "assigned_incidents": status_counts.get("Assigned", 0),
        "in_progress_incidents": status_counts.get("In Progress", 0),
        "waiting_incidents": status_counts.get("Waiting for user", 0),
        "resolved_incidents": status_counts.get("Resolved", 0),
        "closed_incidents": status_counts.get("Closed", 0),
        "overdue_incidents": overdue_count,
        "sla_compliance_pct": sla_compliance_pct,
        "recent_activity": recent_activity,
    }


def _scoped_analytics_incidents(db: Session, actor: ActorContext) -> list[Incident]:
    query = db.query(Incident).options(joinedload(Incident.reporter), joinedload(Incident.assignee))
    if actor.is_guest:
        return query.filter(Incident.guest_session_id == actor.guest_id).order_by(Incident.created_at.desc()).all()
    role_name = actor.user.role.name if actor.user.role else "Employee"
    if role_name not in ("Support Engineer", "Administrator"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )
    return query.filter(Incident.guest_session_id.is_(None)).order_by(Incident.created_at.desc()).all()


@router.get("/overview")
def get_analytics_overview(
    days: int | None = Query(default=None, ge=1, le=365),
    category: str | None = Query(default=None, max_length=80),
    priority: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    all_incidents = _scoped_analytics_incidents(db, actor)
    incidents = list(all_incidents)
    now = datetime.now(UTC)
    prev_count = None
    if days is not None:
        cutoff = now - timedelta(days=days)
        prev_cutoff = cutoff - timedelta(days=days)
        prev_count = sum(
            1 for i in incidents if i.created_at and prev_cutoff <= _ensure_utc(i.created_at) < cutoff
        )
        incidents = [i for i in incidents if i.created_at and _ensure_utc(i.created_at) >= cutoff]
    if category:
        incidents = [i for i in incidents if i.category == category]
    if priority:
        incidents = [i for i in incidents if i.priority == priority]
    base = _compute_overview(incidents)

    resolved = [i for i in incidents if i.status in ("Resolved", "Closed")]
    acked = [i for i in incidents if i.acknowledged_at and i.created_at]
    mtta_minutes = (
        round(sum(max(0.0, (_ensure_utc(i.acknowledged_at) - _ensure_utc(i.created_at)).total_seconds() / 60.0) for i in acked) / len(acked), 1)
        if acked
        else None
    )
    fcr_count = sum(1 for i in resolved if i.reopened_count == 0 and i.escalation_level == "L1")
    fcr_rate_pct = round((fcr_count / len(resolved)) * 100, 1) if resolved else None
    reopen_rate_pct = round((sum(1 for i in incidents if i.reopened_count > 0) / len(incidents)) * 100, 1) if incidents else None
    recurrence_rate_pct = round((sum(1 for i in incidents if i.problem_id is not None) / len(incidents)) * 100, 1) if incidents else None

    prb_q = db.query(Problem)
    chg_q = db.query(ChangeRequest)
    if actor.is_guest:
        prb_q = prb_q.filter(Problem.guest_session_id.in_([actor.guest_id, "DEMO_SHARED"]))
        chg_q = chg_q.filter(ChangeRequest.guest_session_id.in_([actor.guest_id, "DEMO_SHARED"]))
    else:
        prb_q = prb_q.filter(Problem.guest_session_id.is_(None))
        chg_q = chg_q.filter(ChangeRequest.guest_session_id.is_(None))
    problems = prb_q.all()
    problem_resolution_rate_pct = (
        round((sum(1 for p in problems if p.status in ("Resolved", "Closed")) / len(problems)) * 100, 1)
        if problems
        else None
    )
    completed_changes = [
        c for c in chg_q.all() if c.status in ("Verified (Simulated)", "Rolled Back (Simulated)")
    ]
    change_success_rate_pct = (
        round((sum(1 for c in completed_changes if c.status != "Rolled Back (Simulated)") / len(completed_changes)) * 100, 1)
        if completed_changes
        else None
    )

    asset_map = {a.id: a for a in db.query(Asset).all()}
    asset_counts = Counter(i.asset_id for i in incidents if i.asset_id)
    asset_incident_frequency = [
        {
            "asset_id": aid,
            "asset_tag": asset_map[aid].asset_tag if aid in asset_map else f"AST-{aid}",
            "name": asset_map[aid].name if aid in asset_map else "Unknown",
            "count": cnt,
        }
        for aid, cnt in asset_counts.most_common(8)
    ]

    checks = db.query(ServiceHealthCheck).filter_by(workspace=actor.guest_id or "staff").all()
    monitored_service_availability_pct = (
        round((sum(1 for c in checks if c.is_up) / len(checks)) * 100, 1) if checks else None
    )

    inc_categories = {i.category for i in incidents}
    kb_categories = {k.category for k in db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.is_published == True).all()}
    kb_coverage_pct = (
        round((len(inc_categories & kb_categories) / len(inc_categories)) * 100, 1) if inc_categories else None
    )

    diag_q = db.query(DiagnosticRun)
    app_q = db.query(RecoveryApproval)
    if actor.is_guest:
        diag_q = diag_q.filter(DiagnosticRun.guest_session_id == actor.guest_id)
        app_q = app_q.filter(RecoveryApproval.guest_session_id == actor.guest_id)
    else:
        diag_q = diag_q.filter(DiagnosticRun.guest_session_id.is_(None))
        app_q = app_q.filter(RecoveryApproval.guest_session_id.is_(None))

    diag_runs = diag_q.all()
    approvals = app_q.all()

    investigation_success_rate_pct = (
        round((sum(1 for d in diag_runs if d.status == "healthy") / len(diag_runs)) * 100, 1)
        if diag_runs
        else None
    )
    mean_diagnose_ms = (
        round(sum(d.duration_ms for d in diag_runs) / len(diag_runs), 1)
        if diag_runs
        else None
    )
    local_fallback_frequency_pct = (
        round((sum(1 for d in diag_runs if d.fallback_reason is not None) / len(diag_runs)) * 100, 1)
        if diag_runs
        else None
    )
    ai_provider_reliability = [{"provider": k, "count": v} for k, v in Counter(d.provider for d in diag_runs).most_common()]

    executed_approvals = [a for a in approvals if a.status in {"Executed", "Failed"}]
    recovery_success_rate_pct = (
        round((sum(1 for a in executed_approvals if a.status == "Executed" and str(a.after_status).startswith("pass")) / len(executed_approvals)) * 100, 1)
        if executed_approvals
        else None
    )
    approval_outcomes = {
        "total": len(approvals),
        "executed": sum(1 for a in approvals if a.status == "Executed"),
        "rejected": sum(1 for a in approvals if a.status == "Rejected"),
        "cancelled": sum(1 for a in approvals if a.status == "Cancelled"),
        "pending": sum(1 for a in approvals if a.status == "Pending"),
    }

    auto_q = db.query(AutomationExecution)
    auto_q = auto_q.filter(AutomationExecution.guest_session_id == actor.guest_id) if actor.is_guest else auto_q.filter(AutomationExecution.guest_session_id.is_(None))
    auto_rows = auto_q.all()
    automation_outcomes = {
        "total": len(auto_rows),
        "executed": sum(1 for a in auto_rows if a.status == "executed"),
        "skipped_duplicate": sum(1 for a in auto_rows if a.status == "skipped_duplicate"),
    }
    root_cause_distribution = [
        {"cause": k, "count": v}
        for k, v in Counter((i.root_cause or "").strip()[:80] for i in incidents if (i.root_cause or "").strip()).most_common(6)
    ]

    base.update(
        {
            "mttd_minutes": None,
            "mtta_minutes": mtta_minutes,
            "fcr_rate_pct": fcr_rate_pct,
            "reopen_rate_pct": reopen_rate_pct,
            "recurrence_rate_pct": recurrence_rate_pct,
            "problem_resolution_rate_pct": problem_resolution_rate_pct,
            "change_success_rate_pct": change_success_rate_pct,
            "monitored_service_availability_pct": monitored_service_availability_pct,
            "kb_coverage_pct": kb_coverage_pct,
            "asset_incident_frequency": asset_incident_frequency,
            "investigation_success_rate_pct": investigation_success_rate_pct,
            "mean_diagnose_ms": mean_diagnose_ms,
            "recovery_success_rate_pct": recovery_success_rate_pct,
            "approval_outcomes": approval_outcomes,
            "local_fallback_frequency_pct": local_fallback_frequency_pct,
            "ai_provider_reliability": ai_provider_reliability,
            "automation_outcomes": automation_outcomes,
            "root_cause_distribution": root_cause_distribution,
            "period_comparison": (
                {"days": days, "current_incidents": len(incidents), "previous_incidents": prev_count, "delta": len(incidents) - prev_count}
                if days is not None and prev_count is not None
                else None
            ),
        }
    )
    return base


@router.get("/demo-benchmark")
def get_demo_benchmark_analytics(db: Session = Depends(get_db)):
    """Read-only aggregate analytics across the shared 1,500-incident fictional benchmark."""
    incidents = (
        db.query(Incident)
        .options(joinedload(Incident.assignee))
        .filter(Incident.guest_session_id == "DEMO_SHARED")
        .all()
    )
    return _compute_overview(incidents)


@router.get("/export.csv")
def export_incidents_csv(
    request: Request,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    incidents = _scoped_analytics_incidents(db, actor)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Ticket Number",
            "Ticket Type",
            "Queue",
            "Title",
            "Category",
            "Subcategory",
            "Priority",
            "Impact",
            "Urgency",
            "Severity",
            "Escalation",
            "Status",
            "Reporter",
            "Assignee",
            "Satisfaction Rating",
            "Created At",
            "Resolved At",
            "Closed At",
            "Reopened Count",
            "Root Cause",
            "Resolution Summary",
        ]
    )
    for inc in incidents:
        row = [
            inc.ticket_number,
            inc.ticket_type or "Incident",
            inc.queue_name or "General L1",
            inc.title,
            inc.category,
            inc.subcategory,
            inc.priority,
            inc.impact,
            inc.urgency,
            inc.severity,
            inc.escalation_level,
            inc.status,
            inc.reporter.full_name if inc.reporter else "",
            inc.assignee.full_name if inc.assignee else "Unassigned",
            inc.satisfaction_rating if inc.satisfaction_rating is not None else "",
            inc.created_at.isoformat() if inc.created_at else "",
            inc.resolved_at.isoformat() if inc.resolved_at else "",
            inc.closed_at.isoformat() if inc.closed_at else "",
            inc.reopened_count,
            inc.root_cause,
            inc.resolution_summary,
        ]
        writer.writerow([sanitize_csv_cell(col) for col in row])

    record_audit_log(
        db,
        action="ANALYTICS_CSV_EXPORTED",
        resource_type="analytics",
        resource_id=actor.guest_id[:12] if actor.is_guest and actor.guest_id else str(actor.user.id),
        detail=f"Exported {len(incidents)} authorized incident rows to CSV.",
        actor_id=actor.user.id,
        actor_email="guest-session@local" if actor.is_guest else actor.user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=resolvanta_incidents_analytics.csv"},
    )
