import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

from qa_agent.catalog import Catalog
from qa_agent.results import read_report
from qa_agent.runner import AUTH_SUITE, Runner
from qa_agent.web import Handler, WebApp, make_server


class CombinedLoginTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {"GRANTS_URL": "https://qa.example.test", "GRANTS_EMAIL": "qa@example.test",
                    "GRANTS_PASSWORD": "configured-secret"}
        self.app = WebApp(Catalog(), Runner(Catalog(), self.env, self.root))
        self.session, _ = self.app.browser_session(None)
        self.addCleanup(self.session.sign_out)
        self.handler = object.__new__(Handler)
        self.handler.path = "/api/session"

    def login(self, mode="personal", **fields):
        return self.handler._handle_turn(self.session, {"mode": mode, "email": "user@example.test",
                                                      "password": "personal-secret"} | fields)

    def test_both_account_types_require_fresh_grants_verification_before_success(self):
        for mode in ("personal", "default"):
            def authenticate(runner, suite, *args):
                self.assertEqual(suite["id"], "auth.setup")
                state = self.app.state(self.session)
                self.assertFalse(state["agent_logged_in"])
                self.assertFalse(state["saved_auth"])
                expected = "personal-secret" if mode == "personal" else "configured-secret"
                self.assertEqual(runner.environment()["GRANTS_PASSWORD"], expected)
                return {"outcome": "passed", "stage": "complete", "detail": "Signed in."}

            with self.subTest(mode=mode), patch.object(Runner, "_execute", autospec=True, side_effect=authenticate) as execute:
                self.assertIn("Logged in to the agent and Grants application", self.login(mode))
                state = self.app.state(self.session)
                self.assertTrue(state["agent_logged_in"])
                self.assertEqual(state["application_status"], "signed_in")
                # Neither a matching credential key nor a saved state can bypass login validation.
                with patch.object(Runner, "has_saved_auth", return_value=True):
                    self.login(mode)
                self.assertEqual(execute.call_count, 2)

    def test_failed_grants_login_clears_attempted_identity_and_credentials(self):
        for mode in ("personal", "default"):
            for stage, detail in (("credentials", "Invalid Grants email or password."),
                                  ("connection", "The browser could not connect to Grants."),
                                  ("timeout", "The run exceeded its deadline.")):
                with self.subTest(mode=mode, stage=stage), patch.object(Runner, "_execute", return_value={
                        "outcome": "blocked", "stage": stage, "detail": detail}):
                    self.session.use_default()
                    with self.assertRaisesRegex(ValueError, detail):
                        self.login(mode)
                    state = self.app.state(self.session)
                    self.assertFalse(state["agent_logged_in"])
                    self.assertFalse(state["saved_auth"])
                    self.assertEqual(state["account_email"], "")
                    self.assertEqual(state["application_status"], "")
                    self.assertIsNone(self.session.personal_auth)
                    self.assertFalse(self.session.personal_preference.exists())
                    self.assertNotIn("personal-secret", self.session.runner.environment().values())
                    self.assertFalse(self.session.signing_in)
                    with self.assertRaisesRegex(ValueError, "Choose the configured"):
                        self.session.require_selected_account()

    def test_unexpected_runner_error_clears_attempted_account(self):
        with patch.object(Runner, "refresh_auth", side_effect=OSError("Cannot read local run")):
            with self.assertRaises(OSError):
                self.login()
        self.assertFalse(self.app.state(self.session)["agent_logged_in"])
        self.assertIsNone(self.session.personal_auth)

    def test_invalid_input_never_contacts_grants(self):
        for fields in ({"email": "invalid"}, {"email": "a b@example.test"}, {"password": ""},
                       {"password": "   "}, {"email": ""}, {"email": "a@example.test\n"}):
            with self.subTest(fields=fields), patch.object(Runner, "refresh_auth") as authenticate:
                with self.assertRaises(ValueError):
                    self.login(**fields)
                authenticate.assert_not_called()
                self.assertFalse(self.app.state(self.session)["agent_logged_in"])

    def test_application_rejection_maps_to_a_safe_credential_message(self):
        report = self.root / "testng-results.xml"
        report.write_text('''<testng-results><suite><test><class name="tests.AuthSetup">
            <test-method name="saveLoginState" status="FAIL">
              <exception class="java.lang.IllegalStateException"><message>QA_LOGIN_REJECTED</message></exception>
            </test-method></class></test></suite></testng-results>''')
        result = read_report(report, AUTH_SUITE, 1)
        self.assertEqual(result["stage"], "credentials")
        self.assertNotEqual(result["outcome"], "passed")
        self.assertEqual(result["detail"], "Invalid Grants email or password. Check your credentials and try again.")
        self.assertNotIn("secret", json.dumps(result))


@unittest.skipUnless(os.getenv("QA_LOGIN_INTEGRATION") == "1", "optional Maven/Chrome login integration")
class CombinedLoginBrowserTests(unittest.TestCase):
    def test_invalid_retry_success_and_configured_login_against_grants_fixture(self):
        from playwright.sync_api import expect, sync_playwright

        attempts = []
        form = ('<form method="post"><input id="email" name="email">'
                '<input id="password" name="password" type="password">'
                '<button type="submit">Sign in</button></form>')

        class GrantsFixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def html(self, body):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self):
                if self.path.startswith("/login"):
                    self.html(form)
                elif self.path.startswith("/dashboard") and "fixture=yes" in self.headers.get("Cookie", ""):
                    self.html("<button>Clients</button>")
                else:
                    self.send_error(404)

            def do_POST(self):
                fields = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
                attempts.append(fields["email"][0])
                if fields == {"email": ["qa@example.test"], "password": ["Fixture123!"]}:
                    self.send_response(303)
                    self.send_header("Set-Cookie", "fixture=yes; Path=/")
                    self.send_header("Location", "/dashboard/")
                    self.end_headers()
                else:
                    self.html(form + "<p>Invalid user email or password</p>")

        with tempfile.TemporaryDirectory() as directory:
            fixture = ThreadingHTTPServer(("127.0.0.1", 0), GrantsFixture)
            threading.Thread(target=fixture.serve_forever, daemon=True).start()
            env = dict(os.environ, GRANTS_URL=f"http://127.0.0.1:{fixture.server_port}",
                       GRANTS_EMAIL="qa@example.test", GRANTS_PASSWORD="Fixture123!",
                       GRANTS_MAVEN_OFFLINE="true", QA_WEB_RUN_DIR=directory)
            # Use only synthetic fixture credentials, independent of local account settings.
            env.pop("QA_RUNNER_ENV_FILE", None)
            with patch("qa_agent.web.DEFAULT_RUNNER_ENV_FILE", Path(directory) / "absent.env"):
                server = make_server(0, env=env)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel="chrome", headless=True)
                    page = browser.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    page.locator("#auth-button").click()
                    page.locator("#personal-email").fill("wrong@example.test")
                    page.locator("#personal-password").fill("wrong-password")
                    page.locator('#personal-form button[type="submit"]').click()
                    expect(page.locator("#account-error")).to_have_text(
                        "Invalid Grants email or password. Check your credentials and try again.", timeout=90000)
                    expect(page.locator("#account-dialog")).to_be_visible()
                    expect(page.locator("#auth-status")).to_have_text("No user login")
                    expect(page.locator("#personal-email")).to_have_value("wrong@example.test")
                    expect(page.locator("#personal-password")).to_have_value("")
                    page.locator("#personal-email").fill("qa@example.test")
                    page.locator("#personal-password").fill("Fixture123!")
                    page.locator('#personal-form button[type="submit"]').click()
                    expect(page.locator("#account-dialog")).not_to_be_visible(timeout=90000)
                    expect(page.locator("#auth-app-status")).to_have_text("Logged in to Grants")
                    expect(page.locator("#auth-status")).to_have_text("qa@example.test")
                    page.locator("#auth-button").click()
                    page.locator("#use-default").click()
                    expect(page.locator("#account-dialog")).not_to_be_visible(timeout=90000)
                    expect(page.locator("#auth-status")).to_have_text("Configured account")
                    expect(page.locator("#auth-app-status")).to_have_text("Logged in to Grants")
                    self.assertEqual(attempts, ["wrong@example.test", "qa@example.test", "qa@example.test"])
                    page.locator("#signout-button").click()
                    expect(page.locator("#auth-status")).to_have_text("No user login")
                    expect(page.locator("#auth-app-status")).not_to_be_visible()
                    self.assertEqual(errors, [])
                    browser.close()
            finally:
                for session in server.app.sessions.values():
                    session.sign_out()
                server.shutdown()
                server.server_close()
                fixture.shutdown()
                fixture.server_close()
