"use strict";

const statuses = { passed: "Passed", failed: "Failed", blocked: "Couldn’t complete", skipped: "Skipped" };
const areaOrder = ["Sign-in", "Profile", "Dashboard", "Clients", "Projects", "Reports"];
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
let activeRunId = sessionStorage.getItem("grants-qa-active-result");
let latestState = null;
let activeClientForm = null;
const chatScreenshotRunIds = new Set();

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
          "client.lookup.named": "Find client for deletion" }[suiteId] || suiteId);
}

async function request(url, settings) {
  const response = await fetch(url, settings);
  const data = await response.json();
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
  get("auth-button").textContent = state.personal_account ? "Switch Grants account" : "Use my Grants account";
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
  const existing = new Map(Array.from(get("suites").querySelectorAll("details"), (group) => [group.dataset.area, group.open]));
  const sections = [];
  const orderedGroups = [
    ...areaOrder.filter((area) => groups.has(area)).map((area) => [area, groups.get(area)]),
    ...Array.from(groups.entries()).filter(([area]) => !areaOrder.includes(area)),
  ];
  for (const [area, suites] of orderedGroups) {
    const orderedSuites = area === "Sign-in"
      ? [...suites].sort((left, right) =>
        (signInOrder.get(left.id) ?? signInOrder.size) - (signInOrder.get(right.id) ?? signInOrder.size))
      : suites;
    const matching = orderedSuites.filter((suite) =>
      [suite.title, suite.summary, suite.id, area, ...suite.aliases].join(" ").toLowerCase().includes(query));
    if (!matching.length) continue;
    const section = element("details", undefined, "suite-section");
    section.dataset.area = area;
    section.open = Boolean(query) || (existing.get(area) ?? false);
    const heading = element("summary");
    heading.append(element("span", area), element("small", matching.length));
    section.append(heading);
    for (const suite of matching) {
      const button = element("button", undefined, "suite");
      if (suite.scenario_type === "positive") button.classList.add("suite-positive");
      button.type = "button";
      button.disabled = busy;
      button.title = suite.manual || suite.summary;
      const icon = element("span", suite.manual ? "○" : "▤", "suite-icon");
      icon.setAttribute("aria-hidden", "true");
      const label = element("span");
      label.append(element("strong", suite.title));
      if (suite.scenario_type === "positive") label.append(element("small", "Positive path", "suite-badge"));
      if (suite.manual) label.append(element("small", "Needs setup"));
      button.append(icon, label);
      button.addEventListener("click", () => {
        if (suite.manual) {
          appendMessage("agent", suite.title + "\n" + suite.manual);
        } else if (suite.action === "client_form") {
          send("Create client", suite.title);
        } else if (suite.action === "client_delete_form") {
          send("Delete client", suite.title);
        } else {
          send("/run " + suite.id, suite.title);
        }
      });
      section.append(button);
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
    button.addEventListener("click", () => {
      if (window.confirm("Delete " + name + " from Grants?")) {
        send("/delete-kept " + name, "Delete " + name);
      }
    });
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
  if (run.client_name) detail.append(element("p", run.client_name, "sample-note"));
  if (run.sample_client) {
    const note = run.sample_state === "kept" ? " was kept after the check."
      : run.sample_state === "deleted" ? " was deleted from Grants." : " was removed after the check.";
    detail.append(element("p", run.sample_client + note, "sample-note"));
  }
  if (run.cleanup) detail.append(element("p", run.cleanup));
  if (run.screenshot && !chatScreenshotRunIds.has(run.run_id)) detail.append(screenshotButton(run));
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
  for (const control of document.querySelectorAll(".suite, .suggestions button, .delete-kept, .client-create-form button, #send, #auth-button, #last-button, #rerun-button")) {
    control.disabled = busy;
  }
  get("activity").textContent = busy ? "Request in progress" : "";
}

function closeClientForm() {
  activeClientForm?.remove();
  activeClientForm = null;
}

function showClientForm(message, template, onSubmit) {
  closeClientForm();
  const form = get(template).content.firstElementChild.cloneNode(true);
  activeClientForm = form;
  form.querySelector(".cancel-client-create").addEventListener("click", closeClientForm);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const response = await onSubmit(Object.fromEntries(new FormData(form)));
    if (response && activeClientForm === form) closeClientForm();
  });
  message.append(form);
  return form;
}

async function submit(path, payload, display, waiting) {
  if (busy) return;
  setBusy(true);
  appendMessage("user", display);
  const pending = appendMessage("agent", waiting, true);
  let openedForm = null;
  try {
    const seenRuns = new Set(latestState?.runs.map((run) => run.run_id) || []);
    const data = await request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    for (const run of data.state.runs) {
      if (run.screenshot &&
          (payload.message === "/result " + run.run_id || !seenRuns.has(run.run_id))) {
        chatScreenshotRunIds.add(run.run_id);
      }
    }
    if (!seenRuns.has(data.state.runs[0]?.run_id)) {
      activeRunId = data.state.runs[0]?.run_id || null;
      if (activeRunId) sessionStorage.setItem("grants-qa-active-result", activeRunId);
    }
    renderState(data.state);
    pending.querySelector(".message-text").textContent = data.reply;
    for (const run of data.state.runs) {
      if (payload.message === "/result " + run.run_id || !seenRuns.has(run.run_id)) {
        if (run.screenshot) pending.append(screenshotButton(run));
        if (run.steps?.length) pending.append(runSteps(run));
      }
    }
    if (data.client_form) {
      openedForm = showClientForm(pending, "client-create-template", (values) =>
        submit("/api/client-create", { ...values, form_id: data.client_form },
          "Submit client details", "Saving the client in Grants…"));
    } else if (data.client_delete_form) {
      openedForm = showClientForm(pending, "client-delete-template", (values) =>
        submit("/api/client-delete", { ...values, action: "lookup", form_id: data.client_delete_form },
          "Find the exact client", "Looking up the client in Grants…"));
      openedForm.elements.namedItem("name").value = data.suggested_name || "";
    } else if (data.confirm_delete) {
      openedForm = showClientForm(pending, "client-delete-confirm-template", () =>
        submit("/api/client-delete", { action: "confirm", form_id: data.confirm_delete },
          "Confirm deletion", "Deleting the confirmed client in Grants…"));
      openedForm.querySelector(".client-delete-name").textContent = data.client_name;
    }
    return data;
  } catch (error) {
    pending.querySelector(".message-text").textContent = error.message;
  } finally {
    pending.classList.remove("pending");
    setBusy(false);
    if (openedForm) {
      const conversation = get("conversation");
      conversation.scrollBy(0, openedForm.getBoundingClientRect().top - conversation.getBoundingClientRect().top);
      (openedForm.elements.namedItem("name") || openedForm.querySelector(".cancel-client-create"))
        .focus({ preventScroll: true });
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
  get("personal-email").focus();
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
