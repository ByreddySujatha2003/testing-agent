import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.runner import Runner
from qa_agent.workspace import UNAUTHENTICATED_TESTS, stage_checkout


class AuthIsolationTests(unittest.TestCase):
    def test_auth_entry_checks_never_access_saved_sessions_even_with_wrong_auth_metadata(self):
        catalog = Catalog()
        suites = [suite for suite in catalog.suites.values() if suite["class"] in UNAUTHENTICATED_TESTS]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runner = Runner(catalog, {"GRANTS_EMAIL": "selected@example.test", "GRANTS_PASSWORD": "selected-secret"}, root)
            process = MagicMock()
            process.wait.return_value = 0
            launches = []

            def launch(command, **kwargs):
                launches.append((command, kwargs["env"]))
                return process

            with patch.object(runner, "saved_auth_path", side_effect=AssertionError("Authentication cache accessed")), \
                    patch("qa_agent.runner.stage_checkout"), \
                    patch("qa_agent.runner.subprocess.Popen", side_effect=launch), \
                    patch("qa_agent.runner.read_report", return_value={"outcome": "passed"}):
                for index, suite in enumerate(suites):
                    run_folder = root / str(index)
                    run_folder.mkdir()
                    suite = suite | {"auth": "session", "manual": ""}
                    with self.subTest(suite=suite["id"]):
                        result = runner._execute(suite, f'{suite["class"]}#{suite["method"]}', run_folder)
                        self.assertEqual(result["outcome"], "passed")
                        command, env = launches[-1]
                        self.assertFalse(any(arg.startswith(("-Dqa.auth.file=", "-Dqa.auth.output=")) for arg in command))
                        self.assertEqual(env.get("GRANTS_EMAIL"), "selected@example.test" if suite["id"] == "auth.login.valid" else None)
                        self.assertEqual(env.get("GRANTS_PASSWORD"), "selected-secret" if suite["id"] == "auth.login.valid" else None)
            self.assertEqual(len(launches), len(suites))

    def test_staging_rejects_authenticated_inheritance_and_extra_setup_in_auth_entry_classes(self):
        original = Runner(Catalog(), {}).repo
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            repo = root / "repo"
            repo.mkdir()
            shutil.copy2(original / "pom.xml", repo / "pom.xml")
            shutil.copytree(original / "src", repo / "src")
            for index, name in enumerate(("LoginTest", "ForgotTest")):
                file = repo / f"src/test/java/tests/{name}.java"
                baseline = file.read_text()
                variants = (baseline.replace("extends BaseTest", "extends base.AuthenticatedBaseTest"),
                            baseline[:baseline.rindex("}")] + "\n@org.testng.annotations.BeforeMethod public void extraSetup() {}\n}")
                for variant, source in enumerate(variants):
                    file.write_text(source)
                    workspace = root / f"stage-{index}-{variant}"
                    workspace.mkdir()
                    with self.subTest(test_class=name, variant=variant), self.assertRaisesRegex(ValueError, "without authentication setup hooks"):
                        stage_checkout(repo, workspace)
                file.write_text(baseline)

    def test_old_sign_in_failures_do_not_display_a_success_assertion(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            run_id = "a" * 32
            run = root / "runs" / run_id
            run.mkdir(parents=True)
            (run / "result.json").write_text(json.dumps({
                "suite_id": "auth.login.valid", "outcome": "failed", "steps": [],
                "detail": "Valid sign-in reaches the authenticated dashboard",
            }))
            result = Runner(Catalog(), {}, root).get_run_result(run_id)
            self.assertEqual(result["detail"], "Grants did not complete sign-in with the selected credentials.")
