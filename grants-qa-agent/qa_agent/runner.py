import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import signal
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from .catalog import CLIENT_CREATE_ID, CLIENT_EDIT_ID, KEPT_CLIENT_NAME_PATTERN, PROFILE_UPDATE_ID, PROJECT_EDIT_ID, SIGN_OUT_ID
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
    "assertion": "Grants did not verify deletion of the selected client.",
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
LIST_CLIENTS = {
    "id": "client.list.selectable", "class": "tests.ClientsTest", "method": "listSelectableClients",
    "invocations": 1, "auth": "session", "verifies": "Loaded client names from Manage Clients.",
    "assertion": "The runner could not read the client list for this account.",
}
CLIENT_EDIT_FORM = {
    "id": "client.edit.form", "class": "tests.ClientsTest", "method": "readNamedClientDetails",
    "invocations": 1, "auth": "session", "verifies": "Loaded the saved client details from Grants.",
    "assertion": "The runner could not read the selected client's details.",
}
DELETE_SELECTED_CLIENTS = {
    "id": "client.delete.selected", "class": "tests.ClientsTest", "method": "deleteSelectedClients",
    "invocations": 1, "auth": "session", "proof": "client-after-delete.jpg",
    "verifies": "Grants removed the selected clients. Their names were absent after reopening Manage Clients.",
    "assertion": "Grants did not verify removal of every selected client.",
}
PROJECT_FORM = {
    "id": "project.form.options", "class": "tests.ProjectTest", "method": "describeCreateProjectForm",
    "invocations": 1, "auth": "session", "verifies": "Opened Create Project and loaded the form options.",
    "assertion": "Grants did not open the project form for the selected client.",
}
PROJECT_LIST = {
    "id": "project.list.selectable", "class": "tests.ProjectTest", "method": "listProjectsForSelectedClient",
    "invocations": 1, "auth": "session", "verifies": "Loaded projects for the selected client.",
    "assertion": "The runner could not read the selected client's projects.",
}
PROJECT_EDIT_FORM = {
    "id": "project.edit.form", "class": "tests.ProjectTest", "method": "readSelectedProjectDetails",
    "invocations": 1, "auth": "session", "verifies": "Loaded the saved project details from Grants.",
    "assertion": "The runner could not read the selected project's details.",
}
CREATE_PROJECT = {
    "id": "project.create.named", "class": "tests.ProjectTest", "method": "saveProjectForSelectedClient",
    "invocations": 1, "auth": "session", "title": "Create a project", "proof": "project-created.jpg",
    "verifies": "Grants saved the project and displayed it after reopening the selected client's project list.",
    "assertion": "Grants did not verify the saved project. Check the client's project list for the submitted name.",
}
NAMED_CLIENT_ACTIONS = {suite["id"]: suite for suite in (
    CREATE_NAMED_CLIENT, LOOK_UP_NAMED_CLIENT, DELETE_NAMED_CLIENT, DELETE_SELECTED_CLIENTS,
)}
RUN_DATA_FIELDS = {
    "client.create.required": "validation_messages",
    LIST_CLIENTS["id"]: "client_candidates",
    CLIENT_EDIT_FORM["id"]: "client_details",
    CLIENT_EDIT_ID: "validation_messages",
    DELETE_SELECTED_CLIENTS["id"]: "client_deletions",
    "project.create.required": "validation_messages",
    PROJECT_FORM["id"]: "project_options",
    PROJECT_LIST["id"]: "project_candidates",
    PROJECT_EDIT_FORM["id"]: "project_edit_details",
    CREATE_PROJECT["id"]: "validation_messages",
    PROJECT_EDIT_ID: "validation_messages",
}
REQUIRED_RUN_DATA = {
    LIST_CLIENTS["id"]: "The client list could not be read. Try opening the action again.",
    CLIENT_EDIT_FORM["id"]: "The selected client's details could not be read. Try choosing the client again.",
    PROJECT_FORM["id"]: "The project form options could not be read. Try choosing the client again.",
    PROJECT_LIST["id"]: "The projects could not be read. Try choosing the client again.",
    PROJECT_EDIT_FORM["id"]: "The project details could not be read. Try choosing the project again.",
    "client.create.required": "The runner could not read the validation messages. Try the check again.",
    "project.create.required": "The runner could not read the validation messages. Try the check again.",
}
CLIENT_DELETE_OUTCOMES = {
    "deleted": "Deleted and verified in Grants.",
    "missing": "The client was no longer on the list.",
    "ambiguous": "More than one client matched this name.",
    "unavailable": "Grants does not offer Delete for this client.",
    "unverified": "Deletion could not be verified. Check Manage Clients.",
    "pending": "The run ended before this deletion was verified. Check Manage Clients.",
}
CLIENT_NAME = re.compile(KEPT_CLIENT_NAME_PATTERN, re.IGNORECASE)


class Runner:
    def __init__(self, catalog, env=None, storage=None, client_override=None, retained_storage=None, auth_storage=None,
                 *, auth_lock=None, reservation_storage=None):
        self.catalog = catalog
        self.base_env = os.environ if env is None else env
        self.storage = storage or APP_ROOT / "target" / "qa-agent"
        self.retained_storage = retained_storage or self.storage / "kept-clients"
        self.reservation_storage = reservation_storage or self.retained_storage.parent
        self.auth_storage = auth_storage or self.storage / "auth"
        self.auth_lock = auth_lock or Lock()
        self.client_override = client_override
        self.visible_client_cancel = False
        self.repo = Path(self.base_env.get("GRANTS_REPO") or APP_ROOT.parent / "Grants-Automation-agent").expanduser()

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
        if suite_id == CLIENT_EDIT_ID:
            raise ValueError("Choose Edit a client in Grants QA to select a client and update its details.")
        if suite_id == PROJECT_EDIT_ID:
            raise ValueError("Choose Edit project details in Grants QA to select a client and its project.")
        suite = self.catalog.require(suite_id)
        run_id = self._run(suite, rerun_of)
        if suite_id == CLIENT_CREATE_ID and self.get_run_result(run_id)["stage"] == "duplicate":
            return self._run(suite, rerun_of)
        return run_id

    def refresh_auth(self):
        return self._run(AUTH_SUITE)

    def create_named_client(self, fields, browser_id=None):
        values = self._validated_client_fields(fields)
        return self._run(CREATE_NAMED_CLIENT, client_fields=values, browser_id=browser_id)

    @staticmethod
    def _validated_client_fields(fields):
        labels = {"name": "client name", "organization": "recipient organization", "address": "street address",
                  "city": "city", "state": "state", "zip": "ZIP", "description": "client description"}
        values = {}
        for field, label in labels.items():
            value = fields.get(field, "")
            if field == "description" and value is None:
                value = ""
            if not isinstance(value, str) or "\x00" in value:
                raise ValueError(f"Enter text for the {label}.")
            if not value.strip() and field != "description":
                raise ValueError(f"Enter the {label}.")
            values[field] = value
        return values

    def _generated_client_fields(self, suffix):
        seed = int(suffix, 16)
        locations = (("Springfield", "IL", "62701"), ("San Francisco", "CA", "94102"), ("Boston", "MA", "02108"))
        city, state, postal_code = locations[seed % len(locations)]
        return self._validated_client_fields({
            "name": f"QA Client {1000 + seed % 9000}",
            "organization": f"QA Community Services {suffix}",
            "address": f"{100 + seed % 900} Example Avenue",
            "city": city,
            "state": state,
            "zip": postal_code,
            "description": f"Synthetic client for the automated Grants QA check {suffix}.",
        })

    def check_named_client(self, name, browser_id, delete=False):
        name = self._client_name(name)
        suite = DELETE_NAMED_CLIENT if delete else LOOK_UP_NAMED_CLIENT
        return self._run(suite, client_fields={"name": name}, browser_id=browser_id)

    def list_selectable_clients(self, browser_id):
        return self.get_run_result(self._run(LIST_CLIENTS, browser_id=browser_id))

    def project_form_options(self, client, browser_id):
        run_id = self._run(PROJECT_FORM, browser_id=browser_id,
                           project_fields={"client": self._client_name(client)})
        return self.get_run_result(run_id)

    def create_project(self, client, fields, options, browser_id):
        validated = self._validated_project_fields(fields, options)
        validated["client"] = self._client_name(client)
        return self._run(CREATE_PROJECT, browser_id=browser_id, project_fields=validated)

    def list_projects(self, client, browser_id):
        run_id = self._run(PROJECT_LIST, browser_id=browser_id, project_fields={"client": self._client_name(client)})
        return self.get_run_result(run_id)

    def project_edit_details(self, client, project, browser_id):
        run_id = self._run(PROJECT_EDIT_FORM, browser_id=browser_id,
                           project_fields={"client": self._client_name(client), "original_name": project})
        return self.get_run_result(run_id)

    def update_project(self, client, project, fields, details, browser_id):
        values = self._validated_project_fields(fields, details)
        if details["values"]["clearance"] and not values["clearance"]:
            raise ValueError("Choose a replacement environmental clearance date.")
        values.update(client=self._client_name(client), original_name=project,
                      baseline=json.dumps(details["values"], ensure_ascii=False))
        return self._run(self.catalog.require(PROJECT_EDIT_ID), browser_id=browser_id, project_fields=values)

    @staticmethod
    def generated_project_fields(options):
        suffix = uuid.uuid4().hex[:12].upper()
        earliest = date(options["first_year"], 1, 1)
        latest = date(options["last_year"], 12, 31)
        start = min(max(date.today() - timedelta(days=30), earliest), latest - timedelta(days=30))
        end = min(start + timedelta(days=120), latest)
        return {
            "name": f"QA Project {1000 + int(suffix, 16) % 9000}",
            "description": "Sample Grants project for an automated QA check.",
            "award_id": f"QA-{suffix}", "uei": uuid.uuid4().hex[:12].upper(),
            "start": start.isoformat(), "end": end.isoformat(),
            "award_received": (start + timedelta(days=14)).isoformat(), "clearance": "",
            "status": secrets.choice(options["statuses"])["value"],
        }

    @staticmethod
    def _validated_project_fields(fields, options):
        labels = {"name": "project name", "description": "description", "award_id": "award identification number",
                  "uei": "UEI", "start": "start date", "end": "end date",
                  "award_received": "award received date", "clearance": "environmental clearance date",
                  "status": "award status"}
        values = {}
        for key, label in labels.items():
            value = fields.get(key, "")
            if not isinstance(value, str) or "\x00" in value or (key != "clearance" and not value.strip()):
                raise ValueError(f"Enter the {label}.")
            values[key] = value
        values["name"] = values["name"].strip()
        if not values["name"].isprintable():
            raise ValueError("Enter the project name on one line.")
        if not re.fullmatch(r"[A-Z0-9-]+", values["award_id"]):
            raise ValueError("Use only uppercase letters, numbers, and hyphens in the award identification number.")
        if not re.fullmatch(r"[A-Z0-9]{12}", values["uei"]):
            raise ValueError("Enter exactly 12 uppercase letters or numbers for the UEI.")
        if values["status"] not in {option["value"] for option in options["statuses"]}:
            raise ValueError("Choose an award status available in Grants.")

        dates = {}
        for key in ("start", "end", "award_received", "clearance"):
            if not values[key] and key == "clearance":
                continue
            try:
                parsed = date.fromisoformat(values[key])
                if parsed.isoformat() != values[key] or not options["first_year"] <= parsed.year <= options["last_year"]:
                    raise ValueError
            except ValueError:
                raise ValueError(f"Choose a valid {labels[key]} from the calendar.") from None
            dates[key] = parsed
        if dates["start"] >= dates["end"]:
            raise ValueError("Choose an end date after the start date.")
        if not dates["start"] <= dates["award_received"] <= dates["end"]:
            raise ValueError("Choose an award received date from the start date through the end date.")
        return values

    def delete_selected_clients(self, names, browser_id):
        names = list(dict.fromkeys(self._client_name(name) for name in names))
        if not names:
            raise ValueError("Select at least one client to delete.")
        return self._run(DELETE_SELECTED_CLIENTS, client_fields={"names": json.dumps(names, ensure_ascii=False)},
                         browser_id=browser_id)

    def client_edit_details(self, name, browser_id):
        name = self._client_name(name)
        return self.get_run_result(self._run(CLIENT_EDIT_FORM, client_fields={"name": name}, browser_id=browser_id))

    def update_client(self, name, fields, baseline, browser_id):
        name = self._client_name(name)
        values = self._validated_client_fields(fields)
        if values["name"] != baseline["name"]:
            values["name"] = self._client_name(values["name"], "client name")
        values.update(original_name=name, baseline=json.dumps(baseline, ensure_ascii=False))
        return self._run(self.catalog.require(CLIENT_EDIT_ID), client_fields=values, browser_id=browser_id)

    @staticmethod
    def _client_name(name, label="exact Grants client name"):
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 200 or not name.strip().isprintable():
            raise ValueError(f"Enter the {label} of up to 200 characters.")
        return name.strip()

    def kept_clients(self):
        settings = self.environment()
        origin = self._origin(settings)
        folder = self._kept_directory(settings, origin, self.saved_auth_path(origin))
        return [name for _, name in self._kept_receipts(folder)]

    @staticmethod
    def _kept_receipts(folder):
        for path in sorted(folder.glob("*.kept")):
            if not re.fullmatch(r"[0-9a-f]{32}", path.stem):
                continue
            try:
                name = path.read_text().strip()
            except FileNotFoundError:
                continue
            if not name:
                name = f"QA Demo Client {path.stem[:12]}"
            if CLIENT_NAME.fullmatch(name):
                yield path, name

    def _remove_kept_receipts(self, account_identity, names):
        for path, name in self._kept_receipts(self.retained_storage / account_identity):
            if name in names:
                path.unlink(missing_ok=True)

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
        return self.retained_storage / self._authenticated_identity(settings, origin, auth_file)

    def _authenticated_identity(self, settings, origin, auth_file):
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
            raise ValueError("Refresh your Grants sign-in under Switch account. The saved session does not match the selected Grants account.")
        return identity

    @staticmethod
    def _auth_identity(identity, auth_file):
        return hashlib.sha256(identity.encode() + auth_file.read_bytes()).hexdigest()

    def saved_auth_path(self, origin=None):
        origin = self._origin() if origin is None else origin
        origin_id = hashlib.sha256(origin.encode()).hexdigest()[:20]
        return self.auth_storage / f"{origin_id}.json"

    def has_saved_auth(self, settings=None):
        settings = self.environment() if settings is None else settings
        origin = self._origin(settings)
        auth_file = self.saved_auth_path(origin)
        with self.auth_lock:
            try:
                self._authenticated_identity(settings, origin, auth_file)
            except ValueError:
                return False
        return True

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

    def _run(self, suite, rerun_of=None, sample_target=None, client_fields=None, browser_id=None, project_fields=None):
        run_id = uuid.uuid4().hex
        folder = self.storage / "runs" / run_id
        folder.mkdir(parents=True, mode=0o700)
        started = time.monotonic()
        selector = f'{suite["class"]}#{suite["method"]}'
        try:
            with (self.storage / "runner.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                outcome = self._execute(suite, selector, folder, sample_target, client_fields, project_fields)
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
            "private": client_fields is not None or project_fields is not None or suite["id"] == LIST_CLIENTS["id"],
            "browser_id": browser_id,
        } | outcome
        if client_fields and "name" in client_fields and result["outcome"] == "passed":
            result["client_name"] = client_fields["name"]
        if suite["id"] in {CREATE_PROJECT["id"], PROJECT_EDIT_ID}:
            result.update(project_name=project_fields["name"], client_name=project_fields["client"])
        field = RUN_DATA_FIELDS.get(suite["id"])
        if field:
            data = self._read_run_data(folder)
            if field == "client_deletions":
                verified = data if isinstance(data, dict) else {}
                names = json.loads(client_fields["names"])
                result[field] = [{"name": name, "detail": CLIENT_DELETE_OUTCOMES[verified.get(name, "pending")]}
                                 for name in names]
                if verified:
                    deleted = sum(verified.get(name) == "deleted" for name in names)
                    detail = f"Grants confirmed deletion of {deleted} of {len(names)} selected clients."
                    if result["outcome"] == "blocked":
                        detail += " " + result["detail"]
                    result["detail"] = detail
            elif isinstance(data, list):
                result[field] = data
            elif field in {"project_options", "client_details", "project_edit_details"} and isinstance(data, dict):
                result[field] = data
            if result["outcome"] == "passed" and field not in result and suite["id"] in REQUIRED_RUN_DATA:
                result.update(self._blocked("report", REQUIRED_RUN_DATA[suite["id"]]))
        result["steps"] = self._run_steps(folder, result)
        pending = folder / "result.tmp"
        pending.write_text(json.dumps(result, indent=2) + "\n")
        pending.replace(folder / "result.json")
        return run_id

    def _execute(self, suite, selector, folder, sample_target=None, client_fields=None, project_fields=None):
        if suite.get("manual"):
            return self._blocked("prerequisite", suite["manual"])
        settings = self.environment()
        origin = self._origin(settings)
        client = settings.get("GRANTS_TEST_CLIENT", "").strip()
        project = suite["class"] == "tests.ProjectTest" and project_fields is None and suite["id"] != "project.create.required"
        profile_update = suite["id"] == PROFILE_UPDATE_ID
        needs_session = suite.get("auth") == "session"
        refresh = suite["id"] == AUTH_SUITE["id"]
        if project and not client:
            return self._blocked("fixture", "Create a dedicated QA client in Grants, then enter its exact name under Account before running project checks.")
        needs_credentials = refresh or suite.get("auth") == "credentials"
        if needs_credentials and not all(settings.get(name, "").strip() for name in ("GRANTS_EMAIL", "GRANTS_PASSWORD")):
            return self._blocked("credentials", "Set GRANTS_EMAIL and GRANTS_PASSWORD for the QA account.")

        auth_file = self.saved_auth_path(origin)
        if refresh:
            auth_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if needs_session:
            with self.auth_lock:
                if not auth_file.is_file():
                    return self._blocked("authentication", "No saved login exists for this QA origin. Sign in using Switch account, or run /auth.")
                try:
                    account_identity = self._authenticated_identity(settings, origin, auth_file)
                except ValueError as error:
                    return self._blocked("authentication", str(error))
                saved_state = auth_file.read_bytes()
                saved_owner = auth_file.with_suffix(".owner").read_text()
        keep = suite["id"] == CLIENT_CREATE_ID
        receipt = None
        if keep or sample_target:
            ledger = self._kept_directory(settings, origin, auth_file)
            if keep:
                client_fields = self._generated_client_fields(folder.name[:12])
                if any(name == client_fields["name"] for _, name in self._kept_receipts(ledger)):
                    return self._blocked("duplicate", "This generated client name is already reserved.")
                ledger.mkdir(parents=True, exist_ok=True, mode=0o700)
                receipt = ledger / f"{folder.name}.kept"
            else:
                matches = [path for path, name in self._kept_receipts(ledger) if name == sample_target]
                if len(matches) != 1:
                    return self._blocked("fixture", "This kept sample could not be matched uniquely.")
                receipt = matches[0]

        try:
            timeout = float(settings.get("GRANTS_RUN_TIMEOUT", "240"))
        except ValueError:
            timeout = 0
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Set GRANTS_RUN_TIMEOUT to a positive number of seconds.")
        reports = folder / "surefire"
        with tempfile.TemporaryDirectory(prefix="java-", dir=self.storage) as temp:
            workspace = Path(temp)
            stage_checkout(self.repo, workspace)
            active_auth = workspace / "playwright-state.json"
            if needs_session:
                active_auth.write_bytes(saved_state)
                active_auth.chmod(0o600)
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
                f"-Dqa.run.id={folder.name[:12]}", "-Dsurefire.failIfNoSpecifiedTests=true",
            ]
            if needs_session or refresh:
                command.append(f"-Dqa.auth.file={active_auth}")
            if suite["id"] in RUN_DATA_FIELDS:
                command.append(f"-Dqa.run.data.file={folder / 'run-data.json'}")
            if suite["id"] == "client.create.cancel" and self.visible_client_cancel:
                command.append("-Dqa.client.cancel.visible=true")
            if profile_update:
                command.append(f"-Dqa.profile.phone.dir={self.reservation_storage / 'profile-test-phones'}")
                last_names = self.reservation_storage / "profile-test-last-names" / account_identity
                command.append(f"-Dqa.profile.last.name.dir={last_names}")
            if project:
                command.append(f"-Dgrants.test.client={client}")
            if keep:
                command.append(f"-Dqa.keep.client.receipt={receipt}")
            if sample_target:
                command.append(f"-Dqa.delete.client.receipt={receipt}")
            command.append("test")
            exclusions = {"OPENAI_API_KEY", "OPENAI_MODEL", "GEMMA_CHAT_URL", "QA_MODEL_PROVIDER"}
            if not needs_credentials:
                exclusions.update({"GRANTS_EMAIL", "GRANTS_PASSWORD"})
            env = {key: value for key, value in settings.items() if key not in exclusions}
            env["GRANTS_URL"] = origin
            if client_fields is not None:
                env.update({f"QA_NEW_CLIENT_{field.upper()}": value for field, value in client_fields.items()})
            if sample_target:
                env["QA_NEW_CLIENT_NAME"] = sample_target
            if project_fields is not None:
                env.update({f"QA_PROJECT_{field.upper()}": value for field, value in project_fields.items()})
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
                finally:
                    if suite["id"] == DELETE_SELECTED_CLIENTS["id"]:
                        deleted = self._read_run_data(folder)
                        if isinstance(deleted, dict):
                            self._remove_kept_receipts(account_identity,
                                                       {name for name, status in deleted.items() if status == "deleted"})

            report = read_report(reports / "testng-results.xml", suite, exit_code)
            if needs_session and (report.pop("auth_expired", False) or
                                  (suite["id"] == SIGN_OUT_ID and report["outcome"] == "passed")):
                owner = auth_file.with_suffix(".owner")
                with self.auth_lock:
                    if owner.is_file() and owner.read_text() == saved_owner:
                        auth_file.unlink(missing_ok=True)
                        owner.unlink(missing_ok=True)
            if refresh and report["outcome"] == "passed":
                if not active_auth.is_file():
                    return self._blocked("authentication", "Login passed and no saved state was generated.")
                active_auth.chmod(0o600)
                identity = hashlib.sha256(f'{origin}\n{settings["GRANTS_EMAIL"].strip().casefold()}'.encode()).hexdigest()
                owner_file = workspace / "auth-owner"
                owner_file.write_text(self._auth_identity(identity, active_auth))
                owner_file.chmod(0o600)
                with self.auth_lock:
                    active_auth.replace(auth_file)
                    owner_file.replace(auth_file.with_suffix(".owner"))
            if keep and receipt.is_file():
                report.update(sample_client=client_fields["name"], sample_state="kept")
            if suite["id"] == DELETE_NAMED_CLIENT["id"] and report["outcome"] == "passed":
                self._remove_kept_receipts(account_identity, {client_fields["name"]})
            if suite["id"] == CLIENT_EDIT_ID and report["outcome"] == "passed":
                original = client_fields["original_name"]
                if original != " ".join(client_fields["name"].split()):
                    self._remove_kept_receipts(account_identity, {original})
            if sample_target and report["outcome"] == "passed":
                report.update(sample_client=sample_target, sample_state="deleted")
            return report

    @staticmethod
    def _read_run_data(folder):
        try:
            return json.loads((folder / "run-data.json").read_text())
        except (OSError, ValueError):
            return None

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
