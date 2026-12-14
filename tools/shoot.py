#!/usr/bin/env python3
"""Take a picture of the app as its window draws it, on the simulated controller.

    python3 tools/shoot.py overview.png --pressed A,LB,DPAD_LEFT,L4
    python3 tools/shoot.py sticks.png --page sticks --theme ocean --measure

The app runs for real, but against the simulated controller the tests use
(tests/fake_controller.py), and it keeps its backups and choices in a
temporary folder that is deleted afterwards. A real controller, your backups
and your preferences are never touched.

Needs the window libraries (GTK 3 and WebKit2GTK 4.1) and a desktop session.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ("overview", "buttons", "sticks", "triggers", "vibration", "motion", "lighting", "settings")
PROFILE_NAMES = ("Racing", "Shooter", "Platformers", "Emulators")
GIVE_UP_AFTER_SECONDS = 60
# How long the page is left alone before the picture is taken. The window's scrollbar hint takes about
# three seconds to fade; waiting it out is what makes two runs give exactly the same picture.
SETTLE_MS = 3500

# Where each button sits in a 10-byte input block of the live report: (byte, bit).
# start() checks this against the app's own decoder, so the two cannot drift apart unnoticed.
BUTTON_BITS = {
    "X": (5, 4), "A": (5, 5), "B": (5, 6), "Y": (5, 7),
    "LB": (6, 0), "RB": (6, 1), "LT": (6, 2), "RT": (6, 3), "VIEW": (6, 4), "MENU": (6, 5), "LS": (6, 6), "RS": (6, 7),
    "HOME": (7, 0), "CAPTURE": (7, 1), "L4": (7, 3), "R4": (7, 4), "M": (7, 5),
}
DPAD = {"DPAD_UP": 0, "DPAD_RIGHT": 2, "DPAD_DOWN": 4, "DPAD_LEFT": 6}
PHYSICAL_ONLY = ("L4", "R4", "M")  # games never see these, so only the "physically pressed" half reports them
# --no-controller: what the app finds when it looks for a reason, as (other mode, dongle without its controller)
NOTHING_CONNECTED = {"missing": ("", False), "asleep": ("", True), "ps4": ("PS4", False), "switch": ("Switch", False)}

# Runs in the page: wait until the app has drawn itself, go to the page asked for,
# do what --then says, and leave a note in window.__shot for the poll below.
PAGE_SCRIPT = """
window.__shot = 'busy';
(async () => {
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  while (!(%(ready)s)) await sleep(100);
  %(steps)s
  await sleep(%(settle)d);
  window.__shot = 'ready';
})().catch((error) => { window.__shot = 'error: ' + error; });
'started';  // the script's own result: plain text, which is all the window can hand back
"""


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", help="where to save the picture (PNG)")
    parser.add_argument("--page", choices=PAGES, default="overview", help="page to show (default: overview)")
    parser.add_argument("--size", default="1240x800", help="window size as WIDTHxHEIGHT (default: 1240x800)")
    parser.add_argument("--theme", help="theme the app starts in, as stored: emerald, ocean, ember, amethyst, daylight, contrast or custom")
    parser.add_argument("--prefs", default="{}", help='other stored choices as JSON, for example \'{"sidebar": "collapsed"}\'')
    parser.add_argument("--pressed", default="", help="buttons held down, for example A,LB,DPAD_LEFT,L4")
    parser.add_argument("--left-stick", help="where the left stick is, as X,Y from 0 to 255 (the centre is 128,128)")
    parser.add_argument("--battery", type=int, help="battery level in percent (default: 87)")
    parser.add_argument("--charging", action="store_true", help="show the controller as charging")
    parser.add_argument("--changed", action="store_true", help="give profile 1 a few changed buttons, so the pages are not all defaults")
    parser.add_argument("--no-controller", nargs="?", const="missing", choices=tuple(NOTHING_CONNECTED), metavar="WHY",
                        help="show the app with no controller to talk to. WHY is missing (the default), asleep (only the dongle is there), ps4 or switch (the controller is in another mode)")
    parser.add_argument("--then", default="", help="JavaScript to run once the page is up; it may use await and sleep(ms)")
    parser.add_argument("--measure", action="store_true", help="also print what tools/measure.js finds on the page, as JSON")
    args = parser.parse_args()
    try:
        args.width, args.height = (int(part) for part in args.size.lower().split("x"))
        args.prefs = dict(json.loads(args.prefs))
        args.pressed = [name.strip().upper() for name in args.pressed.split(",") if name.strip()]
        args.left_stick = tuple(int(part) for part in args.left_stick.split(",")) if args.left_stick else None
    except (TypeError, ValueError) as error:
        parser.error(f"could not read --size, --prefs or --left-stick: {error}")
    unknown = [name for name in args.pressed if name not in BUTTON_BITS and name not in DPAD]
    if unknown:
        parser.error(f"unknown button {', '.join(unknown)}; the names are {', '.join([*BUTTON_BITS, *DPAD])}")
    if sum(name in DPAD for name in args.pressed) > 1:
        parser.error("--pressed takes one D-pad direction at a time")
    if args.left_stick and (len(args.left_stick) != 2 or not all(0 <= value <= 255 for value in args.left_stick)):
        parser.error("--left-stick takes two numbers from 0 to 255, for example 58,49")
    return args


def with_inputs(report: bytes, pressed: list[str], left_stick: tuple[int, int] | None, charging: bool) -> bytes:
    """The live report with these buttons held, in both its halves (what games get, what is physically pressed)."""
    report = bytearray(report)
    for base, physical in ((0, False), (53, True)):
        for name in pressed:
            if name in DPAD:
                report[base + 5] = (report[base + 5] & 0xF0) | DPAD[name]
            elif physical or name not in PHYSICAL_ONLY:
                byte, bit = BUTTON_BITS[name]
                report[base + byte] |= 1 << bit
        if left_stick:
            report[base + 1], report[base + 2] = left_stick
    if charging:
        report[35] = 1
    return bytes(report)


def start(args: argparse.Namespace, scratch: str):
    """Start the app's own service on a simulated controller; returns (address, stop)."""
    os.environ["XDG_DATA_HOME"] = os.path.join(scratch, "data")  # backups
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")  # the app's own choices
    sys.path.insert(0, ROOT)
    from cyclone2 import app, device, prefs, protocol, service
    from cyclone2 import profile as codec
    from tests import fake_controller

    stored = {**({"theme": args.theme} if args.theme else {}), **args.prefs}
    if stored:
        try:
            prefs.save(stored)  # refuses anything the app itself would refuse
        except ValueError as error:
            raise SystemExit(f"--theme or --prefs: {error}") from None

    channel = fake_controller.FakeChannel()
    for slot, name in enumerate(PROFILE_NAMES, start=1):
        channel.blocks[slot][0:32] = name.encode().ljust(32, b"\0")
    if args.changed:
        settings = codec.decode_profile(bytes(channel.blocks[1]))
        settings["paddles"]["L4"].update(map_on=1, targets=["A", "", ""])
        settings["paddles"]["R4"].update(map_on=1, targets=["LS", "", ""])
        settings["buttons"]["RB"].update(turbo_on=1, turbo_speed=12)
        channel.blocks[1][:] = codec.encode_profile(settings)
    if args.battery is not None:
        channel.battery = args.battery
    if args.pressed or args.left_stick or args.charging:
        plain = channel._state_report
        channel._state_report = lambda: with_inputs(plain(), args.pressed, args.left_stick, args.charging)
        seen = protocol.decode_state(channel._state_report())["physical"]
        down = {name for name, held in seen["buttons"].items() if held} | {"DPAD_" + way.upper() for way, held in seen["dpad"].items() if held}
        if down != set(args.pressed):
            raise SystemExit(f"the app would read {sorted(down)} as pressed, not {sorted(args.pressed)}: BUTTON_BITS is out of date")

    # The same swaps the tests make. After them nothing in the app can open a real controller,
    # or even look at what is plugged into this computer.
    device.Channel = lambda path: channel
    device.find_controllers = service.find_controllers = lambda: [] if args.no_controller else [fake_controller.INFO]
    other_mode, dongle_only = NOTHING_CONNECTED[args.no_controller or "missing"]
    service.other_mode_hint = lambda: other_mode
    service.dongle_without_controller = lambda: dongle_only
    return app.start_backend(0)


def main() -> int:
    args = arguments()
    os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")  # the same switch the app's own window sets
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    scratch = tempfile.mkdtemp(prefix="cyclone2-shoot-")
    try:
        url, stop = start(args, scratch)
    except BaseException:
        shutil.rmtree(scratch, ignore_errors=True)
        raise
    result = {"code": 1, "started": False}

    window = Gtk.OffscreenWindow()
    window.set_default_size(args.width, args.height)
    view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())  # keeps no cache or site data on disk
    window.add(view)
    window.show_all()

    def finish(code: int, message: str = "") -> bool:
        if message:
            print(message, file=sys.stderr)
        result["code"] = code
        Gtk.main_quit()
        return False

    def run(script: str, then) -> None:
        """Run JavaScript in the page and hand its result, as text, to `then`."""

        def done(_view, outcome):
            try:
                value = view.evaluate_javascript_finish(outcome).to_string()
            except GLib.Error as error:
                finish(1, f"the page could not run a script: {error.message}")
            else:
                then(value)

        view.evaluate_javascript(script, -1, None, None, None, done)

    def measured(value: str) -> None:
        print(json.dumps(json.loads(value), ensure_ascii=False, indent=2))
        finish(0)

    def snapped(_view, outcome) -> None:
        surface = view.get_snapshot_finish(outcome)
        surface.write_to_png(args.out)
        print(f"saved {args.out} ({surface.get_width()} x {surface.get_height()})", file=sys.stderr)
        if args.measure:
            with open(os.path.join(ROOT, "tools", "measure.js"), encoding="utf-8") as handle:
                run(handle.read(), measured)
        else:
            finish(0)

    def polled(value: str) -> None:
        if value == "ready":
            view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, snapped)
        elif value.startswith("error"):
            finish(1, f"--then failed in the page: {value}")
        else:
            GLib.timeout_add(250, poll)

    def poll() -> bool:
        run("String(window.__shot)", polled)
        return False

    def loaded(_view, event) -> None:
        if event != WebKit2.LoadEvent.FINISHED or result["started"]:
            return
        result["started"] = True
        if args.no_controller:
            ready, steps = "document.querySelector('.offline h1')", args.then
        else:
            ready = "document.querySelectorAll('.tab').length >= 4"
            steps = f"location.hash = '#{args.page}'; await sleep(800);\n  {args.then}"
        run(PAGE_SCRIPT % {"ready": ready, "steps": steps, "settle": SETTLE_MS}, lambda _value: poll())

    view.connect("load-changed", loaded)
    view.connect("load-failed", lambda *_: finish(1, "the app's page did not load"))
    GLib.timeout_add_seconds(GIVE_UP_AFTER_SECONDS, lambda: finish(1, f"gave up after {GIVE_UP_AFTER_SECONDS} seconds: the page never got ready"))
    view.load_uri(url)
    try:
        Gtk.main()
    finally:
        stop()
        shutil.rmtree(scratch, ignore_errors=True)
    return result["code"]


if __name__ == "__main__":
    sys.exit(main())
