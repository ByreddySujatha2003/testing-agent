# Grants QA chat agent build plan

Build a terminal chat in this repository that answers “Can you test project edit?” by running an identifiable Java test and telling the tester exactly what it established. Start with project rename persistence as the meaning of “project edit” and say that in the reply. Someone asking about dates, status, or permissions is asking for different coverage.

## Design for this repository

Keep Playwright Java, TestNG, Maven, page objects, and the existing reporting hooks. Add a small Python package named `qa_agent` at the repository root. Python is already available in the companion testing-agent workspace. This package only needs to launch Maven, read XML, call a configurable model provider over HTTPS, and run a terminal prompt. The companion `browser_check.py` is a separate browser probe. The chat entry point should be `python3 -m qa_agent` from the Maven project.

The explainer's three tools fit this repo. Implement them as ordinary functions, so a second client could later reuse them through MCP. Use the developer-hosted Gemma service by default. Both Gemma and OpenAI can supply one text reply per request. Keep suite selection and result interpretation behind the same local validation for either provider.

| Tool | Input | Returns |
|---|---|---|
| `list_suites()` | None | Stable IDs, aliases, precise assertions, prerequisites, and fixture effects in plain language |
| `run_suite(suite_id)` | One enabled catalog ID | A fresh run ID. For the pilot, wait for the test to finish and save its result before returning. |
| `get_run_result(run_id)` | An ID issued by this runner | Suite ID, outcome, invocation counts, elapsed time, checked behavior, failing stage, and available local evidence references |

## Seed catalog

A suite ID can map to a single TestNG method. The private catalog stores its class, method, expected invocation count, and prerequisites. The model sees a short description of the assertion. Enable an entry after demonstrating that its selector runs independently against the intended QA environment.

| Proposed ID | Maven selector | Claim a passing run supports |
|---|---|---|
| `project.create.required` | `ProjectTest#emptyFieldValidations` | Saving a blank create form displays the expected required-field errors. |
| `project.create.uei` | `ProjectTest#rejectsMalformedUei` | Both malformed UEI examples in the data provider trigger the expected validation. |
| `project.create.cancel` | `ProjectTest#cancelDiscardsUnsavedProjectName` | The draft name is empty after canceling and reopening the create form. |
| `project.edit.rename` | Proposed `ProjectTest#renameProjectPersistsAfterReload` | A saved name change survives reloading the project list. Add this entry in task 3. |
| `auth.login.valid` | `LoginTest#validLogin` | Valid credentials reach the authenticated dashboard. Add the dashboard assertion in task 3. |

The reporting workflow has a different scope. `GrantsEndToEndTest#Grants` creates a client and project, then runs baseline, semiannual, and annual-draft steps. The baseline step can edit a clearance date conditionally. `annualReportDraft()` is a helper that uses earlier report state. If someone requests only the annual draft, describe that dependency and offer the full workflow by name once it has a verified catalog entry. Launch it only if the tester requests that broader scope.

## Build tasks

Give the coding model one numbered task at a time. Each task ends in an observable check.

### 1. Define the catalog and a no-browser selection check

Create `qa_agent/catalog.json` and `qa_agent/catalog.py`. Start with the three existing create-form methods. Include separate fields for aliases (“cancel a new project”), what the test verifies, and its fixture requirements. Validate unique IDs and literal Java class and method names. Export the public view through `list_suites()`. Track known gaps such as rename until the corresponding test is enabled.

**Acceptance.** Listing produces three distinct create-form checks. Looking up `project.edit.rename` at this point returns a coverage gap. An unknown ID or a selector typed into chat starts zero processes.

### 2. Run one method and read evidence from that execution

Implement `qa_agent/runner.py` and `qa_agent/results.py`. Pin Surefire 3.2.5 in `pom.xml` for the pilot and give its reports directory a configurable Maven property with the usual directory as the default. Run the Maven `test` lifecycle from the repository root so changed test sources are compiled. Build an argument array from the trusted catalog and configuration. The equivalent manual selector for the first entry is below. [Surefire method selection](https://maven.apache.org/surefire-archives/surefire-3.2.5/maven-surefire-plugin/examples/single-test.html)

```sh
mvn '-Dtest=ProjectTest#emptyFieldValidations' test
```

Allocate `target/qa-agent/runs/<uuid>/` before launching. Direct Surefire XML there, record the selector and duration, and write the final result atomically. Run serially. Configure `ExtentManager` and `ScreenshotUtil` to use that run's artifact directory when supplied and preserve their existing standalone defaults. Only attach files actually produced. The current teardown captures a failure screenshot when possible. Trace recording would require additional implementation.

Classify a pass only when Maven succeeded and all expected invocations of the requested method passed in fresh XML. A failed feature assertion is a failure. A missing or expired session, build error, failed setup/teardown, timeout, missing XML, or mismatched selector is a blocked or inconclusive run. Report skips explicitly. Distinguish the two data-provider rows and preserve partial counts. Extract the class, method, failure type and a safe assertion label. Raw XML, stack traces, screenshots and Maven output stay local. Use a configurable deadline and terminate the child process tree on timeout.

`AuthenticatedBaseTest` requires `playwright/.auth/grants-state.json`. Keep `AuthSetup#saveLoginState` as a runner prerequisite using the existing `GRANTS_EMAIL` and `GRANTS_PASSWORD` variables. Configure the login and dashboard navigation used by the pilot through a runner-owned QA base URL. For project tests, supply the existing `grants.test.client` property for a dedicated QA client. A missing fixture should give the tester a specific setup message. Make browser mode configurable for unattended runs, including auth setup. Account for the current headed browser, slow motion and teardown delay when setting the timeout.

**Acceptance.** A selected method produces its own result and report. Parser fixtures cover pass, assertion failure, skipped, wrong method, setup failure, stale/missing XML, and a data-provider run with one failed row. A pre-existing green report cannot turn a failed launch into a pass.

### 3. Make the requested feature testable in isolation

In `src/test/java/tests/ProjectTest.java`, add `renameProjectPersistsAfterReload`. Start at the dedicated QA client's project list. Create a disposable project with a unique name and award identifier, reusing the field-filling logic in `createProject` and its existing page object. Check where that helper expects navigation to start to avoid selecting the client twice. Call `ProjectPage.editProject(oldName, newName)` and `updateButton()`, wait for save completion, reload or reopen the list, find the exact new name, and assert that the exact old name is absent. If the list is filtered or paginated, search both names explicitly. Clean up only this run's project in teardown, including the case where the update failed and the project retained its original name. Record a cleanup error separately from the rename assertion.

In `src/test/java/tests/LoginTest.java`, `validLogin()` currently clicks Sign In and prints a success message. Reuse `LoginPage.login`, read the existing runner credential variables, and assert the authenticated dashboard loads. Use the same configured application origin as auth setup. Keep credentials out of source, chat, logs and model input.

**Acceptance.** Run each method by itself against QA, confirm its report contains that exact method, then enable its ID. A rename request should execute one project test with its own fixture and touch no reports. Its reply should state that the project name persisted after reload. A request to edit a project budget still reports missing coverage.

### 4. Implement the two model providers behind one interface

Create `qa_agent/model_client.py` with `complete(prompt: str) -> str`. The caller supplies a sanitized prompt and receives reply text or a typed provider error. Select the provider once at startup using `QA_MODEL_PROVIDER` (default `gemma`). Keep the HTTP request construction, timeout, bounded retry, and response decoding in this module. Use the same chat code, catalog and Maven runner for both providers.

| Setting | Developer-hosted Gemma | OpenAI |
|---|---|---|
| Provider | `QA_MODEL_PROVIDER=gemma` | `QA_MODEL_PROVIDER=openai` |
| Destination | `GEMMA_CHAT_URL`, the full HTTPS URL supplied by the developer, including `/v1/chat/completions` | Fixed `https://api.openai.com/v1/chat/completions` |
| HTTP headers | `Content-Type: application/json` only for the application protocol. Omit authorization entirely. | `Content-Type: application/json` and `Authorization: Bearer <OPENAI_API_KEY>` |
| JSON payload | Only `messages`, containing one user message with the prompt | The same `messages` plus `model` from `OPENAI_MODEL`, a Chat Completions model available to the account |
| Reply | Read the nonempty string at `choices[0].message.content` | Read the same field |

Gemma startup configuration for the URL supplied by the developer:

```sh
export QA_MODEL_PROVIDER=gemma
export GEMMA_CHAT_URL='https://icing-overflow-lushness.ngrok-free.dev/v1/chat/completions'
python3 -m qa_agent
```

To switch later, set `QA_MODEL_PROVIDER=openai`, load `OPENAI_API_KEY` from the user's environment or secret store, set `OPENAI_MODEL`, and restart the CLI. Validate only the selected provider's configuration. Construct headers per request. Send the key only to the fixed OpenAI destination, disable HTTP redirects for model calls, exclude the model key from Maven's environment, and keep headers out of logs. Provider changes are explicit so an outage cannot send a request to another service. [OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) · [OpenAI API authentication](https://platform.openai.com/docs/api-reference/authentication)

For Gemma, match the supplied contract exactly. The server selects its fine-tuned model. Put any instructions for JSON output in the prompt. The supplied API does not document native tools, a model name field, temperature, streaming flags, or a response schema parameter. Give HTTP calls a timeout. On HTTP 429, use a short bounded backoff (for example, wait 3 and 6 seconds for at most two retries). Honor a longer valid `Retry-After` if it fits the deadline, otherwise return a rate-limited error with the suggested wait. An offline tunnel, HTTP error, HTML body, or missing reply text produces a model-service error. HTTP retries repeat only the model request.

**Acceptance.** With a fake HTTP transport, assert the exact method, destination, headers and JSON for both providers. Set a dummy OpenAI key while testing Gemma and verify the request still has no auth header or model field. Verify missing OpenAI settings, an empty choices list, tunnel HTML, 429 followed by success, and exhausted retries. Every case can run offline with dummy values. A retry followed by a valid selection dispatches the selected suite exactly once.

### 5. Add the chat turn and session memory

Implement `qa_agent/chat.py` and `qa_agent/__main__.py`. A turn reads the public catalog, resolves the request, validates the complete selection, executes each unique requested suite serially, then renders the stored results. Keep the last selection and run IDs in local session state so “what failed?” reads the previous results and “rerun the failed one” starts a fresh run linked to the old one.

Pass one prompt to `complete()` containing the routing instructions, public catalog, relevant session context, and sanitized request. Ask for exactly one JSON object, for example `{"action":"run","suite_ids":["project.edit.rename"],"unmatched":[]}` after the rename test is enabled. Parse the reply locally. Accept only `list | run | last_result | rerun_failed | clarify | uncovered`. Only `run` can supply new suite IDs. Resolve follow-ups against session state. Validate field types, the entire ID list, and the action before dispatch. For a malformed selection, request one correction, then show the available choices. If the provider is unavailable, show the service error and keep explicit local list/run/result commands usable.

Use short, sanitized task text and catalog metadata as model input. Keep credentials, URLs, fixture contents, raw logs and grant records out of prompts. Build verdict sentences in code from stored results. An optional second model call can explain a failure using a safe assertion label and evidence ID. Keep the original verdict and evidence available if explanation fails. Show missing coverage alongside results when a multi-part request is only partially covered.

**Acceptance.** With a stubbed model and runner, “test login and project edit” selects exactly two IDs and prints two distinct results. “What failed?” launches zero processes. “Rerun the failed one” runs only the failed suite and preserves the first run. “Test this flow” with no referent asks which flow. An invented ID mixed with a valid one launches zero processes. Inspect captured model requests with synthetic credentials and grant data in runner fixtures to confirm neither crosses into the prompt.

### 6. Verify the whole conversation

Run the CLI with the developer-hosted Gemma service and the disposable QA client when the tunnel is available. Verify the OpenAI path with the fake transport until account credentials are available. Try exact names and natural paraphrases. Compare the actual selected methods and printed outcomes against their fresh Maven reports.

| Tester asks | Expected behavior |
|---|---|
| “Can you check if changing a project's name sticks?” | Runs only the rename method and reports the result after reload. |
| “Can I cancel creating a project without keeping my draft?” | Runs only create-form cancel. |
| “Does it reject a bad UEI?” | Runs both data-provider cases and reports their counts. |
| “Does project edit work for a read-only user?” | Identifies missing role-specific coverage. |
| “Why did that fail?” | Reads the identified run and cites its assertion or setup stage and available evidence. |
| “Run project edit” with expired authentication | Reports the session problem and that rename persistence was unverified. |

The pilot is ready when a tester can reproduce a chat verdict by running its named Java method, open the evidence from that exact run, and distinguish a product assertion failure from a setup problem or a coverage gap.
