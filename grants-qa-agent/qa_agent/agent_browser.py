"""A private long-lived Chrome worker for every module in one agent window."""
import json
import queue
import threading
import uuid

from .report_browser import ReportBrowserSession


class AgentBrowserSession(ReportBrowserSession):
    worker_class = 'tests.AgentSessionTest'
    agent_worker = True

    def __init__(self, runner, browser_id):
        super().__init__(runner, browser_id)
        self._interactive = None

    def _handle_line(self, line):
        marker = line.find('QA_RECOVERY_EVENT ')
        active = self._interactive
        if marker >= 0:
            if active:
                try:
                    active['events'].put(json.loads(line[marker + len('QA_RECOVERY_EVENT '):]))
                except ValueError:
                    pass
            return True
        marker = line.find('QA_REPORT_SESSION:')
        if marker >= 0 and active:
            try:
                event = json.loads(line[marker + len('QA_REPORT_SESSION:'):])
            except ValueError:
                return True
            if event.get('type') == 'result' and event.get('id') == active['id']:
                # Release the worker before completion callbacks update account credentials.
                self._interactive = None
                if not self.closed:
                    self._timer = threading.Timer(1800, self.close)
                    self._timer.daemon = True
                    self._timer.start()
                active['events'].put({'worker_finished': True, 'error': event.get('error')})
                return True
        return False

    def execute(self, *args, **kwargs):
        result = super().execute(*args, **kwargs)
        if result.get('stage') in {'browser', 'timeout', 'account'} and not self._interactive:
            result['detail'] = 'Your browser session has stopped. Use Check sign-in in the Sign-in module to open it again.'
        return result

    def begin_interactive(self, email, operation):
        with self._lock:
            if self.closed or self.process is None or self.process.poll() is not None:
                raise ValueError('Sign in again to open your browser before starting a password action.')
            if self._interactive:
                raise ValueError('Finish or cancel the current password action first.')
            if self._timer:
                self._timer.cancel()
            active = {'id': uuid.uuid4().hex, 'events': queue.Queue()}
            folder = self.runner.storage / 'password-actions' / active['id']
            folder.mkdir(parents=True, mode=0o700)
            for name in ('proof', 'screenshots'):
                (folder / name).mkdir(mode=0o700)
            settings = self.runner.environment()
            command = {
                'id': active['id'], 'class': 'tests.AgentPasswordChangeTest' if operation == 'change' else 'tests.AgentRecoveryTest',
                'method': 'changePassword' if operation == 'change' else 'recoverPassword', 'mode': 'action', 'fields': {},
                'properties': {'qa.proof.dir': str(folder / 'proof'), 'qa.screenshot.dir': str(folder / 'screenshots'),
                               'qa.steps.file': str(folder / 'steps.txt')},
                'action_env': {'QA_RECOVERY_EMAIL': email},
                'credentials': {key: settings.get(key, '') for key in ('GRANTS_EMAIL', 'GRANTS_PASSWORD')},
            }
            self._interactive = active
            try:
                self.send_private(command)
                if operation == 'change':
                    self.send_private({'email': email, 'password': settings.get('GRANTS_PASSWORD', '')})
            except (OSError, ValueError):
                self._interactive = None
                raise
            return active

    def send_private(self, payload):
        self.process.stdin.write(json.dumps(payload) + '\n')
        self.process.stdin.flush()

    def accept_password_change(self):
        # Only called after Grants confirms success and selected credentials were updated.
        self._fingerprint = self._credential_key(self.runner.environment())

    def close(self):
        if getattr(self, '_interactive', None) and self.process is not None and self.process.poll() is None:
            try:
                self.send_private({'action': 'cancel'})
            except (OSError, ValueError):
                pass
        super().close()
