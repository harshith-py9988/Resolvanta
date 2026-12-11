"""Administration endpoints: user management, roles, engineers list, and audit logs."""


from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import extract_client_ip, hash_password
from app.models.models import AuditLog, Role, RolePermission, User
from app.schemas.schemas import UserCreate, UserSummary, UserUpdate
from app.services.audit_service import record_audit_log
from app.services.auth_service import get_user_permissions, require_roles

router = APIRouter(prefix="/api/admin", tags=["Administration"])


def _user_out(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role.name if user.role else "Employee",
        department=user.department,
        is_active=user.is_active,
        permissions=get_user_permissions(user),
    )


@router.get("/engineers", response_model=list[UserSummary])
def list_support_engineers(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Support Engineer", "Administrator")),
):
    users = (
        db.query(User)
        .join(Role)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .filter(Role.name.in_(["Support Engineer", "Administrator"]), User.is_active.is_(True))
        .order_by(User.full_name.asc())
        .all()
    )
    return [_user_out(u) for u in users]


@router.get("/users", response_model=list[UserSummary])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    users = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .order_by(User.id.asc())
        .all()
    )
    return [_user_out(u) for u in users]


@router.post("/users", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists.")

    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role.")

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        department=payload.department.strip(),
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        action="USER_CREATED",
        resource_type="user",
        resource_id=str(user.id),
        detail=f"Created {email} with role {role.name}",
        actor_id=current_user.id,
        actor_email=current_user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .filter(User.id == user.id)
        .first()
    )
    return _user_out(user)


@router.patch("/users/{user_id}", response_model=UserSummary)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.department is not None:
        user.department = payload.department.strip()
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account.")
        user.is_active = payload.is_active
    if payload.role_name is not None:
        role = db.query(Role).filter(Role.name == payload.role_name).first()
        if not role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role.")
        user.role_id = role.id

    record_audit_log(
        db,
        action="USER_UPDATED",
        resource_type="user",
        resource_id=str(user.id),
        detail=f"Updated user {user.email}",
        actor_id=current_user.id,
        actor_email=current_user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator")),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor_email": l.actor_email,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "detail": l.detail,
            "ip_address": l.ip_address,
            "status": l.status,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
