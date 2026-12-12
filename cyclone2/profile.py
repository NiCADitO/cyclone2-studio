"""Turning the controller's stored blocks into readable settings and back.

`decode_profile` / `encode_profile` handle the 680-byte profile block and
`decode_light` / `encode_light` the 635-byte lighting block. Decoding then
encoding always gives back the identical bytes: fields we do not interpret
are carried along as `reserved`, so nothing is lost on a round trip.
"""

from __future__ import annotations

from . import keycodes
from .protocol import LIGHT_BLOCK_LEN, PROFILE_BLOCK_LEN

NAME_LEN = 32
GENERAL_LEN = 32
BUTTON_LEN = 7
PADDLE_LEN = 159
TRIGGER_LEN = 28
STICK_LEN = 32
MOTION_LEN = 33
MACRO_STEPS = 30

SIMPLE_BUTTONS = (
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT",
    "LB", "RB", "LS", "RS",
    "A", "B", "X", "Y",
    "HOME", "VIEW", "MENU", "CAPTURE",
)
PADDLES = ("L4", "R4")
TRIGGERS = ("LT", "RT")
STICKS = ("left", "right")
MOTIONS = ("aim", "tilt")

STICK_OUTPUTS = {1: "left_stick", 2: "right_stick", 3: "wheel", 4: "mouse"}

LIGHT_SLOTS = 5
LIGHT_SLOT_LEN = 124
LIGHT_FRAMES = 8
# Order of the five colours inside a stored frame (the live state report uses
# a different order, see protocol.decode_state).
LIGHT_ZONES = ("lower_left", "lower_right", "upper_left", "home", "upper_right")
LIGHT_TAIL_LEN = 14
LIGHT_SPEED_MAX = 20


class _Reader:
    def __init__(self, data: bytes):
        self.data = bytes(data)
        self.pos = 0

    def byte(self) -> int:
        value = self.data[self.pos]
        self.pos += 1
        return value

    def take(self, count: int) -> bytes:
        value = self.data[self.pos : self.pos + count]
        self.pos += count
        return value

    def u16(self) -> int:
        high, low = self.byte(), self.byte()
        return (high << 8) | low


def _u16(value: int) -> bytes:
    return bytes(((value >> 8) & 0xFF, value & 0xFF))


def _key(code: int) -> str:
    return keycodes.name_of(code)


def _code(name: str) -> int:
    return keycodes.code_of(name)


# ---- shared pieces ----------------------------------------------------------


def _read_mapping(r: _Reader) -> dict:
    turbo_on, turbo_speed = r.byte(), r.byte()
    return {"turbo_on": turbo_on, "turbo_speed": turbo_speed}


def _read_targets(r: _Reader) -> dict:
    return {"map_on": r.byte(), "targets": [_key(r.byte()) for _ in range(3)]}


def _write_targets(item: dict) -> bytes:
    return bytes([item["map_on"]] + [_code(name) for name in item["targets"]])


def _read_deadzone(r: _Reader) -> dict:
    return {
        "on": r.byte(),
        "start": r.byte(),
        "end": r.byte(),
        "anti_start": r.byte(),
        "anti_end": r.byte(),
    }


def _write_deadzone(d: dict) -> bytes:
    return bytes((d["on"], d["start"], d["end"], d["anti_start"], d["anti_end"]))


def _read_curve(r: _Reader) -> dict:
    curve = {"on": r.byte(), "type": r.byte(), "curvature": r.byte()}
    curve["points"] = [[r.byte(), r.byte()] for _ in range(5)]
    return curve


def _write_curve(c: dict) -> bytes:
    out = bytearray((c["on"], c["type"], c["curvature"]))
    for x, y in c["points"]:
        out += bytes((x, y))
    return bytes(out)


def _read_output(r: _Reader) -> dict:
    out = {
        "on": r.byte(),
        "flip_x": r.byte(),
        "flip_y": r.byte(),
        "axis_ratio": r.byte(),
        "mouse_dpi": r.byte(),
        "target": r.byte(),
        "cross": r.byte(),
    }
    for direction in ("up", "down", "left", "right", "outer"):
        out[direction] = _key(r.byte())
    return out


def _write_output(o: dict) -> bytes:
    out = bytearray(
        (o["on"], o["flip_x"], o["flip_y"], o["axis_ratio"], o["mouse_dpi"], o["target"], o["cross"])
    )
    for direction in ("up", "down", "left", "right", "outer"):
        out.append(_code(o[direction]))
    return bytes(out)


# ---- profile block ----------------------------------------------------------


def _read_general(r: _Reader) -> dict:
    raw = r.take(GENERAL_LEN)
    return {
        "motors": {"left": raw[0], "right": raw[1], "left_trigger": raw[2], "right_trigger": raw[3]},
        "audio": {
            "on": raw[4],
            "volume": raw[5],
            "mixer": raw[6],
            "mic_mute": raw[7],
            "mic_sensitivity": raw[8],
        },
        "shift_on": raw[9],
        "shift_key": raw[10],
        "dpad_diagonal_lock": raw[11],
        "swap_abxy_xinput": raw[12],
        "swap_abxy_switch": raw[13],
        "polling_rate_step": raw[14],
        "reserved": raw[15:].hex(),
    }


def _write_general(g: dict) -> bytes:
    m, a = g["motors"], g["audio"]
    head = bytes(
        (
            m["left"], m["right"], m["left_trigger"], m["right_trigger"],
            a["on"], a["volume"], a["mixer"], a["mic_mute"], a["mic_sensitivity"],
            g["shift_on"], g["shift_key"], g["dpad_diagonal_lock"],
            g["swap_abxy_xinput"], g["swap_abxy_switch"], g["polling_rate_step"],
        )
    )
    return head + bytes.fromhex(g["reserved"])


def _read_button(r: _Reader) -> dict:
    item = _read_mapping(r)
    item.update(_read_targets(r))
    item["toggle"] = r.byte()
    return item


def _write_button(b: dict) -> bytes:
    return bytes((b["turbo_on"], b["turbo_speed"])) + _write_targets(b) + bytes((b["toggle"],))


def _read_paddle(r: _Reader) -> dict:
    item = _read_button(r)
    flags = r.byte()
    macro = {"flags": flags, "loop_ms": r.u16(), "step_count": r.byte(), "steps": []}
    for index in range(MACRO_STEPS):
        step = {"key": _key(r.byte()), "hold_ms": r.u16()}
        if index < MACRO_STEPS - 1:  # the final step has no room for a delay
            step["delay_ms"] = r.u16()
        macro["steps"].append(step)
    item["macro"] = macro
    return item


def _write_paddle(p: dict) -> bytes:
    macro = p["macro"]
    out = bytearray(_write_button(p))
    out.append(macro["flags"])
    out += _u16(macro["loop_ms"])
    out.append(macro["step_count"])
    for index, step in enumerate(macro["steps"]):
        out.append(_code(step["key"]))
        out += _u16(step["hold_ms"])
        if index < MACRO_STEPS - 1:
            out += _u16(step["delay_ms"])
    return bytes(out)


def _read_trigger(r: _Reader) -> dict:
    item = _read_mapping(r)
    item["deadzone"] = _read_deadzone(r)
    item.update(_read_targets(r))
    item["toggle"] = r.byte()
    item["hair_trigger"] = {"status": r.byte(), "start": r.byte(), "end": r.byte()}
    item["curve"] = _read_curve(r)
    return item


def _write_trigger(t: dict) -> bytes:
    hair = t["hair_trigger"]
    return (
        bytes((t["turbo_on"], t["turbo_speed"]))
        + _write_deadzone(t["deadzone"])
        + _write_targets(t)
        + bytes((t["toggle"], hair["status"], hair["start"], hair["end"]))
        + _write_curve(t["curve"])
    )


def _read_stick(r: _Reader) -> dict:
    return {
        "on": r.byte(),
        "raw": r.byte(),
        "deadzone": _read_deadzone(r),
        "curve": _read_curve(r),
        "output": _read_output(r),
    }


def _write_stick(s: dict) -> bytes:
    return (
        bytes((s["on"], s["raw"]))
        + _write_deadzone(s["deadzone"])
        + _write_curve(s["curve"])
        + _write_output(s["output"])
    )


def _read_motion(r: _Reader) -> dict:
    return {
        "behaviour": r.byte(),
        "trigger_key": _key(r.byte()),
        "axes": r.byte(),
        "deadzone": _read_deadzone(r),
        "curve": _read_curve(r),
        "output": _read_output(r),
    }


def _write_motion(m: dict) -> bytes:
    return (
        bytes((m["behaviour"], _code(m["trigger_key"]), m["axes"]))
        + _write_deadzone(m["deadzone"])
        + _write_curve(m["curve"])
        + _write_output(m["output"])
    )


def decode_profile(data: bytes) -> dict:
    """Readable settings from a 680-byte profile block."""
    if len(data) != PROFILE_BLOCK_LEN:
        raise ValueError(f"profile block must be {PROFILE_BLOCK_LEN} bytes, got {len(data)}")
    r = _Reader(data)
    name_raw = r.take(NAME_LEN)
    profile = {
        "name": name_raw.split(b"\0", 1)[0].decode("utf-8", errors="replace"),
        "name_raw": name_raw.hex(),
        "general": _read_general(r),
        "buttons": {button: _read_button(r) for button in SIMPLE_BUTTONS},
        "paddles": {paddle: _read_paddle(r) for paddle in PADDLES},
        "triggers": {trigger: _read_trigger(r) for trigger in TRIGGERS},
        "sticks": {stick: _read_stick(r) for stick in STICKS},
        "motion": {motion: _read_motion(r) for motion in MOTIONS},
    }
    assert r.pos == PROFILE_BLOCK_LEN
    return profile


def encode_name(name: str) -> bytes:
    """A profile name as the controller stores it (UTF-8, at most 31 bytes)."""
    raw = name.encode("utf-8")[: NAME_LEN - 1]
    # do not cut a multi-byte character in half
    while raw and (raw[-1] & 0xC0) == 0x80:
        raw = raw[:-1]
    if raw and raw[-1] >= 0xC0:
        raw = raw[:-1]
    return raw.ljust(NAME_LEN, b"\0")


def encode_profile(profile: dict) -> bytes:
    """The 680-byte block for settings produced by decode_profile()."""
    name_raw = bytes.fromhex(profile["name_raw"])
    stored_name = name_raw.split(b"\0", 1)[0].decode("utf-8", errors="replace")
    if profile["name"] != stored_name:
        name_raw = encode_name(profile["name"])
    out = bytearray(name_raw)
    out += _write_general(profile["general"])
    for button in SIMPLE_BUTTONS:
        out += _write_button(profile["buttons"][button])
    for paddle in PADDLES:
        out += _write_paddle(profile["paddles"][paddle])
    for trigger in TRIGGERS:
        out += _write_trigger(profile["triggers"][trigger])
    for stick in STICKS:
        out += _write_stick(profile["sticks"][stick])
    for motion in MOTIONS:
        out += _write_motion(profile["motion"][motion])
    if len(out) != PROFILE_BLOCK_LEN:
        raise ValueError(f"encoded profile is {len(out)} bytes, expected {PROFILE_BLOCK_LEN}")
    return bytes(out)


# ---- lighting block ---------------------------------------------------------


def decode_light(data: bytes) -> dict:
    """Readable settings from the 635-byte lighting block."""
    if len(data) != LIGHT_BLOCK_LEN:
        raise ValueError(f"lighting block must be {LIGHT_BLOCK_LEN} bytes, got {len(data)}")
    r = _Reader(data)
    light = {"active_slot": r.byte(), "slots": []}
    for _ in range(LIGHT_SLOTS):
        slot = {
            "keyframes": r.byte(),
            "effect_count": r.byte(),
            "speed_raw": r.byte(),
            "brightness": r.byte(),
            "frames": [],
        }
        for _frame in range(LIGHT_FRAMES):
            slot["frames"].append({zone: "#" + r.take(3).hex() for zone in LIGHT_ZONES})
        light["slots"].append(slot)
    tail = r.take(LIGHT_TAIL_LEN)
    light.update(
        {
            "audio_reactive": tail[0],
            "user_effect": tail[1],
            "profile_led": "#" + tail[2:5].hex(),
            "raise_to_wake": tail[5],
            "standby_minutes": tail[6],
            "reserved": tail[7:].hex(),
        }
    )
    assert r.pos == LIGHT_BLOCK_LEN
    return light


def encode_light(light: dict) -> bytes:
    """The 635-byte block for settings produced by decode_light()."""
    out = bytearray((light["active_slot"],))
    for slot in light["slots"]:
        out += bytes((slot["keyframes"], slot["effect_count"], slot["speed_raw"], slot["brightness"]))
        for frame in slot["frames"]:
            for zone in LIGHT_ZONES:
                out += bytes.fromhex(frame[zone].lstrip("#"))
    out += bytes((light["audio_reactive"], light["user_effect"]))
    out += bytes.fromhex(light["profile_led"].lstrip("#"))
    out += bytes((light["raise_to_wake"], light["standby_minutes"]))
    out += bytes.fromhex(light["reserved"])
    if len(out) != LIGHT_BLOCK_LEN:
        raise ValueError(f"encoded lighting block is {len(out)} bytes, expected {LIGHT_BLOCK_LEN}")
    return bytes(out)


def speed_from_raw(raw: int) -> int:
    """Animation speed 0 (slowest) to 20 as shown to the user."""
    return max(0, LIGHT_SPEED_MAX - min(raw, LIGHT_SPEED_MAX))


def speed_to_raw(speed: int) -> int:
    return max(0, min(LIGHT_SPEED_MAX, LIGHT_SPEED_MAX - speed))
