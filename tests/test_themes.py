"""Themes: the same ones are named everywhere, none leaves a colour out, and each stays readable."""

import os
import re
import unittest

from cyclone2 import prefs

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cyclone2", "ui")
BLOCK = re.compile(r'^(?::root, )?\[data-theme="([a-z]+)"\] \{\n(.*?)\n\}', re.S | re.M)


def read(*parts: str) -> str:
    with open(os.path.join(UI, *parts), encoding="utf-8") as handle:
        return handle.read()


def themes() -> dict:
    """{theme: {setting: value}}, as written in the stylesheet, in the order they appear."""
    found = {}
    for name, body in BLOCK.findall(read("style.css")):
        found[name] = dict(re.findall(r"^\s*([\w-]+):\s*(.+?);\s*$", re.sub(r"/\*.*?\*/", "", body), re.M))
    return found


def parts(colour: str) -> tuple:
    """(red, green, blue, how solid) of "#rrggbb" or "rgba(r, g, b, a)"."""
    if colour.startswith("#"):
        return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16), 1.0
    red, green, blue, solid = (float(number) for number in re.findall(r"[\d.]+", colour))
    return red, green, blue, solid


def over(top: tuple, under: str) -> tuple:
    """A see-through colour as it looks on a solid one."""
    red, green, blue, solid = top
    return tuple(round(a * solid + b * (1 - solid)) for a, b in zip((red, green, blue), parts(under)[:3])) + (1.0,)


def contrast(one, other) -> float:
    """The WCAG contrast ratio of two solid colours: 1 is no difference, 21 is black on white."""
    def brightness(colour) -> float:
        levels = [value / 255 for value in (parts(colour) if isinstance(colour, str) else colour)[:3]]
        red, green, blue = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in levels)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    lighter, darker = sorted((brightness(one), brightness(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class ThemeNames(unittest.TestCase):
    def test_the_stylesheet_the_picker_and_the_preferences_name_the_same_themes(self):
        allowed = prefs.CHOICES["theme"]
        self.assertEqual(tuple(themes()), allowed)
        self.assertEqual(tuple(re.findall(r'\{ id: "([a-z]+)", name: "[^"]+" \}', read("js", "pages", "settings.js"))), allowed)

    def test_the_default_theme_needs_no_name_on_the_page(self):
        self.assertIn(':root, [data-theme="' + prefs.CHOICES["theme"][0] + '"] {', read("style.css"))


class ThemeColours(unittest.TestCase):
    def test_no_theme_leaves_a_colour_out(self):
        every = themes()
        default = every[prefs.CHOICES["theme"][0]]
        self.assertGreater(len(default), 30)
        for name, theme in every.items():
            self.assertEqual(sorted(theme), sorted(default), name)

    def test_the_see_through_copy_of_a_colour_is_the_same_colour(self):
        for name, theme in themes().items():
            for colour in ("accent", "raw", "danger"):
                self.assertEqual(theme[f"--{colour}-rgb"], ", ".join(str(part) for part in parts(theme[f"--{colour}"])[:3]), f"{name} {colour}")

    def test_colours_are_only_set_in_the_themes(self):
        # A colour written straight into a rule would stay the same in every theme. Black shadows and
        # the grey edge of the theme samples are the exceptions: they suit every theme.
        rules = BLOCK.sub("", read("style.css"))
        fixed = re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*\d[^)]*\)", rules)
        self.assertEqual(sorted(set(fixed) - {"rgba(128, 128, 128, 0.45)"}), sorted(c for c in set(fixed) if c.startswith("rgba(0, 0, 0, ")))


class ThemeContrast(unittest.TestCase):
    """The pairs of colours the pages actually put together, measured the way WCAG does."""

    def see_through(self, theme: dict, colour: str, solid: float, under: str) -> tuple:
        return over(parts(theme[f"--{colour}"])[:3] + (solid,), theme[under])

    def test_text_is_readable_in_every_theme(self):
        for name, t in themes().items():
            soft = {under: over(parts(t["--accent-soft"]), t[under]) for under in ("--bg", "--panel", "--panel-2")}
            pairs = {
                "text on the page": (t["--text"], t["--bg"]), "text on a card": (t["--text"], t["--panel"]), "text in a box": (t["--text"], t["--panel-2"]),
                "quiet text on the page": (t["--muted"], t["--bg"]), "quiet text on a card": (t["--muted"], t["--panel"]), "quiet text in a box": (t["--muted"], t["--panel-2"]),
                "highlight on the page": (t["--accent"], t["--bg"]), "highlight on a card": (t["--accent"], t["--panel"]), "highlight in a box": (t["--accent"], t["--panel-2"]),
                "highlight on its tint, page": (t["--accent"], soft["--bg"]), "highlight on its tint, card": (t["--accent"], soft["--panel"]),
                "highlight on its tint, box": (t["--accent"], soft["--panel-2"]),
                "text on the tint, card": (t["--text"], soft["--panel"]), "text on the tint, box": (t["--text"], soft["--panel-2"]),
                "text on a highlighted button": (t["--accent-ink"], t["--accent"]),
                "warning text on a card": (t["--danger"], t["--panel"]), "warning text on the page": (t["--danger"], t["--bg"]),
                "warning text on its tint": (t["--danger"], over(parts(t["--danger-soft"]), t["--panel"])),
                "note text on a card": (t["--raw"], t["--panel"]), "note text in its pill": (t["--raw"], self.see_through(t, "raw", 0.14, "--panel")),
                "note text in its pill, on the page": (t["--raw"], self.see_through(t, "raw", 0.14, "--bg")),
                "note text in its pill, in a box": (t["--raw"], self.see_through(t, "raw", 0.14, "--panel-2")),
                "note text in the top notice": (t["--raw"], self.see_through(t, "raw", 0.1, "--bg")),
                "name on a button of the picture": (t["--pad-ink"], t["--pad-btn"]), "name on the picture": (t["--pad-ink"], t["--pad-body"]),
                "name on a back paddle": (t["--pad-ink"], t["--pad-back"]), "name on the selected button": (t["--pad-ink"], t["--pad-sel"]),
                "name beside a collapsed menu icon": (t["--bg"], t["--text"]),
            }
            for what, (text, behind) in pairs.items():
                self.assertGreaterEqual(contrast(text, behind), 4.5, f"{name}: {what}")

    def test_outlines_and_marks_can_be_seen_in_every_theme(self):
        for name, t in themes().items():
            pairs = {
                "button outline on the picture": (t["--pad-line"], t["--pad-body"]), "button outline on a card": (t["--pad-line"], t["--panel"]),
                "outline of the picture": (t["--pad-body-line"], t["--panel"]), "line from a tile to its button": (t["--leader"], t["--panel"]),
                "outline of what is selected": (t["--accent"], t["--panel"]), "selected button on the picture": (t["--accent"], t["--pad-body"]),
                "knob of a switch that is off": (t["--knob"], t["--track"]), "mark for what you do": (t["--raw"], t["--bg"]),
                "low battery": (t["--danger"], t["--panel"]), "connected dot and battery level": (t["--ok"], t["--panel"]),
            }
            for what, (mark, behind) in pairs.items():
                self.assertGreaterEqual(contrast(mark, behind), 3, f"{name}: {what}")

    def test_no_theme_is_fainter_than_the_default_where_the_default_is_faint(self):
        # Two known weak spots of the default look: the knob of a switch that is on, and the unfilled part
        # of a slider or switch against its card. A theme may be better there, never worse.
        every = themes()
        default = every[prefs.CHOICES["theme"][0]]
        for name, t in every.items():
            self.assertGreaterEqual(contrast(t["--knob-on"], t["--accent"]) + 0.005, contrast(default["--knob-on"], default["--accent"]), name)
            self.assertGreaterEqual(contrast(t["--track"], t["--panel"]) + 0.005, contrast(default["--track"], default["--panel"]), name)


if __name__ == "__main__":
    unittest.main()
