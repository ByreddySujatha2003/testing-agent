import hashlib
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.chat import Chat, client_creation_approach, project_creation_request
from qa_agent.model_client import ModelClient, ProviderError
from qa_agent.results import read_report
from qa_agent.runner import Runner
from qa_agent.web import Handler, WebAccess, WebApp
from qa_agent.workspace import stage_checkout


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

    def test_open_forgot_password_belongs_to_sign_in(self):
        catalog = Catalog()
        checks = catalog.list_checks()
        opener = next(suite for suite in checks if suite["id"] == "auth.login.forgot")
        self.assertEqual(opener["area"], "Sign-in")
        self.assertFalse(any(suite["area"] == "Forgot Password" for suite in checks))
        self.assertEqual(catalog.require("recovery.email.required")["method"], "withoutEmail")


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
    def test_open_profile_requests_run_the_editor_check_without_the_model(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None)
        for request in ("Open profile in Grants", "Can you open my profile?", "/run profile.details.edit"):
            chat.turn(request)
        self.assertEqual(runner.calls, [("profile.details.edit", None)] * 3)

    def test_profile_update_requests_run_the_automated_check(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None)
        for request in ("Update profile", "Test profile phone update", "Can you test update profile details?",
                        "Run the profile update suite"):
            chat.turn(request)
        self.assertEqual(runner.calls, [("profile.phone.update", None)] * 4)

    def test_project_validation_request_does_not_open_the_creation_flow(self):
        runner = FakeRunner()
        chat = Chat(Catalog(), runner, model=None, include_evidence=False, browser_id="test-browser")
        self.assertTrue(project_creation_request("Create a project"))
        self.assertFalse(project_creation_request("Check create project field validations"))
        self.assertIn("Check create project field validations", chat.turn("Check create project field validations"))
        self.assertEqual(runner.calls, [("project.create.required", None)])

    def test_browser_lists_one_client_creation_check(self):
        catalog = Catalog()
        checks = {check["id"]: check for check in catalog.list_checks()}
        self.assertEqual(checks["client.create.named"]["title"], "Create a client")
        self.assertNotIn("client.create.saved", checks)
        self.assertNotIn("client.create.keep", checks)
        listing = Chat(catalog, FakeRunner(), None, include_evidence=False).turn("/list")
        self.assertIn("Create a client", listing)
        self.assertNotIn("Test client creation and clean up", listing)
        self.assertNotIn("Create and keep a sample client", listing)

    def test_plain_create_requests_require_the_client_details(self):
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
    def test_manual_client_fields_require_presence_and_preserve_text(self):
        fields = {"name": "Fixture Client", "organization": "Community 17?", "address": "Unit 2 / East",
                  "city": "Custom City 77", "state": "Region 9 - North", "zip": "A7-B 22"}
        self.assertEqual(Runner._validated_client_fields(fields), fields | {"description": ""})
        description = "First line\nSecond line"
        self.assertEqual(Runner._validated_client_fields(fields | {"description": description})["description"], description)
        for field in fields:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Enter the"):
                Runner._validated_client_fields(fields | {field: "   "})

    def test_auto_generated_client_details_meet_form_requirements(self):
        runner = Runner(Catalog(), {})
        first = runner._generated_client_fields("000000000001")
        second = runner._generated_client_fields("000000000002")
        for field in ("name", "organization", "address", "description"):
            self.assertTrue(first[field].strip())
            self.assertNotEqual(first[field], second[field])
        self.assertEqual((second["city"], second["state"], second["zip"]), ("Boston", "MA", "02108"))
        self.assertEqual(first["name"], "QA Client 1001")

    def test_project_fields_follow_grants_format_and_date_rules(self):
        options = {"first_year": 2000, "last_year": 2050, "statuses": [{"value": "41", "label": "Applied"}]}
        valid = {"name": "Project", "description": "Example", "award_id": "QA-123" * 30,
                 "uei": "ABCD12345678", "start": "2026-12-10", "end": "2026-12-12",
                 "award_received": "2026-12-12", "status": "41"}
        self.assertEqual(Runner._validated_project_fields(valid, options), valid | {"clearance": ""})
        for key, value in (("uei", "abcd12345678"), ("uei", "ABCD1234567"),
                           ("award_id", "QA_123"), ("award_id", "qa-123"), ("end", "2026-12-10"),
                           ("award_received", "2026-12-09"), ("award_received", "2026-12-13"), ("status", "99")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                Runner._validated_project_fields(valid | {key: value}, options)
        generated = Runner.generated_project_fields(options)
        self.assertEqual(Runner._validated_project_fields(generated, options), generated)
        self.assertRegex(generated["name"], r"^QA Project [0-9]{4}$")

    def test_client_picker_requires_data_from_the_runner(self):
        with tempfile.TemporaryDirectory() as temp:
            runner = Runner(Catalog(), {}, Path(temp))
            with patch.object(runner, "_execute", return_value={"outcome": "passed", "detail": "Loaded."}):
                result = runner.list_selectable_clients("test-browser")
            self.assertEqual(result["outcome"], "blocked")
            self.assertIn("client list could not be read", result["detail"])

    def test_update_accepts_generated_style_client_names(self):
        runner = Runner(Catalog(), {})
        baseline = {"name": "QA Client 2052", "organization": "Organization", "address": "123 Main Street",
                    "city": "Madison", "state": "WI", "zip": "53701", "description": ""}
        with patch.object(runner, "_run") as run:
            runner.update_client(baseline["name"], baseline | {"name": "QA Client 4827"}, baseline, "test-browser")
        self.assertEqual(run.call_args.kwargs["client_fields"]["name"], "QA Client 4827")

    def test_sign_out_uses_and_clears_the_saved_session_for_the_selected_account(self):
        with tempfile.TemporaryDirectory() as temp:
            env = {"GRANTS_URL": "https://qa.example.test", "GRANTS_EMAIL": "qa@example.test",
                   "GRANTS_PASSWORD": "fixture-password"}
            catalog = Catalog()
            runner = Runner(catalog, env, Path(temp))
            suite = catalog.require("dashboard.session.logout")
            auth = runner.saved_auth_path()
            auth.parent.mkdir()
            auth.write_text('{"cookies":[],"origins":[]}')
            identity = hashlib.sha256(f'{env["GRANTS_URL"]}\n{env["GRANTS_EMAIL"]}'.encode()).hexdigest()
            auth.with_suffix(".owner").write_text(runner._auth_identity(identity, auth))
            folder = Path(temp) / "run"
            folder.mkdir()
            process = MagicMock()
            process.wait.return_value = 0
            def launch_snapshot(command, **kwargs):
                snapshot = next(arg.split("=", 1)[1] for arg in command if arg.startswith("-Dqa.auth.file="))
                self.assertNotEqual(Path(snapshot), auth)
                self.assertEqual(Path(snapshot).read_bytes(), auth.read_bytes())
                return process
            with patch("qa_agent.runner.stage_checkout"), \
                    patch("qa_agent.runner.subprocess.Popen", side_effect=launch_snapshot) as launch, \
                    patch("qa_agent.runner.read_report", return_value={"outcome": "passed"}):
                runner._execute(suite, "tests.DashboardTest#logOut", folder)
            self.assertNotIn("GRANTS_EMAIL", launch.call_args.kwargs["env"])
            self.assertNotIn("GRANTS_PASSWORD", launch.call_args.kwargs["env"])
            self.assertFalse(auth.exists())
            self.assertFalse(auth.with_suffix(".owner").exists())

    def test_authenticated_check_rejects_a_session_for_another_account(self):
        with tempfile.TemporaryDirectory() as temp:
            origin = "https://qa.example.test"
            runner = Runner(Catalog(), {"GRANTS_URL": origin, "GRANTS_EMAIL": "new@example.test"}, Path(temp))
            auth = runner.saved_auth_path()
            auth.parent.mkdir()
            auth.write_text('{"cookies":[],"origins":[]}')
            old_identity = hashlib.sha256(f"{origin}\nprevious@example.test".encode()).hexdigest()
            auth.with_suffix(".owner").write_text(runner._auth_identity(old_identity, auth))
            with patch("qa_agent.runner.stage_checkout") as stage:
                result = runner.get_run_result(runner.run_suite("profile.edit.cancel"))
            stage.assert_not_called()
            self.assertEqual(result["stage"], "authentication")
            self.assertIn("selected Grants account", result["detail"])

    def test_runner_uses_bundled_java_project_by_default(self):
        project = Path(__file__).resolve().parents[2] / "Grants-Automation-agent"
        self.assertEqual(Runner(Catalog(), {}).repo, project)
        self.assertTrue((project / "pom.xml").is_file())

    def test_open_profile_requires_the_selected_grants_session(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Catalog()
            runner = Runner(catalog, {"GRANTS_URL": "https://qa.example.test"}, Path(temp))
            with patch("qa_agent.runner.stage_checkout") as stage:
                result = runner.get_run_result(runner.run_suite("profile.details.edit"))
            stage.assert_not_called()
            self.assertIn("Switch account", result["detail"])

    def test_staged_browser_launch_uses_client_cancel_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            stage_checkout(Runner(Catalog(), {}).repo, workspace)
            source = (workspace / "src/test/java/base/BaseTest.java").read_text()
            self.assertIn('Boolean.getBoolean("qa.client.cancel.visible")', source)
            self.assertIn(".setHeadless(!watchCancel)", source)
            self.assertNotIn(".setHeadless(false)", source)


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
    def test_client_form_survives_restart_and_submits_only_once_for_its_browser_and_account(self):
        handler = object.__new__(Handler)
        catalog = Catalog()
        env = {"GRANTS_URL": "https://qa.example.test", "GRANTS_EMAIL": "dev@example.test"}
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            original = WebApp(catalog, Runner(catalog, env, storage))
            original.persist_browser_key()
            session, cookie = original.browser_session(None)
            choice = handler._client_request(session, "Create a client")
            self.assertEqual(choice["reply"], "How would you like to fill the client details?")
            self.assertNotIn("client_form", choice)
            form = handler._client_request(session, "I want to give my own inputs")
            payload = {"form_id": form["client_form"], "name": "River Valley"}

            restarted = WebApp(catalog, Runner(catalog, env, storage))
            restarted.persist_browser_key()
            resumed, _ = restarted.browser_session(cookie)
            resumed.runner.create_named_client = MagicMock(return_value="a" * 32)
            resumed.chat.get_result = MagicMock(return_value={"outcome": "passed"})
            resumed.chat.command = MagicMock(return_value="Passed · Create a client")
            self.assertTrue(handler._submit_client_form(resumed, payload)["client_created"])
            self.assertTrue(handler._submit_client_form(resumed, payload)["client_created"])
            resumed.runner.create_named_client.assert_called_once_with(payload, resumed.browser_id)
            another_browser, _ = restarted.browser_session(None)
            with self.assertRaisesRegex(ValueError, "different account"):
                handler._submit_client_form(another_browser, payload)
            resumed.runner.base_env = env | {"GRANTS_EMAIL": "another@example.test"}
            with self.assertRaisesRegex(ValueError, "different account"):
                handler._submit_client_form(resumed, payload)

    def test_client_creation_uses_sample_only_after_an_explicit_auto_choice(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_action = None
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        session.turn.return_value = "Passed · Create and keep a sample client"
        session.client_choice = None
        choices = handler._client_request(session, "Create client")
        ambiguous = handler._client_request(session, "yes")
        self.assertEqual(ambiguous["client_choice"], choices["client_choice"])
        session.turn.assert_not_called()
        saved = handler._client_request(session, "Please generate the values for me", choices["client_choice"])
        self.assertTrue(saved["client_choice_resolved"])
        session.turn.assert_called_once_with("/run client.create.keep")
        with self.assertRaisesRegex(ValueError, "start a new request"):
            handler._client_request(session, "Auto-generate values", choices["client_choice"])

    def test_client_creation_prefills_custom_details_for_review(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_choice = None
        session.client_action = None
        session.app.browser_key = b"client-form-test"
        session.browser_id = "test-browser"
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        handler._client_request(session, "Create a client named River Valley")
        form = handler._client_request(session, "Enter my details")
        self.assertEqual(form["client_form_values"], {"name": "River Valley"})
        session.runner.create_named_client.assert_not_called()

    def test_multiple_clients_require_a_selection_and_matching_confirmation(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_action = None
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        session.runner.list_selectable_clients.return_value = {"outcome": "passed", "client_candidates": [
            {"name": "River Valley", "can_delete": True, "can_rename": True},
            {"name": "Hilltop", "can_delete": True, "can_rename": True},
            {"name": "Has Projects", "can_delete": True, "can_rename": True, "project_count": 2},
        ]}
        question = handler._client_request(session, "/run client.delete.named")["client_action"]
        self.assertTrue(question["multiple"])
        self.assertEqual(question["clients"][0], {"name": "Has Projects", "reason": "", "note": "2 projects"})
        rejected = handler._client_request(session, "Choose clients", action_token=question["token"],
                                           client_names=["River Valley", "Different Account Client"])
        confirm = handler._client_request(session, "Choose clients", action_token=rejected["client_action"]["token"],
                                          client_names=["River Valley", "Has Projects"])
        self.assertIn("Confirm deletion of 2 selected clients", confirm["reply"])
        self.assertIn("Has Projects · 2 projects", confirm["reply"])
        self.assertIn("Deletion is permanent", confirm["reply"])
        confirmation = handler._client_request(session, "Confirm delete Another Client")
        self.assertIn("Confirm deletion of 2 selected clients", confirmation["reply"])
        session.runner.delete_selected_clients.assert_not_called()
        handler._client_request(session, "Confirm deletion", action_token=confirmation["client_action"]["token"])
        session.runner.list_selectable_clients.assert_called_once_with(session.browser_id)
        session.runner.delete_selected_clients.assert_called_once_with(["River Valley", "Has Projects"], session.browser_id)
        self.assertIsNone(session.client_action)

    def test_client_edit_loads_one_record_and_saves_only_after_form_submission(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_action = None
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        session.runner.list_selectable_clients.return_value = {"outcome": "passed", "client_candidates": [
            {"name": "River Valley", "can_delete": True, "can_rename": True},
            {"name": "Hilltop", "can_delete": True, "can_rename": True},
        ]}
        values = {"name": "River Valley", "organization": "River Org", "address": "123 Main Street",
                  "city": "Madison", "state": "WI", "zip": "53701", "description": "Existing details"}
        session.runner.client_edit_details.return_value = {"outcome": "passed", "client_details": values}
        session.chat.get_result.return_value = {"outcome": "passed"}
        action = handler._client_request(session, "/run client.edit.name")["client_action"]
        self.assertFalse(action["multiple"])
        self.assertEqual([option["name"] for option in action["clients"]], ["Hilltop", "River Valley"])
        wrong = handler._client_request(session, "Choose clients", action_token=action["token"],
                                        client_names=["Hilltop", "River Valley"])
        session.runner.client_edit_details.assert_not_called()
        edit = handler._client_request(session, "Choose clients", action_token=wrong["client_action"]["token"],
                                       client_names=["River Valley"])["client_edit_form"]
        self.assertEqual(edit["values"], values)
        session.runner.client_edit_details.assert_called_once_with("River Valley", session.browser_id)
        session.runner.update_client.assert_not_called()
        submitted = values | {"form_id": edit["token"], "city": "Milwaukee", "description": ""}
        self.assertTrue(handler._submit_client_edit(session, submitted)["client_edit_closed"])
        session.runner.update_client.assert_called_once_with("River Valley", submitted, values, session.browser_id)
        with self.assertRaisesRegex(ValueError, "Open Edit a client again"):
            handler._submit_client_edit(session, submitted)

    def test_project_edit_selects_one_project_belonging_to_the_chosen_client(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_action = None
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        session.runner.list_selectable_clients.return_value = {"outcome": "passed", "client_candidates": [
            {"name": "River Valley", "can_delete": True, "can_rename": True},
            {"name": "Hilltop", "can_delete": True, "can_rename": True},
        ]}
        session.runner.list_projects.return_value = {"outcome": "passed", "project_candidates": [
            {"name": "River Grant", "can_edit": True}, {"name": "Trail Grant", "can_edit": True},
        ]}
        details = {"values": {"name": "River Grant", "description": "Existing description"},
                   "first_year": 2020, "last_year": 2035, "statuses": [{"value": "41", "label": "Applied"}]}
        session.runner.project_edit_details.return_value = {"outcome": "passed", "project_edit_details": details}
        session.chat.get_result.return_value = {"outcome": "passed"}
        clients = handler._client_request(session, "Edit project details")["client_action"]
        projects = handler._client_request(session, "Choose clients", action_token=clients["token"],
                                           client_names=["River Valley"])["client_action"]
        self.assertEqual([item["name"] for item in projects["projects"]], ["River Grant", "Trail Grant"])
        session.runner.list_projects.assert_called_once_with("River Valley", session.browser_id)
        rejected = handler._client_request(session, "Choose project", action_token=projects["token"],
                                           project_names=["Different Client Grant"])
        session.runner.project_edit_details.assert_not_called()
        form = handler._client_request(session, "Choose project", action_token=rejected["client_action"]["token"],
                                       project_names=["River Grant"])["project_edit_form"]
        self.assertEqual(form["values"], details["values"])
        session.runner.update_project.assert_not_called()
        session.runner.project_edit_details.assert_called_once_with("River Valley", "River Grant", session.browser_id)
        submitted = {"form_id": form["token"], "name": "Updated River Grant"}
        self.assertTrue(handler._submit_project_edit(session, submitted)["project_edit_closed"])
        session.runner.update_project.assert_called_once_with("River Valley", "River Grant", submitted, details,
                                                             session.browser_id)

    def test_kept_client_shortcut_uses_normal_delete_confirmation(self):
        handler = object.__new__(Handler)
        session = MagicMock()
        session.client_action = None
        session.runner._origin.return_value = "https://qa.example.test"
        session.runner.environment.return_value = {"GRANTS_EMAIL": "dev@example.test"}
        session.runner.list_selectable_clients.return_value = {"outcome": "passed", "client_candidates": [
            {"name": "QA Client 4827", "can_delete": True, "can_rename": True, "project_count": 2},
        ]}
        for command in ("/delete-kept QA Client 4827", "Delete QA Client 4827"):
            with self.subTest(command=command):
                prompt = handler._client_request(session, command)
                self.assertIn("QA Client 4827 · 2 projects", prompt["reply"])
                self.assertEqual(session.client_action["phase"], "confirm")
        session.runner.delete_selected_clients.assert_not_called()
        session.runner.delete_kept_client.assert_not_called()

    def test_parallel_matching_sign_ins_share_only_the_account_authentication(self):
        with tempfile.TemporaryDirectory() as temp:
            origin = "https://qa.example.test"
            email = "shared@example.test"
            env = {"GRANTS_URL": origin, "GRANTS_EMAIL": email, "GRANTS_PASSWORD": "fixture-password"}
            app = WebApp(Catalog(), Runner(Catalog(), env, Path(temp)))
            first, _ = app.browser_session(None)
            second, _ = app.browser_session(None)
            wrong, _ = app.browser_session(None)
            first.use_personal(email, "fixture-password")
            wrong.use_personal(email, "wrong-password")
            started = Event()
            release = Event()

            def authenticate(runner, suite, *args):
                self.assertEqual(suite["id"], "auth.setup")
                if runner.environment()["GRANTS_PASSWORD"] != "fixture-password":
                    return {"outcome": "failed", "stage": "assertion", "detail": "Sign-in rejected."}
                started.set()
                self.assertTrue(release.wait(2))
                auth = runner.saved_auth_path()
                auth.parent.mkdir(parents=True, exist_ok=True)
                auth.write_text('{"cookies":[],"origins":[]}')
                identity = hashlib.sha256(f"{origin}\n{email}".encode()).hexdigest()
                auth.with_suffix(".owner").write_text(runner._auth_identity(identity, auth))
                return {"outcome": "passed", "stage": "complete", "detail": "Signed in."}

            with patch.object(Runner, "_execute", autospec=True, side_effect=authenticate) as execute:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first_result = pool.submit(first.sign_in)
                    self.assertTrue(started.wait(2))
                    second_result = pool.submit(second.sign_in)
                    release.set()
                    self.assertIn("Passed", first_result.result(timeout=2))
                    self.assertIn("Reused", second_result.result(timeout=2))
                self.assertEqual(execute.call_count, 1)
                self.assertIn("Sign-in rejected", wrong.sign_in())
            self.assertEqual(first.runner.saved_auth_path(), second.runner.saved_auth_path())
            self.assertFalse(wrong.runner.has_saved_auth())
            self.assertTrue(app.state(first)["runs"])
            self.assertEqual(app.state(second)["runs"], [])

    def test_profile_checks_reuse_the_current_grants_account(self):
        with tempfile.TemporaryDirectory() as temp:
            origin = "https://qa.example.test"
            catalog = Catalog()
            default = Runner(catalog, {"GRANTS_URL": origin, "GRANTS_EMAIL": "shared@example.test",
                                       "GRANTS_PASSWORD": "shared-password"}, Path(temp))
            browser, _ = WebApp(catalog, default).browser_session(None)

            def save_session(runner, email):
                auth = runner.saved_auth_path()
                auth.parent.mkdir(parents=True, exist_ok=True)
                auth.write_text(json.dumps({"account": email}))
                identity = hashlib.sha256(f"{origin}\n{email}".encode()).hexdigest()
                auth.with_suffix(".owner").write_text(runner._auth_identity(identity, auth))
                return auth

            shared_auth = save_session(default, "shared@example.test")
            process = MagicMock()
            process.wait.return_value = 0
            snapshots = []
            def launch_snapshot(command, **kwargs):
                snapshot = next(arg.split("=", 1)[1] for arg in command if arg.startswith("-Dqa.auth.file="))
                snapshots.append(Path(snapshot).read_bytes())
                return process
            with patch("qa_agent.runner.stage_checkout"), \
                    patch("qa_agent.runner.subprocess.Popen", side_effect=launch_snapshot) as launch, \
                    patch("qa_agent.runner.read_report", return_value={"outcome": "passed", "detail": "Saved."}):
                self.assertIn("Passed · Update profile", browser.turn("Update profile"))
                self.assertEqual(snapshots[-1], shared_auth.read_bytes())

                launch.reset_mock()
                browser.use_personal("developer@example.test", "personal-password")
                self.assertIn("No saved login", browser.turn("Update profile"))
                launch.assert_not_called()
                personal_auth = save_session(browser.runner, "developer@example.test")
                self.assertIn("Passed · Update profile", browser.turn("Update profile"))
                self.assertNotEqual(shared_auth, personal_auth)
                self.assertEqual(snapshots[-1], personal_auth.read_bytes())
                self.assertNotIn("GRANTS_EMAIL", launch.call_args.kwargs["env"])
                self.assertNotIn("GRANTS_PASSWORD", launch.call_args.kwargs["env"])
            browser.expire_auth()
            with self.assertRaisesRegex(ValueError, "Switch account"):
                browser.turn("Update profile")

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
            (ledger / ("b" * 32 + ".kept")).write_text("QA Client 4827")
            self.assertEqual(first.kept_clients(), ["QA Demo Client aaaaaaaaaaaa", "QA Client 4827"])
            with patch.object(first, "_run") as run:
                first.delete_kept_client("qa client 4827")
                self.assertEqual(run.call_args.kwargs["sample_target"], "QA Client 4827")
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
            self.assertEqual(first.runner.auth_storage, default.auth_storage)
            self.assertNotEqual(first.runner.storage, second.runner.storage)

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
