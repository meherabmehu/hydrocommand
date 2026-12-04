from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.routes import fusion_engine, router
from app.core.config import get_settings
from app.core.observability import log_json, observability_middleware, prometheus_metrics_response
from app.db.database import Base, SessionLocal, engine
from app.db.models import DMA
from app.scenarios.replay import reset_to_baseline

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if (
        settings.environment.lower() == "production"
        and settings.jwt_secret_key == "hydrocommand-dev-session-key-change-in-prod"
    ):
        log_json("WARNING", "insecure_jwt_secret", message="Default JWT_SECRET_KEY detected in production; set JWT_SECRET_KEY env var.")
    Base.metadata.create_all(bind=engine)
    # Auto-bootstrap official Data_Pack + 90-day baseline on an empty database (race-safe across multi-worker PG startup)
    db = SessionLocal()
    try:
        dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
        if dialect == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(942100)"))
        if db.query(DMA).count() == 0:
            log_json("INFO", "bootstrap_start", message="Empty database detected; loading official Data_Pack + 90d baseline")
            reset_to_baseline(db, fusion_engine, actor_username="system_bootstrap", actor_role="system")
            log_json("INFO", "bootstrap_complete", message="Baseline data loaded and intelligence evaluated")
    finally:
        db.close()
    yield


app = FastAPI(
    title="HydroCommand API",
    description="Intelligent Water Loss & Leak Prioritization Command Platform (NSUCEC NeuraHack 2026)",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"https://.*\.e2b\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def security_headers_middleware(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.middleware("http")(observability_middleware)

app.include_router(router)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "hydrocommand-api", "version": settings.app_version}


@app.get("/ready")
def ready():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        dmas = db.query(DMA).count()
        return {"status": "ready" if dmas > 0 else "initializing", "dmas_loaded": dmas}
    finally:
        db.close()


@app.get("/metrics")
def metrics():
    return prometheus_metrics_response()
