"""Authentication endpoints: login, logout, and current user session."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    extract_client_ip,
    hash_session_token,
    rate_limiter,
    verify_password,
)
from app.models.models import Role, RolePermission, User, UserSession
from app.schemas.schemas import LoginRequest, UserSummary
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    create_user_session,
    get_current_user,
    get_user_permissions,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


staff_login_router = APIRouter(prefix="/api/auth", tags=["Staff authentication"])


def _to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role.name if user.role else "Employee",
        department=user.department,
        is_active=user.is_active,
        permissions=get_user_permissions(user),
    )


@staff_login_router.post("/login", response_model=UserSummary)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = extract_client_ip(request)
    allowed, retry_after = rate_limiter.allow(
        f"login:{client_ip}",
        limit=settings.LOGIN_RATE_LIMIT,
        window_seconds=settings.LOGIN_RATE_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many login attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    email = payload.email.strip().lower()
    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .filter(User.email == email)
        .first()
    )
    if not user or user.email == "guest@resolvanta.local" or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            resource_id="",
            detail="Invalid email or password",
            actor_email="anonymous",
            ip_address=client_ip,
            status="FAILURE",
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    create_user_session(db, user, request, response)
    response.delete_cookie(key="resolvanta_guest", path="/")
    record_audit_log(
        db,
        action="LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=str(user.id),
        detail=f"User logged in with role {user.role.name if user.role else 'Employee'}",
        actor_id=user.id,
        actor_email=user.email,
        ip_address=client_ip,
        status="SUCCESS",
    )
    db.commit()
    return _to_user_summary(user)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if raw_token:
        token_hash = hash_session_token(raw_token)
        session_row = db.query(UserSession).filter(UserSession.token_hash == token_hash).first()
        if session_row and session_row.revoked_at is None:
            session_row.revoked_at = datetime.now(UTC)

    record_audit_log(
        db,
        action="LOGOUT",
        resource_type="auth",
        resource_id=str(current_user.id),
        detail="User logged out and session revoked",
        actor_id=current_user.id,
        actor_email=current_user.email,
        ip_address=extract_client_ip(request),
        status="SUCCESS",
    )
    db.commit()
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key="resolvanta_csrf", path="/")
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserSummary)
def me(current_user: User = Depends(get_current_user)):
    return _to_user_summary(current_user)
