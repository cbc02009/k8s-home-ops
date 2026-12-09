#!/usr/bin/env python3
"""Verify that every `# docs: wikindie <path>` pointer resolves to a live wiki page.

Documentation for this repo lives in Wikindie (see Homelab/k8s-home-ops/Agents).
Manifests and markdown keep one-line pointers back into it. A pointer that
outlives its page is worse than no pointer at all, so this script fails CI
when one goes dead.

Usage:
    python3 tools/check-wikindie-pointers.py            # scan the default roots
    python3 tools/check-wikindie-pointers.py --root DIR # scan DIR instead
    python3 tools/check-wikindie-pointers.py FILE ...   # scan specific files

Environment:
    WIKINDIE_MCP_URL   default http://wikindie.llm.svc.cluster.local:3000/mcp
    WIKINDIE_API_KEY   bearer key (a `wk_` key from the wikindie UI)

Exit codes:
    0  every pointer resolved (or there were none)
    1  at least one pointer is dead, or the wiki could not be reached
    2  configuration error (no API key)

Stdlib only: this runs on the self-hosted runner with no package installs.
The key is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://wikindie.llm.svc.cluster.local:3000/mcp"
DEFAULT_ROOTS = ("kubernetes", "talos", "terraform", "bootstrap", "docker")
SCAN_SUFFIXES = {".yaml", ".yml", ".md", ".j2"}
SKIP_DIRS = {".git", "node_modules", ".terraform", ".venv", "__pycache__", ".archive"}

POINTER_RE = re.compile(r"docs: wikindie (\S+)")
# Trailing punctuation that can follow a path in prose or a code span.
TRIM_CHARS = "\"'`,;:)]}>"


def is_placeholder(target: str) -> bool:
    """Documentation that spells out the pointer format uses <angle> placeholders.

    Those are descriptions, not pointers, and must not be treated as dead links.
    """
    return "<" in target or ">" in target


class WikiError(RuntimeError):
    """The wiki endpoint could not answer us at all."""


class WikiClient:
    """Minimal MCP streamable-HTTP client: initialize, then tools/call."""

    def __init__(self, url: str, token: str, timeout: float = 20.0) -> None:
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session_id: str | None = None
        self._seq = 0

    def _next_id(self) -> int:
        self._seq += 1
        return self._seq

    def _post(self, payload: dict) -> tuple[dict | None, dict]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.token}",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode(),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            raw = response.read()
            response_headers = {k.lower(): v for k, v in response.headers.items()}
            content_type = response_headers.get("content-type", "")
        if not raw.strip():
            return None, response_headers
        text = raw.decode("utf-8", "replace")
        if "text/event-stream" in content_type:
            for line in text.splitlines():
                if line.startswith("data:"):
                    chunk = line[len("data:") :].strip()
                    if chunk and chunk != "[DONE]":
                        return json.loads(chunk), response_headers
            return None, response_headers
        return json.loads(text), response_headers

    def connect(self) -> None:
        try:
            result, headers = self._post(
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {},
                        "clientInfo": {"name": "k8s-home-ops-pointer-check", "version": "1"},
                    },
                }
            )
        except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError) as exc:
            raise WikiError(str(exc)) from exc
        if result is None or "error" in result:
            message = (result or {}).get("error", {}).get("message", "initialize failed")
            raise WikiError(str(message))
        self.session_id = headers.get("mcp-session-id")
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            pass  # A server that does not accept the notification still serves tools.

    def page_exists(self, path: str) -> bool:
        try:
            result, _ = self._post(
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "tools/call",
                    # The wikindie MCP server registers this tool as `get_page`.
                    # The toolhive gateway exposes it as `wikindie_get_page`, but
                    # this client speaks to the server directly, so the bare name
                    # is the one that exists here.
                    "params": {"name": "get_page", "arguments": {"path": path}},
                }
            )
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
            # Transport/protocol failure is not evidence that the page is gone.
            # Fail the run as "unreachable" rather than mislabelling pointers dead.
            raise WikiError(str(exc)) from exc
        if result is None:
            raise WikiError("empty tools/call response")

        # A JSON-RPC error envelope (unknown tool, bad request, server fault) says
        # nothing about whether the page exists. Reporting it as a missing page is
        # how a wrong tool name once condemned every pointer at once.
        if "error" in result:
            raise WikiError(f"protocol error: {result.get('error')}")

        body = result.get("result")
        if not isinstance(body, dict):
            raise WikiError(f"unexpected tools/call response: {result}")

        text = next(
            (item.get("text", "") for item in body.get("content") or [] if item.get("type") == "text"),
            "",
        )
        if body.get("isError"):
            # Only an explicit "not found" is evidence the page is gone; any other
            # tool error (permissions, internal fault) stays ambiguous.
            if "not found" in text.lower():
                return False
            raise WikiError(f"tool error: {text.strip()[:200] or 'no message'}")

        try:
            payload = json.loads(text) if text else None
        except json.JSONDecodeError:
            raise WikiError("unparseable tools/call result") from None
        if not isinstance(payload, dict):
            raise WikiError("tools/call result is not an object")
        return bool(payload.get("path") or payload.get("id"))


def iter_files(args: argparse.Namespace) -> list[pathlib.Path]:
    if args.files:
        return [pathlib.Path(f) for f in args.files if pathlib.Path(f).is_file()]
    if args.root:
        root = pathlib.Path(args.root)
        if not root.is_dir():
            return []
        candidates = root.rglob("*")
        return [
            p
            for p in candidates
            if p.is_file()
            and p.suffix in SCAN_SUFFIXES
            and not SKIP_DIRS.intersection(p.relative_to(root).parts)
        ]

    files: list[pathlib.Path] = []
    for name in DEFAULT_ROOTS:
        base = pathlib.Path(name)
        if not base.is_dir():
            continue
        files.extend(
            p
            for p in base.rglob("*")
            if p.is_file()
            and p.suffix in SCAN_SUFFIXES
            and not SKIP_DIRS.intersection(p.relative_to(base).parts)
        )
    files.extend(p for p in pathlib.Path(".").glob("*.md") if p.is_file())
    return files


def find_pointers(files: list[pathlib.Path], display_root: pathlib.Path | None) -> list[tuple[str, int, str]]:
    """Return (file, line_number, wiki_path) for every pointer found."""
    found: list[tuple[str, int, str]] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            match = POINTER_RE.search(line)
            if not match:
                continue
            target = match.group(1).rstrip(TRIM_CHARS)
            if not target or is_placeholder(target):
                continue
            shown = path
            if display_root is not None:
                try:
                    shown = path.relative_to(display_root)
                except ValueError:
                    shown = path
            found.append((str(shown), number, target))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="specific files to scan (pre-commit style)")
    parser.add_argument("--root", help="scan this directory instead of the default roots")
    args = parser.parse_args(argv)

    token = os.environ.get("WIKINDIE_API_KEY", "").strip()
    if not token:
        print(
            "error: WIKINDIE_API_KEY is not set — cannot verify wikindie pointers.\n"
            "       Set it to the repository secret of the same name (a wikindie `wk_`\n"
            "       API key, 1Password item `wikindie`, field `api_key`).",
            file=sys.stderr,
        )
        return 2

    url = os.environ.get("WIKINDIE_MCP_URL", DEFAULT_URL).strip() or DEFAULT_URL
    display_root = pathlib.Path(args.root) if args.root else None

    pointers = find_pointers(iter_files(args), display_root)
    if not pointers:
        print("no wikindie pointers found — nothing to check")
        return 0

    unique_targets = sorted({target for _, _, target in pointers})
    client = WikiClient(url, token)
    dead: set[str] = set()
    try:
        client.connect()
        for target in unique_targets:
            if not client.page_exists(target):
                dead.add(target)
    except WikiError as exc:
        print(f"error: could not reach the wikindie MCP endpoint at {url}: {exc}", file=sys.stderr)
        for shown, number, target in pointers:
            print(f"UNVERIFIED: {shown}:{number} -> {target}")
        print(
            f"\n{len(pointers)} pointer(s) unverified — the endpoint failed, so this is "
            "a reachability problem, not evidence of dead pages. Re-run once the wiki is up.",
            file=sys.stderr,
        )
        return 1

    failures = 0
    for shown, number, target in pointers:
        if target in dead:
            failures += 1
            print(f"DEAD POINTER: {shown}:{number} -> {target}")

    if failures:
        print(
            f"\n{failures} dead of {len(pointers)} pointer(s). "
            "Point the comment at an existing page (Homelab/k8s-home-ops/...), "
            "or fix the page path in Wikindie.",
            file=sys.stderr,
        )
        return 1

    print(f"ok: {len(pointers)} pointer(s) resolved across {len(unique_targets)} page(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
