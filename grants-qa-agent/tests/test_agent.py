import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.chat import Chat, client_creation_approach
from qa_agent.model_client import ModelClient, ProviderError
from qa_agent.results import read_report
from qa_agent.runner import Runner
from qa_agent.web import WebAccess, WebApp


class FakeTransport:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return io.BytesIO(response)


def model_reply(content):
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


class CatalogTests(unittest.TestCase):
    def test_positive_scenario_metadata_is_available_to_the_ui(self):
        check = next(suite for suite in Catalog().list_checks() if suite["id"] == "auth.login.valid")
        self.assertEqual(check["scenario_type"], "positive")


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.gemma = {"GEMMA_CHAT_URL": "https://model.example.test/v1/chat/completions",
                      "OPENAI_API_KEY": "unused-key"}

    def test_gemma_uses_only_messages(self):
        transport = FakeTransport(model_reply("ok"))
        self.assertEqual(ModelClient(self.gemma, transport).complete("prompt"), "ok")
        request = transport.requests[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, self.gemma["GEMMA_CHAT_URL"])
        self.assertEqual(request.header_items(), [("Content-type", "application/json")])
        self.assertEqual(json.loads(request.data), {"messages": [{"role": "user", "content": "prompt"}]})

    def test_openai_uses_key_only_on_openai(self):
        transport = FakeTransport(model_reply("ok"))
        env = self.gemma | {"QA_MODEL_PROVIDER": "openai", "OPENAI_API_KEY": "dummy", "OPENAI_MODEL": "selected"}
        ModelClient(env, transport).complete("prompt")
        request = transport.requests[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer dummy")
        self.assertEqual(json.loads(request.data),
                         {"messages": [{"role": "user", "content": "prompt"}], "model": "selected"})

    def test_local_gemma_default_and_plain_http_boundary(self):
        transport = FakeTransport(model_reply("ok"))
        ModelClient({}, transport).complete("prompt")
        self.assertEqual(transport.requests[0].full_url, "http://127.0.0.1:8080/v1/chat/completions")
        self.assertFalse(transport.requests[0].has_header("Authorization"))
        with self.assertRaises(ProviderError):
            ModelClient({"GEMMA_CHAT_URL": "http://remote.test/v1/chat/completions"}, FakeTransport()).complete("prompt")

    def test_429_is_bounded(self):
        def limited():
            return HTTPError(self.gemma["GEMMA_CHAT_URL"], 429, "", {"Retry-After": "4"}, None)

        sleeps = []
        transport = FakeTransport(limited(), model_reply("ok"))
        self.assertEqual(ModelClient(self.gemma, transport, sleeps.append).complete("prompt"), "ok")
        self.assertEqual(sleeps, [4])
        transport = FakeTransport(limited(), limited(), limited())
        with self.assertRaisesRegex(ProviderError, "rate-limited"):
            ModelClient(self.gemma, transport, sleeps.append).complete("prompt")
        self.assertEqual(len(transport.requests), 3)

    def test_missing_config_and_invalid_response(self):
        with self.assertRaisesRegex(ProviderError, "OPENAI_API_KEY"):
            ModelClient({"QA_MODEL_PROVIDER": "openai"}, FakeTransport()).complete("prompt")
        for body in (b"<html>tunnel unavailable</html>", b'{"choices":[]}'):
            with self.subTest(body=body), self.assertRaisesRegex(ProviderError, "no usable reply"):
                ModelClient(self.gemma, FakeTransport(body)).complete("prompt")


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.results = {}

    def run_suite(self, suite_id, parent=None):
        self.calls.append((suite_id, parent))
        run_id = str(len(self.calls))
        self.results[run_id] = {
            "run_id": run_id, "suite_id": suite_id, "outcome": "failed" if "rename" in suite_id else "passed",
            "counts": {"passed": 0, "failed": 0, "skipped": 0}, "elapsed_seconds": 1,
            "detail": "Fake feature result", "stage": "assertion", "selector": "method", "evidence": [],
            "rerun_of": parent, "raw": "private-client-name",
        }
        return run_id

    def get_run_result(self, run_id):
        return self.results[run_id]


class ChatTests(unittest.TestCase):
    def test_browser_lists_one_client_creation_check(self):
        catalog = Catalog()
        checks = {check["id"]: check for check in catalog.list_checks()}
        self.assertEqual(checks["client.create.named"]["action"], "client_form")
        self.assertNotIn("client.create.saved", checks)
        self.assertNotIn("client.create.keep", checks)
        listing = Chat(catalog, FakeRunner(), None, include_evidence=False).turn("/list")
        self.assertIn("Create a client", listing)
        self.assertNotIn("Test client creation and clean up", listing)
        self.assertNotIn("Create and keep a sample client", listing)

    def test_named_creation_routes_to_a_form_and_never_to_cleanup(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None)
        for request in ("create client", "create client but dont delete it",
                        "dont delete just create", "crwate client", "create a client without deleting it"):
            with self.subTest(request=request):
                self.assertEqual(client_creation_approach(request), "form")
                self.assertIn("browser UI", chat.turn(request))
        self.assertEqual(runner.calls, [])

    def test_client_test_keeps_a_sample_unless_cleanup_is_explicit(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None)
        chat.turn("Can you test creating a new client?")
        chat.turn("Test client creation and clean up")
        self.assertEqual(runner.calls, [("client.create.keep", None), ("client.create.saved", None)])

    def test_named_form_result_is_scoped_to_the_browser_that_submitted_it(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None, include_evidence=False)
        runner.results["1"] = {"private": True, "suite_id": "client.create.named",
                               "outcome": "passed", "detail": "Saved.", "client_name": "Private client"}
        self.assertNotIn("Private client", chat.turn("/result 1"))
        chat.private_run_ids.add("1")
        self.assertIn("Private client", chat.turn("/result 1"))

    def test_greeting_cannot_trigger_a_test(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None)
        self.assertIn("What Grants flow", chat.turn("hi!"))
        self.assertEqual(runner.calls, [])

    def test_two_suites_followups_and_retry(self):
        catalog = Catalog()
        runner = FakeRunner()
        reply = '{"action":"run","suite_ids":["auth.login.valid","project.edit.rename"],"unmatched":[]}'
        transport = FakeTransport(HTTPError("", 429, "", {}, None), model_reply(reply))
        model = ModelClient({"GEMMA_CHAT_URL": "https://model.example.test/v1/chat/completions"},
                            transport, sleep=lambda _: None)
        chat = Chat(catalog, runner, model)
        answer = chat.turn("test login and project edit")
        self.assertIn("PASSED  auth.login.valid", answer)
        self.assertIn("FAILED  project.edit.rename", answer)
        self.assertIn("Run 2", chat.turn("what failed?"))
        self.assertEqual(len(runner.calls), 2)
        self.assertIn("Reruns 2", chat.turn("rerun the failed one"))
        self.assertEqual(runner.calls[-1], ("project.edit.rename", "2"))
        self.assertIn("Which Grants flow", chat.turn("test this flow"))
        self.assertEqual(len(transport.requests), 2)

    def test_unknown_id_and_redaction(self):
        runner = FakeRunner()
        runner.run_suite("auth.login.valid")
        runner.calls.clear()
        reply = '{"action":"run","suite_ids":["project.edit.rename","made.up"],"unmatched":[]}'
        transport = FakeTransport(model_reply(reply))
        model = ModelClient({"GEMMA_CHAT_URL": "https://model.example.test/v1/chat/completions"}, transport)
        chat = Chat(Catalog(), runner, model, {"GRANTS_PASSWORD": "private-password"})
        chat.last_runs = ["1"]
        self.assertIn("Unknown suite ID", chat.turn("test login private-password qa@example.test"))
        self.assertEqual(runner.calls, [])
        for request in transport.requests:
            for private in [b"private-password", b"qa@example.test", b"private-client-name", b"tests.ProjectTest"]:
                self.assertNotIn(private, request.data)

    def test_explicit_commands_work_without_model(self):
        chat = Chat(Catalog(), FakeRunner(), None)
        self.assertIn("project.edit.rename", chat.turn("/list"))
        self.assertIn("FAILED", chat.turn("/run project.edit.rename"))


class RunnerTests(unittest.TestCase):
    def test_runner_uses_bundled_java_project_by_default(self):
        project = Path(__file__).resolve().parents[2] / "Grants-Automation-agent"
        self.assertEqual(Runner(Catalog(), {}).repo, project)
        self.assertTrue((project / "pom.xml").is_file())

    def test_browser_is_visible_for_agent_runs_even_with_headless_override(self):
        suite = {"id": "demo.check", "class": "tests.HomeTest", "method": "loadHome", "invocations": 1}
        for configured in (None, "true"):
            with self.subTest(configured=configured), tempfile.TemporaryDirectory() as temp:
                env = {"GRANTS_URL": "https://qa.example.test"}
                if configured is not None:
                    env["GRANTS_HEADLESS"] = configured
                runner = Runner(Catalog(), env, Path(temp))
                folder = Path(temp) / "run"
                folder.mkdir()
                process = MagicMock()
                process.wait.return_value = 0
                with patch("qa_agent.runner.stage_checkout"), \
                        patch("qa_agent.runner.subprocess.Popen", return_value=process) as launch, \
                        patch("qa_agent.runner.read_report", return_value={"outcome": "passed"}):
                    runner._execute(suite, "tests.HomeTest#loadHome", folder)
                self.assertIn("-Dqa.headless=false", launch.call_args.args[0])


class ReportTests(unittest.TestCase):
    def test_sample_name_requires_confirmed_client_cleanup(self):
        storage = Path(self.temp.name) / "storage"
        runner = Runner(Catalog(), {}, storage)
        run_id = "a" * 32
        run = storage / "runs" / run_id
        reports = run / "surefire"
        reports.mkdir(parents=True)
        (run / "result.json").write_text('{"suite_id":"client.create.saved","outcome":"passed"}')
        xml = reports / "testng-results.xml"
        template = ('<testng-results><suite><test><class name="tests.ClientsTest">'
                    '<test-method name="removeCreatedClient" is-config="true" status="{}"/>'
                    '</class></test></suite></testng-results>')
        xml.write_text(template.format("FAIL"))
        self.assertNotIn("sample_client", runner.get_run_result(run_id))
        xml.write_text(template.format("PASS"))
        self.assertEqual(runner.get_run_result(run_id)["sample_client"], "QA Demo Client aaaaaaaaaaaa")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "testng-results.xml"
        self.suite = Catalog().require("project.create.uei")

    def report(self, methods, exit_code=0):
        self.path.write_text(f'<testng-results><suite><test><class name="tests.ProjectTest">{methods}'
                             '</class></test></suite></testng-results>')
        return read_report(self.path, self.suite, exit_code)

    def test_report_counts_and_failure(self):
        passed = '<test-method name="rejectsMalformedUei" status="PASS"/>'
        failed = ('<test-method name="rejectsMalformedUei" status="FAIL">'
                  '<exception class="java.lang.AssertionError"><message>private</message></exception></test-method>')
        self.assertEqual(self.report(passed * 2)["outcome"], "passed")
        mixed = self.report(passed + failed, exit_code=1)
        self.assertEqual(mixed["outcome"], "failed")
        self.assertEqual(mixed["counts"], {"passed": 1, "failed": 1, "skipped": 0})
        self.assertNotIn("private", str(mixed))
        self.assertEqual(self.report(passed + passed.replace("PASS", "SKIP"))["outcome"], "skipped")
        self.assertEqual(self.report(passed.replace("rejectsMalformedUei", "other"))["outcome"], "blocked")
        self.assertEqual(self.report(passed * 2, exit_code=1)["outcome"], "blocked")

    def test_forgot_password_report_uses_existing_test_method(self):
        suite = Catalog().require("auth.login.forgot")
        self.path.write_text(
            '<testng-results><suite><test><class name="tests.LoginTest">'
            '<test-method name="openforgotPassword" status="PASS"/>'
            '</class></test></suite></testng-results>'
        )
        self.assertEqual(read_report(self.path, suite, 0)["outcome"], "passed")

    def test_missing_report_and_failed_config(self):
        self.assertEqual(read_report(self.path, self.suite, 1)["outcome"], "blocked")
        setup = '<test-method name="loadAuthenticatedState" is-config="true" status="FAIL"/>'
        self.assertEqual(self.report(setup, exit_code=1)["stage"], "authentication")

    def test_fresh_blocked_run_does_not_reuse_old_result(self):
        storage = Path(self.temp.name) / "storage"
        runner = Runner(Catalog(), {}, storage)
        run_id = runner.run_suite("project.create.uei")
        (storage / "runs" / run_id / "result.json").write_text('{"outcome":"passed"}')
        blocked = runner.get_run_result(runner.run_suite("project.create.uei"))
        self.assertEqual(blocked["outcome"], "blocked")
        self.assertNotEqual(blocked["run_id"], run_id)
        with self.assertRaises(ValueError):
            runner.run_suite("bad.selector")


class PublicWebTests(unittest.TestCase):
    def test_signed_browser_history_survives_restart_without_falling_back(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Catalog()
            default = Runner(catalog, {"GRANTS_URL": "https://qa.example.test"}, Path(temp))
            app = WebApp(catalog, default)
            app.persist_browser_key()
            first, token = app.browser_session(None)
            first.use_personal("owner@example.test", "example")
            first.expire_auth()
            restarted = WebApp(catalog, default)
            restarted.persist_browser_key()
            second, replacement = restarted.browser_session(token)
            self.assertIsNone(replacement)
            self.assertEqual(second.browser_id, first.browser_id)
            self.assertTrue(second.needs_personal_login)
            with self.assertRaisesRegex(ValueError, "Sign in again"):
                second.turn("/run client.list.opens")
            second.use_default()
            self.assertFalse(second.needs_personal_login)

    def test_kept_registry_requires_matching_authenticated_account(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Catalog()
            origin = "https://qa.example.test"
            first = Runner(catalog, {"GRANTS_URL": origin, "GRANTS_EMAIL": "owner@example.test"}, Path(temp))
            auth = first.saved_auth_path()
            auth.parent.mkdir()
            auth.write_text("{}")
            import hashlib
            identity = hashlib.sha256(f"{origin}\nowner@example.test".encode()).hexdigest()
            auth.with_suffix(".owner").write_text(first._auth_identity(identity, auth))
            ledger = first.retained_storage / identity
            ledger.mkdir(parents=True)
            (ledger / ("a" * 32 + ".kept")).touch()
            self.assertEqual(first.kept_clients(), ["QA Demo Client aaaaaaaaaaaa"])
            with self.assertRaisesRegex(ValueError, "outside"):
                first.delete_kept_client("an unrelated client")
            second = Runner(catalog, {"GRANTS_URL": origin, "GRANTS_EMAIL": "second@example.test"}, Path(temp))
            with self.assertRaisesRegex(ValueError, "Refresh"):
                second.kept_clients()
            auth.write_text('{"replaced":true}')
            with self.assertRaisesRegex(ValueError, "Refresh"):
                first.kept_clients()

    def test_browser_client_override_keeps_the_shared_configuration(self):
        catalog = Catalog()
        default = Runner(catalog, {"GRANTS_TEST_CLIENT": "Shared QA"})
        app = WebApp(catalog, default)
        first, _ = app.browser_session(None)
        second, _ = app.browser_session(None)
        first.use_client("Personal QA")
        self.assertEqual(first.runner.environment()["GRANTS_TEST_CLIENT"], "Personal QA")
        self.assertEqual(second.runner.environment()["GRANTS_TEST_CLIENT"], "Shared QA")
        first.use_client("")
        self.assertEqual(first.runner.environment()["GRANTS_TEST_CLIENT"], "Shared QA")

    def test_proof_accepts_only_catalog_screenshot_from_passing_run(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Catalog()
            runner = Runner(catalog, {}, Path(temp))
            app = WebApp(catalog, runner)
            run_id = "a" * 32
            folder = runner.storage / "runs" / run_id / "proof"
            folder.mkdir(parents=True)
            proof = folder / "client-created.jpg"
            proof.touch()
            result = {"suite_id": "client.create.saved", "proof": proof.name, "outcome": "passed"}
            self.assertEqual(app.proof(runner, run_id, result), proof.resolve())
            self.assertIsNone(app.proof(runner, run_id, result | {"outcome": "failed"}))
            self.assertIsNone(app.proof(runner, run_id, result | {"proof": "maven.log"}))

    def test_personal_account_is_scoped_to_its_browser(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Catalog()
            default = Runner(catalog, {"GRANTS_URL": "https://qa.example.test",
                                       "GRANTS_EMAIL": "default@example.test", "GRANTS_PASSWORD": "default"},
                             Path(temp))
            app = WebApp(catalog, default)
            first, token = app.browser_session(None)
            second, _ = app.browser_session(None)
            self.addCleanup(first.use_default)
            first.use_personal("personal@example.test", "personal")
            with patch.object(app.model, "_request", side_effect=ProviderError("offline")):
                personal_state = app.state(first)
                configured_state = app.state(second)
            self.assertEqual(personal_state["account_email"], "personal@example.test")
            self.assertEqual(configured_state["account_email"], "default@example.test")
            self.assertIs(app.browser_session(token)[0], first)
            self.assertEqual(first.runner.environment()["GRANTS_EMAIL"], "personal@example.test")
            self.assertEqual(second.runner.environment()["GRANTS_EMAIL"], "default@example.test")
            self.assertNotEqual(first.runner.saved_auth_path(), second.runner.saved_auth_path())
            folder = first.runner.storage
            first.use_default()
            self.assertFalse(folder.exists())
            self.assertIs(first.runner, default)

    def test_public_origin_requires_owner_only_credentials(self):
        env = {"QA_WEB_PUBLIC_ORIGIN": "https://grants.example.test"}
        with self.assertRaisesRegex(ValueError, "QA_WEB_AUTH_FILE"):
            WebAccess(env)
        with tempfile.TemporaryDirectory() as temp:
            credential = Path(temp) / "access"
            credential.write_text("developer:example")
            credential.chmod(0o644)
            env["QA_WEB_AUTH_FILE"] = str(credential)
            with self.assertRaisesRegex(ValueError, "owner"):
                WebAccess(env)
            credential.chmod(0o600)
            shared = WebAccess(env)
            self.assertEqual(shared.host, "grants.example.test")
            self.assertTrue(shared.authorization.startswith(b"Basic "))
            self.assertFalse(shared.forward_model)

    def test_runner_reads_private_settings_without_changing_model_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            settings = Path(temp) / "runner.env"
            settings.write_text("GRANTS_URL=https://qa.example.test\nGRANTS_TEST_CLIENT=QA Team\n"
                                "GRANTS_EMAIL=qa@example.test\nGRANTS_PASSWORD=example=with spaces\n")
            settings.chmod(0o600)
            model_environment = {"QA_RUNNER_ENV_FILE": str(settings)}
            runner = Runner(Catalog(), model_environment)
            self.assertNotIn("GRANTS_PASSWORD", model_environment)
            self.assertEqual(runner.environment()["GRANTS_PASSWORD"], "example=with spaces")
            settings.write_text("GEMMA_CHAT_URL=https://unexpected.test/v1/chat/completions\n")
            with self.assertRaisesRegex(ValueError, "documented"):
                runner.environment()
