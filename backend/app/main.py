"""Resolvanta FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, engine, get_db
from app.core.security import (
    SecurityMiddleware,
    redact_secrets,
    verify_production_config,
)
from app.routers import (
    admin,
    ai,
    analytics,
    assessment,
    auth,
    diagnostics,
    enterprise,
    guest,
    incidents,
    intelligence,
    knowledge_base,
    operations,
    troubleshooting_lab,
)
from app.services.seed_service import seed_database

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    verify_production_config()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    try:
        yield
    finally:
        engine.dispose()


def create_app(*, staff_login: bool = False) -> FastAPI:
    app = FastAPI(
        title="Resolvanta — IT Operations, Service Management & Live Diagnostics API",
        version="2.0.0",
        docs_url="/docs" if settings.ENABLE_DOCS else None,
        redoc_url="/redoc" if settings.ENABLE_DOCS else None,
        openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )
    app.add_middleware(SecurityMiddleware)

    app.include_router(auth.router)
    if staff_login:
        app.include_router(auth.staff_login_router)
    app.include_router(guest.router)
    app.include_router(incidents.router)
    app.include_router(troubleshooting_lab.router)
    app.include_router(knowledge_base.router)
    app.include_router(analytics.router)
    app.include_router(admin.router)
    app.include_router(ai.router)
    app.include_router(intelligence.router)
    app.include_router(assessment.router)
    app.include_router(enterprise.router)
    app.include_router(diagnostics.router)
    app.include_router(operations.router)


    @app.get("/health", tags=["System"])
    def health_check():
        return {"status": "ok", "service": "Resolvanta API", "version": "2.0.0"}

    @app.get("/health/ready", tags=["System"])
    def readiness_check(db: Session = Depends(get_db)):
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ready", "database": "connected", "version": "2.0.0"}
        except SQLAlchemyError:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "database": "unavailable"},
            )

    @app.exception_handler(Exception)
    async def safe_exception_handler(request: Request, exc: Exception):
        _ = redact_secrets(str(exc))
        req_id = getattr(getattr(request, "state", None), "request_id", None)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected server error occurred.", "request_id": req_id},
        )


    _DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (_DIST_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(_DIST_DIR / "assets")), name="frontend-assets")


    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json", "health")):
            return JSONResponse(status_code=404, content={"detail": "Not found."})
        index_file = _DIST_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return JSONResponse(status_code=404, content={"detail": "Not found."})

    return app


app = create_app()
