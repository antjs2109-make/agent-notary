import { loadNetwork } from "./runtime/loader.js";
import { initNotaryChat } from "./chat.js";

const $ = (id) => document.getElementById(id);
const STATUS_LABEL = { pass: "pass", fail: "fail", skip: "skip", running: "running", idle: "waiting" };
const VERDICT_LABEL = {
  pass: "Verified",
  pass_with_skips: "Verified with skips",
  fail: "Checks failed",
};
const HISTORY_KEY = "agent-notary.receipts.v1";

const state = { demo: null, scenario: null, running: false, consent: new Map() };

/* ------------------------------------------------------------------ utils */

function fmtMs(ms) {
  if (ms === null || ms === undefined) return "—";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms} ms`;
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) node.append(child);
  return node;
}

function canonicalize(value) {
  if (Array.isArray(value)) return `[${value.map(canonicalize).join(",")}]`;
  if (value && typeof value === "object") {
    const keys = Object.keys(value).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${canonicalize(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function b64urlToBytes(text) {
  const normalised = text.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalised + "=".repeat((4 - (normalised.length % 4)) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

function shortDigest(value) {
  return value ? `${value.slice(0, 10)}…${value.slice(-4)}` : "—";
}

/* --------------------------------------------------------------- scenario */

function renderScenarios(scenarios) {
  const list = $("scenario-list");
  list.replaceChildren();
  for (const scenario of scenarios) {
    const chip = el("button", {
      type: "button",
      class: "chip",
      "data-verdict": scenario.actual.verdict,
      "aria-pressed": "false",
      title: scenario.note,
    }, [el("span", { class: "dot", "aria-hidden": "true" }), el("span", { text: scenario.id })]);
    chip.addEventListener("click", () => selectScenario(scenario));
    list.append(chip);
  }
}

function selectScenario(scenario) {
  state.scenario = scenario;
  for (const chip of $("scenario-list").querySelectorAll(".chip")) {
    chip.setAttribute("aria-pressed", chip.textContent.trim() === scenario.id ? "true" : "false");
  }
  $("peer-url").value = scenario.subject.base;
  $("network-name").value = scenario.subject.network;
  $("demo-note").textContent = scenario.note;
}

/* ---------------------------------------------------------------- consent */

function askConsent({ origin, purpose, fields }) {
  if (state.consent.get(origin) === true) return Promise.resolve(true);
  const dialog = $("consent");
  $("consent-origin").textContent = origin;
  $("consent-purpose").textContent = purpose;
  $("consent-fields").textContent = fields.join("\n");
  return new Promise((resolve) => {
    dialog.returnValue = "";
    dialog.addEventListener("close", () => {
      const approved = dialog.returnValue === "approve";
      if (approved) state.consent.set(origin, true);
      resolve(approved);
    }, { once: true });
    dialog.showModal();
    $("consent-approve").focus();
  });
}

/* -------------------------------------------------------------------- run */

function resetRun(budget) {
  $("run").hidden = false;
  $("result").hidden = true;
  $("probe-list").replaceChildren();
  $("progress-bar").style.width = "0%";
  $("budget-remote").textContent = "0";
  $("budget-agents").textContent = "0";
  $("budget-elapsed").textContent = "0 ms";
  const limits = budget?.limits || { remote_calls: 6, agent_calls: 12, depth: 3 };
  $("budget-remote-limit").textContent = limits.remote_calls;
  $("budget-agents-limit").textContent = limits.agent_calls;
  $("budget-depth").textContent = limits.depth;
}

function probeRow(check) {
  const row = el("li", { class: "probe", "data-status": "idle" }, [
    el("span", { class: "probe-id", text: check.id }),
    el("div", {}, [
      el("div", { class: "probe-title", text: check.title }),
      el("div", { class: "probe-reason", text: "waiting" }),
      el("details", { hidden: "" }, [
        el("summary", { text: "Evidence" }),
        el("pre", { text: JSON.stringify(check.evidence, null, 2) }),
      ]),
    ]),
    el("div", {}, [
      el("span", { class: "status", text: "waiting" }),
      el("div", { class: "probe-time", text: "" }),
    ]),
  ]);
  return row;
}

function setRow(row, check, status) {
  row.dataset.status = status;
  row.querySelector(".status").textContent = STATUS_LABEL[status];
  row.querySelector(".probe-time").textContent = status === "running" ? "" : fmtMs(check.ms);
  const reason = row.querySelector(".probe-reason");
  if (status === "pass") reason.textContent = "passed";
  else if (status === "skip") reason.textContent = check.reason || "skipped";
  else if (status === "fail") reason.textContent = check.reason || "failed";
  else if (status === "running") reason.textContent = "running…";
  const details = row.querySelector("details");
  if (status !== "running") details.removeAttribute("hidden");
  if (status === "running") details.setAttribute("hidden", "");
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function stepDelay(check) {
  const scaled = (check.ms || 120) * 0.45 + 90;
  return Math.min(420, Math.max(90, scaled));
}

async function runScenario(scenario) {
  if (state.running) return;
  state.running = true;
  const submit = $("check-form").querySelector("button[type=submit]");
  submit.disabled = true;
  selectScenario(scenario);
  resetRun(scenario.budget);

  const rows = new Map();
  for (const check of scenario.checks) {
    const row = probeRow(check);
    rows.set(check.id, row);
    $("probe-list").append(row);
  }

  const approved = await askConsent({
    origin: scenario.subject.base,
    purpose: "read the published manifest and network definition, then send one delegated probe request",
    fields: [
      "GET /agent-manifest.json",
      "GET the network definition it declares",
      "POST allow-listed private fields (the canary is never in the allow list)",
    ],
  });

  if (!approved) {
    state.running = false;
    submit.disabled = false;
    $("progress-status").textContent = "Contact refused. No request was sent.";
    renderDenied(scenario);
    return;
  }

  let elapsed = 0;
  for (const [index, check] of scenario.checks.entries()) {
    const row = rows.get(check.id);
    setRow(row, check, "running");
    $("progress-status").textContent = `${check.id} running: ${check.title}`;
    await wait(stepDelay(check));
    setRow(row, check, check.status);
    elapsed += check.ms || 0;
    $("budget-elapsed").textContent = fmtMs(elapsed);
    $("budget-remote").textContent = Math.min(
      scenario.budget.remote_calls,
      Math.round((scenario.budget.remote_calls * (index + 1)) / scenario.checks.length),
    );
    $("budget-agents").textContent = Math.min(
      scenario.budget.agent_calls,
      Math.round((scenario.budget.agent_calls * (index + 1)) / scenario.checks.length),
    );
    $("progress-bar").style.width = `${((index + 1) / scenario.checks.length) * 100}%`;
  }
  $("budget-elapsed").textContent = fmtMs(scenario.budget.elapsed_ms);
  $("budget-remote").textContent = scenario.budget.remote_calls;
  $("budget-agents").textContent = scenario.budget.agent_calls;
  $("progress-status").textContent = `Run complete. Verdict: ${scenario.actual.verdict}.`;

  renderResult(scenario);
  state.running = false;
  submit.disabled = false;
}

/* ----------------------------------------------------------------- result */

function renderDenied(scenario) {
  $("result").hidden = false;
  const body = $("result-body");
  body.replaceChildren(
    el("div", { class: "verdict-card", "data-verdict": "fail" }, [
      el("div", {}, [
        el("div", { class: "verdict-label", text: "No request was sent" }),
        el("div", { class: "verdict-sub", text: `${scenario.subject.base} was not contacted. The notary fails closed: a check that could not run is never reported as a pass.` }),
      ]),
    ]),
    el("p", { class: "notice", text: "Approval is per origin for this session. Choose the peer again to try with consent." }),
  );
}

function renderResult(scenario) {
  $("result").hidden = false;
  const body = $("result-body");
  const receipt = scenario.receipt;
  const counts = scenario.summary;

  const card = el("div", { class: "verdict-card", "data-verdict": scenario.actual.verdict }, [
    el("div", {}, [
      el("div", { class: "verdict-label", text: VERDICT_LABEL[scenario.actual.verdict] || scenario.actual.verdict }),
      el("div", { class: "verdict-sub", text: `${scenario.subject.base} · network “${scenario.subject.network}” · issued ${receipt.issued_at} · expires ${receipt.expires_at}` }),
      el("div", { class: "verdict-counts" }, [
        el("span", { class: "count", text: `${counts.pass} pass` }),
        el("span", { class: "count", text: `${counts.fail} fail` }),
        el("span", { class: "count", text: `${counts.skip} skip` }),
      ]),
    ]),
    el("div", {}, [
      el("div", { class: "verdict-sub", text: "receipt digest" }),
      el("div", { class: "mono", text: shortDigest(receipt.sig.value) }),
    ]),
  ]);

  const verifyBlock = el("div", { class: "card-block" }, [
    el("h3", { text: "Verify offline" }),
    el("p", { class: "hint", text: "The signature is Ed25519 over the canonical JSON of the receipt. Verification uses only the published key and this page." }),
    el("button", { type: "button", id: "verify-btn", text: "Verify this receipt" }),
    el("p", { class: "verify-note", id: "verify-note", text: "" }),
  ]);

  const badgeBlock = el("div", { class: "card-block" }, [
    el("h3", { text: "Badge a directory can embed" }),
    el("div", { class: "badge-preview", id: "badge-preview" }),
    el("textarea", { class: "embed", id: "embed-code", readonly: "", "aria-label": "Badge embed code" }),
    el("div", { class: "button-row" }, [
      el("button", { type: "button", id: "copy-embed", text: "Copy embed code" }),
      el("button", { type: "button", id: "download-receipt", text: "Download receipt JSON" }),
      el("button", { type: "button", id: "save-receipt", text: "Keep this receipt" }),
    ]),
  ]);

  const jsonBlock = el("div", { class: "card-block" }, [
    el("h3", { text: "Receipt JSON" }),
    el("pre", { class: "receipt-json", text: JSON.stringify(receipt, null, 2) }),
  ]);

  const traceBlock = el("div", { class: "card-block" }, [
    el("h3", { text: "Agent trace" }),
    el("p", { class: "hint", text: "Every hand-off records an input and output digest. Peer-written instructions never reach the summarizer." }),
    el("ul", { class: "trace" }, scenario.trace.map((step) => el("li", {}, [
      el("span", { class: "who", text: step.agent }),
      el("span", { text: `${step.action} → ${step.target}` }),
    ]))),
    el("p", { class: "hint", text: scenario.summary_text }),
  ]);

  body.replaceChildren(
    card,
    el("div", { class: "grid-2", style: "margin-top:14px" }, [verifyBlock, badgeBlock]),
    el("div", { class: "grid-2", style: "margin-top:14px" }, [jsonBlock, traceBlock]),
    el("p", { class: "notice", text: receipt.limitation }),
  );

  $("badge-preview").innerHTML = scenario.badge_svg;
  $("embed-code").value = `<a href="receipts/${scenario.id}.json"><img src="badges/${scenario.id}.svg" alt="Agent Notary: ${scenario.actual.verdict} — ${counts.pass}/${counts.total} checks — expires ${receipt.expires_at.slice(0, 10)}" width="360" height="56"></a>`;

  $("verify-btn").addEventListener("click", () => verifyReceipt(receipt));
  $("copy-embed").addEventListener("click", () => copyText($("embed-code").value, "copy-embed", "Copied"));
  $("download-receipt").addEventListener("click", () => download(JSON.stringify(receipt, null, 2), `${scenario.id}.receipt.json`));
  $("save-receipt").addEventListener("click", () => saveReceipt(scenario));
}

async function verifyReceipt(receipt) {
  const note = $("verify-note");
  note.dataset.state = "";
  note.textContent = "Verifying…";
  try {
    const keys = await fetch(".well-known/notary-keys.json", { cache: "no-store" }).then((response) => response.json());
    const entry = keys.keys.find((key) => key.kid === receipt.sig.kid);
    if (!entry) throw new Error(`no published key for ${receipt.sig.kid}`);
    const unsigned = { ...receipt };
    delete unsigned.sig;
    const payload = new TextEncoder().encode(canonicalize(unsigned));
    const key = await crypto.subtle.importKey("raw", b64urlToBytes(entry.public_key), { name: "Ed25519" }, false, ["verify"]);
    const ok = await crypto.subtle.verify({ name: "Ed25519" }, key, b64urlToBytes(receipt.sig.value), payload);
    const expired = Date.parse(receipt.expires_at) <= Date.now();
    if (ok) {
      note.dataset.state = "ok";
      note.textContent = expired
        ? `Signature valid, but this receipt expired at ${receipt.expires_at}. Run the checks again.`
        : `Signature valid with key ${receipt.sig.kid}. The receipt has not been modified since it was signed.`;
    } else {
      note.dataset.state = "bad";
      note.textContent = "Signature invalid: the receipt was modified after signing.";
    }
  } catch (error) {
    note.dataset.state = "";
    note.textContent = `This browser cannot verify Ed25519 in WebCrypto (${error.message}). The receipt is standard Ed25519 and can be checked with: python3 -m notary.cli verify receipt.json`;
  }
}

function copyText(text, buttonId, label) {
  const button = $(buttonId);
  const original = button.textContent;
  navigator.clipboard?.writeText(text).then(
    () => { button.textContent = label; setTimeout(() => { button.textContent = original; }, 1200); },
    () => { button.textContent = "Copy failed"; },
  );
}

function download(text, name) {
  const blob = new Blob([text], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = el("a", { href: url, download: name });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

/* ---------------------------------------------------------------- history */

function readHistory() {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
  } catch {
    return [];
  }
}

function appendHistory(entry) {
  const entries = readHistory().filter((item) => item.scenario !== entry.scenario);
  entries.unshift(entry);
  localStorage.setItem(HISTORY_KEY, JSON.stringify(entries.slice(0, 20)));
  renderHistory();
}

function saveReceipt(scenario) {
  appendHistory({
    scenario: scenario.id,
    base: scenario.subject.base,
    network: scenario.subject.network,
    verdict: scenario.actual.verdict,
    digest: scenario.receipt.sig.value,
    issued_at: scenario.receipt.issued_at,
    expires_at: scenario.receipt.expires_at,
    receipt: scenario.receipt,
  });
  $("history").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderHistory() {
  const body = $("history-body");
  const entries = readHistory();
  if (!entries.length) {
    body.replaceChildren(el("p", { class: "empty", text: "No receipts yet. Run a check and choose “Keep this receipt”." }));
    return;
  }
  const list = el("ul", { class: "history-list" });
  for (const entry of entries) {
    const expired = Date.parse(entry.expires_at) <= Date.now();
    list.append(el("li", { class: "history-item" }, [
      el("div", {}, [
        el("div", { text: `${entry.base} · ${entry.verdict}${expired ? " · expired" : ""}` }),
        el("div", { class: "meta mono", text: `${entry.issued_at} · ${shortDigest(entry.digest)}` }),
      ]),
      el("button", { type: "button", class: "ghost", text: "Verify" }),
    ]));
    list.lastElementChild.querySelector("button").addEventListener("click", () => {
      $("result").hidden = false;
      $("result-body").replaceChildren(
        el("div", { class: "card-block" }, [
          el("h3", { text: "Stored receipt" }),
          el("p", { class: "hint", text: `${entry.base} · ${entry.issued_at} · ${entry.verdict}` }),
          el("button", { type: "button", id: "verify-btn", text: "Verify this receipt" }),
          el("p", { class: "verify-note", id: "verify-note", text: "" }),
        ]),
      );
      $("verify-btn").addEventListener("click", () => verifyReceipt(entry.receipt));
      verifyReceipt(entry.receipt);
      $("result").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  const clear = el("button", { type: "button", class: "ghost", text: "Clear history" });
  clear.addEventListener("click", () => {
    localStorage.removeItem(HISTORY_KEY);
    renderHistory();
  });
  body.replaceChildren(list, el("div", { class: "button-row" }, [clear]));
}

/* ------------------------------------------------------------------- boot */

async function boot() {
  $("check-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const base = $("peer-url").value.trim().replace(/\/$/, "");
    const network = $("network-name").value.trim();
    const match = state.demo?.scenarios.find(
      (scenario) => scenario.subject.base === base && scenario.subject.network === network,
    );
    if (match) {
      runScenario(match);
    } else {
      $("demo-note").textContent = `This offline prototype has no recording for ${base} (${network}). Pick a recorded peer above; the Python CLI runs the same probes against a live site.`;
    }
  });

  renderHistory();

  try {
    const demo = await fetch("demo/replay.json", { cache: "no-store" }).then((response) => response.json());
    state.demo = demo;
    renderScenarios(demo.scenarios);
    selectScenario(demo.scenarios[0]);
  } catch (error) {
    $("demo-note").textContent = `Could not load the recorded runs (${error.message}). Run: python3 -m notary.cli replay`;
  }

  let manifest = null;
  try {
    manifest = await fetch("agent-manifest.json", { cache: "no-store" }).then((response) => response.json());
    const loaded = await loadNetwork(manifest, "notary");
    const pill = $("runtime-pill");
    pill.dataset.state = "ok";
    pill.textContent = `runtime ok · ${manifest.networks.length} networks · front “${loaded.frontAgent}” · depth ${loaded.depth}`;
  } catch (error) {
    const pill = $("runtime-pill");
    pill.dataset.state = "error";
    pill.textContent = `runtime error: ${error.message}`;
  }

  if (manifest) {
    try {
      await initNotaryChat({ manifest, demo: state.demo, appendHistory });
    } catch (error) {
      $("chat-note").textContent = `The chat could not start (${error.message}).`;
    }
  }
}

boot();
