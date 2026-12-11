"""Controlled private-lab self-healing registry and atomic human-approval execution."""

import hashlib
import os
import secrets
import subprocess
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import (
    Incident,
    IncidentComment,
    IncidentHistory,
    RecoveryApproval,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import ActorContext, check_incident_access
from app.services.diagnostics_service import (
    DestinationBlockedError,
    run_private_lab_probe,
)

LAB_CTL_PATH = os.getenv("PRIVATE_LAB_CTL_PATH", "")

RECOVERY_ACTIONS: dict[str, dict[str, str]] = {
    "restore_lab_api": {
        "label": "Restore Disposable Lab Ticket API (SCEN-02)",
        "service_key": "lab-api-8102",
        "scenario": "02",
        "risk_level": "Low",
        "expected_outcome": "Disposable lab API on 127.0.0.1:8102 responds HTTP 200 on /api/v2/tickets.",
        "rollback_instructions": "Run lab_ctl.ps1 -Action start -Scenario 02 to re-inject the simulated fault.",
    },
    "restore_lab_server": {
        "label": "Restore Disposable Lab Web Server (SCEN-03)",
        "service_key": "lab-srv-8103",
        "scenario": "03",
        "risk_level": "Low",
        "expected_outcome": "Disposable lab server on 127.0.0.1:8103 starts and returns HTTP 200 on /health.",
        "rollback_instructions": "Run lab_ctl.ps1 -Action stop -Scenario 03 to stop the disposable server.",
    },
    "restore_lab_http": {
        "label": "Restore Disposable Lab Reports Route (SCEN-06)",
        "service_key": "lab-http-8106",
        "scenario": "06",
        "risk_level": "Low",
        "expected_outcome": "Disposable lab reports endpoint on 127.0.0.1:8106 returns HTTP 200.",
        "rollback_instructions": "Run lab_ctl.ps1 -Action start -Scenario 06 to re-inject the simulated HTTP 404 fault.",
    },
    "restore_lab_crash": {
        "label": "Restore Disposable Lab Crash Service (SCEN-07)",
        "service_key": "lab-err-8107",
        "scenario": "07",
        "risk_level": "Low",
        "expected_outcome": "Disposable lab crash service on 127.0.0.1:8107 recovers from HTTP 500.",
        "rollback_instructions": "Run lab_ctl.ps1 -Action start -Scenario 07 to re-inject the simulated crash.",
    },
    "restore_lab_upstream": {
        "label": "Resolve Disposable Lab Port Conflict (SCEN-13)",
        "service_key": "lab-port-8113",
        "scenario": "13",
        "risk_level": "Low",
        "expected_outcome": "Disposable lab port 127.0.0.1:8113 conflict clears cleanly.",
        "rollback_instructions": "Run lab_ctl.ps1 -Action start -Scenario 13 to re-inject the simulated conflict.",
    },
}


def _ensure_recovery_allowed() -> None:
    settings = get_settings()
    if not settings.MONITORING_ENABLED or settings.is_production:
        raise DestinationBlockedError("Private lab recovery is disabled in this environment.")


def _params_hash(action_key: str, service_key: str, scenario: str) -> str:
    return hashlib.sha256(f"{action_key}|{service_key}|{scenario}".encode()).hexdigest()


def create_recovery_approval(
    db: Session,
    actor: ActorContext,
    action_key: str,
    service_key: str,
    reason: str,
    evidence_summary: str,
    incident_id: int | None,
    ip_address: str,
    *,
    commit: bool = True,
) -> RecoveryApproval:
    _ensure_recovery_allowed()
    spec = RECOVERY_ACTIONS.get(action_key)
    if not spec or spec["service_key"] != service_key:
        raise ValueError("Invalid recovery action or mismatched target service.")

    if incident_id is not None:
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc:
            raise ValueError("Linked incident not found.")
        check_incident_access(inc, actor)

    before_probe = run_private_lab_probe(db, service_key)
    before_status = f"{before_probe.get('status')} (HTTP {before_probe.get('status_code')})"
    now = datetime.now(UTC)

    row = RecoveryApproval(
        approval_token=secrets.token_urlsafe(24),
        guest_session_id=actor.guest_id if actor.is_guest else None,
        action_key=action_key,
        target_service_key=service_key,
        params_hash=_params_hash(action_key, service_key, spec["scenario"]),
        reason=reason.strip(),
        expected_outcome=spec["expected_outcome"],
        risk_level=spec["risk_level"],
        rollback_instructions=spec["rollback_instructions"],
        evidence_summary=evidence_summary.strip() or str(before_probe.get("evidence", "")),
        status="Pending",
        before_status=before_status,
        incident_id=incident_id,
        expires_at=now + timedelta(minutes=5),
    )
    db.add(row)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action="RECOVERY_PROPOSED",
        resource_type="recovery_approval",
        resource_id=str(row.id),
        detail=f"Proposed {action_key} on {service_key}",
        ip_address=ip_address,
    )
    if commit:
        db.commit()
        db.refresh(row)
    return row


def _check_approval_scope(row: RecoveryApproval, actor: ActorContext) -> None:
    if row.guest_session_id != actor.guest_id:
        raise PermissionError("Access denied for this guest workspace approval.")


def execute_recovery_approval(
    db: Session,
    actor: ActorContext,
    approval_id: int,
    ip_address: str,
) -> RecoveryApproval:
    _ensure_recovery_allowed()
    row = db.query(RecoveryApproval).filter(RecoveryApproval.id == approval_id).with_for_update().first()
    if not row:
        raise LookupError("Approval record not found.")
    _check_approval_scope(row, actor)

    spec = RECOVERY_ACTIONS.get(row.action_key)
    if not spec or spec["service_key"] != row.target_service_key:
        raise ValueError("Recovery action is no longer in the allowlist.")
    if row.params_hash != _params_hash(row.action_key, row.target_service_key, spec["scenario"]):
        raise ValueError("Approval parameter binding mismatch.")

    now = datetime.now(UTC)
    exp = row.expires_at.replace(tzinfo=UTC) if row.expires_at.tzinfo is None else row.expires_at
    if exp <= now:
        db.query(RecoveryApproval).filter(RecoveryApproval.id == approval_id, RecoveryApproval.status == "Pending").update(
            {"status": "Expired"}, synchronize_session=False
        )
        db.commit()
        raise RuntimeError("Approval expired; please submit a fresh recovery proposal.")

    # Atomic conditional transition prevents replay and concurrent double-execution
    claimed = (
        db.query(RecoveryApproval)
        .filter(RecoveryApproval.id == approval_id, RecoveryApproval.status == "Pending",
                RecoveryApproval.expires_at > datetime.now(UTC), RecoveryApproval.guest_session_id == actor.guest_id,
                RecoveryApproval.params_hash == row.params_hash)
        .update({"status": "Executing"}, synchronize_session=False)
    )
    db.commit()
    if claimed != 1:
        raise RuntimeError("Approval was already executed, rejected, or cancelled.")

    succeeded = False
    after_status = "Not verified"
    try:
        if not os.path.isfile(LAB_CTL_PATH):
            raise FileNotFoundError
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", LAB_CTL_PATH,
             "-Action", "restore", "-Scenario", spec["scenario"]],
            capture_output=True, timeout=15, shell=False, check=False,
        )
        after_probe = run_private_lab_probe(db, row.target_service_key)
        after_status = f"{after_probe.get('status')} (HTTP {after_probe.get('status_code')})"
        succeeded = proc.returncode == 0 and after_probe.get("status") == "pass"
        exec_note = f"Controller exit {proc.returncode}. Retest: {after_status}."
    except (OSError, subprocess.TimeoutExpired, DestinationBlockedError) as exc:
        exec_note = f"Recovery could not be verified: {type(exc).__name__}."

    row.status = "Executed" if succeeded else "Failed"
    row.after_status = after_status
    row.execution_note = exec_note
    row.executed_at = datetime.now(UTC)

    if row.incident_id:
        inc = db.query(Incident).filter(Incident.id == row.incident_id).first()
        if inc:
            note = (
                f"Approved recovery '{row.action_key}' ({row.status}) on {row.target_service_key}. "
                f"Before: {row.before_status} -> After retest: {after_status}. Manual closure verification required."
            )
            db.add(IncidentComment(incident_id=inc.id, author_id=actor.user.id, body=note, is_internal=False))
            db.add(
                IncidentHistory(
                    incident_id=inc.id,
                    actor_id=actor.user.id,
                    from_status=inc.status,
                    to_status=inc.status,
                    action="RECOVERY_VERIFICATION",
                    note=note,
                )
            )

    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action="RECOVERY_EXECUTED" if succeeded else "RECOVERY_FAILED",
        resource_type="recovery_approval",
        resource_id=str(row.id),
        detail=f"{row.action_key} on {row.target_service_key}: {row.before_status} -> {after_status}",
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(row)
    return row


def decide_recovery_approval(
    db: Session,
    actor: ActorContext,
    approval_id: int,
    new_status: str,
    ip_address: str,
) -> RecoveryApproval:
    if new_status not in {"Rejected", "Cancelled"}:
        raise ValueError("Invalid approval decision.")
    row = db.query(RecoveryApproval).filter(RecoveryApproval.id == approval_id).with_for_update().first()
    if not row:
        raise LookupError("Approval record not found.")
    _check_approval_scope(row, actor)
    claimed = (
        db.query(RecoveryApproval)
        .filter(RecoveryApproval.id == approval_id, RecoveryApproval.status == "Pending")
        .update({"status": new_status}, synchronize_session=False)
    )
    if claimed != 1:
        db.rollback()
        raise RuntimeError("Approval was already processed.")
    record_audit_log(
        db,
        actor_id=actor.user.id,
        actor_email=actor.user.email,
        action=f"RECOVERY_{new_status.upper()}",
        resource_type="recovery_approval",
        resource_id=str(approval_id),
        detail=f"{new_status} {row.action_key} on {row.target_service_key}",
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(row)
    return row
