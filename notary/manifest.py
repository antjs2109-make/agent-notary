"""Manifest and network-definition validation for MVP Profile 0.3.

The published artifacts of a conforming agent site are a manifest
(``agent-manifest.json``), a resolved network definition per network, and a
``links.json`` peer-link map. The notary has to judge all three, so this module
keeps the judging rules in one place: no network access, no model calls, pure
functions over parsed JSON.

Where the profile says MUST, a violation is an error. Where it says SHOULD or
MAY, the validator records a warning so a receipt can show what was checked
without failing a publisher for an optional field.
"""

from __future__ import annotations

import json
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

__all__ = [
    "origin_of",
    "normalize_base",
    "parse_peer_url",
    "join_url",
    "validate_manifest",
    "validate_network",
    "validate_links",
    "front_agent",
    "tool_map",
    "callable_tools",
    "resolve_references",
    "collect_calls",
    "find_cycle",
    "invocation_entry",
    "filter_private_context",
    "flatten_paths",
]

_EXTERNAL_SCHEMES = ("http://", "https://")


def origin_of(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"not an absolute URL: {url!r}")
    return f"{parsed.scheme}://{parsed.netloc}"


def normalize_base(url: str) -> str:
    """Return the site base with a normalised scheme/host and no trailing slash."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"a site base must be http or https: {url!r}")
    if not parsed.netloc:
        raise ValueError(f"a site base needs a host: {url!r}")
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc.lower()}{path}"


def parse_peer_url(url: str) -> tuple[str, str]:
    """Split a peer-network URL into ``(site_base, network_name)`` (spec 3.2)."""
    parsed = urlparse(url.strip())
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        raise ValueError("a peer-network URL must end with the network name")
    network = parts[-1]
    base = f"{parsed.scheme}://{parsed.netloc.lower()}"
    if len(parts) > 1:
        base += "/" + "/".join(parts[:-1])
    return normalize_base(base), network


def join_url(base: str, path: str) -> str:
    if path.startswith(_EXTERNAL_SCHEMES):
        return path
    return urljoin(base.rstrip("/") + "/", path.lstrip("/"))


def _is_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_manifest(doc: Any) -> list[str]:
    """Errors that make a manifest unusable for a caller."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["manifest: the document must be a JSON object"]

    if not _is_str(doc.get("name")):
        errors.append("manifest.name: a non-empty string is required")

    networks = doc.get("networks")
    if not isinstance(networks, list) or not networks:
        errors.append("manifest.networks: a non-empty array is required")
        return errors

    seen: set[str] = set()
    for index, network in enumerate(networks):
        where = f"manifest.networks[{index}]"
        if not isinstance(network, dict):
            errors.append(f"{where}: must be an object")
            continue
        name = network.get("name")
        if not _is_str(name):
            errors.append(f"{where}.name: a non-empty string is required")
        elif name in seen:
            errors.append(f"{where}.name: duplicate network name {name!r}")
        else:
            seen.add(name)
        if not _is_str(network.get("front_man")):
            errors.append(f"{where}.front_man: the front agent name is required")
        if not _is_str(network.get("hocon")):
            errors.append(f"{where}.hocon: the resolved network location is required")

    llm = doc.get("llm")
    if llm is not None:
        if not isinstance(llm, dict):
            errors.append("manifest.llm: must be an object when present")
        else:
            router = llm.get("router")
            if router is not None and not (_is_str(router) and router.startswith(_EXTERNAL_SCHEMES)):
                errors.append("manifest.llm.router: must be an absolute http(s) URL")

    policy = doc.get("peer_policy")
    if policy is not None:
        if not isinstance(policy, dict):
            errors.append("manifest.peer_policy: must be an object when present")
        else:
            allow = policy.get("allow")
            if allow is not None and not (
                isinstance(allow, list) and all(_is_str(item) for item in allow)
            ):
                errors.append("manifest.peer_policy.allow: must be an array of origins")

    spec = doc.get("spec")
    if spec is not None and not _is_str(spec):
        errors.append("manifest.spec: must be a string when present")

    return errors


def validate_network(doc: Any) -> list[str]:
    """Errors that make a network definition unusable (spec 2.1)."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["network: the definition must be a JSON object"]

    tools = doc.get("tools")
    if not isinstance(tools, list) or not tools:
        return ["network.tools: a non-empty array is required"]

    names: list[str] = []
    for index, tool in enumerate(tools):
        where = f"network.tools[{index}]"
        if not isinstance(tool, dict):
            errors.append(f"{where}: must be an object")
            continue
        name = tool.get("name")
        if not _is_str(name):
            errors.append(f"{where}.name: a non-empty string is required")
            continue
        names.append(name)
        function = tool.get("function")
        if function is not None and not isinstance(function, dict):
            errors.append(f"{where}.function: must be an object")
        elif isinstance(function, dict) and not _is_str(function.get("description")):
            errors.append(f"{where}.function.description: a non-empty string is required")
        children = tool.get("tools")
        if children is not None and not isinstance(children, list):
            errors.append(f"{where}.tools: must be an array")
        elif isinstance(children, list):
            for child_index, child in enumerate(children):
                if isinstance(child, str):
                    continue
                if isinstance(child, dict):
                    if not _is_str(child.get("url")):
                        errors.append(f"{where}.tools[{child_index}].url: a string is required")
                    exposed = child.get("tools")
                    if exposed is not None and not (
                        isinstance(exposed, list) and all(_is_str(x) for x in exposed)
                    ):
                        errors.append(
                            f"{where}.tools[{child_index}].tools: must be an array of tool names"
                        )
                    continue
                errors.append(f"{where}.tools[{child_index}]: a reference must be a string or an object")

    duplicates = {name for name in names if names.count(name) > 1}
    for name in sorted(duplicates):
        errors.append(f"network.tools: duplicate agent name {name!r}")

    metadata = doc.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        errors.append("network.metadata: must be an object when present")

    return errors


def validate_links(doc: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["links: the document must be a JSON object"]
    networks = doc.get("networks")
    if networks is not None:
        if not isinstance(networks, dict):
            errors.append("links.networks: must be an object")
        else:
            for network, bindings in networks.items():
                if not isinstance(bindings, dict):
                    errors.append(f"links.networks.{network}: must be an object")
                    continue
                for key, value in bindings.items():
                    if not (_is_str(value) and value.startswith(_EXTERNAL_SCHEMES)):
                        errors.append(f"links.networks.{network}.{key}: must be an absolute URL")
    return errors


def tool_map(doc: dict) -> dict[str, dict]:
    return {
        tool["name"]: tool
        for tool in doc.get("tools", [])
        if isinstance(tool, dict) and isinstance(tool.get("name"), str)
    }


def front_agent(doc: dict, front_man: str) -> dict | None:
    return tool_map(doc).get(front_man)


def callable_tools(doc: dict) -> list[dict]:
    """Tools that expose a callable function (an invocation schema may exist)."""
    return [tool for tool in tool_map(doc).values() if isinstance(tool.get("function"), dict)]


def resolve_references(
    doc: dict,
    links: dict | None = None,
    network_name: str | None = None,
) -> list[dict]:
    """Classify every outgoing reference of every agent.

    Each entry is ``{"from", "to", "kind"}`` where kind is one of ``local``
    (a name defined in the same network), ``external`` (an absolute URL),
    ``linked`` (a symbolic name bound by links.json), or ``unresolved``.
    """
    names = set(tool_map(doc))
    bindings = {}
    if isinstance(links, dict) and network_name:
        bindings = ((links.get("networks") or {}).get(network_name) or {})

    resolved: list[dict] = []
    for tool in tool_map(doc).values():
        for child in tool.get("tools", []) or []:
            if isinstance(child, dict):
                url = child.get("url")
                resolved.append(
                    {
                        "from": tool["name"],
                        "to": url,
                        "kind": "external" if isinstance(url, str) and url.startswith(_EXTERNAL_SCHEMES) else "unresolved",
                    }
                )
                continue
            if not isinstance(child, str):
                resolved.append({"from": tool["name"], "to": str(child), "kind": "unresolved"})
                continue
            if child in names:
                kind = "local"
            elif child.startswith(_EXTERNAL_SCHEMES):
                kind = "external"
            elif child in bindings:
                kind = "linked"
            else:
                kind = "unresolved"
            target = bindings.get(child, child) if kind == "linked" else child
            resolved.append({"from": tool["name"], "to": target, "kind": kind})
    return resolved


def unresolved_references(doc: dict, links: dict | None = None, network_name: str | None = None) -> list[str]:
    return [f"{item['from']} -> {item['to']}" for item in resolve_references(doc, links, network_name) if item["kind"] == "unresolved"]


def collect_calls(doc: dict) -> dict[str, list[str]]:
    """Adjacency list of local agent calls (external references excluded)."""
    names = set(tool_map(doc))
    graph: dict[str, list[str]] = {name: [] for name in names}
    for tool in tool_map(doc).values():
        for child in tool.get("tools", []) or []:
            if isinstance(child, str) and child in names:
                graph[tool["name"]].append(child)
    return graph


def find_cycle(graph: dict[str, list[str]], start: str | None = None) -> list[str] | None:
    """Return one cycle as a node list, or None. Deterministic order."""
    colour: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        colour[node] = 1
        stack.append(node)
        for child in graph.get(node, []):
            if colour.get(child) == 1:
                return stack[stack.index(child):] + [child]
            if colour.get(child, 0) == 0:
                found = visit(child)
                if found:
                    return found
        stack.pop()
        colour[node] = 2
        return None

    for node in sorted(graph):
        if start is not None and node != start:
            continue
        if colour.get(node, 0) == 0:
            found = visit(node)
            if found:
                return found
    return None


def invocation_entry(doc: dict) -> dict | None:
    """The peer's declared invocation endpoint, if it publishes one.

    The minimum profile does not require a network to expose an HTTP invocation
    endpoint: a caller runs the peer's graph locally. The notary's private-context
    probe needs one place to send a delegated request, so it follows the
    prototype convention ``metadata.invocation_url`` and skips the probe when the
    peer does not declare it.
    """
    metadata = doc.get("metadata") or {}
    url = metadata.get("invocation_url")
    if isinstance(url, str) and url.startswith(_EXTERNAL_SCHEMES):
        return {"url": url, "allow": metadata.get("sly_data_allow") or []}
    return None


def flatten_paths(value: Any, prefix: str = "") -> list[str]:
    """Dotted leaf paths of a nested object, for evidence and allow-rule checks."""
    if isinstance(value, dict):
        if not value:
            return [prefix] if prefix else []
        paths: list[str] = []
        for key in sorted(value):
            paths.extend(flatten_paths(value[key], f"{prefix}.{key}" if prefix else key))
        return paths
    if isinstance(value, list):
        return [prefix] if prefix else []
    return [prefix] if prefix else []


def _rule_allows(rule: str, path: str) -> bool:
    rule = rule.strip()
    if rule in ("*", "**"):
        return True
    if rule.endswith(".*"):
        return path == rule[:-2] or path.startswith(rule[:-1])
    if rule.endswith(".**"):
        return path == rule[:-3] or path.startswith(rule[:-2])
    return path == rule or path.startswith(rule + ".")


def filter_private_context(sly_data: Any, allow_rules: Iterable[str]) -> dict:
    """Return the private-context subset a peer is explicitly allowed to receive.

    Deny by default (spec 5): only fields named by an allow rule survive. The
    structure of surviving parents is preserved so a peer still receives
    ``{"session": {"locale": ...}}`` rather than a flattened key.
    """
    rules = [rule for rule in allow_rules if isinstance(rule, str)]
    if not isinstance(sly_data, dict):
        return {}
    if any(rule in ("*", "**") for rule in rules):
        return json.loads(json.dumps(sly_data))

    def keep(value: Any, prefix: str) -> Any:
        if isinstance(value, dict):
            out: dict[str, Any] = {}
            for key, child in value.items():
                path = f"{prefix}.{key}" if prefix else key
                kept = keep(child, path)
                if kept is not _NOTHING:
                    out[key] = kept
            return out if out else _NOTHING
        if isinstance(value, list):
            return json.loads(json.dumps(value)) if any(_rule_allows(rule, prefix) for rule in rules) else _NOTHING
        return json.loads(json.dumps(value)) if any(_rule_allows(rule, prefix) for rule in rules) else _NOTHING

    result = keep(sly_data, "")
    return {} if result is _NOTHING else result


class _Nothing:
    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<nothing>"


_NOTHING = _Nothing()
