"""Gate 05-A regressions: consumer-visible scope and deterministic deadline edges."""
from unittest.mock import patch
import unittest

from student_agent.tests.test_web_http import BASE, login, running_server, thread, turn
from student_agent.web_contracts import DashboardView, SessionView, TurnResponse


class IntegrationEdges(unittest.IsolatedAsyncioTestCase):
    def test_scope_label_null_omission_new_offer_and_indeterminate_offer(self):
        from student_agent.contracts import TurnIntent
        from student_agent.grounding import Selection
        from student_agent.web_service import confirmation_label
        previous = Selection('matematica', 'section:1', 'assessments', 'subdivision:1', 'section:1')
        inherited = confirmation_label(TurnIntent(operation='minimum',target='self'), previous)
        self.assertIn('subdivision:1 (herdado)', inherited)
        cleared = confirmation_label(TurnIntent(operation='minimum',target='self',subdivision_ref=None), previous)
        self.assertIn('limpo explicitamente', cleared)
        self.assertNotIn('subdivision:1', cleared)
        changed = confirmation_label(TurnIntent(operation='minimum',target='self',selection='section:2'), previous)
        self.assertIn('oferta: section:2', changed)
        self.assertNotIn('subdivision:1', changed)
        self.assertIn('limpo ao alterar', changed)
        unknown = confirmation_label(TurnIntent(operation='minimum',target='self'), None)
        self.assertIn('oferta indeterminada', unknown)
        self.assertNotIn('section:', unknown)
        self.assertNotIn('subdivision:', unknown)

    async def test_personal_card_displays_effective_scope_without_reading(self):
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            await turn(client, tid, input={'kind':'typed', 'intent':{
                'operation':'assessments', 'target':'self', 'selection':'section:1',
                'subdivision_ref':'subdivision:1'}})
            reads = fixture.reads
            proposal = (await turn(client, tid, 1, {'kind':'text', 'text':'E a menor?'})).json()
            label = proposal['choices'][0]['options'][0]['label']
            for text in ('Menor', 'section:1', 'subdivision:1', 'herdado'):
                self.assertIn(text, label)
            self.assertEqual(fixture.reads, reads)
            self.assertEqual(proposal['telemetry']['model_calls'], 0)
            # Confirmation cannot silently change the proposed period.
            bad = await turn(client, tid, 2, {'kind':'confirm',
                'decision_id':proposal['decision']['id'], 'accept':True, 'subdivision_ref':None})
            self.assertEqual(bad.status_code, 422)
            self.assertEqual(fixture.reads, reads)
            accepted = await turn(client, tid, 2, {'kind':'confirm',
                'decision_id':proposal['decision']['id'], 'accept':True})
            self.assertEqual({a['subdivision']['ref'] for a in
                accepted.json()['presentation']['payload']['assessments']}, {'subdivision:1'})
            replay = await turn(client, tid, 3, {'kind':'confirm',
                'decision_id':proposal['decision']['id'], 'accept':True})
            self.assertEqual(replay.status_code, 409)
            cleared = (await turn(client, tid, 3, {'kind':'text', 'text':'Considere o ano inteiro'})).json()
            self.assertIn('limpo', cleared['choices'][0]['options'][0]['label'])
            self.assertIn('ano letivo inteiro', cleared['choices'][0]['options'][0]['label'])
            changed = (await turn(client, tid, 4, {'kind':'text', 'text':'Minhas notas em Física'})).json()
            label = changed['choices'][0]['options'][0]['label']
            self.assertIn('fisica', label)
            self.assertNotIn('section:1', label)
            self.assertNotIn('subdivision:1', label)
            self.assertIn('limpo', label)
            self.assertEqual(fixture.reads, reads + 2)

    async def test_deadline_at_turn_publication_does_not_commit_candidate(self):
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            original = TurnResponse.model_dump_json
            def cross_deadline(value, *args, **kwargs):
                encoded = original(value, *args, **kwargs)
                now[0] = 51.0
                return encoded
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(TurnResponse, 'model_dump_json', cross_deadline):
                response = await turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'})
            self.assertEqual(response.status_code, 504)
            self.assertNotIn('choices', response.json())
            state = next(iter(app.state.service.sessions.values())).threads[tid]
            self.assertEqual(state.revision, 1)
            self.assertIsNone(state.decision)
            self.assertIsNone(state.state.selection)
            self.assertFalse(state.busy)

    async def test_deadline_at_dashboard_and_login_serialization(self):
        for dto in (DashboardView, SessionView):
            with self.subTest(dto=dto.__name__):
                now = [0.0]
                async with running_server() as (client, fixture, app):
                    if dto is DashboardView:
                        await login(client)
                        tid = await thread(client)
                    original = dto.model_dump_json
                    def cross_deadline(value, *args, **kwargs):
                        encoded = original(value, *args, **kwargs)
                        now[0] = 51.0
                        return encoded
                    with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                         patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                         patch.object(dto, 'model_dump_json', cross_deadline):
                        if dto is DashboardView:
                            response = await client.get(f'{BASE}/threads/{tid}/dashboard')
                        else:
                            response = await client.post(BASE+'/dev/session', json={
                                'username':'synthetic-a','password':'synthetic-only'})
                    self.assertEqual(response.status_code, 504)
                    self.assertEqual(response.headers['cache-control'], 'no-store')
                    self.assertNotIn('presentations', response.json())
                    if dto is SessionView:
                        self.assertNotIn('student_agent_session=', response.headers.get('set-cookie', ''))
                        self.assertFalse(app.state.service.sessions)
                        import asyncio
                        await asyncio.gather(*list(app.state.service.background))
                        self.assertFalse(fixture.active_tokens)

    async def test_deadline_after_remote_logout_preserves_local_revocation(self):
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client)
            async def advance(request):
                if request.url.path == '/dev-auth/logout':
                    now[0] = 51.0
            fixture.before_response = advance
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]):
                response = await client.delete(BASE+'/session')
            self.assertEqual(response.status_code, 504)
            self.assertFalse(app.state.service.sessions)
            self.assertEqual((await client.get(BASE+'/session')).status_code, 401)

    async def test_deadline_at_response_start_cannot_deliver_login_cookie(self):
        from fastapi.responses import Response
        now = [0.0]
        async with running_server() as (client, fixture, app):
            original = Response.__call__
            async def cross_deadline(value, scope, receive, send):
                now[0] = 51.0
                return await original(value, scope, receive, send)
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(Response, '__call__', cross_deadline):
                response = await client.post(BASE+'/dev/session', json={
                    'username':'synthetic-a','password':'synthetic-only'})
            self.assertEqual(response.status_code, 504)
            self.assertNotIn('student_agent_session=', response.headers.get('set-cookie', ''))
            self.assertFalse(app.state.service.sessions)

    async def test_login_result_finishing_after_deadline_is_revoked(self):
        import asyncio
        now = [0.0]
        async with running_server() as (client, fixture, app):
            service = app.state.service
            original = service.login
            async def cross_deadline(body):
                result = await original(body)
                now[0] = 51.0
                return result
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(service, 'login', cross_deadline):
                response = await client.post(BASE+'/dev/session', json={
                    'username':'synthetic-a','password':'synthetic-only'})
            self.assertEqual(response.status_code, 504)
            self.assertFalse(service.sessions)
            await asyncio.gather(*list(service.background))
            self.assertFalse(fixture.active_tokens)


class TimeoutBookkeeping(unittest.IsolatedAsyncioTestCase):
    def assert_safe_timeout(self, response):
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()['status'], 'TIMEOUT')
        for field in ('thread_id', 'revision', 'presentation', 'choices', 'decision'):
            self.assertNotIn(field, response.json())
        self.assertEqual(response.headers['cache-control'], 'no-store')

    async def test_timeout_before_admission_does_not_consume_revision_id_or_decision(self):
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            proposal = (await turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'})).json()
            state = next(iter(app.state.service.sessions.values())).threads[tid]
            before = state.decision
            client_id = '00000000-0000-4000-8000-000000000011'
            async def cross_deadline(request):
                if request.url.path == '/dev-auth/me':
                    now[0] = 51.0
            fixture.before_response = cross_deadline
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]):
                response = await turn(client, tid, 1, {'kind':'confirm',
                    'decision_id':proposal['decision']['id'], 'accept':True}, client_id=client_id)
            fixture.before_response = None
            self.assert_safe_timeout(response)
            self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).json()['revision'], 1)
            self.assertIs(state.decision, before)
            self.assertNotIn(client_id, state.ids)
            self.assertEqual(fixture.reads, 0)
            self.assertFalse(state.busy)

    async def test_timeout_admitted_offer_change_clears_old_scope_and_is_terminal(self):
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            await turn(client, tid, input={'kind':'typed','intent':{'operation':'assessments',
                'target':'self','selection':'section:1','subdivision_ref':'subdivision:1'}})
            state = next(iter(app.state.service.sessions.values())).threads[tid]
            self.assertEqual(state.state.selection.resolved_ref, 'section:1')
            original = TurnResponse.model_dump_json
            def cross_deadline(value, *args, **kwargs):
                result = original(value, *args, **kwargs)
                now[0] = 51.0
                return result
            client_id = '00000000-0000-4000-8000-000000000012'
            request = {'kind':'typed','intent':{'operation':'assessments',
                'target':'self','selection':'section:2'}}
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(TurnResponse, 'model_dump_json', cross_deadline):
                response = await turn(client, tid, 1, request, client_id=client_id)
            self.assert_safe_timeout(response)
            revision = (await client.get(f'{BASE}/threads/{tid}')).json()['revision']
            self.assertEqual(revision, 2)
            self.assertEqual(state.ids[client_id].status, 'TIMEOUT')
            self.assertIsNone(state.state.selection)
            self.assertIsNone(state.decision)
            reads = fixture.reads
            replay = await turn(client, tid, revision, request, client_id=client_id)
            self.assertEqual(replay.json()['status'], 'DUPLICATE_TURN')
            self.assertEqual(state.revision, revision)
            self.assertEqual(fixture.reads, reads)
            followup = await turn(client, tid, revision, {'kind':'typed','intent':{
                'operation':'minimum','target':'self'}})
            self.assertEqual(followup.json()['status'], 'CLARIFICATION_REQUIRED')
            self.assertIsNone(followup.json()['presentation'])
            self.assertEqual(fixture.reads, reads)

    async def test_timeout_admitted_confirmation_stays_consumed_without_replay(self):
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client, 'ambiguous')
            tid = await thread(client)
            await turn(client, tid, input={'kind':'typed','intent':{'operation':'assessments',
                'target':'self','selection':'section:1','subdivision_ref':'subdivision:1'}})
            proposal = (await turn(client, tid, 1, {'kind':'text','text':'Minhas notas em Física'})).json()
            state = next(iter(app.state.service.sessions.values())).threads[tid]
            client_id = '00000000-0000-4000-8000-000000000013'
            request = {'kind':'confirm','decision_id':proposal['decision']['id'],'accept':True}
            original = TurnResponse.model_dump_json
            def cross_deadline(value, *args, **kwargs):
                result = original(value, *args, **kwargs)
                now[0] = 51.0
                return result
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(TurnResponse, 'model_dump_json', cross_deadline):
                response = await turn(client, tid, 2, request, client_id=client_id)
            self.assert_safe_timeout(response)
            revision = (await client.get(f'{BASE}/threads/{tid}')).json()['revision']
            self.assertEqual(revision, 3)
            self.assertEqual(state.ids[client_id].status, 'TIMEOUT')
            self.assertIsNone(state.state.selection)
            self.assertIsNone(state.decision)
            reads = fixture.reads
            replay = await turn(client, tid, revision, request, client_id=client_id)
            self.assertEqual(replay.json()['status'], 'DUPLICATE_TURN')
            consumed = await turn(client, tid, revision, request)
            self.assertEqual(consumed.json()['status'], 'STALE_DECISION')
            self.assertEqual(state.revision, revision)
            self.assertEqual(fixture.reads, reads)

    async def test_timeout_after_commit_before_response_start_does_not_finalize_twice(self):
        from fastapi.responses import Response
        now = [0.0]
        async with running_server() as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            state = next(iter(app.state.service.sessions.values())).threads[tid]
            client_id = '00000000-0000-4000-8000-000000000014'
            request = {'kind':'typed','intent':{'operation':'assessments',
                'target':'self','selection':'section:10'}}
            original = Response.__call__
            async def cross_deadline(value, scope, receive, send):
                self.assertEqual(state.revision, 1)
                self.assertEqual(state.ids[client_id].status, 'SUCCESS')
                now[0] = 51.0
                return await original(value, scope, receive, send)
            with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                 patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                 patch.object(Response, '__call__', cross_deadline):
                response = await turn(client, tid, input=request, client_id=client_id)
            self.assert_safe_timeout(response)
            revision = (await client.get(f'{BASE}/threads/{tid}')).json()['revision']
            self.assertEqual(revision, 1)
            self.assertEqual(state.ids[client_id].status, 'SUCCESS')
            self.assertEqual(state.state.selection.resolved_ref, 'section:10')
            reads = fixture.reads
            replay = await turn(client, tid, revision, request, client_id=client_id)
            self.assertEqual(replay.json()['status'], 'DUPLICATE_TURN')
            self.assertEqual(state.revision, revision)
            self.assertEqual(fixture.reads, reads)

    async def test_timeout_does_not_recreate_revoked_or_expired_thread(self):
        from student_agent.web_service import Limits
        for invalidation in ('logout', 'thread_expiry', 'session_expiry'):
            with self.subTest(invalidation=invalidation):
                now, registry_clock = [0.0], [0.0]
                async with running_server(clock=lambda:registry_clock[0],
                        limits=Limits(session_ttl=100, thread_ttl=50)) as (client, fixture, app):
                    await login(client)
                    tid = await thread(client)
                    service = app.state.service
                    session = next(iter(service.sessions.values()))
                    state = session.threads[tid]
                    original = TurnResponse.model_dump_json
                    def cross_deadline(value, *args, **kwargs):
                        result = original(value, *args, **kwargs)
                        if invalidation == 'logout':
                            service.retire(session)  # exact local revocation transition
                        else:
                            registry_clock[0] = 51 if invalidation == 'thread_expiry' else 101
                        now[0] = 51.0
                        return result
                    with patch('student_agent.web.monotonic', side_effect=lambda:now[0]), \
                         patch('student_agent.web_service.monotonic', side_effect=lambda:now[0]), \
                         patch.object(TurnResponse, 'model_dump_json', cross_deadline):
                        response = await turn(client, tid, input={'kind':'text','text':'Minhas notas em Física'})
                    self.assert_safe_timeout(response)
                    lookup = await client.get(f'{BASE}/threads/{tid}')
                    self.assertEqual(lookup.status_code, 404 if invalidation == 'thread_expiry' else 401)
                    self.assertNotIn(tid, session.threads)
                    self.assertEqual(state.revision, 0)
                    self.assertFalse(state.busy)
                    self.assertEqual(fixture.reads, 0)
