"""Development-only adapter for the pinned upstream dev-auth contract.

No discovery of accounts or grants from browser data. This gate accepts only an
injected controlled transport; it cannot connect to the real origin.
"""
import asyncio
from dataclasses import dataclass, field
import logging
import secrets
from typing import Annotated, Literal

import httpx
from pydantic import Field, StrictStr

from .contracts import AccessContext, TermRef, Wire
from .gateway import HttpAcademicGateway
from .presentation import SourceCoverage

logger = logging.getLogger('student_agent.web')
Positive = Annotated[int, Field(strict=True, gt=0)]


class AuthFailure(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__(status)


class TokenView(Wire):
    access_token: Annotated[StrictStr, Field(min_length=1, max_length=1024, repr=False)]
    token_type: Literal['bearer']


class Identity(Wire):
    role: Literal['student', 'teacher', 'admin', 'operator']
    school_id: Positive | None
    student_id: Positive | None
    teacher_id: Positive | None


class Grant(Identity):
    id: Positive


class Contexts(Wire):
    contexts: list[Grant] = Field(max_length=100)
    next_cursor: Positive | None


@dataclass(frozen=True)
class SyntheticAccount:
    school_id: int
    student_id: int
    academic_term_ref: TermRef
    display_label: str
    source_coverage: SourceCoverage = 'unknown'


@dataclass(frozen=True)
class Authenticated:
    context: AccessContext
    gateway: HttpAcademicGateway = field(repr=False)
    token: str = field(repr=False)
    display_label: str
    source_coverage: SourceCoverage = 'unknown'


class DevAuth:
    def __init__(self, *, development: bool, base_url: str,
                 accounts: dict[str, SyntheticAccount], transport: httpx.AsyncBaseTransport):
        url = httpx.URL(base_url)
        if (not development or url.scheme != 'http' or url.host not in {'127.0.0.1', '::1'}
                or url.userinfo or url.query or url.path not in {'', '/'} or not accounts
                or transport is None):
            raise ValueError('controlled loopback development configuration required')
        self.accounts = dict(accounts)
        self.client = httpx.AsyncClient(base_url=base_url, transport=transport,
            follow_redirects=False, trust_env=False, timeout=5.0)

    async def aclose(self):
        await self.client.aclose()

    async def _call(self, method, path, *, token=None, body=None):
        try:
            response = await self.client.request(method, path, json=body,
                headers={'Authorization': f'Bearer {token}'} if token else {})
        except httpx.TimeoutException:
            raise AuthFailure('TIMEOUT') from None
        except httpx.HTTPError:
            raise AuthFailure('UPSTREAM_FAILURE') from None
        if response.status_code != 200:
            raise AuthFailure({401:'AUTH_REQUIRED', 403:'ACCESS_DENIED', 429:'RATE_LIMITED',
                409:'SESSION_CONTEXT_REQUIRED'}.get(response.status_code, 'UPSTREAM_FAILURE'))
        try:
            return response.json()
        except ValueError:
            raise AuthFailure('UPSTREAM_FAILURE') from None

    async def revoke_token(self, token):
        try:
            async with asyncio.timeout(5):
                result = await self._call('POST', '/dev-auth/logout', token=token)
                if result != {'logged_out': True}:
                    raise AuthFailure('UPSTREAM_FAILURE')
            logger.info('remote_logout_success')
            return True
        except (Exception, asyncio.CancelledError):
            logger.warning('remote_logout_failed')
            return False

    async def login(self, username, password):
        account = self.accounts.get(username)
        if account is None:
            raise AuthFailure('AUTH_REQUIRED')
        token = None
        try:
            async with asyncio.timeout(10):
                token = TokenView.model_validate(await self._call('POST', '/dev-auth/login',
                    body={'username': username, 'password': password})).access_token
                # Fail closed on pagination; never assume unexamined grants don't exist.
                contexts = Contexts.model_validate(await self._call('GET', '/dev-auth/contexts', token=token))
                eligible = [g for g in contexts.contexts if g.role == 'student'
                    and (g.school_id, g.student_id, g.teacher_id) == (account.school_id, account.student_id, None)]
                if contexts.next_cursor is not None or len(eligible) != 1:
                    raise AuthFailure('SESSION_CONTEXT_REQUIRED')
                selected = Grant.model_validate(await self._call('POST', '/dev-auth/context',
                    token=token, body={'grant_id': eligible[0].id}))
                if selected != eligible[0]:
                    raise AuthFailure('ACCESS_DENIED')
                me = Identity.model_validate(await self._call('GET', '/dev-auth/me', token=token))
                if me != Identity.model_validate(selected.model_dump(exclude={'id'})):
                    raise AuthFailure('ACCESS_DENIED')
                context = AccessContext(owner=secrets.token_urlsafe(32), academic_term_ref=account.academic_term_ref)
                gateway = HttpAcademicGateway(self.client, token, context,
                    identity=(account.school_id, account.student_id))
                await gateway.verify(context)
                return Authenticated(context, gateway, token, account.display_label, account.source_coverage)
        except BaseException as error:
            if token:
                await self.revoke_token(token)
            if isinstance(error, asyncio.CancelledError):
                raise
            if isinstance(error, AuthFailure):
                raise
            raise AuthFailure('TIMEOUT' if isinstance(error, TimeoutError) else 'UPSTREAM_FAILURE') from None

    async def logout(self, session):
        return await self.revoke_token(session.token)
