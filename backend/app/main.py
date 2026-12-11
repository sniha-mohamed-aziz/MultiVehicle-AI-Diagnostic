import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, auth, customers, devices, diagnostics, health, reports, simulation, simulator_control, vehicles
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.database import session as db_session
from app.services.catalog import seed_catalog

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.assert_safe_for_production()
    db_session.init_db()
    with db_session.SessionLocal() as db:
        seed_catalog(db)
        if settings.seed_demo_data:
            from app.database.seed import seed_demo_data

            seed_demo_data(db)
    log.info("%s started (AI provider: %s, auth: %s, firebase: %s)", settings.app_name, settings.ai_provider, settings.auth_mode,
             "on" if settings.firebase_enabled else "off")
    yield


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} — Multi-Vehicle AI Diagnostic API",
        version="0.3.0",
        description=(
            "REST API for vehicle selection, engine diagnostics, and French PDF reports with QR verification.\n\n"
            "**Status: DEMO.** The AI provider is a rule-based mock (no trained model). Sensor data is simulated. "
            "Protected endpoints expect `Authorization: Bearer <Firebase ID token>` (AUTH_MODE=firebase) or, in development, an `X-API-Key` header (AUTH_MODE=apikey)."),
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"], allow_headers=["*"])
    register_error_handlers(app)
    api = APIRouter(prefix="/api")
    for r in (health.router, auth.router, admin.router, vehicles.router, customers.router, diagnostics.router, devices.from_device_router, reports.router, simulation.router,
              devices.router, devices.ingest_router, simulator_control.router):
        api.include_router(r)
    app.include_router(api)
    return app


app = create_app()

