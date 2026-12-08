# Grants QA agent workspace

The agent is a local Python application with terminal and browser chat in this folder. Its source suite is the Java 17, Playwright and TestNG project in `../Grants-Automation-agent`, configurable with `GRANTS_REPO`.

Run the CLI with `python3 -m qa_agent` or the browser UI with `python3 -m qa_agent --web` from this folder. Run offline checks with `python3 -m unittest discover -s tests -v`. The runner stages the Maven inputs and Java pilot integration for each execution. `qa_agent/catalog.json` maps stable IDs to TestNG methods, and `target/qa-agent` holds local results and authentication state. The plan is `QA_AGENT_PLAN.md` in the Java checkout.

Gemma and OpenAI share the model client interface. The model sees the public catalog and sanitized intent. Catalog validation, Maven arguments, credentials, reports, and final verdicts belong to the local application.

Sign-in and Forgot Password tests must use `UnauthenticatedBaseTest`, with no authenticated setup hooks or saved-session input/output. Only the requested positive sign-in test submits the selected account's password within those checks. Agent sign-in must freshly validate the selected credentials in Grants and confirm success only after application sign-in passes; failed validation clears the attempted account. Other application actions run when explicitly requested. Keep test-browser isolation when updating the runner, staging, or recovery flow.

Persist a replacement `GRANTS_PASSWORD` only after Grants confirms a successful password reset/change and only when the selected account type is configured. Personal-account credentials stay in memory; email equality alone never authorizes a configured-settings write. Grants sign-out keeps the agent identity selected; agent sign-out clears it.

Change account password asks for current password, new password, and confirmation. Submit the entered current password to Grants through private worker stdin; never substitute the saved login password. Forgot Password keeps its OTP-verified two-field replacement form.

Grants changes passwords with PUT /auth/change-password. Detect its successful response, allow its success notification to render before closing the browser, and return a visible success status in the agent. Save the configured replacement password only after confirmed application success.

When the web service is running, develop and verify coordinated staging/Java changes in a separate checkout. Stop the web processes before installing those changes, then restart them together so live checks never mix old staging code with new Java overlays.

After OTP acceptance, resume the password form without replaying or requesting the same code. Ignore stale verification/readiness and polling responses. Auto-generated client names use `Client` plus a three-digit number, without a QA prefix. Preserve recognition of older kept records.

Submitted-baseline projects remain visible but disabled only in Edit project details, with the baseline reason. Recheck the application’s disabled Edit tooltip before opening or saving. They remain selectable for reporting. Reports offers only auto-generated values and keeps selections, all report actions, downloads, and retries in one private browser worker per agent account. Close that worker on Cancel, account change, agent sign-out, or inactivity; never silently launch another browser for a report step.

Report sections load asynchronously: wait for their own controls, rescan after conditional fields render, and verify all editable values and choices after a full report reload before submitting. Do not trust a section checkmark or skip optional fields/fields without IDs. Individual report actions disable already submitted projects/periods and recheck in Java before writing; the full workflow can still verify/download submitted reports.

Date selection must use enabled calendar days and respect related field bounds. Derive generated dates from current/project/report context, never fixed date literals. Award received dates must be within the selected project start and end dates; end dates follow start dates, and report To/Deployed dates must not precede their corresponding From/OFS dates. Read calendar dates from ISO metadata or explicit day/month/year labels, never assume a locale for numeric data-day attributes. Keep explicit user-entered project dates exact and stop if they are disabled; only auto-generated preferences may move to another valid enabled date.

Date trigger locators must remain valid after Select date changes to the selected value. For a missing environmental clearance date during baseline completion, select the field by its label, click the project form's Update button, wait for the editor to close, reopen Reports, and verify the persisted date before continuing submission. Baseline retries reuse matching saved collaborators instead of adding duplicates.

Every new sidebar report action must reload and ask for its own client and project selection. Do not carry a prior action’s client, project, period, report-status cache, fields, or resume state into a new sidebar action. Reuse the selected account’s report browser while resetting the action’s selection state. Explicit continuations (including retries, the full reporting workflow, and Choose another report after an action) retain their chosen client and project. Choose another report refreshes that project's available reports, offers only remaining report types, and clears the previous report's period, generated fields, and resume state. Sidebar actions remain independent even while that menu is open.

Semiannual Technical and Financial reports are separate visible actions. Each goes directly to its own periods after client/project selection, checks submission status independently, and rejects a period from the other report type. The legacy combined action remains hidden for older requests and internal workflow compatibility.

Delete a project must ask for its client, one project from that client, and explicit confirmation. Recheck the exact project's enabled Delete control in Grants before deleting, reject ambiguous names, and verify absence after reopening the selected client. Deletion availability comes from Delete controls, independently of submitted-baseline Edit restrictions. Consume confirmation before execution so it cannot be replayed, and never rerun deletion without a fresh selection and confirmation.
