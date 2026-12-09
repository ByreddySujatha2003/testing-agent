import json
import os
import re

from .catalog import (CLIENT_CREATE_ID, CLIENT_EDIT_ID, KEPT_CLIENT_NAME_PATTERN, PROFILE_OPEN_ID,
                      PROFILE_UPDATE_ID, PROJECT_EDIT_ID, PROJECT_RENAME_CHECK_ID, SIGN_OUT_ID, UnknownSuite)
from .model_client import ProviderError

_ACTIONS = {"list", "run", "last_result", "rerun_failed", "clarify", "uncovered"}


def is_sign_out_request(text):
    if not isinstance(text, str):
        return False
    intent = " ".join(text.lower().strip().rstrip("?.!").split())
    return intent == "/run " + SIGN_OUT_ID or bool(re.fullmatch(
        r"(?:(?:please|can you|could you|test) )?(?:sign[ -]?(?:me )?out|log[ -]?(?:me )?out)"
        r"(?: (?:of|from) (?:the )?(?:agent|grants(?: application)?))?(?: please)?", intent))


def is_agent_sign_out_request(text):
    return is_sign_out_request(text) and bool(re.search(r"(?:of|from) (?:the )?agent(?: please)?[?.!]*$", text.strip(), re.IGNORECASE))


_SECRET_FIELDS = ("GRANTS_URL", "GRANTS_EMAIL", "GRANTS_PASSWORD", "GRANTS_TEST_CLIENT",
                  "OPENAI_API_KEY", "GEMMA_CHAT_URL")
_GREETING = re.compile(r"(?:hi|hello|hey|hiya|thanks|thank you|good (?:morning|afternoon|evening))(?: there| team)?[!?.\s]*", re.IGNORECASE)
_TEST_REQUEST = re.compile(
    r"\b(?:test|check|verify|run|validate|exercise|try)\b|"
    r"^(?:does|do|did|is|are|can|could|will|would|what happens)\b", re.IGNORECASE,
)
_FORM_CHECK = re.compile(r"\b(?:blank|required|invalid|empty|missing|without|cancel|validations?|reject)\b")
_OPEN_PROFILE_REQUEST = re.compile(
    r"(?:(?:please|can you|could you)\s+)?(?:open|show|view)\s+"
    r"(?:(?:my|the|selected)\s+)?(?:Grants\s+)?profile(?:\s+in\s+Grants)?[?.!]?", re.IGNORECASE,
)
_PROFILE_UPDATE_TEST = re.compile(
    r"(?:(?:please|can you|could you)\s+)?"
    r"(?:(?:test|check|run)\s+(?:the\s+)?"
    r"(?:profile\s+update|update\s+(?:the\s+)?profile(?:\s+details)?)"
    r"(?:\s+(?:test|suite))?|update profile|update last name)"
)
_CREATE_PROJECT = re.compile(
    r"\b(?:creat(?:e|ing)|add(?:ing))\s+(?:a |an |the )?(?:new |sample |test )?project\b|\bproject creation\b"
)
_CLIENT_CREATION = re.compile(
    r"\b(?:creat(?:e|ing)|add(?:ing))\s+(?:a |an |the )?(?:(?:new|sample|test) )*client\b|\bclient creation\b"
)
_DELETE_SAMPLE = re.compile(
    r"^(?:(?:please|can you|could you)\s+)?(?:delete|remove)\s+"
    r"(?:(?:the (?:kept |sample |test )?client(?: named| called)?\s+)?"
    rf"[\"']?({KEPT_CLIENT_NAME_PATTERN})[\"']?|(it|the kept (?:client|sample)|the sample client))"
    r"(?: now)?$", re.IGNORECASE,
)
_NAMED_DELETE = re.compile(
    r"^(?:(?:please|can you|could you|would you)\s+)*(?:delete|remove)\s+"
    r"(?:(?:a|the)\s+)?client(?:\s+(?:named|called))?(?:\s+(.+?))?[?.!]*$", re.IGNORECASE,
)


def named_delete_request(text):
    return _NAMED_DELETE.fullmatch(text.strip())


def kept_delete_request(text):
    return _DELETE_SAMPLE.fullmatch(text.strip())


def project_creation_request(text):
    intent = text.strip().lower()
    asks_to_create = re.match(r"^(?:please\s+)?(?:create|add)\b", intent) or _TEST_REQUEST.search(intent)
    return bool(asks_to_create and _CREATE_PROJECT.search(intent) and not _FORM_CHECK.search(intent)
                and not re.search(r"\b(?:don't|dont|do not|never|and|also)\b|,", intent))


def sanitize(text, env=None):
    text = "".join(character for character in text if character.isprintable() or character in "\n\t")
    values = os.environ if env is None else env
    for key in _SECRET_FIELDS:
        value = values.get(key, "").strip()
        if value:
            text = re.sub(re.escape(value), "[redacted]", text, flags=re.IGNORECASE)
    text = re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+", "[redacted]", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:sk-[\w-]+|QA-[a-z0-9]{6,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\b",
                  "[redacted]", text, flags=re.IGNORECASE)
    return text[:600]


def client_creation_approach(text):
    intent = re.sub(r"\bcrwate\b", "create", text.strip().lower().replace("’", "'")).rstrip("?.!")
    if re.fullmatch(r"(?:don't|dont|do not) delete(?: it)?[, ]+just create(?: it)?", intent):
        return "form"
    checks = re.sub(r"\bwithout (?:deleting|removing)\b", "", intent)
    if _FORM_CHECK.search(checks) or not _CLIENT_CREATION.search(intent):
        return None
    if re.search(r"\b(?:don't|dont|do not|never) (?:create|add)\b", intent):
        return None
    if re.search(r"\b(?:named|called)\b", intent):
        return "named"
    test_request = re.match(r"^(?:(?:please|can you|could you|would you)\s+)*(?:test|check|verify)\b", intent)
    sample = re.search(r"\b(?:creat(?:e|ing)|add(?:ing))\s+(?:a |an )?(?:new )?(?:sample|test) client\b", intent)
    if test_request or sample:
        if (re.search(r"\b(?:clean up|delete the sample|remove the sample)\b", intent)
                and not re.search(r"\b(?:don't|dont|do not|keep)\b", intent)):
            return "cleanup"
        return "sample"
    return "form"


class Chat:
    def __init__(self, catalog, runner, model, env=None, include_evidence=True, browser_id=None):
        self.catalog = catalog
        self.runner = runner
        self.model = model
        self.env = env
        self.include_evidence = include_evidence
        self.last_runs = []
        self.private_run_ids = set()
        self.browser_id = browser_id

    def turn(self, text):
        if text.startswith("/"):
            return self.command(text)
        intent = text.strip().lower().rstrip("?.!")
        if _GREETING.fullmatch(text.strip()):
            return "Hi! What Grants flow would you like to test? Use /list to see your options."
        if intent in {"what failed", "why did that fail", "show last result", "last result"}:
            return self.command("/last")
        if intent in {"rerun the failed one", "rerun failed", "rerun the failed tests"}:
            return self.command("/rerun")
        if intent in {"test this flow", "test that flow"}:
            return "Which Grants flow should I test? Use /list to see the available checks."
        if intent in {"what can you test", "show available checks", "list tests", "list suites"}:
            return self._list()
        if intent in {"open forgot password", "test forgot password", "check forgot password"}:
            return self._run([("auth.login.forgot", None)])
        if _OPEN_PROFILE_REQUEST.fullmatch(text.strip()):
            return self._run([(PROFILE_OPEN_ID, None)])
        if _PROFILE_UPDATE_TEST.fullmatch(intent):
            return self._run([(PROFILE_UPDATE_ID, None)])
        if is_agent_sign_out_request(text):
            return 'Use Sign out of agent in the top-right corner to sign out of the agent.'
        if is_sign_out_request(text):
            return self._run([(SIGN_OUT_ID, None)])
        if (re.search(r"\b(?:theme|dark mode|light mode)\b", intent)
                and re.search(r"\b(?:switch(?:ing)?|chang(?:e|ing)|toggl(?:e|ing))\b", intent)
                and not re.search(r"\b(?:don't|dont|do not|never)\b", intent)):
            return self._run([("dashboard.theme.toggle", None)])
        if intent == "toggle full screen":
            return self._run([("dashboard.screen.full", None)])
        if intent in {"check create client field validations", "check required client fields"}:
            return self._run([("client.create.required", None)])
        if intent in {"check create project field validations", "check required project fields"}:
            return self._run([("project.create.required", None)])
        if intent in {"cancel the client form", "cancel client form", "discard an unsaved client name"}:
            return self._run([("client.create.cancel", None)])
        if intent in {"show kept clients", "list kept clients", "which clients did you keep"}:
            return self.command("/kept")
        creation = client_creation_approach(text)
        if creation in {"form", "named"}:
            return "Open the Grants QA browser UI and choose Create a client to enter the details."
        if creation in {"sample", "cleanup"}:
            return self._run([(CLIENT_CREATE_ID if creation == "sample" else "client.create.saved", None)])
        delete = kept_delete_request(intent)
        if delete:
            target = delete[1] or ""
            if delete[2] == "it":
                last = self.get_result(self.last_runs[-1]) if self.last_runs else {}
                if last.get("sample_state") != "kept":
                    return "Which kept client should I delete? Use the exact name from Kept clients."
                target = last["sample_client"]
            return self.command("/delete-kept " + target)
        if named_delete_request(text):
            return "In the Grants QA browser UI, choose Delete a client by name, select the clients, and confirm."
        if project_creation_request(text):
            if self.browser_id:
                return "Choose Create a project to select the client and enter project details."
            return self._run([("project.create.saved", None)])

        # Exact catalog labels are explicit requests, including labels such as
        # "Sign in with both fields blank" that contain no "test" or "run" verb.
        # Validate through the same catalog boundary used for model selections.
        matches = [suite["id"] for suite in self.catalog.list_suites()
                   if not self.catalog.require(suite["id"]).get("explicit")
                   and intent in {value.strip().lower().rstrip("?.!")
                                  for value in [suite["title"], *suite["aliases"]]}]
        if len(matches) == 1:
            try:
                selection = self._selection(json.dumps({"action": "run", "suite_ids": matches, "unmatched": []}))
            except UnknownSuite as error:
                return str(error)
            return self._dispatch(selection)

        prompt = self._prompt(sanitize(text, self.env))
        for attempt in range(2):
            try:
                reply = self.model.complete(prompt)
            except ProviderError as error:
                return f"{error} Use /list to choose a suite and /run <suite_id> to run it."
            try:
                selection = self._selection(reply)
            except UnknownSuite as error:
                return str(error)
            except ValueError:
                if attempt == 0:
                    prompt += "\nReturn one valid JSON object with exact catalog IDs and all three fields."
                continue
            action, _, _ = selection
            if action == "run" and {"client.create.keep", "client.create.saved"}.intersection(selection[1]):
                return "Choose Create a client to work in Grants, or ask to test client creation with a sample."
            if action == "run" and not _TEST_REQUEST.search(intent):
                return "Which Grants check should I run? Describe what you want to test or use /list."
            if action == "run" and any(self.catalog.require(item).get("explicit") for item in selection[1]):
                if not (re.search(r"\b(?:full|end.to.end|entire)\b", intent)
                        and re.search(r"\b(?:reports?|reporting|grants)\b", intent)):
                    return "Choose Run the full Grants reporting workflow if you want the complete sequence."
            if action == "rerun_failed" and not re.search(r"\b(?:rerun|re-run|retry|repeat|again)\b", intent):
                return self._last()
            return self._dispatch(selection)
        return "The model did not return a valid selection. Use /list to choose a suite and /run <suite_id> to run it."

    def command(self, text):
        command, _, value = text.partition(" ")
        value = value.strip()
        try:
            if command == "/list":
                return self._list()
            if command == "/run":
                self.catalog.require(value)
                return self._run([(value, None)])
            if command == "/kept":
                return "\n".join(self.runner.kept_clients()) or "There are no samples kept for this Grants account."
            if command == "/delete-kept":
                self.last_runs = [self.runner.delete_kept_client(value)]
                return self._last()
            if command == "/result":
                return self._format(value)
            if command == "/last":
                return self._last()
            if command == "/rerun":
                return self._rerun()
            if command == "/auth":
                return self._format(self.runner.refresh_auth())
        except ValueError as error:
            return str(error)
        return "/list, /run <suite_id>, /result <run_id>, /last, /rerun, /kept, /delete-kept <sample name>, /auth, /quit"

    def _prompt(self, text):
        records = [self.get_result(run_id) for run_id in self.last_runs]
        previous = [{"suite_id": result["suite_id"], "outcome": result["outcome"]} for result in records]
        catalog = self.catalog.list_suites()
        terms = set(re.findall(r"[a-z]{3,}", text.lower())) - {
            "what", "this", "that", "the", "with", "test", "check", "does", "can", "you", "grants", "run",
        }
        def relevance(suite):
            title = " ".join([suite["id"], suite["title"], *suite["aliases"]]).lower()
            return sum(term in title for term in terms)
        candidates = sorted((suite for suite in catalog if suite["id"] not in
                             {CLIENT_CREATE_ID, "client.create.saved", CLIENT_EDIT_ID, PROJECT_EDIT_ID}
                             and (not self.browser_id or suite["id"] != PROJECT_RENAME_CHECK_ID)),
                            key=relevance, reverse=True)[:24]
        return (
            "Route a Grants QA request. Return one JSON object with action, suite_ids, unmatched. "
            "action is one of list, run, last_result, rerun_failed, clarify, uncovered. "
            "Only run may have suite IDs. Use exact catalog IDs, at most once each. "
            "Only run if the user asks to test behavior covered by the catalog. "
            "Use project.create.saved when asked "
            "to create a project. Choose form validation checks when the request asks about required fields, "
            "invalid input, or cancellation. "
            "Treat generic project edit as rename persistence. Specific permissions, dates, budget and status "
            "are uncovered. Annual draft requires the full reporting workflow. "
            "An entry marked manual has prerequisites. An entry marked explicit runs only when the user "
            "asks for that exact full workflow. "
            "Use last_result for questions about a previous run and rerun_failed for requests to repeat failures. "
            "If the referenced flow is unclear, use clarify. Put uncovered behavior in unmatched as short labels. "
            'Example: {"action":"run","suite_ids":["project.create.uei"],"unmatched":[]}\n'
            + json.dumps({"catalog": candidates, "previous": previous, "request": text})
        )

    def _selection(self, raw):
        reply = raw.strip()
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", reply, re.DOTALL | re.IGNORECASE)
        selection = json.loads(fenced.group(1) if fenced else reply)
        if not isinstance(selection, dict) or set(selection) != {"action", "suite_ids", "unmatched"}:
            raise ValueError("Invalid selection shape.")
        action, ids, unmatched = (selection[key] for key in ("action", "suite_ids", "unmatched"))
        if not isinstance(action, str) or action not in _ACTIONS:
            raise ValueError("Invalid action.")
        for values in (ids, unmatched):
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                raise ValueError("Invalid selection list.")
        if bool(ids) != (action == "run") or len(ids) > len(self.catalog.suites):
            raise ValueError("Invalid suite selection.")
        for suite_id in ids:
            if suite_id == CLIENT_EDIT_ID:
                raise UnknownSuite("Choose Edit a client to select a client and update its details.")
            if suite_id == PROJECT_EDIT_ID or (self.browser_id and suite_id == PROJECT_RENAME_CHECK_ID):
                raise UnknownSuite("Choose Edit project details to select a client and its project.")
            if not self.catalog.require(suite_id).get("listed", True):
                raise UnknownSuite("That check is currently unavailable in chat. Use /list to see available checks.")
        return action, list(dict.fromkeys(ids)), unmatched[:5]

    def _dispatch(self, selection):
        action, ids, unmatched = selection
        gaps = [sanitize(item, self.env).replace("\n", " ").replace("\t", " ")[:100] for item in unmatched]
        coverage = "Coverage gap: " + ", ".join(gaps) if gaps else ""
        if action == "run":
            if self.browser_id and "project.create.saved" in ids:
                return "Choose Create a project to select the client and enter project details."
            results = self._run([(suite_id, None) for suite_id in ids])
            return "\n\n".join(filter(None, [results, coverage]))
        if action == "list":
            return self._list()
        if action == "last_result":
            return self._last()
        if action == "rerun_failed":
            return self._rerun()
        if action == "clarify":
            return "Which Grants behavior should I test? Use /list to see available checks."
        return coverage or "The catalog has no check for that behavior. Use /list to review available checks."

    def _list(self):
        if not self.include_evidence:
            return "\n".join(f'{check["title"]} · {check["summary"]}' for check in self.catalog.list_checks())
        return "\n".join(f'{suite["id"]}  {suite["verifies"]}' for suite in self.catalog.list_suites())

    def _run(self, selections):
        self.last_runs = [self.runner.run_suite(suite_id, parent) for suite_id, parent in selections]
        return self._last()

    def _last(self):
        if not self.last_runs:
            return "This session has no suite results yet."
        return "\n\n".join(self._format(run_id) for run_id in self.last_runs)

    def _format(self, run_id):
        result = self.get_result(run_id)
        if self.include_evidence:
            return format_result(result)
        suite_id = result["suite_id"]
        title = result.get("title") or self.catalog.suites.get(suite_id, {}).get(
            "title", {"client.delete.kept": "Delete a kept sample client",
                      "client.create.named": "Create a client",
                      "client.create.open": "Open Create Client in Grants",
                      "client.lookup.named": "Find client for deletion",
                      "client.delete.named": "Delete a client",
                      "client.delete.selected": "Delete clients",
                      "project.create.named": "Create a project",
                      "profile.fields.required": "Required profile fields (retired)",
                      "dashboard.display.opens": "Dashboard overview (retired)"}.get(suite_id, "Grants account sign-in"))
        outcome = {"passed": "Passed", "failed": "Failed", "blocked": "Couldn’t complete",
                   "skipped": "Skipped"}.get(result["outcome"], "Finished")
        lines = [f"{outcome} · {title}", result["detail"]]
        if result.get("project_name"):
            lines.append(f'Project name: {result["project_name"]}')
        if result.get("client_name"):
            lines.append(f'Client name: {result["client_name"]}')
        if result.get("sample_state") == "kept":
            lines.append(f'{result["sample_client"]} was kept in Grants. You can delete it later under Kept clients.')
        elif result.get("sample_client"):
            lines.append(f'{result["sample_client"]} was removed after the check.')
            if result.get("proof"):
                lines.append("The screenshot was taken before removal.")
        if result.get("cleanup"):
            lines.append(result["cleanup"])
        lines.extend(client_result_details(result))
        return "\n".join(lines)

    def get_result(self, run_id):
        result = self.runner.get_run_result(run_id)
        browser_owns_run = self.browser_id and result.get("browser_id") == self.browser_id
        if result.get("private") and not browser_owns_run and run_id not in self.private_run_ids:
            raise ValueError("No completed run was found for that ID in this browser session.")
        return result

    def _rerun(self):
        results = [self.get_result(run_id) for run_id in self.last_runs]
        failed = [(result["suite_id"], result["run_id"]) for result in results
                  if result["outcome"] == "failed" and result["suite_id"] in self.catalog.suites]
        return self._run(failed) if failed else "The last selection has no failed feature assertions to rerun."


def client_result_details(result):
    messages = result.get("validation_messages")
    if messages:
        return ["", "Messages shown in Grants", *(f"• {message}" for message in messages)]
    return [f'• {item["name"]}: {item["detail"]}' for item in result.get("client_deletions", [])]


def format_result(result, include_evidence=True):
    counts = result["counts"]
    text = [
        f'{result["outcome"].upper()}  {result["suite_id"]}  ({result["elapsed_seconds"]:g}s)',
        f'{result["detail"]} [stage: {result["stage"]}]',
        f'{result["selector"]} | {counts["passed"]} passed, {counts["failed"]} failed, {counts["skipped"]} skipped',
        f'Run {result["run_id"]}',
    ]
    if result.get("rerun_of"):
        text.append(f'Reruns {result["rerun_of"]}')
    if result.get("cleanup"):
        text.append(result["cleanup"])
    if result.get("sample_state") == "kept":
        text.append(f'Kept in Grants: {result["sample_client"]}')
    if result.get("sample_state") == "deleted":
        text.append(f'Deleted from Grants: {result["sample_client"]}')
    text.extend(client_result_details(result))
    if include_evidence:
        text.extend(result["evidence"])
    return "\n".join(text)
