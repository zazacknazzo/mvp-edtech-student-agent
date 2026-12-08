"""Gateway implementations share the exact Academic API v1 contract."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Literal

import httpx
from pydantic import ValidationError

from .contracts import AccessContext, Journey

Status = Literal["AUTH_REQUIRED", "ACCESS_DENIED", "UNAVAILABLE", "INCONSISTENT_DATA",
                 "NOT_FOUND", "INVALID_TOOL", "INVALID_ARGUMENT", "TIMEOUT", "PARTIAL"]
COLLECTIONS = {"sections": "after_section", "enrollments": "after_enrollment",
               "assessments": "after_assessment", "results": "after_result"}

class GatewayError(Exception):
    def __init__(self, status: Status):
        self.status = status
        super().__init__(status)

class AcademicGateway(ABC):
    @abstractmethod
    async def verify(self, context: AccessContext) -> None: ...

    @abstractmethod
    async def journey(self, context: AccessContext) -> Journey: ...

class FakeAcademicGateway(AcademicGateway):
    """A fictional session bound to one owner and one academic term."""
    def __init__(self, fixture: Path, context: AccessContext):
        self._context = context
        self._fixture = fixture

    async def verify(self, context: AccessContext) -> None:
        if context != self._context:
            raise GatewayError("ACCESS_DENIED")

    async def journey(self, context: AccessContext) -> Journey:
        await self.verify(context)
        try:
            return Journey.model_validate_json(self._fixture.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise GatewayError("INCONSISTENT_DATA") from None

class HttpAcademicGateway(AcademicGateway):
    """Read-only client. Token never becomes a tool argument or a model message."""

    def __init__(self, client: httpx.AsyncClient, token: str, context: AccessContext,
                 *, identity: tuple[int, int], max_pages: int = 2, page_size: int = 50,
                 request_timeout: float = 5.0):
        if not token or not 1 <= page_size <= 100 or not 1 <= max_pages <= 4 or not 0 < request_timeout <= 45:
            raise ValueError("invalid gateway configuration")
        if client.base_url.scheme not in {"http", "https"} or (client.base_url.scheme == "http" and client.base_url.host not in {"127.0.0.1", "localhost", "::1"}):
            raise ValueError("HTTP permitted only for local development")
        self._client = client
        self._token = token
        self._context = context
        self._identity = identity
        self._max_pages = max_pages
        self._page_size = page_size
        self._request_timeout = request_timeout

    async def _get(self, path: str, params: dict):
        try:
            response = await self._client.get(path, params=params,
                headers={"Authorization": f"Bearer {self._token}"},
                follow_redirects=False, timeout=self._request_timeout)
        except httpx.TimeoutException:
            raise GatewayError("TIMEOUT") from None
        except httpx.HTTPError:
            raise GatewayError("UNAVAILABLE") from None
        if response.status_code in {401, 409}:
            raise GatewayError("AUTH_REQUIRED")
        if response.status_code == 403:
            raise GatewayError("ACCESS_DENIED")
        if response.status_code == 404:
            raise GatewayError("NOT_FOUND")
        if response.status_code != 200:
            raise GatewayError("UNAVAILABLE")
        try:
            return response.json()
        except ValueError:
            raise GatewayError("INCONSISTENT_DATA") from None

    async def verify(self, context: AccessContext) -> None:
        if context != self._context:
            raise GatewayError("ACCESS_DENIED")
        me = await self._get("/dev-auth/me", {})
        if (not isinstance(me, dict) or me.get("role") != "student"
                or type(me.get("school_id")) is not int or type(me.get("student_id")) is not int
                or (me.get("school_id"), me.get("student_id")) != self._identity):
            raise GatewayError("ACCESS_DENIED")

    async def journey(self, context: AccessContext) -> Journey:
        await self.verify(context)
        cursors = {key: None for key in COLLECTIONS}
        accumulated = {key: [] for key in COLLECTIONS}
        active = set(COLLECTIONS)
        oldest = None
        for page_idx in range(self._max_pages):
            params = {"academic_term_ref": context.academic_term_ref, "limit": self._page_size}
            params.update({param: cursors[key] or 0 for key, param in COLLECTIONS.items()})
            try:
                page = Journey.model_validate(await self._get("/academic/student/journey", params))
            except ValidationError:
                raise GatewayError("INCONSISTENT_DATA") from None
            if oldest is None or page.retrieved_at < oldest:
                oldest = page.retrieved_at
            next_cursors = page.next_cursors.model_dump()
            if page_idx == 0:
                if (page.coverage == "complete") != all(c is None for c in next_cursors.values()):
                    raise GatewayError("INCONSISTENT_DATA")
            for key in list(active):
                items = getattr(page, key)
                if len(items) > self._page_size:
                    raise GatewayError("INCONSISTENT_DATA")
                next_cursor = next_cursors[key]
                if next_cursor is not None and (next_cursor <= (cursors[key] or 0) or not items):
                    raise GatewayError("INCONSISTENT_DATA")
                accumulated[key].extend(items)
                cursors[key] = next_cursor
                if next_cursor is None:
                    active.remove(key)
            if not active:
                break
        await self.verify(context)  # detect a changed or revoked context before exposing facts
        return Journey.model_validate({**accumulated, "next_cursors": cursors,
            "coverage": "partial" if active else "complete", "retrieved_at": oldest})
