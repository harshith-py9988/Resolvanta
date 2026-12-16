"""Operations Command Center, Dependency Mapping, Global Search, Automation, Observability, Digital Twin & War Room."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import redact_secrets, strip_url_query_fragment
from app.models.models import (
    ApiStudioHistory,
    AppNotification,
    Asset,
    AutomationExecution,
    AutomationRule,
    ChangeRequest,
    DiagnosticRun,
    Incident,
    IncidentHistory,
    KnowledgeBaseArticle,
    MonitoredService,
    MonitorWorkspace,
    PostIncidentReview,
    Problem,
    RecoveryApproval,
    ServiceDependency,
    ServiceHealthCheck,
)
from app.routers.analytics import _compute_overview
from app.services.auth_service import ActorContext
from app.services.recovery_service import RECOVERY_ACTIONS, create_recovery_approval


def _ws_key(actor: ActorContext) -> str:
    return actor.guest_id if actor.is_guest and actor.guest_id else "STAFF"


def _scoped_incidents(db: Session, actor: ActorContext):
    q = db.query(Incident).options(joinedload(Incident.assignee))
    if actor.is_guest:
        return q.filter(Incident.guest_session_id == actor.guest_id)
    return q


def _scoped_diag_runs(db: Session, actor: ActorContext):
    q = db.query(DiagnosticRun)
    if actor.is_guest:
        return q.filter(DiagnosticRun.guest_session_id == actor.guest_id)
    return q.filter(DiagnosticRun.guest_session_id.is_(None))


def _scoped_approvals(db: Session, actor: ActorContext):
    q = db.query(RecoveryApproval)
    if actor.is_guest:
        return q.filter(RecoveryApproval.guest_session_id == actor.guest_id)
    return q.filter(RecoveryApproval.guest_session_id.is_(None))


def create_notification(
    db: Session,
    *,
    guest_session_id: str | None,
    title: str,
    message: str,
    severity: str = "info",
    link_path: str = "/workspace",
) -> AppNotification:
    row = AppNotification(
        guest_session_id=guest_session_id,
        title=redact_secrets(title)[:140],
        message=redact_secrets(message)[:300],
        severity=severity if severity in ("info", "warning", "critical") else "info",
        link_path=link_path[:120],
    )
    db.add(row)
    return row


def list_notifications(db: Session, actor: ActorContext) -> list[dict[str, Any]]:
    q = db.query(AppNotification)
    q = q.filter(AppNotification.guest_session_id == actor.guest_id) if actor.is_guest else q.filter(AppNotification.guest_session_id.is_(None))
    rows = q.order_by(AppNotification.created_at.desc()).limit(25).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "message": r.message,
            "severity": r.severity,
            "link_path": r.link_path,
            "is_read": r.is_read,
            "created_at": r.created_at,
        }
        for r in rows
    ]


def get_command_center(db: Session, actor: ActorContext) -> dict[str, Any]:
    """Aggregate live operational state from authorized workspace records."""
    now = datetime.now(UTC)
    warn_cutoff = now + timedelta(hours=2)
    incidents = _scoped_incidents(db, actor).all()
    active = [i for i in incidents if i.status not in ("Resolved", "Closed")]
    critical = [i for i in active if i.priority == "Critical" or i.is_major_incident]
    sla_warnings = [
        {
            "id": i.id,
            "ticket_number": i.ticket_number,
            "title": i.title,
            "priority": i.priority,
            "status": i.status,
            "sla_due_at": i.due_at,
            "breached": bool(i.due_at and i.due_at.replace(tzinfo=UTC) < now),
        }
        for i in active
        if i.due_at and not i.sla_paused_at and i.due_at.replace(tzinfo=UTC) <= warn_cutoff
    ]

    settings = get_settings()
    ws = _ws_key(actor)
    if settings.PRIVATE_LAB_PUBLIC_ENABLED:
        services = db.query(MonitoredService).order_by(MonitoredService.id.asc()).all()
        ws_rows = {
            w.service_id: w
            for w in db.query(MonitorWorkspace).filter(MonitorWorkspace.workspace == ws).all()
        }
    else:
        services = []
        ws_rows = {}
    service_health = []
    for svc in services:
        w = ws_rows.get(svc.id)
        service_health.append(
            {
                "service_key": svc.service_key,
                "name": svc.name,
                "status": w.current_status if w else "Unknown",
                "consecutive_failures": w.consecutive_failures if w else 0,
                "last_latency_ms": w.last_latency_ms if w else None,
                "last_checked_at": w.last_checked_at if w else None,
            }
        )

    runs = _scoped_diag_runs(db, actor).order_by(DiagnosticRun.created_at.desc()).limit(5).all()
    approvals = _scoped_approvals(db, actor).order_by(RecoveryApproval.created_at.desc()).limit(10).all()
    pending_approvals = sum(1 for a in approvals if a.status == "Pending")

    inc_ids = [i.id for i in incidents]
    recent_hist = (
        db.query(IncidentHistory, Incident.ticket_number)
        .join(Incident, Incident.id == IncidentHistory.incident_id)
        .filter(Incident.id.in_(inc_ids))
        .order_by(IncidentHistory.created_at.desc())
        .limit(8)
        .all()
        if inc_ids
        else []
    )
    overview = _compute_overview(incidents)
    ext_enabled = bool(
        settings.AI_EXTERNAL_ENABLED
        and settings.AI_PROVIDER in ("openrouter", "gemini")
        and (
            (settings.AI_PROVIDER == "openrouter" and settings.OPENROUTER_API_KEY)
            or (settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY and settings.GEMINI_UNBILLED_PROJECT_CONFIRMED)
        )
    )
    st = {
        "configured_provider": settings.AI_PROVIDER if ext_enabled else "local",
        "external_enabled": ext_enabled,
        "mode": "External AI Enabled" if ext_enabled else "Local KB",
    }

    return {
        "kpis": {
            "active_incidents": len(active),
            "critical_incidents": len(critical),
            "sla_warnings": len(sla_warnings),
            "services_up": sum(1 for s in service_health if s["status"] == "Up"),
            "services_total": len(service_health),
            "pending_approvals": pending_approvals,
            "recent_investigations": len(runs),
            "sla_compliance_pct": overview.get("sla_compliance_pct"),
            "mttr_hours": overview.get("mttr_hours"),
        },
        "service_health": service_health,
        "critical_list": [
            {
                "id": i.id,
                "ticket_number": i.ticket_number,
                "title": i.title,
                "priority": i.priority,
                "status": i.status,
                "is_major": i.is_major_incident,
            }
            for i in critical[:6]
        ],
        "sla_warning_list": sla_warnings[:6],
        "recent_investigations": [
            {
                "run_id": r.run_id,
                "target": strip_url_query_fragment(r.target) if r.target_mode == "public" else r.target,
                "mode": r.investigation_mode,
                "provider": r.provider,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "created_at": r.created_at,
            }
            for r in runs
        ],
        "recovery_status": [
            {
                "id": a.id,
                "action_key": a.action_key,
                "service_key": a.target_service_key,
                "status": a.status,
                "after_status": a.after_status,
                "created_at": a.created_at,
            }
            for a in approvals[:5]
        ],
        "recent_activity": [
            {
                "id": h.id,
                "ticket_number": ticket_num,
                "action": h.action,
                "to_status": h.to_status,
                "note": h.note,
                "created_at": h.created_at,
            }
            for h, ticket_num in recent_hist
        ],
        "ai_provider_status": {
            "active_provider": st.get("configured_provider") or st.get("provider") or "local",
            "external_enabled": st.get("external_enabled", False),
            "mode": st.get("mode") or ("External AI Enabled" if st.get("external_enabled") else "Local KB"),
        },
    }


def get_dependency_map(
    db: Session,
    actor: ActorContext,
    failed_asset_id: int | None = None,
) -> dict[str, Any]:
    """Return service dependency graph and BFS upstream/downstream failure propagation."""
    assets = db.query(Asset).order_by(Asset.id.asc()).all()
    edges = db.query(ServiceDependency).order_by(ServiceDependency.id.asc()).all()
    ws = _ws_key(actor)
    ws_rows = {
        w.service_id: w
        for w in db.query(MonitorWorkspace).filter(MonitorWorkspace.workspace == ws).all()
    }
    svcs_by_asset: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for svc in db.query(MonitoredService).all():
        if svc.asset_id:
            w = ws_rows.get(svc.id)
            svcs_by_asset[svc.asset_id].append(
                {
                    "service_key": svc.service_key,
                    "name": svc.name,
                    "status": w.current_status if w else "Unknown",
                }
            )

    active_incidents = [i for i in _scoped_incidents(db, actor).all() if i.status not in ("Resolved", "Closed")]
    inc_by_asset: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for inc in active_incidents:
        if inc.asset_id:
            inc_by_asset[inc.asset_id].append(
                {"id": inc.id, "ticket_number": inc.ticket_number, "title": inc.title, "priority": inc.priority}
            )

    # source -> target means source depends on target
    dependents_of: dict[int, list[int]] = defaultdict(list)  # upstream callers impacted if target fails
    dependencies_of: dict[int, list[int]] = defaultdict(list)  # downstream providers
    for e in edges:
        dependents_of[e.target_asset_id].append(e.source_asset_id)
        dependencies_of[e.source_asset_id].append(e.target_asset_id)

    def _bfs(start_id: int, adj: dict[int, list[int]]) -> list[int]:
        visited: list[int] = []
        seen = {start_id}
        q: deque[int] = deque([start_id])
        while q:
            curr = q.popleft()
            for nxt in adj.get(curr, []):
                if nxt not in seen:
                    seen.add(nxt)
                    visited.append(nxt)
                    q.append(nxt)
        return visited

    impact = None
    asset_lookup = {a.id: a for a in assets}
    if failed_asset_id and failed_asset_id in asset_lookup:
        up_ids = _bfs(failed_asset_id, dependents_of)
        down_ids = _bfs(failed_asset_id, dependencies_of)
        related_incs = []
        for aid in [failed_asset_id, *up_ids]:
            related_incs.extend(inc_by_asset.get(aid, []))
        impact = {
            "selected_asset_id": failed_asset_id,
            "selected_asset_tag": asset_lookup[failed_asset_id].asset_tag,
            "upstream_impacted": [
                {"id": aid, "asset_tag": asset_lookup[aid].asset_tag, "name": asset_lookup[aid].name}
                for aid in up_ids
                if aid in asset_lookup
            ],
            "downstream_dependencies": [
                {"id": aid, "asset_tag": asset_lookup[aid].asset_tag, "name": asset_lookup[aid].name}
                for aid in down_ids
                if aid in asset_lookup
            ],
            "related_incidents": related_incs,
            "note": "Simulated dependency propagation based on fictional organizational topology.",
        }

    return {
        "is_simulated": True,
        "nodes": [
            {
                "id": a.id,
                "asset_tag": a.asset_tag,
                "name": a.name,
                "asset_type": a.asset_type,
                "operational_status": a.operational_status,
                "services": svcs_by_asset.get(a.id, []),
                "active_incidents": inc_by_asset.get(a.id, []),
            }
            for a in assets
        ],
        "edges": [
            {
                "id": e.id,
                "source_asset_id": e.source_asset_id,
                "target_asset_id": e.target_asset_id,
                "relationship_type": e.relationship_type,
                "is_simulated": e.is_simulated,
                "notes": e.notes,
            }
            for e in edges
        ],
        "impact": impact,
    }


def global_search(db: Session, actor: ActorContext, query_text: str) -> dict[str, Any]:
    """Search across authorized workspace incidents, problems, changes, assets, KB, and diagnostic runs."""
    term = (query_text or "").strip().lower()
    if len(term) < 2:
        return {"query": query_text, "results": []}

    results: list[dict[str, Any]] = []
    for inc in _scoped_incidents(db, actor).order_by(Incident.id.desc()).limit(100).all():
        if term in inc.ticket_number.lower() or term in inc.title.lower() or term in inc.category.lower():
            results.append(
                {
                    "type": "Incident",
                    "id": inc.id,
                    "title": f"{inc.ticket_number}: {inc.title}",
                    "subtitle": f"{inc.priority} | {inc.status}",
                    "path": "/workspace/incidents",
                }
            )

    pq = db.query(Problem)
    if actor.is_guest:
        pq = pq.filter(Problem.guest_session_id.in_([actor.guest_id, "DEMO_SHARED"]))
    for prb in pq.limit(50).all():
        if term in prb.problem_number.lower() or term in prb.title.lower():
            results.append(
                {
                    "type": "Problem",
                    "id": prb.id,
                    "title": f"{prb.problem_number}: {prb.title}",
                    "subtitle": prb.status,
                    "path": "/workspace/ops",
                }
            )

    cq = db.query(ChangeRequest)
    if actor.is_guest:
        cq = cq.filter(ChangeRequest.guest_session_id.in_([actor.guest_id, "DEMO_SHARED"]))
    for chg in cq.limit(50).all():
        if term in chg.change_number.lower() or term in chg.title.lower():
            results.append(
                {
                    "type": "Change",
                    "id": chg.id,
                    "title": f"{chg.change_number}: {chg.title}",
                    "subtitle": chg.status,
                    "path": "/workspace/ops",
                }
            )

    for ast in db.query(Asset).all():
        if term in ast.asset_tag.lower() or term in ast.name.lower() or term in ast.asset_type.lower():
            results.append(
                {
                    "type": "Asset",
                    "id": ast.id,
                    "title": f"{ast.asset_tag}: {ast.name}",
                    "subtitle": f"{ast.asset_type} | {ast.operational_status}",
                    "path": "/workspace/ops",
                }
            )

    for kb in db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.is_published.is_(True)).all():
        if term in kb.title.lower() or term in kb.category.lower():
            results.append(
                {
                    "type": "KB Article",
                    "id": kb.id,
                    "title": kb.title,
                    "subtitle": kb.category,
                    "path": "/knowledge-base",
                }
            )

    for run in _scoped_diag_runs(db, actor).order_by(DiagnosticRun.created_at.desc()).limit(30).all():
        clean_target = strip_url_query_fragment(run.target) if run.target_mode == "public" else run.target
        if term in run.run_id.lower() or term in clean_target.lower():
            results.append(
                {
                    "type": "Investigation",
                    "id": run.run_id,
                    "title": f"{run.run_id}: {clean_target}",
                    "subtitle": f"{run.investigation_mode} | {run.status}",
                    "path": "/workspace/diagnostics",
                }
            )

    return {"query": query_text, "results": results[:25]}


def ensure_default_automation_rules(db: Session, actor: ActorContext) -> list[AutomationRule]:
    gid = actor.guest_id if actor.is_guest else None
    q = db.query(AutomationRule)
    q = q.filter(AutomationRule.guest_session_id == gid) if actor.is_guest else q.filter(AutomationRule.guest_session_id.is_(None))
    existing = q.order_by(AutomationRule.id.asc()).all()
    if existing:
        return existing

    presets = [
        AutomationRule(
            guest_session_id=gid,
            name="Notify on Repeated Lab Service Failure",
            trigger_type="repeated_service_failure",
            condition_threshold=2,
            action_type="notify",
            is_enabled=True,
        ),
        AutomationRule(
            guest_session_id=gid,
            name="SLA Breach Warning Alert",
            trigger_type="sla_warning",
            condition_threshold=1,
            action_type="notify",
            is_enabled=True,
        ),
        AutomationRule(
            guest_session_id=gid,
            name="Propose Human Recovery on Lab Outage",
            trigger_type="repeated_service_failure",
            condition_threshold=2,
            action_type="request_recovery_approval",
            is_enabled=False,
        ),
    ]
    db.add_all(presets)
    db.commit()
    return q.order_by(AutomationRule.id.asc()).all()


def evaluate_automation_rules(
    db: Session,
    actor: ActorContext,
    *,
    preview_only: bool = False,
    rule_id: int | None = None,
    ip_address: str = "system",
) -> dict[str, Any]:
    """Evaluate automation rules with duplicate-execution prevention and human-approval safety."""
    rules = ensure_default_automation_rules(db, actor)
    if rule_id is not None:
        rules = [r for r in rules if r.id == rule_id]
    if not preview_only and rules:
        # Serialize evaluations in rule order and read current state after waiting.
        rules = (
            db.query(AutomationRule)
            .filter(AutomationRule.id.in_([rule.id for rule in rules]))
            .order_by(AutomationRule.id)
            .populate_existing()
            .with_for_update()
            .all()
        )
    ws = _ws_key(actor)
    gid = actor.guest_id if actor.is_guest else None

    services = {s.id: s for s in db.query(MonitoredService).all()}
    ws_rows = db.query(MonitorWorkspace).filter(MonitorWorkspace.workspace == ws).all()
    now = datetime.now(UTC)
    warn_cutoff = now + timedelta(hours=2)
    sla_incidents = [
        i
        for i in _scoped_incidents(db, actor).all()
        if i.status not in ("Resolved", "Closed")
        and i.due_at
        and not i.sla_paused_at
        and i.due_at.replace(tzinfo=UTC) <= warn_cutoff
    ]

    matches: list[dict[str, Any]] = []
    for rule in rules:
        if not rule.is_enabled and not preview_only:
            continue
        candidates: list[tuple[str, str, int | None, str | None]] = []
        if rule.trigger_type == "repeated_service_failure":
            for w in ws_rows:
                if w.consecutive_failures >= rule.condition_threshold and w.current_status == "Down":
                    svc = services.get(w.service_id)
                    if svc:
                        candidates.append(
                            (
                                f"fail:{svc.service_key}:{w.consecutive_failures}",
                                f"{svc.name} failed {w.consecutive_failures} consecutive checks",
                                w.incident_id,
                                svc.service_key,
                            )
                        )
        elif rule.trigger_type == "sla_warning":
            for inc in sla_incidents:
                candidates.append(
                    (
                        f"sla:{inc.ticket_number}",
                        f"{inc.ticket_number} SLA due at {inc.due_at}",
                        inc.id,
                        None,
                    )
                )

        for dedup_key, summary, inc_id, svc_key in candidates:
            execution_query = (
                db.query(AutomationExecution)
                .filter(AutomationExecution.rule_id == rule.id, AutomationExecution.dedup_key == dedup_key)
            )
            already = execution_query.first() if preview_only else execution_query.with_for_update().first()
            if preview_only:
                matches.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "action_type": rule.action_type,
                        "trigger_summary": summary,
                        "would_skip_duplicate": already is not None,
                    }
                )
                continue

            if already is not None:
                matches.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "status": "skipped_duplicate",
                        "trigger_summary": summary,
                    }
                )
                continue

            action_note = f"Executed {rule.action_type}"
            if rule.action_type == "notify":
                create_notification(
                    db,
                    guest_session_id=gid,
                    title=rule.name,
                    message=summary,
                    severity="warning",
                    link_path="/workspace/incidents" if inc_id else "/workspace/ops",
                )
            elif rule.action_type == "request_recovery_approval" and svc_key:
                matching_action = next(
                    (k for k, v in RECOVERY_ACTIONS.items() if v["service_key"] == svc_key),
                    None,
                )
                if matching_action:
                    app_row = create_recovery_approval(
                        db,
                        actor=actor,
                        ip_address=ip_address,
                        commit=False,
                        action_key=matching_action,
                        service_key=svc_key,
                        reason=f"Automation rule '{rule.name}': {summary}",
                        evidence_summary=summary,
                        incident_id=inc_id,
                    )
                    action_note = f"Created Pending RecoveryApproval #{app_row.id} (requires human approval)"
                else:
                    action_note = "No matching allowlisted lab recovery action"
            elif rule.action_type == "recommend_priority" and inc_id:
                action_note = f"Recommended priority review for incident #{inc_id}"

            db.add(
                AutomationExecution(
                    rule_id=rule.id,
                    guest_session_id=gid,
                    dedup_key=dedup_key,
                    trigger_summary=summary[:255],
                    action_taken=action_note[:255],
                    status="executed",
                    incident_id=inc_id,
                )
            )
            rule.last_triggered_at = now
            matches.append(
                {
                    "rule_id": rule.id,
                    "rule_name": rule.name,
                    "status": "executed",
                    "trigger_summary": summary,
                    "action_taken": action_note,
                }
            )

    if not preview_only:
        db.commit()
    return {"preview_only": preview_only, "results": matches}


def get_observability_summary(db: Session, actor: ActorContext) -> dict[str, Any]:
    """Aggregate sanitized request outcomes, latencies, AI fallbacks, and recovery events."""
    ws = _ws_key(actor)
    runs = _scoped_diag_runs(db, actor).order_by(DiagnosticRun.created_at.desc()).limit(50).all()
    api_q = db.query(ApiStudioHistory)
    api_q = api_q.filter(ApiStudioHistory.guest_session_id == actor.guest_id) if actor.is_guest else api_q.filter(ApiStudioHistory.guest_session_id.is_(None))
    api_rows = api_q.order_by(ApiStudioHistory.created_at.desc()).limit(50).all()
    checks = (
        db.query(ServiceHealthCheck)
        .filter(ServiceHealthCheck.workspace == ws)
        .order_by(ServiceHealthCheck.checked_at.desc())
        .limit(50)
        .all()
    )
    approvals = _scoped_approvals(db, actor).order_by(RecoveryApproval.created_at.desc()).limit(20).all()

    total_probes = len(runs) + len(api_rows) + len(checks)
    failed_probes = (
        sum(1 for r in runs if r.status != "healthy")
        + sum(1 for a in api_rows if not a.passed)
        + sum(1 for c in checks if not c.is_up)
    )
    latencies = [r.duration_ms for r in runs if r.duration_ms > 0] + [a.latency_ms for a in api_rows if a.latency_ms > 0] + [c.latency_ms for c in checks if c.latency_ms > 0]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    error_rate = round((failed_probes / total_probes) * 100, 1) if total_probes else 0.0

    ai_fallbacks: dict[str, int] = defaultdict(int)
    for r in runs:
        if r.fallback_reason:
            ai_fallbacks[r.fallback_reason] += 1

    return {
        "summary": {
            "total_observations": total_probes,
            "failed_observations": failed_probes,
            "error_rate_pct": error_rate,
            "avg_latency_ms": avg_latency,
            "recovery_events": len(approvals),
        },
        "ai_provider_failures": dict(ai_fallbacks),
        "recent_diagnostic_events": [
            {
                "run_id": r.run_id,
                "target": strip_url_query_fragment(r.target) if r.target_mode == "public" else r.target,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "provider": r.provider,
                "fallback_reason": r.fallback_reason,
                "incident_id": r.incident_id,
                "created_at": r.created_at,
            }
            for r in runs[:15]
        ],
        "recent_api_outcomes": [
            {
                "id": a.id,
                "url": strip_url_query_fragment(a.url),
                "method": a.method,
                "status_code": a.status_code,
                "latency_ms": a.latency_ms,
                "passed": a.passed,
                "created_at": a.created_at,
            }
            for a in api_rows[:15]
        ],
        "recent_recovery_events": [
            {
                "id": ap.id,
                "action_key": ap.action_key,
                "service_key": ap.target_service_key,
                "status": ap.status,
                "before_status": ap.before_status,
                "after_status": ap.after_status,
                "incident_id": ap.incident_id,
                "created_at": ap.created_at,
            }
            for ap in approvals[:10]
        ],
    }


def get_incident_war_room(db: Session, actor: ActorContext, incident_id: int) -> dict[str, Any] | None:
    """Unified War Room payload for an authorized incident."""
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        return None
    if actor.is_guest and inc.guest_session_id != actor.guest_id:
        return None

    history = (
        db.query(IncidentHistory)
        .filter(IncidentHistory.incident_id == inc.id)
        .order_by(IncidentHistory.created_at.asc())
        .all()
    )
    diag_runs = _scoped_diag_runs(db, actor).filter(DiagnosticRun.incident_id == inc.id).order_by(DiagnosticRun.created_at.desc()).all()
    approvals = _scoped_approvals(db, actor).filter(RecoveryApproval.incident_id == inc.id).order_by(RecoveryApproval.created_at.desc()).all()
    pir = db.query(PostIncidentReview).filter(PostIncidentReview.incident_id == inc.id).first()
    related_problems = (
        db.query(Problem)
        .filter(Problem.category == inc.category)
        .limit(5)
        .all()
    )
    dep_impact = get_dependency_map(db, actor, failed_asset_id=inc.asset_id)

    return {
        "incident": {
            "id": inc.id,
            "ticket_number": inc.ticket_number,
            "title": inc.title,
            "description": inc.description,
            "category": inc.category,
            "priority": inc.priority,
            "status": inc.status,
            "is_major": inc.is_major_incident,
            "business_impact": inc.severity,
            "root_cause": inc.root_cause,
            "resolution_summary": inc.resolution_summary,
            "asset_id": inc.asset_id,
            "sla_due_at": inc.due_at,
            "created_at": inc.created_at,
        },
        "affected_dependencies": dep_impact.get("impact"),
        "diagnostic_evidence": [
            {
                "run_id": r.run_id,
                "target": strip_url_query_fragment(r.target) if r.target_mode == "public" else r.target,
                "investigation_mode": r.investigation_mode,
                "provider": r.provider,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "report": json.loads(r.report_json),
            }
            for r in diag_runs
        ],
        "related_problems": [
            {
                "id": p.id,
                "problem_number": p.problem_number,
                "title": p.title,
                "status": p.status,
                "workaround": p.workaround,
                "is_known_error": p.is_known_error,
            }
            for p in related_problems
        ],
        "timeline": [
            {
                "id": h.id,
                "action": h.action,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "note": h.note,
                "created_at": h.created_at,
            }
            for h in history
        ],
        "recovery_approvals": [
            {
                "id": a.id,
                "action_key": a.action_key,
                "target_service_key": a.target_service_key,
                "status": a.status,
                "before_status": a.before_status,
                "after_status": a.after_status,
                "execution_note": a.execution_note,
            }
            for a in approvals
        ],
        "post_incident_review": {
            "summary": pir.summary,
            "root_cause": pir.root_cause,
            "lessons_learned": pir.lessons_learned,
            "preventive_actions": pir.preventive_actions,
        }
        if pir
        else None,
    }
