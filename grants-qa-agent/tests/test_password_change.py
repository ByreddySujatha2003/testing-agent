"""Exercise the private change-password form against a synthetic Grants account."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from qa_agent.web import make_server


@unittest.skipUnless(os.getenv('QA_PASSWORD_CHANGE_INTEGRATION') == '1',
                     'optional Maven/Chrome password-change integration')
class PasswordChangeBrowserTests(unittest.TestCase):
    def test_current_password_validation_retry_success_and_recovery_form(self):
        from playwright.sync_api import expect, sync_playwright

        account = {'password': 'FixtureOriginal123!'}
        attempts = []
        login = ('<form method="post"><input id="email" name="email">'
                 '<input id="password" name="password" type="password">'
                 '<button type="submit">Sign in</button></form>')
        dashboard = '''<button>Clients</button><button></button><button></button>
          <button onclick="document.querySelector('#change').hidden=false"></button>
          <button id="change" hidden onclick="document.querySelector('form').hidden=false">Change Password</button>
          <form hidden onsubmit="updatePassword(event)" novalidate>
          <input id="currentPassword" type="password"><input id="newPassword" type="password">
          <input id="confirmPassword" type="password"><button type="submit">Update Password</button>
          <p data-slot="form-message"></p></form><script>
          async function updatePassword(event) {
            event.preventDefault();
            const message = document.querySelector('[data-slot="form-message"]');
            message.textContent = '';
            const response = await fetch('/auth/change-password', {method:'PUT',
              headers:{'Content-Type':'application/json'}, body:JSON.stringify({
                current_password:document.querySelector('#currentPassword').value,
                password:document.querySelector('#newPassword').value,
                confirm:document.querySelector('#confirmPassword').value})});
            const result = await response.json();
            if (!result.success) {
              message.textContent = result.message;
              const toast = document.querySelector('[data-type="error"]') || document.createElement('div');
              toast.setAttribute('data-sonner-toast', '');
              toast.setAttribute('data-type', 'error');
              toast.setAttribute('role', 'alert');
              toast.textContent = result.message;
              document.body.append(toast);
            }
            else setTimeout(() => {
              const toast = document.createElement('div');
              toast.setAttribute('data-sonner-toast', '');
              toast.setAttribute('data-type', 'success');
              toast.setAttribute('role', 'status');
              toast.textContent = result.message;
              document.body.append(toast);
              fetch('/fixture/success-visible');
            }, 500);
          }</script>'''

        success_visible = threading.Event()

        class GrantsFixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, body, content_type='text/html', status=200):
                data = body.encode()
                self.send_response(status)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == '/fixture/success-visible':
                    success_visible.set()
                    self.reply('ok', 'text/plain')
                elif self.path.startswith('/login'):
                    self.reply(login)
                elif self.path.startswith('/dashboard') and 'fixture=yes' in self.headers.get('Cookie', ''):
                    self.reply(dashboard)
                else:
                    self.send_error(404)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length'])).decode()
                if self.path.startswith('/login'):
                    if parse_qs(raw) == {'email': ['qa@example.test'], 'password': [account['password']]}:
                        self.send_response(303)
                        self.send_header('Set-Cookie', 'fixture=yes; Path=/')
                        self.send_header('Location', '/dashboard/')
                        self.end_headers()
                    else:
                        self.reply(login + '<p>Invalid user email or password</p>')
                    return
                self.send_error(404)

            def do_PUT(self):
                import time
                raw = self.rfile.read(int(self.headers['Content-Length'])).decode()
                if self.path != '/auth/change-password' or 'fixture=yes' not in self.headers.get('Cookie', ''):
                    self.send_error(404)
                    return
                fields = json.loads(raw)
                attempts.append(fields)
                if not fields['current_password']:
                    error = 'Current password is required.'
                elif fields['current_password'] != account['password']:
                    error = 'Current password is incorrect.'
                elif fields['password'] != fields['confirm']:
                    error = 'Passwords do not match.'
                else:
                    error = ''
                    account['password'] = fields['password']
                time.sleep(0.2)  # Keep the previous error toast visible while this response is pending.
                self.reply(json.dumps({'success': not error, 'message': error or 'Password changed successfully.'}),
                           'application/json', 400 if error else 200)

        fixture = ThreadingHTTPServer(('127.0.0.1', 0), GrantsFixture)
        threading.Thread(target=fixture.serve_forever, daemon=True).start()
        self.addCleanup(fixture.server_close)
        self.addCleanup(fixture.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / 'runner.env'
            settings.write_text(f'GRANTS_URL=http://127.0.0.1:{fixture.server_port}\n'
                                'GRANTS_EMAIL=qa@example.test\nGRANTS_PASSWORD=FixtureOriginal123!\n')
            settings.chmod(0o600)
            env = dict(os.environ, QA_RUNNER_ENV_FILE=str(settings), QA_WEB_RUN_DIR=str(root / 'runs'),
                       GRANTS_REPO=str(Path(__file__).resolve().parents[2] / 'Grants-Automation-agent'),
                       GRANTS_MAVEN_OFFLINE='true')
            for key in ('QA_WEB_AUTH_FILE', 'QA_WEB_PUBLIC_ORIGIN'):
                env.pop(key, None)
            server = make_server(0, env=env)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel='chrome', headless=True)
                    page = browser.new_page()
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(f'http://127.0.0.1:{server.server_port}/')
                    page.locator('#auth-button').click()
                    page.locator('#use-default').click()
                    expect(page.locator('#account-dialog')).not_to_be_visible(timeout=90000)
                    page.get_by_role('searchbox', name='Search checks').fill('Change the account password')
                    page.get_by_role('button').filter(
                        has=page.get_by_text('Change the account password', exact=True)).click()
                    form = page.get_by_role('form', name='Password change')
                    expect(form.get_by_label('Current password', exact=True)).to_be_visible(timeout=90000)
                    self.assertEqual(form.locator('input').evaluate_all(
                        'inputs => inputs.map(input => [input.name, input.type, input.autocomplete])'), [
                            ['current_password', 'password', 'current-password'],
                            ['password', 'password', 'new-password'],
                            ['confirm', 'password', 'new-password']])
                    original = settings.read_bytes()
                    for current, confirm, error in (
                        ('', 'FixtureReplacement456!', 'Current password is required.'),
                        ('WrongFixture123!', 'FixtureReplacement456!', 'Current password is incorrect.'),
                        ('FixtureOriginal123!', 'DifferentFixture789!', 'Passwords do not match.'),
                    ):
                        form.get_by_label('Current password', exact=True).fill(current)
                        form.get_by_label('New password', exact=True).fill('FixtureReplacement456!')
                        form.get_by_label('Confirm new password', exact=True).fill(confirm)
                        form.get_by_role('button', name='Update password', exact=True).click()
                        expect(form.locator('..').locator('.message-text')).to_have_text(error, timeout=30000)
                        expect(form.get_by_role('button', name='Update password', exact=True)).to_be_enabled()
                        self.assertEqual(settings.read_bytes(), original)
                        self.assertEqual(attempts[-1]['current_password'], current)
                    form.get_by_label('Current password', exact=True).fill('FixtureOriginal123!')
                    form.get_by_label('Confirm new password', exact=True).fill('FixtureReplacement456!')
                    form.get_by_role('button', name='Update password', exact=True).click()
                    expect(page.locator('.message-text').filter(has_text='Password changed successfully.')).to_have_text(
                        'Password changed successfully. The configured account password was updated locally.', timeout=30000)
                    self.assertTrue(success_visible.is_set(), 'Grants success notification must render before completion')
                    job = next(session.recovery for session in server.app.sessions.values() if session.recovery)
                    self.assertTrue(job.snapshot()['application_success_visible'])
                    expect(page.get_by_role('status').filter(has_text='Password changed successfully.')).to_have_count(1)
                    expect(page.get_by_role('form', name='Password change')).to_have_count(0)
                    self.assertIn('GRANTS_PASSWORD=FixtureReplacement456!', settings.read_text())
                    expect(page.locator('input[name="current_password"]')).to_have_count(0)
                    transcript = page.locator('#messages').inner_text()
                    for secret in ('FixtureOriginal123!', 'WrongFixture123!', 'FixtureReplacement456!'):
                        self.assertNotIn(secret, transcript)
                    # OTP-verified recovery remains a two-field form.
                    page.evaluate('''() => showRecovery(appendMessage('agent', ''), {
                        phase:'password', operation:'recovery', message:'Enter a new password.'})''')
                    recovery = page.get_by_role('form', name='Password recovery')
                    expect(recovery.locator('input')).to_have_count(2)
                    expect(recovery.get_by_label('New password', exact=True)).to_be_visible()
                    expect(recovery.get_by_label('Confirm new password', exact=True)).to_be_visible()
                    self.assertEqual(errors, [])
                    browser.close()
            finally:
                for session in server.app.sessions.values():
                    job = session.recovery
                    session.sign_out()
                    if job is not None:
                        job.process.wait(timeout=10)
                        job.process.stdin.close()
                        job.process.stdout.close()
                        job.directory.cleanup()
                server.shutdown()
                server.server_close()
