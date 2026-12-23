"""Minimal, tolerant async client for the RutOS HTTP API.

Deliberately free of Home Assistant imports so it can be tested on its own.
Responses are returned as plain Python data (no strict models): Teltonika
changes fields between firmwares and models, and a missing field must never
break the whole integration.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
DEFAULT_TOKEN_TTL = 300
TOKEN_MARGIN = 30


class RutxError(Exception):
    """Base error."""


class RutxConnectionError(RutxError):
    """The router could not be reached or answered something unexpected."""


class RutxSSLError(RutxConnectionError):
    """TLS certificate problem."""


class RutxAuthError(RutxError):
    """Wrong credentials or the session was rejected."""


class RutxEndpointError(RutxError):
    """A single endpoint failed (missing, forbidden, API-level error)."""

    def __init__(self, path: str, status: int, code: Any = None, message: str = ""):
        super().__init__(f"{path}: HTTP {status} {code or ''} {message}".strip())
        self.path = path
        self.status = status
        self.code = code
        self.message = message


class RutxClient:
    """Async client: login, token refresh, GET of arbitrary paths, single writes."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        *,
        use_https: bool = True,
    ) -> None:
        self._session = session
        self._host = host.strip().rstrip("/")
        self._username = username
        self._password = password
        self._use_https = use_https
        self._token: str | None = None
        self._expires_at = 0.0
        self._lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()

    @property
    def host(self) -> str:
        return self._host

    @property
    def base_url(self) -> str:
        scheme = "https" if self._use_https else "http"
        return f"{scheme}://{self._host}/api"

    @property
    def web_url(self) -> str:
        scheme = "https" if self._use_https else "http"
        return f"{scheme}://{self._host}"

    async def _raw(
        self, method: str, path: str, *, json: Any = None, token: str | None = None,
        timeout: float | None = None,
    ) -> tuple[int, Any]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            async with self._session.request(
                method,
                f"{self.base_url}/{path}",
                json=json,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout) if timeout else REQUEST_TIMEOUT,
            ) as resp:
                try:
                    payload = await resp.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError):
                    payload = None
                return resp.status, payload
        except aiohttp.ClientSSLError as err:
            raise RutxSSLError(str(err)) from err
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
            raise RutxConnectionError(str(err) or type(err).__name__) from err

    async def login(self) -> None:
        """Log in and cache the token."""
        async with self._lock:
            await self._login_locked()

    async def _login_locked(self) -> None:
        status, payload = await self._raw(
            "POST", "login", json={"username": self._username, "password": self._password}
        )
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, dict) and payload.get("success") and data.get("token"):
            self._token = data["token"]
            try:
                ttl = int(data.get("expires", DEFAULT_TOKEN_TTL))
            except (TypeError, ValueError):
                ttl = DEFAULT_TOKEN_TTL
            self._expires_at = time.monotonic() + max(ttl - TOKEN_MARGIN, 10)
            return
        self._token = None
        if status in (400, 401, 403):
            raise RutxAuthError("Invalid credentials")
        raise RutxConnectionError(f"Unexpected login response (HTTP {status})")

    async def _ensure_token(self) -> str:
        async with self._lock:
            if self._token is None or time.monotonic() >= self._expires_at:
                await self._login_locked()
            assert self._token is not None
            return self._token

    async def get(self, path: str) -> Any:
        """GET an API path and return its ``data`` payload."""
        path = path.lstrip("/")
        status: int = 0
        payload: Any = None
        for attempt in (0, 1):
            token = await self._ensure_token()
            status, payload = await self._raw("GET", path, token=token)
            if status == 401 and attempt == 0:
                self._token = None  # expired/rejected: log in again once
                continue
            break
        if status == 401:
            raise RutxAuthError("Session rejected")
        if isinstance(payload, dict) and payload.get("success"):
            return payload.get("data")
        code = message = None
        if isinstance(payload, dict) and payload.get("errors"):
            first = payload["errors"][0] if isinstance(payload["errors"], list) else {}
            if isinstance(first, dict):
                code, message = first.get("code"), first.get("error")
        raise RutxEndpointError(path, status, code, str(message or ""))

    async def write(
        self, method: str, path: str, data: Any = None, *, timeout: float | None = None
    ) -> Any:
        """One change in a short-lived session. Never retried."""
        async with self._write_lock:
            token = await self._ensure_token()
            try:
                body = None if data is None else {"data": data}
                status, payload = await self._raw(method, path, json=body, token=token, timeout=timeout)
            finally:
                await self.logout()
        if isinstance(payload, dict) and payload.get("success"):
            return payload.get("data")
        code = None
        message = ""
        errors = payload.get("errors") if isinstance(payload, dict) else None
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            code, message = errors[0].get("code"), str(errors[0].get("error") or "")
        raise RutxEndpointError(path, status, code, message)

    async def logout(self) -> None:
        """Best-effort logout so the router frees the session."""
        token, self._token = self._token, None
        if not token:
            return
        try:
            await self._raw("POST", "logout", token=token)
        except RutxError:
            pass
