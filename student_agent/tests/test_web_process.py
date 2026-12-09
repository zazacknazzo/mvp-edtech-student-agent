"""A separate Uvicorn OS process, real TCP socket, deterministic readiness/stop."""
import asyncio
import multiprocessing
import socket
import unittest

import httpx

from student_agent.tests.test_web_http import BASE, login, thread, turn


def serve_child(pipe, sock):
    import io
    import logging
    import uvicorn
    from student_agent.web import create_app
    from student_agent.web_synthetic import make_synthetic_auth
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    auth = make_synthetic_auth()
    host, port = sock.getsockname()
    app = create_app(auth=auth, origin=f'http://{host}:{port}', development=True)
    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            listeners = [s.getsockname() for server in self.servers for s in server.sockets]
            pipe.send({'ready':True, 'listeners':listeners})
    server = Server(uvicorn.Config(app, host=host, port=port, workers=1,
        log_config=None, access_log=False, proxy_headers=False))
    async def run():
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            command = await asyncio.to_thread(pipe.recv)
            assert command == 'stop'
        finally:
            server.should_exit = True
            await task
    try:
        asyncio.run(run())
        pipe.send({'stopped':True, 'active_tokens':len(auth.fixture.active_tokens),
            'reads':auth.fixture.reads, 'logs':output.getvalue()})
    finally:
        root.removeHandler(handler)
        sock.close()
        pipe.close()


class ProcessSocketTests(unittest.TestCase):
    def test_separate_process_socket_teardown_and_no_sensitive_logging(self):
        context = multiprocessing.get_context('spawn')
        parent, child = context.Pipe()
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        process = context.Process(target=serve_child, args=(child, sock))
        process.start()
        sock.close()
        child.close()
        try:
            self.assertTrue(parent.poll(10), 'server did not become ready')
            ready = parent.recv()
            self.assertEqual(ready['listeners'], [('127.0.0.1', port)])
            async def consume():
                async with httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', trust_env=False,
                    headers={'Origin':f'http://127.0.0.1:{port}', 'X-Student-Agent-Request':'1'}) as client:
                    await login(client)
                    tid = await thread(client)
                    result = await turn(client, tid)
                    self.assertEqual(result.status_code, 200)
                    self.assertEqual(result.json()['telemetry']['model_calls'], 0)
                    cookie = client.cookies.get('student_agent_session')
                    await client.delete(BASE+'/session')
                    return cookie
            cookie = asyncio.run(consume())
            parent.send('stop')
            self.assertTrue(parent.poll(10), 'server did not stop')
            stopped = parent.recv()
            process.join(10)
            self.assertEqual(process.exitcode, 0)
            self.assertTrue(stopped['stopped'])
            self.assertEqual(stopped['active_tokens'], 0)
            self.assertEqual(stopped['reads'], 1)
            for secret in (cookie, 'synthetic-only', 'access_token', 'Bearer ', 'Authorization', 'VS-MAT', 'Aluno sintético'):
                self.assertNotIn(secret, stopped['logs'])
            with socket.socket() as probe:
                self.assertNotEqual(probe.connect_ex(('127.0.0.1', port)), 0)
        finally:
            if process.is_alive():
                parent.send('stop')
                process.join(5)
            if process.is_alive():
                process.terminate()
                process.join(5)
            parent.close()

    def test_guarded_launcher_rejects_non_loopback_and_requires_development(self):
        import subprocess
        import sys
        for args in (['--development','--host','0.0.0.0'], [],
                ['--development','--origin','http://example.com'],
                ['--development','--origin','https://127.0.0.1:5173']):
            result = subprocess.run([sys.executable, '-m', 'scripts.serve_web', *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
