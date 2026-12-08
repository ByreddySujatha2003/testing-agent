import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.recovery import RecoveryRun, begin_recovery, handle_recovery, is_recovery_request, snapshot
from qa_agent.runner import Runner


class RecoveryTests(unittest.TestCase):
    def job(self, phase):
        job = RecoveryRun.__new__(RecoveryRun)
        job.lock = threading.RLock()
        job.phase = phase
        job.message = 'Enter code'
        job.email = 'owner@example.com'
        job.can_request = phase == 'otp'
        job.otp_sent = phase == 'otp'
        job.new_password = None
        job.update_config = False
        job.applied = False
        job.process = MagicMock()
        job.process.stdin = io.StringIO()
        return job

    def test_otp_is_sent_only_to_waiting_browser_and_not_exposed_in_state(self):
        job = self.job('otp')
        job.send({'action': 'otp', 'otp': '123456'})
        self.assertEqual(json.loads(job.process.stdin.getvalue()), {'action': 'otp', 'otp': '123456', 'verification_id': 1})
        self.assertNotIn('123456', json.dumps(job.snapshot()))
        with self.assertRaisesRegex(ValueError, 'Wait'):
            job.send({'action': 'otp', 'otp': '654321'})

    def test_invalid_otp_and_malformed_password_payloads_never_reach_browser(self):
        job = self.job('otp')
        for code in ('123', 'abcdef', '', None):
            with self.subTest(code=code), self.assertRaises(ValueError):
                job.send({'action': 'otp', 'otp': code})
        job.phase = 'password'
        for password, confirm in ((None, 'text'), ('text', None), ('x' * 1025, 'text'), ('bad\nvalue', 'text')):
            with self.subTest(password=password), self.assertRaises(ValueError):
                job.send({'action': 'reset', 'password': password, 'confirm': confirm})
        self.assertEqual(job.process.stdin.getvalue(), '')

    def test_password_validation_inputs_reach_application_unchanged(self):
        cases = (('short', 'short'), ('Password123', 'Different123'), ('alllower123', 'alllower123'),
                 ('ALLUPPER123', 'ALLUPPER123'), ('NoNumbersHere', 'NoNumbersHere'),
                 ('CurrentPassword123', 'CurrentPassword123'), ('', ''))
        for password, confirm in cases:
            with self.subTest(password=password, confirm=confirm):
                job = self.job('password')
                job.send({'action': 'reset', 'password': password, 'confirm': confirm})
                self.assertEqual(json.loads(job.process.stdin.getvalue()),
                                 {'action': 'reset', 'password': password, 'confirm': confirm})
                self.assertEqual(job.phase, 'working')
                if password:
                    self.assertNotIn(password, json.dumps(job.snapshot()))

    def test_application_validation_text_is_preserved_and_rejected_password_is_discarded(self):
        messages = ['New password must be different from current password.', 'Passwords do not match.']
        job = self.job('working')
        job.new_password = 'PrivateRejectedPassword123'
        states = []

        def events():
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'password', 'message': '\n'.join(messages),
                                                    'validation_messages': messages}) + '\n'
            states.append(job.snapshot())
            self.assertIsNone(job.new_password)
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'done', 'message': 'Done'}) + '\n'

        job.process.stdout = events()
        job._read()
        self.assertEqual(states[0]['message'], '\n'.join(messages))
        self.assertEqual(states[0]['validation_messages'], messages)
        self.assertNotIn('PrivateRejectedPassword123', json.dumps(states))

    def test_password_is_private_and_client_flags_do_not_control_persistence(self):
        job = self.job('password')
        job.send({'action': 'reset', 'password': 'SamplePassword123!', 'confirm': 'SamplePassword123!', 'update_config': True})
        self.assertNotIn('SamplePassword123!', json.dumps(job.snapshot()))
        self.assertNotIn('update_config', json.loads(job.process.stdin.getvalue()))

    def test_success_updates_only_the_selected_configured_account(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'runner.env'
            path.write_text('GRANTS_EMAIL=owner@example.com\nGRANTS_PASSWORD=OldPassword123\n')
            path.chmod(0o600)
            session = MagicMock()
            session.runner = Runner(Catalog(), {'QA_RUNNER_ENV_FILE': str(path)}, Path(folder) / 'runs')
            session.default_runner = session.runner
            session.account_type = 'configured'
            session.personal_auth = None
            session.recovery_request_only = False
            job = self.job('done')
            job.new_password = 'UpdatedPassword123!'
            session.recovery = job
            state = snapshot(session)
            self.assertIn('GRANTS_PASSWORD=UpdatedPassword123!', path.read_text())
            self.assertNotIn('UpdatedPassword123!', json.dumps(state))
            self.assertIsNone(job.new_password)
            self.assertTrue(job.applied)
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_existing_forgot_page_is_launched_with_interactive_input(self):
        with tempfile.TemporaryDirectory() as folder:
            runner = Runner(Catalog(), {'GRANTS_PASSWORD': 'NeverPassThis', 'OPENAI_API_KEY': 'NeverPassKey'}, Path(folder))
            process = MagicMock()
            with patch('qa_agent.recovery.stage_checkout'), patch('qa_agent.recovery.threading.Thread'), \
                    patch('qa_agent.recovery.subprocess.Popen', return_value=process) as launch:
                job = RecoveryRun(runner, 'owner@example.com')
            command = launch.call_args.args[0]
            env = launch.call_args.kwargs['env']
            self.assertIn('-DforkCount=0', command)
            self.assertIn('-Dqa.workflow.visible=false', command)
            self.assertNotIn('-Dqa.workflow.visible=true', command)
            self.assertIn('tests.AgentRecoveryTest#recoverPassword', ' '.join(command))
            self.assertNotIn('GRANTS_PASSWORD', env)
            self.assertNotIn('OPENAI_API_KEY', env)
            self.assertEqual(env['QA_RECOVERY_EMAIL'], 'owner@example.com')
            job.directory.cleanup()

    def session(self, phase):
        session = MagicMock()
        session.runner.environment.return_value = {'GRANTS_EMAIL': 'owner@example.com'}
        session.personal_auth = None
        session.recovery = self.job(phase)
        session.recovery_request_only = False
        return session

    def test_repeated_requests_keep_browser_and_do_not_send_more_codes(self):
        for phase in ('opening', 'working', 'cooldown', 'otp', 'password'):
            with self.subTest(phase=phase):
                session = self.session(phase)
                original = session.recovery
                original.can_request = False
                with patch('qa_agent.recovery.RecoveryRun') as launch:
                    state = handle_recovery(session, {'action': 'start'})
                    begin_recovery(session)
                    launch.assert_not_called()
                self.assertIs(session.recovery, original)
                self.assertEqual(state['phase'], phase)
                if phase != 'password':
                    self.assertIn('Wait before', state['message'])
                self.assertEqual(original.process.stdin.getvalue(), '')

    def test_verify_is_rejected_until_an_otp_request_succeeds(self):
        job = self.job('otp')
        job.otp_sent = False
        with self.assertRaisesRegex(ValueError, 'Request an OTP'):
            job.send({'action':'otp','otp':'123456'})
        self.assertEqual(job.process.stdin.getvalue(), '')

    def test_resend_during_cooldown_is_not_forwarded(self):
        job = self.job('otp')
        job.can_request = False
        for _ in range(4):
            job.send({'action': 'resend'})
        self.assertEqual(job.process.stdin.getvalue(), '')
        self.assertEqual(job.phase, 'otp')
        self.assertIn('Wait before', job.snapshot()['message'])
        job.can_request = True
        job.send({'action': 'resend'})
        self.assertEqual(json.loads(job.process.stdin.getvalue()), {'action': 'resend'})
        job.send({'action': 'resend'})
        self.assertEqual(job.process.stdin.getvalue().count('resend'), 1)

    def test_opening_action_shows_request_only_even_with_a_previous_challenge(self):
        session = self.session('otp')
        session.recovery.can_request = False
        state = begin_recovery(session)['recovery']
        self.assertEqual(state['phase'], 'cooldown')
        self.assertFalse(state['otp_sent'])
        session.recovery.can_request = True
        state = snapshot(session)
        self.assertEqual(state['phase'], 'email')
        handle_recovery(session, {'action':'start'})
        self.assertFalse(session.recovery_request_only)
        self.assertEqual(json.loads(session.recovery.process.stdin.getvalue()), {'action':'resend'})

    def test_ready_after_cooldown_reuses_browser_for_request(self):
        session = self.session('ready')
        with patch('qa_agent.recovery.RecoveryRun') as launch:
            handle_recovery(session, {'action': 'start'})
            launch.assert_not_called()
        self.assertEqual(json.loads(session.recovery.process.stdin.getvalue()), {'action': 'request'})

    def test_recipient_is_always_bound_to_selected_account(self):
        session = self.session('otp')
        with self.assertRaisesRegex(ValueError, 'selected'):
            handle_recovery(session, {'action': 'start', 'email': 'other@example.com'})
        self.assertIn('Enter OTP sent to "owner@example.com"', snapshot(session)['message'])
        session.runner.environment.return_value = {'GRANTS_EMAIL': 'changed@example.com'}
        session.recovery.close = MagicMock()
        with self.assertRaisesRegex(ValueError, 'changed'):
            snapshot(session)
        self.assertIsNone(session.recovery)

    def test_cooldown_events_and_button_enable_are_returned_without_secrets(self):
        job = self.job('opening')
        job.process.stdout = io.StringIO('QA_RECOVERY_EVENT {"phase":"cooldown","message":"Wait before requesting another OTP.","can_request":false}\n'
                                        'QA_RECOVERY_EVENT {"phase":"ready","message":"You can request another OTP now.","can_request":true}\n'
                                        'QA_RECOVERY_EVENT {"phase":"done","message":"Done","can_request":false}\n')
        job._read()
        self.assertEqual(job.phase, 'done')
        self.assertFalse(job.can_request)

    def test_prompt_routes_without_a_model(self):
        self.assertTrue(is_recovery_request('Forgot password'))
        self.assertTrue(is_recovery_request('/run recovery.reset.full'))
        self.assertFalse(is_recovery_request('Sign in with both fields blank'))


if __name__ == '__main__':
    unittest.main()
