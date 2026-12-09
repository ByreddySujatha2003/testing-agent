"""Exercise isolation through the HTTP boundary and real browser windows."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from qa_agent.catalog import Catalog
from qa_agent.runner import Runner
from qa_agent.web import SESSION_HEADER, SESSION_IDLE_SECONDS, Handler, WebApp, make_server


class ServerFixture:
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {'GRANTS_URL': 'https://qa.example.test', 'GRANTS_EMAIL': 'shared@example.test',
                    'GRANTS_PASSWORD': 'synthetic-password'}
        self.app = WebApp(Catalog(), Runner(Catalog(), self.env, self.root))
        access = self.root / 'access.txt'
        access.write_text('tester:synthetic-share-password')
        access.chmod(0o600)
        self.authorization = 'Basic ' + base64.b64encode(access.read_bytes()).decode()
        self.server = make_server(0, app=self.app, env={'QA_WEB_AUTH_FILE': str(access)})
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(2)
        for session in self.app.sessions.values():
            session.sign_out()

    def request(self, path='/api/state', token=None, data=None, headers=None):
        fields = {'Authorization': self.authorization, 'Origin': self.origin}
        if token:
            fields[SESSION_HEADER] = token
        if data is not None:
            fields['Content-Type'] = 'application/json'
        fields.update(headers or {})
        request = Request(self.origin + path, headers=fields,
                          data=None if data is None else json.dumps(data).encode())
        try:
            response = build_opener(ProxyHandler({})).open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if response.headers.get_content_type() == 'application/json':
                body = json.loads(body)
            return response.status, body, response.headers

    def window(self):
        status, state, headers = self.request(token='new')
        self.assertEqual(status, 200)
        self.assertFalse(state['agent_logged_in'])
        return headers[SESSION_HEADER]

    @staticmethod
    def authenticate(runner, suite, *args):
        settings = runner.environment()
        auth = runner.saved_auth_path()
        auth.parent.mkdir(parents=True, exist_ok=True)
        auth.write_text('{"cookies":[],"origins":[]}')
        identity = hashlib.sha256(f'{runner._origin(settings)}\n{settings["GRANTS_EMAIL"]}'.encode()).hexdigest()
        auth.with_suffix('.owner').write_text(runner._auth_identity(identity, auth))
        return {'outcome': 'passed', 'stage': 'complete', 'detail': 'Synthetic sign-in passed.'}


class MultiuserTests(ServerFixture, unittest.TestCase):
    def test_shared_credentials_never_select_another_window_and_cookie_only_access_is_rejected(self):
        first, second = self.window(), self.window()
        self.assertNotEqual(first, second)
        with patch.object(Runner, '_execute', autospec=True, side_effect=self.authenticate):
            self.assertEqual(self.request('/api/session', first, {'mode': 'default'})[0], 200)
        self.assertTrue(self.request(token=first)[1]['agent_logged_in'])
        self.assertFalse(self.request(token=second)[1]['agent_logged_in'])
        self.assertEqual(self.request(headers={'Cookie': 'grants_qa_session=' + first})[0], 409)
        self.assertEqual(self.request(token=first[:-1] + ('0' if first[-1] != '0' else '1'))[0], 409)
        self.assertEqual(self.request(headers={'Authorization': 'Basic wrong'})[0], 401)

    def test_simultaneous_sign_ins_progress_results_and_signout_are_independent(self):
        first, second, idle = self.window(), self.window(), self.window()
        arrived = threading.Barrier(3)
        release = threading.Event()
        self.addCleanup(release.set)

        def authenticate(runner, suite, *args):
            # Both requests deliberately use the same operation ID and account.
            runner.progress_context.emit('Private progress ' + runner.browser_id)
            arrived.wait(4)
            if not release.wait(4):
                raise AssertionError('Timed out waiting for concurrent checks')
            return self.authenticate(runner, suite, *args)

        headers = {'X-Grants-Progress': 'same-operation-123'}
        with patch.object(Runner, '_execute', autospec=True, side_effect=authenticate):
            with ThreadPoolExecutor(max_workers=2) as pool:
                actions = [pool.submit(self.request, '/api/session', token, {'mode': 'default'}, headers)
                           for token in (first, second)]
                try:
                    arrived.wait(4)
                    for token in (first, second):
                        progress = self.request('/api/progress?operation=same-operation-123', token)[1]
                        self.assertEqual([e['message'] for e in progress['events']],
                                         ['Private progress ' + token.split('.')[0]])
                    self.assertEqual(self.request('/api/progress?operation=same-operation-123', idle)[1]['events'], [])
                    self.assertFalse(self.request(token=idle)[1]['agent_logged_in'])
                    self.assertEqual(self.request('/api/session', first, {'mode': 'signout'})[0], 409)
                    self.assertEqual(self.request('/api/session', idle, {'mode': 'default'})[0], 503)
                    self.assertEqual(self.app.browser_session(idle)[0].account_type, '')
                finally:
                    release.set()
                self.assertEqual([action.result()[0] for action in actions], [200, 200])
        a, b = [self.app.browser_session(t)[0] for t in (first, second)]
        self.assertNotEqual(a.runner.saved_auth_path(), b.runner.saved_auth_path())
        self.assertIsNot(a.configured_auth.login_lock, b.configured_auth.login_lock)
        for token, other in ((first, second), (second, first)):
            runs = self.request(token=token)[1]['runs']
            self.assertEqual(len(runs), 1)
            run_id = runs[0]['run_id']
            self.assertNotIn(run_id, [r['run_id'] for r in self.request(token=other)[1]['runs']])
            response = self.request('/api/chat', other, {'message': '/result ' + run_id})[1]
            self.assertNotIn('Synthetic sign-in passed.', response['reply'])
            self.assertEqual(self.request('/api/proof/' + run_id, other)[0], 404)
            self.assertEqual(self.request('/api/artifacts/' + run_id + '/0', other)[0], 404)
        a.runner.end_report_session = MagicMock()
        b.runner.end_report_session = MagicMock()
        self.assertEqual(self.request('/api/session', first, {'mode': 'signout'})[0], 200)
        self.assertFalse(self.request(token=first)[1]['agent_logged_in'])
        self.assertTrue(self.request(token=second)[1]['agent_logged_in'])
        self.assertTrue(b.runner.has_saved_auth())
        b.runner.end_report_session.assert_not_called()

    def test_slow_expiry_cleanup_does_not_hold_the_session_registry(self):
        token = self.window()
        session = self.app.browser_session(token)[0]
        session.last_seen -= SESSION_IDLE_SECONDS + 1
        closing, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def close():
            closing.set()
            release.wait(5)

        with patch.object(session, 'expire_auth', side_effect=close):
            self.window()
            self.assertTrue(closing.wait(1))
            # This must finish while the old browser is still closing.
            self.assertEqual(self.request(token='new')[0], 200)
            release.set()

    def test_progress_setup_error_releases_both_action_locks(self):
        token = self.window()
        with patch('qa_agent.progress.begin', side_effect=ValueError('Synthetic config error')):
            self.assertEqual(self.request('/api/session', token, {'mode': 'default'})[0], 400)
        self.assertEqual(self.request('/api/session', token, {'mode': 'signout'})[0], 200)
        self.assertTrue(self.app.action_slots.acquire(blocking=False))
        self.assertTrue(self.app.action_slots.acquire(blocking=False))
        self.app.action_slots.release()
        self.app.action_slots.release()


@unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION') == '1', 'optional Chrome window integration')
class WindowIsolationTests(ServerFixture, unittest.TestCase):
    def test_signout_controls_follow_each_windows_agent_and_grants_login(self):
        from playwright.sync_api import sync_playwright, expect
        from qa_agent.catalog import NO_SIGNED_IN_USER, SIGN_OUT_ID

        def execute(runner, suite, *args):
            if suite['id'] == SIGN_OUT_ID:
                return {'outcome': 'passed', 'stage': 'complete', 'detail': 'Signed out of Grants.'}
            return self.authenticate(runner, suite, *args)

        with patch.object(Runner, '_execute', autospec=True, side_effect=execute) as runs, sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                context = browser.new_context(http_credentials={'username': 'tester', 'password': 'synthetic-share-password'})
                page, other = context.new_page(), context.new_page()
                for window in (page, other):
                    window.goto(self.origin)
                    expect(window.locator('#auth-status')).to_have_text('No user login')
                    expect(window.locator('#signout-button')).to_be_visible()
                    expect(window.locator('#signout-button')).to_be_disabled()
                    expect(window.locator('[data-suite-id="dashboard.session.logout"]')).to_be_disabled()
                page.locator('#message').fill('Sign out')
                page.locator('#send').click()
                expect(page.locator('.message.agent').last).to_contain_text(NO_SIGNED_IN_USER)
                expect(page.locator('#account-dialog')).not_to_be_visible()
                self.assertEqual(runs.call_count, 0)
                page.locator('#auth-button').click()
                page.locator('#use-default').click()
                expect(page.locator('#auth-status')).to_have_text('Configured')
                expect(page.locator('#signout-button')).to_be_enabled()
                logout = page.locator('[data-suite-id="dashboard.session.logout"]')
                page.locator('details[data-area="Dashboard"] > summary').click()
                expect(logout).to_be_enabled()
                logout.click()
                expect(page.locator('#activity')).to_have_text('')
                expect(logout).to_be_disabled()
                expect(logout).to_have_attribute('title', NO_SIGNED_IN_USER)
                expect(page.locator('#signout-button')).to_be_enabled()
                expect(other.locator('#signout-button')).to_be_disabled()
                self.assertEqual(runs.call_count, 2)
                page.locator('#message').fill('Test logout')
                page.locator('#send').click()
                expect(page.locator('.message.agent').last).to_contain_text(NO_SIGNED_IN_USER)
                self.assertEqual(runs.call_count, 2)
                page.locator('#message').fill('Create a client')
                page.locator('#send').click()
                expect(page.locator('.message.agent').last).to_contain_text('Sign-in module')
                self.assertEqual(runs.call_count, 2)
                page.locator('details[data-area="Sign-in"] > summary').click()
                page.locator('[data-suite-id="auth.login.valid"]').click()
                expect(page.locator('#activity')).to_have_text('')
                expect(logout).to_be_enabled()
                expect(page.locator('#auth-status')).to_have_text('Configured')
                self.assertEqual(runs.call_count, 3)
                page.locator('#signout-button').click()
                expect(page.locator('#auth-status')).to_have_text('No user login')
                expect(page.locator('#signout-button')).to_be_disabled()
                expect(logout).to_be_disabled()
            finally:
                browser.close()

    def test_one_slow_sign_in_does_not_display_loading_or_block_another_window(self):
        from playwright.sync_api import sync_playwright, expect
        started, release = threading.Event(), threading.Event()

        def authenticate(runner, suite, *args):
            if runner.environment()['GRANTS_EMAIL'] == 'shared@example.test':
                started.set()
                if not release.wait(15):
                    raise AssertionError('Timed out waiting for the other window')
            return self.authenticate(runner, suite, *args)

        with patch.object(Runner, '_execute', autospec=True, side_effect=authenticate), sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                context = browser.new_context(http_credentials={'username': 'tester', 'password': 'synthetic-share-password'})
                first, second = context.new_page(), context.new_page()
                for page in (first, second):
                    page.goto(self.origin)
                    expect(page.locator('#provider')).to_contain_text('Configured')
                first.locator('#auth-button').click()
                first.locator('#use-default').click()
                self.assertTrue(started.wait(2))
                expect(first.locator('#account-progress')).to_be_visible()
                expect(second.locator('#account-dialog')).not_to_be_visible()
                expect(second.locator('.message.pending')).to_have_count(0)
                expect(second.locator('#activity')).to_have_text('')
                second.locator('#auth-button').click()
                second.locator('#personal-email').fill('independent@example.test')
                second.locator('#personal-password').fill('synthetic-password')
                second.locator('#personal-form button[type=submit]').click()
                expect(second.locator('#auth-status')).to_have_text('independent@example.test')
                expect(first.locator('#account-progress')).to_be_visible()
                release.set()
                expect(first.locator('#auth-status')).to_have_text('Configured')
                expect(second.locator('#auth-status')).to_have_text('independent@example.test')
            finally:
                release.set()
                browser.close()

    def test_tabs_reload_cloned_storage_and_other_browsers_keep_separate_logins(self):
        from playwright.sync_api import sync_playwright, expect
        errors = []

        def execute(runner, suite, selector, folder, *args):
            if suite['id'] == 'auth.setup':
                return self.authenticate(runner, suite)
            (folder / 'proof').mkdir()
            (folder / 'proof/client-created.jpg').write_bytes(base64.b64decode(
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a5f8AAAAASUVORK5CYII='))
            (folder / 'maven.log').write_text('Synthetic private report')
            return {'outcome': 'passed', 'stage': 'complete', 'detail': 'Synthetic client check passed.'}

        with patch.object(Runner, '_execute', autospec=True, side_effect=execute), sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            context = browser.new_context(http_credentials={'username': 'tester', 'password': 'synthetic-share-password'})
            first = context.new_page()
            first.on('pageerror', lambda error: errors.append(str(error)))
            first.goto(self.origin)
            first.locator('#auth-button').click()
            first.locator('#use-default').click()
            expect(first.locator('#auth-status')).to_have_text('Configured')
            first_token = first.evaluate('windowSession')
            first.reload()
            expect(first.locator('#auth-status')).to_have_text('Configured')
            self.assertEqual(first.evaluate('windowSession'), first_token)
            # window.open copies sessionStorage and represents a duplicated window.
            with context.expect_page() as opened:
                first.evaluate('(url) => window.open(url)', self.origin)
            second = opened.value
            second.on('pageerror', lambda error: errors.append(str(error)))
            expect(second.locator('#auth-status')).to_have_text('No user login')
            second.wait_for_function('() => windowSession !== null')
            self.assertNotEqual(first_token, second.evaluate('windowSession'))
            second.locator('#auth-button').click()
            second.locator('#personal-email').fill('another@example.test')
            second.locator('#personal-password').fill('synthetic-password')
            second.locator('#personal-form button[type=submit]').click()
            expect(second.locator('#auth-status')).to_have_text('another@example.test')
            expect(first.locator('#auth-status')).to_have_text('Configured')
            first.locator('#message').fill('/run client.create.saved')
            first.locator('#send').click()
            expect(first.locator('#run-detail')).to_contain_text('Synthetic client check passed.')
            image = first.locator('#run-detail .proof-image img')
            expect(image).to_be_visible()
            first.wait_for_function('() => document.querySelector(".proof-image img")?.naturalWidth === 1')
            first.locator('#run-detail .technical summary').click()
            with first.expect_download() as downloaded:
                first.get_by_role('link', name='Maven log', exact=True).click()
            self.assertEqual(downloaded.value.suggested_filename, 'maven.log')
            self.assertEqual(Path(downloaded.value.path()).read_text(), 'Synthetic private report')
            expect(second.locator('#run-list')).not_to_contain_text('Synthetic client check passed.')
            second.locator('#signout-button').click()
            expect(second.locator('#auth-status')).to_have_text('No user login')
            first.locator('#refresh-runs').click()
            expect(first.locator('#auth-status')).to_have_text('Configured')
            other = browser.new_context(http_credentials={'username': 'tester', 'password': 'synthetic-share-password'})
            third = other.new_page()
            third.goto(self.origin)
            expect(third.locator('#auth-status')).to_have_text('No user login')
            self.assertEqual(errors, [])
            browser.close()


if __name__ == '__main__':
    unittest.main()
