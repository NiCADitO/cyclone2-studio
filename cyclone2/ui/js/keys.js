// Readable names for everything a button can be mapped to.

const GAMEPAD = {
  DPAD_UP: "D-pad up", DPAD_DOWN: "D-pad down", DPAD_LEFT: "D-pad left", DPAD_RIGHT: "D-pad right",
  LB: "LB", RB: "RB", LT: "LT", RT: "RT",
  LS: "Left stick click", RS: "Right stick click",
  A: "A", B: "B", X: "X", Y: "Y",
  HOME: "Home", VIEW: "View", MENU: "Menu", CAPTURE: "Capture",
  L4: "L4 (back left)", R4: "R4 (back right)",
  LS_UP: "Left stick up", LS_DOWN: "Left stick down", LS_LEFT: "Left stick left", LS_RIGHT: "Left stick right",
  RS_UP: "Right stick up", RS_DOWN: "Right stick down", RS_LEFT: "Right stick left", RS_RIGHT: "Right stick right",
};

const KEYBOARD = {
  ESC: "Esc", BACKQUOTE: "` (backquote)", MINUS: "- (minus)", EQUAL: "= (equals)", BACKSPACE: "Backspace", TAB: "Tab",
  LBRACKET: "[", RBRACKET: "]", BACKSLASH: "\\ (backslash)", CAPSLOCK: "Caps Lock", SEMICOLON: "; (semicolon)",
  QUOTE: "' (quote)", ENTER: "Enter", LSHIFT: "Left Shift", RSHIFT: "Right Shift", COMMA: ", (comma)", DOT: ". (period)",
  SLASH: "/ (slash)", LCTRL: "Left Ctrl", RCTRL: "Right Ctrl", SUPER: "Super (Windows key)", LALT: "Left Alt", RALT: "Right Alt",
  SPACE: "Space", INSERT: "Insert", HOME: "Home key", PGUP: "Page Up", DELETE: "Delete", END: "End", PGDN: "Page Down",
  UP: "Arrow up", DOWN: "Arrow down", LEFT: "Arrow left", RIGHT: "Arrow right",
  NUM_LOCK: "Num Lock", NUM_DIV: "Numpad /", NUM_MUL: "Numpad *", NUM_SUB: "Numpad -", NUM_ADD: "Numpad +",
  NUM_DOT: "Numpad .", NUM_ENTER: "Numpad Enter",
  MEDIA_PLAY: "Play / pause", MEDIA_STOP: "Stop", MEDIA_NEXT: "Next track", MEDIA_PREV: "Previous track",
  VOLUME_UP: "Volume up", VOLUME_DOWN: "Volume down", VOLUME_MUTE: "Mute sound",
};

const MOUSE = {
  MOUSE_LEFT: "Left click", MOUSE_MIDDLE: "Middle click", MOUSE_RIGHT: "Right click",
  MOUSE_BUTTON4: "Mouse back", MOUSE_BUTTON5: "Mouse forward",
  MOUSE_WHEEL_UP: "Scroll up", MOUSE_WHEEL_DOWN: "Scroll down",
};

const SPECIAL = { MIC_MUTE: "Mute microphone", SHIFT_LAYER: "Shift (second layer)", NO_FUNCTION: "Nothing (disabled)" };

/** Short, readable name for a mapping target. */
export function keyLabel(name) {
  if (!name) return "";
  if (GAMEPAD[name]) return GAMEPAD[name];
  if (MOUSE[name]) return MOUSE[name];
  if (SPECIAL[name]) return SPECIAL[name];
  if (name.startsWith("KEY_")) {
    const key = name.slice(4);
    if (KEYBOARD[key]) return KEYBOARD[key];
    if (key.startsWith("NUM_")) return `Numpad ${key.slice(4)}`;
    return key.length === 1 ? `${key} key` : key;
  }
  if (name.startsWith("CODE_")) return `Unknown (${name.slice(5)})`;
  return name;
}

/** Grouped <select> options for choosing a mapping target. */
export function keyOptions(meta, { exclude = [], includeEmpty = "" } = {}) {
  const skip = new Set(exclude);
  const group = (label, list) => ({
    group: label,
    options: list.filter((key) => !skip.has(key.name)).map((key) => ({ value: key.name, label: keyLabel(key.name) })),
  });
  const pad = meta.keys.gamepad;
  const groups = [
    group("Controller buttons", pad.filter((key) => !/^[LR]S_/.test(key.name))),
    group("Stick directions", pad.filter((key) => /^[LR]S_/.test(key.name))),
    group("Mouse", meta.keys.mouse),
    group("Keyboard", meta.keys.keyboard),
    group("Other", meta.keys.special),
  ].filter((entry) => entry.options.length);
  return includeEmpty ? [{ value: "", label: includeEmpty }, ...groups] : groups;
}
