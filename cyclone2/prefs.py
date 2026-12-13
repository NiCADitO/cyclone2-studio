"""The app's own preferences: how its window is arranged and coloured. Nothing here is stored on the controller.

They are kept in a small file in the user's config folder. The page cannot
remember them itself, because its address changes every time the app starts.
"""

from __future__ import annotations

import json
import os
import re
import tempfile

# Every preference and the values it may take. The first value is the default.
CHOICES = {
    "sidebar": ("open", "collapsed"),
    # The colours of each theme are in ui/style.css, and the names shown for them in ui/js/pages/settings.js.
    # "custom" is the user's own: its colours are worked out in themes.py from the three picks below.
    "theme": ("emerald", "ocean", "ember", "amethyst", "daylight", "contrast", "custom"),
    "custom_scheme": ("dark", "light"),
}
# Preferences that hold a colour, written "#rrggbb". Until one is picked it is "".
COLOURS = ("custom_tint", "custom_highlight")
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


def _colour(value) -> str:
    """`value` as "#rrggbb" in small letters, or "" if it is not a colour."""
    return value.lower() if isinstance(value, str) and _COLOUR.fullmatch(value) else ""


def default_path() -> str:
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(config_home, "cyclone2-studio", "preferences.json")


def load(path: str | None = None) -> dict:
    """Every preference. A missing, damaged or hand-edited file never stops the app: anything unusable reads as its default."""
    stored = {}
    try:
        with open(path or default_path(), encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        pass
    if not isinstance(stored, dict):
        stored = {}
    found = {name: stored[name] if stored.get(name) in allowed else allowed[0] for name, allowed in CHOICES.items()}
    found.update({name: _colour(stored.get(name)) for name in COLOURS})
    return found


def save(changes: dict, path: str | None = None) -> dict:
    """Keep `changes` on top of what is stored already, and return every preference.

    ValueError for a preference that does not exist or a value it cannot take; OSError if the file cannot be written.
    """
    changes = dict(changes)
    for name, value in changes.items():
        if name in COLOURS:
            if not _colour(value):
                raise ValueError(f"'{name}' must be a colour written as #rrggbb.")
            changes[name] = _colour(value)
        elif name not in CHOICES:
            raise ValueError("Unknown preference.")
        elif value not in CHOICES[name]:
            raise ValueError(f"'{name}' must be one of: {', '.join(CHOICES[name])}.")
    path = path or default_path()
    merged = {**load(path), **changes}
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".preferences-")  # written whole, then swapped in
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(merged, out, indent=2)
            out.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return merged
