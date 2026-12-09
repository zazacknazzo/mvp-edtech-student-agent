import unittest


class DevAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_controlled_accounts_are_bound_to_one_verified_student_grant(self):
        from student_agent.web_auth import AuthFailure
        from student_agent.web_synthetic import synthetic_auth
        async with synthetic_auth() as auth:
            for alias in ('a', 'b', 'ambiguous'):
                session = await auth.login('synthetic-' + alias, 'synthetic-only')
                await session.gateway.verify(session.context)
                self.assertTrue(session.context.owner)
                self.assertNotIn(session.token, repr(session))
                self.assertEqual(session.context.academic_term_ref, 'term:1' if alias == 'ambiguous' else 'term:10')
                await auth.logout(session)
                with self.assertRaises(Exception):
                    await session.gateway.verify(session.context)
            auth.fixture.multiple_grants = True
            with self.assertRaises(AuthFailure) as raised:
                await auth.login('synthetic-a', 'synthetic-only')
            self.assertEqual(raised.exception.status, 'SESSION_CONTEXT_REQUIRED')
            self.assertEqual(auth.fixture.active_tokens, set())

    async def test_zero_paginated_or_mismatched_context_revokes_new_session(self):
        from student_agent.web_auth import AuthFailure
        from student_agent.web_synthetic import synthetic_auth
        for fault, status in (('no_grants','SESSION_CONTEXT_REQUIRED'),
                ('paginated_contexts','SESSION_CONTEXT_REQUIRED'), ('wrong_identity','ACCESS_DENIED')):
            with self.subTest(fault=fault):
                async with synthetic_auth() as auth:
                    setattr(auth.fixture, fault, True)
                    with self.assertRaises(AuthFailure) as raised:
                        await auth.login('synthetic-a', 'synthetic-only')
                    self.assertEqual(raised.exception.status, status)
                    self.assertEqual(auth.fixture.active_tokens, set())

    def test_factory_and_auth_require_explicit_controlled_development_loopback(self):
        import httpx
        from student_agent.web import create_app
        from student_agent.web_auth import DevAuth
        from student_agent.web_synthetic import ACCOUNTS
        with self.assertRaises(ValueError):
            create_app()
        for url in ('https://real.example', 'http://localhost:1234', 'http://192.0.2.1', 'http://127.0.0.1?token=secret'):
            with self.assertRaises(ValueError):
                DevAuth(development=True, base_url=url, accounts=ACCOUNTS, transport=httpx.MockTransport(lambda r:None))
