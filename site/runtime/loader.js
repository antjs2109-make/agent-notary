/**
 * Minimal browser runtime for the notary site.
 *
 * It does three things the specification asks a runtime to do:
 *   1. parse and validate a published manifest and network definition,
 *   2. resolve the named network against the manifest (exact match, no guessing),
 *      including named peer-network references bound in links.json,
 *   3. enforce finite execution limits before anything runs.
 *
 * It deliberately contains no model client: the notary's agents are deterministic
 * checks, so there is nothing for a model to decide. The optional BYOK chat that
 * runs the front agent's instructions on a visitor-supplied model lives in
 * site/chat.js and calls the site actions this loader validates.
 */

const ORIGIN = new URL("../", import.meta.url);

export function validateManifest(doc) {
  const errors = [];
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return ["manifest: not a JSON object"];
  if (typeof doc.name !== "string" || !doc.name.trim()) errors.push("manifest.name: required");
  if (!Array.isArray(doc.networks) || doc.networks.length === 0) {
    errors.push("manifest.networks: a non-empty array is required");
    return errors;
  }
  const seen = new Set();
  doc.networks.forEach((network, index) => {
    if (!network || typeof network !== "object") {
      errors.push(`manifest.networks[${index}]: not an object`);
      return;
    }
    if (typeof network.name !== "string" || !network.name) errors.push(`networks[${index}].name: required`);
    else if (seen.has(network.name)) errors.push(`networks[${index}].name: duplicate ${network.name}`);
    else seen.add(network.name);
    if (typeof network.front_man !== "string" || !network.front_man) errors.push(`networks[${index}].front_man: required`);
    if (typeof network.hocon !== "string" || !network.hocon) errors.push(`networks[${index}].hocon: required`);
  });
  return errors;
}

export function validateNetwork(doc, bindings = {}) {
  const errors = [];
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return ["network: not a JSON object"];
  if (!Array.isArray(doc.tools) || doc.tools.length === 0) return ["network.tools: a non-empty array is required"];
  const names = new Set();
  doc.tools.forEach((tool, index) => {
    if (!tool || typeof tool !== "object") {
      errors.push(`tools[${index}]: not an object`);
      return;
    }
    if (typeof tool.name !== "string" || !tool.name) {
      errors.push(`tools[${index}].name: required`);
      return;
    }
    if (names.has(tool.name)) errors.push(`tools[${index}].name: duplicate ${tool.name}`);
    names.add(tool.name);
    if (tool.function && typeof tool.function.description !== "string") {
      errors.push(`tools[${index}].function.description: required when function is present`);
    }
    if (tool.tools && !Array.isArray(tool.tools)) errors.push(`tools[${index}].tools: must be an array`);
  });
  // Every string reference must be a local agent, an absolute URL, or a named link
  // bound in links.json (spec 3.3 peer-network link map).
  doc.tools.forEach((tool) => {
    (tool.tools || []).forEach((child) => {
      if (typeof child !== "string") return;
      if (names.has(child) || /^https?:\/\//.test(child) || Object.prototype.hasOwnProperty.call(bindings, child)) return;
      errors.push(`${tool.name} -> ${child}: unresolved reference`);
    });
  });
  return errors;
}

export async function loadLinks(options = {}) {
  const location = options.linksUrl ? new URL(options.linksUrl, ORIGIN) : new URL("links.json", ORIGIN);
  try {
    const response = await fetch(location, { cache: "no-store" });
    if (!response.ok) return {};
    const doc = await response.json();
    return (doc && doc.networks) || {};
  } catch {
    return {};
  }
}

export async function loadNetwork(manifest, networkName, options = {}) {
  const errors = validateManifest(manifest);
  if (errors.length) throw new Error(errors[0]);
  const entry = manifest.networks.find((network) => network.name === networkName);
  if (!entry) {
    throw new Error(`network_not_found: ${networkName} is not published by this site`);
  }
  const links = options.links || (await loadLinks(options));
  const bindings = (links && links[networkName]) || {};
  const location = options.url ? new URL(options.url, ORIGIN) : new URL(entry.hocon.replace(/^\//, ""), ORIGIN);
  const response = await fetch(location, { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${location}`);
  const definition = await response.json();
  const problems = validateNetwork(definition, bindings);
  if (problems.length) throw new Error(problems[0]);

  const agents = new Map(definition.tools.map((tool) => [tool.name, tool]));
  const frontAgent = entry.front_man;
  if (!agents.has(frontAgent)) throw new Error(`front_agent_missing: ${frontAgent}`);
  const depth = maxDepth(agents, frontAgent);
  if (depth > 3) throw new Error(`depth_exceeded: ${depth}`);

  return { manifest, entry, definition, agents, frontAgent, depth, links, bindings };
}

function maxDepth(agents, start, seen = new Set()) {
  if (seen.has(start)) return seen.size;
  const tool = agents.get(start);
  if (!tool) return seen.size;
  const children = (tool.tools || []).filter((child) => typeof child === "string" && agents.has(child));
  if (!children.length) return 1;
  return 1 + Math.max(...children.map((child) => maxDepth(agents, child, new Set([...seen, start]))));
}

export function enforceBudget(plan, limits) {
  const problems = [];
  const counts = { agent_calls: plan.length, remote_calls: plan.filter((step) => step.remote).length, depth: plan.reduce((max, step) => Math.max(max, step.depth || 1), 0) };
  for (const key of ["agent_calls", "remote_calls", "depth"]) {
    if (counts[key] > limits[key]) problems.push(`${key}: ${counts[key]} exceeds ${limits[key]}`);
  }
  return { ok: problems.length === 0, problems, counts };
}

if (typeof globalThis !== "undefined" && globalThis.window) {
  window.notaryRuntime = { validateManifest, validateNetwork, loadLinks, loadNetwork, enforceBudget };
}
