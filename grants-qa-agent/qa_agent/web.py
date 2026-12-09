"""Local HTTP interface for the existing QA chat and results."""

import base64
import hashlib
import hmac
import http.client
import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from weakref import finalize

from .catalog import (CLIENT_CREATE_ID, CLIENT_DELETE_FORM_ID, CLIENT_EDIT_ID, CLIENT_FORM_ID, LEGACY_CLIENT_CREATION_IDS,
                      PROJECT_EDIT_ID, PROJECT_DELETE_ID, PROJECT_RENAME_CHECK_ID, SIGN_OUT_ID, Catalog)
from .chat import Chat, client_creation_approach, kept_delete_request, named_delete_request, project_creation_request
from .model_client import LOCAL_GEMMA_PORT, ModelClient, ProviderError
from .runner import (CLIENT_EDIT_FORM, CREATE_PROJECT, LIST_CLIENTS, NAMED_CLIENT_ACTIONS, PROJECT_EDIT_FORM,
                     PROJECT_FORM, PROJECT_LIST, Runner)

STATIC = Path(__file__).with_name("static")
DEFAULT_RUNNER_ENV_FILE = Path(__file__).resolve().parents[1] / "target/qa-share/runner.env"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
RUN_FIELDS = (
    "run_id", "suite_id", "title", "selector", "outcome", "detail", "stage",
    "elapsed_seconds", "counts", "cleanup", "rerun_of", "sample_client", "sample_state", "full_page_proof", "client_name", "steps",
    "validation_messages", "client_deletions", "project_name",
)
ARTIFACT_NAMES = {
    "testng-results.xml": "TestNG report",
    "ExtentReport.html": "Extent report",
    "maven.log": "Maven log",
}
MODEL_API_PATH = "/v1/chat/completions"
SESSION_COOKIE = "grants_qa_session"
SESSION_HEADER = "X-Grants-Session"
SESSION_IDLE_SECONDS = 8 * 60 * 60
REAUTHENTICATE = "Select your agent account again using Switch account at the top of Grants QA."
CLIENT_CREATE_LABELS = {
    "client name": "name", "recipient organization": "organization", "street address": "address",
    "city": "city", "state": "state", "zip": "zip", "zip code": "zip", "zipcode": "zip",
    "description": "description", "client description": "description",
}
CLIENT_CREATE_QUESTION = "How would you like to fill the client details?"
_AUTO_CLIENT_ANSWER = re.compile(
    r"(?:please\s+)?(?:1|auto|automatically|auto[ -]generate(?:\s+(?:the\s+)?(?:values|fields|details|inputs))?|"
    r"auto[ -]create(?:\s+(?:the\s+)?client)?|(?:you\s+)?generate(?:\s+(?:the|all|test|sample)\s+)?"
    r"(?:\s*(?:values|fields|details|inputs|them))?|use\s+(?:the\s+)?(?:predefined|default|sample|test)"
    r"(?:\s+(?:values|fields|details|inputs))?|(?:you\s+)?fill\s+(?:it|them|the fields)\s+(?:in\s+)?for me)"
    r"(?:\s+for me|\s+please)?"
)
_MANUAL_CLIENT_ANSWER = re.compile(
    r"\b(?:manual(?:ly)?|my own|(?:i will|i'll|i want to|i prefer to|i'd like to|let me) (?:fill|enter|provide|give|supply)|"
    r"enter (?:my|the) details|give inputs|open the form|show the form|provide inputs)\b"
)
_NAMED_CLIENT_EDIT = re.compile(
    r"(?:(?:please|can you|could you)\s+)?(?:edit|update|rename)\s+(?:(?:a|the)\s+)?client(?:\s+details)?"
    r"(?:\s+(?:named|called))?(?:\s+(.+?))?[?.!]*$", re.IGNORECASE,
)
_PROJECT_EDIT_REQUEST = re.compile(
    r"(?:(?:please|can you|could you|test|check|verify)\s+)*"
    r"(?:(?:edit|update|rename)\s+(?:(?:a|an|the)\s+)?project(?:\s+details)?|project edit)[?.!]*$",
    re.IGNORECASE,
)
_PROJECT_DELETE_REQUEST = re.compile(
    r"(?:(?:please|can you|could you)\s+)?(?:delete|remove)\s+(?:(?:a|the)\s+)?project[?.!]*$", re.IGNORECASE,
)


class WebAccess:
    def __init__(self, env):
        self.origin = env.get("QA_WEB_PUBLIC_ORIGIN", "").strip().rstrip("/")
        self.authorization = None
        auth_file = env.get("QA_WEB_AUTH_FILE")
        if auth_file:
            file = Path(auth_file).expanduser()
            if file.stat().st_mode & 0o077:
                raise ValueError("QA_WEB_AUTH_FILE must be readable only by its owner.")
            credentials = file.read_bytes().strip()
            username, _, password = credentials.partition(b":")
            if not username or not password or b"\n" in credentials or b"\r" in credentials:
                raise ValueError("QA_WEB_AUTH_FILE must contain one username:password entry.")
            self.authorization = b"Basic " + base64.b64encode(credentials)
        self.forward_model = bool(self.origin and env.get("QA_WEB_FORWARD_LOCAL_MODEL") == "true")
        self.host = ""
        if self.origin:
            origin = urlsplit(self.origin)
            if origin.scheme != "https" or not origin.hostname or self.origin != f"https://{origin.hostname}":
                raise ValueError("QA_WEB_PUBLIC_ORIGIN must be a public HTTPS origin without a path.")
            if not self.authorization:
                raise ValueError("Set QA_WEB_AUTH_FILE before enabling a public frontend.")
            self.host = origin.hostname


class BrowserSession:
    def __init__(self, app, browser_id):
        self.app = app
        self.default_runner = app.runner
        self.browser_id = browser_id
        self.browser_dir = app.runner.storage / "browsers" / browser_id
        self.configured_auth = AccountAuth(self.browser_dir / "configured-auth")
        self.personal_preference = self.browser_dir / "personal"
        self.personal_auth = None
        self.account_type = ""
        self.signing_in = False
        self.application_status = ""
        self.turn_lock = threading.Lock()
        self.client_override = None
        self.runner = self.configured_runner()
        self.chat = Chat(app.catalog, self.runner, app.model, include_evidence=False, browser_id=browser_id)
        self.client_choice = None
        self.client_action = None
        self.recovery = None
        self.recovery_requested = False
        self.recovery_request_only = False
        self.last_seen = time.monotonic()

    def configured_runner(self):
        return Runner(self.app.catalog, self.default_runner.base_env, self.browser_dir / "configured",
                      self.client_override, self.browser_dir / "kept-clients", self.configured_auth.storage,
                      auth_lock=self.configured_auth.state_lock, headless=not self.app.visible_browser, browser_id=self.browser_id, persistent_browser=True,
                      reservation_storage=self.default_runner.reservation_storage)

    @property
    def needs_personal_login(self):
        return self.personal_auth is None and self.personal_preference.is_file()

    def require_selected_account(self):
        if self.needs_personal_login:
            raise ValueError(REAUTHENTICATE)
        if not self.account_type:
            raise ValueError("Choose the configured account or your own account using Sign in before running checks.")

    def logged_in(self, settings=None):
        try:
            settings = self.runner.environment() if settings is None else settings
            self.runner._origin(settings)
            return (bool(self.account_type) and not self.signing_in and not self.needs_personal_login and
                    all(settings.get(key, "").strip() for key in ("GRANTS_EMAIL", "GRANTS_PASSWORD")))
        except ValueError:
            return False

    def use_personal(self, email, password, grants_url=None):
        env = self.default_runner.environment()
        if grants_url:
            env["GRANTS_URL"] = grants_url
        env["GRANTS_URL"] = self.default_runner._origin(env)
        env.update(GRANTS_EMAIL=email, GRANTS_PASSWORD=password)
        self.sign_out()
        self.account_type = "personal"
        identity = hashlib.sha256(f'{env["GRANTS_URL"]}\n{email.casefold()}'.encode()).hexdigest()
        auth = AccountAuth()
        self.personal_auth = auth
        self.browser_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.personal_preference.touch(mode=0o600)
        self.runner = Runner(self.chat.catalog, env, self.browser_dir / identity, self.client_override,
                             self.browser_dir / "kept-clients", auth.storage, auth_lock=auth.state_lock,
                             reservation_storage=self.default_runner.reservation_storage,
                             headless=not self.app.visible_browser, browser_id=self.browser_id, persistent_browser=True)
        self.chat.runner = self.runner

    def expire_auth(self):
        self.progress = None
        self.runner.end_report_session()
        self.recovery_requested = False
        self.recovery_request_only = False
        if getattr(self, "recovery", None):
            if self.recovery.phase == "done":
                from .recovery import apply_password_result
                apply_password_result(self, self.recovery)
            self.recovery.close()
            self.recovery = None
        self.runner.close_browser_session()
        self.personal_auth = None
        self.account_type = ""
        self.application_status = ""

    def sign_out(self):
        self.chat.env = None
        self.chat.last_runs = []
        self.chat.private_run_ids.clear()
        self.client_choice = None
        self.client_action = None
        self.expire_auth()
        self.personal_preference.unlink(missing_ok=True)
        self.runner = self.configured_runner()
        self.chat.runner = self.runner

    def use_default(self):
        self.sign_out()
        self.account_type = "configured"

    def use_client(self, client):
        self.client_override = client or None
        self.runner.client_override = self.client_override

    def turn(self, text):
        self.require_selected_account()
        if text == "/auth":
            return self.sign_in(refresh=True)
        self.chat.env = self.runner.environment()
        try:
            previous_runs = set(self.chat.last_runs)
            reply = self.chat.turn(text)
            for run_id in self.chat.last_runs:
                if run_id not in previous_runs:
                    result = self.chat.get_result(run_id)
                    if result["suite_id"] == SIGN_OUT_ID and result["outcome"] == "passed":
                        self.application_status = "signed_out"
                        with self.runner.auth_lock:
                            auth = self.runner.saved_auth_path()
                            auth.unlink(missing_ok=True)
                            auth.with_suffix('.owner').unlink(missing_ok=True)
                        account_auth = self.personal_auth or self.configured_auth
                        account_auth.verified_key = None
                        self.client_action = None
                        self.client_choice = None
                        self.runner.end_report_session()
                        break
                    if result['suite_id'] == 'auth.login.valid' and result['outcome'] == 'passed':
                        self.application_status = 'signed_in'
                        account_auth = self.personal_auth or self.configured_auth
                        account_auth.verified_key = self.app.credential_key(self.runner.environment())
                    elif result['suite_id'] == 'auth.login.valid':
                        self.application_status = 'signed_out'
                        account_auth = self.personal_auth or self.configured_auth
                        account_auth.verified_key = None
            return reply
        finally:
            self.chat.env = None

    def complete_sign_in(self):
        """Accept an agent account only after Grants verifies its credentials."""
        self.signing_in = True
        try:
            self.sign_in(refresh=True, require_success=True)
            return "Logged in to the agent and Grants application successfully."
        except Exception:
            self.sign_out()
            raise
        finally:
            self.signing_in = False

    def sign_in(self, refresh=False, require_success=False):
        self.require_selected_account()
        auth = self.personal_auth or self.configured_auth
        settings = self.runner.environment()
        key = self.app.credential_key(settings)
        with auth.login_lock:
            if not refresh and auth.verified_key == key and self.runner.has_saved_auth(settings):
                return "Passed · Grants account sign-in\nReused the active Grants session for this account."
            run_id = self.runner.refresh_auth()
            result = self.runner.get_run_result(run_id)
            if result["outcome"] == "passed":
                auth.verified_key = key
                self.application_status = "signed_in"
            else:
                auth.verified_key = None
                if require_success:
                    raise ValueError(result["detail"])
            return self.chat.command(f"/result {run_id}")


class AccountAuth:
    def __init__(self, storage=None, state_lock=None):
        if storage is None:
            directory = tempfile.TemporaryDirectory(prefix="grants-qa-account-")
            finalize(self, directory.cleanup)
            storage = Path(directory.name) / "auth"
        self.storage = storage
        self.state_lock = state_lock or threading.Lock()
        self.login_lock = threading.Lock()
        self.verified_key = None


class WebApp:
    def __init__(self, catalog=None, runner=None, model=None):
        self.catalog = catalog if catalog is not None else Catalog()
        self.runner = runner if runner is not None else Runner(self.catalog)
        self.model = model if model is not None else ModelClient()
        self.sessions = {}
        self.visible_browser = False
        self.session_lock = threading.Lock()
        self.action_slots = threading.BoundedSemaphore(2)
        self.credential_secret = secrets.token_bytes(32)
        self.expose_artifacts = True
        self.browser_key = secrets.token_bytes(32)

    def credential_key(self, settings):
        account = (self.runner._origin(settings), settings.get("GRANTS_EMAIL", "").strip().casefold(),
                   settings.get("GRANTS_PASSWORD", ""))
        return hmac.digest(self.credential_secret, json.dumps(account).encode(), "sha256")

    def persist_browser_key(self):
        self.runner.storage.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.runner.storage / ".browser-key"
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(descriptor, "wb") as file:
                file.write(self.browser_key)
        self.browser_key = path.read_bytes()

    def _browser_id(self, token):
        if not token or not re.fullmatch(r"[0-9a-f]{64}\.[0-9a-f]{64}", token):
            return None
        browser_id, signature = token.split(".", 1)
        expected = hmac.new(self.browser_key, browser_id.encode(), hashlib.sha256).hexdigest()
        return browser_id if hmac.compare_digest(expected, signature) else None

    def browser_session(self, token):
        now = time.monotonic()
        expired = []
        with self.session_lock:
            for key, session in tuple(self.sessions.items()):
                if now - session.last_seen > SESSION_IDLE_SECONDS and session.turn_lock.acquire(blocking=False):
                    del self.sessions[key]
                    expired.append(session)
            browser_id = self._browser_id(token)
            new_token = None
            if browser_id is None:
                browser_id = secrets.token_hex(32)
                signature = hmac.new(self.browser_key, browser_id.encode(), hashlib.sha256).hexdigest()
                new_token = f"{browser_id}.{signature}"
            session = self.sessions.get(browser_id)
            if session is None:
                session = BrowserSession(self, browser_id)
                if token and new_token is not None and re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
                    session.browser_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                    session.personal_preference.touch(mode=0o600)
                self.sessions[browser_id] = session
            session.last_seen = now
        # Closing a browser can take seconds. Never hold the registry lock while closing it.
        for old_session in expired:
            threading.Thread(target=self._expire_session, args=(old_session,), daemon=True).start()
        return session, new_token

    @staticmethod
    def _expire_session(session):
        try:
            session.expire_auth()
        finally:
            session.turn_lock.release()

    def state(self, session):
        provider = {"gemma": "Gemma", "openai": "OpenAI"}.get(self.model.provider, "Model")
        try:
            self.model._request("")
            configured = True
        except ProviderError:
            configured = False
        runner = session.runner
        try:
            env = runner.environment()
            runner._origin(env)
            qa_configured = True
            saved_auth = bool(session.account_type) and not session.needs_personal_login and runner.has_saved_auth(env)
            agent_logged_in = session.logged_in(env)
            worker = getattr(runner, 'browser_session', None)
            worker_live = worker is None or (not worker.closed and (worker.process is None or worker.process.poll() is None))
            saved_auth = saved_auth and agent_logged_in and worker_live
        except ValueError:
            env = {}
            saved_auth = False
            qa_configured = False
            agent_logged_in = False
        try:
            default_env = session.default_runner.environment()
            session.default_runner._origin(default_env)
            configured_account = all(default_env.get(key, "").strip()
                                     for key in ("GRANTS_EMAIL", "GRANTS_PASSWORD"))
        except ValueError:
            configured_account = False
        try:
            kept = runner.kept_clients() if agent_logged_in else []
        except (OSError, ValueError):
            kept = []
        return {
            "provider": provider, "model_configured": configured,
            "browser_visible": self.visible_browser,
            "qa_configured": qa_configured, "saved_auth": saved_auth,
            "configured_account": configured_account,
            "agent_logged_in": agent_logged_in,
            "application_status": session.application_status if agent_logged_in else "",
            "account_type": session.account_type if agent_logged_in else "",
            "account_role": {"configured": "Configured account", "personal": "My account"}.get(
                session.account_type, "") if agent_logged_in else "",
            "personal_account": session.personal_auth is not None or session.needs_personal_login,
            "account_email": env.get("GRANTS_EMAIL", "").strip() if agent_logged_in else "",
            "client_configured": bool(env.get("GRANTS_TEST_CLIENT", "").strip()),
            "custom_client": bool(session.client_override),
            "kept_clients": kept,
            "suites": self.catalog.list_checks(),
            "runs": [] if not agent_logged_in else
                    self.recent_runs(runner, session.chat.private_run_ids, session.browser_id),
        }

    def recent_runs(self, runner, private_run_ids=(), browser_id=None):
        paths = list((runner.storage / "runs").glob("*/result.json"))
        paths.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
        recent = []
        for path in paths:
            try:
                result = runner.get_run_result(path.parent.name)
                if result["suite_id"] in {
                    LIST_CLIENTS["id"], PROJECT_FORM["id"], CLIENT_EDIT_FORM["id"], PROJECT_LIST["id"], PROJECT_EDIT_FORM["id"],
                }:
                    continue
                browser_owns_run = browser_id and result.get("browser_id") == browser_id
                if browser_id and result.get("browser_id") and not browser_owns_run:
                    continue
                if result.get("private") and not browser_owns_run and path.parent.name not in private_run_ids:
                    continue
                artifacts = []
                evidence = result["evidence"] if self.expose_artifacts else []
                for index, name in enumerate(evidence):
                    filename = Path(name).name
                    label = ARTIFACT_NAMES.get(filename, "Screenshot")
                    if self.artifact(runner, path.parent.name, index, result):
                        artifacts.append({"label": label, "filename": filename,
                                          "url": f"/api/artifacts/{path.parent.name}/{index}"})
                screenshot = f"/api/proof/{path.parent.name}" if self.proof(runner, path.parent.name, result) else None
                recent.append({key: result.get(key) for key in RUN_FIELDS} |
                              {"artifacts": artifacts, "screenshot": screenshot})
                if len(recent) == 15:
                    break
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return recent

    def proof(self, runner, run_id, result=None):
        try:
            result = runner.get_run_result(run_id) if result is None else result
            suite_id = result["suite_id"]
            suite = CREATE_PROJECT if suite_id == CREATE_PROJECT["id"] else (
                NAMED_CLIENT_ACTIONS.get(suite_id) or self.catalog.require(suite_id))
            filename = suite.get("proof")
            if suite_id == CLIENT_EDIT_ID and result.get("proof") == "client-renamed.jpg":
                filename = "client-renamed.jpg"
            if not filename or filename != result.get("proof") or result["outcome"] != "passed":
                return None
            run_dir = (runner.storage / "runs" / run_id).resolve()
            file = (run_dir / "proof" / filename).resolve()
            if file.is_relative_to(run_dir / "proof") and file.is_file():
                return file
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return None

    def artifact(self, runner, run_id, index, result=None):
        if not self.expose_artifacts:
            return None
        try:
            result = runner.get_run_result(run_id) if result is None else result
            file = Path(result["evidence"][index]).resolve()
            run_dir = (runner.storage / "runs" / run_id).resolve()
            if file.is_relative_to(run_dir) and file.is_file():
                return file
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            return None
        return None


def make_server(port, app=None, env=None):
    env = os.environ if env is None else env
    access = WebAccess(env)
    visible_browser = env.get("QA_WEB_VISIBLE_BROWSER", "").strip().lower() == "true"
    if visible_browser and access.origin:
        raise ValueError("Visible browsers are local-only. Start the local agent on your own device without QA_WEB_PUBLIC_ORIGIN.")
    if app is None:
        # Use the documented local account file unless an explicit file was selected.
        # Copy the launch environment; credentials are loaded only by Runner.
        env = dict(env)
        if not env.get("QA_RUNNER_ENV_FILE") and DEFAULT_RUNNER_ENV_FILE.is_file():
            env["QA_RUNNER_ENV_FILE"] = str(DEFAULT_RUNNER_ENV_FILE)
        catalog = Catalog()
        storage = env.get("QA_WEB_RUN_DIR")
        runner = Runner(catalog, env, storage=Path(storage).expanduser().resolve() if storage else None)
        app = WebApp(catalog, runner, ModelClient(env))
    if access.origin:
        app.expose_artifacts = False
    app.visible_browser = visible_browser
    app.persist_browser_key()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    server.access = access
    return server


class Handler(BaseHTTPRequestHandler):
    def _session(self):
        token = self.headers.get(SESSION_HEADER)
        # Only state initialization may create a window. Cookies are shared by tabs
        # and must never select an agent account or authorize a run download.
        if token == "new" and self.path == "/api/state" and self.command == "GET":
            session, token = self.server.app.browser_session(None)
            self.session_token = token
            return session
        if self.server.app._browser_id(token) is None:
            self._json(409, {"error": "Refresh this agent window to start its private session."})
            return None
        session, _ = self.server.app.browser_session(token)
        return session

    def _origin(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        if host in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return f"http://{host}"
        if host and host == self.server.access.host:
            return self.server.access.origin
        return None

    def _authorized(self):
        expected = self.server.access.authorization
        provided = self.headers.get("Authorization", "").encode()
        if expected is None or hmac.compare_digest(expected, provided):
            return True
        self._json(401, {"error": "Sign in to Grants QA."})
        return False

    def _headers(self, status, kind, length, disposition=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        token = getattr(self, "session_token", None)
        if token:
            self.send_header(SESSION_HEADER, token)
            self.send_header("Set-Cookie", f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
        self.send_header("Referrer-Policy", "no-referrer")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Grants QA"')
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        self.end_headers()

    def _json(self, status, value):
        payload = json.dumps(value).encode()
        self._headers(status, "application/json; charset=utf-8", len(payload))
        self.wfile.write(payload)

    def do_GET(self):
        if not self._origin():
            return self._json(403, {"error": "Open the agent at its local address."})
        if not self._authorized():
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            file, kind = ASSETS[path]
            payload = (STATIC / file).read_bytes()
            self._headers(200, kind, len(payload))
            self.wfile.write(payload)
            return
        if path == "/api/recovery":
            from .recovery import snapshot
            session = self._session()
            if session is None:
                return
            with session.turn_lock:
                if not session.account_type:
                    return self._json(200, {"recovery": {"phase": "inactive", "email": "",
                                                        "message": "Choose an agent account first."}})
                return self._json(200, {"recovery": snapshot(session)})
        if path == "/api/progress":
            from .progress import snapshot
            session=self._session()
            if session is None:
                return
            operation=parse_qs(urlsplit(self.path).query).get('operation',[''])[0]
            return self._json(200,snapshot(session,operation))
        if path == "/api/state":
            session = self._session()
            if session is None:
                return
            return self._json(200, self.server.app.state(session))
        match = re.fullmatch(r"/api/proof/([0-9a-f]{32})", path)
        if match:
            session = self._session()
            if session is None:
                return
            try:
                session.require_selected_account()
                result = session.chat.get_result(match[1])
            except ValueError:
                return self._json(404, {"error": "That screenshot is unavailable."})
            file = self.server.app.proof(session.runner, match[1], result)
            if file is not None:
                with file.open("rb") as source:
                    self._headers(200, "image/jpeg", file.stat().st_size)
                    shutil.copyfileobj(source, self.wfile)
                return
        match = re.fullmatch(r"/api/artifacts/([0-9a-f]{32})/([0-9]{1,3})", path)
        if match:
            session = self._session()
            if session is None:
                return
            try:
                session.require_selected_account()
                result = session.chat.get_result(match[1])
            except ValueError:
                return self._json(404, {"error": "That artifact is unavailable."})
            file = self.server.app.artifact(session.runner, match[1], int(match[2]), result)
            if file is not None:
                name = re.sub(r"[^A-Za-z0-9_.-]", "_", file.name)
                with file.open("rb") as source:
                    self._headers(200, "application/octet-stream", file.stat().st_size,
                                  f'attachment; filename="{name}"')
                    shutil.copyfileobj(source, self.wfile)
                return
        self._json(404, {"error": "That resource is unavailable."})

    def do_POST(self):
        origin = self._origin()
        if self.path == MODEL_API_PATH and self.server.access.forward_model and origin == self.server.access.origin:
            return self._forward_model()
        if not origin or self.headers.get("Origin") != origin:
            return self._json(403, {"error": "Send chat requests from the Grants QA UI."})
        if not self._authorized():
            return
        if self.path not in {"/api/chat", "/api/session", "/api/client-create", "/api/client-edit",
                             "/api/project-create", "/api/project-edit", "/api/report-action", "/api/recovery"}:
            return self._json(404, {"error": "That resource is unavailable."})
        if self.headers.get_content_type() != "application/json":
            return self._json(415, {"error": "Send a JSON chat message."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= (400_000 if self.path == "/api/report-action" else 12_000):
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError):
            return self._json(400, {"error": "Send a valid JSON request."})

        app = self.server.app
        session = self._session()
        if session is None:
            return
        if not session.turn_lock.acquire(blocking=False):
            return self._json(409, {"error": "This agent window already has a request in progress."})
        if not app.action_slots.acquire(blocking=False):
            session.turn_lock.release()
            return self._json(503, {"error": "The agent is at capacity. Retry shortly; your account and selections are unchanged."})
        runner = session.runner
        from .progress import begin
        progress = None
        try:
            progress = begin(session, self.headers.get("X-Grants-Progress"))
            reply = self._handle_turn(session, payload)
            if (isinstance(reply, dict) and self.headers.get("X-Grants-Editors") != "1"
                    and ({"client_edit_form", "project_edit_form"}.intersection(reply)
                         or "projects" in reply.get("client_action", {}))):
                session.client_action = None
                reply = {"reply": "Refresh Grants QA to load the new editor, then reopen the edit action.",
                         "client_action_resolved": True}
            state = app.state(session)
        except ValueError as error:
            return self._json(400, {"error": str(error)} |
                              ({"state": app.state(session)} if self.path == "/api/session" else {}))
        except Exception:
            logging.exception("Local QA chat failed")
            return self._json(500, {"error": "The local agent encountered an error. Check the server terminal."} |
                              ({"state": app.state(session)} if self.path == "/api/session" else {}))
        finally:
            runner.visible_client_cancel = False
            runner.progress_context = None
            session.runner.progress_context = None
            if progress is not None:
                progress.done = True
            current_progress = getattr(session, "progress", None)
            if current_progress is not None:
                current_progress.done = True
            session.turn_lock.release()
            app.action_slots.release()
        self._json(200, {"state": state} | (reply if isinstance(reply, dict) else {"reply": reply}))

    def _handle_turn(self, session, payload):
        from .catalog import NO_SIGNED_IN_USER
        from .chat import is_agent_sign_out_request, is_sign_out_request
        agent_signout_chat = self.path == '/api/chat' and is_agent_sign_out_request(payload.get('message'))
        agent_signout = (self.path == "/api/session" and payload.get("mode") == "signout") or agent_signout_chat
        grants_signout = self.path == "/api/chat" and not agent_signout_chat and is_sign_out_request(payload.get("message"))
        if ((agent_signout and not session.logged_in()) or
                (grants_signout and (not session.logged_in() or not session.runner.has_saved_auth()))):
            return NO_SIGNED_IN_USER
        if self.path != "/api/session" or payload.get("mode") not in {"default", "personal", "signout"}:
            session.require_selected_account()
        if session.application_status == 'signed_out':
            message = payload.get('message', '')
            intent = ' '.join(message.lower().strip().rstrip('?.!').split()) if isinstance(message, str) else ''
            entry_suites = [suite for suite in session.chat.catalog.list_suites() if suite.get('area') in {'Sign-in', 'Forgot Password'}]
            auth_entry = (self.path == '/api/chat' and (intent == '/auth' or any(
                intent in {'/run ' + suite['id'], suite['title'].lower(), *(alias.lower() for alias in suite['aliases'])}
                for suite in entry_suites)))
            account_action = self.path == '/api/session' and payload.get('mode') in {'default', 'personal', 'signout'}
            recovery_action = self.path == '/api/recovery'
            if not (auth_entry or account_action or recovery_action or agent_signout_chat):
                return 'Sign in to Grants using Check sign-in in the Sign-in module before performing this action.'
        if self.path != "/api/session" and session.application_status != 'signed_out':
            session.application_status = ""
        if self.path == "/api/recovery":
            from .recovery import handle_recovery
            return {"reply": "Password recovery", "recovery": handle_recovery(session, payload)}
        if self.path == "/api/report-action":
            from .report_flow import submit_report_form
            return submit_report_form(self, session, payload)
        if self.path == "/api/client-create":
            return self._submit_client_form(session, payload)
        if self.path == "/api/client-edit":
            return self._submit_client_edit(session, payload)
        if self.path == "/api/project-create":
            return self._submit_project_form(session, payload)
        if self.path == "/api/project-edit":
            return self._submit_project_edit(session, payload)
        if self.path == "/api/chat":
            message = payload.get("message")
            if not isinstance(message, str) or not 0 < len(message.strip()) <= 2_000:
                raise ValueError("Enter a message of up to 2,000 characters.")
            message = message.strip()
            from .recovery import begin_password_change, begin_recovery, is_password_change_request, is_recovery_request
            if is_password_change_request(message):
                return begin_password_change(session)
            if is_recovery_request(message):
                return begin_recovery(session)
            from .report_flow import request_report
            report_reply = request_report(self, session, payload | {"message": message})
            if report_reply is not None:
                return report_reply
            reply = self._client_request(session, message, payload.get("client_choice"), payload.get("client_action"),
                                         payload.get("client_names"), payload.get("project_names"))
            return reply if reply is not None else session.turn(message)
        if payload.get("mode") == "signout":
            session.sign_out()
            return "Signed out of the agent. Choose an account to run checks again."
        if payload.get("mode") == "default":
            settings = session.default_runner.environment()
            if not all(settings.get(key, "").strip() for key in ("GRANTS_EMAIL", "GRANTS_PASSWORD")):
                raise ValueError("The configured account has no GRANTS_EMAIL and GRANTS_PASSWORD. "
                                 "Set them in local runner settings or select your account.")
            session.use_default()
            from .progress import begin
            begin(session, getattr(self, "headers", {}).get("X-Grants-Progress"))
            return session.complete_sign_in()
        if payload.get("mode") == "client":
            client = payload.get("client")
            if (not isinstance(client, str) or len(client) > 200 or
                    any(character in client for character in "\x00\r\n")):
                raise ValueError("Enter the exact QA client name.")
            session.use_client(client.strip())
            return ("Project checks will use the QA client you entered." if client.strip() else
                    "Project checks will use the configured QA client when available.")
        if payload.get("mode") == "personal":
            email = payload.get("email")
            password = payload.get("password")
            grants_url = payload.get("url", "")
            if not (isinstance(email, str) and 0 < len(email.strip()) <= 254 and
                    isinstance(password, str) and 0 < len(password) <= 1024 and
                    not any(character in email + password for character in "\x00\r\n") and
                    isinstance(grants_url, str) and len(grants_url) <= 2048 and
                    not any(character in grants_url for character in "\x00\r\n")):
                raise ValueError("Enter your Grants email and password.")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email.strip()):
                raise ValueError("Enter a valid Grants email address.")
            if not password.strip():
                raise ValueError("Enter your Grants password.")
            if not grants_url.strip():
                try:
                    session.default_runner._origin()
                except ValueError as error:
                    if "Set GRANTS_URL" in str(error):
                        raise ValueError("Enter your Grants QA URL, such as https://qa.example.test.") from None
                    raise
            session.use_personal(email.strip(), password, grants_url.strip() or None)
            from .progress import begin
            begin(session, getattr(self, "headers", {}).get("X-Grants-Progress"))
            return session.complete_sign_in()
        raise ValueError("Choose the configured QA account or your own account.")

    def _client_request(self, session, message, choice_token=None, action_token=None, client_names=None, project_names=None):
        if choice_token is None:
            action_reply = self._named_client_request(session, message, action_token, client_names, project_names)
            if action_reply is not None:
                return action_reply
        choice = session.client_choice
        if choice_token is not None and (not choice or choice_token != choice["token"]):
            raise ValueError("Choose Create a client to start a new request.")
        first, _, details = message.partition("\n")
        label, separator, _ = first.partition(":")
        supplying_fields = choice and separator and label.strip().lower() in CLIENT_CREATE_LABELS
        if choice and not supplying_fields:
            answer = re.sub(r"\s+", " ", message.lower().replace("’", "'")).strip(" .?!")
            answer = re.sub(r"^(?:yes|sure|okay|ok)[, ]+", "", answer)
            if _AUTO_CLIENT_ANSWER.fullmatch(answer):
                self._require_client_choice(session, choice)
                session.client_choice = None
                return {"reply": session.turn(f"/run {CLIENT_CREATE_ID}"), "client_choice_resolved": True}
            if answer in {"2", "custom", "my details", "form"} or _MANUAL_CLIENT_ANSWER.search(answer):
                self._require_client_choice(session, choice)
                return self._open_client_form(session, choice["fields"], choice["account"])
            if answer in {"cancel", "cancel creation", "cancel client creation"}:
                session.client_choice = None
                return {"reply": "Client creation canceled.", "client_choice_resolved": True}

        command = first.lower().split()
        creation_ids = LEGACY_CLIENT_CREATION_IDS | {CLIENT_FORM_ID}
        creation = client_creation_approach(first)
        if (len(command) == 2 and command[0] == "/run" and command[1] in creation_ids) or creation or supplying_fields:
            session.require_selected_account()
            if supplying_fields:
                self._require_client_choice(session, choice)
                details = message
            if not details.strip():
                if creation == "cleanup" or command == ["/run", "client.create.saved"]:
                    return session.turn("/run client.create.saved")
                if command == ["/run", CLIENT_CREATE_ID]:
                    return session.turn(f"/run {CLIENT_CREATE_ID}")
                settings = session.runner.environment()
                token = secrets.token_urlsafe(24)
                name = re.search(r"\b(?:named|called)\s+(.+)$", first, re.IGNORECASE)
                fields = {"name": name[1].strip().strip("\"'")} if name else {}
                session.client_action = None
                session.client_choice = {"token": token, "account": self._selected_account(session, settings),
                                         "fields": fields}
                return {"reply": CLIENT_CREATE_QUESTION, "client_choice": token}
            fields = {}
            for line in details.splitlines():
                if not line.strip():
                    continue
                label, separator, value = line.partition(":")
                field = CLIENT_CREATE_LABELS.get(label.strip().lower())
                if not separator or not field or field in fields:
                    raise ValueError("Choose Enter my details and use the labels in the client form.")
                fields[field] = value.strip()
            settings = session.runner.environment()
            return self._open_client_form(session, fields, self._selected_account(session, settings))

        if choice and not message.startswith("/"):
            return {"reply": "Choose Auto-generate values, Enter my details, or type cancel.",
                    "client_choice": choice["token"]}
        return None

    def _named_client_request(self, session, message, token, client_names, project_names):
        action = session.client_action
        if ((token is not None or client_names is not None or project_names is not None)
                and (not action or token != action["token"])):
            raise ValueError("Start a new client action to use those choices.")
        command = message.lower().split()
        delete_menu = message.lower().rstrip("?.!") in {
            "delete a client by name", "delete client by name", "delete clients", "delete multiple clients",
        }
        deletion = None if delete_menu or token else named_delete_request(message)
        kept_delete = None if token else kept_delete_request(message)
        kept_command = not token and command[:1] == ["/delete-kept"]
        edit = None if token else _NAMED_CLIENT_EDIT.fullmatch(message)
        wants_delete = deletion or kept_delete or kept_command or delete_menu or command == ["/run", CLIENT_DELETE_FORM_ID]
        wants_edit = edit or command == ["/run", CLIENT_EDIT_ID]
        wants_project = command == ["/run", "project.create.saved"] or (not token and project_creation_request(message))
        wants_project_edit = ((len(command) == 2 and command[0] == "/run"
                               and command[1] in {PROJECT_EDIT_ID, PROJECT_RENAME_CHECK_ID})
                              or (not token and _PROJECT_EDIT_REQUEST.fullmatch(message)))
        wants_project_delete = command == ["/run", PROJECT_DELETE_ID] or (not token and _PROJECT_DELETE_REQUEST.fullmatch(message))
        if wants_project_delete:
            deletion = kept_delete = edit = None
            wants_delete = wants_edit = False
        wants_picker = wants_delete or wants_edit or wants_project or wants_project_edit or wants_project_delete
        confirmation = re.fullmatch(r"confirm delete\s+(.+)", message, re.IGNORECASE)
        if not wants_picker:
            if not action:
                if confirmation:
                    raise ValueError("Select the clients again before confirming deletion.")
                return None
            if token is None and (message.startswith("/") or client_creation_approach(message.partition("\n")[0])):
                return None

        session.require_selected_account()
        account = self._selected_account(session, session.runner.environment())
        answer = message.strip()
        if wants_picker:
            match = kept_delete or deletion or edit
            answer = message.partition(" ")[2].strip() if kept_command else ""
            if match:
                answer = (match[1] or "").strip().strip("\"'")
            session.client_choice = None
            session.client_action = None
            result = session.runner.list_selectable_clients(session.browser_id)
            if result["outcome"] != "passed" or "client_candidates" not in result:
                return {"reply": result["detail"], "client_action_resolved": True}
            if wants_project or wants_project_edit or wants_project_delete:
                kind = "project-delete" if wants_project_delete else "project-edit" if wants_project_edit else "project"
            else:
                kind = "delete" if wants_delete else "edit"
            action = {"kind": kind, "phase": "select", "account": account,
                      "clients": self._client_options(result["client_candidates"], kind)}
        elif action["account"] != account or time.monotonic() >= action["expires"]:
            session.client_action = None
            raise ValueError("Start the client action again for the selected Grants account.")
        elif answer.lower() in {"cancel", "cancel deletion", "cancel edit", "cancel rename"}:
            session.client_action = None
            if action.get('report_return'):
                from .report_flow import ReportFlow
                return ReportFlow(self, session).resume_after_project(action['report_return']) | {
                    'project_canceled': True, 'client_action_resolved': True}
            canceled = {"project": "Project creation canceled.", "project-edit": "Project edit canceled.",
                        "project-delete": "Project deletion canceled."}.get(
                action["kind"], "Client action canceled.")
            return {"reply": canceled, "client_action_resolved": True,
                    "project_canceled": action["kind"] in {"project", "project-edit", "project-delete"},
                    "client_edit_closed": action["kind"] == "edit"}

        if action["phase"] == "project-details":
            return self._choose_project_details(session, action, answer)
        if action["phase"] == "project-form":
            return {"reply": "Complete the project form above and choose Create project."}
        if action["phase"] == "project-edit-form":
            return {"reply": "Update the project details in the form above and choose Save changes."}
        if action["phase"] == "project-select":
            if action["kind"] == "project-delete":
                return self._choose_project_to_delete(session, action, project_names if project_names is not None else [answer])
            return self._choose_project_to_edit(session, action, project_names if project_names is not None else [answer])
        if action["phase"] == "project-delete-confirm":
            if answer.lower() != "confirm deletion":
                return self._confirm_project_deletion(session, action)
            # Consume the confirmation before executing so a double click cannot replay it.
            session.client_action = None
            run_id = session.runner.delete_project(action["selected"][0], action["project"], session.browser_id)
            session.chat.last_runs = [run_id]
            return {"reply": session.chat.command(f"/result {run_id}"), "client_action_resolved": True}
        if action["phase"] == "edit-form":
            return {"reply": "Update the client details in the form above and choose Save changes."}

        if action["phase"] == "confirm":
            names = action["selected"]
            confirmed = answer.lower() == "confirm deletion" or (len(names) == 1 and confirmation
                                                                 and confirmation[1].strip() == names[0])
            if not confirmed:
                return self._confirm_client_deletion(session, action)
            session.client_action = None
            session.chat.last_runs = [session.runner.delete_selected_clients(names, session.browser_id)]
            return {"reply": session.chat.command("/last"), "client_action_resolved": True}

        if client_names is None:
            client_names = [answer] if answer else []
        options = action["clients"]
        allowed = {option["name"] for option in options if not option["reason"]}
        multiple = action["kind"] == "delete"
        if (isinstance(client_names, list) and client_names and (multiple or len(client_names) == 1)
                and all(isinstance(name, str) and name in allowed for name in client_names)):
            action["selected"] = list(dict.fromkeys(client_names))
            if action["kind"] in {"project-edit", "project-delete"}:
                result = session.runner.list_projects(action["selected"][0], session.browser_id)
                if result["outcome"] != "passed":
                    return self._show_client_picker(session, action, result["detail"])
                if not result.get("project_candidates"):
                    return self._show_client_picker(session, action, "That client has no projects in Grants.")
                action["projects"] = self._project_options(result["project_candidates"], action["kind"])
                return self._show_project_picker(session, action)
            if action["kind"] == "project":
                result = session.runner.project_form_options(action["selected"][0], session.browser_id)
                if result["outcome"] != "passed" or "project_options" not in result:
                    return self._show_client_picker(session, action, result["detail"])
                action["project_options"] = result["project_options"]
                return self._show_project_choices(session, action)
            return (self._confirm_client_deletion(session, action) if multiple
                    else self._show_client_edit_form(session, action))
        previous = "Choose an available client from the list." if client_names and allowed else None
        return self._show_client_picker(session, action, previous)

    def _show_client_picker(self, session, action, previous=None):
        options = action["clients"]
        if not options:
            return {"reply": "Manage Clients shows no clients for the selected Grants account.",
                    "client_action_resolved": True}
        kind = action["kind"]
        question = {"delete": "Select one or more clients to delete.",
                    "edit": "Which client's details would you like to edit?",
                    "project-edit": "Which client has the project you want to edit?",
                    "project-delete": "Which client has the project you want to delete?",
                    "project": "Which client should I create the project for?"}[kind]
        if all(option["reason"] for option in options):
            question = "There are no clients available for this action. Review the reasons below."
        if previous:
            question = f"{previous}\n\n{question}"
        response = self._client_action_prompt(session, action, "select", question, "Cancel")
        response["client_action"].update(clients=options, multiple=kind == "delete")
        return response

    @staticmethod
    def _client_options(candidates, kind):
        clients = {}
        for client in candidates:
            name = client["name"]
            reason = ""
            if name in clients:
                reason = "More than one client has this name."
            elif not 0 < len(name) <= 200 or not name.isprintable():
                reason = "This name can be edited in Grants."
            elif kind == "edit" and not client["can_rename"]:
                reason = "Grants does not show an Edit button."
            empty_project_client = (not reason and kind in {"reports", "project-edit", "project-delete"}
                                    and client.get("project_count") == 0)
            if empty_project_client:
                reason = "This client has 0 projects."
            option = {"name": name, "reason": reason}
            if empty_project_client:
                option['no_projects'] = True
            if kind == 'reports' and empty_project_client:
                option['can_create_project'] = True
            if kind == "delete":
                count = client.get("project_count")
                count_label = f"{count} {'project' if count == 1 else 'projects'}" if count is not None else ""
                notice = "" if client["can_delete"] else "Grants does not show a Delete button."
                option["note"] = " · ".join(filter(None, (count_label, notice)))
            clients[name] = option
        return sorted(clients.values(), key=lambda client: client["name"].casefold())

    def _show_project_choices(self, session, action, previous=None):
        client = action["selected"][0]
        question = f"How would you like to fill the project details for {client}?"
        reply = f"{previous}\n\n{question}" if previous else question
        return self._client_action_prompt(session, action, "project-details", reply,
                                          "Auto-generate values", "Enter my details", "Cancel")

    @staticmethod
    def _project_options(candidates, kind="project-edit"):
        options = {}
        for project in candidates:
            name = project["name"]
            reason = ""
            if name in options:
                reason = "More than one project has this name."
            elif not name.strip().isprintable() or not name.strip():
                reason = "This project can be opened directly in Grants."
            elif kind == "project-delete":
                if not project.get("can_delete"):
                    reason = "Grants does not show an enabled Delete button."
            elif project.get("baseline_submitted"):
                reason = "Baseline submitted — cannot edit project."
            elif not project["can_edit"]:
                reason = "Grants does not show an Edit button."
            options[name] = {"name": name, "reason": reason}
        return sorted(options.values(), key=lambda project: project["name"].casefold())

    def _show_project_picker(self, session, action, previous=None):
        client = action["selected"][0]
        verb = "delete" if action["kind"] == "project-delete" else "edit"
        question = f"Which project in {client} would you like to {verb}?"
        if all(project["reason"] for project in action["projects"]):
            question = f"Grants shows no projects available to {verb} for {client}."
        response = self._client_action_prompt(session, action, "project-select",
                                              f"{previous}\n\n{question}" if previous else question, "Cancel")
        response["client_action"]["projects"] = action["projects"]
        return response

    def _choose_project_to_delete(self, session, action, names):
        allowed = {option["name"] for option in action["projects"] if not option["reason"]}
        if not (isinstance(names, list) and len(names) == 1 and isinstance(names[0], str) and names[0] in allowed):
            return self._show_project_picker(session, action, "Choose one available project from the list.")
        action["project"] = names[0]
        return self._confirm_project_deletion(session, action)

    def _confirm_project_deletion(self, session, action):
        return self._client_action_prompt(session, action, "project-delete-confirm",
            f"Delete {action['project']} from {action['selected'][0]}?\n"
            "This permanently deletes the selected project and may affect its associated reports.",
            "Confirm deletion", "Cancel")

    def _choose_project_to_edit(self, session, action, names):
        allowed = {option["name"] for option in action["projects"] if not option["reason"]}
        if not (isinstance(names, list) and len(names) == 1 and isinstance(names[0], str) and names[0] in allowed):
            return self._show_project_picker(session, action, "Choose one available project from the list.")
        client = action["selected"][0]
        project = names[0]
        result = session.runner.project_edit_details(client, project, session.browser_id)
        if result["outcome"] != "passed" or "project_edit_details" not in result:
            if result.get("stage") == "baseline":
                self._disable_submitted_project(action, project)
            return self._show_project_picker(session, action, result["detail"])
        action.update(project=project, project_details=result["project_edit_details"])
        response = self._client_action_prompt(session, action, "project-edit-form",
                                              f"Edit the saved details for {project}, then choose Save changes.")
        return {"reply": response["reply"], "client_action_resolved": True, "project_edit_form": {
            "token": action["token"], "client": client, **action["project_details"]
        }}

    def _choose_project_details(self, session, action, answer):
        answer = re.sub(r"\s+", " ", answer.lower().replace("’", "'")).strip(" .?!")
        options = action["project_options"]
        if _AUTO_CLIENT_ANSWER.fullmatch(answer):
            if "generated_fields" not in action:
                action["generated_fields"] = session.runner.generated_project_fields(options)
            return self._save_project(session, action, action["generated_fields"])
        if answer in {"2", "custom", "my details", "form"} or _MANUAL_CLIENT_ANSWER.search(answer):
            response = self._client_action_prompt(session, action, "project-form",
                                                  f"Enter the project details for {action['selected'][0]}.")
            return {"reply": response["reply"], "client_action_resolved": True,
                    "project_form": {"token": action["token"], "client": action["selected"][0],
                                     "default_status": secrets.choice(options["statuses"])["value"], **options}}
        return self._show_project_choices(session, action, "Choose Auto-generate values or Enter my details.")

    def _submit_project_form(self, session, fields):
        session.require_selected_account()
        action = session.client_action
        account = self._selected_account(session, session.runner.environment())
        if (not action or action["phase"] != "project-form" or action["account"] != account
                or action["token"] != fields.get("form_id") or time.monotonic() >= action["expires"]):
            raise ValueError("Open Create a project again to continue with the selected Grants account.")
        return self._save_project(session, action, fields)

    def _submit_project_edit(self, session, fields):
        session.require_selected_account()
        action = session.client_action
        account = self._selected_account(session, session.runner.environment())
        if (not action or action["phase"] != "project-edit-form" or action["account"] != account
                or action["token"] != fields.get("form_id") or time.monotonic() >= action["expires"]):
            raise ValueError("Open Edit project details again to continue with the selected Grants account.")
        run_id = session.runner.update_project(action["selected"][0], action["project"], fields,
                                               action["project_details"], session.browser_id)
        session.chat.last_runs = [run_id]
        result = session.chat.get_result(run_id)
        if result.get("stage") == "baseline":
            self._disable_submitted_project(action, action["project"])
            action.pop("project_details", None)
            return self._show_project_picker(session, action, result["detail"]) | {"project_edit_closed": True}
        closed = result["outcome"] == "passed" or result["stage"] == "conflict"
        if closed:
            session.client_action = None
        return {"reply": session.chat.command(f"/result {run_id}"), "project_edit_closed": closed}

    @staticmethod
    def _disable_submitted_project(action, name):
        for option in action["projects"]:
            if option["name"] == name:
                option["reason"] = "Baseline submitted — cannot edit project."

    def _save_project(self, session, action, fields):
        client = action["selected"][0]
        run_id = session.runner.create_project(client, fields, action["project_options"], session.browser_id,
                                               auto_dates=action["phase"] == "project-details")
        session.chat.last_runs = [run_id]
        result = session.chat.get_result(run_id)
        reply = session.chat.command(f"/result {run_id}")
        saved = result["outcome"] == "passed"
        if saved:
            session.client_action = None
            if action.get('report_return'):
                from .report_flow import ReportFlow
                response = ReportFlow(self, session).resume_after_project(
                    action['report_return'], result.get('project_name') or fields['name'])
                response['reply'] = reply + '\n\n' + response['reply']
                return response | {'project_created': True, 'client_action_resolved': True}
        elif action["phase"] == "project-details":
            if result["stage"] == "duplicate":
                action.pop("generated_fields", None)
            return self._show_project_choices(session, action, reply)
        return {"reply": reply, "project_created": saved, "client_action_resolved": saved}

    def _confirm_client_deletion(self, session, action):
        names = action["selected"]
        notes = {option["name"]: option["note"] for option in action["clients"]}
        names_text = "\n".join(f"• {name}" + (f" · {notes[name]}" if notes[name] else "") for name in names)
        prompt = (f"Confirm deletion of {len(names)} selected {'clients' if len(names) != 1 else 'client'}.\n"
                  f"{names_text}\n\nDeletion is permanent and may affect any projects under the selected clients.")
        return self._client_action_prompt(session, action, "confirm", prompt, "Confirm deletion", "Cancel")

    def _show_client_edit_form(self, session, action):
        client = action["selected"][0]
        result = session.runner.client_edit_details(client, session.browser_id)
        if result["outcome"] != "passed" or "client_details" not in result:
            return self._show_client_picker(session, action, result["detail"])
        action["client_details"] = result["client_details"]
        response = self._client_action_prompt(session, action, "edit-form",
                                              f"Edit the saved details for {client}, then choose Save changes.")
        return {"reply": response["reply"], "client_action_resolved": True,
                "client_edit_form": {"token": action["token"], "values": action["client_details"]}}

    def _submit_client_edit(self, session, fields):
        session.require_selected_account()
        action = session.client_action
        account = self._selected_account(session, session.runner.environment())
        if (not action or action["phase"] != "edit-form" or action["account"] != account
                or action["token"] != fields.get("form_id") or time.monotonic() >= action["expires"]):
            raise ValueError("Open Edit a client again to continue with the selected Grants account.")
        run_id = session.runner.update_client(action["selected"][0], fields, action["client_details"], session.browser_id)
        session.chat.last_runs = [run_id]
        result = session.chat.get_result(run_id)
        closed = result["outcome"] == "passed" or result["stage"] == "conflict"
        if closed:
            session.client_action = None
        return {"reply": session.chat.command(f"/result {run_id}"), "client_edit_closed": closed}

    @staticmethod
    def _client_action_prompt(session, action, phase, reply, *options):
        token = secrets.token_urlsafe(24)
        action.update(phase=phase, token=token, expires=time.monotonic() + 600)
        session.client_action = action
        return {"reply": reply, "client_action": {"token": token, "options": options}}

    @staticmethod
    def _selected_account(session, settings):
        return session.runner._origin(settings), settings.get("GRANTS_EMAIL", "").strip().casefold()

    def _require_client_choice(self, session, choice):
        session.require_selected_account()
        if choice["account"] != self._selected_account(session, session.runner.environment()):
            raise ValueError("Choose Create a client to start again for the selected account.")

    @staticmethod
    def _open_client_form(session, fields, account):
        nonce = secrets.token_hex(16)
        token = f"{nonce}.{Handler._client_form_signature(session, account, nonce)}"
        session.client_choice = None
        session.client_action = None
        return {"reply": "Fill in the client details below. Playwright will save and verify the client in Grants.",
                "client_form": token, "client_form_values": fields, "client_choice_resolved": True}

    @staticmethod
    def _client_form_signature(session, account, nonce):
        claim = json.dumps(("create-client", session.browser_id, account, nonce)).encode()
        return hmac.new(session.app.browser_key, claim, hashlib.sha256).hexdigest()

    def _submit_client_form(self, session, payload):
        session.require_selected_account()
        token = payload.get("form_id")
        form = re.fullmatch(r"([0-9a-f]{32})\.([0-9a-f]{64})", token) if isinstance(token, str) else None
        settings = session.runner.environment()
        account = self._selected_account(session, settings)
        if not form or not hmac.compare_digest(form[2], self._client_form_signature(session, account, form[1])):
            raise ValueError("This form has expired or belongs to a different account. Open Create a client again to continue.")
        receipt = session.runner.storage / "client-form-submissions" / form[1]
        if receipt.is_file():
            run_id = receipt.read_text().strip()
            return {"reply": session.chat.command(f"/result {run_id}"), "client_created": True}
        run_id = session.runner.create_named_client(payload, session.browser_id)
        session.chat.last_runs = [run_id]
        saved = session.chat.get_result(run_id)["outcome"] == "passed"
        if saved:
            receipt.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            pending = receipt.with_suffix(".tmp")
            pending.write_text(run_id + "\n")
            pending.replace(receipt)
        return {"reply": session.chat.command(f"/result {run_id}"), "client_created": saved}

    def _forward_model(self):
        if self.headers.get_content_type() != "application/json":
            return self._json(415, {"error": "Send an application/json model request."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= 1_048_576:
            return self._json(400, {"error": "Send a model request of up to 1 MiB."})
        upstream = http.client.HTTPConnection("127.0.0.1", LOCAL_GEMMA_PORT, timeout=120)
        try:
            upstream.request("POST", MODEL_API_PATH, self.rfile.read(size),
                             {"Content-Type": "application/json"})
            response = upstream.getresponse()
            payload = response.read(4_194_305)
            if len(payload) > 4_194_304:
                return self._json(502, {"error": "The local model returned an oversized response."})
        except (OSError, http.client.HTTPException):
            return self._json(502, {"error": "The local Gemma API did not respond."})
        finally:
            upstream.close()
        self._headers(response.status, "application/json; charset=utf-8", len(payload))
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


def serve(port, env=None):
    with make_server(port, env=env) as server:
        print(f"Grants QA is ready at http://127.0.0.1:{server.server_port}", flush=True)
        print("Browser mode: visible Chrome on this device." if server.app.visible_browser
              else "Browser mode: background browsers; no host desktop windows.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
