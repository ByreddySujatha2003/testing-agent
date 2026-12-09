import xml.etree.ElementTree as ET


def connection_failure(methods):
    messages = [method.findtext("exception/message", "") for method in methods]
    if any("net::ERR_NAME_NOT_RESOLVED" in message for message in messages):
        return {"stage": "connection", "detail":
                "The browser could not resolve the Grants QA hostname. "
                "Check the Grants QA URL under Switch account; the default is "
                "https://testgrants.aiplanet.ai."}
    if any(token in message for message in messages for token in
           ("net::ERR_CONNECTION_REFUSED", "net::ERR_CONNECTION_TIMED_OUT",
            "net::ERR_INTERNET_DISCONNECTED", "net::ERR_ADDRESS_UNREACHABLE")):
        return {"stage": "connection", "detail":
                "The browser could not connect to Grants. Check the QA URL, "
                "network connection, and whether the site is available."}
    return None


def read_report(path, suite, exit_code):
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    result = {"outcome": "blocked", "stage": "report", "counts": counts}
    if not path.is_file():
        return result | {"detail": "Maven did not produce a TestNG report for this run."}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return result | {"detail": "The TestNG report could not be read."}
    if root.tag != "testng-results":
        return result | {"detail": "The report is not a TestNG result."}

    config_failures = []
    failures = []
    unexpected_method = False
    for test_class in root.findall(".//class"):
        for method in test_class.findall("test-method"):
            status = method.get("status")
            method_name = method.get("name")
            if method.get("is-config") == "true":
                if status == "FAIL":
                    config_failures.append(method)
                continue
            if test_class.get("name") != suite["class"] or method_name != suite["method"]:
                unexpected_method = True
                continue
            if status == "PASS":
                counts["passed"] += 1
            elif status == "FAIL":
                counts["failed"] += 1
                failures.append(method)
            elif status == "SKIP":
                counts["skipped"] += 1

    failed_stages = {method.get("name") for method in config_failures}
    cleanup_methods = {"removeRenameFixture", "removeProjectFixture", "removeCreatedClient"}
    if cleanup_methods & failed_stages:
        result["cleanup"] = "The sample record could not be removed. Check the local report."
        failed_stages.difference_update(cleanup_methods)
    if unexpected_method:
        return result | {"detail": "The report includes a different test method."}
    connection = connection_failure(config_failures + failures)
    if connection:
        return result | connection
    if any(method.findtext("exception/message", "").strip() == "QA_AUTH_ENTRY_NOT_FRESH"
           for method in config_failures + failures):
        return result | {"stage": "authentication",
                         "detail": "Sign-in and Forgot Password require an empty browser without saved authentication. The check was stopped before navigating."}
    if "loadAuthenticatedState" in failed_stages:
        if any(method.findtext("exception/message", "").strip() == "QA_AUTH_EXPIRED" for method in config_failures):
            return result | {"stage": "authentication", "auth_expired": True,
                             "detail": "The Grants session expired. Use Switch account to sign in again."}
        return result | {"stage": "authentication", "detail": "The QA session could not reach the dashboard. Refresh it with /auth."}
    if failed_stages:
        return result | {"stage": "configuration", "detail": "A browser setup or teardown step failed. See the local report."}
    if sum(counts.values()) != suite["invocations"]:
        return result | {"detail": "The report does not contain the expected number of test invocations."}
    if failures:
        exceptions = [method.find("exception") for method in failures]
        execution_errors = {
            "QA_AGENT_BROWSER_CLOSED": ("authentication", "Your Chrome window closed. Sign in again to open a new browser session."),
            "QA_AGENT_SIGN_IN_REQUIRED": ("authentication", "Your Grants session is signed out. Sign in again before performing an action."),
            "QA_DATE_UNAVAILABLE": ("fields", "No enabled calendar date is available within the field's allowed range."),
            "QA_PROJECT_REPORT_RANGE_UNAVAILABLE": ("fields", "The enabled project dates cannot fit a range of two or three April/October reporting periods. The project was not saved."),
            "QA_BASELINE_PERIOD_RANGE_UNAVAILABLE": ("fields", "The baseline columns do not support an ascending sequence ending at 100. The report was not submitted."),
            "QA_LOGIN_REJECTED": ("credentials", "Invalid Grants email or password. Check your credentials and try again."),
            "QA_LOGIN_FORM_REQUIRED": ("authentication", "The sign-in check did not open an empty login form. It must start at /login/ without an authenticated session."),
            "QA_FORGOT_PASSWORD_FORM_REQUIRED": ("authentication", "Forgot Password did not open from the login page. No authenticated dashboard should be used for this check."),
            "QA_REPORT_DOWNLOAD_NOT_READY": ("download", "Grants has not made this report available for download yet. Retry the download on the same project; its submitted report is preserved."),
            "QA_REPORT_DOWNLOAD_NO_RESPONSE": ("download", "The report download did not start. Retry downloading the selected report."),
            "QA_REPORT_ALREADY_SUBMITTED": ("submitted", "This report is already submitted. Choose an unsubmitted report."),
            "QA_REPORT_DATE_UNAVAILABLE": ("fields", "Grants offers no available date for this report field. The report was not submitted."),
            "QA_REPORT_FIELDS_INCOMPLETE": ("fields", "Some report fields are still empty or invalid. The report was not submitted; retry this same report."),
            "QA_REPORT_SAVE_REJECTED": ("save", "Grants did not accept the report section save. The report was not submitted."),
            "QA_REPORT_SAVE_UNAVAILABLE": ("save", "Grants did not show Save for this report section. The report was not submitted."),
            "QA_REPORT_BASELINE_REQUIRED": ("prerequisite", "Complete the selected project's baseline before filling its other reports."),
            "QA_REPORT_ATTACHMENT_NO_RESPONSE": ("upload", "Grants did not confirm the SF424C upload. Retry on this same project."),
            "QA_REPORT_ATTACHMENT_NOT_PERSISTED": ("upload", "The SF424C file was not visible after reloading the project. Retry on this same project."),
            "QA_PROJECT_CLIENT_REQUIRED": ("client", "Create a client in Grants before running this project check."),
            "QA_PROJECT_ALREADY_EXISTS": ("duplicate", "That project name already exists for the selected client. Enter a different name."),
            "QA_PROJECT_STATUS_UNAVAILABLE": ("fixture", "That award status is no longer available. Reopen the project action to refresh the choices."),
            "QA_PROJECT_NOT_FOUND": ("project", "The selected project is no longer in this client's project list."),
            "QA_PROJECT_AMBIGUOUS": ("project", "More than one project in this client has that name."),
            "QA_PROJECT_EDIT_UNAVAILABLE": ("project", "Grants does not offer Edit for this project."),
            "QA_PROJECT_DELETE_UNAVAILABLE": ("project", "Grants does not allow deleting this project. It was not deleted."),
            "QA_PROJECT_SELECTION_REQUIRED": ("project", "Select a client and project in Delete a project, then confirm deletion."),
            "QA_PROJECT_BASELINE_SUBMITTED": ("baseline", "Baseline submitted — cannot edit project."),
            "QA_PROJECT_EDIT_STALE": ("conflict", "The project changed while the form was open. Open Edit project details again for the latest values."),
            "QA_PROJECT_CLEARANCE_CANNOT_CLEAR": ("project", "Grants did not clear the environmental clearance date. The project was not saved."),
            "QA_PROJECT_CLEARANCE_UPDATE_FAILED": ("save", "Grants did not confirm the environmental clearance update. Baseline submission stopped."),
            "QA_CLIENT_ALREADY_EXISTS": ("duplicate", "That client name already exists in Grants. Choose a different name."),
            "QA_CLIENT_NOT_FOUND": ("client", "The exact client name did not appear in Manage Clients for this account."),
            "QA_CLIENT_AMBIGUOUS": ("client", "More than one client matched. Choose a name that identifies exactly one client in Grants."),
            "QA_CLIENT_HAS_PROJECTS": ("client", "This client has projects or its project count could not be verified. Review it in Grants before deleting."),
            "QA_CLIENT_DELETE_UNAVAILABLE": ("client", "Grants does not offer Delete for this client."),
            "QA_CLIENT_EDIT_UNAVAILABLE": ("client", "Grants does not offer Edit for this client."),
            "QA_CLIENT_EDIT_STALE": ("conflict", "The client details changed while the form was open. Open Edit a client again to see the latest values."),
            "QA_PROFILE_LAST_NAME_REQUIRED": ("fixture", "The Profile last-name field is empty. Enter a last name in Grants before updating its two-digit suffix."),
            "QA_PROFILE_LAST_NAME_POOL_EXHAUSTED": ("fixture", "All two-digit last-name suffixes have been used for this QA profile."),
        }
        for node in exceptions:
            message = node.findtext("message", "").strip() if node is not None else ""
            if message.startswith("QA_REPORT_ATTACHMENT_REJECTED: "):
                return result | {"outcome": "failed", "stage": "upload",
                                 "detail": "SF424C upload failed: " + message.partition(": ")[2]}
            if message in execution_errors:
                stage, detail = execution_errors[message]
                return result | {"stage": stage, "detail": detail}
        if all(node is not None and node.get("class") in {"java.lang.AssertionError", "org.opentest4j.AssertionFailedError"}
               for node in exceptions):
            return result | {"outcome": "failed", "stage": "assertion",
                             "detail": suite["assertion"], "failure_type": "AssertionError"}
        return result | {"stage": "execution", "detail": "The test stopped before a feature verdict. See the local report."}
    if counts["skipped"]:
        return result | {"outcome": "skipped", "stage": "execution", "detail": "One or more invocations were skipped."}
    if "cleanup" in result:
        return result | {"stage": "cleanup", "detail": "Assertions passed and fixture cleanup needs attention."}
    if exit_code != 0:
        return result | {"stage": "maven", "detail": "Maven exited unsuccessfully."}
    return result | {"outcome": "passed", "stage": "complete", "detail": suite["verifies"]}
