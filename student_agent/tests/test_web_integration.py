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
            self.assertEqual(state.revision, 0)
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
