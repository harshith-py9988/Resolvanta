"""Session authentication and Role-Based Access Control (RBAC) dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    derive_csrf_token,
    generate_session_token,
    hash_session_token,
)
from app.models.models import Incident, Role, RolePermission, User, UserSession


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def create_user_session(
    db: Session,
    user: User,
    request: Request,
    response: Response,
) -> UserSession:
    """Create a new DB-backed session and set an HttpOnly session cookie."""
    settings = get_settings()
    raw_token, token_hash = generate_session_token()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.SESSION_TTL_HOURS)

    session_row = UserSession(
        token_hash=token_hash,
        user_id=user.id,
        ip_address=request.client.host if request.client else "127.0.0.1",
        user_agent=(request.headers.get("user-agent") or "")[:250],
        expires_at=expires_at,
    )
    db.add(session_row)
    db.flush()

    is_secure = (
        settings.SECURE_COOKIES
        or request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
    )
    response.set_cookie(
        key="resolvanta_csrf",
        value=derive_csrf_token(token_hash),
        httponly=False,
        samesite="lax",
        secure=is_secure,
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return session_row


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve and validate the authenticated user from the HttpOnly session cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    token_hash = hash_session_token(raw_token)
    session_row = (
        db.query(UserSession)
        .filter(UserSession.token_hash == token_hash, UserSession.revoked_at.is_(None))
        .first()
    )
    if not session_row or _ensure_utc(session_row.expires_at) <= datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid.")

    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission))
        .filter(User.id == session_row.user_id)
        .first()
    )
    if not user or not user.is_active or user.email == "guest@resolvanta.local":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account is inactive.")

    return user


def get_user_permissions(user: User) -> list[str]:
    if not user.role:
        return []
    return sorted({rp.permission.code for rp in user.role.role_permissions if rp.permission})


def require_roles(*allowed_roles: str) -> Callable:
    """FastAPI dependency enforcing backend role-based access control."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name if current_user.role else ""
        if role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return _checker


@dataclass
class ActorContext:
    user: User
    guest_id: str | None = None
    is_guest: bool = False


def active_guest_session(db: Session, raw_token: str) -> UserSession | None:
    if not raw_token or len(raw_token) != 64:
        return None
    return (
        db.query(UserSession)
        .join(UserSession.user)
        .filter(User.email == "guest@resolvanta.local",
                UserSession.token_hash == hash_session_token(raw_token),
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > datetime.now(UTC))
        .first()
    )


def get_actor_context(request: Request, db: Session = Depends(get_db)) -> ActorContext:
    """Resolve either an authenticated user or an isolated anonymous guest session."""
    settings = get_settings()
    if request.cookies.get(settings.SESSION_COOKIE_NAME):
        user = get_current_user(request, db)
        return ActorContext(user=user, guest_id=None, is_guest=False)

    guest_token = request.cookies.get("resolvanta_guest")
    session = active_guest_session(db, guest_token or "")
    if session:
        return ActorContext(user=session.user, guest_id=session.token_hash, is_guest=True)

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session required.")


def check_incident_access(inc: Incident, actor: ActorContext) -> None:
    if actor.is_guest:
        if inc.guest_session_id != actor.guest_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this incident.")
        return
    if inc.guest_session_id is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to guest incident.")
    role_name = actor.user.role.name if actor.user.role else "Employee"
    if role_name == "Employee" and inc.reporter_id != actor.user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this incident.")


def get_optional_actor_context(request: Request, db: Session = Depends(get_db)) -> ActorContext | None:
    """Resolve actor context if present, otherwise None (for public endpoints like KB/AI)."""
    try:
        return get_actor_context(request, db)
    except HTTPException:
        return None
