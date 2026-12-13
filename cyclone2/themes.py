"""The custom theme: every colour the app uses, worked out from three picks.

The user picks dark or light, a tint for the background and a highlight colour. The
theme starts as a copy of a built-in one (the default dark theme, or the light one),
as written in ui/style.css. Backgrounds, lines, text and the controller picture take
the tint's hue and keep their own brightness, so they stay as far apart as they are in
the built-in theme. The highlight keeps its hue and is made lighter (or, in a light
theme, darker) only as far as it takes to be readable.

"Readable" means the contrast levels tests/test_themes.py asks of the built-in themes,
and tests/test_custom_theme.py holds a wide spread of picks to the same checks.

Colours are handled in OKLCH: lightness, how colourful, and a hue angle. Unlike plain
red-green-blue, equal steps of lightness look equal whatever the hue.
"""

from __future__ import annotations

import functools
import math
import os
import re

STYLESHEET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "style.css")
STARTS_FROM = {"dark": "emerald", "light": "daylight"}  # the built-in theme each kind of custom theme is a copy of
COLOUR = re.compile(r"#[0-9a-f]{6}")
_BLOCK = re.compile(r'^(?::root, )?\[data-theme="([a-z]+)"\] \{\n(.*?)\n\}', re.S | re.M)

# What takes the tint's hue.
_TINTED = ("--bg", "--panel", "--panel-2", "--line", "--line-strong", "--text", "--muted", "--faint", "--track", "--pad-body",
           "--pad-body-line", "--pad-btn", "--pad-line", "--pad-cap", "--pad-ink", "--pad-back", "--leader")
_MOST_TINT = {"dark": 0.040, "light": 0.016}  # how colourful the page background may get
_MOST_COLOUR = 0.075                          # and anything else in the list above
# Notes and the "what you do" marks are amber. Beside an amber highlight they would look the same, so there they turn blue.
_BLUE_NOTES = {"dark": "#6cc7ff", "light": "#1565c0"}
_TOO_CLOSE = 40                               # degrees of hue between the highlight and the notes
# A little over the 4.5 (text) and 3 (outlines and marks) that the tests ask for, to leave room for rounding.
_TEXT, _MARK = 4.56, 3.04


@functools.lru_cache(maxsize=None)
def built_in() -> dict:
    """{theme: {setting: value}} for the themes in the stylesheet, in the order they are written there."""
    with open(STYLESHEET, encoding="utf-8") as handle:
        sheet = handle.read()
    return {name: dict(re.findall(r"^\s*([\w-]+):\s*(.+?);\s*$", re.sub(r"/\*.*?\*/", "", body), re.M)) for name, body in _BLOCK.findall(sheet)}


# ---- colours -----------------------------------------------------------------

def _rgb(colour: str) -> tuple:
    return tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5))


def _linear(channel: float) -> float:
    channel /= 255
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _to_lch(colour: str) -> tuple:
    """(lightness 0 to 1, how colourful, hue in degrees) of "#rrggbb"."""
    red, green, blue = (_linear(channel) for channel in _rgb(colour))
    long = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
    medium = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (1 / 3)
    short = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)
    lightness = 0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short
    a = 1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short
    b = 0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short
    return lightness, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _light(lightness: float, colourful: float, hue: float) -> tuple:
    """Linear red, green and blue, which fall outside 0 to 1 for a colour no screen can show."""
    a, b = colourful * math.cos(math.radians(hue)), colourful * math.sin(math.radians(hue))
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
            -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
            -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short)


def _from_lch(lightness: float, colourful: float, hue: float) -> str:
    """The nearest colour a screen can show: lightness and hue are kept, and it is made less colourful until it fits."""
    lightness = min(1.0, max(0.0, lightness))

    def fits(amount: float) -> bool:
        return all(-0.0005 <= channel <= 1.0005 for channel in _light(lightness, amount, hue))

    if not fits(colourful):
        low, high = 0.0, colourful
        for _ in range(20):
            middle = (low + high) / 2
            low, high = (middle, high) if fits(middle) else (low, middle)
        colourful = low
    channels = (min(1.0, max(0.0, channel)) for channel in _light(lightness, colourful, hue))
    return "#%02x%02x%02x" % tuple(round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)) for c in channels)


def contrast(one: str, other: str) -> float:
    """The WCAG contrast ratio of two "#rrggbb" colours: 1 is no difference, 21 is black on white."""
    def brightness(colour: str) -> float:
        red, green, blue = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (channel / 255 for channel in _rgb(colour)))
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    lighter, darker = sorted((brightness(one), brightness(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _over(colour: str, solid: float, under: str) -> str:
    """A see-through colour as it looks on a solid one."""
    return "#%02x%02x%02x" % tuple(round(top * solid + below * (1 - solid)) for top, below in zip(_rgb(colour), _rgb(under)))


def _see_through(colour: str, solid: float) -> str:
    return "rgba(%d, %d, %d, %.2f)" % (*_rgb(colour), solid)


def _solid(setting: str) -> float:
    """How solid an "rgba(r, g, b, a)" setting is."""
    return float(re.findall(r"[\d.]+", setting)[3])


def _channels(colour: str) -> str:
    return "%d, %d, %d" % _rgb(colour)


def _hue_gap(one: float, other: float) -> float:
    return abs((one - other + 180) % 360 - 180)


def _fit(colour: str, scheme: str, good) -> str:
    """`colour`, made lighter (dark themes) or darker (light themes) only as far as it takes for good() to hold."""
    lightness, colourful, hue = _to_lch(colour)
    step = 0.004 if scheme == "dark" else -0.004
    while 0 <= lightness <= 1:
        candidate = _from_lch(lightness, colourful, hue)
        if good(candidate):
            return candidate
        lightness += step
    return "#ffffff" if scheme == "dark" else "#000000"


# ---- the custom theme --------------------------------------------------------

def custom(scheme: str, tint: str, highlight: str) -> dict:
    """Every setting of a theme that is `scheme` ("dark" or "light"), with a background tinted like `tint` and `highlight` as its highlight.

    Both colours are "#rrggbb". ValueError for anything else.
    """
    if not isinstance(scheme, str) or scheme not in STARTS_FROM:
        raise ValueError("The background must be 'dark' or 'light'.")
    for colour in (tint, highlight):
        if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
            raise ValueError("A colour must be written as #rrggbb.")
    default = built_in()[STARTS_FROM["dark"]]
    start = built_in()[STARTS_FROM[scheme]]
    theme = dict(start)

    # Backgrounds, lines and text: the tint's hue, each at the brightness it has in the built-in theme.
    _, tint_colourful, tint_hue = _to_lch(tint)
    start_colourful = _to_lch(start["--bg"])[1]
    strength = min(tint_colourful, _MOST_TINT[scheme]) / start_colourful if start_colourful > 1e-6 else 0.0
    for setting in _TINTED:
        lightness, colourful, _ = _to_lch(start[setting])
        theme[setting] = _from_lch(lightness, min(colourful * strength, _MOST_COLOUR), tint_hue)
    page, card, box = theme["--bg"], theme["--panel"], theme["--panel-2"]
    # The unfilled part of a slider or switch: never fainter against its card than it is in the default theme.
    least = contrast(default["--track"], default["--panel"])
    theme["--track"] = _fit(theme["--track"], scheme, lambda colour: contrast(colour, card) >= least + 0.001)

    # The highlight: readable as text on every background and on its own tint, and a clear outline on the picture.
    soft = _solid(start["--accent-soft"])

    def readable(colour: str) -> bool:
        return (all(contrast(colour, under) >= _TEXT and contrast(colour, _over(colour, soft, under)) >= _TEXT for under in (page, card, box))
                and all(contrast(theme["--text"], _over(colour, soft, under)) >= _TEXT for under in (card, box))
                and contrast(colour, theme["--pad-body"]) >= _MARK)

    accent = _fit(highlight, scheme, readable)
    _, colourful, hue = _to_lch(accent)
    theme["--accent"], theme["--accent-rgb"], theme["--accent-soft"] = accent, _channels(accent), _see_through(accent, soft)
    # Text on a highlighted button: a very dark shade of the highlight in a dark theme, white in a light one.
    ink = "#ffffff"
    if scheme == "dark":
        darkness = 0.24
        ink = _from_lch(darkness, min(colourful * 0.35, 0.08), hue)
        while contrast(ink, accent) < _TEXT and darkness > 0:
            darkness = max(0.0, darkness - 0.02)
            ink = _from_lch(darkness, min(colourful * 0.35, 0.08), hue)
    theme["--accent-ink"] = ink
    # The knob of a switch that is on sits on the highlight: white, unless that would be fainter than in the default theme.
    theme["--knob-on"] = "#ffffff" if contrast("#ffffff", accent) + 0.005 >= contrast(default["--knob-on"], default["--accent"]) else ink
    # The selected button on the controller picture: the highlight's hue, quiet enough for the button names to stay readable.
    brightness = _to_lch(theme["--pad-btn"])[0] + 0.08 if scheme == "dark" else 0.905
    selected = _from_lch(brightness, min(colourful * 0.3, 0.09), hue)
    while contrast(theme["--pad-ink"], selected) < _TEXT and 0 < brightness < 1:
        brightness += -0.01 if scheme == "dark" else 0.01
        selected = _from_lch(brightness, min(colourful * 0.3, 0.09), hue)
    theme["--pad-sel"] = selected

    # Notes, warnings and the connected dot keep their meaning, so they keep their colours: amber, red and green.
    notes = start["--raw"]
    if colourful > 0.05 and _hue_gap(hue, _to_lch(notes)[2]) < _TOO_CLOSE:
        notes = _BLUE_NOTES[scheme]
    notes = _fit(notes, scheme, lambda colour: contrast(colour, page) >= _MARK and all(
        contrast(colour, under) >= _TEXT for under in (card, _over(colour, 0.14, card), _over(colour, 0.14, page), _over(colour, 0.14, box), _over(colour, 0.10, page))))
    theme["--raw"], theme["--raw-rgb"] = notes, _channels(notes)
    faint = _solid(start["--danger-soft"])
    warning = _fit(start["--danger"], scheme, lambda colour: all(contrast(colour, under) >= _TEXT for under in (card, page, _over(colour, faint, card))))
    theme["--danger"], theme["--danger-rgb"], theme["--danger-soft"] = warning, _channels(warning), _see_through(warning, faint)
    fine = _fit(start["--ok"], scheme, lambda colour: contrast(colour, card) >= _MARK)
    theme["--ok"], theme["--ok-soft"] = fine, _see_through(fine, _solid(start["--ok-soft"]))
    return theme


def from_prefs(stored: dict) -> dict:
    """The custom theme for the picks in the preferences. Until a colour has been picked, it is the built-in theme's own."""
    scheme = stored.get("custom_scheme") if stored.get("custom_scheme") in STARTS_FROM else "dark"
    start = built_in()[STARTS_FROM[scheme]]
    return custom(scheme, stored.get("custom_tint") or start["--bg"], stored.get("custom_highlight") or start["--accent"])


def css(theme: dict, name: str = "custom") -> str:
    """`theme` as a block of the kind the stylesheet has for each built-in theme."""
    return '[data-theme="%s"] {\n%s\n}' % (name, "\n".join(f"  {setting}: {value};" for setting, value in theme.items()))
