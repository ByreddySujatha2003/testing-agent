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
let busy = false;
let activeClientForm = null;
let activeClientChoice = null;
let activeRunId = sessionStorage.getItem("grants-qa-active-result");
let latestState = null;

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

async function request(url, settings) {
  const response = await fetch(url, settings);
  const contentType = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
  const data = contentType === "application/json" ? await response.json().catch(() => null) : null;
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new Error("Grants QA returned an unexpected response. Refresh the page and check Recent results.");
  }
  if (!response.ok) throw new Error(data.error || "The local agent couldn't complete the request.");
  return data;
}

function renderState(state) {
  const suitesChanged = JSON.stringify(latestState?.suites) !== JSON.stringify(state.suites);
  latestState = state;
  get("provider").textContent = state.model_configured
    ? state.provider + " · Configured"
    : state.provider + " · Setup needed";
  const account = state.account_email || (state.personal_account ? "Your account" : "Configured QA account");
  get("auth-status").textContent = !state.qa_configured ? "QA URL needed"
    : !state.saved_auth ? account + " · Sign-in required"
    : !state.client_configured ? account + " · Signed in · QA client needed" : account + " · Signed in";
  get("auth-status").title = state.account_email || account;
  document.querySelector(".auth-indicator").classList.toggle("saved", state.saved_auth);
  get("suite-count").hidden = false;
  get("suite-count").textContent = state.suites.length;
  if (suitesChanged) renderSuites();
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
          send("/run " + suite.id, suite.title);
        }
      });
    }
    sections.push(section);
  }
  if (!sections.length) sections.push(element("p", "No checks match your search.", "empty-runs"));
  get("suites").replaceChildren(...sections);
}

function screenshotButton(run) {
  const button = element("button", undefined, "proof-image");
  button.type = "button";
  const image = element("img");
  image.alt = "";
  image.src = run.screenshot;
  button.append(image, element("span", run.full_page_proof ? "View full-page screenshot" : "View screenshot"));
  button.addEventListener("click", () => {
    get("proof-heading").textContent = labelFor(run.suite_id) + " · Screenshot";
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
    get("proof-preview").alt = run.sample_client || labelFor(run.suite_id);
    get("proof-preview").src = run.screenshot;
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
    button.append(element("span", labelFor(run.suite_id)), element("span", statuses[run.outcome], "status " + run.outcome));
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
  heading.append(element("h3", labelFor(run.suite_id)), element("span", statuses[run.outcome], "status " + run.outcome));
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
      link.href = artifact.url;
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
  for (const control of document.querySelectorAll(".suite, .suggestions button, .delete-kept, .client-create-actions button, #send, #auth-button, #last-button, #rerun-button")) {
    control.disabled = busy;
  }
  get("activity").textContent = busy ? "Request in progress" : "";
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
  fields.append(element("legend", action.projects ? "Projects for the selected client" : "Clients in this Grants account"));
  let firstField;
  const list = element("div", undefined, "client-picker-list");
  for (const choice of choices) {
    const input = element("input");
    input.name = fieldName;
    input.type = action.multiple ? "checkbox" : "radio";
    input.value = choice.name;
    input.disabled = Boolean(choice.reason);
    if (!input.disabled) firstField ||= input;
    const label = element("label", undefined, "client-picker-option");
    const description = element("span", choice.name);
    const note = choice.reason || choice.note;
    if (note) description.append(element("small", note));
    label.append(input, description);
    list.append(label);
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

async function submit(path, payload, display, waiting) {
  if (busy) return;
  setBusy(true);
  appendMessage("user", display);
  const pending = appendMessage("agent", waiting, true);
  let focusField;
  try {
    const seenRuns = new Set(latestState?.runs.map((run) => run.run_id) || []);
    const data = await request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Grants-Editors": "1" },
      body: JSON.stringify(payload),
    });
    if (!seenRuns.has(data.state.runs[0]?.run_id)) {
      activeRunId = data.state.runs[0]?.run_id || null;
      if (activeRunId) sessionStorage.setItem("grants-qa-active-result", activeRunId);
    }
    renderState(data.state);
    pending.querySelector(".message-text").textContent = data.reply;
    if (data.client_choice_resolved || data.client_action_resolved) closeClientChoice();
    if (data.project_created || data.project_canceled || data.project_edit_closed || data.client_edit_closed) closeClientForm();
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
    pending.querySelector(".message-text").textContent = error.message;
  } finally {
    pending.classList.remove("pending");
    setBusy(false);
    if (focusField) {
      const conversation = get("conversation");
      conversation.scrollBy(0, pending.getBoundingClientRect().top - conversation.getBoundingClientRect().top);
      focusField.focus({ preventScroll: true });
    } else {
      scrollChat();
      get("message").focus({ preventScroll: true });
    }
  }
}

function send(message, display = message) {
  if (!message.trim()) return;
  const waiting = message.startsWith("/run ") || message === "/auth"
    ? "Checking in Grants…" : "Working on your request…";
  return submit("/api/chat", { message }, display, waiting);
}

function signIn(payload, label) {
  closeClientForm();
  closeClientChoice();
  get("account-dialog").close();
  get("personal-form").reset();
  return submit("/api/session", payload, label, "Signing in with Playwright…");
}

async function refresh() {
  try {
    renderState(await request("/api/state"));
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
get("client-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const client = get("test-client").value.trim();
  get("client-form").reset();
  get("account-dialog").close();
  submit("/api/session", { mode: "client", client }, client ? "Use my QA client" : "Use the configured QA client",
    "Saving the client choice…");
});
get("auth-button").addEventListener("click", () => {
  get("account-dialog").showModal();
});
get("close-account").addEventListener("click", () => get("account-dialog").close());
get("close-proof").addEventListener("click", () => get("proof-dialog").close());
get("proof-dialog").addEventListener("close", () => get("proof-preview").removeAttribute("src"));
get("account-dialog").addEventListener("close", () => get("personal-form").reset());
get("use-default").addEventListener("click", () => signIn({ mode: "default" }, "Use the configured QA account"));
get("personal-form").addEventListener("submit", (event) => {
  event.preventDefault();
  signIn({ mode: "personal", email: get("personal-email").value, password: get("personal-password").value },
    "Sign in with my Grants account");
});
get("last-button").addEventListener("click", () => {
  const newest = latestState?.runs[0];
  send(newest ? "/result " + newest.run_id : "/last", "Show the last result");
});
get("rerun-button").addEventListener("click", () => send("/rerun", "Rerun the failed checks"));
get("refresh-runs").addEventListener("click", refresh);
refresh();
