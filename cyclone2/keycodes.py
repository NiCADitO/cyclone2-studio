"""Key codes the controller accepts as mapping targets.

A mapping slot holds one of these numbers. 0 means the slot is empty.
"""

NONE = 0
NO_FUNCTION = 255

GAMEPAD = {
    1: "DPAD_UP",
    2: "DPAD_DOWN",
    3: "DPAD_LEFT",
    4: "DPAD_RIGHT",
    5: "LB",
    6: "RB",
    7: "LS",
    8: "RS",
    9: "A",
    10: "B",
    11: "X",
    12: "Y",
    13: "HOME",
    14: "VIEW",
    15: "MENU",
    16: "CAPTURE",
    17: "L4",
    18: "R4",
    19: "LT",
    20: "RT",
    21: "LS_UP",
    22: "LS_DOWN",
    23: "LS_LEFT",
    24: "LS_RIGHT",
    25: "RS_UP",
    26: "RS_DOWN",
    27: "RS_LEFT",
    28: "RS_RIGHT",
}

# Keyboard keys are numbered consecutively from 50 in this order.
_KEYBOARD_ORDER = (
    "ESC F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 "
    "BACKQUOTE 1 2 3 4 5 6 7 8 9 0 MINUS EQUAL BACKSPACE "
    "TAB Q W E R T Y U I O P LBRACKET RBRACKET BACKSLASH "
    "CAPSLOCK A S D F G H J K L SEMICOLON QUOTE ENTER "
    "LSHIFT Z X C V B N M COMMA DOT SLASH RSHIFT "
    "LCTRL SUPER LALT SPACE RALT RCTRL "
    "INSERT HOME PGUP DELETE END PGDN UP DOWN LEFT RIGHT "
    "NUM_LOCK NUM_DIV NUM_MUL NUM_SUB NUM_ADD NUM_DOT NUM_ENTER "
    "NUM_0 NUM_1 NUM_2 NUM_3 NUM_4 NUM_5 NUM_6 NUM_7 NUM_8 NUM_9 "
    "MEDIA_PLAY MEDIA_STOP MEDIA_NEXT MEDIA_PREV VOLUME_UP VOLUME_DOWN VOLUME_MUTE"
).split()

KEYBOARD_FIRST = 50
KEYBOARD = {KEYBOARD_FIRST + i: "KEY_" + name for i, name in enumerate(_KEYBOARD_ORDER)}

MOUSE = {
    200: "MOUSE_LEFT",
    201: "MOUSE_MIDDLE",
    202: "MOUSE_RIGHT",
    203: "MOUSE_BUTTON5",
    204: "MOUSE_BUTTON4",
    205: "MOUSE_WHEEL_UP",
    206: "MOUSE_WHEEL_DOWN",
}

SPECIAL = {
    230: "MIC_MUTE",
    231: "SHIFT_LAYER",
    NO_FUNCTION: "NO_FUNCTION",
}

NAMES = {NONE: ""}
NAMES.update(GAMEPAD)
NAMES.update(KEYBOARD)
NAMES.update(MOUSE)
NAMES.update(SPECIAL)

CODES = {name: code for code, name in NAMES.items() if name}


def name_of(code: int) -> str:
    """Readable name for a key code; unknown codes come back as 'CODE_n'."""
    return NAMES.get(code, f"CODE_{code}")


def code_of(name: str) -> int:
    """Key code for a name produced by name_of()."""
    if not name:
        return NONE
    if name.startswith("CODE_"):
        return int(name[5:])
    return CODES[name]
