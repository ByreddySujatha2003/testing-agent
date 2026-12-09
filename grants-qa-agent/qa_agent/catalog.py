import json
import re
from pathlib import Path

_CATALOG_FILE = Path(__file__).with_name("catalog.json")
_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
_PUBLIC_FIELDS = ("id", "title", "summary", "aliases", "verifies", "fixture", "area",
                  "scenario_type", "manual", "explicit", "action")
CLIENT_FORM_ID = "client.create.named"
CLIENT_CREATE_ID = "client.create.keep"
CLIENT_DELETE_FORM_ID = "client.delete.named"
CLIENT_EDIT_ID = "client.edit.name"
PROJECT_EDIT_ID = "project.edit.details"
PROJECT_DELETE_ID = "project.delete.selected"
PROJECT_RENAME_CHECK_ID = "project.edit.rename"
KEPT_CLIENT_NAME_PATTERN = r"(?:Client [0-9]{2,3}|QA Client [0-9]{4}|QA Demo Client [0-9a-f]{12})"
PROFILE_OPEN_ID = "profile.details.edit"
PROFILE_UPDATE_ID = "profile.phone.update"
SIGN_OUT_ID = "dashboard.session.logout"
NO_SIGNED_IN_USER = "Cannot sign out because no user is logged in."
LEGACY_CLIENT_CREATION_IDS = frozenset({"client.create.saved", "client.create.keep"})


class UnknownSuite(ValueError):
    pass


class Catalog:
    def __init__(self):
        self.suites = {}
        for suite in json.loads(_CATALOG_FILE.read_text()):
            suite_id = suite["id"]
            if suite_id in self.suites or not re.fullmatch(r"[a-z]+(?:\.[a-z]+)+", suite_id):
                raise ValueError("Invalid or duplicate suite ID.")
            if not re.fullmatch(rf"(?:tests|experiments)\.{_IDENTIFIER}", suite["class"]):
                raise ValueError(f"Invalid Java class for {suite_id}.")
            if not re.fullmatch(_IDENTIFIER, suite["method"]) or suite["invocations"] < 1:
                raise ValueError(f"Invalid Java method or invocation count for {suite_id}.")
            self.suites[suite_id] = suite

    def list_suites(self):
        return [{key: suite[key] for key in _PUBLIC_FIELDS if key in suite}
                for suite in self.suites.values() if suite.get("listed", True)]

    def list_checks(self):
        suites = self.list_suites()
        create_client = {
            "id": CLIENT_FORM_ID,
            "title": "Create a client",
            "summary": "Enter the client details and let Playwright save and verify the client in Grants.",
            "aliases": ["add client", "client creation"],
            "area": "Clients",
        }
        delete_client = {
            "id": CLIENT_DELETE_FORM_ID,
            "title": "Delete a client by name",
            "summary": "Select one or more clients from the signed-in Grants account and confirm deletion.",
            "aliases": ["remove client"],
            "area": "Clients",
            "action": "client_delete_form",
        }
        return [create_client, delete_client, *(suite for suite in suites
                                 if suite["id"] not in LEGACY_CLIENT_CREATION_IDS | {PROJECT_RENAME_CHECK_ID})]

    def require(self, suite_id):
        if suite_id not in self.suites:
            raise UnknownSuite("Unknown suite ID. Use /list to see available checks.")
        return self.suites[suite_id]
