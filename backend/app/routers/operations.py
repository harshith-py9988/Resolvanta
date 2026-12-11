"""Operations Command Center, Dependency Map, Global Search, Notifications, Automation, Observability, Digital Twin & War Room."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import extract_client_ip, hash_client_ip
from app.models.models import (
    AppNotification,
    AutomationExecution,
    AutomationRule,
)
from app.services.auth_service import ActorContext, get_actor_context
from app.services.operations_service import (
    ensure_default_automation_rules,
    evaluate_automation_rules,
    get_command_center,
    get_dependency_map,
    get_incident_war_room,
    get_observability_summary,
    global_search,
    list_notifications,
)

router = APIRouter(prefix="/api/operations", tags=["Operations Platform"])

ALLOWED_TRIGGER_TYPES = {"repeated_service_failure", "sla_warning"}
ALLOWED_ACTION_TYPES = {"notify", "recommend_priority", "request_recovery_approval"}


class AutomationRuleCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    trigger_type: str = Field(..., pattern="^(repeated_service_failure|sla_warning)$")
    condition_threshold: int = Field(default=2, ge=1, le=20)
    action_type: str = Field(..., pattern="^(notify|recommend_priority|request_recovery_approval)$")


@router.get("/command-center")
def command_center_summary(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    return get_command_center(db, actor)


@router.get("/dependencies")
def service_dependencies(
    failed_asset_id: int | None = Query(default=None),
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    return get_dependency_map(db, actor, failed_asset_id=failed_asset_id)


@router.get("/search")
def search_workspace(
    q: str = Query(default="", max_length=100),
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    return global_search(db, actor, q)


@router.get("/notifications")
def get_notifications(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    return list_notifications(db, actor)


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    row = db.query(AppNotification).filter(AppNotification.id == notification_id).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if row.guest_session_id != actor.guest_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    q = db.query(AppNotification)
    q = q.filter(AppNotification.guest_session_id == actor.guest_id) if actor.is_guest else q.filter(AppNotification.guest_session_id.is_(None))
    q.update({AppNotification.is_read: True}, synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.get("/automation/rules")
def list_automation_rules(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    rules = ensure_default_automation_rules(db, actor)
    return [
        {
            "id": r.id,
            "name": r.name,
            "trigger_type": r.trigger_type,
            "condition_threshold": r.condition_threshold,
            "action_type": r.action_type,
            "is_enabled": r.is_enabled,
            "last_triggered_at": r.last_triggered_at,
        }
        for r in rules
    ]


@router.post("/automation/rules", status_code=status.HTTP_201_CREATED)
def create_automation_rule(
    payload: AutomationRuleCreate,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    if payload.trigger_type not in ALLOWED_TRIGGER_TYPES or payload.action_type not in ALLOWED_ACTION_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported rule trigger or action.")
    rule = AutomationRule(
        guest_session_id=actor.guest_id if actor.is_guest else None,
        name=payload.name.strip(),
        trigger_type=payload.trigger_type,
        condition_threshold=payload.condition_threshold,
        action_type=payload.action_type,
        is_enabled=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "name": rule.name, "is_enabled": rule.is_enabled}


@router.patch("/automation/rules/{rule_id}/toggle")
def toggle_automation_rule(
    rule_id: int,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    rule = db.query(AutomationRule).filter(AutomationRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found.")
    if rule.guest_session_id != actor.guest_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    rule.is_enabled = not rule.is_enabled
    db.commit()
    return {"id": rule.id, "is_enabled": rule.is_enabled}


@router.post("/automation/rules/{rule_id}/preview")
def preview_automation_rule(
    rule_id: int,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    rule = db.query(AutomationRule).filter(AutomationRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found.")
    if rule.guest_session_id != actor.guest_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    return evaluate_automation_rules(db, actor, preview_only=True, rule_id=rule_id)


@router.post("/automation/evaluate")
def run_automation_evaluation(
    request: Request,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    try:
        return evaluate_automation_rules(db, actor, preview_only=False, ip_address=hash_client_ip(extract_client_ip(request)))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail="Recovery proposal unavailable for this target.") from exc


@router.get("/automation/executions")
def list_automation_executions(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    q = db.query(AutomationExecution)
    q = q.filter(AutomationExecution.guest_session_id == actor.guest_id) if actor.is_guest else q.filter(AutomationExecution.guest_session_id.is_(None))
    rows = q.order_by(AutomationExecution.created_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "rule_id": r.rule_id,
            "dedup_key": r.dedup_key,
            "trigger_summary": r.trigger_summary,
            "action_taken": r.action_taken,
            "status": r.status,
            "incident_id": r.incident_id,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/observability")
def observability_dashboard(
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    return get_observability_summary(db, actor)


@router.get("/digital-twin")
def digital_twin_lab(
    failed_asset_id: int | None = Query(default=None),
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    dep = get_dependency_map(db, actor, failed_asset_id=failed_asset_id)
    return {
        "mode": "Simulated Service Dependency Map",
        "topology": dep,
        "linked_scenarios": [],
    }


@router.get("/war-room/{incident_id}")
def incident_war_room(
    incident_id: int,
    actor: ActorContext = Depends(get_actor_context),
    db: Session = Depends(get_db),
):
    room = get_incident_war_room(db, actor, incident_id)
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found or not authorized.")
    return room
