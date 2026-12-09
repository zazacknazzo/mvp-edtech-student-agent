"""Local synthetic FastAPI factory. Use the guarded launcher, single worker."""
import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from .web_auth import AuthFailure
from .web_contracts import (DashboardQuery, DevLogin, Empty, ErrorEnvelope, HTTP_STATUS,
                            TurnRequest)
from .web_service import Limits, REQUEST_DEADLINE, WebFailure, WebService, check_deadline

BASE = '/student-agent/v1'
COOKIE = 'student_agent_session'
SAFE_MESSAGE = 'Não foi possível concluir a solicitação. Reconcilie a sessão e tente explicitamente.'


def failure(status):
    return JSONResponse(ErrorEnvelope(correlation_id=uuid4(), status=status,
        message=SAFE_MESSAGE).model_dump(mode='json'), status_code=HTTP_STATUS[status],
        headers={'Cache-Control':'no-store'})


class LocalBoundary:
    """Pure ASGI: bound bytes before JSON parsing, enforce local host/CSRF, sanitize."""
    def __init__(self, app, *, origin, deadline):
        self.app, self.origin, self.deadline = app, origin, deadline
        self.authority = urlsplit(origin).netloc

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        end = monotonic() + self.deadline
        headers = {}
        duplicate = False
        for key, value in scope['headers']:
            key = key.lower()
            if key in headers and key in {b'host', b'origin', b'content-length', b'content-type', b'x-student-agent-request'}:
                duplicate = True
            headers[key] = value
        status = None
        if (duplicate or headers.get(b'host', b'').decode('latin1') != self.authority
                or (scope.get('client') and scope['client'][0] not in {'127.0.0.1', '::1'})):
            status = 'HOST_DENIED'
        elif scope.get('query_string') and len(scope['query_string']) > 4096:
            status = 'PAYLOAD_TOO_LARGE'
        elif headers.get(b'origin') not in {None, self.origin.encode()}:
            status = 'ORIGIN_DENIED'
        elif scope['method'] in {'POST', 'DELETE', 'PUT', 'PATCH'} and (
                headers.get(b'origin') != self.origin.encode() or headers.get(b'x-student-agent-request') != b'1'):
            status = 'ORIGIN_DENIED'
        if status:
            return await failure(status)(scope, receive, send)
        try:
            length = int(headers.get(b'content-length', b'0'))
            if length < 0:
                raise ValueError
        except ValueError:
            return await failure('INVALID_INPUT')(scope, receive, send)
        if length > 16384:
            return await failure('PAYLOAD_TOO_LARGE')(scope, receive, send)
        body = bytearray()
        while True:
            try:
                message = await asyncio.wait_for(receive(), max(0, min(5, end-monotonic())))
            except TimeoutError:
                return await failure('TIMEOUT')(scope, receive, send)
            if message['type'] == 'http.disconnect':
                return
            body.extend(message.get('body', b''))
            if len(body) > 16384:
                return await failure('PAYLOAD_TOO_LARGE')(scope, receive, send)
            if not message.get('more_body'):
                break
        if (body or scope['method'] == 'POST') and headers.get(b'content-type', b'').split(b';')[0].strip() != b'application/json':
            return await failure('INVALID_INPUT')(scope, receive, send)
        if body and scope['method'] in {'GET', 'DELETE'}:
            return await failure('INVALID_INPUT')(scope, receive, send)
        delivered = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type':'http.request', 'body':bytes(body), 'more_body':False}
            return await receive()
        started = replaced = False
        async def no_store(message):
            nonlocal started, replaced
            if replaced:
                return
            if message['type'] == 'http.response.start':
                started = True
                if monotonic() >= end:
                    replaced = True
                    cleanup = scope.get('student_agent_late_login')
                    if cleanup:
                        cleanup()
                    return await failure('TIMEOUT')(scope, receive, send)
                message['headers'] = [(k,v) for k,v in message['headers'] if k.lower() != b'cache-control'] + [(b'cache-control', b'no-store')]
            await send(message)
        context_token = REQUEST_DEADLINE.set(end)
        try:
            await self.app(scope, replay, no_store)
        except (Exception, asyncio.CancelledError):
            if not started:
                await failure('UPSTREAM_FAILURE')(scope, receive, no_store)
        finally:
            REQUEST_DEADLINE.reset(context_token)


def create_app(*, auth=None, origin='http://127.0.0.1:8765', development=False,
               limits=Limits(), clock=None, wall_clock=None):
    url = urlsplit(origin)
    if (not development or url.scheme != 'http' or url.hostname not in {'127.0.0.1', '::1'}
            or url.username or url.password or url.path or url.query or url.fragment):
        raise ValueError('literal loopback development origin required')
    if auth is None:
        from .web_synthetic import make_synthetic_auth
        auth = make_synthetic_auth()
    kwargs = dict(limits=limits, wall_clock=wall_clock)
    if clock is not None:
        kwargs['clock'] = clock
    service = WebService(auth, **kwargs)
    @asynccontextmanager
    async def lifespan(app):
        stop = asyncio.Event()
        async def cleanup():
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), 30)
                except TimeoutError:
                    service.cleanup()
        task = asyncio.create_task(cleanup())
        try:
            yield
        finally:
            stop.set()
            await task
            await service.close()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.service = service
    app.add_middleware(LocalBoundary, origin=origin, deadline=limits.deadline)

    def wire(value, status=200):
        # Round-trip response validation precedes byte budget and delivery.
        validated = type(value).model_validate_json(value.model_dump_json())
        encoded = validated.model_dump_json().encode()
        if len(encoded) > limits.envelope_bytes:
            raise WebFailure('UPSTREAM_FAILURE')
        check_deadline()
        return Response(encoded, status_code=status, media_type='application/json', headers={'Cache-Control':'no-store'})

    def no_query(request):
        if request.query_params:
            raise WebFailure('INVALID_INPUT')

    async def checked(request):
        session = service.session(request.cookies.get(COOKIE))
        await service.bounded(service.verify(session))
        return session

    @app.exception_handler(WebFailure)
    @app.exception_handler(AuthFailure)
    async def safe_failure(request, error):
        response = failure(error.status)
        if error.status in {'AUTH_REQUIRED', 'ACCESS_DENIED'}:
            response.delete_cookie(COOKIE, path=BASE, httponly=True, samesite='strict')
        return response

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def invalid(request, error):
        return failure('INVALID_INPUT')

    @app.exception_handler(ResponseValidationError)
    async def invalid_response(request, error):
        return failure('UPSTREAM_FAILURE')

    @app.exception_handler(HTTPException)
    async def missing(request, error):
        return failure('METHOD_NOT_ALLOWED' if error.status_code == 405 else 'NOT_FOUND')

    @app.post(BASE + '/dev/session')
    async def login(request: Request, body: DevLogin):
        no_query(request)
        old = service.sessions.get(request.cookies.get(COOKIE))
        if old:
            await service.bounded(service.logout(old))
        cookie, view = await service.bounded(service.login(body), on_late=service.discard_login)
        def late_login():
            service.discard_login((cookie, view))
        request.scope['student_agent_late_login'] = late_login
        try:
            response = wire(view)
        except BaseException:
            late_login()
            raise
        response.set_cookie(COOKIE, cookie, max_age=int(limits.session_ttl), path=BASE,
            httponly=True, samesite='strict', secure=False)
        return response

    @app.get(BASE + '/session')
    async def session(request: Request):
        no_query(request)
        return wire(service.session_view(await checked(request)))

    @app.delete(BASE + '/session', status_code=204)
    async def logout(request: Request):
        no_query(request)
        # Do not wait for upstream verification to revoke the local generation.
        await service.bounded(service.logout(service.session(request.cookies.get(COOKIE))))
        check_deadline()
        response = Response(status_code=204, headers={'Cache-Control':'no-store'})
        response.delete_cookie(COOKIE, path=BASE, httponly=True, samesite='strict')
        return response

    @app.post(BASE + '/threads', status_code=201)
    async def create_thread(request: Request, body: Empty):
        no_query(request)
        return wire(service.create_thread(await checked(request)), 201)

    @app.get(BASE + '/threads/{thread_id}')
    async def get_thread(request: Request, thread_id: str):
        no_query(request)
        session = await checked(request)
        return wire(service.thread_view(service.thread(session, thread_id)))

    @app.get(BASE + '/threads/{thread_id}/dashboard')
    async def dashboard(request: Request, thread_id: str):
        if len(request.query_params) != len(request.query_params.multi_items()):
            raise WebFailure('INVALID_INPUT')
        query = DashboardQuery.model_validate(dict(request.query_params))
        session = await checked(request)
        thread = service.thread(session, thread_id)
        return wire(await service.dashboard(session, thread, query))

    @app.post(BASE + '/threads/{thread_id}/turns')
    async def turn(request: Request, thread_id: str, body: TurnRequest):
        no_query(request)
        session = await checked(request)
        thread = service.thread(session, thread_id)
        value = await service.turn(session, thread, body)
        return wire(value, HTTP_STATUS[value.status])

    return app
