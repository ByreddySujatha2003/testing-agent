"use strict";

const statuses = { passed: "Passed", failed: "Failed", blocked: "Couldn’t complete", skipped: "Skipped" };
const areaOrder = ["Sign-in", "Forgot Password", "Profile", "Dashboard", "Clients", "Projects", "Reports"];
const signInOrder = new Map([
  "auth.login.valid",
  "auth.login.missingfields",
  "auth.login.missingemail",
  "auth.login.missingpassword",
  "auth.login.invalidemail",
  "auth.login.badcredentials",
  "auth.login.forgot",
].map((suiteId, index) => [suiteId, index]));
const get = (id) => document.getElementById(id);
const windowSessionKey = "grants-qa-window-session";
const navigationType = performance.getEntriesByType("navigation")[0]?.type;
// Reload resumes this window. A newly opened/duplicated tab starts signed out,
// even when the browser copies its opener's sessionStorage.
let windowSession = ["reload", "back_forward"].includes(navigationType)
  ? sessionStorage.getItem(windowSessionKey) : null;
if (!windowSession) {
  sessionStorage.removeItem(windowSessionKey);
  sessionStorage.removeItem("grants-qa-active-result");
}
let stateVersion = 0;
const assetCache = new Map();
let busy = false;
let activeClientForm = null;
let activeClientChoice = null;
let activeRunId = sessionStorage.getItem("grants-qa-active-result");
let latestState = null;
const noSignedInUser = "Cannot sign out because no user is logged in.";

function isSignOutRequest(text) {
  const intent = String(text || "").toLowerCase().trim().replace(/[?.!]+$/, "").replace(/\s+/g, " ");
  return intent === "/run dashboard.session.logout" || /^(?:(?:please|can you|could you|test) )?(?:sign[ -]?(?:me )?out|log[ -]?(?:me )?out)(?: (?:of|from) (?:the )?(?:agent|grants(?: application)?))?(?: please)?$/.test(intent);
}

function updateSignOutControls() {
  const agentSignedIn = Boolean(latestState?.agent_logged_in);
  const grantsSignedIn = agentSignedIn && Boolean(latestState?.saved_auth);
  get("signout-button").disabled = busy || !agentSignedIn;
  get("signout-button").title = agentSignedIn ? "Sign out of the agent" : noSignedInUser;
  for (const control of document.querySelectorAll('[data-suite-id="dashboard.session.logout"]')) {
    control.disabled = busy || !grantsSignedIn;
    control.title = grantsSignedIn ? control.dataset.availableTitle : noSignedInUser;
  }
}

function element(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function labelFor(suiteId) {
  return latestState?.suites.find((suite) => suite.id === suiteId)?.title
    || ({ "auth.setup": "Grants account sign-in", "client.delete.kept": "Delete a kept sample client",
          "client.create.saved": "Client creation with cleanup",
          "client.create.keep": "Sample client creation",
          "client.create.open": "Open Create Client in Grants",
          "dashboard.display.opens": "Dashboard overview (retired)",
          "profile.fields.required": "Required profile fields (retired)",
          "client.lookup.named": "Find client for deletion",
          "client.delete.selected": "Delete clients",
          "project.create.named": "Create a project" }[suiteId] || suiteId);
}

async function agentFetch(url, settings = {}) {
  const headers = new Headers(settings.headers);
  headers.set("X-Grants-Session", windowSession || "new");
  const signal = settings.signal || (settings.method === "POST" ? undefined : AbortSignal.timeout(20000));
  const response = await fetch(url, { ...settings, headers, signal });
  const token = response.headers.get("X-Grants-Session");
  if (token) {
    windowSession = token;
    sessionStorage.setItem(windowSessionKey, token);
  }
  return response;
}

async function request(url, settings) {
  const response = await agentFetch(url, settings);
  const contentType = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
  const data = contentType === "application/json" ? await response.json().catch(() => null) : null;
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new Error("Grants QA returned an unexpected response. Refresh the page and check Recent results.");
  }
  if (!response.ok) {
    const error = new Error(data.error || "The local agent couldn't complete the request.");
    error.state = data.state;
    throw error;
  }
  return data;
}

function renderState(state) {
  if (latestState && (latestState.account_type !== state.account_type || latestState.account_email !== state.account_email)) {
    for (const asset of assetCache.values()) asset.then(URL.revokeObjectURL).catch(() => {});
    assetCache.clear();
  }
  const suitesChanged = JSON.stringify(latestState?.suites) !== JSON.stringify(state.suites);
  latestState = state;
  const visibleBrowser = state.browser_visible === true;
  get("browser-mode").textContent = visibleBrowser
    ? "Browser: Visible on this device"
    : "Browser: Background";
  get("browser-mode").title = visibleBrowser
    ? "Chrome opens when you sign in and stays visible for your actions."
    : "Actions on this shared service run in a background browser to keep teammates' Chrome windows private.";
  document.title = visibleBrowser ? "Grants QA · Visible Chrome" : "Grants QA · Background";
  get("provider").textContent = state.model_configured
    ? state.provider + " · Configured"
    : state.provider + " · Setup needed";
  const account = state.account_type === "configured" ? "Configured" : state.account_email;
  get("auth-status").textContent = !state.agent_logged_in
    ? "No user login"
    : account;
  get("default-account-help").textContent = state.configured_account
    ? "Sign in to the agent and Grants together using the configured Grants credentials."
    : "No configured account credentials are loaded; select your account or update local settings.";
  get("personal-help").textContent = state.qa_configured
    ? "Use your existing Grants credentials. We verify them in Grants before signing you in."
    : "Enter the Grants QA URL and credentials to sign in to Grants.";
  get("personal-url-row").hidden = state.qa_configured;
  get("personal-url").required = !state.qa_configured;
  get("auth-status").title = state.agent_logged_in
    ? (state.saved_auth
      ? "The selected agent account has an active Grants login. All modules share its browser."
      : "Use Check sign-in in the Sign-in module to sign in to Grants again.")
    : "No agent account is selected.";
  get("auth-button").textContent = state.agent_logged_in ? "Switch account" : "Sign in";
  document.querySelector(".auth-indicator").classList.toggle("saved", state.agent_logged_in && state.saved_auth);
  get("suite-count").hidden = false;
  get("suite-count").textContent = state.suites.length;
  if (suitesChanged) renderSuites();
  updateSignOutControls();
  if (!state.runs.some((run) => run.run_id === activeRunId)) {
    activeRunId = state.runs[0]?.run_id || null;
  }
  renderRuns();
  renderKeptClients();
}

function renderSuites() {
  if (!latestState) return;
  const query = get("suite-search").value.trim().toLowerCase();
  const groups = Map.groupBy
    ? Map.groupBy(latestState.suites, (suite) => suite.area || "Other checks")
    : latestState.suites.reduce((areas, suite) => {
      const area = suite.area || "Other checks";
      if (!areas.has(area)) areas.set(area, []);
      areas.get(area).push(suite);
      return areas;
    }, new Map());
  if (!groups.has("Forgot Password")) groups.set("Forgot Password", []);
  const existing = new Map(Array.from(get("suites").querySelectorAll("details"), (group) => [group.dataset.area, group.open]));
  const sections = [];
  const orderedGroups = [
    ...areaOrder.filter((area) => groups.has(area)).map((area) => [area, groups.get(area)]),
    ...Array.from(groups.entries()).filter(([area]) => !areaOrder.includes(area)),
  ];
  for (const [area, suites] of orderedGroups) {
    if (!suites.length) {
      if (area.toLowerCase().includes(query)) {
        const section = element("section", undefined, "suite-section");
        section.dataset.area = area;
        section.append(element("h3", area));
        sections.push(section);
      }
      continue;
    }
    const orderedSuites = area === "Sign-in"
      ? [...suites].sort((left, right) =>
        (signInOrder.get(left.id) ?? signInOrder.size) - (signInOrder.get(right.id) ?? signInOrder.size))
      : suites;
    const matching = orderedSuites.filter((suite) =>
      [suite.title, suite.summary, suite.id, area, ...suite.aliases].join(" ").toLowerCase().includes(query));
    if (!matching.length) continue;
    const section = element("details", undefined, "suite-section");
    section.dataset.area = area;
    section.open = Boolean(query) || existing.get(area) === true;
    const heading = element("summary");
    heading.append(element("span", area), element("small", matching.length));
    section.append(heading);
    for (const suite of matching) {
      const control = element("button", undefined, "suite");
      if (suite.scenario_type === "positive") control.classList.add("suite-positive");
      control.title = suite.manual || suite.summary;
      control.dataset.suiteId = suite.id;
      control.dataset.availableTitle = control.title;
      const icon = element("span", suite.manual ? "○" : "▤", "suite-icon");
      icon.setAttribute("aria-hidden", "true");
      const label = element("span");
      label.append(element("strong", suite.title));
      if (suite.scenario_type === "positive") label.append(element("small", "Positive path", "suite-badge"));
      if (suite.manual) label.append(element("small", "Needs setup"));
      control.append(icon, label);
      section.append(control);
      control.type = "button";
      control.disabled = busy;
      control.addEventListener("click", () => {
        if (suite.manual) {
          appendMessage("agent", suite.title + "\n" + suite.manual);
        } else {
          closeClientForm();
          closeClientChoice();
          send("/run " + suite.id, suite.title);
        }
      });
    }
    sections.push(section);
  }
  if (!sections.length) sections.push(element("p", "No checks match your search.", "empty-runs"));
  get("suites").replaceChildren(...sections);
  updateSignOutControls();
}

function assetUrl(url) {
  if (!assetCache.has(url)) {
    const pending = agentFetch(url).then(async (response) => {
      if (!response.ok) throw new Error("This file is unavailable in this agent window.");
      return URL.createObjectURL(await response.blob());
    }).catch((error) => { assetCache.delete(url); throw error; });
    assetCache.set(url, pending);
  }
  return assetCache.get(url);
}

function screenshotButton(run) {
  const button = element("button", undefined, "proof-image");
  button.type = "button";
  const image = element("img");
  image.alt = "";
  const screenshot = assetUrl(run.screenshot);
  screenshot.then((url) => { image.src = url; }).catch(() => { image.alt = "Screenshot unavailable"; });
  button.append(image, element("span", run.full_page_proof ? "View full-page screenshot" : "View screenshot"));
  button.addEventListener("click", () => {
    get("proof-heading").textContent = (run.title || labelFor(run.suite_id)) + " · Screenshot";
    const caption = run.sample_state === "kept"
      ? run.sample_client + " appeared in Grants at the end of the check."
      : run.sample_client
        ? run.sample_client + " appeared in Grants. This screenshot was taken before the test removed the sample."
        : run.suite_id === "client.delete.named"
          ? "Manage Clients after deletion. The exact client was absent."
          : run.suite_id === "client.delete.selected"
          ? "Manage Clients after Playwright verified the selected clients were absent."
          : run.suite_id === "client.create.named"
          ? "Grants displayed this client after saving. The client was kept."
          : "Captured in Grants during the test.";
    get("proof-caption").textContent = caption + (run.full_page_proof
      ? " Other client or project records and account details are covered in this full-page capture."
      : "");
    get("proof-preview").alt = run.sample_client || (run.title || labelFor(run.suite_id));
    get("proof-preview").removeAttribute("src");
    screenshot.then((url) => { get("proof-preview").src = url; }).catch(() => {
      get("proof-caption").textContent = "This screenshot is unavailable in this agent window.";
    });
    get("proof-dialog").showModal();
  });
  return button;
}

function renderKeptClients() {
  const names = latestState.kept_clients || [];
  get("kept-clients").hidden = !names.length;
  get("kept-list").replaceChildren(...names.map((name) => {
    const row = element("div", undefined, "kept-row");
    const button = element("button", "Delete", "quiet-button delete-kept");
    button.type = "button";
    button.disabled = busy;
    button.setAttribute("aria-label", "Delete " + name);
    button.addEventListener("click", () => send("/delete-kept " + name, "Delete " + name));
    row.append(element("span", name), button);
    return row;
  }));
}

function renderRuns() {
  const list = get("run-list");
  const detail = get("run-detail");
  const runs = latestState.runs;
  if (!runs.length) {
    list.replaceChildren(element("p", "Your test results and reports will appear here.", "empty-runs"));
    detail.replaceChildren();
    return;
  }
  list.replaceChildren(...runs.map((run) => {
    const button = element("button", undefined, "run-choice");
    button.type = "button";
    button.setAttribute("aria-pressed", String(run.run_id === activeRunId));
    button.append(element("span", (run.title || labelFor(run.suite_id))), element("span", statuses[run.outcome], "status " + run.outcome));
    button.addEventListener("click", () => {
      activeRunId = run.run_id;
      sessionStorage.setItem("grants-qa-active-result", activeRunId);
      renderRuns();
      list.querySelector('[aria-pressed="true"]')?.focus();
    });
    return button;
  }));
  const run = runs.find((result) => result.run_id === activeRunId);
  if (!run) {
    detail.replaceChildren();
    return;
  }
  const heading = element("div", undefined, "result-heading");
  heading.append(element("h3", (run.title || labelFor(run.suite_id))), element("span", statuses[run.outcome], "status " + run.outcome));
  detail.replaceChildren(heading, element("p", run.detail));
  if (run.project_name) detail.append(element("p", run.project_name, "sample-note"));
  if (run.validation_messages?.length || run.client_deletions?.length) {
    const items = run.validation_messages?.length ? run.validation_messages
      : run.client_deletions.map(({ name, detail }) => name + " · " + detail);
    const list = element("ul", undefined, "client-results-list");
    list.append(...items.map((item) => element("li", item)));
    detail.append(list);
  }
  if (run.client_name) detail.append(element("p", run.client_name, "sample-note"));
  if (run.sample_client) {
    const note = run.sample_state === "kept" ? " was kept after the check."
      : run.sample_state === "deleted" ? " was deleted from Grants." : " was removed after the check.";
    detail.append(element("p", run.sample_client + note, "sample-note"));
  }
  if (run.cleanup) detail.append(element("p", run.cleanup));
  if (run.screenshot) detail.append(screenshotButton(run));
  if (run.steps?.length) detail.append(runSteps(run, true));
  const technical = element("details", undefined, "technical");
  technical.append(
    element("summary", "Technical details"),
    element("code", run.selector),
    element("p", run.counts.passed + " passed · " + run.counts.failed + " failed · "
      + run.counts.skipped + " skipped · " + run.elapsed_seconds + "s", "facts"),
    element("p", "Stage · " + run.stage, "facts"),
    element("code", run.run_id),
  );
  if (run.rerun_of) technical.append(element("p", "Reruns " + run.rerun_of, "facts"));
  if (run.artifacts.length) {
    const links = element("div", undefined, "artifacts");
    for (const artifact of run.artifacts) {
      const link = element("a", artifact.label);
      link.href = "#";
      link.addEventListener("click", async (event) => {
        event.preventDefault();
        try {
          const download = element("a");
          download.href = await assetUrl(artifact.url);
          download.download = artifact.filename || artifact.label;
          download.click();
        } catch (error) { appendMessage("agent", error.message); }
      });
      links.append(link);
    }
    technical.append(links);
  }
  detail.append(technical);
}

function runSteps(run, expanded = false) {
  const evidence = element("details", undefined, "run-steps");
  evidence.open = expanded;
  const list = element("ol");
  for (const step of run.steps || []) list.append(element("li", step));
  evidence.append(element("summary", "What happened"), list);
  return evidence;
}

function appendMessage(role, text, pending = false) {
  get("welcome").hidden = true;
  const message = element("div", undefined, "message " + role + (pending ? " pending" : ""));
  message.append(
    element("span", role === "user" ? "You" : "QA agent", "message-author"),
    element("p", text, "message-text"),
  );
  get("messages").append(message);
  scrollChat();
  return message;
}

function scrollChat() {
  const conversation = get("conversation");
  conversation.scrollTop = conversation.scrollHeight;
}

function setBusy(value) {
  busy = value;
  for (const control of document.querySelectorAll(".suite, .suggestions button, .delete-kept, .client-create-actions button, .report-create-project, #send, #auth-button, #signout-button, #last-button, #rerun-button")) {
    control.disabled = busy;
  }
  for (const control of get("account-dialog").querySelectorAll("input, button")) control.disabled = busy;
  updateSignOutControls();
  get("activity").textContent = busy ? "Request in progress" : "";
  if (!busy) updateRecoveryControls();
}

function closeClientForm() {
  activeClientForm?.remove();
  activeClientForm = null;
}

function showClientForm(message, token, values = {}, editing = false) {
  closeClientForm();
  const form = get("client-create-template").content.firstElementChild.cloneNode(true);
  activeClientForm = form;
  if (editing) {
    form.setAttribute("aria-label", "Edit a Grants client");
    form.querySelector(".client-create-heading h3").textContent = "Edit a client";
    form.querySelector(".client-create-heading span").hidden = true;
    form.querySelector('button[type="submit"]').textContent = "Save changes";
  }
  for (const [name, value] of Object.entries(values)) {
    const input = form.elements.namedItem(name);
    if (input) input.value = value;
  }
  form.querySelector(".cancel-client-create").addEventListener("click", () => {
    if (editing) {
      submit("/api/chat", { message: "Cancel", client_action: token }, "Cancel", "Canceling the edit…");
    } else closeClientForm();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || activeClientForm !== form) return;
    const fields = Object.fromEntries(new FormData(form));
    const result = await submit(editing ? "/api/client-edit" : "/api/client-create",
      { ...fields, form_id: token }, editing ? "Save client changes" : "Submit client details",
      "Saving the client in Grants…");
    if (result?.client_created && activeClientForm === form) closeClientForm();
  });
  message.append(form);
  return form;
}

function shiftDate(value, days) {
  const date = new Date(value + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function showProjectForm(message, project, editing = false) {
  closeClientForm();
  const form = get("project-create-template").content.firstElementChild.cloneNode(true);
  activeClientForm = form;
  form.querySelector(".project-client").textContent = project.client;
  const values = project.values || {};
  if (editing) {
    form.setAttribute("aria-label", "Edit a Grants project");
    form.querySelector(".client-create-heading h3").textContent = "Edit project details";
    form.querySelector('button[type="submit"]').textContent = "Save changes";
    for (const [name, value] of Object.entries(values)) {
      const input = form.elements.namedItem(name);
      if (input) input.value = value;
    }
  }
  const start = form.elements.namedItem("start");
  const end = form.elements.namedItem("end");
  const award = form.elements.namedItem("award_received");
  const clearance = form.elements.namedItem("clearance");
  if (editing && values.clearance) {
    clearance.required = true;
    clearance.closest("label").querySelector(".client-optional").textContent = "Choose a replacement date to change it.";
  }
  const earliest = project.first_year + "-01-01";
  const latest = project.last_year + "-12-31";
  start.min = clearance.min = earliest;
  end.max = clearance.max = latest;
  start.max = shiftDate(latest, -1);
  function updateDates(clearInvalid = true) {
    end.disabled = !start.value || !start.validity.valid;
    end.min = end.disabled ? earliest : shiftDate(start.value, 1);
    if (clearInvalid && (end.disabled || (end.value && end.value < end.min))) end.value = "";
    award.disabled = end.disabled || !end.value || !end.validity.valid;
    award.min = start.value;
    award.max = end.value;
    if (clearInvalid && (award.disabled || (award.value && (award.value < award.min || award.value > award.max)))) award.value = "";
  }
  start.addEventListener("change", () => updateDates());
  end.addEventListener("change", () => updateDates());
  updateDates(false);
  const status = form.elements.namedItem("status");
  for (const choice of project.statuses) {
    const option = element("option", choice.label);
    option.value = choice.value;
    status.append(option);
  }
  status.value = editing ? values.status : project.default_status;
  form.querySelector(".cancel-project-create").addEventListener("click", () =>
    submit("/api/chat", { message: "Cancel", client_action: project.token }, "Cancel", "Canceling the project request…"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (busy || activeClientForm !== form) return;
    updateDates();
    if (!form.reportValidity() || end.disabled || award.disabled) return;
    const fields = Object.fromEntries(new FormData(form));
    submit(editing ? "/api/project-edit" : "/api/project-create", { ...fields, form_id: project.token },
      editing ? "Save project changes" : "Submit project details", "Saving the project in Grants…");
  });
  message.append(form);
  return form.elements.namedItem("name");
}

let recoveryTimer = null;
let recoveryNode = null;
let recoveryPhase = null;
let recoveryPollGeneration = 0;
let recoveryPollController = null;

function stopRecoveryPolling() {
  recoveryPollGeneration += 1;
  clearTimeout(recoveryTimer);
  recoveryPollController?.abort();
  recoveryPollController = null;
}

function isOtpRequestPhase(phase) {
  return ["email", "ready", "cooldown"].includes(phase);
}

function canRequestOtp(state) {
  return isOtpRequestPhase(state.phase) && (state.phase === "cooldown" ? state.can_request === true : state.can_request !== false);
}

function updateRecoveryControls() {
  if (!recoveryNode) return;
  const blocked = busy || recoveryNode.dataset.busy === "true";
  const verify = recoveryNode.querySelector("[data-verify-otp]");
  if (verify) {
    const code = recoveryNode.elements.namedItem("otp");
    verify.disabled = blocked || recoveryNode.dataset.otpSent !== "true" || !/^[0-9]{6}$/.test(code?.value || "");
  }
  const requestButton = recoveryNode.querySelector("[data-request-otp]");
  if (requestButton) requestButton.disabled = blocked || recoveryNode.dataset.canRequest !== "true";
  const reset = recoveryNode.querySelector("[data-reset-password]");
  if (reset) reset.disabled = blocked;
}

async function recoveryCommand(payload, message) {
  stopRecoveryPolling();
  const form = recoveryNode;
  const result = await request("/api/recovery", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  if (result.state) renderState(result.state);
  if (form === recoveryNode && form?.dataset.phase === result.recovery.phase) form.dataset.busy = "false";
  showRecovery(message, result.recovery, true);
  return result;
}

function scheduleRecoveryPoll(message, phase) {
  stopRecoveryPolling();
  const generation = recoveryPollGeneration;
  if (["opening", "working", "cooldown", "ready", "otp", "password"].includes(phase)) {
    recoveryTimer = setTimeout(async function poll() {
      const controller = new AbortController();
      recoveryPollController = controller;
      try {
        const result = await request("/api/recovery", { signal: controller.signal });
        if (generation !== recoveryPollGeneration) return;
        recoveryPollController = null;
        showRecovery(message, result.recovery);
      } catch (error) {
        if (generation !== recoveryPollGeneration || error.name === "AbortError") return;
        message.querySelector(".message-text").textContent = error.message;
      }
    }, 1500);
  }
}

function showRecovery(message, state, fromCommand = false) {
  const notice = message.querySelector(".message-text");
  notice.textContent = state.message;
  if (state.phase === "done") {
    notice.classList.add("password-success");
    notice.setAttribute("role", "status");
    notice.setAttribute("aria-live", "polite");
    notice.setAttribute("aria-atomic", "true");
    recoveryNode?.reset();
    recoveryNode?.remove();
    recoveryNode = null;
    recoveryPhase = state.phase;
    stopRecoveryPolling();
    return;
  }
  if (recoveryNode?.dataset.phase === "password" && state.phase === "working"
      && recoveryNode.closest(".message") === message) {
    recoveryNode.dataset.busy = "true";
    recoveryNode.querySelectorAll("button").forEach(button => { button.disabled = true; });
    recoveryPhase = state.phase;
    scheduleRecoveryPoll(message, state.phase);
    return;
  }
  if (recoveryNode && recoveryNode.closest(".message") === message
      && (recoveryNode.dataset.phase === state.phase
          || (isOtpRequestPhase(recoveryNode.dataset.phase) && isOtpRequestPhase(state.phase)))) {
    recoveryNode.dataset.phase = state.phase;
    recoveryNode.dataset.otpSent = String(Boolean(state.otp_sent));
    recoveryNode.dataset.canRequest = String(canRequestOtp(state));
    if ((state.phase === "password" && (fromCommand || recoveryPhase === "working"))
        || (isOtpRequestPhase(state.phase) && fromCommand)) {
      recoveryNode.dataset.busy = "false";
      recoveryNode.querySelectorAll("button").forEach(button => { button.disabled = false; });
    }
    const resend = recoveryNode.querySelector("[data-request-otp]");
    if (resend) {
      resend.disabled = !canRequestOtp(state);
      resend.textContent = "Request OTP";
      const notice = recoveryNode.querySelector("[data-otp-wait]");
      if (notice) notice.hidden = canRequestOtp(state);
    }
    recoveryPhase = state.phase;
    updateRecoveryControls();
    scheduleRecoveryPoll(message, state.phase);
    return;
  }
  if (recoveryNode?.dataset.phase === "password") recoveryNode.reset();
  recoveryNode?.remove();
  recoveryNode = element("form", undefined, "client-create-form");
  recoveryNode.dataset.phase = state.phase;
  recoveryNode.dataset.otpSent = String(Boolean(state.otp_sent));
  recoveryNode.dataset.canRequest = String(canRequestOtp(state));
  recoveryNode.setAttribute("aria-label", state.operation === "change" ? "Password change" : "Password recovery");
  message.append(recoveryNode);
  recoveryPhase = state.phase;
  function field(name, labelText, type, value = "") {
    const label = element("label", labelText);
    const input = element("input");
    input.name = name; input.type = type; input.required = true; input.value = value;
    label.append(input); recoveryNode.append(label);
    return input;
  }
  let primary;
  if (isOtpRequestPhase(state.phase)) {
    const email = field("email", "Agent account email", "email", state.email || "");
    email.readOnly = true;
    primary = "Request OTP";
  } else if (state.phase === "otp") {
    const code = field("otp", `Enter OTP sent to "${state.email}"`, "password");
    code.inputMode = "numeric"; code.maxLength = 6; code.pattern = "[0-9]{6}";
    code.autocomplete = "one-time-code";
    code.addEventListener("input", updateRecoveryControls);
    primary = "Verify OTP";
  } else if (state.phase === "password") {
    recoveryNode.noValidate = true;
    if (state.operation === "change") {
      const current = field("current_password", "Current password", "password");
      current.autocomplete = "current-password";
      current.maxLength = 1024;
    }
    const password = field("password", "New password", "password");
    password.autocomplete = "new-password";
    const confirm = field("confirm", "Confirm new password", "password");
    confirm.autocomplete = "new-password";
    primary = state.operation === "change" ? "Update password" : "Reset password";
  } else {
    recoveryNode.append(element("p", state.message));
  }
  const actions = element("div", undefined, "client-create-actions");
  if (primary) {
    const button = element("button", primary, "primary"); button.type = "submit";
    if (state.phase === "otp") button.dataset.verifyOtp = "true";
    if (state.phase === "password") button.dataset.resetPassword = "true";
    if (isOtpRequestPhase(state.phase)) {
      button.dataset.requestOtp = "true";
      const requestGroup = element("div", undefined, "otp-request");
      const notice = element("p", "Wait before requesting another OTP.", "otp-wait");
      notice.dataset.otpWait = "true";
      notice.hidden = canRequestOtp(state);
      requestGroup.append(button, notice);
      actions.append(requestGroup);
    } else actions.append(button);
  }
  if (!["done", "canceled", "error", "inactive"].includes(state.phase)) {
    const cancel = element("button", "Cancel", "quiet-button"); cancel.type = "button";
    cancel.addEventListener("click", () => recoveryCommand({ action: "cancel" }, message).catch(error => appendMessage("agent", error.message)));
    actions.append(cancel);
  }
  const form = recoveryNode;
  form.append(actions);
  updateRecoveryControls();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const phase = form.dataset.phase;
    if (phase === "otp" && form.querySelector("[data-verify-otp]").disabled) return;
    if (isOtpRequestPhase(phase) && form.querySelector("[data-request-otp]").disabled) return;
    if (form.dataset.busy === "true") return;
    if (phase !== "password" && !form.reportValidity()) return;
    const values = Object.fromEntries(new FormData(form));
    values.action = isOtpRequestPhase(phase) ? "start" : phase === "otp" ? "otp" : "reset";
    form.dataset.busy = "true";
    form.querySelectorAll("button").forEach(button => { button.disabled = true; });
    try {
      await recoveryCommand(values, message);
      if (!isOtpRequestPhase(phase) && phase !== "password") form.reset();
    } catch (error) {
      appendMessage("agent", error.message);
      form.dataset.busy = "false";
      form.querySelectorAll("button").forEach(button => { button.disabled = false; });
      updateRecoveryControls();
    }
  });
  scheduleRecoveryPoll(message, state.phase);
}

function closeClientChoice() {
  activeClientChoice?.remove();
  activeClientChoice = null;
}

function showClientChoice(message, token, options = ["Auto-generate values", "Enter my details"], field = "client_choice") {
  closeClientChoice();
  closeClientForm();
  const actions = element("div", undefined, "client-create-actions client-create-choices");
  actions.setAttribute("role", "group");
  actions.setAttribute("aria-label", field === "client_choice" ? "Choose how to fill client details" : "Client action options");
  for (const label of options) {
    const style = label === "Auto-generate values" || label === "Confirm deletion" ? "primary" : "quiet-button";
    const button = element("button", label, style);
    button.type = "button";
    button.addEventListener("click", () => submit("/api/chat", { message: label, [field]: token }, label,
      "Working in Grants…"));
    actions.append(button);
  }
  activeClientChoice = actions;
  message.append(actions);
}

function showClientAction(message, action) {
  showClientChoice(message, action.token, action.options, "client_action");
  const choices = action.projects || action.clients;
  if (!choices) return null;
  const fieldName = action.projects ? "project_name" : "client_name";
  const actions = activeClientChoice;
  const form = element("form", undefined, "client-action-form");
  const fields = element("fieldset");
  fields.append(element("legend", action.choice_label || (action.projects ? "Projects for the selected client" : "Clients in this Grants account")));
  let firstField;
  const list = element("div", undefined, "client-picker-list");
  for (const choice of choices) {
    const input = element("input");
    input.name = fieldName;
    input.type = action.multiple ? "checkbox" : "radio";
    input.value = choice.name;
    input.disabled = Boolean(choice.reason);
    if (!input.disabled) firstField ||= input;
    const label = element("label", undefined, "client-picker-option" + (choice.no_projects ? " project-empty" : ""));
    const description = element("span", choice.name);
    const note = choice.reason || choice.note;
    if (note) description.append(element("small", note));
    label.append(input, description);
    if (choice.can_create_project) {
      const row = element("div", undefined, "client-picker-row");
      const create = element("button", "Create project", "quiet-button report-create-project");
      create.type = "button";
      create.disabled = busy;
      create.setAttribute("aria-label", "Create project for " + choice.name);
      create.addEventListener("click", () => submit("/api/chat", {
        message: "Create project for this client", client_action: action.token, client_names: [choice.name],
      }, "Create project for " + choice.name, "Opening project creation…"));
      row.append(label, create);
      list.append(row);
    } else list.append(label);
  }
  fields.append(list);
  if (firstField) {
    const button = element("button", "Continue", "primary");
    button.type = "submit";
    actions.prepend(button);
  }
  form.append(fields, actions);
  activeClientChoice = form;
  message.append(form);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (busy) return;
    const names = new FormData(form).getAll(fieldName);
    if (!names.length) return firstField?.focus();
    submit("/api/chat", {
      message: action.projects ? "Choose project" : "Choose clients",
      client_action: action.token,
      [action.projects ? "project_names" : "client_names"]: names,
    }, "Selected " + names.join(", "), "Working in Grants…");
  });
  return firstField;
}

function followProgress(pending, operation) {
  let active=true, timer, inFlight=Promise.resolve();
  const seen=new Set();
  function consume(data) {
    for (const event of data.events || []) {
      if (seen.has(event.id)) continue;
      seen.add(event.id);
      if (event.kind === "milestone") {
        const milestone = appendMessage("agent", event.message);
        if (data.report_workflow_id) milestone.dataset.reportWorkflow = data.report_workflow_id;
        get("messages").append(pending);
      } else pending.querySelector(".message-text").textContent=event.message;
      scrollChat();
    }
  }
  async function read() {
    try { consume(await request("/api/progress?operation="+encodeURIComponent(operation))); }
    catch { /* The action result remains authoritative if progress is unavailable. */ }
  }
  function poll() {
    if (!active) return;
    inFlight=read().finally(()=>{ if (active) timer=setTimeout(poll,1000); });
  }
  timer=setTimeout(poll,250);
  return async function finish(completedWorkflow) {
    active=false; clearTimeout(timer);
    await inFlight;
    await read();
    if (completedWorkflow) {
      for (const message of get("messages").querySelectorAll(".message[data-report-workflow]")) {
        if (message.dataset.reportWorkflow === completedWorkflow) message.remove();
      }
    }
  };
}

async function submit(path, payload, display, waiting) {
  if (busy) return;
  const signoutChat = path === "/api/chat" && isSignOutRequest(payload.message);
  const agentSignoutChat = signoutChat && /(?:of|from) (?:the )?agent(?: please)?[?.!]*$/i.test(payload.message.trim());
  const agentSignout = (path === "/api/session" && payload.mode === "signout") || agentSignoutChat;
  const grantsSignout = signoutChat && !agentSignoutChat;
  if ((agentSignout && !latestState?.agent_logged_in) ||
      (grantsSignout && !(latestState?.agent_logged_in && latestState?.saved_auth))) {
    appendMessage("agent", noSignedInUser);
    return;
  }
  if (path !== "/api/session" && !latestState?.agent_logged_in) {
    appendMessage("agent", "Choose the configured account or your own account before running checks.");
    get("account-dialog").showModal();
    return;
  }
  setBusy(true);
  stateVersion += 1;
  appendMessage("user", display);
  const pending = appendMessage("agent", waiting, true);
  const operation=crypto.randomUUID();
  const finishProgress=followProgress(pending,operation);
  let progressFinished=false;
  let focusField;
  try {
    const seenRuns = new Set(latestState?.runs.map((run) => run.run_id) || []);
    const data = await request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Grants-Editors": "1", "X-Grants-Progress": operation },
      body: JSON.stringify(payload),
    });
    await finishProgress(data.report_workflow_completed ? data.report_workflow_id : null);
    progressFinished=true;
    if (!seenRuns.has(data.state.runs[0]?.run_id)) {
      activeRunId = data.state.runs[0]?.run_id || null;
      if (activeRunId) sessionStorage.setItem("grants-qa-active-result", activeRunId);
    }
    renderState(data.state);
    pending.querySelector(".message-text").textContent = data.reply;
    if (data.recovery) showRecovery(pending, data.recovery);
    if (data.client_choice_resolved || data.client_action_resolved) closeClientChoice();
    if (data.project_created || data.project_canceled || data.project_edit_closed || data.client_edit_closed || data.report_form_closed) closeClientForm();
    if (data.client_choice) showClientChoice(pending, data.client_choice);
    if (data.client_action) focusField = showClientAction(pending, data.client_action);
    if (data.client_form) focusField = showClientForm(pending, data.client_form, data.client_form_values).elements.namedItem("name");
    if (data.client_edit_form) {
      const { token, values } = data.client_edit_form;
      focusField = showClientForm(pending, token, values, true).elements.namedItem("name");
    }
    if (data.project_form) focusField = showProjectForm(pending, data.project_form);
    if (data.project_edit_form) focusField = showProjectForm(pending, data.project_edit_form, true);
    return data;
  } catch (error) {
    if (!progressFinished) {
      await finishProgress();
      progressFinished = true;
    }
    pending.querySelector(".message-text").textContent = error.message;
    if (error.state) renderState(error.state);
    if (path === "/api/session" && ["default", "personal"].includes(payload.mode)) {
      get("account-error").textContent = error.message;
      get("account-error").hidden = false;
    }
  } finally {
    if (!progressFinished) await finishProgress();
    pending.classList.remove("pending");
    setBusy(false);
    if (focusField) {
      const conversation = get("conversation");
      conversation.scrollBy(0, pending.getBoundingClientRect().top - conversation.getBoundingClientRect().top);
      focusField.focus({ preventScroll: true });
    } else {
      scrollChat();
      if (!get("account-dialog").open) get("message").focus({ preventScroll: true });
    }
  }
}

function send(message, display = message) {
  if (!message.trim()) return;
  const waiting = message.startsWith("/run ") || message === "/auth"
    ? "Checking in Grants…" : "Working on your request…";
  return submit("/api/chat", { message }, display, waiting);
}

async function selectAccount(payload, label) {
  if (busy) return;
  const signingIn = ["default", "personal"].includes(payload.mode);
  get("account-error").hidden = true;
  get("account-progress").hidden = !signingIn;
  try {
    const result = await submit("/api/session", payload, label,
      signingIn ? "Verifying your credentials in Grants…" : "Signing out of the agent…");
    if (result) {
      closeClientForm();
      closeClientChoice();
      stopRecoveryPolling();
      recoveryNode = null;
      recoveryPhase = null;
      get("messages").replaceChildren();
      appendMessage("agent", result.reply);
      get("proof-dialog").close();
      get("proof-preview").removeAttribute("src");
      get("message").value = "";
      get("account-dialog").close();
      get("personal-form").reset();
      get("message").focus({ preventScroll: true });
    } else if (signingIn && get("account-dialog").open) {
      get(payload.mode === "personal" ? "personal-password" : "use-default").focus();
    }
    return result;
  } finally {
    get("personal-password").value = "";
    get("account-progress").hidden = true;
  }
}

async function refresh() {
  const version = stateVersion;
  try {
    const state = await request("/api/state");
    if (!busy && version === stateVersion) renderState(state);
  } catch {
    get("provider").textContent = "Local agent unavailable";
    appendMessage("agent", "The browser could not reach the local agent. Check its server terminal and refresh.");
  }
}

get("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = get("message");
  const text = input.value.trim();
  if (!text || busy) return;
  input.value = "";
  send(text);
});
get("message").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    get("composer").requestSubmit();
  }
});
for (const suggestion of document.querySelectorAll(".suggestions button")) {
  suggestion.addEventListener("click", () => {
    get("message").value = suggestion.dataset.prompt;
    get("message").focus();
  });
}
get("suite-search").addEventListener("input", renderSuites);
get("auth-button").addEventListener("click", () => {
  get("account-error").hidden = true;
  get("account-dialog").showModal();
});
get("close-account").addEventListener("click", () => get("account-dialog").close());
get("close-proof").addEventListener("click", () => get("proof-dialog").close());
get("proof-dialog").addEventListener("close", () => get("proof-preview").removeAttribute("src"));
get("account-dialog").addEventListener("close", () => get("personal-form").reset());
get("account-dialog").addEventListener("cancel", (event) => { if (busy) event.preventDefault(); });
get("use-default").addEventListener("click", () => selectAccount({ mode: "default" }, "Use the configured QA account"));
get("signout-button").addEventListener("click", () => selectAccount({ mode: "signout" }, "Sign out of the agent"));
get("personal-form").addEventListener("submit", (event) => {
  event.preventDefault();
  selectAccount({ mode: "personal", url: get("personal-url").value,
    email: get("personal-email").value, password: get("personal-password").value },
    "Sign in to the agent and Grants with my account");
});
get("last-button").addEventListener("click", () => {
  const newest = latestState?.runs[0];
  send(newest ? "/result " + newest.run_id : "/last", "Show the last result");
});
get("rerun-button").addEventListener("click", () => send("/rerun", "Rerun the failed checks"));
get("refresh-runs").addEventListener("click", refresh);
refresh();
