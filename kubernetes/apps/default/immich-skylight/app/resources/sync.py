#!/usr/bin/env python3
"""Daily Immich -> Skylight photo push.

Picks a random batch of images from an Immich album and REPLACES the target
Skylight album's contents with it, so the frame's screensaver shows a fresh
set each morning instead of an ever-growing feed.

Skylight has no public API; pyskylight wraps the private app API and is pinned
by commit in requirements.txt. Its photo/album endpoints are reverse-engineered
(Tier 3 in upstream's own confidence labelling), so responses are parsed
tolerantly and any shape we cannot read fails the run loudly rather than
silently doing nothing.
"""

from __future__ import annotations

import os
import time
import sys
from pathlib import Path

import httpx
from pyskylight import SkylightClient

# Formats the Skylight upload endpoint accepts; anything else in the source album (RAW, video) is skipped rather than sent and rejected.
UPLOAD_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".heic", ".heif", ".webp"}

def log(msg: str) -> None:
    print(msg, flush=True)


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"missing required environment variable: {name}")
    return value


IMMICH_URL = require_env("IMMICH_URL").rstrip("/")
IMMICH_API_KEY = require_env("IMMICH_API_KEY")
IMMICH_ALBUM_NAME = require_env("IMMICH_ALBUM_NAME")
SKYLIGHT_EMAIL = require_env("SKYLIGHT_EMAIL")
SKYLIGHT_PASSWORD = require_env("SKYLIGHT_PASSWORD")
SKYLIGHT_FRAME_ID = require_env("SKYLIGHT_FRAME_ID")
SKYLIGHT_ALBUM_TITLE = require_env("SKYLIGHT_ALBUM_TITLE")
PHOTOS_PER_DAY = int(os.environ.get("PHOTOS_PER_DAY", "20"))
WORK_DIR = Path(os.environ.get("WORK_DIR", "/work"))
BLOCKLIST_FILE = Path(os.environ.get("BLOCKLIST_FILE", "/script/blocklist.txt"))


def load_blocklist() -> set[str]:
    """Immich asset ids that must never be uploaded; a missing file fails the run rather than silently uploading."""
    if not BLOCKLIST_FILE.is_file():
        raise SystemExit(f"blocklist file not found: {BLOCKLIST_FILE}")
    blocked = set()
    for line in BLOCKLIST_FILE.read_text().splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            blocked.add(entry)
    return blocked


def as_list(payload, *keys: str) -> list:
    """Coerce a JSON:API-ish payload into a plain list of objects."""
    if payload is None:
        return []
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return value
        data = payload.get("data")
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
    raise ValueError(f"unrecognised response shape: {type(payload).__name__}")


def as_ids(payload, *keys: str) -> list[str]:
    """Coerce a payload into a list of id strings."""
    if isinstance(payload, list) and payload and isinstance(payload[0], str):
        return payload
    ids: list[str] = []
    for entry in as_list(payload, *keys):
        if isinstance(entry, str):
            ids.append(entry)
        elif isinstance(entry, dict):
            ident = entry.get("id")
            if ident is None and isinstance(entry.get("attributes"), dict):
                ident = entry["attributes"].get("id")
            if ident is not None:
                ids.append(str(ident))
    return ids


# -- Immich -----------------------------------------------------------------


def immich_client() -> httpx.Client:
    return httpx.Client(
        base_url=IMMICH_URL,
        headers={"X-API-Key": IMMICH_API_KEY},
        timeout=180.0,
        follow_redirects=True,
    )


def find_album_id(client: httpx.Client) -> str:
    resp = client.get("/api/albums", params={"name": IMMICH_ALBUM_NAME})
    resp.raise_for_status()
    albums = as_list(resp.json(), "items", "albums")
    matches = [a for a in albums if a.get("albumName") == IMMICH_ALBUM_NAME]
    if not matches:
        raise SystemExit(f"immich album not found: {IMMICH_ALBUM_NAME!r}")
    if len(matches) > 1:
        log(f"warning: {len(matches)} albums named {IMMICH_ALBUM_NAME!r}; using the first")
    return matches[0]["id"]


def pick_random_assets(client: httpx.Client, album_id: str, blocked: set[str]) -> list[dict]:
    """Random images from the album, chosen server-side by Immich."""
    resp = client.post(
        "/api/search/random",
        json={
            "albumIds": [album_id],
            # over-fetch so blocklisted picks do not shrink the daily batch
            "size": PHOTOS_PER_DAY + len(blocked),
            "type": "IMAGE",
            "withDeleted": False,
        },
    )
    resp.raise_for_status()
    assets = as_list(resp.json(), "items", "assets")
    allowed = [a for a in assets if a.get("id") not in blocked]
    if len(allowed) != len(assets):
        log(f"skipping {len(assets) - len(allowed)} blocklisted asset(s)")
    usable = [
        a
        for a in allowed
        if Path(a.get("originalFileName") or "").suffix.lower() in UPLOAD_EXTS
    ]
    skipped = len(allowed) - len(usable)
    if skipped:
        log(f"skipping {skipped} asset(s) in an unsupported format")
    return usable[:PHOTOS_PER_DAY]


def download_original(client: httpx.Client, asset: dict, dest: Path) -> Path:
    with client.stream("GET", f"/api/assets/{asset['id']}/original") as resp:
        resp.raise_for_status()
        suffix = Path(asset.get("originalFileName") or "photo").suffix.lower() or ".jpg"
        target = dest / f"{asset['id']}{suffix}"
        with open(target, "wb") as fh:
            for chunk in resp.iter_bytes():
                fh.write(chunk)
    return target


# -- Skylight ---------------------------------------------------------------


def skylight_album_id(sky: SkylightClient, frame_id: str) -> str:
    albums = as_list(sky.list_albums(frame_id), "albums")
    for album in albums:
        if not isinstance(album, dict):
            continue
        attrs = album.get("attributes") or {}
        title = album.get("title") or attrs.get("title")
        if title == SKYLIGHT_ALBUM_TITLE:
            return str(album.get("id") or attrs.get("id"))
    created = sky.create_album(frame_id, SKYLIGHT_ALBUM_TITLE)
    entries = as_list(created, "albums")
    if not entries:
        raise SystemExit("skylight album creation returned no album")
    created_id = entries[0].get("id") or (entries[0].get("attributes") or {}).get("id")
    log(f"created skylight album {SKYLIGHT_ALBUM_TITLE!r} ({created_id})")
    return str(created_id)


def feed_message_ids(sky: SkylightClient, frame_id: str) -> list[str]:
    """Every message id in the frame's photo feed, newest first."""
    ids: list[str] = []
    page = 1
    while True:
        payload = sky.list_messages(frame_id, page=page)
        entries = as_list(payload, "messages")
        if not entries:
            break
        ids.extend(as_ids(entries))
        meta = payload.get("meta") if isinstance(payload, dict) else None
        num_pages = (meta or {}).get("num_pages") or (meta or {}).get("numPages")
        if not num_pages or page >= int(num_pages):
            break
        page += 1
    return ids


def main() -> int:
    # Strong backoff: Skylight email-verification / lockout handling. Retry the
    # entire run a few times with long, growing delays so a transient lockout or
    # verification prompt is not hammered into a longer ban.
    last_exc: BaseException | None = None
    for attempt in range(1, 4):
        try:
            return _run_once()
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001 - re-run on any runtime failure
            last_exc = exc
            delay = 30 * (2 ** (attempt - 1))
            log(f"run failed ({exc!r}); backing off {delay}s before retry {attempt + 1}/3")
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc

def _run_once() -> int:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    blocked = load_blocklist()
    if blocked:
        log(f"blocklist: {len(blocked)} asset id(s) excluded")

    with immich_client() as immich:
        album_id = find_album_id(immich)
        assets = pick_random_assets(immich, album_id, blocked)
        if not assets:
            raise SystemExit(
                f"no uploadable images found in immich album {IMMICH_ALBUM_NAME!r}"
            )
        log(f"selected {len(assets)} photo(s) from immich album {IMMICH_ALBUM_NAME!r}")
        files = [download_original(immich, asset, WORK_DIR) for asset in assets]

    with SkylightClient.login(SKYLIGHT_EMAIL, SKYLIGHT_PASSWORD) as sky:
        frame_id = SKYLIGHT_FRAME_ID
        target_album = skylight_album_id(sky, frame_id)

        # The feed is newest-first, so a before/after diff identifies our uploads without depending on the upload call's (unverified) response shape.
        seen_before = set(feed_message_ids(sky, frame_id))
        for path in files:
            sky.upload_photo(frame_id, str(path))
            log(f"uploaded {path.name}")
        fresh = [i for i in feed_message_ids(sky, frame_id) if i not in seen_before]

        if not fresh:
            raise SystemExit("skylight accepted no uploads; leaving the album untouched")
        log(f"skylight registered {len(fresh)} new photo(s)")

        previous = as_ids(
            sky.list_album_message_ids(frame_id, target_album), "message_ids", "messages"
        )
        stale = [i for i in previous if i not in set(fresh)]

        sky.add_to_albums(frame_id, [target_album], fresh)
        if stale:
            sky.remove_from_albums(frame_id, [target_album], stale)
            sky.delete_messages(frame_id, stale)
            log(f"removed {len(stale)} previous photo(s)")

    log(f"done: {len(files)} photo(s) now in skylight album {SKYLIGHT_ALBUM_TITLE!r}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.HTTPError as exc:
        print(f"http error: {exc}", file=sys.stderr)
        sys.exit(1)
