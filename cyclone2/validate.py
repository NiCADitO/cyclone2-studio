"""Checks on settings before they are written to the controller.

The encoder already guarantees every field fits in its byte and the block
has the right length. These checks add the rules the firmware expects
between fields, so a slip in the user interface cannot store nonsense.
"""

from __future__ import annotations

import re

from . import keycodes
from . import profile as codec
from .protocol import LIGHT_BLOCK

_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _byte(value, what: str, low: int = 0, high: int = 255) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} must be a whole number")
    if not low <= value <= high:
        raise ValueError(f"{what} must be between {low} and {high}")


def _flag(value, what: str) -> None:
    _byte(value, what, 0, 1)


def _key(name, what: str) -> None:
    if not isinstance(name, str):
        raise ValueError(f"{what} must be a key name")
    try:
        keycodes.code_of(name)
    except (KeyError, ValueError):
        raise ValueError(f"{what}: unknown key '{name}'") from None


def _deadzone(zone: dict, what: str) -> None:
    _flag(zone["on"], f"{what} dead zone switch")
    for field in ("start", "end", "anti_start", "anti_end"):
        _byte(zone[field], f"{what} dead zone {field}", 0, 100)
    if zone["start"] >= zone["end"]:
        raise ValueError(f"{what}: the dead zone must start below where it ends")
    if zone["anti_start"] >= zone["anti_end"]:
        raise ValueError(f"{what}: the output range must start below where it ends")


def _curve(curve: dict, what: str) -> None:
    _flag(curve["on"], f"{what} curve switch")
    _byte(curve["type"], f"{what} curve type")
    _byte(curve["curvature"], f"{what} curvature")
    points = curve["points"]
    if len(points) != 5 or any(len(point) != 2 for point in points):
        raise ValueError(f"{what}: a curve has exactly five points")
    for x, y in points:
        _byte(x, f"{what} curve point")
        _byte(y, f"{what} curve point")
    if curve["on"]:
        xs = [x for x, _y in points]
        if xs != sorted(xs):
            raise ValueError(f"{what}: curve points must run left to right")


def _targets(item: dict, what: str) -> None:
    _flag(item["map_on"], f"{what} mapping switch")
    if len(item["targets"]) != 3:
        raise ValueError(f"{what}: a mapping has three slots")
    for name in item["targets"]:
        _key(name, what)


def _turbo(item: dict, what: str) -> None:
    _flag(item["turbo_on"], f"{what} turbo switch")
    _byte(item["turbo_speed"], f"{what} turbo speed")


def _output(output: dict, what: str) -> None:
    for field in ("on", "flip_x", "flip_y"):
        _flag(output[field], f"{what} {field}")
    for field in ("axis_ratio", "mouse_dpi", "cross"):
        _byte(output[field], f"{what} {field}")
    _byte(output["target"], f"{what} output", 0, 4)
    for direction in ("up", "down", "left", "right", "outer"):
        _key(output[direction], f"{what} {direction}")


def check_profile(settings: dict) -> None:
    if not isinstance(settings.get("name"), str):
        raise ValueError("the profile name must be text")
    general = settings["general"]
    for motor, level in general["motors"].items():
        _byte(level, f"{motor} motor strength", 0, 100)
    for field in ("shift_on", "dpad_diagonal_lock", "swap_abxy_xinput", "swap_abxy_switch"):
        _flag(general[field], field)
    _byte(general["polling_rate_step"], "polling rate")
    if len(bytes.fromhex(general["reserved"])) != codec.GENERAL_LEN - 15:
        raise ValueError("general settings: reserved area has the wrong size")

    for name in codec.SIMPLE_BUTTONS:
        button = settings["buttons"][name]
        _turbo(button, name)
        _targets(button, name)
        _flag(button["toggle"], f"{name} toggle")

    for name in codec.PADDLES:
        paddle = settings["paddles"][name]
        _turbo(paddle, name)
        _targets(paddle, name)
        _flag(paddle["toggle"], f"{name} toggle")
        macro = paddle["macro"]
        _byte(macro["flags"], f"{name} macro options", 0, 7)
        _byte(macro["loop_ms"], f"{name} macro loop time", 0, 65535)
        _byte(macro["step_count"], f"{name} macro length", 0, codec.MACRO_STEPS)
        if len(macro["steps"]) != codec.MACRO_STEPS:
            raise ValueError(f"{name}: a macro has {codec.MACRO_STEPS} step slots")
        for index, step in enumerate(macro["steps"]):
            _key(step["key"], f"{name} macro step {index + 1}")
            _byte(step["hold_ms"], f"{name} macro hold time", 0, 65535)
            if index < codec.MACRO_STEPS - 1:
                _byte(step["delay_ms"], f"{name} macro delay", 0, 65535)

    for name in codec.TRIGGERS:
        trigger = settings["triggers"][name]
        _turbo(trigger, name)
        _targets(trigger, name)
        _flag(trigger["toggle"], f"{name} toggle")
        _deadzone(trigger["deadzone"], name)
        hair = trigger["hair_trigger"]
        _byte(hair["status"], f"{name} hair trigger mode")
        _byte(hair["start"], f"{name} hair trigger start", 0, 100)
        _byte(hair["end"], f"{name} hair trigger end", 0, 100)
        _curve(trigger["curve"], name)

    for name in codec.STICKS:
        stick = settings["sticks"][name]
        what = f"{name} stick"
        _flag(stick["on"], f"{what} switch")
        _flag(stick["raw"], f"{what} raw mode")
        _deadzone(stick["deadzone"], what)
        _curve(stick["curve"], what)
        _output(stick["output"], what)

    for name in codec.MOTIONS:
        motion = settings["motion"][name]
        what = f"motion {name}"
        _byte(motion["behaviour"], f"{what} behaviour")
        _key(motion["trigger_key"], f"{what} trigger key")
        _byte(motion["axes"], f"{what} axes", 0, 3)
        _deadzone(motion["deadzone"], what)
        _curve(motion["curve"], what)
        _output(motion["output"], what)


def check_light(settings: dict) -> None:
    _byte(settings["active_slot"], "active lighting slot", 0, codec.LIGHT_SLOTS - 1)
    if len(settings["slots"]) != codec.LIGHT_SLOTS:
        raise ValueError(f"lighting has {codec.LIGHT_SLOTS} slots")
    for number, slot in enumerate(settings["slots"], start=1):
        what = f"lighting slot {number}"
        _byte(slot["keyframes"], f"{what} keyframes", 0, codec.LIGHT_FRAMES)
        _byte(slot["effect_count"], f"{what} effect count")
        _byte(slot["speed_raw"], f"{what} speed", 0, codec.LIGHT_SPEED_MAX)
        _byte(slot["brightness"], f"{what} brightness", 0, 100)
        if len(slot["frames"]) != codec.LIGHT_FRAMES:
            raise ValueError(f"{what} has {codec.LIGHT_FRAMES} frames")
        for frame in slot["frames"]:
            for zone in codec.LIGHT_ZONES:
                if not _COLOUR.match(str(frame[zone])):
                    raise ValueError(f"{what}: '{frame[zone]}' is not a colour")
    _flag(settings["audio_reactive"], "audio reactive")
    _byte(settings["user_effect"], "effect")
    if not _COLOUR.match(str(settings["profile_led"])):
        raise ValueError("profile light colour is not a colour")
    _flag(settings["raise_to_wake"], "raise to wake")
    _byte(settings["standby_minutes"], "standby time")
    if len(bytes.fromhex(settings["reserved"])) != 7:
        raise ValueError("lighting: reserved area has the wrong size")


def check_block(block: int, settings: dict) -> None:
    """Raise ValueError (or KeyError for a missing field) if settings are unusable."""
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    if block == LIGHT_BLOCK:
        check_light(settings)
    else:
        check_profile(settings)
