"""Themes: the same ones are named everywhere, none leaves a colour out, and each stays readable."""

import os
import re
import unittest

from cyclone2 import prefs
from cyclone2 import themes as maker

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


def see_through(theme: dict, colour: str, solid: float, under: str) -> tuple:
    return over(parts(theme[f"--{colour}"])[:3] + (solid,), theme[under])


def text_pairs(t: dict) -> dict:
    """{what: (text, what is behind it)} for the pairs of colours the pages actually put together. Each needs 4.5 to 1."""
    soft = {under: over(parts(t["--accent-soft"]), t[under]) for under in ("--bg", "--panel", "--panel-2")}
    return {
        "text on the page": (t["--text"], t["--bg"]), "text on a card": (t["--text"], t["--panel"]), "text in a box": (t["--text"], t["--panel-2"]),
        "quiet text on the page": (t["--muted"], t["--bg"]), "quiet text on a card": (t["--muted"], t["--panel"]), "quiet text in a box": (t["--muted"], t["--panel-2"]),
        "highlight on the page": (t["--accent"], t["--bg"]), "highlight on a card": (t["--accent"], t["--panel"]), "highlight in a box": (t["--accent"], t["--panel-2"]),
        "highlight on its tint, page": (t["--accent"], soft["--bg"]), "highlight on its tint, card": (t["--accent"], soft["--panel"]),
        "highlight on its tint, box": (t["--accent"], soft["--panel-2"]),
        "text on the tint, card": (t["--text"], soft["--panel"]), "text on the tint, box": (t["--text"], soft["--panel-2"]),
        "text on a highlighted button": (t["--accent-ink"], t["--accent"]),
        "warning text on a card": (t["--danger"], t["--panel"]), "warning text on the page": (t["--danger"], t["--bg"]),
        "warning text on its tint": (t["--danger"], over(parts(t["--danger-soft"]), t["--panel"])),
        "note text on a card": (t["--raw"], t["--panel"]), "note text in its pill": (t["--raw"], see_through(t, "raw", 0.14, "--panel")),
        "note text in its pill, on the page": (t["--raw"], see_through(t, "raw", 0.14, "--bg")),
        "note text in its pill, in a box": (t["--raw"], see_through(t, "raw", 0.14, "--panel-2")),
        "note text in the top notice": (t["--raw"], see_through(t, "raw", 0.1, "--bg")),
        "name on a button of the picture": (t["--pad-ink"], t["--pad-btn"]), "name on the picture": (t["--pad-ink"], t["--pad-body"]),
        "name on a back paddle": (t["--pad-ink"], t["--pad-back"]), "name on the selected button": (t["--pad-ink"], t["--pad-sel"]),
        "name beside a collapsed menu icon": (t["--bg"], t["--text"]),
    }


def mark_pairs(t: dict) -> dict:
    """{what: (outline or mark, what is behind it)}. Each needs 3 to 1 to be seen."""
    return {
        "button outline on the picture": (t["--pad-line"], t["--pad-body"]), "button outline on a card": (t["--pad-line"], t["--panel"]),
        "outline of the picture": (t["--pad-body-line"], t["--panel"]), "line from a tile to its button": (t["--leader"], t["--panel"]),
        "outline of what is selected": (t["--accent"], t["--panel"]), "selected button on the picture": (t["--accent"], t["--pad-body"]),
        "knob of a switch that is off": (t["--knob"], t["--track"]), "mark for what you do": (t["--raw"], t["--bg"]),
        "low battery": (t["--danger"], t["--panel"]), "connected dot and battery level": (t["--ok"], t["--panel"]),
    }


def weak_spots(t: dict) -> dict:
    """Two known weak spots of the default look, as contrast ratios: the knob of a switch that is on, and the
    unfilled part of a slider or switch against its card. A theme may be better there than the default, never worse."""
    return {"knob of a switch that is on": contrast(t["--knob-on"], t["--accent"]), "unfilled part of a slider": contrast(t["--track"], t["--panel"])}


def faults(t: dict) -> list:
    """What theme `t` fails of the checks in ThemeContrast below. Nothing, for a theme that passes them all."""
    default = themes()[prefs.CHOICES["theme"][0]]
    found = [f"{what} {contrast(*pair):.2f}" for what, pair in text_pairs(t).items() if contrast(*pair) < 4.5]
    found += [f"{what} {contrast(*pair):.2f}" for what, pair in mark_pairs(t).items() if contrast(*pair) < 3]
    found += [f"{what} {ratio:.2f}" for what, ratio in weak_spots(t).items() if ratio + 0.005 < weak_spots(default)[what]]
    return found


class ThemeNames(unittest.TestCase):
    def test_the_stylesheet_the_picker_and_the_preferences_name_the_same_themes(self):
        allowed = prefs.CHOICES["theme"]
        self.assertEqual(tuple(themes()) + ("custom",), allowed)  # the custom theme has no block: cyclone2/themes.py works it out
        self.assertEqual(tuple(re.findall(r'\{ id: "([a-z]+)", name: "[^"]+" \}', read("js", "pages", "settings.js"))), allowed)

    def test_the_app_reads_the_stylesheet_the_way_these_tests_do(self):
        self.assertEqual(maker.built_in(), themes())

    def test_a_custom_theme_can_start_from_any_theme(self):
        # The first time Custom is chosen, its picks are the page background and the highlight of the theme in use.
        for name, theme in themes().items():
            self.assertIn(theme["color-scheme"], maker.STARTS_FROM, name)
            for setting in ("--bg", "--accent"):
                self.assertRegex(theme[setting], r"^#[0-9a-f]{6}$", f"{name} {setting}")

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

    def test_text_is_readable_in_every_theme(self):
        for name, t in themes().items():
            for what, (text, behind) in text_pairs(t).items():
                self.assertGreaterEqual(contrast(text, behind), 4.5, f"{name}: {what}")

    def test_outlines_and_marks_can_be_seen_in_every_theme(self):
        for name, t in themes().items():
            for what, (mark, behind) in mark_pairs(t).items():
                self.assertGreaterEqual(contrast(mark, behind), 3, f"{name}: {what}")

    def test_no_theme_is_fainter_than_the_default_where_the_default_is_faint(self):
        default = weak_spots(themes()[prefs.CHOICES["theme"][0]])
        for name, t in themes().items():
            for what, ratio in weak_spots(t).items():
                self.assertGreaterEqual(ratio + 0.005, default[what], f"{name}: {what}")

    def test_a_theme_that_passes_has_no_faults_and_one_that_does_not_has(self):
        for name, t in themes().items():
            self.assertEqual(faults(t), [], name)
        dim = dict(themes()[prefs.CHOICES["theme"][0]], **{"--muted": "#4a5060", "--track": "#1c212b"})
        self.assertEqual([fault.rsplit(" ", 1)[0] for fault in faults(dim)],
                         ["quiet text on the page", "quiet text on a card", "quiet text in a box", "unfilled part of a slider"])


if __name__ == "__main__":
    unittest.main()
