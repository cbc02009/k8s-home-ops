#!/usr/bin/env python3
"""Self-contained test for tools/check-outline-pointers.py (stdlib only).

Starts a mock Outline REST endpoint that answers the two verbs the checker uses
(collections.list, collections.documents), then asserts the script's exit codes
and output.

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

API_KEY = "ol_api_test"

# The mock workspace: collection name -> id, and its document tree.
COLLECTIONS = {"Homelab": "col-homelab", "Logs / Reports": "col-logs"}
TREES = {
    "col-homelab": [
        {
            "id": "doc-root",
            "title": "k8s-home-ops",
            "children": [
                {"id": "doc-agents", "title": "Agents", "children": []},
                {
                    "id": "doc-apps",
                    "title": "Apps",
                    "children": [{"id": "doc-swarmui", "title": "SwarmUI", "children": []}],
                },
            ],
        }
    ],
    "col-logs": [
        {"id": "doc-audit", "title": "NAS audit 2026-12-07", "children": []},
    ],
}


class Handler(BaseHTTPRequestHandler):
    # Toggle to make every verb answer 201-created-shaped garbage.
    FAIL: bool = False

    def log_message(self, *args):  # silence
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"ok": False, "error": "invalid_request"}, 400)

        if self.headers.get("Authorization") != f"Bearer {API_KEY}":
            return self._json({"ok": False, "error": "authentication_required", "status": 401}, 401)
        if Handler.FAIL:
            return self._json({"ok": False, "error": "internal_server_error"}, 500)

        verb = self.path.removeprefix("/api/")

        if verb == "collections.list":
            limit = body.get("limit", 25)
            offset = body.get("offset", 0)
            items = [{"id": cid, "name": name} for name, cid in COLLECTIONS.items()]
            return self._json({"ok": True, "data": items[offset : offset + limit]})

        if verb == "collections.documents":
            identifier = body.get("id")
            if identifier not in TREES:
                return self._json({"ok": False, "error": "not_found"}, 404)
            return self._json({"ok": True, "data": TREES[identifier]})

        return self._json({"ok": False, "error": "not_found"}, 404)

    def _json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(root: pathlib.Path, url: str, key: str | None = API_KEY) -> subprocess.CompletedProcess:
    env = {**os.environ, "OUTLINE_URL": url, "NO_COLOR": "1"}
    if key is None:
        env.pop("OUTLINE_API_KEY", None)
    else:
        env["OUTLINE_API_KEY"] = key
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
    url = f"http://127.0.0.1:{server.server_port}"

    try:
        # 1. Every pointer resolves -> exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/apps/llm/swarmui/README.md", "# Swarm\n# docs: outline Homelab/k8s-home-ops/Apps/SwarmUI\n")
            result = run(root, url)
            check("live pointer exits 0", result.returncode == 0, result.stderr.strip())
            check("counts the pointer as checked", "1 pointer" in result.stdout, result.stdout.strip())

        # 2. A dead document -> exit 1 naming file, line and path.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/apps/llm/ok/app/helmrelease.yaml", "---\n# docs: outline Homelab/k8s-home-ops/Agents\nkind: HelmRelease\n")
            write(root, "kubernetes/apps/llm/gone/app/helmrelease.yaml", "---\n\n# docs: outline Homelab/k8s-home-ops/Apps/gone\nkind: HelmRelease\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("dead pointer exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("dead pointer names the path", "Homelab/k8s-home-ops/Apps/gone" in out, out.strip())
            check("dead pointer names file and line", "gone/app/helmrelease.yaml:3" in out, out.strip())
            check("dead pointer gives the reason", "document not found" in out, out.strip())
            check("live pointer not reported dead", "DEAD POINTER: kubernetes/apps/llm/ok" not in out, out.strip())

        # 3. A pointer into a collection that does not exist -> dead, named as such.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Dump/k8s-home-ops/Agents\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("unknown collection exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("unknown collection named", "collection not found" in out, out.strip())

        # 4. No pointers at all -> exit 0 (nothing to check).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/apps/llm/x/app/helmrelease.yaml", "---\nkind: HelmRelease\n")
            result = run(root, url)
            check("no pointers exits 0", result.returncode == 0, result.stderr.strip())

        # 5. Missing key -> exit 2 with a clear message, and no key echoed.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            result = run(root, url, key=None)
            check("missing key exits 2", result.returncode == 2, f"rc={result.returncode}")
            check("missing key message names the variable", "OUTLINE_API_KEY" in result.stderr, result.stderr.strip())

        # 6. Bad URL -> exit 1 (unresolvable is UNVERIFIED, not a dead verdict, and not a crash).
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            result = run(root, "http://127.0.0.1:1")
            check("unreachable endpoint exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("unreachable endpoint does not traceback", "Traceback" not in result.stderr, result.stderr.strip())
            check("unreachable endpoint does not claim dead", "DEAD POINTER" not in (result.stdout + result.stderr), result.stderr.strip())

        # 7. A documented-format placeholder is not a pointer and must not be queried.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "kubernetes/AGENTS.md", "Keep a `# docs: outline Homelab/k8s-home-ops/<path>` pointer.\n")
            result = run(root, url)
            out = result.stdout + result.stderr
            check("placeholder is ignored", result.returncode == 0, out.strip())
            check("placeholder is not reported dead", "DEAD POINTER" not in out, out.strip())
            check("placeholder mentioned in summary", "nothing to check" in out, out.strip())

        # 8. An Outline 5xx must not be reported as dead pages.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            Handler.FAIL = True
            try:
                result = run(root, url)
            finally:
                Handler.FAIL = False
            out = result.stdout + result.stderr
            check("outline 500 exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("outline 500 does not traceback", "Traceback" not in result.stderr, result.stderr.strip())
            check("outline 500 does not claim the pointer is dead", "DEAD POINTER" not in out, out.strip())
            check("outline 500 reports unreachable", "unverified" in out or "could not read" in out, out.strip())

        # 9. A wrong key (401) is a credential problem, not a dead page.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", "# docs: outline Homelab/k8s-home-ops/Agents\n")
            result = run(root, url, key="wrong")
            out = result.stdout + result.stderr
            check("bad key exits 1", result.returncode == 1, f"rc={result.returncode}")
            check("bad key does not claim dead", "DEAD POINTER" not in out, out.strip())
            check("bad key surfaces the HTTP status", "401" in out, out.strip())

        # 10. A quoted path with spaces in titles resolves.
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write(root, "AGENTS.md", '# docs: outline "Logs / Reports/NAS audit 2026-12-07"\n')
            result = run(root, url)
            out = result.stdout + result.stderr
            check("quoted path exits 0", result.returncode == 0, out.strip())
            check("quoted path counted", "1 pointer" in result.stdout, result.stdout.strip())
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
