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
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .catalog import CLIENT_DELETE_FORM_ID, CLIENT_FORM_ID, LEGACY_CLIENT_CREATION_IDS, Catalog
from .chat import CLIENT_FORM_PROMPT, Chat, client_creation_approach, named_delete_request
from .model_client import ModelClient, ProviderError
from .runner import NAMED_CLIENT_ACTIONS, Runner

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
RUN_FIELDS = (
    "run_id", "suite_id", "selector", "outcome", "detail", "stage",
    "elapsed_seconds", "counts", "cleanup", "rerun_of", "sample_client", "sample_state", "full_page_proof", "client_name", "steps",
)
ARTIFACT_NAMES = {
    "testng-results.xml": "TestNG report",
    "ExtentReport.html": "Extent report",
    "maven.log": "Maven log",
}
MODEL_API_PATH = "/v1/chat/completions"
SESSION_COOKIE = "grants_qa_session"
SESSION_IDLE_SECONDS = 8 * 60 * 60
REAUTHENTICATE = "Sign in again with your Grants account, or explicitly choose the configured account."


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
        self.default_runner = app.runner
        self.runner = app.runner
        self.browser_id = browser_id
        self.browser_dir = app.runner.storage / "browsers" / browser_id
        self.personal_preference = self.browser_dir / "personal"
        self.chat = Chat(app.catalog, self.runner, app.model, include_evidence=False, browser_id=browser_id)
        self.private_dir = None
        self.client_override = None
        self.client_form = None
        self.delete_form = None
        self.delete_target = None
        self.last_seen = time.monotonic()

    @property
    def needs_personal_login(self):
        return self.private_dir is None and self.personal_preference.is_file()

    def require_selected_account(self):
        if self.needs_personal_login:
            raise ValueError(REAUTHENTICATE)

    def use_personal(self, email, password):
        env = self.default_runner.environment()
        env["GRANTS_URL"] = self.default_runner._origin(env)
        env.update(GRANTS_EMAIL=email, GRANTS_PASSWORD=password)
        self.use_default()
        self.private_dir = tempfile.TemporaryDirectory(prefix="grants-qa-personal-")
        identity = hashlib.sha256(f'{env["GRANTS_URL"]}\n{email.casefold()}'.encode()).hexdigest()
        self.browser_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.personal_preference.touch(mode=0o600)
        self.runner = Runner(self.chat.catalog, env, self.browser_dir / identity, self.client_override,
                             self.default_runner.retained_storage, Path(self.private_dir.name) / "auth")
        self.chat.runner = self.runner

    def expire_auth(self):
        if self.private_dir is not None:
            self.private_dir.cleanup()
            self.private_dir = None

    def use_default(self):
        self.chat.env = None
        self.chat.last_runs = []
        self.chat.private_run_ids.clear()
        self.client_form = None
        self.delete_form = None
        self.delete_target = None
        self.expire_auth()
        self.personal_preference.unlink(missing_ok=True)
        self.use_client(self.client_override)

    def use_client(self, client):
        self.client_override = client or None
        if self.private_dir is not None:
            self.runner.client_override = self.client_override
        elif self.client_override:
            self.runner = Runner(self.chat.catalog, self.default_runner.base_env,
                                 self.default_runner.storage, self.client_override,
                                 self.default_runner.retained_storage)
        else:
            self.runner = self.default_runner
        self.chat.runner = self.runner

    def turn(self, text):
        self.require_selected_account()
        self.chat.env = self.runner.environment()
        try:
            return self.chat.turn(text)
        finally:
            self.chat.env = None


class WebApp:
    def __init__(self, catalog=None, runner=None, model=None):
        self.catalog = catalog if catalog is not None else Catalog()
        self.runner = runner if runner is not None else Runner(self.catalog)
        self.model = model if model is not None else ModelClient()
        self.sessions = {}
        self.session_lock = threading.Lock()
        self.turn_lock = threading.Lock()
        self.expose_artifacts = True
        self.browser_key = secrets.token_bytes(32)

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
        with self.session_lock:
            for key, session in tuple(self.sessions.items()):
                if now - session.last_seen > SESSION_IDLE_SECONDS:
                    session.expire_auth()
                    del self.sessions[key]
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
        return session, new_token

    def state(self, session):
        provider = {"gemma": "Gemma", "openai": "OpenAI"}.get(self.model.provider, "Model")
        try:
            self.model._request("")
            configured = True
        except ProviderError:
            configured = False
        try:
            saved_auth = not session.needs_personal_login and session.runner.saved_auth_path().is_file()
            qa_configured = True
        except ValueError:
            saved_auth = False
            qa_configured = False
        try:
            env = session.runner.environment()
        except ValueError:
            env = {}
        try:
            kept = session.runner.kept_clients() if saved_auth else []
        except (OSError, ValueError):
            kept = []
        return {
            "provider": provider, "model_configured": configured,
            "qa_configured": qa_configured, "saved_auth": saved_auth,
            "personal_account": session.private_dir is not None or session.needs_personal_login,
            "account_email": "" if session.needs_personal_login else env.get("GRANTS_EMAIL", "").strip(),
            "client_configured": bool(env.get("GRANTS_TEST_CLIENT", "").strip()),
            "custom_client": bool(session.client_override),
            "kept_clients": kept,
            "suites": self.catalog.list_checks(),
            "runs": [] if session.needs_personal_login else
                    self.recent_runs(session.runner, session.chat.private_run_ids, session.browser_id),
        }

    def recent_runs(self, runner, private_run_ids=(), browser_id=None):
        paths = list((runner.storage / "runs").glob("*/result.json"))
        paths.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
        recent = []
        for path in paths:
            try:
                result = runner.get_run_result(path.parent.name)
                browser_owns_run = browser_id and result.get("browser_id") == browser_id
                if result.get("private") and not browser_owns_run and path.parent.name not in private_run_ids:
                    continue
                artifacts = []
                evidence = result["evidence"] if self.expose_artifacts else []
                for index, name in enumerate(evidence):
                    filename = Path(name).name
                    label = ARTIFACT_NAMES.get(filename, "Screenshot")
                    if self.artifact(runner, path.parent.name, index, result):
                        artifacts.append({"label": label, "url": f"/api/artifacts/{path.parent.name}/{index}"})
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
            suite = NAMED_CLIENT_ACTIONS.get(result["suite_id"]) or self.catalog.require(result["suite_id"])
            filename = suite.get("proof")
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
    if app is None:
        catalog = Catalog()
        storage = env.get("QA_WEB_RUN_DIR")
        runner = Runner(catalog, env, storage=Path(storage).expanduser().resolve() if storage else None)
        app = WebApp(catalog, runner, ModelClient(env))
    if access.origin:
        app.expose_artifacts = False
    app.persist_browser_key()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    server.access = access
    return server


class Handler(BaseHTTPRequestHandler):
    def _session(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            pass
        morsel = cookie.get(SESSION_COOKIE)
        session, token = self.server.app.browser_session(morsel.value if morsel else None)
        self.session_cookie = token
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
        token = getattr(self, "session_cookie", None)
        if token:
            secure = "; Secure" if self._origin().startswith("https://") else ""
            self.send_header("Set-Cookie", f"{SESSION_COOKIE}={token}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Strict{secure}")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Grants QA"')
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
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
        if path == "/api/state":
            return self._json(200, self.server.app.state(self._session()))
        match = re.fullmatch(r"/api/proof/([0-9a-f]{32})", path)
        if match:
            session = self._session()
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
        if self.path not in {"/api/chat", "/api/session", "/api/client-create", "/api/client-delete"}:
            return self._json(404, {"error": "That resource is unavailable."})
        if self.headers.get_content_type() != "application/json":
            return self._json(415, {"error": "Send a JSON chat message."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 12_000:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError):
            return self._json(400, {"error": "Send a valid JSON request."})

        app = self.server.app
        if not app.turn_lock.acquire(blocking=False):
            return self._json(409, {"error": "A chat request is already processing. Try again when it finishes."})
        try:
            session = self._session()
            reply = self._handle_turn(session, payload)
            state = app.state(session)
        except ValueError as error:
            return self._json(400, {"error": str(error)})
        except Exception:
            logging.exception("Local QA chat failed")
            return self._json(500, {"error": "The local agent encountered an error. Check the server terminal."})
        finally:
            app.turn_lock.release()
        self._json(200, {"state": state} | (reply if isinstance(reply, dict) else {"reply": reply}))

    def _handle_turn(self, session, payload):
        if self.path == "/api/chat":
            message = payload.get("message")
            if not isinstance(message, str) or not 0 < len(message.strip()) <= 2_000:
                raise ValueError("Enter a message of up to 2,000 characters.")
            command = message.strip().lower().split()
            deletion = named_delete_request(message)
            if deletion or command == ["/run", CLIENT_DELETE_FORM_ID]:
                session.delete_form = secrets.token_urlsafe(24)
                session.delete_target = None
                suggested_name = (deletion[1] or "").strip().strip('"\'') if deletion else ""
                return {"reply": "Enter the exact client name. I’ll find it in Grants and show you what matched before you can confirm deletion.",
                        "client_delete_form": session.delete_form, "suggested_name": suggested_name}
            creation_command = (len(command) == 2 and command[0] == "/run" and
                                (command[1] == CLIENT_FORM_ID or command[1] in LEGACY_CLIENT_CREATION_IDS))
            if creation_command or client_creation_approach(message):
                session.client_form = secrets.token_urlsafe(24)
                return {"reply": CLIENT_FORM_PROMPT, "client_form": session.client_form}
            return session.turn(message.strip())
        if self.path == "/api/client-create":
            session.require_selected_account()
            if not session.client_form or payload.get("form_id") != session.client_form:
                raise ValueError("Ask “Create client” to open a new form.")
            run_id = session.runner.create_named_client(payload, session.browser_id)
            session.client_form = None
            session.chat.private_run_ids.add(run_id)
            session.chat.last_runs = [run_id]
            return session.chat.command("/last")
        if self.path == "/api/client-delete":
            session.require_selected_account()
            settings = session.runner.environment()
            account = (session.runner._origin(settings), settings.get("GRANTS_EMAIL", "").strip().casefold())
            if payload.get("action") == "confirm":
                target = session.delete_target
                if (not target or payload.get("form_id") != target["token"] or
                        target["account"] != account or time.monotonic() >= target["expires"]):
                    raise ValueError("Find the exact client again before confirming deletion.")
                session.delete_target = None
                run_id = session.runner.check_named_client(target["name"], session.browser_id, delete=True)
                session.chat.last_runs = [run_id]
                return session.chat.command("/last")
            if (payload.get("action") != "lookup" or not session.delete_form or
                    payload.get("form_id") != session.delete_form):
                raise ValueError("Choose Delete a client by name to start a lookup.")
            name = payload.get("name")
            run_id = session.runner.check_named_client(name, session.browser_id)
            session.delete_form = None
            session.chat.last_runs = [run_id]
            result = session.chat.get_result(run_id)
            reply = session.chat.command("/last")
            if result["outcome"] != "passed":
                return reply
            token = secrets.token_urlsafe(24)
            session.delete_target = {"token": token, "name": name.strip(), "account": account,
                                     "expires": time.monotonic() + 600}
            return {"reply": reply, "confirm_delete": token, "client_name": name.strip()}
        if payload.get("mode") == "default":
            session.use_default()
            return session.turn("/auth")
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
            if not (isinstance(email, str) and 0 < len(email.strip()) <= 254 and
                    isinstance(password, str) and 0 < len(password) <= 1024 and
                    not any(character in email + password for character in "\x00\r\n")):
                raise ValueError("Enter your Grants email and password.")
            session.use_personal(email.strip(), password)
            return session.turn("/auth")
        raise ValueError("Choose the configured QA account or your own account.")

    def _forward_model(self):
        if self.headers.get_content_type() != "application/json":
            return self._json(415, {"error": "Send an application/json model request."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= 1_048_576:
            return self._json(400, {"error": "Send a model request of up to 1 MiB."})
        upstream = http.client.HTTPConnection("127.0.0.1", 8080, timeout=120)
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


def serve(port):
    with make_server(port) as server:
        print(f"Grants QA is ready at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
