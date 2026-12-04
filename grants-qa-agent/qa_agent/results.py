import xml.etree.ElementTree as ET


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
    if "loadAuthenticatedState" in failed_stages:
        return result | {"stage": "authentication", "detail": "The QA session could not reach the dashboard. Refresh it with /auth."}
    if failed_stages:
        return result | {"stage": "configuration", "detail": "A browser setup or teardown step failed. See the local report."}
    if sum(counts.values()) != suite["invocations"]:
        return result | {"detail": "The report does not contain the expected number of test invocations."}
    if failures:
        exceptions = [method.find("exception") for method in failures]
        client_errors = {
            "QA_CLIENT_ALREADY_EXISTS": ("duplicate", "That client name already exists in Grants. No duplicate was created."),
            "QA_CLIENT_NOT_FOUND": ("client", "The exact client name did not appear in Manage Clients for this account."),
            "QA_CLIENT_AMBIGUOUS": ("client", "More than one client matched. Choose a unique name in Grants before deleting."),
            "QA_CLIENT_HAS_PROJECTS": ("client", "This client has projects or its project count could not be verified. Review it in Grants before deleting."),
        }
        for node in exceptions:
            message = node.findtext("message", "").strip() if node is not None else ""
            if message in client_errors:
                stage, detail = client_errors[message]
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
