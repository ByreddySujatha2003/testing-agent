# Grants QA chat agent

## Open the browser UI

Start the local server from this folder.

```sh
python3 -m qa_agent --web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). **Testing as** starts at **No user login**, even when configured credentials or a saved Grants login are available. Use **Sign in** to choose the configured QA account or your own Grants account before running checks. The header shows only **Configured** for the configured account or the email address for a personal account. **Sign out of agent** beside the account selector clears the browser's account selection. **Sign out of Grants** verifies application logout while keeping the agent account selected. The account label stays selected after Grants sign-out. Use **Sign out of agent** to clear the selection and return to **No user login**. **Recent runs** shows the verdict, selected Java method, and available report downloads. The server reads the environment variables from the terminal where it was started.

Each newly opened agent window or tab has its own sign-in, progress, selections, results, and report browser, even when it uses the same Grants account as another window. Reloading resumes that window; opening or duplicating a tab starts signed out. Signing out or switching accounts affects only that window. The shared service always runs background browsers. For visible Chrome, run `./start-local-agent.sh` from the repository root on your own device and open `http://127.0.0.1:8766`. That local-only service keeps Chrome visible at normal automation speed and uses its own results directory. Each user sees their own progress, results, and screenshots in their private agent window. Two actions may run concurrently; additional actions receive a retry message without changing their account or selections. State and progress polling stay available. Grants records still belong to the selected Grants account, so people using one Grants account share its application data.

Use `--port 8766` if port 8765 is taken. Run `python3 -m qa_agent` without `--web` for terminal chat.

## Demonstrate to a client

From the browser, click **Sign in** or **Switch account** and choose the configured QA account or your own Grants account. The agent verifies those credentials by signing in to Grants before confirming **Logged in to the agent and Grants application successfully**. No separate agent account or registration is needed. Each sign-in checks Grants afresh, even if a saved session exists. Invalid credentials show an error in the sign-in dialog and leave the agent signed out; connection or runner failures show their own error. The dialog stays open for retry, keeps the email, and clears the password. The header shows the selected account after success. Other application actions run when requested. Sign-in and Forgot Password checks use an `UnauthenticatedBaseTest` browser, with selected credentials used only for the positive sign-in check. Profile, Dashboard, Clients, Projects, and other authenticated checks use `AuthenticatedBaseTest` to sign in as the selected agent account. Reports signs in once and keeps the complete reporting flow in one browser. If no site is configured, enter the Grants QA URL with your personal account; personal credentials stay in that browser session.

Choose **Create a client** or type **Create client**. Then select **Auto-generate values** for a unique client name and generated sample details, or select **Enter my details** to complete the form. You can also type your choice in chat. The form requires Name, Recipient organization, Street address, City, State and ZIP. Client description is optional. Playwright enters those values in Grants and verifies the saved client after reopening Manage Clients. The result shows the exact client name and a full-page screenshot when available.

For a project demo, first create or choose a dedicated QA client in Grants. Set its exact name as `GRANTS_TEST_CLIENT` in the local runner settings. Switch account contains only the configured and personal Grants sign-in options. Try **“Can you test creating a new project?”** or **“Can you test whether changing a project’s name sticks?”** Open **View screenshot** in the result to show the sample row before cleanup. **Technical details** has the Java method and run ID.

Choose **Projects → Delete a project**, select a client, select one of its projects, then choose **Confirm deletion**. Cancel leaves the project unchanged. Projects without an enabled Delete control stay disabled in the picker. Playwright rechecks the selected project in Grants, deletes it, and reopens that client's project list to verify removal. Deletion results identify the client and project; retrying requires a new selection and confirmation.

Use **What we can check** to search all Grants-Automation areas. Existing methods with interactive email codes, account changes, or reports that need a prepared fixture show **Needs setup** with the reason. The full Grants reporting workflow is available as a separate action and uses the existing end-to-end sequence. It uses a separate background browser on the shared service, or visible Chrome when run with the local-only launcher; progress and screenshots stay in the requesting agent window. The same browser and login stay open for client and project selection, baseline, semiannual and annual reports, downloads, later report choices, and retries. Every new sidebar action reloads all clients and asks for its own client and project; previous selections, periods, and retry state are cleared. After a report, **Choose another report** keeps the selected client and project, refreshes their report status, and offers only remaining report types such as Technical, Financial, and Annual. Selecting a type goes straight to that project's available periods. Previous report inputs and retry state are cleared. **Choose another project** starts client and project selection again. Report values are auto-generated; no manual report form or workbook entry is offered. Cancel, switching accounts, agent sign-out, or 30 minutes of inactivity closes that report browser. A stopped browser requires starting Reports again; completed reports are preserved. `GRANTS_RUN_TIMEOUT` overrides each report action’s deadline.

Playwright saves cropped screenshots of the synthetic test records. The current Gemma compliance API accepts text messages and routes the test request. The test runner verifies the result and supplies the screenshot.

## Client workflow and evidence

Choose **Delete a client by name**, select one or more clients, and review their project counts. Choose **Confirm deletion** or **Cancel**. The runner uses Grants' Delete action and verifies that the selected clients are absent after reopening Manage Clients. Choose **Edit a client**, select one client, and change any of its prefilled details. Playwright verifies the saved values by reopening the client editor in Grants.

Use **Recent results → What happened** for runner steps, **View full-page screenshot** where a screenshot was captured, and **Technical details** for the TestNG method and run ID. Browser results remain available on reload. After a service restart, sign back in with the same personal Grants account to reopen its history.

The browser catalog is defined in `qa_agent/catalog.json` and `Catalog.list_checks()` in `qa_agent/catalog.py`. The named client methods are in `java/client-create.inc`. The runner stages them into the Grants-Automation Java test class in a temporary workspace.

Auto-generated projects use short names such as `Project 4827` and matching
award IDs such as `PROJECT-4827`, without a QA prefix.
Auto-generated project dates vary between runs and cover two or three April/October reporting periods within the available calendar years, including after the browser adjusts a preference to an enabled date. If the calendar cannot support that range, creation stops before saving; manually entered dates stay exact.

Baseline period rows in Milestones, Network, Infrastructure, and Workforce increase from left to right and end at 100. Two-column rows use 10, 100; three-column rows use 10, 20, 100. Existing valid ascending draft values are retained on retry. Rows and columns come from the rendered form, and calculated/disabled fields remain controlled by Grants.

In **Projects**, choose **Create a project**, select one client from the signed-in account, then choose **Auto-generate values** or **Enter my details**. Playwright keeps the project in Grants and verifies it after reopening that client's project list. **Check create project field validations** submits the blank form and shows Grants' messages in chat.

Choose **Edit project details**, select one client and an editable project, then update the prefilled form. Projects with a submitted baseline remain visible but disabled with **Baseline submitted — cannot edit project.** The runner checks again before opening or saving an edit. Playwright reopens the project editor after saving to verify the changes. **Reject an invalid UEI** uses fixed examples covering a short UEI and a UEI with an invalid character.

## Previously kept samples

The browser has one client creation check. Existing kept sample records are still available to their original Grants account. Sign in again if the agent asks to refresh the account before deleting a sample.

The browser that created a kept sample can find it under **Kept clients** when using the same Grants account. Use **Delete** beside the sample, or ask to delete it by its full name, such as **QA Client 4827**. Both open the same confirmation as **Delete a client by name**.

Auto-generated clients use names such as **Client 482**, with a three-digit number.

New demo captures show the full Grants page with the test record visible. They cover other client or project rows and identifying account information on the shared UI. Older run screenshots retain their original framing.

## Prerequisites

Run the agent from this folder with Python 3.10 or later, Maven, Java 17, and Chromium for the Playwright Java version used by Grants-Automation. The runner uses the bundled [Grants-Automation-agent](../Grants-Automation-agent) project by default. Set `GRANTS_REPO` to an absolute path to use a different Java checkout.

Each execution stages the relevant Java sources and POM in a temporary Maven project. The agent reuses ProjectTest and its page objects, adds the rename-persistence method from `java/project-rename.inc`, and supplies its own QA login, authentication and reporting integration. Maven compiles the staged sources and runs only the catalog's method.

## Start with Gemma

Set the QA origin and dedicated client to the values for your test environment. Load the QA account credentials as `GRANTS_EMAIL` and `GRANTS_PASSWORD` from your local shell or secret store.

```sh
export QA_MODEL_PROVIDER=gemma
export GEMMA_CHAT_URL='http://127.0.0.1:8090/v1/chat/completions'
export GRANTS_URL='https://qa.example.test'
export GRANTS_TEST_CLIENT='Your dedicated QA client name'
python3 -m qa_agent
```

At the prompt, run `/auth` to save the QA session for project tests. Then try “Can you check if changing a project's name sticks?” or “Does it reject a bad UEI?” The rename check creates a disposable project under the configured QA client. It checks the saved name after reopening the project list and removes its fixture.

The known misspelling `https://testgarts.aiplanet.ai` is corrected to
`https://testgrants.aiplanet.ai` when resolving the QA origin. Other configured
origins are preserved. Browser DNS and connection failures show an actionable
connection error in chat, rather than a generic execution failure. Exact catalog
labels, including "Sign in with both fields blank", run their selected check
directly without requiring an extra "test" verb or a model routing call.

The Grants QA site defaults to `https://testgrants.aiplanet.ai`; an explicit `GRANTS_URL` or runner settings-file value overrides it. Gemma defaults to the local llama.cpp API at port 8090 and sends the messages-only payload without an API key. Set `GEMMA_CHAT_URL` to a full HTTPS chat endpoint to use a remote Gemma instance. Use behavior descriptions in chat and keep account details, private grant records, or app logs out of the request. The model sees catalog descriptions and sanitized request text. Java reports, screenshots and credentials stay local.

## Share through ngrok

The shared frontend uses HTTP Basic sign-in on the HTTPS ngrok URL. Set `QA_WEB_PUBLIC_ORIGIN` to that URL's origin and `QA_WEB_AUTH_FILE` to an owner-only file containing one `username:password` entry. Set `QA_WEB_RUN_DIR` to a separate folder for the runs and saved QA session created by this shared instance. To keep the existing public model API on the same domain, set `QA_WEB_FORWARD_LOCAL_MODEL=true` and point the ngrok tunnel to the QA frontend port. Only the exact `POST /v1/chat/completions` route forwards to Gemma on port 8090. The shared sign-in grants access to the frontend, test controls, verdicts, and the cropped screenshots of synthetic records. Raw reports and full-page screenshots remain in the local runner directory.

The web service automatically uses the owner-only local account file
`target/qa-share/runner.env` when it exists. An explicit `QA_RUNNER_ENV_FILE`
selects a different file. This supplies the account used by **Sign in with
configured account** without putting credentials in model configuration.

The shared Playwright runner reads `target/qa-share/runner.env`. Set the four values there as plain `KEY=value` lines without surrounding quotes. Use the application origin for `GRANTS_URL`, the exact QA client name for `GRANTS_TEST_CLIENT`, and the dedicated QA account for `GRANTS_EMAIL` and `GRANTS_PASSWORD`. The web process picks up saved changes on the next request. **Switch account** selects the configured or personal credentials for the agent without signing in to Grants. Requested application actions use those credentials. Sign-in and Forgot Password checks use a fresh `UnauthenticatedBaseTest` browser and verify an empty login form before proceeding; Forgot Password opens from that login form. Only the positive sign-in case receives selected credentials. Other authenticated checks use `AuthenticatedBaseTest` to sign in as the selected account in their own fresh browser. Chats and results are scoped to each agent window. The browser stores a signed session token in tab-local session storage; API requests, screenshot fetches, and downloads use the `X-Grants-Session` header. Shared browser cookies do not select an agent session, and session tokens are never included in screenshot or download URLs. Use `/auth` to refresh a saved Grants session when needed. The model client uses its own configuration and receives only the sanitized request, public catalog, and previous suite outcomes. For a separate local CLI, set `QA_RUNNER_ENV_FILE` to the absolute path of the runner file or export the same four variables in your shell.

**Update profile** opens Profile and reads the actual first-name and last-name fields. It keeps the last name and appends a unique number from 10 to 99. If the last name already ends in two digits, it replaces only those two digits: `Smith` → `Smith24` → `Smith73`. It saves and reopens Profile to verify the result. It also saves a randomly generated valid-format USA test phone number different from the current number. Both changes are verified after reopening Profile. First name and email remain unchanged. An empty last name stops the update; the agent does not invent a name or derive one from email.

Login and Forgot Password tests use `UnauthenticatedBaseTest` and start at the empty login form in a fresh browser session. Forgot Password opens from that form, without signing in or entering the dashboard. Positive sign-in uses the selected agent credentials; invalid and empty-field checks use test values instead. These checks never load or save the shared authentication state. Staging rejects authenticated inheritance or extra setup hooks in Sign-in and Forgot Password classes, and the browser setup rejects authentication-state arguments or a nonempty context. Authenticated checks use `AuthenticatedBaseTest` to sign in to Grants separately for each run. The **Sign out of Grants** check signs in and logs out in an isolated browser session and keeps the agent account selected. It invalidates that account's saved application session. **Sign out of agent** clears the agent selection separately.

Shared checks run in the background. The local-only launcher uses visible Chrome at normal automation speed, including **Cancel the client form**. Review its result and screenshot in the requesting window. **Open profile in Grants** verifies that the selected account can open its Profile editor. Create, rename, delete, and profile updates use the selected agent account on the configured site. To see saved changes, refresh that site in your own browser while signed in to the same account. The chat shows results and reasons. Screenshots and technical details are available under **Recent results**.

The active setup uses `target/qa-share/frontend-access.txt` for the developer sign-in. Share those credentials privately. The share controller process IDs and logs are in the same folder. Configure the QA account and dedicated test client in the shared frontend process environment for live runs.

## Switch to OpenAI

Set `QA_MODEL_PROVIDER=openai` and `OPENAI_MODEL` to a Chat Completions model available to your account. Load `OPENAI_API_KEY` from your environment or secret store and restart the CLI. The same chat and Maven runner use the selected provider. The bearer key is sent to the OpenAI endpoint.

## Local commands

| Command | Behavior |
|---|---|
| `/list` | See the available checks and what each verifies |
| `/auth` | Save QA authentication state for the configured origin |
| `/run project.edit.rename` | Run just the project rename check |
| `/last` | Show the results of this session's previous selection |
| `/rerun` | Rerun the suites with failed assertions in that selection |
| `/result <run_id>` | Read a completed run from local storage |
| `/quit` | Exit |

Local commands work while the model service is offline. For a single command, run `python3 -m qa_agent '/run project.create.uei'`. Set `GRANTS_RUN_TIMEOUT` to override the 240-second deadline. Set `GRANTS_MAVEN_OFFLINE=true` to run Maven with cached dependencies.

Each verdict includes its Java method, invocation counts, run ID and links to existing evidence under `target/qa-agent/runs`. Authentication state is stored under `target/qa-agent/auth`. If a saved session expires, refresh it with `/auth`. If the report flags failed cleanup, use the run ID and local report to identify the disposable project.

Run offline verification with `python3 -m unittest discover -s tests -v`.

To verify combined sign-in through the browser and Java runner against a local Grants fixture, run `QA_LOGIN_INTEGRATION=1 python3 -m unittest discover -s tests -p test_combined_login.py -v`. This requires the Python Playwright package, Google Chrome, and cached Maven dependencies; it uses synthetic credentials only.

## Interactive Forgot Password

Choose **Forgot password** or type it in chat. Enter the Grants email, then enter
the six-digit OTP when the agent asks. It uses the existing Java `ForgotPage`
steps in a background browser and waits for your input in the agent. After verification, enter and
confirm a new password. No OTP or new password is sent to the model or chat log.
After Grants confirms a successful reset, the configured account's new password
is saved automatically as `GRANTS_PASSWORD` in the owner-only local runner
settings. This also completes in the background if the browser tab closes. Cancel exits the password action and keeps your main browser session available.

New password and confirmation are sent to Grants as entered. Grants checks
current-password reuse, matching fields, and its password-strength rules. The
agent returns the validation text displayed by Grants without rewriting it,
and keeps the form available for corrections.

During an OTP cooldown, the existing **Request OTP** button stays disabled.
When Grants permits another request, that same button enables in place and
the wait notice disappears. No refresh or new recovery browser is required.

## Password changes and saved credentials

Choose **Change the account password** under **Password settings** to enter **Current password**, **New password**, and **Confirm new password**. The selected account's saved credentials open Grants password settings; the current password you enter is submitted with the new password and confirmation. Grants validates all three fields and its validation messages are returned unchanged. Password fields travel through the private password form and worker input, never the model or chat log. Forgot Password continues to ask only for a new password and confirmation after OTP verification.

A confirmed success from either **Forgot password** or **Change the account password** automatically updates `GRANTS_PASSWORD` only when **Configured account** is selected. The next action and a restarted agent read the updated value. Failed, canceled, or rejected changes leave it untouched. Selecting **My account** keeps the replacement password only in that browser session; it never writes it to configured settings, even if the email matches the configured account.

Password-change completion watches Grants' `PUT /auth/change-password` response and waits for the application's success notification before returning control to the main session. The agent then shows a persistent success status and confirms when the configured password was saved locally.

Accepted OTP verification advances to password entry once. Delayed polling or browser navigation must not restore the OTP prompt. Reopening an already verified recovery resumes the password form; an actual application rejection still permits entering a corrected code.

The sidebar has separate **Complete semiannual technical report** and **Complete semiannual financial report** actions. Each starts with client and project selection, then asks directly for its own reporting period. Submitted Technical reports do not disable Financial reports, or the reverse. **Choose another report** continues on the same project with its remaining report types.

Individual report actions keep submitted reports visible but disabled. A submitted baseline disables that project for the baseline action; fully submitted reports disable the project only for the corresponding Technical, Financial, or Annual action. Mixed reporting periods remain available, with each submitted period disabled and marked already submitted. The full reporting workflow can still verify and download existing submitted reports.

Date pickers choose enabled days within the field's allowed range. Generated project end dates follow the selected start date, award received dates stay between the selected start and end dates, and each Indirect Expense row's To date follows its own From date. Generated dates use current/project/report context; explicit project dates remain exact and show an error if unavailable. Calendar selection handles locale-specific day/month ordering and verifies the displayed and saved dates.

If baseline completion requires an environmental clearance date, the agent selects an enabled date, clicks **Update** on the project form, and verifies the saved date after reopening Reports before continuing submission. Retrying a baseline reuses its existing matching collaborator rows.

Report filling waits for each section to load, fills every editable field (including optional narratives and fields without IDs), and records dropdowns, radio choices, acknowledgements, dates, and attachments. Calculated and disabled fields remain controlled by Grants. Before submission or returning an annual draft result, the runner reloads the report in the same browser and checks every saved section against the entered values. A missing field, rejected save, or value lost after reload stops the action. Retry rechecks saved sections and fills missing values.

**Upload or replace SF424C file** runs immediately after client and project selection, without asking for report values. It uploads the synthetic SF424C construction-budget workbook, or uses **Replace** if a file is already attached. The workbook contains the required **Broadband Deployment** sheet. The action checks Grants' upload response and verifies the saved filename after reloading, then leaves the file attached. It does not download or delete the attachment. Rejected uploads show the application's validation message.

When reporting requires a missing environmental clearance date, the agent reads the selected project’s saved start and end dates, prefers the midpoint, and selects an enabled day strictly between those dates. It stops before Update or baseline submission if no such day exists. It does not default clearance to today; certification dates retain their own rules.

Cap auto-generated projects at three semiannual periods per report type, with a minimum of two. Enforce the upper bound after enabled-calendar adjustments as well.

The individual **Complete annual report** action fills all sections, reloads to verify saved values, submits and confirms Submitted status, and verifies the downloaded file in the same private browser. A failed download can be retried without submitting the report again. The full reporting workflow retains its draft-then-submit sequence.

Cancel checks enter unsaved values before clicking Cancel. Profile cancellation verifies the original names, email and phone after reopening; client cancellation fills all fields and verifies no client was created and the form reset; project cancellation fills multiple project fields and verifies no project was created and the form reset. These actions never click Save, Create or Update.

## Visible Chrome on each user's own device

Check the browser mode below **Grants QA** in the header. **Browser: Visible on this device** opens Chrome when you sign in and keeps the same browser visible for subsequent actions. **Browser: Background** identifies the shared service, whose browsers stay private on the server. The tab title also identifies Visible Chrome or Background mode. Each teammate must run the local agent on their own device for visible Chrome there. Do not add an extra visible-agent link or option to the interface.

Run the updated project on each laptop with `./start-local-agent.sh` from the repository root, then open `http://127.0.0.1:8766`. This starts a local-only Python/Java runner and uses `target/qa-local` for private state. Google Chrome must be installed. Configure a model endpoint only if you need model routing; local Gemma defaults to 8090. You can also run `python3 -m qa_agent --web --visible-browser --port 8766` from this folder after clearing public sharing environment variables.

The shared public link always executes automation on the server Mac, in background browsers. Public configuration with `QA_WEB_VISIBLE_BROWSER=true` is rejected. The local launcher removes public-origin and tunnel settings and binds only to localhost. Do not tunnel the local visible service. Sharing a Grants login still shares that application's data and permissions; browser contexts, agent actions, progress and results remain private to each agent window/device.


## One connected browser session

Agent sign-in verifies Grants once and leaves its dashboard open. Client, project, profile, dashboard and reporting actions reuse that window and navigate from the previous action to the required page. Canceling or leaving a report action resets its selection and retains the browser. Password flows also reuse the same Chrome. Sign-in and recovery checks use a temporary empty context when they need a signed-out page, so their tests do not consume the main login.

**Sign out of agent** in the top-right corner clears the agent account and closes its private browser. **Dashboard → Sign out of Grants** signs out only from Grants and leaves the agent account selected. Further Grants actions require **Sign-in → Check sign-in**, which restores the application session in that Chrome. A missing login disables the applicable Sign out control; repeated requests return “Cannot sign out because no user is logged in.” Closing Chrome or reaching the inactivity limit requires an explicit sign-in to open a browser again.
