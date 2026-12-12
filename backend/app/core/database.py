"""SQLAlchemy engine, session factory, and declarative base."""

from collections.abc import Generator

import certifi
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _build_connect_args() -> dict:
    settings = get_settings()
    if settings.sqlalchemy_database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    connect_args: dict = {}
    if settings.DB_SSL_CA:
        connect_args["ssl"] = {"ca": settings.DB_SSL_CA}
    elif settings.DB_SSL_ENABLED:
        connect_args["ssl"] = {"ca": certifi.where()}
    return connect_args


def create_db_engine(url: str | None = None):
    settings = get_settings()
    db_url = url or settings.sqlalchemy_database_url
    kwargs: dict = {
        "pool_pre_ping": True,
        "future": True,
    }
    if db_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Locking writes must observe the committed row after waiting on another request.
        kwargs["isolation_level"] = "READ COMMITTED"
        kwargs["pool_recycle"] = 300
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        kwargs["pool_timeout"] = 30
        if settings.DB_SSL_CA:
            kwargs["connect_args"] = {"ssl": {"ca": settings.DB_SSL_CA}}
        elif settings.DB_SSL_ENABLED:
            kwargs["connect_args"] = {"ssl": {"ca": certifi.where()}}
    return create_engine(db_url, **kwargs)


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
