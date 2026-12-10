#!/usr/bin/env python3
"""Self-contained test for tools/check-outline-pointers.py (stdlib only).

Starts a mock Outline MCP endpoint that enforces the real handshake
(initialize -> Mcp-Session-Id -> tools/call) and serves a document tree, then
asserts the script's exit codes and output.

    python3 tools/tests/test_check_outline_pointers.py
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "check-outline-pointers.py"

# Collection name -> (id, root documents). Two roots in one collection exercises
# the array payload the gateway returns when a collection has sibling top-level docs.
COLLECTIONS = {
    "Homelab": (
        "col-homelab",
        [
            {
                "id": "d1",
                "title": "k8s-home-ops",
                "children": [
                    {"id": "d2", "title": "Agents", "children": []},
                    {
                        "id": "d3",
                        "title": "Apps",
                        "children": [
                            {"id": "d4", "title": "SwarmUI", "children": []},
                            {
                                "id": "d5",
                                "title": "llm",
                                "children": [{"id": "d6", "title": "litellm", "children": []}],
                            },
                        ],
                    },
                ],
            }
        ],
    ),
    "Development": (
        "col-dev",
        [
            {"id": "r1", "title": "Wikindie", "children": []},
            {"id": "r2", "title": "Tooling", "children": []},
        ],
    ),
    "Logs / Reports": ("col-logs", [{"id": "r3", "title": "AI spend review", "children": []}]),
}


class Handler(BaseHTTPRequestHandler):
    # Toggle to make tools/call return a 500, simulating a gateway-side blip.
    FAIL_TOOLS: bool = False
    # Toggle to make tools/call answer with a JSON-RPC error envelope.
    PROTOCOL_ERROR: bool = False
    # Collected per-run facts, reset by reset_counters().
    DOC_CALLS: list[str] = []
    AUTH_SEEN: bool = False

    @classmethod
    def reset_counters(cls) -> None:
        cls.DOC_CALLS = []
        cls.AUTH_SEEN = False

    def log_message(self, *args):  # silence
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"jsonrpc": "2.0", "error": {"code": -32700, "message": "parse"}}, 400)

        # The gateway injects the Outline key, so the client must send no auth.
        if self.headers.get("Authorization"):
            Handler.AUTH_SEEN = True
            return self._json(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "unexpected auth"}},
                401,
            )

        method = body.get("method")

        if method == "initialize":
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "result": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "mock-outline", "version": "0"},
                    },
                },
                200,
                {"Mcp-Session-Id": "sess-1"},
            )

        if method and method.startswith("notifications/"):
            self.send_response(202)
            self.end_headers()
            return

        if method == "tools/call":
            if Handler.FAIL_TOOLS:
                return self._json(
                    {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32603, "message": "boom"}},
                    500,
                )
            if self.headers.get("Mcp-Session-Id") != "sess-1":
                return self._json(
                    {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "missing session"}},
                    400,
                )
            if Handler.PROTOCOL_ERROR:
                # 200 + a JSON-RPC error envelope: the shape the gateway returns
                # for an unknown tool or unreadable request.
                return self._json(
                    {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32602, "message": "bad request"}},
                    200,
                )
            # Mirror the real gateway: only the bare `outline_list_*` names exist.
            # Calling anything else is a JSON-RPC error, never "the doc is gone".
            name = (body.get("params") or {}).get("name")
            arguments = (body.get("params") or {}).get("arguments") or {}
            if name == "outline_list_collections":
                # One JSON payload per content item, as the gateway returns them.
                content = [
                    {"type": "text", "text": json.dumps({"id": cid, "name": cname, "urlId": cid})}
                    for cname, (cid, _) in COLLECTIONS.items()
                ]
                return self._result(body.get("id"), content)
            if name == "outline_list_collection_documents":
                cid = arguments.get("collectionId")
                Handler.DOC_CALLS.append(str(cid))
                roots = next((docs for key, docs in COLLECTIONS.values() if key == cid), None)
                if roots is None:
                    return self._json(
                        {
                            "jsonrpc": "2.0",
                            "id": body.get("id"),
                            "result": {
                                "content": [
                                    {"type": "text", "text": f"Collection doesn't exist with id: {cid}"}
                                ],
                                "isError": True,
                            },
                        }
                    )
                payload = roots[0] if len(roots) == 1 else roots
                return self._result(body.get("id"), [{"type": "text", "text": json.dumps(payload)}])
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "error": {"code": -32602, "message": f"Unknown tool: {name}"},
                },
                400,
            )

        return self._json(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32601, "message": "unknown method"}}, 404
        )

    def _result(self, request_id, content):
        return self._json({"jsonrpc": "2.0", "id": request_id, "result": {"content": content}})

    def _json(self, obj, code=200, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)


def run(root: pathlib.Path, url: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "OUTLINE_MCP_URL": url,
        "NO_COLOR": "1",
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def write(root: pathlib.Path, rel: str, text: str) -> pathlib.Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def main() -> int:
    failures: list[str] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        if condition:
            print(f"PASS {name}")
        else:
            print(f"FAIL {name}{(' — ' + detail) if detail else ''}")
            failures.append(name)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/mcp"

    try:
        # 1. Every pointer resolves -> exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/apps/llm/litellm/app/helmrelease.yaml",
                "---\n# docs: outline Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            Handler.reset_counters()
            result = run(root, url)
            check("live pointer exits 0", result.returncode == 0, result.stderr.strip())
            check("counts the pointer as checked", "1 pointer" in result.stdout, result.stdout.strip())
            check("sends no Authorization header", not Handler.AUTH_SEEN, "client sent Authorization")

        # 2. A dead pointer -> exit 1 naming file, line, path and the missing step.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/apps/llm/litellm/app/helmrelease.yaml",
                "---\n# docs: outline Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            write(
                root,
                "kubernetes/apps/llm/gone/app/helmrelease.yaml",
                "---\n\n# docs: outline Homelab/k8s-home-ops/Apps/llm/gone\nkind: HelmRelease\n",
            )
            result = run(root, url)
            out = result.stdout + result.stderr
            check("dead pointer exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("dead pointer names the path", "Homelab/k8s-home-ops/Apps/llm/gone" in out, out.strip())
            check("dead pointer names file and line", "gone/app/helmrelease.yaml:3" in out, out.strip())
            check("dead pointer names the missing segment", "'gone'" in out, out.strip())
            check(
                "live pointer not reported dead",
                "litellm" not in out.split("DEAD POINTER")[-1],
                out.strip(),
            )

        # 3. A collection that does not exist is a dead pointer, not an outage.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/x.yaml", "# docs: outline Nowhere/k8s-home-ops/Agents\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("missing collection exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("missing collection is not called an outage", "could not reach" not in out, out.strip())
            check("missing collection named", "no collection 'Nowhere'" in out, out.strip())

        # 4. No pointers at all -> exit 0 (nothing to check).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/apps/llm/x/app/helmrelease.yaml", "---\nkind: HelmRelease\n")
            result = run(root, url)
            check("no pointers exits 0", result.returncode == 0, result.stderr.strip())
            check("no pointers says so", "nothing to check" in result.stdout, result.stdout.strip())

        # 5. Legacy `docs: wikindie` lines are not pointers any more.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: wikindie Homelab/k8s-home-ops/Agents\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("legacy wikindie pointer ignored", result.returncode == 0 and "nothing to check" in out, out.strip())

        # 6. Bad URL -> exit 2 (unreachable is UNVERIFIED, not a dead verdict, and not a crash).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            result = run(root, "http://127.0.0.1:1/mcp")
            check("unreachable endpoint exits 2", result.returncode == 2, f"rc={result.returncode}")
            check("unreachable endpoint does not traceback", "Traceback" not in result.stderr, result.stderr.strip())
            check("unreachable endpoint does not claim death", "DEAD POINTER" not in result.stdout, result.stdout.strip())

        # 7. A URL that is not http(s) is a configuration error -> exit 2.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            result = run(root, "not-a-url")
            check("malformed URL exits 2", result.returncode == 2, f"rc={result.returncode}")
            check("malformed URL named", "OUTLINE_MCP_URL" in result.stderr, result.stderr.strip())

        # 8. A documented-format placeholder is not a pointer and must not be queried.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/AGENTS.md",
                "Keep a `# docs: outline Homelab/k8s-home-ops/<path>` pointer.\n",
            )
            result = run(root, url)
            out = result.stdout + result.stderr
            check("placeholder is ignored", result.returncode == 0, out.strip())
            check("placeholder is not reported dead", "DEAD POINTER" not in out, out.strip())
            check("placeholder mentioned in summary", "nothing to check" in out, out.strip())

        # 9. Trailing punctuation (a code span's backtick, a closing paren) is trimmed.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "docker/AGENTS.md", "See `docs: outline Homelab/k8s-home-ops/Agents`\n")
            write(root, "talos/AGENTS.md", "(docs: outline Homelab/k8s-home-ops/Apps/SwarmUI)\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("trailing punctuation trimmed", result.returncode == 0, out.strip())

        # 10. One collection is fetched once, however many pointers point into it.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for index in range(3):
                write(
                    root,
                    f"kubernetes/apps/llm/a{index}/helmrelease.yaml",
                    "# docs: outline Homelab/k8s-home-ops/Apps/llm/litellm\n",
                )
            Handler.reset_counters()
            result = run(root, url)
            check("many pointers exit 0", result.returncode == 0, (result.stdout + result.stderr).strip())
            check("collection tree fetched once", Handler.DOC_CALLS.count("col-homelab") == 1, str(Handler.DOC_CALLS))

        # 11. A collection with sibling roots (array payload) resolves both.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "dev/a.md", "# docs: outline Development/Tooling\n")
            write(root, "dev/b.md", "# docs: outline Development/Wikindie\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("sibling roots resolve", result.returncode == 0, out.strip())
            check("sibling roots counted", "2 pointer" in result.stdout, result.stdout.strip())

        # 12. A gateway-side 500 during tools/call must not be reported as dead documents.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/apps/llm/litellm/app/helmrelease.yaml",
                "---\n# docs: outline Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            Handler.FAIL_TOOLS = True
            try:
                result = run(root, url)
            finally:
                Handler.FAIL_TOOLS = False
            out = result.stdout + result.stderr
            check("gateway 500 exits 2", result.returncode == 2, f"rc={result.returncode}")
            check("gateway 500 does not traceback", "Traceback" not in result.stderr, result.stderr.strip())
            check("gateway 500 does not claim the pointer is dead", "DEAD POINTER" not in out, out.strip())
            check("gateway 500 reports unreachable", "unverified" in out or "could not reach" in out, out.strip())

        # 13. A JSON-RPC error envelope (what a wrong tool name produces) must not
        #     be read as "the document is missing" — that mislabelled every pointer dead.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            Handler.PROTOCOL_ERROR = True
            try:
                result = run(root, url)
            finally:
                Handler.PROTOCOL_ERROR = False
            out = result.stdout + result.stderr
            check("protocol error exits 2", result.returncode == 2, f"rc={result.returncode}")
            check("protocol error does not claim the pointer is dead", "DEAD POINTER" not in out, out.strip())
            check("protocol error reports unreachable", "unverified" in out or "could not reach" in out, out.strip())
            check("protocol error names the cause", "protocol error" in out, out.strip())
    finally:
        server.shutdown()

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
