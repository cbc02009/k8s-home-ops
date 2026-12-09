#!/usr/bin/env python3
"""Self-contained test for tools/check-wikindie-pointers.py (stdlib only).

Starts a mock wikindie MCP endpoint that enforces the real handshake
(initialize -> Mcp-Session-Id -> tools/call), then asserts the script's
exit codes and output.

    python3 tools/tests/test_check_wikindie_pointers.py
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

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "check-wikindie-pointers.py"

# Pages the mock wiki "has".
LIVE = {
    "Homelab/k8s-home-ops/Agents",
    "Homelab/k8s-home-ops/Apps/llm/litellm",
}
API_KEY = "wk_test"


class Handler(BaseHTTPRequestHandler):
    # Toggle to make tools/call return a 500, simulating a wiki-side blip.
    FAIL_TOOLS: bool = False
    # Toggle to make tools/call answer with a JSON-RPC error envelope.
    PROTOCOL_ERROR: bool = False

    def log_message(self, *args):  # silence
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"jsonrpc": "2.0", "error": {"code": -32700, "message": "parse"}}, 400)

        if self.headers.get("Authorization") != f"Bearer {API_KEY}":
            return self._json(
                {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "unauthorized"}},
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
                        "serverInfo": {"name": "mock-wikindie", "version": "0"},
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
            # Mirror the real server: only the bare tool name exists. The gateway's
            # `wikindie_get_page` prefix is not a server-side tool, and calling it
            # once reported every pointer DEAD.
            name = (body.get("params") or {}).get("name")
            if name != "get_page":
                return self._json(
                    {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32602, "message": f"Unknown tool: {name}"}},
                    400,
                )
            if Handler.PROTOCOL_ERROR:
                # 200 + a JSON-RPC error envelope: the shape a server returns for
                # an unknown tool or unreadable request.
                return self._json(
                    {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32602, "message": "bad request"}},
                    200,
                )
            path = (body.get("params") or {}).get("arguments", {}).get("path")
            if path in LIVE:
                payload = {"content": "# a page\n", "id": "pg_mock", "path": path, "type": "page"}
                is_error = False
            else:
                payload = {"error": "Page not found"}
                is_error = True
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "result": {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": is_error},
                }
            )

        return self._json(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32601, "message": "unknown method"}}, 404
        )

    def _json(self, obj, code=200, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)


def run(root: pathlib.Path, url: str, key: str | None = API_KEY) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "WIKINDIE_MCP_URL": url,
        "NO_COLOR": "1",
    }
    if key is None:
        env.pop("WIKINDIE_API_KEY", None)
    else:
        env["WIKINDIE_API_KEY"] = key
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
                "---\n# docs: wikindie Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            result = run(root, url)
            check("live pointer exits 0", result.returncode == 0, result.stderr.strip())
            check("counts the pointer as checked", "1 pointer" in result.stdout, result.stdout.strip())

        # 2. A dead pointer -> exit 1 naming file, line and path.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/apps/llm/litellm/app/helmrelease.yaml",
                "---\n# docs: wikindie Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            write(
                root,
                "kubernetes/apps/llm/gone/app/helmrelease.yaml",
                "---\n\n# docs: wikindie Homelab/k8s-home-ops/Apps/llm/gone\nkind: HelmRelease\n",
            )
            result = run(root, url)
            out = result.stdout + result.stderr
            check("dead pointer exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("dead pointer names the path", "Homelab/k8s-home-ops/Apps/llm/gone" in out, out.strip())
            check("dead pointer names file and line", "gone/app/helmrelease.yaml:3" in out, out.strip())
            check("live pointer not reported dead", "Apps/llm/litellm" not in out.split("DEAD POINTER")[-1], out.strip())

        # 3. No pointers at all -> exit 0 (nothing to check).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/apps/llm/x/app/helmrelease.yaml", "---\nkind: HelmRelease\n")
            result = run(root, url)
            check("no pointers exits 0", result.returncode == 0, result.stderr.strip())

        # 4. Missing key -> exit 2 with a clear message, and no key echoed.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: wikindie Homelab/k8s-home-ops/Agents\n")
            result = run(root, url, key=None)
            check("missing key exits 2", result.returncode == 2, f"rc={result.returncode}")

        # 5. Bad URL -> exit 1 (unresolvable is UNVERIFIED, not a dead verdict, and not a crash).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: wikindie Homelab/k8s-home-ops/Agents\n")
            result = run(root, "http://127.0.0.1:1/mcp")
            check("unreachable endpoint exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("unreachable endpoint does not traceback", "Traceback" not in result.stderr, result.stderr.strip())

        # 6. A documented-format placeholder is not a pointer and must not be queried.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/AGENTS.md",
                "Keep a `# docs: wikindie Homelab/k8s-home-ops/<path>` pointer.\n",
            )
            result = run(root, url)
            out = result.stdout + result.stderr
            check("placeholder is ignored", result.returncode == 0, out.strip())
            check("placeholder is not reported dead", "DEAD POINTER" not in out, out.strip())
            check("placeholder mentioned in summary", "nothing to check" in out, out.strip())

        # 7. A wiki-side 500 during tools/call must not be reported as dead pages.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "kubernetes/apps/llm/litellm/app/helmrelease.yaml",
                "---\n# docs: wikindie Homelab/k8s-home-ops/Apps/llm/litellm\nkind: HelmRelease\n",
            )
            Handler.FAIL_TOOLS = True
            try:
                result = run(root, url)
            finally:
                Handler.FAIL_TOOLS = False
            out = result.stdout + result.stderr
            check("wiki 500 exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("wiki 500 does not traceback", "Traceback" not in result.stderr, result.stderr.strip())
            check("wiki 500 does not claim the pointer is dead", "DEAD POINTER" not in out, out.strip())
            check("wiki 500 reports unreachable", "unverified" in out or "could not reach" in out, out.strip())

        # 8. A JSON-RPC error envelope (what a wrong tool name produces) must not
        #    be read as "the page is missing" — that mislabelled every pointer dead.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(
                root,
                "AGENTS.md",
                "# docs: wikindie Homelab/k8s-home-ops/Agents\n",
            )
            Handler.PROTOCOL_ERROR = True
            try:
                result = run(root, url)
            finally:
                Handler.PROTOCOL_ERROR = False
            out = result.stdout + result.stderr
            check("protocol error exits 1", result.returncode == 1, f"rc={result.returncode}")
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
