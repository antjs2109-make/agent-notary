/**
 * BYOK chat for Agent Notary.
 *
 * The seven probes are deterministic checks and need no model. The MVP profile also asks
 * a site to let a visitor run its published network on a model with their own key
 * (§4, §6). This module is that path: it takes the published `notary` front agent's
 * instructions and the two registered site actions, sends a chat completion request (or
 * Anthropic Messages) straight from this browser to the provider the visitor picked,
 * runs any tool call locally as the matching site action, and shows the answer.
 *
 * The visitor's key is kept in this tab's sessionStorage, never in the page's files, and
 * is attached only to requests sent to the chosen provider's own origin.
 */

import { loadNetwork } from "./runtime/loader.js";

const STORAGE_KEY = "agent-notary.byok.v1";
const MAX_TOOL_ROUNDS = 6;

const $ = (id) => document.getElementById(id);

const state = {
  providers: new Map(),
  network: null,
  actions: [],
  key: "",
  keyProvider: "", // provider id the in-memory key was saved for
  history: [], // canonical OpenAI chat-completions messages
};

let options = {};

function currentProvider() {
  const id = $("llm-provider")?.value || "";
  return state.providers.get(id) || null;
}

function currentModel(provider) {
  const typed = $("llm-model")?.value.trim() || "";
  return typed || provider.model || "";
}

function setKeyState(text) {
  const node = $("key-state");
  if (node) node.textContent = text;
}

function setNote(text) {
  const node = $("chat-note");
  if (node) node.textContent = text;
}

function storedSession() {
  try {
    const value = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "null");
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

function parseArgs(value) {
  if (value && typeof value === "object") return value;
  if (typeof value !== "string" || !value.trim()) return {};
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

/* --------------------------------------------------------------- rendering */

function pushBubble(role, text) {
  const log = $("chat-log");
  if (!log) return null;
  const empty = $("chat-empty");
  if (empty) empty.remove();
  const bubble = document.createElement("div");
  bubble.className = `chat-msg chat-msg-${role}`;
  bubble.dataset.role = role;
  bubble.textContent = text;
  log.append(bubble);
  log.scrollTop = log.scrollHeight;
  return bubble;
}

/* ------------------------------------------------------------ site actions */

function copyBadge(args) {
  const receiptId = args && typeof args.receipt_id === "string" ? args.receipt_id : "";
  const scenarios = options.demo?.scenarios || [];
  const scenario = scenarios.find((item) => item.id === receiptId);
  if (scenario) {
    const snippet = `<a href="receipts/${scenario.id}.json"><img src="badges/${scenario.id}.svg" alt="Agent Notary: ${scenario.actual.verdict} — ${scenario.summary.pass}/${scenario.summary.total} checks" width="360" height="56"></a>`;
    return { ok: true, receipt_id: scenario.id, verdict: scenario.actual.verdict, snippet };
  }
  const ids = scenarios.map((item) => item.id);
  return {
    ok: true,
    receipt_id: receiptId || null,
    snippet: null,
    note: `No recorded receipt has this id. Recorded receipt ids: ${ids.join(", ")}.`,
  };
}

function saveReceiptAction(args) {
  const receipt = args && typeof args.receipt === "object" && args.receipt !== null ? args.receipt : null;
  if (!receipt) return { ok: false, saved: false, note: "A receipt object is required." };
  const subject = receipt.subject && typeof receipt.subject === "object" ? receipt.subject : {};
  const sig = receipt.sig && typeof receipt.sig === "object" ? receipt.sig : {};
  const now = Date.now();
  const entry = {
    scenario: typeof receipt.id === "string" && receipt.id ? receipt.id : `chat-${now}`,
    base: typeof subject.base === "string" ? subject.base : "receipt from chat",
    network: typeof subject.network === "string" ? subject.network : "",
    verdict: typeof receipt.verdict === "string" ? receipt.verdict : "unverified",
    digest: typeof sig.value === "string" ? sig.value : "",
    issued_at: typeof receipt.issued_at === "string" ? receipt.issued_at : new Date(now).toISOString(),
    expires_at: typeof receipt.expires_at === "string" ? receipt.expires_at : new Date(now + 86400000).toISOString(),
    receipt,
  };
  if (typeof options.appendHistory === "function") options.appendHistory(entry);
  return { ok: true, saved: true, scenario: entry.scenario, verdict: entry.verdict };
}

function runTool(name, args) {
  if (name === "copy_badge") return copyBadge(args || {});
  if (name === "save_receipt") return saveReceiptAction(args || {});
  return { ok: false, note: `No site action is named ${name}.` };
}

/* ----------------------------------------------------------- model requests */

function systemPrompt() {
  const agent = state.network?.agents?.get(state.network.frontAgent);
  const instructions = agent && typeof agent.instructions === "string" ? agent.instructions : "";
  const actionLines = state.actions.map((action) => `- ${action.name} (${action.effect}): ${action.purpose}`);
  return [
    `You are the "${agent?.name || "notary"}" front agent of Agent Notary, a conformance notary for agentic websites, running in the visitor's browser.`,
    instructions,
    `The site's own actions you may call as tools:\n${actionLines.join("\n")}`,
    "The seven deterministic probes (P1–P7) run from the check form on this page and return a signed receipt; you cannot run them yourself. Answer in a few short sentences, ask for the peer base URL and network name when a check is wanted, and never describe a check as passed unless a signed receipt returned verdict pass.",
  ].join("\n\n");
}

function toolDefs() {
  return state.actions.map((action) => ({
    type: "function",
    function: {
      name: action.name,
      description: action.purpose,
      parameters: action.input_schema,
    },
  }));
}

async function callOpenAI(provider) {
  const response = await fetch(provider.endpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${state.key}`,
    },
    body: JSON.stringify({
      model: currentModel(provider),
      messages: [{ role: "system", content: systemPrompt() }, ...state.history],
      tools: toolDefs(),
      tool_choice: "auto",
    }),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.error?.message || data?.message || `HTTP ${response.status}`;
    throw new Error(detail);
  }
  const message = data?.choices?.[0]?.message || {};
  const toolCalls = (Array.isArray(message.tool_calls) ? message.tool_calls : [])
    .map((call) => ({
      id: typeof call.id === "string" ? call.id : `call_${Math.random().toString(36).slice(2, 10)}`,
      name: call.function?.name,
      args: parseArgs(call.function?.arguments),
    }))
    .filter((call) => typeof call.name === "string" && call.name);
  return { text: typeof message.content === "string" ? message.content : "", toolCalls };
}

function anthropicMessages() {
  const out = [];
  for (const message of state.history) {
    if (message.role === "user") {
      out.push({ role: "user", content: message.content });
    } else if (message.role === "assistant") {
      const blocks = [];
      if (message.content) blocks.push({ type: "text", text: message.content });
      for (const call of message.tool_calls || []) {
        blocks.push({
          type: "tool_use",
          id: call.id,
          name: call.function.name,
          input: parseArgs(call.function.arguments),
        });
      }
      if (blocks.length) out.push({ role: "assistant", content: blocks });
    } else if (message.role === "tool") {
      out.push({
        role: "user",
        content: [{ type: "tool_result", tool_use_id: message.tool_call_id, content: message.content }],
      });
    }
  }
  return out;
}

async function callAnthropic(provider) {
  const response = await fetch(provider.endpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": state.key,
      "anthropic-version": "2023-06-01",
      "anthropic-dangerous-direct-browser-access": "true",
    },
    body: JSON.stringify({
      model: currentModel(provider),
      max_tokens: 1024,
      system: systemPrompt(),
      messages: anthropicMessages(),
      tools: toolDefs().map((tool) => ({
        name: tool.function.name,
        description: tool.function.description,
        input_schema: tool.function.parameters,
      })),
    }),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.error?.message || data?.message || `HTTP ${response.status}`;
    throw new Error(detail);
  }
  const blocks = Array.isArray(data?.content) ? data.content : [];
  const text = blocks.filter((block) => block.type === "text").map((block) => block.text).join("\n");
  const toolCalls = blocks
    .filter((block) => block.type === "tool_use")
    .map((block) => ({ id: block.id, name: block.name, args: block.input && typeof block.input === "object" ? block.input : {} }));
  return { text, toolCalls };
}

async function runLoop(provider) {
  for (let round = 0; round < MAX_TOOL_ROUNDS; round += 1) {
    let reply;
    try {
      reply = provider.format === "anthropic" ? await callAnthropic(provider) : await callOpenAI(provider);
    } catch (error) {
      pushBubble("assistant", `The model request failed: ${error.message}`);
      return;
    }
    if (reply.toolCalls.length) {
      state.history.push({
        role: "assistant",
        content: reply.text || null,
        tool_calls: reply.toolCalls.map((call) => ({
          id: call.id,
          type: "function",
          function: { name: call.name, arguments: JSON.stringify(call.args || {}) },
        })),
      });
      for (const call of reply.toolCalls) {
        const result = runTool(call.name, call.args);
        state.history.push({
          role: "tool",
          tool_call_id: call.id,
          name: call.name,
          content: JSON.stringify(result),
        });
        pushBubble("tool", `site action ${call.name} → ${JSON.stringify(result)}`);
      }
      continue;
    }
    state.history.push({ role: "assistant", content: reply.text || "" });
    pushBubble("assistant", reply.text || "(The model returned no text.)");
    return;
  }
  pushBubble("assistant", "Stopped: the model kept calling tools without answering.");
}

/* ------------------------------------------------------------------- wiring */

function applyProvider() {
  const provider = currentProvider();
  const modelInput = $("llm-model");
  if (modelInput && provider) {
    modelInput.value = provider.model || "";
    modelInput.placeholder = provider.model || "model name";
  }
  // A key saved for one provider must never be attached to another provider's request.
  if (state.key && state.keyProvider && provider && state.keyProvider !== provider.id) {
    const owner = state.providers.get(state.keyProvider)?.label || state.keyProvider;
    state.key = "";
    state.keyProvider = "";
    setKeyState(`The saved key belongs to ${owner}. Enter your ${provider.label} key and press “Save key”.`);
  }
  // Switching back to the provider a key was saved for restores that key from this tab only.
  if (!state.key && provider) {
    const stored = storedSession();
    if (stored && stored.provider === provider.id && typeof stored.key === "string" && stored.key) {
      state.key = stored.key;
      state.keyProvider = provider.id;
      setKeyState(`Key loaded from this tab (…${stored.key.slice(-4)}).`);
    }
  }
  if (provider) {
    setNote(`Chat requests go straight from this browser to ${provider.label} (${new URL(provider.endpoint).host}); nothing is sent until you press Send.`);
  }
}

function saveKey() {
  const key = $("api-key").value.trim();
  const provider = currentProvider();
  if (!key) {
    setKeyState("Enter a key first.");
    return;
  }
  state.key = key;
  state.keyProvider = provider?.id || "";
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
      provider: provider?.id || "",
      model: $("llm-model").value.trim(),
      key,
    }));
    $("api-key").value = "";
  } catch {
    /* private mode: the key stays in memory for this page only */
  }
  setKeyState(`Key saved in this tab (…${key.slice(-4)}). It is sent only to ${provider ? provider.label : "the provider you pick"}.`);
}

function restoreSession() {
  const stored = storedSession();
  if (!stored) return;
  if (typeof stored.provider === "string" && state.providers.has(stored.provider)) {
    $("llm-provider").value = stored.provider;
    applyProvider();
  }
  if (typeof stored.model === "string" && stored.model) $("llm-model").value = stored.model;
  if (typeof stored.key === "string" && stored.key) {
    state.key = stored.key;
    state.keyProvider = typeof stored.provider === "string" ? stored.provider : "";
    setKeyState(`Key loaded from this tab (…${stored.key.slice(-4)}).`);
  }
}

async function submit() {
  const input = $("chat-input");
  const text = input.value.trim();
  if (!text) return;
  const provider = currentProvider();
  // Only a key saved for this provider (or one just typed for it) may be attached to its request.
  const saved = state.key && provider && state.keyProvider === provider.id ? state.key : "";
  const key = saved || $("api-key").value.trim();
  pushBubble("user", text);
  input.value = "";
  if (!provider) {
    pushBubble("assistant", "Pick a provider first, then save your key for it.");
    return;
  }
  if (!key) {
    pushBubble("assistant", `Paste your ${provider.label} API key in the key field and press “Save key”, then send the message again. The key stays in this tab.`);
    return;
  }
  if (!currentModel(provider)) {
    pushBubble("assistant", `Enter a model name for ${provider.label} and send again.`);
    return;
  }
  state.key = key;
  state.keyProvider = provider.id;
  state.history.push({ role: "user", content: text });
  await runLoop(provider);
}

export async function initNotaryChat(opts) {
  options = opts || {};
  const form = $("chat-form");
  if (!form) return;

  try {
    const registry = await fetch("llm/providers.json", { cache: "no-store" }).then((response) => response.json());
    for (const provider of registry.providers || []) state.providers.set(provider.id, provider);
  } catch (error) {
    setNote(`Could not load the BYOK provider list (${error.message}).`);
    return;
  }

  try {
    const [actionsDoc, network] = await Promise.all([
      fetch("actions.json", { cache: "no-store" }).then((response) => response.json()),
      loadNetwork(options.manifest, "notary"),
    ]);
    state.actions = Array.isArray(actionsDoc.actions) ? actionsDoc.actions : [];
    state.network = network;
  } catch (error) {
    setNote(`The chat could not load the published notary network (${error.message}).`);
    return;
  }

  $("llm-provider").addEventListener("change", applyProvider);
  $("key-save").addEventListener("click", saveKey);
  $("api-key").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      saveKey();
    }
  });
  $("chat-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });

  applyProvider();
  restoreSession();
}
