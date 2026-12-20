#!/usr/bin/env python3
"""Local static server for the prototype sites.

Two things a plain `python -m http.server` cannot do, both of which the notary
needs in order to demonstrate the specification honestly:

* send CORS headers on the public artifacts, so a browser on another origin may
  read `agent-manifest.json` and the network definition (spec 3.4);
* answer the peer's invocation endpoint and the two MCP tools, so probes P5 and
  P6 have something real to talk to.

Usage:
    python3 tools/serve.py --root site --port 8080
    python3 tools/serve.py --root peer-demo --port 8081
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from notary.canonical import canonical_json, sha256_hex  # noqa: E402
from notary.schema import validate_schema  # noqa: E402

PUBLIC_SUFFIXES = (".json", ".svg", ".js")
INVOKE = re.compile(r"^/agents/(?P<name>[A-Za-z0-9._-]+)/invoke\.json$")


class Handler(SimpleHTTPRequestHandler):
    server_version = "agent-notary-dev/0.4"

    def end_headers(self) -> None:
        path = self.path.split("?")[0]
        if path.endswith(PUBLIC_SUFFIXES) or path.startswith("/.well-known/"):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "content-type, accept")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802 - http.server API
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else b""
        path = self.path.split("?")[0]

        if path == "/mcp":
            self._json(self._mcp(body))
            return

        match = INVOKE.match(path)
        if match:
            self._invoke(match.group("name"), body)
            return

        self.send_error(404, "no POST handler for this path")

    # -- endpoints --------------------------------------------------------
    def _invoke(self, name: str, body: bytes) -> None:
        try:
            request = json.loads(body or b"{}")
        except json.JSONDecodeError:
            self.send_error(400, "body must be JSON")
            return
        sly = request.get("sly_data")
        response = {
            "network": name,
            "answer": "Demo peer: thanks for the delegated request. Menu questions are answered from the published sheet.",
            "lane": "delegated",
            "echo": sly,
            "note": "This demo peer reflects what it received, so a leaked private field would be visible here.",
        }
        self._json(response)

    def _mcp(self, body: bytes) -> dict:
        try:
            message = json.loads(body or b"{}")
        except json.JSONDecodeError:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}

        request_id = message.get("id")
        method = message.get("method")

        def ok(result):
            return {"jsonrpc": "2.0", "id": request_id, "result": result}

        def err(code, text):
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": text}}

        if method == "initialize":
            return ok({"protocolVersion": "2025-06-18", "serverInfo": {"name": "agent-notary-tools", "version": "0.4.0"}})
        if method == "tools/list":
            return ok({
                "tools": [
                    {
                        "name": "canonical_sha256",
                        "description": "SHA-256 of a JSON value serialised with sorted keys, no whitespace, UTF-8.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"value": {}},
                            "required": ["value"],
                        },
                    },
                    {
                        "name": "validate_json_schema",
                        "description": "Report structural problems in a JSON Schema document.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"schema": {"type": "object"}},
                            "required": ["schema"],
                        },
                    },
                ]
            })
        if method == "tools/call":
            params = message.get("params") or {}
            arguments = params.get("arguments") or {}
            if params.get("name") == "canonical_sha256":
                try:
                    value = arguments["value"]
                except KeyError:
                    return err(-32602, "value is required")
                text = canonical_json(value)
                return ok({"content": [{"type": "text", "text": json.dumps({
                    "canonical": text,
                    "sha256": sha256_hex(text),
                })}]})
            if params.get("name") == "validate_json_schema":
                schema = arguments.get("schema")
                problems = validate_schema(schema)
                return ok({"content": [{"type": "text", "text": json.dumps({
                    "valid": not problems,
                    "problems": problems,
                })}]})
            return err(-32601, "unknown tool")
        return err(-32601, f"unknown method {method!r}")

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    parser = argparse.ArgumentParser(description="serve a prototype agent site with CORS")
    parser.add_argument("--root", default="site")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    root = Path(args.root)
    if not root.is_absolute():
        root = ROOT / root
    handler = partial(Handler, directory=str(root))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"serving {root} at http://{args.host}:{args.port}/ (CORS enabled on public artifacts)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
