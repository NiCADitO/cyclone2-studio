#!/usr/bin/env python3
"""Retake the pictures the README shows (docs/screenshots).

    python3 tools/readme_pictures.py                 # all six
    python3 tools/readme_pictures.py menu themes     # only these
    python3 tools/readme_pictures.py --out /tmp/new  # somewhere else, to compare first

Every picture is the app on the simulated controller, taken with
tools/shoot.py, so no real serial number or folder name can appear in one.
Some are then cut, labelled and put side by side. All are saved in 256
colours, which is plenty for flat screens and keeps the files small.

Needs Pillow (the python3-pil package) on top of what shoot.py needs. Look at
each picture before you commit it: the cut-outs below are fixed positions,
and a change to a page's layout can move what they were aimed at.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

TOOLS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(os.path.dirname(TOOLS), "docs", "screenshots")

HELD = ("--pressed", "A,LB,DPAD_LEFT,L4", "--left-stick", "58,49")  # something to see on the Overview page
PICK_RB = "[...document.querySelectorAll('.tile')].find((tile) => tile.querySelector('b').textContent === 'RB').click(); await sleep(300);"
THEMES = (("emerald", "Emerald"), ("ocean", "Ocean"), ("ember", "Ember"), ("amethyst", "Amethyst"), ("daylight", "Daylight"), ("contrast", "High contrast"))
CUSTOM_THEMES = (
    ("Dark, purple tint, gold highlight", {"custom_scheme": "dark", "custom_tint": "#2a1a5e", "custom_highlight": "#ffc83d"}),
    ("Light, cream tint, teal highlight", {"custom_scheme": "light", "custom_tint": "#ffe9c2", "custom_highlight": "#00796b"}),
)
APPEARANCE_CARD = (803, 135, 803 + 429, 135 + 553)  # on Backups & settings, in a 1240 x 820 window
MENU_SIDE = (0, 0, 612, 800)  # the left half of a page, menu included

BAR, GAP = 34, 16  # height of a label, and the space between pictures put side by side
DARK_BAR, LIGHT_INK = (27, 33, 43), (230, 233, 240)
FONT = "/usr/share/fonts/truetype/ubuntu/UbuntuSans[wdth,wght].ttf"  # the font the app itself is drawn in on Linux Mint


def label_font():
    try:
        font = ImageFont.truetype(FONT, 17)
        font.set_variation_by_name("Medium")
        return font
    except OSError:
        pass
    try:
        return ImageFont.truetype("DejaVuSans.ttf", 16)
    except OSError:
        return ImageFont.load_default()


def shoot(folder: str, name: str, *options: str) -> Image.Image:
    """One picture of the app from tools/shoot.py."""
    path = os.path.join(folder, name + ".png")
    subprocess.run([sys.executable, os.path.join(TOOLS, "shoot.py"), path, "--changed", *options], check=True, stderr=subprocess.DEVNULL)
    return Image.open(path).convert("RGB")


def labelled(picture: Image.Image, label: str, bar: tuple, ink: tuple) -> Image.Image:
    """The picture with a strip above it that says what it shows, and a thin frame."""
    tile = Image.new("RGB", (picture.width, picture.height + BAR), bar)
    tile.paste(picture, (0, BAR))
    draw = ImageDraw.Draw(tile)
    draw.text((14, BAR // 2), label, font=label_font(), fill=ink, anchor="lm")
    draw.rectangle((0, 0, tile.width - 1, tile.height - 1), outline=(128, 128, 128))
    return tile


def side_by_side(tiles: list, columns: int = 2) -> Image.Image:
    """Equal-sized pictures in rows, with see-through gaps so the sheet sits on any page colour."""
    width, height = tiles[0].size
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGBA", (columns * width + (columns - 1) * GAP, rows * height + (rows - 1) * GAP), (0, 0, 0, 0))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % columns) * (width + GAP), (index // columns) * (height + GAP)))
    return sheet


def save(picture: Image.Image, path: str) -> None:
    """Save in 256 colours. A sheet with see-through gaps keeps one of the 256 for them."""
    quantize = dict(method=Image.Quantize.MAXCOVERAGE, kmeans=8, dither=Image.Dither.NONE)
    if picture.mode != "RGBA":
        picture.quantize(colors=256, **quantize).save(path, optimize=True)
        return
    small = picture.convert("RGB").quantize(colors=255, **quantize)
    small.putpalette(small.getpalette()[: 255 * 3] + [0, 0, 0])
    small.paste(255, mask=picture.getchannel("A").point(lambda alpha: 0 if alpha else 255))
    small.save(path, optimize=True, transparency=bytes([255] * 255 + [0]))


# ---- the pictures ------------------------------------------------------------


def overview(folder):
    return shoot(folder, "overview", *HELD)


def buttons(folder):
    return shoot(folder, "buttons", "--page", "buttons", "--then", PICK_RB)


def sticks(folder):
    return shoot(folder, "sticks", "--page", "sticks")


def themes(folder):
    """The Overview page in each ready-made theme, at half size."""
    tiles = []
    for name, label in THEMES:
        shot = shoot(folder, "theme-" + name, "--theme", name, *HELD)
        bar = shot.getpixel((8, 300))  # the menu's background in this theme
        title = [shot.getpixel((x, y)) for x in range(58, 176) for y in range(12, 28)]  # where the app's name is written
        ink = max(title, key=lambda colour: sum(abs(a - b) for a, b in zip(colour, bar)))
        tiles.append(labelled(shot.resize((620, 400), Image.LANCZOS), label, bar, ink))
    return side_by_side(tiles)


def custom_theme(folder):
    """The Appearance card in two custom themes."""
    tiles = []
    for index, (label, picks) in enumerate(CUSTOM_THEMES):
        shot = shoot(folder, f"custom-{index}", "--page", "settings", "--size", "1240x820", "--theme", "custom", "--prefs", json.dumps(picks))
        tiles.append(labelled(shot.crop(APPEARANCE_CARD), label, DARK_BAR, LIGHT_INK))
    return side_by_side(tiles)


def menu(folder):
    """The left half of the Lighting page with the menu expanded, and with it collapsed."""
    tiles = []
    for label, prefs in (("Menu expanded", {}), ("Menu collapsed", {"sidebar": "collapsed"})):
        shot = shoot(folder, "menu-" + label.split()[-1], "--page", "lighting", "--prefs", json.dumps(prefs))
        tiles.append(labelled(shot.crop(MENU_SIDE), label, shot.getpixel((8, 300)), LIGHT_INK))
    return side_by_side(tiles)


PICTURES = {"overview": overview, "buttons": buttons, "sticks": sticks, "themes": themes, "custom-theme": custom_theme, "menu": menu}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pictures", nargs="*", choices=[*PICTURES, []], metavar="picture", help=f"which to retake: {', '.join(PICTURES)} (default: all)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="folder to save them in (default: docs/screenshots)")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cyclone2-pictures-") as folder:
        for name in args.pictures or PICTURES:
            path = os.path.join(args.out, name + ".png")
            save(PICTURES[name](folder), path)
            print(f"{name}.png  {os.path.getsize(path):,} bytes")
    print("Look at each picture before you commit it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
