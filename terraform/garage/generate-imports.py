#!/usr/bin/env python3
"""Emit tofu import blocks for Garage objects that already exist.

The garage stack assumes every bucket and key was created by tofu. When objects
predate the state (or the state regressed), `tofu plan` wants to create them
again and the provider refuses because the ids/aliases are already taken.
Importing the live objects first makes the plan clean.

Usage (from terraform/garage/):
  ./generate-imports.py        # writes imports.tofu
  tofu plan                    # expect only imports, no add/change/destroy
  tofu apply                   # performs the imports
  rm imports.tofu              # one-shot: the list goes stale after apply

Env:
  GARAGE_ENDPOINT  Garage admin API base (default: https://s3-api.cnas.dev)
  GARAGE_TOKEN     admin bearer token (direnv loads it from secrets.sops.yaml)
  OUT_FILE         output path (default: imports.tofu)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENDPOINT = os.environ.get("GARAGE_ENDPOINT", "https://s3-api.cnas.dev").rstrip("/")
TOKEN = os.environ.get("GARAGE_TOKEN", "")
OUT_FILE = Path(os.environ.get("OUT_FILE", HERE / "imports.tofu"))

BLOCK_RE = re.compile(r'(?m)^\s*(module|resource)\s+"([^"]+)"\s*(?:"([^"]+)")?\s*\{')
ATTR_RE = re.compile(r'(?m)^\s*([A-Za-z_]\w*)\s*=\s*"([^"]*)"')


def err(msg: str) -> None:
    sys.exit(f"error: {msg}")


def api(path: str):
    url = ENDPOINT + path
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        err(f"GET {url} -> HTTP {e.code} {e.read().decode(errors='replace')[:200]}")
    except urllib.error.URLError as e:
        err(f"GET {url} -> {e.reason}")


def blocks():
    """Yield (kind, type_or_name, name, body) for top-level blocks in *.tofu."""
    for path in sorted(HERE.glob("*.tofu")):
        text = path.read_text()
        for m in BLOCK_RE.finditer(text):
            kind, label1, label2 = m.group(1), m.group(2), m.group(3)
            depth, in_str, i = 1, False, m.end()
            while i < len(text) and depth:
                c = text[i]
                if in_str:
                    if c == '"' and text[i - 1] != "\\":
                        in_str = False
                elif c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                i += 1
            yield kind, label1, label2, text[m.end():i - 1], path.name


def attrs(body: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in ATTR_RE.finditer(body)}


def main() -> None:
    if not TOKEN:
        err("GARAGE_TOKEN is not set (hint: it is in secrets.sops.yaml — run under direnv)")

    # --- what the config declares -------------------------------------------
    modules: dict[str, dict[str, str]] = {}
    root_keys: dict[str, str] = {}
    root_buckets: dict[str, str] = {}
    for kind, t, name, body, fname in blocks():
        if kind == "module" and t.startswith("s3_"):
            a = attrs(body)
            if a.get("source", "").rstrip("/").endswith("modules/garage") and "bucket_name" in a:
                modules[t] = {"bucket_name": a["bucket_name"], "user_name": a.get("user_name", a["bucket_name"]), "file": fname}
        elif kind == "resource" and t == "garage_key" and name:
            a = attrs(body)
            root_keys[name] = a.get("name", name)
        elif kind == "resource" and t == "garage_bucket" and name:
            a = attrs(body)
            root_buckets[name] = a.get("global_alias", name)

    if not modules and not root_keys and not root_buckets:
        err(f"no garage modules or resources found in {HERE}")

    # --- what Garage actually holds -----------------------------------------
    buckets = api("/v2/ListBuckets")
    keys = api("/v2/ListKeys")
    bucket_by_alias = {alias: b for b in buckets for alias in b.get("globalAliases", [])}
    key_by_name = {}
    for k in keys:
        key_by_name.setdefault(k.get("name"), []).append(k)

    imports: list[tuple[str, str]] = []
    matched_buckets: set[str] = set()
    matched_keys: set[str] = set()
    warnings: list[str] = []

    def add(address: str, obj_id: str) -> None:
        imports.append((address, obj_id))

    # --- module-managed buckets + keys + permissions ------------------------
    for mod in sorted(modules):
        want = modules[mod]
        bname = want["bucket_name"]
        bucket = bucket_by_alias.get(bname)
        if bucket is None:
            print(f"  {mod}: bucket {bname!r} not in Garage — will be created, nothing to import")
            continue
        matched_buckets.add(bucket["id"])
        add(f"module.{mod}.garage_bucket.bucket", bucket["id"])

        info = api("/v2/GetBucketInfo?" + urllib.parse.urlencode({"id": bucket["id"]}))
        linked = info.get("keys", [])
        rw = [k for k in linked if k["permissions"].get("read") and k["permissions"].get("write") and not k["permissions"].get("owner")]
        key = None
        if len(rw) == 1:
            key = rw[0]
        elif len(rw) > 1:
            named = [k for k in rw if k.get("name") == want["user_name"]]
            if len(named) != 1:
                err(f"{mod}: bucket {bname!r} has {len(rw)} rw keys and none uniquely named {want['user_name']!r}: "
                    f"{[k.get('accessKeyId') for k in rw]}")
            key = named[0]
        if key is None:
            warnings.append(f"{mod}: bucket {bname!r} exists but has no rw key linked — key/permission will be created")
            print(f"  {mod}: bucket {bname!r} -> {bucket['id']} (no rw key linked)")
            continue
        if key.get("name") != want["user_name"]:
            warnings.append(f"{mod}: key {key['accessKeyId']} is named {key.get('name')!r} but the config expects "
                            f"{want['user_name']!r} — changing a key name replaces it, fix the 1Password item or the config")
        matched_keys.add(key["accessKeyId"])
        add(f"module.{mod}.garage_key.user", key["accessKeyId"])
        add(f"module.{mod}.garage_bucket_permission.rw_policy", f"{bucket['id']}/{key['accessKeyId']}")
        print(f"  {mod}: bucket {bname!r} -> {bucket['id'][:12]}… key {key['accessKeyId']}")

    # --- root-level garage_key / garage_bucket resources --------------------
    for label, want_name in sorted(root_keys.items()):
        found = key_by_name.get(want_name, [])
        if not found:
            print(f"  garage_key.{label}: no Garage key named {want_name!r} — will be created")
            continue
        if len(found) > 1:
            err(f"garage_key.{label}: {len(found)} Garage keys named {want_name!r}: {[k['id'] for k in found]}")
        matched_keys.add(found[0]["id"])
        add(f"garage_key.{label}", found[0]["id"])
        print(f"  garage_key.{label}: {want_name!r} -> {found[0]['id']}")

    for label, want_alias in sorted(root_buckets.items()):
        bucket = bucket_by_alias.get(want_alias)
        if bucket is None:
            print(f"  garage_bucket.{label}: no Garage bucket aliased {want_alias!r} — will be created")
            continue
        matched_buckets.add(bucket["id"])
        add(f"garage_bucket.{label}", bucket["id"])
        print(f"  garage_bucket.{label}: {want_alias!r} -> {bucket['id'][:12]}…")

    # --- anything in Garage that this config does not manage ----------------
    unmanaged_buckets = [b for b in buckets if b["id"] not in matched_buckets]
    unmanaged_keys = [k for k in keys if k["id"] not in matched_keys
                      and not any(k.get("name") == modules[m]["user_name"] for m in modules)]

    # --- drop addresses already in state (if tofu can read it) --------------
    state: set[str] | None = None
    try:
        proc = subprocess.run(["tofu", "state", "list"], cwd=HERE, capture_output=True, text=True, timeout=120)
        if proc.returncode == 0:
            state = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    already, skipped = [], []
    if state is not None:
        for address, obj_id in imports:
            (already if address in state else skipped).append((address, obj_id))
        known = set(modules) | {f"module.{m}" for m in modules}
        stale = sorted(a for a in state
                       if (a.startswith("module.s3_") or a.startswith("garage_key.") or a.startswith("garage_bucket."))
                       and not a.startswith(tuple(known)))
        if stale:
            print("\nWARNING: state holds garage resources the config does not declare — `tofu plan` will destroy them:")
            for a in stale:
                print(f"  {a}")
        if already:
            print(f"\n{len(already)} object(s) already in state — not re-imported")
        imports = skipped
    else:
        print("\nnote: `tofu state list` unavailable — emitting all imports; check `tofu plan` for 'already managed' errors")

    # --- write ---------------------------------------------------------------
    lines = ["# Generated by generate-imports.py — one-shot; delete after apply.", ""]
    for address, obj_id in imports:
        lines += ["import {", f"  to = {address}", f'  id = "{obj_id}"', "}", ""]
    OUT_FILE.write_text("\n".join(lines))
    print(f"\nwrote {OUT_FILE} with {len(imports)} import block(s)")

    if unmanaged_buckets or unmanaged_keys:
        print("\nGarage objects this config does not manage (add a module/resource, or delete them):")
        for b in unmanaged_buckets:
            print(f"  bucket {b.get('globalAliases')} {b['id']}")
        for k in unmanaged_keys:
            print(f"  key    {k.get('name')!r} {k['id']}")
    for w in warnings:
        print(f"warning: {w}")

    print("\nnext steps:\n  tofu plan    # expect only imports (no add/change/destroy)\n  tofu apply\n  rm imports.tofu")


if __name__ == "__main__":
    main()
