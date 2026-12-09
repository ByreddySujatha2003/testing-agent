"""Connect the existing Playwright ForgotPage steps to private browser-session prompts."""

import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import threading
import time

from .workspace import JAVA_OVERLAY, stage_checkout
from .credentials import apply_password_change

RECOVERY_ID = 'recovery.reset.full'


class RecoveryRun:
    def __init__(self, runner, email, operation='recovery', on_done=None):
        self.lock = threading.RLock()
        self.phase = 'opening'
        self.message = 'Opening password settings…' if operation == 'change' else 'Requesting your email OTP…'
        self.email = email
        self.operation = operation
        self.on_done = on_done
        self.can_request = False
        self.otp_sent = False
        self.otp_verified = False
        self.verification_serial = 0
        self.pending_verification = None
        self.origin = runner._origin()
        self.started = time.monotonic()
        self.new_password = None
        self.validation_messages = []
        self.applied = False
        self.worker = getattr(runner, 'browser_session', None)
        self.finished = threading.Event()
        self.runner = runner
        if self.worker is not None:
            self.interactive = self.worker.begin_interactive(email, operation)
            self.process = self.worker.process
            self.directory = None
        else:
            self.directory = tempfile.TemporaryDirectory(prefix='grants-recovery-')
            workspace = Path(self.directory.name)
            stage_checkout(runner.repo, workspace)
            # The same ForgotPage methods as the Java resetPasswordEndtoEnd test.
            env = runner.environment()
            for key in tuple(env):
                if key.startswith(('OPENAI_', 'GEMMA_', 'QA_', 'GRANTS_')):
                    env.pop(key, None)
            env.update(GRANTS_URL=runner._origin(), QA_RECOVERY_EMAIL=email)
            target = 'tests.AgentPasswordChangeTest#changePassword' if operation == 'change' else 'tests.AgentRecoveryTest#recoverPassword'
            command = ['mvn', '-B', '-q', '-Dstyle.color=never', '-DforkCount=0', '-Dtest=' + target,
                       '-Dqa.workflow.visible=false', '-Dqa.client.cancel.visible=false', f'-Dqa.extent.report={workspace / "recovery-report.html"}',
                       f'-Dqa.screenshot.dir={workspace / "screenshots"}', 'test']
            command.insert(-1, '-Dqa.browser.headless=true' if runner.headless else '-Dqa.browser.visible=true')
            self.process = subprocess.Popen(command, cwd=workspace, env=env, stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                            bufsize=1, start_new_session=True)
            if operation == 'change':
                settings = runner.environment()
                self.process.stdin.write(json.dumps({'email': email, 'password': settings.get('GRANTS_PASSWORD', '')}) + '\n')
                self.process.stdin.flush()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._deadline, daemon=True).start()

    def _lines(self):
        if getattr(self, 'worker', None) is None:
            yield from self.process.stdout
            return
        while True:
            event = self.interactive['events'].get()
            if event.get('worker_finished') or event.get('worker_closed'):
                self.finished.set()
                return
            yield 'QA_RECOVERY_EVENT ' + json.dumps(event)

    def _read(self):
        try:
            for line in self._lines():
                if 'QA_RECOVERY_EVENT ' in line:
                    event = json.loads(line.split('QA_RECOVERY_EVENT ', 1)[1])
                    if event.get('phase') in {'otp', 'password', 'done', 'error', 'cooldown', 'ready'}:
                        with self.lock:
                            if getattr(self, 'operation', 'recovery') == 'recovery':
                                serial = getattr(self, 'verification_serial', 0)
                                if event.get('verification_id', 0) < serial:
                                    continue
                                if getattr(self, 'otp_verified', False) and event['phase'] in {'otp', 'ready', 'cooldown'}:
                                    continue
                                if event['phase'] == 'password':
                                    self.otp_verified = True
                                if event['phase'] in {'otp', 'password', 'done', 'error'}:
                                    self.pending_verification = None
                            self.diagnostic = event.get('diagnostic', '')
                            self.application_success_visible = event.get('application_success_visible') is True
                            self.phase = event['phase']
                            self.message = event['message']
                            self.can_request = event.get('can_request') is True
                            self.otp_sent = event.get('otp_sent') is True
                            self.validation_messages = event.get('validation_messages', []) if self.phase == 'password' else []
                            if self.phase in {'otp', 'password', 'error'}:
                                self.new_password = None
                        if event['phase'] == 'done' and getattr(self, 'worker', None) is None and getattr(self, 'on_done', None):
                            self.on_done(self)
            if self.phase == 'done' and getattr(self, 'worker', None) is not None and getattr(self, 'on_done', None):
                self.on_done(self)
            with self.lock:
                if self.phase not in {'done', 'error', 'canceled'}:
                    self.phase = 'error'
                    self.message = 'The recovery browser stopped. Start Forgot Password again.'
        except (OSError, ValueError):
            with self.lock:
                self.phase, self.message = 'error', 'The recovery browser stopped.'

    def _deadline(self):
        try:
            if getattr(self, 'worker', None) is None:
                self.process.wait(timeout=900)
            elif not self.finished.wait(900):
                raise subprocess.TimeoutExpired('password action', 900)
        except subprocess.TimeoutExpired:
            self.close()
            with self.lock:
                self.phase, self.message = 'error', 'This recovery request expired. Start again to request a fresh OTP.'

    def send(self, payload):
        action = payload.get('action')
        with self.lock:
            if action == 'resend' and (self.phase != 'otp' or not self.can_request):
                self.message = 'Wait before requesting another OTP.'
                return
            if action == 'otp' and self.phase != 'otp':
                raise ValueError('Wait until the agent asks for your OTP.')
            if action == 'otp':
                if getattr(self, 'otp_verified', False):
                    raise ValueError('The OTP has already been verified. Enter your new password.')
                if not self.otp_sent:
                    raise ValueError('Request an OTP before verifying a code.')
                code = payload.get('otp', '')
                if not isinstance(code, str) or not re.fullmatch(r'\d{6}', code):
                    raise ValueError('Enter the six-digit OTP from your email.')
                self.verification_serial = getattr(self, 'verification_serial', 0) + 1
                self.pending_verification = self.verification_serial
                command = {'action': 'otp', 'otp': code, 'verification_id': self.verification_serial}
            elif action == 'reset':
                if self.phase != 'password':
                    if getattr(self, 'operation', 'recovery') == 'change':
                        raise ValueError('Wait until the account password form is ready.')
                    raise ValueError('Verify your OTP before setting a new password.')
                password = payload.get('password', '')
                confirm = payload.get('confirm', '')
                command = {'action': 'reset', 'password': password, 'confirm': confirm}
                if getattr(self, 'operation', 'recovery') == 'change':
                    command['current_password'] = payload.get('current_password', '')
                if any(not isinstance(value, str) or len(value) > 1024 or any(c in value for c in '\x00\r\n')
                       for key, value in command.items() if key != 'action'):
                    raise ValueError('Send password fields as text of at most 1024 characters without line breaks.')
                self.new_password = password
            elif action == 'prepare':
                raise ValueError('Resume the verified password form or start a new recovery request.')
            elif action == 'request':
                if self.phase != 'ready':
                    self.message = 'Wait before requesting another OTP.'
                    return
                command = {'action': 'request'}
            elif action == 'resend':
                command = {'action': 'resend'}
            else:
                raise ValueError('Choose an available recovery action.')
            self.validation_messages = []
            self.phase, self.message = 'working', ('Verifying your OTP…' if action == 'otp'
                                                  else 'Requesting an OTP…' if action in {'resend', 'request'}
                                                  else 'Updating your password…' if getattr(self, 'operation', 'recovery') == 'change'
                                                  else 'Resetting your password…')
            self.can_request = False
            if action in {'request', 'resend'}:
                self.otp_sent = False
            try:
                self.process.stdin.write(json.dumps(command) + '\n')
                self.process.stdin.flush()
            except (OSError, ValueError):
                self.phase, self.message = 'error', 'The recovery browser stopped. Start again.'
                self.new_password = None

    def snapshot(self):
        with self.lock:
            return {'phase': self.phase, 'message': self.message, 'email': self.email,
                    'operation': getattr(self, 'operation', 'recovery'),
                    'application_success_visible': getattr(self, 'application_success_visible', False),
                    'can_request': self.can_request, 'otp_sent': self.otp_sent,
                    'validation_messages': getattr(self, 'validation_messages', [])}

    def close(self):
        with self.lock:
            self.new_password = None
            self.validation_messages = []
            self.phase, self.message = 'canceled', 'Password recovery canceled.'
        if getattr(self, 'worker', None) is not None:
            if not self.finished.is_set() and self.worker._interactive is self.interactive:
                try:
                    self.worker.send_private({'action': 'cancel'})
                    if not self.finished.wait(10):
                        self.worker.close()
                except (OSError, ValueError):
                    self.worker.close()
            return
        if self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


def is_recovery_request(message):
    return message.strip().casefold().rstrip('.?!') in {
        'forgot password', 'open forgot password', 'test forgot password', 'check forgot password',
        'forgot password again', 'reset password', 'reset my password', 'recover my password',
        'reset a password from an email code', '/run ' + RECOVERY_ID,
    }


def begin_recovery(session):
    session.require_selected_account()
    if not session.runner.environment().get('GRANTS_EMAIL', '').strip():
        raise ValueError('Sign in to the agent with a Grants account first.')
    job = getattr(session, 'recovery', None)
    if job and (getattr(job, 'operation', 'recovery') != 'recovery' or job.phase in {'done', 'error', 'canceled'}):
        job.close()
        session.recovery = None
    session.recovery_requested = True
    session.recovery_request_only = not (job and (job.phase == 'password' or getattr(job, 'otp_verified', False)))
    session.client_action = None
    session.client_choice = None
    state = snapshot(session)
    return {'reply': state['message'], 'recovery': state}


def is_password_change_request(message):
    return message.strip().casefold().rstrip('.?!') in {
        '/run auth.password.change', 'change the account password', 'change password',
        'update password', 'update my password', 'change my password',
    }


def begin_password_change(session):
    session.require_selected_account()
    settings = session.runner.environment()
    if not all(settings.get(key, '').strip() for key in ('GRANTS_EMAIL', 'GRANTS_PASSWORD')):
        raise ValueError('Select an agent account with its current password first.')
    job = getattr(session, 'recovery', None)
    if job and (getattr(job, 'operation', 'recovery') != 'change' or job.phase in {'done', 'error', 'canceled'}):
        job.close()
        session.recovery = None
    session.recovery_request_only = False
    session.recovery_requested = True
    session.client_action = None
    session.client_choice = None
    if session.recovery is None:
        session.recovery = RecoveryRun(session.runner, settings['GRANTS_EMAIL'].strip(), operation='change',
                                       on_done=lambda job: complete_password_change(session, job))
    state = snapshot(session)
    return {'reply': state['message'], 'recovery': state}


def apply_password_result(session, job):
    with job.lock:
        if job.phase != 'done' or job.applied:
            return
        password = job.new_password
        if password:
            try:
                settings = session.runner.environment()
                origin = getattr(job, 'origin', None) or session.runner._origin(settings)
                job.credentials_saved = apply_password_change(session, job.email, origin, password)
                job.credential_error = False
            except (OSError, ValueError):
                job.credential_error = True
                return
        job.new_password = None
        job.applied = True


def complete_password_change(session, job):
    # Match the request handler's lock order; completion also runs if the tab closes.
    with session.turn_lock:
        apply_password_result(session, job)


def snapshot(session):
    job = getattr(session, 'recovery', None)
    settings = session.runner.environment()
    if job is None:
        return {'phase': 'email' if getattr(session, 'recovery_requested', False) else 'inactive',
                'message': 'Request an OTP for the account currently selected in the agent.', 'email': settings.get('GRANTS_EMAIL', '')}
    if job.email.casefold() != settings.get('GRANTS_EMAIL', '').strip().casefold():
        job.close()
        session.recovery = None
        raise ValueError('The agent account changed. Request a new OTP for the selected account.')
    if getattr(job, 'origin', None) is not None and job.origin != session.runner._origin(settings):
        job.close()
        session.recovery = None
        raise ValueError('The Grants site changed. Start the password action again.')
    result = job.snapshot()
    if result['phase'] == 'password':
        session.recovery_request_only = False
    if result['phase'] == 'otp' and not result['otp_sent']:
        session.recovery_request_only = True
    if result['phase'] == 'otp':
        result['message'] = 'Enter OTP sent to \"' + job.email + '\".' + (' ' + result['message'] if result['message'] else '')
    if result['phase'] == 'done' and not job.applied:
        apply_password_result(session, job)
    if getattr(job, 'credential_error', False):
        result['credentials_saved'] = False
        result['message'] += ' The password changed in Grants, but the agent could not update its credentials. Check the local runner settings.'
        return result
    result['credentials_saved'] = getattr(job, 'credentials_saved', False)
    if result['credentials_saved']:
        result['message'] += ' The configured account password was updated locally.'
    if getattr(session, 'recovery_request_only', False) and result['phase'] not in {'done', 'error', 'canceled'}:
        ready = job.phase == 'ready' or (job.phase == 'otp' and job.can_request)
        result.update(phase='email' if ready else 'cooldown', can_request=ready, otp_sent=False,
                      message=('Request an OTP for "' + job.email + '".' if ready
                               else 'Wait before requesting another OTP.'))
    return result


def handle_recovery(session, payload):
    action = payload.get('action')
    if action == 'cancel':
        if getattr(session, 'recovery', None):
            session.recovery.close()
        session.recovery = None
        session.recovery_requested = False
        session.recovery_request_only = False
        return {'phase': 'canceled', 'message': 'Password recovery canceled.'}
    if action == 'start':
        session.require_selected_account()
        email = session.runner.environment().get('GRANTS_EMAIL', '').strip()
        supplied = payload.get('email', email)
        if not isinstance(supplied, str) or supplied.strip().casefold() != email.casefold():
            raise ValueError('OTP can only be requested for the account selected in the agent.')
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254:
            raise ValueError('Sign in to the agent with a valid Grants email first.')
        job = getattr(session, 'recovery', None)
        if job and job.email.casefold() == email.casefold() and job.phase not in {'done', 'error', 'canceled'}:
            if job.phase == 'ready':
                session.recovery_request_only = False
                job.send({'action': 'request'})
            elif job.phase == 'otp' and job.can_request:
                session.recovery_request_only = False
                job.send({'action': 'resend'})
            elif job.phase != 'password':
                job.message = 'Wait before requesting another OTP.'
            return snapshot(session)
        if job:
            job.close()
        session.recovery_requested = True
        session.recovery_request_only = False
        session.recovery = RecoveryRun(session.runner, email,
                                       on_done=lambda job: complete_password_change(session, job))
    else:
        snapshot(session)  # Recheck the selected recipient before forwarding private input.
        job = getattr(session, 'recovery', None)
        if job is None:
            raise ValueError('Request an OTP first.')
        job.send(payload)
    return snapshot(session)
