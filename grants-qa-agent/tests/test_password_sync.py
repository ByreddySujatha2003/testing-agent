import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.credentials import apply_password_change
from qa_agent.recovery import RecoveryRun, complete_password_change, snapshot
from qa_agent.runner import Runner
from qa_agent.web import Handler, WebApp


class PasswordSyncTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.settings = self.root / 'runner.env'
        self.settings.write_text('# Local QA account\nGRANTS_URL=https://qa.example.test\n'
                                 'GRANTS_EMAIL=qa@example.test\nGRANTS_PASSWORD=OldPassword123!\n'
                                 'GRANTS_TEST_CLIENT=Dedicated Client\n')
        self.settings.chmod(0o600)
        self.catalog = Catalog()
        self.app = WebApp(self.catalog, Runner(self.catalog, {'QA_RUNNER_ENV_FILE': str(self.settings)}, self.root / 'runs'))

    def session(self, account_type='configured', email='qa@example.test'):
        session, _ = self.app.browser_session(None)
        if account_type == 'configured':
            session.use_default()
        else:
            session.use_personal(email, 'OldPassword123!')
        return session

    def job(self, session, operation='recovery', phase='done'):
        job = RecoveryRun.__new__(RecoveryRun)
        job.lock = threading.RLock()
        job.operation = operation
        job.phase = phase
        job.message = 'Application password update succeeded.'
        job.email = session.runner.environment()['GRANTS_EMAIL']
        job.origin = session.runner._origin()
        job.can_request = False
        job.otp_sent = False
        job.validation_messages = []
        job.new_password = 'ReplacementPassword456!'
        job.applied = False
        job.process = MagicMock()
        job.process.poll.return_value = 0
        session.recovery = job
        return job

    def test_both_successful_actions_automatically_update_only_configured_password(self):
        for operation in ('recovery', 'change'):
            with self.subTest(operation=operation):
                session = self.session()
                another = self.session()
                job = self.job(session, operation)
                job.update_config = False  # Old clients cannot opt out of the configured-account policy.
                state = snapshot(session)
                self.assertTrue(state['credentials_saved'])
                self.assertEqual(session.runner.environment()['GRANTS_PASSWORD'], 'ReplacementPassword456!')
                self.assertEqual(another.runner.environment()['GRANTS_PASSWORD'], 'ReplacementPassword456!')
                fresh = Runner(self.catalog, {'QA_RUNNER_ENV_FILE': str(self.settings)})
                self.assertEqual(fresh.environment()['GRANTS_PASSWORD'], 'ReplacementPassword456!')
                self.assertIn('# Local QA account', self.settings.read_text())
                self.assertIn('GRANTS_TEST_CLIENT=Dedicated Client', self.settings.read_text())
                self.assertEqual(self.settings.read_text().count('GRANTS_PASSWORD='), 1)
                self.assertEqual(self.settings.stat().st_mode & 0o777, 0o600)
                self.assertNotIn('ReplacementPassword456!', json.dumps(state))
                self.assertIsNone(job.new_password)
                self.assertNotIn('ReplacementPassword456!', self.app.model.env.values())

    def test_personal_password_is_never_persisted_even_for_the_configured_email(self):
        original = self.settings.read_bytes()
        for operation in ('recovery', 'change'):
            for email in ('qa@example.test', 'personal@example.test'):
                with self.subTest(operation=operation, email=email):
                    session = self.session('personal', email)
                    job = self.job(session, operation)
                    job.update_config = True  # Forging a client flag cannot save a personal password.
                    state = snapshot(session)
                    self.assertFalse(state['credentials_saved'])
                    self.assertEqual(self.settings.read_bytes(), original)
                    self.assertEqual(session.runner.environment()['GRANTS_PASSWORD'], 'ReplacementPassword456!')
                    self.assertEqual(self.app.runner.environment()['GRANTS_PASSWORD'], 'OldPassword123!')
                    for file in self.root.rglob('*'):
                        if file.is_file():
                            self.assertNotIn(b'ReplacementPassword456!', file.read_bytes())
                    self.assertNotIn('ReplacementPassword456!', json.dumps(state))
                    self.assertIsNone(job.new_password)
                    session.sign_out()

    def test_unsuccessful_actions_do_not_change_stored_credentials(self):
        original = self.settings.read_bytes()
        for phase in ('password', 'working', 'error', 'canceled'):
            session = self.session()
            job = self.job(session, phase=phase)
            state = snapshot(session)
            self.assertEqual(self.settings.read_bytes(), original)
            self.assertFalse(job.applied)
            self.assertFalse(state['credentials_saved'])

    def test_background_completion_persists_without_a_browser_poll_and_runs_once(self):
        session = self.session()
        job = self.job(session, phase='working')
        job.on_done = lambda completed: complete_password_change(session, completed)
        job.process.stdout = io.StringIO('QA_RECOVERY_EVENT {"phase":"done","message":"Application success"}\n')
        with patch('qa_agent.recovery.apply_password_change', wraps=apply_password_change) as apply:
            job._read()
            self.assertIn('GRANTS_PASSWORD=ReplacementPassword456!', self.settings.read_text())
            snapshot(session)
            snapshot(session)
            apply.assert_called_once()

    def test_agent_logout_finishes_an_already_confirmed_configured_password_save(self):
        session = self.session()
        job = self.job(session)
        session.sign_out()
        self.assertIn('GRANTS_PASSWORD=ReplacementPassword456!', self.settings.read_text())
        self.assertEqual(session.account_type, '')
        self.assertIsNone(job.new_password)

    def test_account_or_origin_change_prevents_an_unrelated_settings_write(self):
        original = self.settings.read_bytes()
        session = self.session()
        for email, origin in (('other@example.test', 'https://qa.example.test'),
                              ('qa@example.test', 'https://other.example.test')):
            with self.assertRaises(ValueError):
                apply_password_change(session, email, origin, 'ReplacementPassword456!')
        self.assertEqual(self.settings.read_bytes(), original)

    def test_success_invalidates_the_old_saved_login(self):
        session = self.session()
        auth = session.runner.saved_auth_path()
        auth.parent.mkdir(parents=True)
        auth.write_text('{}')
        auth.with_suffix('.owner').write_text('old login')
        session.configured_auth.verified_key = b'verified'
        self.job(session)
        snapshot(session)
        self.assertFalse(auth.exists())
        self.assertFalse(auth.with_suffix('.owner').exists())
        self.assertIsNone(session.configured_auth.verified_key)

    def test_update_password_uses_private_stdin_and_is_an_interactive_action(self):
        session = self.session()
        # This check covers the legacy CLI transport; web-worker reuse is exercised separately.
        session.runner.browser_session = None
        process = MagicMock()
        process.stdin = io.StringIO()
        with patch('qa_agent.recovery.stage_checkout'), patch('qa_agent.recovery.threading.Thread'), \
                patch('qa_agent.recovery.subprocess.Popen', return_value=process) as launch:
            job = RecoveryRun(session.runner, 'qa@example.test', operation='change')
        self.addCleanup(job.directory.cleanup)
        self.assertIn('-Dtest=tests.AgentPasswordChangeTest#changePassword', launch.call_args.args[0])
        self.assertNotIn('GRANTS_PASSWORD', launch.call_args.kwargs['env'])
        self.assertEqual(json.loads(process.stdin.getvalue()), {'email': 'qa@example.test', 'password': 'OldPassword123!'})
        with self.assertRaisesRegex(ValueError, 'private replacement'):
            session.runner.run_suite('auth.password.change')

    def test_change_password_sidebar_action_opens_private_flow(self):
        session = self.session()
        job = self.job(session, operation='change', phase='password')
        session.recovery = None
        handler = object.__new__(Handler)
        handler.path = '/api/chat'
        with patch('qa_agent.recovery.RecoveryRun', return_value=job) as start:
            result = handler._handle_turn(session, {'message': '/run auth.password.change'})
        self.assertEqual(result['recovery']['operation'], 'change')
        self.assertEqual(start.call_args.kwargs['operation'], 'change')

    def test_change_password_forwards_entered_current_password_privately(self):
        session = self.session()
        job = self.job(session, operation='change', phase='password')
        job.process.stdin = io.StringIO()
        entered = 'EnteredCurrentPassword987!'
        job.send({'action': 'reset', 'current_password': entered,
                  'password': 'NewPassword456!', 'confirm': 'NewPassword456!'})
        command = json.loads(job.process.stdin.getvalue())
        self.assertEqual(command['current_password'], entered)
        self.assertNotIn('OldPassword123!', command.values())
        self.assertNotIn(entered, vars(job).values())
        self.assertNotIn(entered, json.dumps(snapshot(session)))
        self.assertIn('GRANTS_PASSWORD=OldPassword123!', self.settings.read_text())

    def test_missing_current_password_never_falls_back_to_saved_credentials(self):
        job = self.job(self.session(), operation='change', phase='password')
        job.process.stdin = io.StringIO()
        job.send({'action': 'reset', 'password': 'NewPassword456!', 'confirm': 'NewPassword456!'})
        self.assertEqual(json.loads(job.process.stdin.getvalue())['current_password'], '')

    def test_malformed_current_password_is_rejected_before_worker_submission(self):
        for current in (None, 123, ['secret'], 'x' * 1025, 'bad\nvalue', 'bad\rvalue', 'bad\x00value'):
            with self.subTest(current_type=type(current).__name__):
                job = self.job(self.session(), operation='change', phase='password')
                job.new_password = None
                job.process.stdin = io.StringIO()
                with self.assertRaisesRegex(ValueError, 'password fields as text'):
                    job.send({'action': 'reset', 'current_password': current,
                              'password': 'NewPassword456!', 'confirm': 'NewPassword456!'})
                self.assertEqual(job.process.stdin.getvalue(), '')
                self.assertEqual(job.phase, 'password')
                self.assertIsNone(job.new_password)

    def test_rejected_current_password_does_not_replace_configured_password(self):
        session = self.session()
        job = self.job(session, operation='change', phase='password')
        job.process.stdin = io.StringIO()
        original = self.settings.read_bytes()
        job.send({'action': 'reset', 'current_password': 'WrongCurrentPassword123!',
                  'password': 'NewPassword456!', 'confirm': 'NewPassword456!'})

        def events():
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'password',
                'message': 'Current password is incorrect.',
                'validation_messages': ['Current password is incorrect.']}) + '\n'
            state = snapshot(session)
            self.assertEqual(state['validation_messages'], ['Current password is incorrect.'])
            self.assertFalse(state['credentials_saved'])
            self.assertIsNone(job.new_password)
            self.assertEqual(self.settings.read_bytes(), original)

        job.process.stdout = events()
        job._read()

    def test_configured_environment_only_setup_creates_an_owner_only_settings_file(self):
        fallback = self.root / 'new/runner.env'
        app = WebApp(self.catalog, Runner(self.catalog, {'GRANTS_EMAIL': 'qa@example.test',
                      'GRANTS_PASSWORD': 'OldPassword123!'}, self.root / 'environment-runs'))
        session, _ = app.browser_session(None)
        session.use_default()
        with patch('qa_agent.credentials.DEFAULT_SETTINGS_FILE', fallback):
            self.job(session)
            state = snapshot(session)
        self.assertTrue(state['credentials_saved'])
        self.assertEqual(fallback.stat().st_mode & 0o777, 0o600)
        self.assertEqual(app.runner.environment()['GRANTS_PASSWORD'], 'ReplacementPassword456!')
