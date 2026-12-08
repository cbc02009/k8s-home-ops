#!/usr/bin/env python3
"""Fail when a `*-pool.yaml`'s sibling `-rungs.md` ladder table is stale or missing.

pre-commit hook entry for the repo-local `render-pool-rungs` hook. Pre-commit
passes the staged paths (either `kubernetes/apps/llm/litellm/app/models/*-pool.yaml`
or their `*-rungs.md` siblings); each ladder table is regenerated in place via
tools/render_pool_rung_graphs.py with the same repo-relative path, so the
generated header byte-matches the committed file. On any difference or missing
sibling the hook exits 1 and leaves the regenerated file(s) in the worktree for
`git add` + re-commit.
"""

import subprocess
import sys
from pathlib import Path


def _pair(arg: str) -> tuple[Path, Path]:
    """Map a staged path (pool YAML or rungs.md) to its (pool, md) pair."""
    if arg.endswith("-rungs.md"):
        md = Path(arg)
        return md.with_name(md.stem[: -len("-rungs")] + ".yaml"), md
    pool = Path(arg)
    return pool, pool.with_name(pool.stem + "-rungs.md")


def main(args: list[str]) -> int:
    repo = Path(
        subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], text=True
        ).strip()
    )
    generator = repo / "tools" / "render_pool_rung_graphs.py"
    stale: list[str] = []
    missing: list[str] = []
    seen: set[tuple[str, str]] = set()
    for arg in args:
        pool, md = _pair(arg)
        if (str(pool), str(md)) in seen:
            continue
        seen.add((str(pool), str(md)))
        before = (repo / md).read_bytes() if (repo / md).exists() else None
        subprocess.run(
            [sys.executable, str(generator), str(pool)],
            check=True,
            cwd=repo,
        )
        after = (repo / md).read_bytes()
        if before is None:
            missing.append(str(md))
        elif before != after:
            stale.append(str(md))
    for m in missing:
        print(f"{m}: missing sibling rungs.md (generated — git add it)")
    for s in stale:
        print(f"{s}: stale ladder table (regenerated — git add it)")
    return 1 if (missing or stale) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
