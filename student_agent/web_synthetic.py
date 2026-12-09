"""Controlled upstream fixture, not backend authentication or PostgreSQL proof."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import secrets

import httpx

from .web_auth import DevAuth, SyntheticAccount

ROOT = Path(__file__).parent / 'fixtures'
ACCOUNTS = {
    'synthetic-a': SyntheticAccount(10, 101, 'term:10', 'Aluno sintético A', 'partial'),
    'synthetic-b': SyntheticAccount(10, 102, 'term:10', 'Aluno sintético B', 'partial'),
    'synthetic-ambiguous': SyntheticAccount(1, 1, 'term:1', 'Aluno sintético ambíguo'),
}


class ControlledUpstream:
    """Inject fault/time barriers here, exclusively at the external HTTP seam."""
    def __init__(self):
        self.tokens = {}
        self.active_tokens = set()
        self.multiple_grants = False
        self.no_grants = False
        self.paginated_contexts = False
        self.wrong_identity = False
        self.logout_failure = False
        self.calls = []  # only fixed route names, never payloads/tokens
        self.reads = 0
        self.before_response = None
        self.data = {name: json.loads((ROOT / path).read_text()) for name, path in (
            ('synthetic-a', 'vertical-slice/journey-a.json'),
            ('synthetic-b', 'vertical-slice/journey-b.json'),
            ('synthetic-ambiguous', 'journey-two-subdivisions.json'))}

    async def handle(self, request):
        path = request.url.path
        self.calls.append(path)
        if self.before_response:
            await self.before_response(request)
        if path == '/dev-auth/login':
            body = json.loads(request.content)
            if body.get('username') not in ACCOUNTS or body.get('password') != 'synthetic-only':
                return httpx.Response(401)
            token = secrets.token_urlsafe(48)
            self.tokens[token] = body['username']
            self.active_tokens.add(token)
            return httpx.Response(200, json={'access_token': token, 'token_type': 'bearer'})
        token = request.headers.get('authorization', '')[7:]
        if token not in self.active_tokens:
            return httpx.Response(401)
        alias = self.tokens[token]
        account = ACCOUNTS[alias]
        identity = dict(role='student', school_id=account.school_id,
            student_id=account.student_id, teacher_id=None)
        grant = dict(id=account.student_id, **identity)
        if path == '/dev-auth/contexts':
            return httpx.Response(200, json={'contexts': [] if self.no_grants else [grant] + ([dict(grant, id=999)] if self.multiple_grants else []),
                'next_cursor': 10 if self.paginated_contexts else None})
        if path == '/dev-auth/context':
            return httpx.Response(200, json=grant)
        if path == '/dev-auth/me':
            return httpx.Response(200, json=dict(identity, role='teacher') if self.wrong_identity else identity)
        if path == '/dev-auth/logout':
            if self.logout_failure:
                return httpx.Response(503)
            self.active_tokens.discard(token)
            return httpx.Response(200, json={'logged_out': True})
        if path == '/academic/student/journey':
            self.reads += 1
            return httpx.Response(200, json=self.data[alias])
        return httpx.Response(404)


def make_synthetic_auth():
    fixture = ControlledUpstream()
    auth = DevAuth(development=True, base_url='http://127.0.0.1:9', accounts=ACCOUNTS,
        transport=httpx.MockTransport(fixture.handle))
    auth.fixture = fixture
    return auth


@asynccontextmanager
async def synthetic_auth():
    auth = make_synthetic_auth()
    try:
        yield auth
    finally:
        await auth.aclose()
