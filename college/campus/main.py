"""DIE Campus — demo college ERP.

Run (from ``college/``):  uvicorn campus.main:app --port 8100 --reload
Portals:                  http://localhost:8100          (SIS + Assignment Portal)
Integration API docs:     http://localhost:8100/api/docs
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from campus import api
from campus.config import PACKAGE_ROOT, get_settings
from campus.db import init_db
from campus.security import Forbidden, LoginRequired
from campus.web import auth, lms, sis
from campus.web.common import render

settings = get_settings()
try:  # Windows consoles use a legacy code page: never let a name with non-ASCII characters break logging
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # type: ignore[union-attr]
except (AttributeError, ValueError, OSError):
    pass
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stdout)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="DIE Campus — integration API", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
              description="Read-only access to SIS and Assignment Portal records for connected apps "
                          "(header `X-API-Key`), plus identity verification by emailed one-time code.")
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, session_cookie="campus_session",
                   max_age=8 * 3600, same_site="lax", https_only=settings.is_production)
app.mount("/static", StaticFiles(directory=str(PACKAGE_ROOT / "static")), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.exception_handler(LoginRequired)
async def _login_required(request: Request, exc: LoginRequired):
    return RedirectResponse(f"/login?next={exc.next_path}", status_code=303)


@app.exception_handler(Forbidden)
async def _forbidden(request: Request, exc: Forbidden):
    return render(request, "error.html", {"title": "Not available for your account",
                                          "message": "This page belongs to a different portal role."},
                  status_code=403)


@app.exception_handler(HTTPException)
async def _http_error(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return await http_exception_handler(request, exc)
    if exc.status_code >= 500:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return render(request, "error.html", {"title": "Something's not right", "message": exc.detail},
                  status_code=exc.status_code)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "service": "campus", "integration_api": bool(settings.integration_api_key)}


app.include_router(auth.router)
app.include_router(sis.router)
app.include_router(lms.router)
app.include_router(api.router)
