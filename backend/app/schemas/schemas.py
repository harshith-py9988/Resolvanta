"""Pydantic request and response schemas for Resolvanta API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

RoleName = Literal["Employee", "Support Engineer", "Administrator"]
IncidentStatus = Literal["Open", "Assigned", "In Progress", "Waiting for user", "Resolved", "Closed"]
PriorityLevel = Literal["Low", "Medium", "High", "Critical"]
ImpactUrgencyLevel = Literal["Low", "Medium", "High"]
SeverityLevel = Literal["Minor", "Moderate", "Major", "Critical"]
EscalationLevel = Literal["L1", "L2", "L3"]


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=180)
    password: str = Field(..., min_length=4, max_length=128)


class UserSummary(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    department: str
    is_active: bool
    permissions: list[str] = []

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)
    role_name: RoleName = "Employee"
    department: str = Field(default="General", min_length=2, max_length=100)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role_name: RoleName | None = None
    department: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None


class IncidentCreate(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    category: str = Field(..., min_length=2, max_length=80)
    subcategory: str = Field(default="General", min_length=2, max_length=80)
    priority: PriorityLevel | None = None
    impact: ImpactUrgencyLevel = "Medium"
    urgency: ImpactUrgencyLevel = "Medium"
    severity: SeverityLevel = "Moderate"
    ticket_type: Literal["Incident", "Service Request"] = "Incident"
    queue_name: Literal["General L1", "Email & Collaboration", "VPN & Network", "Hardware & Requests", "Permissions & Access", "L2 Escalated"] = "General L1"
    asset_id: int | None = None


class MajorIncidentRequest(BaseModel):
    is_major_incident: bool = True
    stakeholder_update: str = Field(..., min_length=5, max_length=1500)


class IncidentAssign(BaseModel):
    assignee_id: int


class IncidentEscalate(BaseModel):
    escalation_level: EscalationLevel
    reason: str = Field(..., min_length=3, max_length=500)


class IncidentRatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus
    troubleshooting_notes: str | None = Field(default=None, max_length=5000)
    root_cause: str | None = Field(default=None, max_length=5000)
    resolution_summary: str | None = Field(default=None, max_length=5000)
    verification_notes: str | None = Field(default=None, max_length=5000)
    note: str | None = Field(default=None, max_length=1000)


class IncidentReopenRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class CommentCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=3000)
    is_internal: bool = False


class CommentOut(BaseModel):
    id: int
    incident_id: int
    author_id: int
    author_name: str
    author_role: str
    body: str
    is_internal: bool
    created_at: datetime


class HistoryOut(BaseModel):
    id: int
    incident_id: int
    actor_id: int
    actor_name: str
    from_status: str | None
    to_status: str
    action: str
    note: str
    created_at: datetime


class IncidentOut(BaseModel):
    id: int
    ticket_number: str
    title: str
    description: str
    category: str
    subcategory: str
    priority: str
    impact: str
    urgency: str
    severity: str
    escalation_level: str
    ticket_type: str = "Incident"
    queue_name: str = "General L1"
    status: str
    reporter_id: int
    reporter_name: str
    assignee_id: int | None
    assignee_name: str | None
    due_at: datetime | None
    sla_paused_at: datetime | None
    sla_paused_seconds: int
    is_overdue: bool
    troubleshooting_notes: str
    root_cause: str
    resolution_summary: str
    verification_notes: str
    satisfaction_rating: int | None
    resolved_at: datetime | None
    closed_at: datetime | None
    reopened_count: int
    asset_id: int | None = None
    problem_id: int | None = None
    is_major_incident: bool = False
    acknowledged_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class IncidentDetailOut(IncidentOut):
    comments: list[CommentOut] = []
    history: list[HistoryOut] = []


class KnowledgeBaseCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=200)
    category: str = Field(..., min_length=2, max_length=80)
    summary: str = Field(..., min_length=10, max_length=2000)
    symptoms: str = Field(..., min_length=5, max_length=3000)
    diagnostic_steps: str = Field(..., min_length=5, max_length=5000)
    windows_commands: str = Field(default="", max_length=3000)
    linux_commands: str = Field(default="", max_length=3000)
    networking_commands: str = Field(default="", max_length=3000)
    resolution_steps: str = Field(..., min_length=5, max_length=5000)
    verification_steps: str = Field(..., min_length=5, max_length=3000)
    is_published: bool = True


class KnowledgeBaseOut(BaseModel):
    id: int
    slug: str
    title: str
    category: str
    summary: str
    symptoms: str
    diagnostic_steps: str
    windows_commands: str
    linux_commands: str
    networking_commands: str
    resolution_steps: str
    verification_steps: str
    is_published: bool
    created_at: datetime
    updated_at: datetime


class SimulatedCommand(BaseModel):
    command: str
    platform: str
    purpose: str
    simulated_output: str


class ScenarioOut(BaseModel):
    id: int
    slug: str
    title: str
    category: str
    difficulty: str
    problem_description: str
    symptoms: list[str]
    diagnostic_commands: list[SimulatedCommand]
    troubleshooting_steps: list[str]
    root_cause: str
    recommended_resolution: str
    verification_procedure: str
    expected_final_status: str
    is_simulation: bool = True
    simulation_notice: str = "SIMULATED LAB OUTPUT ONLY — No real operating system commands are executed."
