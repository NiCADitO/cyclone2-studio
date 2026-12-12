"""Factory settings, for "reset to default".

The profile default is rebuilt field by field and matches, byte for byte,
what an untouched Cyclone 2 (firmware 3.3.3) holds in all four profiles.
The lighting default is the block that same unit shipped with.
"""

from __future__ import annotations

import base64

from . import profile as codec
from .protocol import LIGHT_BLOCK_LEN, PROFILE_BLOCK_LEN

DEFAULT_TURBO_SPEED = 10
DEFAULT_MOTOR = 75
DEFAULT_POLLING_STEP = 2

STICK_DEADZONE = {"on": 1, "start": 10, "end": 100, "anti_start": 0, "anti_end": 100}
TRIGGER_DEADZONE = {"on": 1, "start": 5, "end": 95, "anti_start": 0, "anti_end": 100}
HAIR_TRIGGER = {"status": 1, "start": 10, "end": 90}


def default_profile() -> dict:
    """Factory profile settings in the shape decode_profile() produces."""
    settings = codec.decode_profile(bytes(PROFILE_BLOCK_LEN))
    general = settings["general"]
    general["motors"]["left"] = DEFAULT_MOTOR
    general["motors"]["right"] = DEFAULT_MOTOR
    general["polling_rate_step"] = DEFAULT_POLLING_STEP
    for button in settings["buttons"].values():
        button["turbo_speed"] = DEFAULT_TURBO_SPEED
    for name, paddle in settings["paddles"].items():
        paddle["turbo_speed"] = DEFAULT_TURBO_SPEED
        paddle["map_on"] = 1
        paddle["targets"] = [name, "", ""]
    for trigger in settings["triggers"].values():
        trigger["turbo_speed"] = DEFAULT_TURBO_SPEED
        trigger["deadzone"] = dict(TRIGGER_DEADZONE)
        trigger["hair_trigger"] = dict(HAIR_TRIGGER)
    for stick in settings["sticks"].values():
        stick["on"] = 1
        stick["deadzone"] = dict(STICK_DEADZONE)
    for motion in settings["motion"].values():
        motion["deadzone"] = dict(STICK_DEADZONE)
    return settings


def default_profile_bytes() -> bytes:
    return codec.encode_profile(default_profile())


BUTTON_FIELDS = ("turbo_on", "turbo_speed", "map_on", "targets", "toggle")


def reset_buttons(raw: bytes) -> bytes:
    """The profile or Shift block `raw` with every button assignment back to factory.

    Only what the Buttons page edits is replaced: remaps, turbo, toggle and the
    paddles' macros. Everything else in the block, the triggers' tuning included,
    is kept exactly as it is.
    """
    settings = codec.decode_profile(raw)
    fresh = default_profile()
    for group in ("buttons", "paddles", "triggers"):
        for name, item in settings[group].items():
            for field in BUTTON_FIELDS:
                item[field] = fresh[group][name][field]
            if "macro" in item:
                item["macro"] = fresh[group][name]["macro"]
    return codec.encode_profile(settings)


_FACTORY_LIGHT = (
    "AAIFE2T/AAD/AAAAAAD/////////KgD/KgAAAAD///////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFBQNkAP8A//8AAAD//wAA/wAAAAD/AP+A"
    "/wAA/4AA//8AgACAAAD//4D///8AAP8A/wAA/wAAgIAAFP8BAAD//wAAgIAAAIAAAA///wCAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgUPZIAA/4AA//8AAACA/wDI/wAAAID/AID/AAAAAACA/wAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEF"
    "CmQAQP//BQAAs///////BQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFBQNk/wAAAP8A////AP//AAD/AP8AAAD//wAA"
    "////AP//AAD/AP//AP8A/wAA////AP//////AAD/AP8A/wAA/////wAAAP//AAD/AP8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///8BCgAAAAAAAAA="
)


def default_light_bytes(fallback: bytes | None = None) -> bytes:
    """Factory lighting block. `fallback` is used if the built-in copy is unusable."""
    try:
        raw = base64.b64decode(_FACTORY_LIGHT)
    except ValueError:
        raw = b""
    if len(raw) == LIGHT_BLOCK_LEN:
        return raw
    if fallback is not None and len(fallback) == LIGHT_BLOCK_LEN:
        return fallback
    raise ValueError("no usable factory lighting block")
