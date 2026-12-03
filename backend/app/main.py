"""Kairos API — FastAPI application entry point.

Run (from ``backend/``):  uvicorn app.main:app --reload
OpenAPI docs:            http://localhost:8000/docs
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.ml.registry import registry

settings = get_settings()
configure_logging(settings.log_level)
log = logging.getLogger("kairos.http")


_model_warm = threading.Event()


def _warm_up_model() -> None:
    sample = {"internal_pct": 64, "internal_trend": 2, "attendance_pct": 82, "assignment_completion_pct": 80,
              "study_hours_per_week": 3, "previous_sem_pct": 66, "prerequisite_pct": 60, "lab_pct": None,
              "subject_category": "theory"}
    try:
        registry.predict([sample])
        registry.explain([sample])
    except Exception:  # warm-up is an optimisation only
        logging.getLogger("kairos.ml").warning("Model warm-up failed", exc_info=True)
    finally:
        _model_warm.set()


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        try:
            registry.load(db)
        except Exception:  # the API stays up (with 503s on prediction endpoints) if loading fails
            logging.getLogger("kairos.ml").exception("Model loading failed")
    if registry.is_loaded and settings.environment != "test":
        # The first explanation is slow (SHAP/numba compile, ~15 s); pay it at startup, not on a visitor's request.
        asyncio.get_running_loop().run_in_executor(None, _warm_up_model)
    else:
        _model_warm.set()
    poller = None
    if settings.college_enabled and settings.college_sync_interval_seconds > 0 and settings.environment != "test":
        from app.integrations.college.scheduler import poll_forever

        poller = asyncio.create_task(poll_forever(settings.college_sync_interval_seconds))
        logging.getLogger("kairos.college").info(
            "College sync enabled: %s (poll every %ss + webhooks)", settings.college_api_url,
            settings.college_sync_interval_seconds)
    yield
    if poller is not None:
        poller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poller


app = FastAPI(
    title="Kairos — AI-Based Student Exam Performance Predictor",
    version="1.0.0",
    description=(
        "Predicts end-semester exam performance from academic data, explains each prediction (exact SHAP), "
        "and turns it into personalised recommendations, study plans, early warnings and reports. "
        "Predictions are estimates, not guarantees."
    ),
    lifespan=lifespan,
    openapi_url=f"{settings.api_prefix}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)
register_exception_handlers(app)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith(settings.api_prefix):
        log.info("%s %s -> %s (%.0f ms) [%s]", request.method, request.url.path, response.status_code, elapsed, request_id)
    return response


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "model_loaded": registry.is_loaded,
            "model_version": registry.bundle.version if registry.is_loaded else None,
            "college_integration": settings.college_enabled}


@app.get("/ready", tags=["meta"])
def ready():
    """Readiness: 200 once the model is loaded and warmed up (use for load balancers / test runners)."""
    if not _model_warm.is_set():
        return JSONResponse({"ready": False, "reason": "warming up the model"}, status_code=503)
    return {"ready": True}


app.include_router(api_router, prefix=settings.api_prefix)
