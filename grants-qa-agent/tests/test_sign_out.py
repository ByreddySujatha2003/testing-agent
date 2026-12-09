from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa_agent.catalog import Catalog, NO_SIGNED_IN_USER, SIGN_OUT_ID
from qa_agent.chat import is_sign_out_request
from qa_agent.runner import Runner
from qa_agent.web import Handler, WebApp


class SignOutTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {'GRANTS_URL': 'https://qa.example.test', 'GRANTS_EMAIL': 'qa@example.test',
                    'GRANTS_PASSWORD': 'synthetic-password'}
        self.app = WebApp(Catalog(), Runner(Catalog(), self.env, self.root))
        self.session, _ = self.app.browser_session(None)
        self.addCleanup(self.session.sign_out)
        self.handler = object.__new__(Handler)

    def request(self, path, payload):
        self.handler.path = path
        return self.handler._handle_turn(self.session, payload)

    def test_agent_signout_without_a_login_returns_message_without_running_or_mutating(self):
        with patch.object(Runner, '_execute') as execute, patch.object(self.session, 'sign_out') as signout:
            self.assertEqual(self.request('/api/session', {'mode': 'signout'}), NO_SIGNED_IN_USER)
        execute.assert_not_called()
        signout.assert_not_called()
        self.assertFalse(self.app.state(self.session)['agent_logged_in'])

    def test_grants_signout_chat_without_login_does_not_run_or_prompt_for_signin(self):
        with patch.object(Runner, '_execute') as execute, patch.object(self.session.chat, 'turn') as chat:
            for message in ('Sign out', 'logout', 'Please sign me out.', 'Can you log out?',
                            'Sign out of Grants', 'Sign out of agent', 'Test logout', '/run ' + SIGN_OUT_ID):
                with self.subTest(message=message):
                    self.assertEqual(self.request('/api/chat', {'message': message}), NO_SIGNED_IN_USER)
        execute.assert_not_called()
        chat.assert_not_called()

    def test_grants_logout_does_not_allow_a_second_logout_but_agent_logout_still_works(self):
        self.session.use_default()
        # An agent identity can remain selected after Grants itself has signed out.
        self.session.application_status = 'signed_out'
        with patch.object(Runner, '_execute') as execute:
            self.assertEqual(self.request('/api/chat', {'message': '/run ' + SIGN_OUT_ID}), NO_SIGNED_IN_USER)
        execute.assert_not_called()
        self.assertEqual(self.session.application_status, 'signed_out')
        self.assertEqual(self.session.account_type, 'configured')
        with patch.object(Runner, '_execute') as execute:
            self.assertIn('top-right corner', self.request('/api/chat', {'message': 'Sign out of agent'}))
        execute.assert_not_called()
        self.assertEqual(self.session.account_type, 'configured')
        self.assertIn('Signed out of the agent', self.request('/api/session', {'mode': 'signout'}))
        self.assertEqual(self.request('/api/session', {'mode': 'signout'}), NO_SIGNED_IN_USER)

    def test_grants_signout_blocks_other_modules_until_signin_succeeds(self):
        self.session.use_default()
        self.session.application_status = 'signed_out'
        with patch.object(Runner, '_execute') as execute, patch.object(self.handler, '_client_request') as clients:
            for path, payload in (('/api/chat', {'message': 'Create a client'}),
                                  ('/api/chat', {'message': '/run profile.phone.update'}),
                                  ('/api/project-create', {'action': 'save'}),
                                  ('/api/report-action', {'action': 'start'})):
                with self.subTest(path=path, payload=payload):
                    self.assertIn('Sign-in module', self.request(path, payload))
                    self.assertEqual(self.session.application_status, 'signed_out')
            execute.assert_not_called()
            clients.assert_not_called()
        with patch.object(Runner, '_execute', return_value={
                'outcome': 'passed', 'stage': 'complete', 'detail': 'Signed in.'}) as execute:
            self.request('/api/chat', {'message': '/run auth.login.valid'})
        self.assertEqual(execute.call_args.args[0]['id'], 'auth.login.valid')
        self.assertEqual(self.session.application_status, 'signed_in')
        self.assertEqual(self.session.account_type, 'configured')
        with patch.object(self.handler, '_client_request', return_value={'reply': 'Client form ready'}) as clients:
            self.assertEqual(self.request('/api/chat', {'message': 'Create a client'}), {'reply': 'Client form ready'})
        clients.assert_called_once()

    def test_runner_blocks_logout_with_credentials_but_without_authenticated_state(self):
        runner = self.session.runner
        with patch('qa_agent.runner.stage_checkout') as stage, patch('qa_agent.runner.subprocess.Popen') as launch:
            value = runner.get_run_result(runner.run_suite(SIGN_OUT_ID))
        self.assertEqual(value['stage'], 'authentication')
        self.assertEqual(value['detail'], NO_SIGNED_IN_USER)
        stage.assert_not_called()
        launch.assert_not_called()

    def test_signout_recognition_does_not_match_negated_or_unrelated_requests(self):
        for message in ('Do not sign out', 'Why did sign out fail?', 'Create a client', None):
            with self.subTest(message=message):
                self.assertFalse(is_sign_out_request(message))
