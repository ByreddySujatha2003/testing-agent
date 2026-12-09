from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.report_browser import ReportBrowserSession
from qa_agent.runner import Runner
from qa_agent.web import WebApp, make_server


class BrowserLocationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.account = {'GRANTS_URL': 'https://qa.example.test', 'GRANTS_EMAIL': 'same@example.test',
                        'GRANTS_PASSWORD': 'synthetic-password', 'QA_REPORT_HEADLESS': 'false'}
        self.auth = self.root / 'access.txt'
        self.auth.write_text('fixture:synthetic-sharing-password')
        self.auth.chmod(0o600)

    def app(self, name):
        return WebApp(Catalog(), Runner(Catalog(), dict(self.account), self.root / name))

    def server(self, app, env):
        server = make_server(0, app=app, env=env)
        self.addCleanup(server.server_close)
        return server

    def test_shared_service_cannot_open_desktop_browsers_even_for_identical_grants_accounts(self):
        app = self.app('shared')
        self.server(app, {'QA_WEB_PUBLIC_ORIGIN': 'https://shared.example.test',
                          'QA_WEB_AUTH_FILE': str(self.auth)})
        configured, _ = app.browser_session(None)
        personal, _ = app.browser_session(None)
        self.addCleanup(configured.sign_out)
        self.addCleanup(personal.sign_out)
        configured.use_default()
        personal.use_personal(self.account['GRANTS_EMAIL'], self.account['GRANTS_PASSWORD'])
        self.assertTrue(configured.runner.headless)
        self.assertFalse(app.state(configured)['browser_visible'])
        self.assertTrue(personal.runner.headless)
        self.assertNotEqual(configured.runner.saved_auth_path(), personal.runner.saved_auth_path())
        personal.runner.storage.mkdir(parents=True, exist_ok=True)
        worker = ReportBrowserSession(personal.runner, personal.browser_id)
        process = MagicMock()
        process.poll.return_value = 0
        with patch('qa_agent.report_browser.stage_checkout'), patch('qa_agent.report_browser.threading.Thread'), \
                patch('qa_agent.report_browser.subprocess.Popen', return_value=process) as launch, \
                patch.object(worker, '_next_event', return_value={'type': 'ready'}):
            worker._start(personal.runner.environment())
            command = launch.call_args.args[0]
            self.assertIn('-Dqa.browser.headless=true', command)
            self.assertNotIn('-Dqa.workflow.visible=true', command)
        worker.close()

    def test_public_service_rejects_visible_browser_configuration(self):
        with self.assertRaisesRegex(ValueError, 'local-only'):
            make_server(0, app=self.app('invalid'), env={
                'QA_WEB_PUBLIC_ORIGIN': 'https://shared.example.test',
                'QA_WEB_AUTH_FILE': str(self.auth), 'QA_WEB_VISIBLE_BROWSER': 'true'})

    def test_visible_local_runner_has_separate_state_from_the_shared_runner(self):
        shared, local = self.app('shared'), self.app('local')
        self.server(shared, {'QA_WEB_PUBLIC_ORIGIN': 'https://shared.example.test',
                             'QA_WEB_AUTH_FILE': str(self.auth)})
        server = self.server(local, {'QA_WEB_VISIBLE_BROWSER': 'true'})
        self.assertEqual(server.server_address[0], '127.0.0.1')
        first, shared_token = shared.browser_session(None)
        second, local_token = local.browser_session(None)
        self.addCleanup(first.sign_out)
        self.addCleanup(second.sign_out)
        for session in (first, second):
            session.use_personal(self.account['GRANTS_EMAIL'], self.account['GRANTS_PASSWORD'])
        self.assertTrue(first.runner.headless)
        self.assertFalse(second.runner.headless)
        self.assertFalse(shared.state(first)['browser_visible'])
        self.assertTrue(local.state(second)['browser_visible'])
        self.assertNotEqual(first.runner.storage, second.runner.storage)
        self.assertNotEqual(first.runner.saved_auth_path(), second.runner.saved_auth_path())
        self.assertIsNone(local._browser_id(shared_token))
        self.assertIsNone(shared._browser_id(local_token))
        second.use_default()
        self.assertFalse(second.runner.headless)
        self.assertEqual(first.account_type, 'personal')

    def test_default_web_service_uses_background_browsers(self):
        app = self.app('default')
        self.server(app, {})
        session, _ = app.browser_session(None)
        self.assertTrue(session.runner.headless)

    @unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION') == '1', 'optional Chrome interface integration')
    def test_page_shows_browser_mode_without_an_extra_visible_agent_option(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                for visible in (False, True):
                    app = self.app('mode-' + str(visible))
                    server = self.server(app, {'QA_WEB_VISIBLE_BROWSER': str(visible).lower()})
                    thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
                    try:
                        page = browser.new_page()
                        page.goto(f'http://127.0.0.1:{server.server_port}')
                        expect(page.get_by_role('link', name='Open visible agent on this device')).to_have_count(0)
                        if visible:
                            expect(page.locator('#browser-mode')).to_have_text('Browser: Visible on this device')
                            expect(page).to_have_title('Grants QA · Visible Chrome')
                        else:
                            expect(page.locator('#browser-mode')).to_have_text('Browser: Background')
                            expect(page).to_have_title('Grants QA · Background')
                        expect(page.locator('#auth-status')).to_have_text('No user login')
                        page.close()
                    finally:
                        server.shutdown();thread.join(2)
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
