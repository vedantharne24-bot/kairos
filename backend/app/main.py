"""Kairos API — FastAPI application entry point.

Run (from ``backend/``):  uvicorn app.main:app --reload
OpenAPI docs:            http://localhost:8000/docs
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        try:
            registry.load(db)
        except Exception:  # the API stays up (with 503s on prediction endpoints) if loading fails
            logging.getLogger("kairos.ml").exception("Model loading failed")
    yield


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
            "model_version": registry.bundle.version if registry.is_loaded else None}


app.include_router(api_router, prefix=settings.api_prefix)
