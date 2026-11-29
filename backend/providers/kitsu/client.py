# Kitsu (Zou) REST client: read only, stdlib only (ADR 0096 decision 9: no gazu dependency).
#
# Endpoints used (paths checked against the gazu source, cgwire/gazu master, 2026-11-29;
# not yet run against a live Zou):
#   GET  /api/data/projects                       projects
#   GET  /api/data/asset-types                    asset types (FLUX classes)
#   GET  /api/data/task-types                     task types (FLUX steps)
#   GET  /api/data/task-status                    task statuses
#   GET  /api/data/persons                        people (assignees)
#   GET  /api/data/projects/{id}/assets|sequences|shots
#   GET  /api/data/projects/{id}/episodes          (UNVERIFIED: path by analogy with
#        sequences, not in the fetched gazu files; a 404 reads as "no episodes")
#   GET  /api/data/assets/{id}/tasks, /api/data/shots/{id}/tasks
#   GET  /api/data/tasks?project_id={id}          (UNVERIFIED: zou generic collection
#        filter; one read for the project-wide task list)
#   POST /api/auth/login {email, password} -> access_token   (UNVERIFIED: not in the
#        fetched gazu files; prefer passing a token)
# The transport is injectable so tests replay fixture payloads instead of calling Zou.
# Caching is the adapter's job (BRICKS_FRAMING risks): every GET is kept ``ttl`` seconds.

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

# (method, url, headers, json body or None) -> (http status, decoded JSON)
Transport = Callable[[str, str, dict, Any], tuple[int, Any]]


class KitsuError(RuntimeError):
    """A Kitsu call failed (network, auth, non-2xx status)."""


def urllib_transport(method: str, url: str, headers: dict, body: Any,
                     timeout: float = 10.0) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict(headers))
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise KitsuError(f"Kitsu unreachable: {url}: {exc}") from exc


class KitsuClient:
    """Authenticated GETs against a Zou API root (``http://host`` or ``http://host/api``)."""

    def __init__(self, url: str, token: str | None = None, email: str | None = None,
                 password: str | None = None, transport: Transport | None = None,
                 ttl: float = 30.0) -> None:
        base = url.rstrip("/")
        self.api = base if base.endswith("/api") else base + "/api"
        self._token = token
        self._email = email
        self._password = password
        self._transport = transport or urllib_transport
        self._ttl = ttl
        self._cache: dict[str, tuple[float, Any]] = {}

    # ── auth ──────────────────────────────────────────────────────────────────

    def _auth_headers(self) -> dict:
        if self._token is None:
            if not (self._email and self._password):
                raise KitsuError("Kitsu needs a token or an email + password")
            status, body = self._transport(
                "POST", f"{self.api}/auth/login",
                {"Accept": "application/json"},
                {"email": self._email, "password": self._password})
            token = body.get("access_token") if isinstance(body, dict) else None
            if status != 200 or not token:
                raise KitsuError(f"Kitsu login failed (HTTP {status})")
            self._token = token
        return {"Accept": "application/json", "Authorization": f"Bearer {self._token}"}

    # ── reads ─────────────────────────────────────────────────────────────────

    def get(self, path: str) -> Any:
        """GET ``/api/<path>`` (path without leading slash), cached ``ttl`` seconds."""
        now = time.monotonic()
        hit = self._cache.get(path)
        if hit is not None and now - hit[0] < self._ttl:
            return hit[1]
        status, body = self._transport("GET", f"{self.api}/{path}", self._auth_headers(), None)
        if status == 404:
            body = None
        elif not 200 <= status < 300:
            raise KitsuError(f"Kitsu GET {path} failed (HTTP {status})")
        self._cache[path] = (now, body)
        return body

    def get_list(self, path: str) -> list[dict]:
        """GET a collection; a 404 or an empty body is an empty list."""
        body = self.get(path)
        if isinstance(body, dict) and isinstance(body.get("data"), list):
            body = body["data"]  # paginated shape, if the server pages
        return [row for row in body or [] if isinstance(row, dict)]

    def clear_cache(self) -> None:
        self._cache.clear()
