"""Saving and loading complete copies of what a controller stores.

A backup is a folder holding each block as raw bytes (`*.bin`, the copy
restores are made from), the same block decoded (`*.json`, for reading)
and a small `manifest.json`.
"""

from __future__ import annotations

import json
import os
import time

from . import profile as codec
from . import protocol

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


def save(root: str, serial: str, blocks: dict[int, bytes], details: dict, note: str = "") -> str:
    """Write a backup folder for `blocks` ({block number: raw bytes}); returns its path."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(root, serial or "unknown", stamp)
    suffix = 1
    while os.path.exists(folder):
        suffix += 1
        folder = os.path.join(root, serial or "unknown", f"{stamp}-{suffix}")
    os.makedirs(folder)
    manifest = dict(details)
    manifest.update({"taken": stamp, "serial": serial, "note": note, "blocks": {}})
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
            "decodes_exactly": encode_block(block, settings) == raw,
        }
    with open(os.path.join(folder, "manifest.json"), "w") as handle:
        json.dump(manifest, handle, indent=1)
    return folder


def load(folder: str) -> dict[int, bytes]:
    """The raw blocks held in a backup folder, checked for length."""
    blocks = {}
    for block in ALL_BLOCKS:
        path = os.path.join(folder, protocol.BLOCK_NAMES[block] + ".bin")
        if not os.path.exists(path):
            continue
        with open(path, "rb") as handle:
            raw = handle.read()
        if len(raw) != protocol.block_length(block):
            raise ValueError(f"{path} is {len(raw)} bytes, expected {protocol.block_length(block)}")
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
        for stamp in sorted(os.listdir(device_dir)):
            manifest_path = os.path.join(device_dir, stamp, "manifest.json")
            try:
                with open(manifest_path) as handle:
                    manifest = json.load(handle)
            except (OSError, ValueError):
                continue
            manifest["folder"] = os.path.join(device_dir, stamp)
            manifest["id"] = f"{device}/{stamp}"
            found.append(manifest)
    found.sort(key=lambda m: m.get("taken", ""), reverse=True)
    return found
