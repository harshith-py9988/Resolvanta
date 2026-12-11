"""Troubleshooting Lab endpoints (strictly simulated IT diagnostics — no OS execution)."""

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.models import TroubleshootingScenario, User
from app.schemas.schemas import ScenarioOut, SimulatedCommand
from app.services.auth_service import get_current_user


def _require_private_lab_enabled() -> None:
    if not get_settings().PRIVATE_LAB_PUBLIC_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Private practice lab is not exposed on the public website.",
        )


router = APIRouter(
    prefix="/api/lab",
    tags=["Troubleshooting Lab"],
    dependencies=[Depends(_require_private_lab_enabled)],
)


def _serialize_scenario(row: TroubleshootingScenario) -> ScenarioOut:
    cmds = [SimulatedCommand(**c) for c in json.loads(row.diagnostic_commands_json)]
    return ScenarioOut(
        id=row.id,
        slug=row.slug,
        title=row.title,
        category=row.category,
        difficulty=row.difficulty,
        problem_description=row.problem_description,
        symptoms=json.loads(row.symptoms_json),
        diagnostic_commands=cmds,
        troubleshooting_steps=json.loads(row.troubleshooting_steps_json),
        root_cause=row.root_cause,
        recommended_resolution=row.recommended_resolution,
        verification_procedure=row.verification_procedure,
        expected_final_status=row.expected_final_status,
    )


@router.get("/scenarios", response_model=list[ScenarioOut])
def list_scenarios(
    category: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    query = db.query(TroubleshootingScenario)
    if category:
        query = query.filter(TroubleshootingScenario.category == category)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                TroubleshootingScenario.title.ilike(term),
                TroubleshootingScenario.problem_description.ilike(term),
                TroubleshootingScenario.category.ilike(term),
            )
        )
    rows = query.order_by(TroubleshootingScenario.id.asc()).all()
    return [_serialize_scenario(r) for r in rows]


@router.get("/scenarios/{scenario_id}", response_model=ScenarioOut)
def get_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(TroubleshootingScenario).filter(TroubleshootingScenario.id == scenario_id).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")
    return _serialize_scenario(row)
