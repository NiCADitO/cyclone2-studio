"""Command payloads and reply decoding. See docs/PROTOCOL.md.

Payloads here start at the command byte; the transport adds the report ID.
Replies are whole reports, so reply[0] is the report ID and reply[1] the
command.
"""

from __future__ import annotations

CHUNK = 58  # most profile bytes one packet can carry

# Blocks the controller stores, addressed by "profile number".
PROFILE_SLOTS = (1, 2, 3, 4)
SHIFT_BLOCK = 5
LIGHT_BLOCK = 0x20
ACTIVE_PROFILE_MARKER = 0x30

PROFILE_BLOCK_LEN = 680
LIGHT_BLOCK_LEN = 635

BLOCK_NAMES = {1: "profile1", 2: "profile2", 3: "profile3", 4: "profile4", SHIFT_BLOCK: "shift", LIGHT_BLOCK: "light"}

CMD_ENTER_CONFIG = 0x01
CMD_EXIT_CONFIG = 0x02
CMD_WRITE = 0x03
CMD_READ = 0x04
CMD_READ_REPLY = 0x05
CMD_ACK = 0x06
CMD_SWITCH_PROFILE = 0x07
CMD_COMMIT = 0x08
CMD_FW_VERSION = 0x09
CMD_FW_VERSION_REPLY = 0x0A
CMD_CURRENT_PROFILE = 0x0B
CMD_CURRENT_PROFILE_REPLY = 0x0C
CMD_RGB = 0x0D
CMD_RGB_REPLY = 0x0E
CMD_PROFILE_CHANGED = 0x0F
CMD_REFRESH = 0x10
CMD_REFRESH_REPLY = 0x11
CMD_MACRO_RECORD = 0x16
CMD_VIBRATE = 0x20
CMD_HEARTBEAT = 0xF2
CMD_CALIBRATION = 0xFD

# Deliberately not implemented: 0x17 ("quick update") and 0xFC (reboot into
# the firmware bootloader). Nothing in this project sends them.
FORBIDDEN_COMMANDS = frozenset((0x17, 0xFC))


def block_length(block: int) -> int:
    return LIGHT_BLOCK_LEN if block == LIGHT_BLOCK else PROFILE_BLOCK_LEN


def chunks(total: int, start: int = 0):
    """Split a span into (offset, length) pieces that fit in one packet."""
    offset = start
    end = start + total
    while offset < end:
        length = min(CHUNK, end - offset)
        yield offset, length
        offset += length


def heartbeat(test_mode: bool = False) -> bytes:
    return bytes((CMD_HEARTBEAT, 1 if test_mode else 0))


def read_firmware_version() -> bytes:
    return bytes((CMD_FW_VERSION,))


def read_current_profile() -> bytes:
    return bytes((CMD_CURRENT_PROFILE,))


def read_span(block: int, offset: int, length: int) -> bytes:
    if not 0 < length <= CHUNK:
        raise ValueError("length must be 1..58")
    return bytes((CMD_READ, block, offset >> 8, offset & 0xFF, length))


def write_span(block: int, offset: int, data: bytes) -> bytes:
    if not 0 < len(data) <= CHUNK:
        raise ValueError("data must be 1..58 bytes")
    return bytes((CMD_WRITE, block, offset >> 8, offset & 0xFF, len(data))) + bytes(data)


def switch_profile(slot: int) -> bytes:
    if slot not in PROFILE_SLOTS:
        raise ValueError("profile slot must be 1..4")
    return bytes((CMD_SWITCH_PROFILE, slot))


def vibrate(left: int, right: int) -> bytes:
    return bytes((CMD_VIBRATE, 0x66, 0x55, left & 0xFF, right & 0xFF))


def read_rgb() -> bytes:
    return bytes((CMD_RGB,))


def light_preview(playing: bool, frame: int = 0) -> bytes:
    """Run the light animation, or hold it on one keyframe (1-based) while editing."""
    return bytes((CMD_RGB, 1 if playing else 0, frame & 0xFF))


def macro_record(paddle: int, state: int) -> bytes:
    """Macro recording on a back paddle (1 = L4, 2 = R4): 1 start, 2 finish, 0 cancel."""
    if paddle not in (1, 2) or state not in (0, 1, 2):
        raise ValueError("paddle must be 1 or 2 and state 0, 1 or 2")
    return bytes((CMD_MACRO_RECORD, paddle, state))


# ---- replies ---------------------------------------------------------------


def command_of(report: bytes) -> int:
    return report[1]


def is_busy_ack(report: bytes) -> bool:
    return report[1] == CMD_ACK and report[2] == 1


def span_of(report: bytes) -> tuple[int, int, int, bytes]:
    """(block, offset, length, data) from a read or refresh reply."""
    block = report[2]
    offset = (report[3] << 8) | report[4]
    length = report[5]
    return block, offset, length, bytes(report[6 : 6 + length])


def _version_text(raw: bytes) -> str:
    digits = "".join(chr(b) for b in raw if 0x20 < b < 0x7F)
    return ".".join(digits)


def firmware_versions(report: bytes) -> dict:
    """Controller and dongle firmware as dotted strings ('' when absent)."""
    return {
        "controller": _version_text(report[4:9]),
        "dongle": _version_text(report[12:17]),
    }


_PHYSICAL_BLOCK = 53  # where the second, unprocessed copy of the inputs starts


def _decode_inputs(block: bytes, extras: bool) -> dict:
    """One 10-byte input block: [flags, LX, LY, RX, RY, hat+face, buttons, more, LT, RT]."""

    def bit(index: int, n: int) -> bool:
        return bool(block[index] & (1 << n))

    hat = block[5] & 0x0F  # 0 = up, clockwise to 7; 15 = centred
    buttons = {
        "X": bit(5, 4),
        "A": bit(5, 5),
        "B": bit(5, 6),
        "Y": bit(5, 7),
        "LB": bit(6, 0),
        "RB": bit(6, 1),
        "LT": bit(6, 2),
        "RT": bit(6, 3),
        "VIEW": bit(6, 4),
        "MENU": bit(6, 5),
        "LS": bit(6, 6),
        "RS": bit(6, 7),
        "HOME": bit(7, 0),
        "CAPTURE": bit(7, 1),
    }
    if extras:  # only the physical block reports the paddles and M
        buttons.update({"L4": bit(7, 3), "R4": bit(7, 4), "M": bit(7, 5)})
    return {
        "left_stick": (block[1], block[2]),
        "right_stick": (block[3], block[4]),
        "dpad": {
            "up": hat in (7, 0, 1),
            "right": hat in (1, 2, 3),
            "down": hat in (3, 4, 5),
            "left": hat in (5, 6, 7),
        },
        "buttons": buttons,
        "left_trigger": block[8],
        "right_trigger": block[9],
    }


def decode_state(report: bytes) -> dict:
    """Live state from a 0x12 report.

    `output` is what the controller is sending to games, after remapping,
    dead zones and curves. `physical` is what is actually being pressed
    and where the sticks really are, before any of that.
    """
    zone_names = ("home", "lower_left", "lower_right", "upper_left", "upper_right")
    leds = {}
    for i, zone in enumerate(zone_names):
        base = 38 + 3 * i
        leds[zone] = "#%02x%02x%02x" % tuple(report[base : base + 3])
    return {
        "output": _decode_inputs(report[0:10], extras=False),
        "physical": _decode_inputs(report[_PHYSICAL_BLOCK : _PHYSICAL_BLOCK + 10], extras=True),
        "charging": report[35],
        "battery": report[36],
        "light_slot": report[37],
        "leds": leds,
        "macro_recording": bool(report[_PHYSICAL_BLOCK] & 0x03),
    }
