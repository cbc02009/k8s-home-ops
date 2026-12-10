#!/usr/bin/env python3
"""Verify that every `# docs: outline <path>` pointer resolves to a live Outline document.

Documentation for this repo lives in Outline (see Homelab/k8s-home-ops/Agents).
Manifests and markdown keep one-line pointers back into it. A pointer that
outlives its document is worse than no pointer at all, so this script fails CI
when one goes dead.

Usage:
    python3 tools/check-outline-pointers.py            # scan the default roots
    python3 tools/check-outline-pointers.py --root DIR # scan DIR instead
    python3 tools/check-outline-pointers.py FILE ...   # scan specific files

Environment:
    OUTLINE_MCP_URL   default http://vmcp-mcp-gateway-dev.llm.svc.cluster.local:4483/mcp

The first path segment names an Outline collection; the remaining segments walk
that collection's document tree by exact title. No credential lives in CI: the
toolhive gateway injects the Outline key.

Exit codes:
    0  every pointer resolved (or there were none)
    1  at least one pointer is dead
    2  configuration error, or the wiki could not be reached

Stdlib only: this runs on the self-hosted runner with no package installs.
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

DEFAULT_URL = "http://vmcp-mcp-gateway-dev.llm.svc.cluster.local:4483/mcp"
DEFAULT_ROOTS = ("kubernetes", "talos", "terraform", "bootstrap", "docker")
SCAN_SUFFIXES = {".yaml", ".yml", ".md", ".j2"}
SKIP_DIRS = {".git", "node_modules", ".terraform", ".venv", "__pycache__", ".archive"}

POINTER_RE = re.compile(r"docs: outline (\S+)")
# Trailing punctuation that can follow a path in prose or a code span.
TRIM_CHARS = "\"'`,;:)]}>"


def is_placeholder(target: str) -> bool:
    """Documentation that spells out the pointer format uses <angle> placeholders.

    Those are descriptions, not pointers, and must not be treated as dead links.
    """
    return "<" in target or ">" in target


class OutlineError(RuntimeError):
    """The Outline endpoint could not answer us at all."""


def _parse_payload(text: str) -> list[dict]:
    """Parse one text content item into a list of JSON objects."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        raise OutlineError("unparseable tools/call result") from None
    return payload if isinstance(payload, list) else [payload]


class OutlineClient:
    """Minimal MCP streamable-HTTP client: initialize, then tools/call."""

    def __init__(self, url: str, timeout: float = 20.0) -> None:
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._seq = 0
        self._collections: dict[str, str] | None = None
        self._trees: dict[str, list[dict]] = {}

    def _next_id(self) -> int:
        self._seq += 1
        return self._seq

    def _post(self, payload: dict) -> tuple[dict | None, dict]:
        # No Authorization header: the gateway holds the Outline credential.
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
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
            raise OutlineError(str(exc)) from exc
        if result is None or "error" in result:
            message = (result or {}).get("error", {}).get("message", "initialize failed")
            raise OutlineError(str(message))
        self.session_id = headers.get("mcp-session-id")
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            pass  # A server that does not accept the notification still serves tools.

    def call(self, name: str, arguments: dict) -> list[dict]:
        """Call a tool and return its JSON payloads, one per text content item."""
        try:
            result, _ = self._post(
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "tools/call",
                    # The gateway registers these as `outline_list_*`; this client
                    # reaches the server through the gateway, so the gateway's bare
                    # name is the one that exists here.
                    "params": {"name": name, "arguments": arguments},
                }
            )
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
            # Transport/protocol failure is not evidence that a document is gone.
            # Fail the run as "unreachable" rather than mislabelling pointers dead.
            raise OutlineError(str(exc)) from exc
        if result is None:
            raise OutlineError("empty tools/call response")

        # A JSON-RPC error envelope (unknown tool, bad request, server fault) says
        # nothing about whether the document exists. Reporting it as a missing
        # document is how a wrong tool name once condemned every pointer at once.
        if "error" in result:
            raise OutlineError(f"protocol error: {result.get('error')}")

        body = result.get("result")
        if not isinstance(body, dict):
            raise OutlineError(f"unexpected tools/call response: {result}")

        text = "\n".join(
            item.get("text", "") for item in body.get("content") or [] if item.get("type") == "text"
        )
        if body.get("isError"):
            # Absence is expressed by an empty tree, never by a tool error, so any
            # tool error (permissions, unknown collection, internal fault) stays
            # ambiguous and must not be read as "gone".
            raise OutlineError(f"tool error: {text.strip()[:200] or 'no message'}")

        payloads: list[dict] = []
        for item in body.get("content") or []:
            if item.get("type") != "text" or not item.get("text", "").strip():
                continue
            chunk = item["text"]
            try:
                payloads.extend(_parse_payload(chunk))
            except OutlineError:
                # Some servers concatenate payloads, one per line.
                for line in chunk.splitlines():
                    if line.strip():
                        payloads.extend(_parse_payload(line))
        if not all(isinstance(payload, dict) for payload in payloads):
            raise OutlineError("tools/call result is not an object")
        return payloads

    def collections(self) -> dict[str, str]:
        """Collection name -> id, fetched once per run."""
        if self._collections is None:
            self._collections = {
                str(item["name"]): str(item["id"])
                for item in self.call("outline_list_collections", {"limit": 100})
                if item.get("name") and item.get("id")
            }
        return self._collections

    def documents(self, collection_id: str) -> list[dict]:
        """Root documents of a collection, fetched once per run."""
        if collection_id not in self._trees:
            self._trees[collection_id] = self.call(
                "outline_list_collection_documents", {"collectionId": collection_id}
            )
        return self._trees[collection_id]


def resolve(client: OutlineClient, target: str) -> tuple[bool, str]:
    """Walk the document tree by exact title. Returns (found, why not)."""
    segments = [segment for segment in target.split("/") if segment]
    if not segments:
        return False, "empty pointer"

    collection = client.collections().get(segments[0])
    if collection is None:
        return False, f"no collection {segments[0]!r}"

    tree = client.documents(collection)
    trail = segments[0]
    for title in segments[1:]:
        match = next((doc for doc in tree if doc.get("title") == title), None)
        if match is None:
            return False, f"no document {title!r} under {trail!r}"
        tree = [child for child in match.get("children") or [] if isinstance(child, dict)]
        trail = f"{trail}/{title}"
    return True, ""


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
    """Return (file, line_number, outline_path) for every pointer found."""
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

    url = os.environ.get("OUTLINE_MCP_URL", DEFAULT_URL).strip() or DEFAULT_URL
    if not url.startswith(("http://", "https://")):
        print(f"error: OUTLINE_MCP_URL is not an http(s) URL: {url}", file=sys.stderr)
        return 2

    display_root = pathlib.Path(args.root) if args.root else None

    pointers = find_pointers(iter_files(args), display_root)
    if not pointers:
        print("no outline pointers found — nothing to check")
        return 0

    unique_targets = sorted({target for _, _, target in pointers})
    client = OutlineClient(url)
    dead: dict[str, str] = {}
    try:
        client.connect()
        for target in unique_targets:
            found, reason = resolve(client, target)
            if not found:
                dead[target] = reason
    except OutlineError as exc:
        print(f"error: could not reach the Outline MCP endpoint at {url}: {exc}", file=sys.stderr)
        for shown, number, target in pointers:
            print(f"UNVERIFIED: {shown}:{number} -> {target}")
        print(
            f"\n{len(pointers)} pointer(s) unverified — the endpoint failed, so this is "
            "a reachability problem, not evidence of dead documents. Re-run once the gateway is up.",
            file=sys.stderr,
        )
        return 2

    failures = 0
    for shown, number, target in pointers:
        if target in dead:
            failures += 1
            print(f"DEAD POINTER: {shown}:{number} -> {target} ({dead[target]})")

    if failures:
        print(
            f"\n{failures} dead of {len(pointers)} pointer(s). "
            "Point the comment at an existing document (Homelab/k8s-home-ops/...), "
            "or fix the document path in Outline.",
            file=sys.stderr,
        )
        return 1

    print(f"ok: {len(pointers)} pointer(s) resolved across {len(unique_targets)} document(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
