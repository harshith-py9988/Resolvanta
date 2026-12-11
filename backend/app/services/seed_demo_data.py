"""Deterministic fictional demonstration dataset: 25 staff + ~1,500 incidents over 6 months."""

import random
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.models import Incident, Role, SLAPolicy, User

FICTIONAL_STAFF = [
    ("Liam Carter", "liam.carter@example.com", "Employee", "Finance"),
    ("Maya Patel", "maya.patel@example.com", "Employee", "Operations"),
    ("Noah Kim", "noah.kim@example.com", "Employee", "Sales"),
    ("Olivia Brooks", "olivia.brooks@example.com", "Employee", "HR"),
    ("Ethan Rivera", "ethan.rivera@example.com", "Employee", "Marketing"),
    ("Sophia Chen", "sophia.chen@example.com", "Employee", "Legal"),
    ("Lucas Bennett", "lucas.bennett@example.com", "Employee", "Finance"),
    ("Ava Morales", "ava.morales@example.com", "Employee", "Product"),
    ("Mason Foster", "mason.foster@example.com", "Employee", "Operations"),
    ("Isabella Reed", "isabella.reed@example.com", "Employee", "Sales"),
    ("Logan Hayes", "logan.hayes@example.com", "Employee", "Customer Success"),
    ("Chloe Hughes", "chloe.hughes@example.com", "Employee", "HR"),
    ("Jacob Ross", "jacob.ross@example.com", "Employee", "Engineering"),
    ("Mia Jenkins", "mia.jenkins@example.com", "Employee", "Design"),
    ("Daniel Price", "daniel.price@example.com", "Employee", "Procurement"),
    ("Harper Long", "harper.long@example.com", "Employee", "Facilities"),
    ("Caleb Ward", "caleb.ward@example.com", "Employee", "Finance"),
    ("Amelia Cruz", "amelia.cruz@example.com", "Employee", "Legal"),
    ("Arjun Verma", "arjun.verma@example.com", "Support Engineer", "IT Support L1"),
    ("Elena Gomez", "elena.gomez@example.com", "Support Engineer", "IT Support L1"),
    ("Marcus Cole", "marcus.cole@example.com", "Support Engineer", "IT Support L2"),
    ("Nadia Ali", "nadia.ali@example.com", "Support Engineer", "IT Support L2"),
    ("Owen Parker", "owen.parker@example.com", "Support Engineer", "Network Ops L3"),
    ("Zoe Lin", "zoe.lin@example.com", "Support Engineer", "Systems L3"),
    ("Ryan Scott", "ryan.scott@example.com", "Support Engineer", "Endpoint L2"),
]

CATEGORIES = [
    ("Network Connectivity", "DNS", "Unable to resolve internal hostnames on WORKSTATION"),
    ("Network Connectivity", "DHCP", "Workstation received 169.254.x.x APIPA address"),
    ("VPN & Remote Access", "Tunnel", "VPN client handshake timeout from remote network"),
    ("Identity & Access", "Active Directory", "User account locked out after password change"),
    ("Hardware & Peripherals", "Printer", "Department network printer stuck in spooler queue"),
    ("Endpoint Performance", "Disk Space", "Low disk space warning on system volume"),
    ("Software & Applications", "Installer", "Application upgrade failed with permission error"),
    ("System Administration", "Service", "Background system service stopped unexpectedly"),
]

IMPACT_URGENCY_CHOICES = [
    ("High", "High", "Critical", "Critical"),
    ("High", "Medium", "High", "Major"),
    ("Medium", "High", "High", "Major"),
    ("Medium", "Medium", "Medium", "Moderate"),
    ("Low", "Medium", "Low", "Minor"),
    ("Low", "Low", "Low", "Minor"),
]


def seed_demo_dataset(db: Session, target_count: int = 1500) -> int:
    """Seed 25 fictional staff and ~1,500 deterministic demo incidents (non-destructive)."""
    existing_demo = db.query(Incident).filter(Incident.guest_session_id == "DEMO_SHARED").count()
    if existing_demo >= target_count:
        return 0

    emp_role = db.query(Role).filter(Role.name == "Employee").first()
    eng_role = db.query(Role).filter(Role.name == "Support Engineer").first()
    if not emp_role or not eng_role:
        return 0

    demo_pwd_hash = hash_password("DemoFictionalOnly!999")
    employees: list[User] = []
    engineers: list[User] = []

    for full_name, email, role_name, dept in FICTIONAL_STAFF:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                full_name=full_name,
                email=email,
                password_hash=demo_pwd_hash,
                role_id=emp_role.id if role_name == "Employee" else eng_role.id,
                department=dept,
                is_active=True,
            )
            db.add(user)
            db.flush()
        if role_name == "Employee":
            employees.append(user)
        else:
            engineers.append(user)

    sla_map = {s.priority: s for s in db.query(SLAPolicy).all()}
    rng = random.Random(20261125)
    now = datetime.now(UTC)
    to_create = target_count - existing_demo
    rows: list[Incident] = []

    for idx in range(existing_demo + 1, existing_demo + to_create + 1):
        days_ago = rng.randint(0, 179)
        base_dt = now - timedelta(days=days_ago)
        # Business-hours weighting: ~85% Mon-Fri 08:00-18:00 UTC
        if rng.random() < 0.85:
            while base_dt.weekday() >= 5:
                base_dt -= timedelta(days=1)
            hour = rng.randint(8, 17)
        else:
            hour = rng.randint(0, 23)
        created_at = base_dt.replace(hour=hour, minute=rng.randint(0, 59), second=0, microsecond=0)

        cat, subcat, title_prefix = rng.choice(CATEGORIES)
        impact, urgency, priority, severity = rng.choice(IMPACT_URGENCY_CHOICES)
        sla = sla_map.get(priority)
        sla_hours = sla.resolution_hours if sla else 24
        due_at = created_at + timedelta(hours=sla_hours)

        reporter = rng.choice(employees)
        assignee = rng.choice(engineers)
        status_roll = rng.random()
        is_breach = rng.random() < 0.12  # ~12% SLA breaches

        if status_roll < 0.06:
            status = "Open"
            assignee_id = None
            resolved_at = None
            closed_at = None
            rating = None
            escalation = "L1"
        elif status_roll < 0.12:
            status = "In Progress"
            assignee_id = assignee.id
            resolved_at = None
            closed_at = None
            rating = None
            escalation = rng.choice(["L1", "L2"])
        elif status_roll < 0.16:
            status = "Waiting for user"
            assignee_id = assignee.id
            resolved_at = None
            closed_at = None
            rating = None
            escalation = "L1"
        else:
            status = "Closed" if status_roll > 0.30 else "Resolved"
            assignee_id = assignee.id
            if is_breach:
                res_hours = sla_hours + rng.uniform(1.5, 14.0)
            else:
                res_hours = rng.uniform(0.4, max(1.0, sla_hours * 0.85))
            resolved_at = created_at + timedelta(hours=res_hours)
            closed_at = resolved_at + timedelta(hours=rng.uniform(0.2, 4.0)) if status == "Closed" else None
            rating = rng.choices([3, 4, 5], weights=[15, 35, 50])[0] if status == "Closed" else None
            escalation = rng.choices(["L1", "L2", "L3"], weights=[70, 22, 8])[0]

        rows.append(
            Incident(
                ticket_number=f"DEMO-{idx:05d}",
                guest_session_id="DEMO_SHARED",
                title=f"{title_prefix} (#{idx:04d})",
                description=f"Fictional demonstration incident in {cat}/{subcat} reported on WORKSTATION-{(idx % 90) + 10:03d}.",
                category=cat,
                subcategory=subcat,
                priority=priority,
                impact=impact,
                urgency=urgency,
                severity=severity,
                escalation_level=escalation,
                status=status,
                reporter_id=reporter.id,
                assignee_id=assignee_id,
                sla_policy_id=sla.id if sla else None,
                due_at=due_at,
                troubleshooting_notes=f"Checked diagnostics for {subcat} on example.com testbed." if assignee_id else "",
                root_cause=f"Simulated {subcat} configuration drift." if resolved_at else "",
                resolution_summary=f"Applied standard {cat} remediation and verified." if resolved_at else "",
                verification_notes="Confirmed resolved by reporter." if closed_at else "",
                satisfaction_rating=rating,
                resolved_at=resolved_at,
                closed_at=closed_at,
                created_at=created_at,
                updated_at=closed_at or resolved_at or created_at,
            )
        )

    db.bulk_save_objects(rows)
    db.commit()
    return len(rows)
