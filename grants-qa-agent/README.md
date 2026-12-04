# Grants QA chat agent

## Open the browser UI

Start the local server from this folder.

```sh
python3 -m qa_agent --web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Use **Sign in** to choose the configured QA account or sign in with your own Grants account for the browser session. The **Testing as** label in the top-right corner shows the account email used for checks. Then type a request in **QA chat**, or click a test suite to run it directly. **Recent runs** shows the verdict, selected Java method, and available report downloads. The server reads the environment variables from the terminal where it was started.

Use `--port 8766` if port 8765 is taken. Run `python3 -m qa_agent` without `--web` for terminal chat.

## Demonstrate to a client

From the browser, click **Switch account** at the top of the page and choose the configured QA account or your own Grants account. A personal account uses the same QA application and has its own login session and run history.

Choose **Create a client** or type **Create client**. Then select **Auto-generate values** for a unique client name and generated sample details, or select **Enter my details** to complete the form. You can also type your choice in chat. The form requires Name, Recipient organization, Street address, City, State and ZIP. Client description is optional. Playwright enters those values in Grants and verifies the saved client after reopening Manage Clients. The result shows the exact client name and a full-page screenshot when available.

For a project demo, first create or choose a dedicated QA client in Grants. Enter its exact name under **Switch account → QA client for project checks**, or leave that selection blank to use the configured client. Try **“Can you test creating a new project?”** or **“Can you test whether changing a project’s name sticks?”** Open **View screenshot** in the result to show the sample row before cleanup. **Technical details** has the Java method and run ID.

Use **What we can check** to search all Grants-Automation areas. Existing methods with interactive email codes, account changes, or reports that need a prepared fixture show **Needs setup** with the reason. The full Grants reporting workflow is available as a separate action and uses the existing end-to-end sequence.

Playwright saves cropped screenshots of the synthetic test records. The current Gemma compliance API accepts text messages and routes the test request. The test runner verifies the result and supplies the screenshot.

## Client workflow and evidence

Choose **Delete a client by name**, select one or more clients, and review their project counts. Choose **Confirm deletion** or **Cancel**. The runner uses Grants' Delete action and verifies that the selected clients are absent after reopening Manage Clients. Choose **Edit a client**, select one client, and change any of its prefilled details. Playwright verifies the saved values by reopening the client editor in Grants.

Use **Recent results → What happened** for runner steps, **View full-page screenshot** where a screenshot was captured, and **Technical details** for the TestNG method and run ID. Browser results remain available on reload. After a service restart, sign back in with the same personal Grants account to reopen its history.

The browser catalog is defined in `qa_agent/catalog.json` and `Catalog.list_checks()` in `qa_agent/catalog.py`. The named client methods are in `java/client-create.inc`. The runner stages them into the Grants-Automation Java test class in a temporary workspace.

In **Projects**, choose **Create a project**, select one client from the signed-in account, then choose **Auto-generate values** or **Enter my details**. Playwright keeps the project in Grants and verifies it after reopening that client's project list. **Check create project field validations** submits the blank form and shows Grants' messages in chat.

Choose **Edit project details**, select one client and one of its projects, then update the prefilled form. Playwright reopens the project editor after saving to verify the changes. **Reject an invalid UEI** uses fixed examples covering a short UEI and a UEI with an invalid character.

## Previously kept samples

The browser has one client creation check. Existing kept sample records are still available to their original Grants account. Sign in again if the agent asks to refresh the account before deleting a sample.

The browser that created a kept sample can find it under **Kept clients** when using the same Grants account. Use **Delete** beside the sample, or ask to delete it by its full name, such as **QA Client 4827**. Both open the same confirmation as **Delete a client by name**.

New demo captures show the full Grants page with the test record visible. They cover other client or project rows and identifying account information on the shared UI. Older run screenshots retain their original framing.

## Prerequisites

Run the agent from this folder with Python 3.10 or later, Maven, Java 17, and Chromium for the Playwright Java version used by Grants-Automation. The runner uses the bundled [Grants-Automation-agent](../Grants-Automation-agent) project by default. Set `GRANTS_REPO` to an absolute path to use a different Java checkout.

Each execution stages the relevant Java sources and POM in a temporary Maven project. The agent reuses ProjectTest and its page objects, adds the rename-persistence method from `java/project-rename.inc`, and supplies its own QA login, authentication and reporting integration. Maven compiles the staged sources and runs only the catalog's method.

## Start with Gemma

Set the QA origin and dedicated client to the values for your test environment. Load the QA account credentials as `GRANTS_EMAIL` and `GRANTS_PASSWORD` from your local shell or secret store.

```sh
export QA_MODEL_PROVIDER=gemma
export GEMMA_CHAT_URL='http://127.0.0.1:8080/v1/chat/completions'
export GRANTS_URL='https://qa.example.test'
export GRANTS_TEST_CLIENT='Your dedicated QA client name'
python3 -m qa_agent
```

At the prompt, run `/auth` to save the QA session for project tests. Then try “Can you check if changing a project's name sticks?” or “Does it reject a bad UEI?” The rename check creates a disposable project under the configured QA client. It checks the saved name after reopening the project list and removes its fixture.

Gemma defaults to the local llama.cpp API at port 8080 and sends the messages-only payload without an API key. Set `GEMMA_CHAT_URL` to a full HTTPS chat endpoint to use a remote Gemma instance. Use behavior descriptions in chat and keep account details, private grant records, or app logs out of the request. The model sees catalog descriptions and sanitized request text. Java reports, screenshots and credentials stay local.

## Share through ngrok

The shared frontend uses HTTP Basic sign-in on the HTTPS ngrok URL. Set `QA_WEB_PUBLIC_ORIGIN` to that URL's origin and `QA_WEB_AUTH_FILE` to an owner-only file containing one `username:password` entry. Set `QA_WEB_RUN_DIR` to a separate folder for the runs and saved QA session created by this shared instance. To keep the existing public model API on the same domain, set `QA_WEB_FORWARD_LOCAL_MODEL=true` and point the ngrok tunnel to the QA frontend port. Only the exact `POST /v1/chat/completions` route forwards to Gemma on port 8080. The shared sign-in grants access to the frontend, test controls, verdicts, and the cropped screenshots of synthetic records. Raw reports and full-page screenshots remain in the local runner directory.

The shared Playwright runner reads `target/qa-share/runner.env`. Set the four values there as plain `KEY=value` lines without surrounding quotes. Use the application origin for `GRANTS_URL`, the exact QA client name for `GRANTS_TEST_CLIENT`, and the dedicated QA account for `GRANTS_EMAIL` and `GRANTS_PASSWORD`. The web process picks up saved changes on the next request. Use **Switch account** to choose the configured QA account or sign in with your own Grants account. Chats and results are scoped to each browser. Browsers that use the same verified credentials reuse the Grants session for that account. Use `/auth` to explicitly refresh that session. Both account options use the configured QA origin and dedicated QA client. The model client uses its own configuration and receives only the sanitized request, public catalog, and previous suite outcomes. For a separate local CLI, set `QA_RUNNER_ENV_FILE` to the absolute path of the runner file or export the same four variables in your shell.

Automated Profile checks use the current Grants QA account and its saved Playwright login. Use **Switch account** to change between the configured account and your own Grants account.

Login and Forgot Password tests use `BaseTest` and start in a fresh browser session. The other modules use `AuthenticatedBaseTest` and load the selected Grants account’s saved session. A successful **Sign out** ends that session. Use **Switch account** to sign in again before running authenticated checks.

The agent runs checks in headless Chromium. To watch **Cancel the client form**, run it from the local Grants QA page at `http://127.0.0.1:8765/`. That check opens a visible Chromium window and slows down the form steps. **Open profile in Grants** verifies that the selected account can open its Profile editor. Create, rename, delete, and profile updates use the signed-in Grants account on the configured site. To see saved changes, refresh that site in your own browser while signed in to the same account. The chat shows results and reasons. Screenshots and technical details are available under **Recent results**.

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
