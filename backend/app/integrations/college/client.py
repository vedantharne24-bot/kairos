"""HTTP client for the college integration API (``/api/v1`` on the college ERP)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError


class CollegeError(AppError):
    """The college answered with an error (e.g. no matching record, wrong code)."""

    code = "college_error"

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        # Map upstream statuses to what our client should see; anything odd becomes 502.
        self.status_code = status_code if status_code in (400, 404, 409, 410, 422, 429) else 502


class CollegeUnavailable(ServiceUnavailableError):
    code = "college_unavailable"


class CollegeNotConfigured(ServiceUnavailableError):
    code = "college_not_configured"


class CollegeClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 10.0, http: httpx.Client | None = None):
        self.base_url = base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=timeout)
        self._headers = {"X-API-Key": api_key, "User-Agent": "Kairos/1.0 (+college-sync)"}

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self._http.request(method, f"{self.base_url}{path}", headers=self._headers, **kwargs)
        except httpx.HTTPError as exc:
            raise CollegeUnavailable("The college system is not reachable right now. Try again in a minute.") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            if response.status_code in (401, 403):
                raise CollegeUnavailable("Kairos is not authorised by the college system (check COLLEGE_API_KEY).")
            if response.status_code >= 500:
                raise CollegeUnavailable("The college system had a problem. Try again in a minute.")
            raise CollegeError(str(detail)[:300], response.status_code)
        return response.json()

    # --- reference data ----------------------------------------------------------------------------
    def catalog(self) -> dict[str, Any]:
        return self._request("GET", "/catalog")

    def roster(self, class_code: str | None = None) -> list[dict[str, Any]]:
        return self._request("GET", "/roster", params={"class_code": class_code} if class_code else None)

    # --- people --------------------------------------------------------------------------------------
    def student(self, prn: str) -> dict[str, Any]:
        return self._request("GET", f"/students/{prn}")

    def coursework(self, prn: str) -> dict[str, Any]:
        return self._request("GET", f"/students/{prn}/coursework")

    def staff(self, staff_id: str) -> dict[str, Any]:
        return self._request("GET", f"/staff/{staff_id}")

    def changes(self, after: int, limit: int = 1000) -> dict[str, Any]:
        return self._request("GET", "/changes", params={"after": after, "limit": limit})

    # --- identity verification ---------------------------------------------------------------------
    def start_challenge(self, kind: str, identifier: str, full_name: str) -> dict[str, Any]:
        return self._request("POST", "/identity/challenges",
                             json={"kind": kind, "identifier": identifier, "full_name": full_name, "app_name": "Kairos"})

    def verify_challenge(self, challenge_id: str, code: str) -> dict[str, Any]:
        return self._request("POST", f"/identity/challenges/{challenge_id}/verify", json={"code": code})


_lock = threading.Lock()
_client: CollegeClient | None = None
_factory: Callable[[], CollegeClient] | None = None


def get_client() -> CollegeClient:
    """Shared client for the configured college (tests swap it with :func:`set_client_factory`)."""
    global _client
    if _factory is not None:
        return _factory()
    settings = get_settings()
    if not settings.college_enabled:
        raise CollegeNotConfigured("No college system is connected to this Kairos installation.")
    with _lock:
        if _client is None:
            _client = CollegeClient(settings.college_api_url, settings.college_api_key, settings.college_timeout_seconds)
        return _client


def set_client_factory(factory: Callable[[], CollegeClient] | None) -> None:
    global _client, _factory
    with _lock:
        _factory, _client = factory, None
