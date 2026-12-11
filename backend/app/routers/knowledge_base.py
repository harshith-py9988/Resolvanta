"""Knowledge Base endpoints for IT support articles."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import extract_client_ip
from app.models.models import Incident, KnowledgeBaseArticle, User
from app.schemas.schemas import KnowledgeBaseCreate, KnowledgeBaseOut
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    ActorContext,
    check_incident_access,
    get_actor_context,
    require_roles,
)

router = APIRouter(prefix="/api/kb", tags=["Knowledge Base"])


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:100] or "kb-article"


@router.get("", response_model=list[KnowledgeBaseOut])
def list_articles(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.is_published.is_(True))
    if category:
        query = query.filter(KnowledgeBaseArticle.category == category)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                KnowledgeBaseArticle.title.ilike(term),
                KnowledgeBaseArticle.summary.ilike(term),
                KnowledgeBaseArticle.symptoms.ilike(term),
                KnowledgeBaseArticle.windows_commands.ilike(term),
                KnowledgeBaseArticle.linux_commands.ilike(term),
                KnowledgeBaseArticle.networking_commands.ilike(term),
            )
        )
    return query.order_by(KnowledgeBaseArticle.id.asc()).all()


@router.post("", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED)
def create_article(
    payload: KnowledgeBaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Administrator", "Support Engineer")),
):
    base_slug = _slugify(payload.title)
    slug = base_slug
    idx = 1
    while db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.slug == slug).first():
        idx += 1
        slug = f"{base_slug}-{idx}"

    article = KnowledgeBaseArticle(
        slug=slug,
        title=payload.title.strip(),
        category=payload.category.strip(),
        summary=payload.summary.strip(),
        symptoms=payload.symptoms.strip(),
        diagnostic_steps=payload.diagnostic_steps.strip(),
        windows_commands=payload.windows_commands.strip(),
        linux_commands=payload.linux_commands.strip(),
        networking_commands=payload.networking_commands.strip(),
        resolution_steps=payload.resolution_steps.strip(),
        verification_steps=payload.verification_steps.strip(),
        author_id=current_user.id,
        is_published=payload.is_published,
    )
    db.add(article)
    db.flush()
    record_audit_log(
        db,
        action="KB_ARTICLE_CREATED",
        resource_type="kb_article",
        resource_id=str(article.id),
        detail=article.title,
        actor_id=current_user.id,
        actor_email=current_user.email,
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(article)
    return article


@router.post("/draft-from-incident/{incident_id}")
def draft_kb_from_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(get_actor_context),
):
    """Generate a private Knowledge Base draft from an authorized resolved/closed incident."""
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    check_incident_access(inc, actor)
    if inc.status not in ("Resolved", "Closed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="KB drafts can only be generated from Resolved or Closed incidents.",
        )

    return {
        "title": f"Runbook: {inc.title}",
        "category": inc.category,
        "summary": f"Resolution guide derived from {inc.ticket_number} ({inc.priority} priority).",
        "symptoms": inc.description,
        "diagnostic_steps": inc.troubleshooting_notes or "Review system/network diagnostics.",
        "resolution_steps": inc.resolution_summary or "Apply verified fix.",
        "verification_steps": inc.verification_notes or "Confirm service health and user access.",
        "is_private_draft": True,
    }
