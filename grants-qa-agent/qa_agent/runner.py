import fcntl
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

from .results import read_report
from .workspace import stage_checkout

APP_ROOT = Path(__file__).resolve().parents[1]
APP_SETTINGS = {"GRANTS_URL", "GRANTS_EMAIL", "GRANTS_PASSWORD", "GRANTS_TEST_CLIENT"}
AUTH_SUITE = {
    "id": "auth.setup", "class": "tests.AuthSetup", "method": "saveLoginState",
    "invocations": 1, "verifies": "The selected Grants account signed in and its authenticated session was saved.",
    "assertion": "QA account reached the authenticated dashboard",
}
DELETE_KEPT_CLIENT = {
    "id": "client.delete.kept", "class": "tests.ClientsTest", "method": "deleteKeptClient",
    "invocations": 1, "auth": "session", "verifies": "The kept sample was removed and no longer appears.",
    "assertion": "The kept sample must be present once and have zero projects before it can be deleted.",
}
CREATE_NAMED_CLIENT = {
    "id": "client.create.named", "class": "tests.ClientsTest", "method": "createNamedClient",
    "invocations": 1, "auth": "session", "proof": "client-created.jpg",
    "verifies": "Grants saved the client and showed it again after reopening Manage Clients. The client was kept.",
    "assertion": "Grants did not confirm the new client. Check Manage Clients before submitting again.",
}
LOOK_UP_NAMED_CLIENT = {
    "id": "client.lookup.named", "class": "tests.ClientsTest", "method": "inspectNamedClient",
    "invocations": 1, "auth": "session", "proof": "client-before-delete.jpg",
    "verifies": "Grants showed one client with the exact name and zero projects. Review the screenshot before approving deletion.",
    "assertion": "The runner could not verify an exact empty client for deletion.",
}
DELETE_NAMED_CLIENT = {
    "id": "client.delete.named", "class": "tests.ClientsTest", "method": "deleteNamedClient",
    "invocations": 1, "auth": "session", "proof": "client-after-delete.jpg",
    "verifies": "Grants removed the confirmed client. It was absent after reopening Manage Clients.",
    "assertion": "The runner could not verify deletion. Check Manage Clients before trying again.",
}
NAMED_CLIENT_ACTIONS = {suite["id"]: suite for suite in (CREATE_NAMED_CLIENT, LOOK_UP_NAMED_CLIENT, DELETE_NAMED_CLIENT)}
CLIENT_NAME = re.compile(r"QA Demo Client ([0-9a-f]{12})", re.IGNORECASE)


class Runner:
    def __init__(self, catalog, env=None, storage=None, client_override=None, retained_storage=None, auth_storage=None):
        self.catalog = catalog
        self.base_env = os.environ if env is None else env
        self.storage = storage or APP_ROOT / "target" / "qa-agent"
        self.retained_storage = retained_storage or self.storage / "kept-clients"
        self.auth_storage = auth_storage or self.storage / "auth"
        self.client_override = client_override
        self.repo = Path(self.base_env.get("GRANTS_REPO") or Path.home() / "eclipse-workspace" / "Grants-Automation").expanduser()

    def environment(self):
        env = dict(self.base_env)
        if self.client_override:
            env["GRANTS_TEST_CLIENT"] = self.client_override
        settings_path = env.pop("QA_RUNNER_ENV_FILE", "").strip()
        if not settings_path:
            return env
        settings = Path(settings_path).expanduser()
        try:
            if settings.stat().st_mode & 0o077:
                raise ValueError("The QA runner settings file must be readable only by its owner.")
            lines = settings.read_text().splitlines()
        except OSError:
            raise ValueError("The QA runner settings file could not be read.") from None
        for line in lines:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, separator, value = line.partition("=")
            if not separator or key.strip() not in APP_SETTINGS:
                raise ValueError("The QA runner settings file accepts only documented GRANTS_* fields.")
            if value and not (key.strip() == "GRANTS_TEST_CLIENT" and self.client_override):
                env[key.strip()] = value
        return env

    def run_suite(self, suite_id, rerun_of=None):
        return self._run(self.catalog.require(suite_id), rerun_of)

    def refresh_auth(self):
        return self._run(AUTH_SUITE)

    def create_named_client(self, fields, browser_id=None):
        labels = {"name": "client name", "organization": "recipient organization",
                  "address": "street address", "location": "city, state and ZIP",
                  "description": "client description"}
        values = {}
        for field, label in labels.items():
            value = fields.get(field, "")
            limit = 500 if field == "description" else 200
            if (not isinstance(value, str) or len(value.strip()) > limit or
                    any(not character.isprintable() for character in value.strip())):
                raise ValueError(f"Enter a valid {label} of up to {limit} characters.")
            values[field] = value.strip()
            if not values[field] and field != "description":
                raise ValueError(f"Enter the {label}.")
        if CLIENT_NAME.fullmatch(values["name"]):
            raise ValueError("Choose a name outside the generated QA Demo Client names.")
        match = re.fullmatch(r"([^,]+),\s*([A-Za-z]{2})\s+([0-9]{5})", values["location"])
        if not match or not match[1].strip():
            raise ValueError("Enter city, two-letter state, and five-digit ZIP, for example Springfield, IL 62701.")
        values.update(city=match[1].strip(), state=match[2].upper(), zip=match[3])
        del values["location"]
        return self._run(CREATE_NAMED_CLIENT, client_fields=values, browser_id=browser_id)

    def check_named_client(self, name, browser_id, delete=False):
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 200 or not name.strip().isprintable():
            raise ValueError("Enter the exact Grants client name.")
        suite = DELETE_NAMED_CLIENT if delete else LOOK_UP_NAMED_CLIENT
        return self._run(suite, client_fields={"name": name.strip()}, browser_id=browser_id)

    def kept_clients(self):
        settings = self.environment()
        origin = self._origin(settings)
        folder = self._kept_directory(settings, origin, self.saved_auth_path(origin))
        return [f"QA Demo Client {path.stem[:12]}" for path in sorted(folder.glob("*.kept"))
                if re.fullmatch(r"[0-9a-f]{32}", path.stem)]

    def delete_kept_client(self, name):
        matches = self.kept_clients()
        if not name:
            if len(matches) != 1:
                raise ValueError("Choose the exact sample name from Kept clients." if matches else
                                 "This Grants account has no samples kept by the agent.")
            name = matches[0]
        selected = next((item for item in matches if item.casefold() == name.casefold()), None)
        if selected is None:
            raise ValueError("That name is outside the kept samples for this Grants account.")
        return self._run(DELETE_KEPT_CLIENT, sample_target=selected)

    def _kept_directory(self, settings, origin, auth_file):
        email = settings.get("GRANTS_EMAIL", "").strip().casefold()
        if not email:
            raise ValueError("Sign in with your Grants account or the configured QA account first.")
        identity = hashlib.sha256(f"{origin}\n{email}".encode()).hexdigest()
        try:
            signed_identity = auth_file.with_suffix(".owner").read_text().strip()
            expected = self._auth_identity(identity, auth_file)
        except OSError:
            signed_identity, expected = None, ""
        if signed_identity != expected:
            raise ValueError("Refresh Grants sign-in under Use my Grants account before keeping or deleting samples.")
        return self.retained_storage / identity

    @staticmethod
    def _auth_identity(identity, auth_file):
        return hashlib.sha256(identity.encode() + auth_file.read_bytes()).hexdigest()

    def saved_auth_path(self, origin=None):
        origin = self._origin() if origin is None else origin
        origin_id = hashlib.sha256(origin.encode()).hexdigest()[:20]
        return self.auth_storage / f"{origin_id}.json"

    def get_run_result(self, run_id):
        if not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise ValueError("Use a run ID issued by this agent.")
        path = self.storage / "runs" / run_id / "result.json"
        if not path.is_file():
            raise ValueError("No completed run was found for that ID.")
        result = json.loads(path.read_text())
        if "steps" not in result:
            result["steps"] = self._run_steps(path.parent, result)
        if result.get("suite_id") == "client.create.saved" and result.get("outcome") == "passed":
            try:
                report = ET.parse(path.parent / "surefire" / "testng-results.xml")
                cleanup = report.find(".//class[@name='tests.ClientsTest']/test-method"
                                      "[@name='removeCreatedClient'][@is-config='true'][@status='PASS']")
                if cleanup is not None:
                    result["sample_client"] = f"QA Demo Client {run_id[:12]}"
            except (OSError, ET.ParseError):
                pass
        return result

    def _run(self, suite, rerun_of=None, sample_target=None, client_fields=None, browser_id=None):
        run_id = uuid.uuid4().hex
        folder = self.storage / "runs" / run_id
        folder.mkdir(parents=True, mode=0o700)
        started = time.monotonic()
        selector = f'{suite["class"]}#{suite["method"]}'
        try:
            with (self.storage / "runner.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                outcome = self._execute(suite, selector, folder, sample_target, client_fields)
        except BlockingIOError:
            outcome = self._blocked("queue", "Another QA run is active. Try again once it finishes.")
        except ValueError as error:
            outcome = self._blocked("configuration", str(error))
        except FileNotFoundError:
            outcome = self._blocked("configuration", "The Grants-Automation sources or Maven executable could not be found.")
        except OSError:
            outcome = self._blocked("runner", "The runner could not start or access local run files.")
        proof = self._proof(folder, suite)
        result = {
            "run_id": run_id, "suite_id": suite["id"], "selector": selector,
            "expected_invocations": suite["invocations"],
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "counts": {"passed": 0, "failed": 0, "skipped": 0},
            "rerun_of": rerun_of,
            "evidence": self._evidence(folder),
            "proof": proof,
            "full_page_proof": bool(proof),
            "private": client_fields is not None,
            "browser_id": browser_id,
        } | outcome
        if client_fields is not None and result["outcome"] == "passed":
            result["client_name"] = client_fields["name"]
        result["steps"] = self._run_steps(folder, result)
        pending = folder / "result.tmp"
        pending.write_text(json.dumps(result, indent=2) + "\n")
        pending.replace(folder / "result.json")
        return run_id

    def _execute(self, suite, selector, folder, sample_target=None, client_fields=None):
        if suite.get("manual"):
            return self._blocked("prerequisite", suite["manual"])
        settings = self.environment()
        origin = self._origin(settings)
        client = settings.get("GRANTS_TEST_CLIENT", "").strip()
        project = suite["class"] == "tests.ProjectTest"
        needs_session = suite.get("auth") in {"session", "session-credentials"}
        refresh = suite["id"] == AUTH_SUITE["id"]
        if project and not client:
            return self._blocked("fixture", "Create a dedicated QA client in Grants, then enter its exact name under Account before running project checks.")
        needs_credentials = refresh or suite.get("auth") in {"credentials", "session-credentials"}
        if needs_credentials and not all(settings.get(name, "").strip() for name in ("GRANTS_EMAIL", "GRANTS_PASSWORD")):
            return self._blocked("credentials", "Set GRANTS_EMAIL and GRANTS_PASSWORD for the QA account.")

        auth_file = self.saved_auth_path(origin)
        auth_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if needs_session and not auth_file.is_file():
            return self._blocked("authentication", "No saved login exists for this QA origin. Run /auth first.")
        keep = suite["id"] == "client.create.keep"
        receipt = None
        if keep or sample_target:
            ledger = self._kept_directory(settings, origin, auth_file)
            if keep:
                ledger.mkdir(parents=True, exist_ok=True, mode=0o700)
                receipt = ledger / f"{folder.name}.kept"
            else:
                suffix = CLIENT_NAME.fullmatch(sample_target)[1].lower()
                matches = [path for path in ledger.glob(f"{suffix}*.kept")
                           if re.fullmatch(r"[0-9a-f]{32}", path.stem)]
                if len(matches) != 1:
                    return self._blocked("fixture", "This kept sample could not be matched uniquely.")
                receipt = matches[0]

        try:
            timeout = float(settings.get("GRANTS_RUN_TIMEOUT", "240"))
        except ValueError:
            timeout = 0
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Set GRANTS_RUN_TIMEOUT to a positive number of seconds.")
        headless = "false"

        reports = folder / "surefire"
        with tempfile.TemporaryDirectory(prefix="java-", dir=self.storage) as temp:
            workspace = Path(temp)
            stage_checkout(self.repo, workspace)
            active_auth = workspace / "new-state.json" if refresh else auth_file
            command = ["mvn"]
            if settings.get("GRANTS_MAVEN_OFFLINE", "").lower() == "true":
                command.append("-o")
            command += [
                f"-Dtest={selector}", f"-Dsurefire.reportsDirectory={reports}",
                f"-Dqa.extent.report={folder / 'ExtentReport.html'}",
                f"-Dqa.screenshot.dir={folder / 'screenshots'}",
                f"-Dqa.proof.dir={folder / 'proof'}",
                f"-Dqa.steps.file={folder / 'steps.txt'}",
                f"-Dqa.standard.proof={suite.get('standard_proof', '')}",
                f"-Dqa.auth.file={active_auth}", f"-Dqa.headless={headless}",
                f"-Dqa.run.id={folder.name[:12]}", "-Dsurefire.failIfNoSpecifiedTests=true",
            ]
            if project:
                command.append(f"-Dgrants.test.client={client}")
            if keep:
                command.append(f"-Dqa.keep.client.receipt={receipt}")
            if sample_target:
                command += [f"-Dqa.delete.client.receipt={receipt}", f"-Dqa.delete.client.suffix={suffix}"]
            command.append("test")
            exclusions = {"OPENAI_API_KEY", "OPENAI_MODEL", "GEMMA_CHAT_URL", "QA_MODEL_PROVIDER"}
            if not needs_credentials:
                exclusions.update({"GRANTS_EMAIL", "GRANTS_PASSWORD"})
            env = {key: value for key, value in settings.items() if key not in exclusions}
            env["GRANTS_URL"] = origin
            if client_fields is not None:
                env.update({f"QA_NEW_CLIENT_{field.upper()}": value for field, value in client_fields.items()})
            with (folder / "maven.log").open("wb") as log:
                process = subprocess.Popen(command, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    exit_code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    self._stop(process)
                    return self._blocked("timeout", f"The run exceeded its {timeout:g}-second deadline.")
                except KeyboardInterrupt:
                    self._stop(process)
                    return self._blocked("interrupted", "The tester stopped this run.")

            report = read_report(reports / "testng-results.xml", suite, exit_code)
            if refresh and report["outcome"] == "passed":
                if not active_auth.is_file():
                    return self._blocked("authentication", "Login passed and no saved state was generated.")
                active_auth.chmod(0o600)
                active_auth.replace(auth_file)
                identity = hashlib.sha256(f'{origin}\n{settings["GRANTS_EMAIL"].strip().casefold()}'.encode()).hexdigest()
                owner_file = workspace / "auth-owner"
                owner_file.write_text(self._auth_identity(identity, auth_file))
                owner_file.chmod(0o600)
                owner_file.replace(auth_file.with_suffix(".owner"))
            if keep and receipt.is_file():
                report.update(sample_client=f"QA Demo Client {folder.name[:12]}", sample_state="kept")
            if sample_target and report["outcome"] == "passed":
                report.update(sample_client=sample_target, sample_state="deleted")
            return report

    def _origin(self, settings=None):
        settings = self.environment() if settings is None else settings
        url = settings.get("GRANTS_URL", "").strip().rstrip("/")
        try:
            parsed = urlsplit(url)
            parsed.port
            valid_scheme = parsed.scheme == "https" or (
                parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            )
            if (valid_scheme and parsed.hostname and parsed.username is None and parsed.password is None
                    and not parsed.path and not parsed.query and not parsed.fragment
                    and not any(character.isspace() for character in url)):
                return url
        except ValueError:
            pass
        raise ValueError("Set GRANTS_URL to the QA origin, such as https://qa.example.test.")

    @staticmethod
    def _blocked(stage, detail):
        return {"outcome": "blocked", "stage": stage, "detail": detail}

    @staticmethod
    def _stop(process):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()

    @staticmethod
    def _evidence(folder):
        known_files = [
            folder / "surefire" / "testng-results.xml",
            folder / "ExtentReport.html", folder / "maven.log",
        ]
        known_files.extend(sorted((folder / "screenshots").glob("*.jpg")))
        return [str(path) for path in known_files if path.is_file()]

    @staticmethod
    def _proof(folder, suite):
        name = suite.get("proof")
        return name if name and (folder / "proof" / name).is_file() else None

    @staticmethod
    def _run_steps(folder, result):
        path = folder / "steps.txt"
        try:
            steps = path.read_text().splitlines()[:18] if path.is_file() else []
        except OSError:
            steps = []
        if result.get("detail") and result["detail"] not in steps:
            steps.append(result["detail"])
        return steps
