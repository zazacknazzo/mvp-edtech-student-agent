"""HTTP adapter tests over real ephemeral loopback sockets; no TestClient."""
import asyncio
from contextlib import asynccontextmanager
import socket
import unittest
from uuid import uuid4

import httpx
import uvicorn

from student_agent.web_synthetic import make_synthetic_auth

BASE = '/student-agent/v1'


@asynccontextmanager
async def running_server(**kwargs):
    from student_agent.web import create_app
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    ready = asyncio.Event()
    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            ready.set()
    auth = kwargs.pop('auth', None) or make_synthetic_auth()
    app = create_app(auth=auth, origin=kwargs.pop('origin', origin), development=True, **kwargs)
    server = Server(uvicorn.Config(app, host='127.0.0.1', port=port,
        log_config=None, access_log=False, proxy_headers=False, lifespan='on'))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    await asyncio.wait_for(ready.wait(), 5)
    async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=5,
        headers={'Origin': origin, 'X-Student-Agent-Request': '1'}) as client:
        try:
            yield client, auth.fixture, app
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 5)
            sock.close()


async def login(client, alias='a'):
    response = await client.post(BASE + '/dev/session', json={
        'username': 'synthetic-' + alias, 'password': 'synthetic-only'})
    assert response.status_code == 200, response.text
    return response


async def thread(client):
    response = await client.post(BASE + '/threads', json={})
    assert response.status_code == 201, response.text
    return response.json()['thread_id']


async def turn(client, tid, revision=0, input=None, client_id=None):
    return await client.post(f'{BASE}/threads/{tid}/turns', json={
        'client_turn_id': client_id or str(uuid4()), 'expected_revision': revision,
        'input': input or {'kind':'typed', 'intent':{'operation':'subjects', 'target':'self'}}})


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def test_login_cookie_thread_typed_data_and_logout(self):
        async with running_server() as (client, fixture, app):
            response = await login(client)
            cookie = response.headers['set-cookie'].lower()
            for flag in ('httponly', 'samesite=strict', 'path=/student-agent/v1', 'max-age=1800'):
                self.assertIn(flag, cookie)
            self.assertEqual((await client.get(BASE + '/session')).status_code, 200)
            tid = await thread(client)
            response = await turn(client, tid, input={'kind':'typed', 'intent':{
                'operation':'assessments', 'target':'self', 'selection':'section:10'}})
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(body['presentation']['payload']['assessments'][0]['results'][0]['score'], '0')
            self.assertEqual(body['telemetry'], {'model_calls':0, 'tool_requests':2})
            self.assertEqual(body['revision'], 1)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertEqual((await client.delete(BASE + '/session')).status_code, 204)
            self.assertEqual((await client.get(BASE + '/session')).status_code, 401)
            self.assertEqual(fixture.active_tokens, set())

    async def test_text_personal_confirmation_runtime_choice_and_cancellation(self):
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            proposal = (await turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'})).json()
            self.assertEqual(proposal['decision']['reason'], 'CONFIRM_INTENT')
            self.assertEqual(fixture.reads, 0)
            cancel = await turn(client, tid, 1, {'kind':'confirm', 'decision_id':proposal['decision']['id'], 'accept':False})
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertEqual(fixture.reads, 0)
            self.assertIsNone(cancel.json()['decision'])
            proposal = (await turn(client, tid, 2, {'kind':'text','text':'Minhas notas em Física'})).json()
            accepted = await turn(client, tid, 3, {'kind':'confirm', 'decision_id':proposal['decision']['id'], 'accept':True})
            self.assertEqual(accepted.json()['presentation']['kind'], 'assessments')
            self.assertEqual(accepted.json()['telemetry']['model_calls'], 0)
            choice = (await turn(client, tid, 4, {'kind':'typed','intent':{
                'operation':'assessments','target':'self','query':'Matemática','subdivision_ref':'subdivision:1'}})).json()
            self.assertEqual(choice['decision']['reason'], 'AMBIGUOUS_SELECTION')
            options = choice['choices'][0]['options']
            self.assertEqual([o['value'] for o in options], ['section:1', 'section:3'])
            reads = fixture.reads
            invalid = await turn(client, tid, 5, {'kind':'confirm','decision_id':choice['decision']['id'],
                'accept':True, 'selection':'section:2'})
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(fixture.reads, reads)
            selected = await turn(client, tid, 5, {'kind':'confirm','decision_id':choice['decision']['id'],
                'accept':True,'selection':'section:1'})
            self.assertEqual(selected.status_code, 200, selected.text)
            data = selected.json()['presentation']['payload']
            self.assertTrue(all(a['subdivision']['ref']=='subdivision:1' for a in data['assessments']))
            replay = await turn(client, tid, 6, {'kind':'confirm','decision_id':choice['decision']['id'],
                'accept':True,'selection':'section:1'})
            self.assertEqual(replay.status_code, 409)

    async def test_omission_inherits_null_clears_and_dashboard_does_not_change_thread(self):
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            first = await turn(client, tid, input={'kind':'typed','intent':{'operation':'assessments',
                'target':'self','selection':'section:1','subdivision_ref':'subdivision:1'}})
            self.assertEqual(first.status_code, 200)
            omitted = (await turn(client, tid, 1, {'kind':'typed','intent':{'operation':'minimum','target':'self'}})).json()
            self.assertTrue(all(a['subdivision']['ref']=='subdivision:1' for a in omitted['presentation']['payload']['assessments']))
            dashboard = await client.get(f'{BASE}/threads/{tid}/dashboard', params={'selection':'section:2'})
            self.assertEqual(dashboard.status_code, 200, dashboard.text)
            self.assertEqual(len(dashboard.json()['presentations']), 2)
            self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).json()['revision'], 2)
            null = (await turn(client, tid, 2, {'kind':'typed','intent':{'operation':'minimum','target':'self','subdivision_ref':None}})).json()
            self.assertEqual({a['subdivision']['ref'] for a in null['presentation']['payload']['assessments']}, {'subdivision:1','subdivision:2'})
            self.assertEqual(null['presentation']['payload']['section']['ref'], 'section:1')

    async def test_a_b_thread_isolation_statuses_validation_csrf_and_no_echo(self):
        async with running_server() as (client, fixture, app):
            unauthenticated = await turn(client, 'missing')
            self.assertEqual(unauthenticated.status_code, 401)
            await login(client)
            a_cookie = client.cookies.get('student_agent_session')
            tid = await thread(client)
            for headers in ({'Origin':'https://foreign.invalid'}, {'Origin':''}, {'X-Student-Agent-Request':'0'}):
                response = await client.post(BASE+'/threads', json={}, headers=headers)
                self.assertEqual(response.status_code, 403)
            denied_host = await client.get(BASE+'/session', headers={'Host':'evil.invalid'})
            self.assertEqual(denied_host.status_code, 403)
            extra = await client.post(BASE+'/threads', json={'student_id':'SECRET_ECHO'})
            self.assertEqual(extra.status_code, 422)
            too_large = await client.post(BASE+'/threads', content=b'"'+b'x'*16384+b'"', headers={'Content-Type':'application/json'})
            self.assertEqual(too_large.status_code, 413)
            async def chunks():
                yield b'x'*10000
                yield b'x'*7000
            chunked = await client.post(BASE+'/threads', content=chunks(), headers={'Content-Type':'application/json'})
            self.assertEqual(chunked.status_code, 413)
            malformed = await client.post(BASE+'/threads', content='{"password":"SECRET_ECHO",', headers={'Content-Type':'application/json'})
            self.assertEqual(malformed.status_code, 422)
            for response in (extra, too_large, chunked, malformed, denied_host, unauthenticated):
                self.assertNotIn('SECRET_ECHO', response.text)
                self.assertEqual(response.headers['cache-control'], 'no-store')
                self.assertIn('application/json', response.headers['content-type'])
            # Separate cookie jar: logging B in must not replace/revoke A.
            client.cookies.clear()
            await login(client, 'b')
            foreign = await client.get(f'{BASE}/threads/{tid}')
            unknown = await client.get(f'{BASE}/threads/missing')
            self.assertEqual(foreign.status_code, 404)
            self.assertEqual(unknown.status_code, 404)
            tb = await thread(client)
            b_data = (await turn(client, tb, input={'kind':'typed','intent':{'operation':'assessments','target':'self','selection':'section:10'}})).json()
            self.assertEqual(b_data['presentation']['payload']['assessments'][0]['results'][0]['score'], '9.50')
            client.cookies.clear()
            client.cookies.set('student_agent_session', a_cookie)
            a_data = (await turn(client, tid, input={'kind':'typed','intent':{'operation':'assessments','target':'self','selection':'section:10'}})).json()
            self.assertEqual(a_data['presentation']['payload']['assessments'][0]['results'][0]['score'], '0')
            other_thread = await thread(client)
            follow = await turn(client, other_thread, input={'kind':'typed','intent':{'operation':'minimum','target':'self'}})
            self.assertIsNone(follow.json()['presentation'])
            general = await turn(client, other_thread, 1, {'kind':'text','text':'Explique evaporação'})
            self.assertEqual(general.status_code, 503)
            self.assertEqual(general.json()['mode'], 'general')
            self.assertEqual(general.json()['telemetry']['model_calls'], 0)
            for path in ('/docs', '/openapi.json', BASE+'/nope'):
                self.assertEqual((await client.get(path)).status_code, 404)

    async def test_admission_dedup_limits_ttl_and_no_reexecution(self):
        from student_agent.web_service import Limits
        now = [0.0]
        async with running_server(clock=lambda:now[0], limits=Limits(sessions=1, threads=1,
                dedup=2, dedup_ttl=10, session_ttl=100, thread_ttl=50, pending_ttl=5)) as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            self.assertEqual((await client.post(BASE+'/threads', json={})).status_code, 409)
            duplicate_id = str(uuid4())
            self.assertEqual((await turn(client, tid, client_id=duplicate_id)).status_code, 200)
            reads = fixture.reads
            duplicate = await turn(client, tid, 1, client_id=duplicate_id)
            self.assertEqual(duplicate.json()['status'], 'DUPLICATE_TURN')
            stale = await turn(client, tid, 0)
            self.assertEqual(stale.json()['status'], 'STALE_REVISION')
            self.assertEqual(fixture.reads, reads)
            self.assertEqual((await turn(client, tid, 1)).status_code, 200)
            reads = fixture.reads
            limited = await turn(client, tid, 2)
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.json()['status'], 'DEDUPLICATION_LIMIT')
            self.assertNotIn('presentation', limited.json())
            self.assertEqual(fixture.reads, reads)
            now[0] = 11
            self.assertEqual((await turn(client, tid, 2)).status_code, 200)
            # Session capacity is global, including simultaneous logins.
            cookie = client.cookies.get('student_agent_session')
            client.cookies.clear()
            limit_session = await client.post(BASE+'/dev/session', json={'username':'synthetic-b','password':'synthetic-only'})
            self.assertEqual(limit_session.json()['status'], 'SESSION_LIMIT')
            client.cookies.set('student_agent_session', cookie)
            now[0] = 51
            self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).status_code, 404)
            new_thread = await thread(client)
            now[0] = 101
            self.assertEqual((await client.get(BASE+'/session')).status_code, 401)
            client.cookies.clear()
            self.assertEqual((await login(client, 'b')).status_code, 200)

    async def test_decision_expiry_unoffered_scope_stale_option_and_safe_statuses(self):
        from student_agent.web_service import Limits
        now = [0.0]
        async with running_server(clock=lambda:now[0], limits=Limits(pending_ttl=5)) as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            proposal = (await turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'})).json()
            now[0] = 6
            expired = await turn(client, tid, 1, {'kind':'confirm','decision_id':proposal['decision']['id'],'accept':True})
            self.assertEqual(expired.json()['status'], 'STALE_DECISION')
            self.assertEqual(fixture.reads, 0)
            choice = (await turn(client, tid, 1, {'kind':'typed','intent':{'operation':'assessments','target':'self','query':'Matemática'}})).json()
            denied_period = await turn(client, tid, 2, {'kind':'confirm','decision_id':choice['decision']['id'],
                'accept':True,'selection':'section:1','subdivision_ref':'subdivision:1'})
            self.assertEqual(denied_period.status_code, 422)
            fixture.data['synthetic-ambiguous']['sections'] = [s for s in fixture.data['synthetic-ambiguous']['sections'] if s['ref'] != 'section:1']
            # Current source removed the offered option: it cannot be executed using stale evidence.
            chosen = await turn(client, tid, 2, {'kind':'confirm','decision_id':choice['decision']['id'],
                'accept':True,'selection':'section:1'})
            self.assertIn(chosen.status_code, (404, 502))
            self.assertIsNone(chosen.json()['presentation'])
            self.assertEqual(chosen.json()['choices'], [])
            unknown = await turn(client, tid, 3, {'kind':'typed','intent':{'operation':'assessments','target':'unknown'}})
            self.assertEqual(unknown.json()['status'], 'CLARIFICATION_REQUIRED')
            third = await turn(client, tid, 4, {'kind':'text','text':'Mostre as notas da minha colega'})
            self.assertEqual(third.json()['status'], 'UNSUPPORTED_TARGET')
            mixed = await turn(client, tid, 5, {'kind':'typed','intent':{'operation':'assessments','target':'self','query':'Física','selection':'section:2'}})
            self.assertEqual(mixed.status_code, 422)
            for params in ({'subdivision_ref':'subdivision:1'}, {'school_id':'1'}, {'selection':'bad'}):
                self.assertEqual((await client.get(f'{BASE}/threads/{tid}/dashboard', params=params)).status_code, 422)

    async def test_concurrent_admission_has_no_retry_and_other_threads_continue(self):
        async with running_server() as (client, fixture, app):
            await login(client)
            tid, other = await thread(client), await thread(client)
            entered, release = asyncio.Event(), asyncio.Event()
            first = True
            async def barrier(request):
                nonlocal first
                if request.url.path == '/academic/student/journey' and first:
                    first = False
                    entered.set()
                    await release.wait()
            fixture.before_response = barrier
            task = asyncio.create_task(turn(client, tid))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                concurrent = await turn(client, tid)
                self.assertEqual(concurrent.json()['status'], 'THREAD_BUSY')
                dashboard = await client.get(f'{BASE}/threads/{tid}/dashboard')
                self.assertEqual(dashboard.json()['status'], 'THREAD_BUSY')
                # Registry lock is not held across the upstream I/O barrier.
                independent = await turn(client, other)
                self.assertEqual(independent.status_code, 200)
            finally:
                release.set()
            self.assertEqual((await task).status_code, 200)
            self.assertEqual(fixture.reads, 2)

    async def test_logout_discards_suppressed_cancellation_for_turn_cards_and_dashboard(self):
        for variant in ('turn', 'card', 'dashboard'):
            with self.subTest(variant=variant):
                async with running_server() as (client, fixture, app):
                    await login(client)
                    tid = await thread(client)
                    entered, release, cancelled = asyncio.Event(), asyncio.Event(), asyncio.Event()
                    triggered = False
                    me_calls = 0
                    async def barrier(request):
                        nonlocal triggered, me_calls
                        path = request.url.path
                        if path == '/dev-auth/me':
                            me_calls += 1
                        block = (path == '/dev-auth/me' and me_calls == 2) if variant == 'card' else path == '/academic/student/journey'
                        if block and not triggered:
                            triggered = True
                            entered.set()
                            try:
                                await release.wait()
                            except asyncio.CancelledError:
                                cancelled.set()
                                await release.wait()  # deliberately suppress one cancellation
                    fixture.before_response = barrier
                    request = (client.get(f'{BASE}/threads/{tid}/dashboard') if variant == 'dashboard'
                        else turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'} if variant == 'card' else None))
                    task = asyncio.create_task(request)
                    try:
                        await asyncio.wait_for(entered.wait(), 3)
                        logout = await client.delete(BASE+'/session')
                        self.assertEqual(logout.status_code, 204)
                        await asyncio.wait_for(cancelled.wait(), 3)
                    finally:
                        release.set()
                    response = await task
                    self.assertEqual(response.status_code, 401, response.text)
                    self.assertNotIn('presentation', response.json())
                    self.assertNotIn('choices', response.json())
                    self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).status_code, 401)

    async def test_revoked_upstream_and_logout_failure_are_safe_and_logged_without_secrets(self):
        async with running_server() as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            tokens = list(fixture.active_tokens)
            fixture.wrong_identity = True
            denied = await turn(client, tid)
            self.assertEqual(denied.status_code, 403)
            self.assertNotIn('presentation', denied.json())
            fixture.wrong_identity = False
            await login(client)
            fixture.logout_failure = True
            with self.assertLogs('student_agent.web', level='WARNING') as logs:
                logout = await client.delete(BASE+'/session')
            self.assertEqual(logout.status_code, 204)
            self.assertEqual((await client.get(BASE+'/session')).status_code, 401)
            self.assertIn('remote_logout_failed', str(logs.output))
            for secret in tokens + ['synthetic-only','Authorization','Bearer']:
                self.assertNotIn(secret, str(logs.output))

    async def test_transport_deadline_bounds_suppressed_upstream_and_prevents_late_commit(self):
        from student_agent.web_service import Limits
        async with running_server(limits=Limits(deadline=.05)) as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
            async def barrier(request):
                if request.url.path == '/academic/student/journey':
                    entered.set()
                    try:
                        await release.wait()
                    except asyncio.CancelledError:
                        cancelled.set()
                        await release.wait()
            fixture.before_response = barrier
            response_task = asyncio.create_task(turn(client, tid))
            await asyncio.wait_for(entered.wait(), 3)
            try:
                response = await asyncio.wait_for(response_task, 2)
                self.assertEqual(response.status_code, 504, response.text)
                self.assertIsNone(response.json().get('presentation'))
                await asyncio.wait_for(cancelled.wait(), 2)
                before = (await client.get(f'{BASE}/threads/{tid}')).json()['revision']
            finally:
                fixture.before_response = None
                release.set()
            # A fresh follow-up has no selector/facts from the timed-out candidate.
            following = await turn(client, tid, before, {'kind':'typed','intent':{'operation':'minimum','target':'self'}})
            self.assertIsNone(following.json()['presentation'])

    async def test_presentation_and_envelope_budgets_fail_without_data(self):
        from student_agent.web_service import Limits
        for limits in (Limits(presentation_bytes=100), Limits(envelope_bytes=700)):
            async with running_server(limits=limits) as (client, fixture, app):
                await login(client)
                tid = await thread(client)
                response = await turn(client, tid)
                self.assertEqual(response.status_code, 502)
                self.assertEqual(response.json()['revision'], 1)
                self.assertIsNone(response.json().get('presentation'))
                self.assertFalse(response.json().get('choices'))
                self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).json()['revision'], 1)

    async def test_transport_deadline_also_applies_to_login_before_thread_admission(self):
        from student_agent.web_service import Limits
        async with running_server(limits=Limits(deadline=.05)) as (client, fixture, app):
            entered, release = asyncio.Event(), asyncio.Event()
            async def barrier(request):
                if request.url.path == '/dev-auth/login':
                    entered.set()
                    await release.wait()
            fixture.before_response = barrier
            task = asyncio.create_task(client.post(BASE+'/dev/session', json={
                'username':'synthetic-a','password':'synthetic-only'}))
            await asyncio.wait_for(entered.wait(), 2)
            try:
                response = await asyncio.wait_for(asyncio.shield(task), .5)
                self.assertEqual(response.status_code, 504)
            finally:
                release.set()
                await task

    async def test_all_typed_operations_and_explicit_command_return_runtime_payloads_without_model(self):
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            for revision, operation in enumerate(('subjects','assessments','minimum','maximum','recovery')):
                intent = {'operation':operation,'target':'self'}
                if operation != 'subjects':
                    intent['selection'] = 'section:1'
                response = await turn(client, tid, revision, {'kind':'typed','intent':intent})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['presentation']['kind'], 'subjects' if operation == 'subjects' else 'assessments')
                self.assertEqual(response.json()['telemetry']['model_calls'], 0)
                self.assertEqual(response.json()['presentation']['source_coverage'], 'unknown')
            command = await turn(client, tid, 5, {'kind':'text','text':'/notas Física'})
            self.assertEqual(command.status_code, 200)
            self.assertEqual(command.json()['presentation']['payload']['section']['ref'], 'section:2')
            self.assertEqual(command.json()['telemetry']['model_calls'], 0)
            period = await turn(client, tid, 6, {'kind':'text','text':'minhas notas no segundo bimestre'})
            self.assertEqual(period.json()['status'], 'CLARIFICATION_REQUIRED')
            self.assertEqual(period.json()['choices'], [])
            self.assertIsNone(period.json()['decision'])

    async def test_global_pending_limit_is_admitted_safe_failure_then_releases_on_cancel(self):
        from student_agent.web_service import Limits
        async with running_server(limits=Limits(pending=1)) as (client, fixture, app):
            await login(client)
            a, b = await thread(client), await thread(client)
            proposal = (await turn(client, a, input={'kind':'text','text':'Minhas notas em Física'})).json()
            limited = await turn(client, b, input={'kind':'text','text':'Minhas notas em Física'})
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.json()['revision'], 1)
            self.assertEqual(limited.json()['choices'], [])
            await turn(client, a, 1, {'kind':'confirm','decision_id':proposal['decision']['id'],'accept':False})
            allowed = await turn(client, b, 1, {'kind':'text','text':'Minhas notas em Física'})
            self.assertEqual(allowed.status_code, 200)
            self.assertIsNotNone(allowed.json()['decision'])
            self.assertEqual(fixture.reads, 0)

    async def test_incomplete_body_deadline_and_strict_variants_cors_and_params(self):
        from student_agent.web_service import Limits
        async with running_server(limits=Limits(deadline=.05)) as (client, fixture, app):
            port = client.base_url.port
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            writer.write((f'POST {BASE}/threads HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
                f'Origin: http://127.0.0.1:{port}\r\nX-Student-Agent-Request: 1\r\n'
                'Content-Type: application/json\r\nContent-Length: 100\r\n\r\n').encode())
            await writer.drain()
            response = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2)
            self.assertIn(b'504', response)
            self.assertIn(b'cache-control: no-store', response.lower())
            writer.close()
            await writer.wait_closed()
            await login(client)
            tid = await thread(client)
            invalid_inputs = [
                {'kind':'text','text':'hello','intent':{}},
                {'kind':'typed','intent':{'operation':'general','target':'self'}},
                {'kind':'typed','intent':{'operation':'subjects','target':'self','student_id':1}},
                {'kind':'confirm','decision_id':'fake','accept':1},
                {'kind':'typed','intent':{'operation':'assessments','target':'self','selection':'not-a-ref'}},
            ]
            for value in invalid_inputs:
                self.assertEqual((await turn(client, tid, input=value)).status_code, 422)
            self.assertEqual((await client.get(BASE+'/session?token=SECRET_ECHO')).status_code, 422)
            duplicated = await client.get(f'{BASE}/threads/{tid}/dashboard?selection=section:10&selection=section:10')
            self.assertEqual(duplicated.status_code, 422)
            preflight = await client.options(BASE+'/threads', headers={'Origin':'https://foreign.invalid'})
            self.assertEqual(preflight.status_code, 403)
            self.assertNotIn('access-control-allow-origin', preflight.headers)
            self.assertEqual(fixture.reads, 0)
