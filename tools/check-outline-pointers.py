#!/usr/bin/env python3
"""Verify that every `# docs: outline <path>` pointer resolves to a live Outline document.

Documentation for this repo lives in Outline (https://outline.ctec.run), starting at
Homelab/k8s-home-ops. Manifests and markdown keep one-line pointers back into it.
A pointer that outlives its page is worse than no pointer at all, so this script
fails CI when one goes dead.

A pointer is `<collection name>/<document title>/<child title>...`, exactly as the
page reads in the Outline sidebar, e.g. `docs: outline Homelab/k8s-home-ops/Agents`.
Quote the path when a title contains a space.

Usage:
    python3 tools/check-outline-pointers.py            # scan the default roots
    python3 tools/check-outline-pointers.py --root DIR # scan DIR instead
    python3 tools/check-outline-pointers.py FILE ...   # scan specific files

Environment:
    OUTLINE_URL      base URL, default https://outline.ctec.run
    OUTLINE_API_KEY  bearer API key (Outline: Settings -> API keys)

Exit codes:
    0  every pointer resolved (or there were none)
    1  at least one pointer is dead, or Outline could not be reached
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

DEFAULT_URL = "https://outline.ctec.run"
DEFAULT_ROOTS = ("kubernetes", "talos", "terraform", "bootstrap", "docker")
SCAN_SUFFIXES = {".yaml", ".yml", ".md", ".j2"}
SKIP_DIRS = {".git", "node_modules", ".terraform", ".venv", "__pycache__", ".archive"}
PAGE_LIMIT = 100

# `docs: outline Homelab/k8s-home-ops/Agents` or `docs: outline "Logs / Reports/x"`.
POINTER_RE = re.compile(r"docs: outline (\"[^\"]*\"|\S+)")
# Trailing punctuation that can follow a path in prose or a code span.
TRIM_CHARS = "\"'`,;:)]}>"


def is_placeholder(target: str) -> bool:
    """Documentation that spells out the pointer format uses <angle> placeholders.

    Those are descriptions, not pointers, and must not be treated as dead links.
    """
    return "<" in target or ">" in target


class OutlineError(RuntimeError):
    """Outline could not answer us at all."""


class OutlineClient:
    """Minimal Outline RPC client: POST /api/<verb> with a bearer key."""

    def __init__(self, base_url: str, token: str, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def post(self, verb: str, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.base_url}/api/{verb}",
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self.token}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # 401/403 are credential problems, 5xx is an outage: none of them say
            # anything about whether a page exists.
            detail = exc.read(200).decode("utf-8", "replace") if exc.fp else ""
            raise OutlineError(f"{verb}: HTTP {exc.code} {detail}".strip()) from exc
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise OutlineError(f"{verb}: {exc}") from exc
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            raise OutlineError(f"{verb}: unparseable JSON response") from None
        if not isinstance(body, dict):
            raise OutlineError(f"{verb}: unexpected response shape")
        if body.get("ok") is False:
            raise OutlineError(f"{verb}: {body.get('error')}: {body.get('message')}")
        return body

    def collections(self) -> dict[str, str]:
        """Every collection the key can see: {name: id}."""
        found: dict[str, str] = {}
        offset = 0
        while True:
            body = self.post("collections.list", {"limit": PAGE_LIMIT, "offset": offset})
            page = body.get("data") or []
            for collection in page:
                name, identifier = collection.get("name"), collection.get("id")
                if isinstance(name, str) and isinstance(identifier, str):
                    found[name] = identifier
            if len(page) < PAGE_LIMIT:
                return found
            offset += PAGE_LIMIT

    def document_paths(self, collection_id: str, collection_name: str) -> set[str]:
        """Every document path in a collection, as outline.ctec.run renders the tree."""
        body = self.post("collections.documents", {"id": collection_id})
        paths: set[str] = set()
        # A collection name may itself contain the separator (`Logs / Reports`),
        # so the root prefix is the declared name, never a split on "/".
        prefix = collection_name
        paths.add(prefix)

        def walk(nodes: object, prefix: str) -> None:
            if not isinstance(nodes, list):
                return
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                title = node.get("title")
                if not isinstance(title, str):
                    continue
                path = f"{prefix}/{title}"
                paths.add(path)
                walk(node.get("children"), path)

        walk(body.get("data"), collection_name)
        return paths


def iter_files(args: argparse.Namespace) -> list[pathlib.Path]:
    if args.files:
        return [pathlib.Path(f) for f in args.files if pathlib.Path(f).is_file()]
    if args.root:
        root = pathlib.Path(args.root)
        if not root.is_dir():
            return []
        return [
            p
            for p in root.rglob("*")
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
            target = match.group(1).strip()
            if len(target) >= 2 and target[0] == target[-1] == '"':
                target = target[1:-1]
            target = target.strip(TRIM_CHARS)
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


def collection_for(target: str, collections: dict[str, str]) -> str | None:
    """The collection a pointer path starts with — longest name wins.

    Names may contain "/" (`Logs / Reports`), so a plain split cannot be used.
    """
    matches = [name for name in collections if target == name or target.startswith(name + "/")]
    return max(matches, key=len) if matches else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="specific files to scan (pre-commit style)")
    parser.add_argument("--root", help="scan this directory instead of the default roots")
    args = parser.parse_args(argv)

    token = os.environ.get("OUTLINE_API_KEY", "").strip()
    if not token:
        print(
            "error: OUTLINE_API_KEY is not set — cannot verify Outline pointers.\n"
            "       Set it to the repository secret of the same name (an Outline API\n"
            "       key, 1Password item `outline`, field `clusterops_key`).",
            file=sys.stderr,
        )
        return 2

    url = os.environ.get("OUTLINE_URL", DEFAULT_URL).strip() or DEFAULT_URL
    display_root = pathlib.Path(args.root) if args.root else None

    pointers = find_pointers(iter_files(args), display_root)
    if not pointers:
        print("no outline pointers found — nothing to check")
        return 0

    client = OutlineClient(url, token)
    dead: set[str] = set()
    try:
        collections = client.collections()
        # Only the collections a pointer actually names are worth a tree fetch.
        needed = {collection_for(target, collections) for _, _, target in pointers}
        paths: set[str] = set()
        for name in sorted(n for n in needed if n):
            paths |= client.document_paths(collections[name], name)
    except OutlineError as exc:
        print(f"error: could not read the Outline tree at {url}: {exc}", file=sys.stderr)
        for shown, number, target in pointers:
            print(f"UNVERIFIED: {shown}:{number} -> {target}")
        print(
            f"\n{len(pointers)} pointer(s) unverified — Outline failed, so this is a "
            "reachability problem, not evidence of dead pages. Re-run once it is up.",
            file=sys.stderr,
        )
        return 1

    for _, _, target in pointers:
        if collection_for(target, collections) is None or target not in paths:
            dead.add(target)

    failures = 0
    for shown, number, target in pointers:
        if target in dead:
            failures += 1
            reason = "collection not found" if collection_for(target, collections) is None else "document not found"
            print(f"DEAD POINTER: {shown}:{number} -> {target} ({reason})")

    if failures:
        print(
            f"\n{failures} dead of {len(pointers)} pointer(s). "
            "Point the comment at an existing Outline page "
            "(Homelab/k8s-home-ops/...), or fix the page title in Outline.",
            file=sys.stderr,
        )
        return 1

    print(f"ok: {len(pointers)} pointer(s) resolved across {len(set(t for _, _, t in pointers))} page(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
