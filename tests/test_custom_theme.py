"""The custom theme: whatever is picked, the result is a whole theme that passes the checks the built-in themes pass."""

import colorsys
import unittest

from cyclone2 import themes as maker

from . import test_themes as rules

SCHEMES = ("dark", "light")
STEPS = (0, 64, 128, 191, 255)
# Highlights: every mix of five levels of red, green and blue.
HIGHLIGHTS = ["#%02x%02x%02x" % (red, green, blue) for red in STEPS for green in STEPS for blue in STEPS]
# Tints: twelve hues at full strength, a pale and a murky one, and no colour at all.
TINTS = (["#%02x%02x%02x" % tuple(round(255 * part) for part in colorsys.hsv_to_rgb(hue / 12, 1, 1)) for hue in range(12)]
         + ["#f4e3c1", "#3b2f2f", "#000000", "#808080", "#ffffff"])


def hue(colour: str) -> float:
    return maker._to_lch(colour)[2]


def colourful(colour: str) -> float:
    return maker._to_lch(colour)[1]


class CustomTheme(unittest.TestCase):
    def test_every_pick_gives_a_theme_that_passes_the_checks_of_the_built_in_themes(self):
        made = 0
        for scheme in SCHEMES:
            for tint in TINTS:
                for highlight in HIGHLIGHTS:
                    self.assertEqual(rules.faults(maker.custom(scheme, tint, highlight)), [], f"{scheme}, tint {tint}, highlight {highlight}")
                    made += 1
        self.assertEqual(made, 2 * 17 * 125)

    def test_no_colour_is_left_out_and_the_see_through_copies_match(self):
        default = rules.themes()["emerald"]
        for scheme in SCHEMES:
            for tint, highlight in (("#2a1a5e", "#ffc83d"), ("#ffe9c2", "#00796b"), ("#000000", "#ffffff"), ("#ff0000", "#ff0000")):
                theme = maker.custom(scheme, tint, highlight)
                self.assertEqual(list(theme), list(default))
                self.assertEqual(theme["color-scheme"], scheme)
                for colour in ("accent", "raw", "danger"):
                    self.assertEqual(theme[f"--{colour}-rgb"], ", ".join(str(part) for part in rules.parts(theme[f"--{colour}"])[:3]))
                for setting, value in theme.items():
                    if setting not in ("color-scheme", "--knob-shadow") and not setting.endswith("-rgb"):
                        self.assertRegex(value, r"^(#[0-9a-f]{6}|rgba\(\d+, \d+, \d+, 0\.\d\d\))$", setting)

    def test_a_highlight_that_is_readable_already_is_used_as_picked(self):
        for scheme, highlight in (("dark", "#3ddc97"), ("dark", "#5ab8ff"), ("dark", "#ffffff"), ("light", "#096843"), ("light", "#000000")):
            self.assertEqual(maker.custom(scheme, rules.themes()[maker.STARTS_FROM[scheme]]["--bg"], highlight)["--accent"], highlight)

    def test_a_highlight_that_is_not_is_made_lighter_or_darker_and_keeps_its_hue(self):
        too_dark, too_light = ("#ff0000", "#0000ff", "#8000ff", "#008000", "#b00060"), ("#ff0000", "#ff8000", "#00c0ff", "#ffe000", "#30d060")
        for scheme in SCHEMES:
            for highlight in (too_dark if scheme == "dark" else too_light):
                used = maker.custom(scheme, "#808080", highlight)["--accent"]
                self.assertNotEqual(used, highlight, f"{scheme} {highlight}")
                lighter = maker._to_lch(used)[0] > maker._to_lch(highlight)[0]
                self.assertEqual(lighter, scheme == "dark", f"{scheme} {highlight}")
                self.assertLess(maker._hue_gap(hue(used), hue(highlight)), 3, f"{scheme} {highlight} became {used}")

    def test_notes_never_share_a_hue_with_the_highlight(self):
        # Amber notes and "what you do" marks beside an amber highlight would look the same, so there they are blue.
        for scheme in SCHEMES:
            self.assertGreater(maker._hue_gap(hue(maker.custom(scheme, "#808080", "#ffb000")["--raw"]), hue("#ffb000")), 120)
            amber = rules.themes()[maker.STARTS_FROM[scheme]]["--raw"]
            self.assertLess(maker._hue_gap(hue(maker.custom(scheme, "#808080", "#3080ff")["--raw"]), hue(amber)), 5)
            for highlight in HIGHLIGHTS:
                theme = maker.custom(scheme, "#808080", highlight)
                if colourful(theme["--accent"]) > 0.06:
                    self.assertGreater(maker._hue_gap(hue(theme["--raw"]), hue(theme["--accent"])), 30, f"{scheme} {highlight}")

    def test_the_tint_colours_the_backgrounds_and_leaves_them_as_bright_as_they_were(self):
        for scheme in SCHEMES:
            start = rules.themes()[maker.STARTS_FROM[scheme]]
            theme = maker.custom(scheme, "#ff0000", start["--accent"])
            for setting in ("--bg", "--panel-2", "--line-strong", "--text", "--muted", "--pad-body"):
                self.assertAlmostEqual(maker._to_lch(theme[setting])[0], maker._to_lch(start[setting])[0], delta=0.01, msg=f"{scheme} {setting}")
            self.assertLess(maker._hue_gap(hue(theme["--bg"]), hue("#ff0000")), 12, scheme)
            self.assertGreater(colourful(theme["--bg"]), colourful(start["--bg"]), scheme)
            # no colour in the tint, none in the backgrounds
            grey = maker.custom(scheme, "#808080", start["--accent"])
            for setting in ("--bg", "--panel", "--panel-2", "--text"):
                self.assertLess(colourful(grey[setting]), 0.004, f"{scheme} {setting}")

    def test_before_anything_is_picked_it_looks_like_the_built_in_theme(self):
        default = rules.themes()["emerald"]
        for stored in ({}, {"custom_scheme": "dark", "custom_tint": "", "custom_highlight": ""}, {"custom_scheme": "sideways"}):
            theme = maker.from_prefs(stored)
            self.assertEqual((theme["--bg"], theme["--panel"], theme["--text"], theme["--accent"]), (default["--bg"], default["--panel"], default["--text"], default["--accent"]))
        light = maker.from_prefs({"custom_scheme": "light"})
        self.assertEqual((light["color-scheme"], light["--accent"]), ("light", rules.themes()["daylight"]["--accent"]))
        picked = maker.from_prefs({"custom_scheme": "light", "custom_tint": "#ffe9c2", "custom_highlight": "#00796b"})
        self.assertEqual(picked, maker.custom("light", "#ffe9c2", "#00796b"))

    def test_only_dark_or_light_and_colours_written_in_full_are_taken(self):
        for scheme, tint, highlight in (("dim", "#000000", "#ffffff"), (None, "#000000", "#ffffff"), (["dark"], "#000000", "#ffffff"), ("dark", ["#000000"], "#ffffff"),
                                        ("dark", "red", "#ffffff"), ("dark", "#000", "#ffffff"),
                                        ("dark", "#000000", "#FFFFFF"), ("dark", "#000000", None), ("dark", "#000000", "#fffffff"), ("dark", "#00000g", "#ffffff"),
                                        ("dark", "#000000", "#ffffff; } body { display: none")):
            with self.assertRaises(ValueError, msg=f"{scheme} {tint} {highlight}"):
                maker.custom(scheme, tint, highlight)

    def test_it_is_written_like_a_block_of_the_stylesheet(self):
        theme = maker.custom("dark", "#2a1a5e", "#ffc83d")
        (name, body), = rules.BLOCK.findall(maker.css(theme))
        self.assertEqual(name, "custom")
        self.assertEqual(dict(rules.re.findall(r"^\s*([\w-]+):\s*(.+?);\s*$", body, rules.re.M)), theme)


if __name__ == "__main__":
    unittest.main()
