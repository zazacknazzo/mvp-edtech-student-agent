"""Two real loopback TCP hops; upstream academic transport is still synthetic."""
import asyncio
from contextlib import asynccontextmanager
import socket
import unittest

import httpx
import uvicorn

from scripts.serve_proxy import create_proxy
from student_agent.tests.test_web_http import BASE, login, running_server, thread, turn


@asynccontextmanager
async def running_proxy(**kwargs):
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    async with running_server(origin=origin, **kwargs) as (internal, fixture, agent):
        ready = asyncio.Event()
        class Server(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                ready.set()
        proxy = create_proxy(port=port, upstream_port=internal.base_url.port)
        server = Server(uvicorn.Config(proxy, log_config=None, access_log=False,
            proxy_headers=False, lifespan='on'))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        await asyncio.wait_for(ready.wait(), 5)
        async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=5,
                headers={'Origin':origin, 'X-Student-Agent-Request':'1'}) as client:
            try:
                yield client, fixture, agent
            finally:
                server.should_exit = True
                await asyncio.wait_for(task, 5)
                sock.close()
    with socket.socket() as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0
    assert not fixture.active_tokens


class ProxyConsumerTests(unittest.IsolatedAsyncioTestCase):
    async def test_proxy_authority_cookie_json_statuses_and_session_replacement(self):
        from student_agent.web_service import Limits
        async with running_proxy(limits=Limits(dedup=1)) as (client, fixture, app):
            self.assertEqual((await client.get(BASE+'/session')).status_code, 401)
            self.assertEqual((await client.get(BASE+'/session', headers={'Host':'evil.invalid'})).status_code, 403)
            self.assertEqual((await client.post(BASE+'/threads', json={},
                headers={'Origin':'http://127.0.0.1:1'})).status_code, 403)
            await login(client)
            async with httpx.AsyncClient(base_url=client.base_url, trust_env=False) as stranger:
                self.assertEqual((await stranger.get(BASE+'/session')).status_code, 401)
            tid = await thread(client)
            accepted_id = '00000000-0000-4000-8000-000000000001'
            response = await turn(client, tid, client_id=accepted_id)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertEqual(response.json()['revision'], 1)
            reads = fixture.reads
            duplicate = await turn(client, tid, 1, client_id=accepted_id)
            self.assertEqual(duplicate.status_code, 409)
            limited = await turn(client, tid, 1)
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(fixture.reads, reads)
            general_thread = await thread(client)
            general = await turn(client, general_thread, input={'kind':'text','text':'Explique evaporação'})
            self.assertEqual(general.status_code, 503)
            self.assertEqual(general.json()['telemetry']['model_calls'], 0)
            self.assertNotIn('access-control-allow-origin', general.headers)
            preflight = await client.options(BASE+'/session')
            self.assertEqual(preflight.status_code, 405)
            self.assertNotIn('access-control-allow-origin', preflight.headers)
            # Login replaces local generation; browser must clear prior UI state.
            await login(client, 'b')
            self.assertEqual((await client.get(f'{BASE}/threads/{tid}')).status_code, 404)
            tb = await thread(client)
            data = (await turn(client, tb, input={'kind':'typed','intent':{
                'operation':'assessments','target':'self','selection':'section:10'}})).json()
            self.assertEqual(data['presentation']['payload']['assessments'][0]['results'][0]['score'], '9.50')
            self.assertEqual((await client.delete(BASE+'/session')).status_code, 204)
            self.assertEqual((await client.get(BASE+'/session')).status_code, 401)

    async def test_proxy_concurrency_has_no_hidden_replay(self):
        async with running_proxy() as (client, fixture, app):
            await login(client)
            tid = await thread(client)
            entered, release = asyncio.Event(), asyncio.Event()
            async def pause(request):
                if request.url.path == '/academic/student/journey':
                    entered.set()
                    await release.wait()
            fixture.before_response = pause
            task = asyncio.create_task(turn(client, tid))
            await asyncio.wait_for(entered.wait(), 3)
            try:
                conflict = await client.get(f'{BASE}/threads/{tid}/dashboard')
                self.assertEqual(conflict.status_code, 409)
                self.assertEqual(conflict.json()['status'], 'THREAD_BUSY')
                self.assertEqual(fixture.reads, 0)
            finally:
                release.set()
            response = await task
            self.assertEqual(response.json()['revision'], 1)
            self.assertEqual(fixture.reads, 1)

    def test_proxy_rejects_public_or_same_port_configuration(self):
        for args in ({'port':5173,'upstream_port':5173},
                {'port':5173,'upstream_port':8765,'host':'0.0.0.0'}):
            with self.assertRaises(ValueError):
                create_proxy(**args)
