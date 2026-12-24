"""Saving and loading complete copies of what a controller stores.

A backup is a folder holding each block as raw bytes (`*.bin`, the copy
restores are made from), the same block decoded (`*.json`, for reading)
and a small `manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time

from . import profile as codec
from . import protocol

FIRST_NOTE = "Automatic: first time this controller was seen"  # how the first backup is known, so never reword it

ALL_BLOCKS = (*protocol.PROFILE_SLOTS, protocol.SHIFT_BLOCK, protocol.LIGHT_BLOCK)


def default_root() -> str:
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(data_home, "cyclone2-studio", "backups")


def decode_block(block: int, raw: bytes) -> dict:
    if block == protocol.LIGHT_BLOCK:
        return codec.decode_light(raw)
    return codec.decode_profile(raw)


def encode_block(block: int, settings: dict) -> bytes:
    if block == protocol.LIGHT_BLOCK:
        return codec.encode_light(settings)
    return codec.encode_profile(settings)


def save(root: str, serial: str, blocks: dict[int, bytes], details: dict, note: str = "", automatic: bool = False) -> str:
    """Write a backup folder for `blocks` ({block number: raw bytes}); returns its path.

    `automatic` marks a backup the app took by itself; only those are ever tidied away (see `prune`).
    """
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(root, serial or "unknown", stamp)
    suffix = 1
    while os.path.exists(folder):
        suffix += 1
        folder = os.path.join(root, serial or "unknown", f"{stamp}-{suffix}")
    os.makedirs(folder)  # outside the try: if it is somehow there already, it is not ours to remove
    try:
        manifest = dict(details)
        manifest.update({"taken": stamp, "serial": serial, "note": note, "automatic": automatic, "blocks": {}})
        for block, raw in blocks.items():
            name = protocol.BLOCK_NAMES[block]
            with open(os.path.join(folder, name + ".bin"), "wb") as handle:
                handle.write(raw)
            settings = decode_block(block, raw)
            with open(os.path.join(folder, name + ".json"), "w") as handle:
                json.dump(settings, handle, indent=1)
            manifest["blocks"][name] = {
                "block": block,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "decodes_exactly": encode_block(block, settings) == raw,
            }
        with open(os.path.join(folder, "manifest.json"), "w") as handle:
            json.dump(manifest, handle, indent=1)
    except BaseException:  # a full disk, for one: half a backup is no use, and takes up room
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def _manifest(folder: str) -> dict | None:
    """What a backup's manifest says, or None if the folder holds no usable one."""
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(manifest, dict):
        return None
    for key in ("firmware", "blocks"):
        if not isinstance(manifest.get(key), dict):
            manifest[key] = {}
    manifest["taken"] = str(manifest.get("taken") or "")
    return manifest


def load(folder: str) -> dict[int, bytes]:
    """The raw blocks held in a backup folder. ValueError if one is missing or damaged.

    Backups from before December 24, 2026 have no checksum, so for those only the length is checked. Their readable copy
    is no help: what its fields are called has changed since the first ones were made.
    """
    listed = (_manifest(folder) or {}).get("blocks", {})
    blocks = {}
    for block in ALL_BLOCKS:
        name = protocol.BLOCK_NAMES[block]
        path = os.path.join(folder, name + ".bin")
        if not os.path.exists(path):
            if name in listed:
                raise ValueError(f"the file {name}.bin is missing")
            continue
        with open(path, "rb") as handle:
            raw = handle.read()
        if len(raw) != protocol.block_length(block):
            raise ValueError(f"{path} is {len(raw)} bytes, expected {protocol.block_length(block)}")
        checksum = listed[name].get("sha256") if isinstance(listed.get(name), dict) else None
        if checksum and hashlib.sha256(raw).hexdigest() != checksum:
            raise ValueError(f"it is damaged: {name} is not what was saved")
        blocks[block] = raw
    return blocks


def list_all(root: str, serial: str | None = None) -> list[dict]:
    """Backups under `root`, newest first, as manifest dicts with a 'folder' key."""
    found = []
    if not os.path.isdir(root):
        return found
    for device in sorted(os.listdir(root)):
        if serial and device != serial:
            continue
        device_dir = os.path.join(root, device)
        if not os.path.isdir(device_dir):
            continue
        for stamp in os.listdir(device_dir):
            manifest = _manifest(os.path.join(device_dir, stamp))
            if manifest is None:
                continue
            manifest["folder"] = os.path.join(device_dir, stamp)
            manifest["id"] = f"{device}/{stamp}"
            found.append(manifest)
    found.sort(key=_age_order, reverse=True)
    return found


def is_automatic(manifest: dict) -> bool:
    """Whether the app took this backup by itself (as opposed to the user asking for it)."""
    if "automatic" in manifest:
        return bool(manifest["automatic"])
    return str(manifest.get("note", "")).startswith("Automatic:")  # backups from before the mark existed


def _age_order(entry: dict) -> tuple:
    """Sort key, oldest first: when it was taken, then the N of a folder named `date-time-N`, the Nth in one second."""
    name = os.path.basename(entry["folder"])
    extra = name[len(entry["taken"]) + 1 :] if entry["taken"] and name.startswith(entry["taken"] + "-") else ""
    return (entry["taken"], int(extra) if extra.isdecimal() else 1, name)


def prune(root: str, serial: str, keep: int) -> list[str]:
    """Delete one controller's oldest automatic backups, keeping the newest `keep`. Returns the folders removed.

    Never removed: backups the user made, and the controller's very first
    backup, which holds its settings from before this app changed anything.
    """
    entries = sorted(list_all(root, serial), key=_age_order)
    # The first one is known by its note as well: after a session with the clock behind, it is no longer the oldest.
    automatic = [entry for entry in entries[1:] if is_automatic(entry) and entry.get("note") != FIRST_NOTE]
    removed = []
    for entry in automatic[: max(0, len(automatic) - keep)]:
        folder = entry["folder"]
        if os.path.islink(folder):
            continue
        os.remove(os.path.join(folder, "manifest.json"))  # first, so a half-deleted backup is never offered for restoring
        shutil.rmtree(folder)
        removed.append(folder)
    return removed
