"""Command line: python3 -m cyclone2 <command>

Everything here only reads from the controller, except `restore`, which
writes a saved backup back to it. For the full app run `python3 -m cyclone2.app`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import backup, compat, protocol
from .device import Cyclone2, NoController, WriteNotStored
from .transport import find_controllers


def _details(pad: Cyclone2) -> dict:
    return {
        "model": pad.info.model,
        "usb_id": f"{pad.info.vendor_id:04x}:{pad.info.product_id:04x}",
        "firmware": pad.firmware(),
        "active_profile": pad.current_profile(),
    }


def cmd_list(_args) -> int:
    controllers = find_controllers()
    if not controllers:
        print("No Cyclone 2 config channel found.")
        print("Connect it by USB cable or its dongle and hold View + Menu for 2 s until the Home light is green.")
        return 1
    for info in controllers:
        access = "ok" if info.accessible else "NO ACCESS (run install.sh again to add the access rule)"
        print(f"{info.path}  {info.vendor_id:04x}:{info.product_id:04x}  {info.model}  serial={info.serial or '-'}  access={access}")
    return 0


def cmd_info(_args) -> int:
    with Cyclone2.open_first() as pad:
        firmware = pad.firmware()
        active = pad.current_profile()
        state = pad.state(wait=1.0)
        print(f"Device     {pad.info.model}  ({pad.info.vendor_id:04x}:{pad.info.product_id:04x})  {pad.info.path}")
        print(f"Serial     {pad.info.serial or '-'}")
        print(f"Firmware   controller {firmware['controller'] or '-'}   dongle {firmware['dongle'] or '-'}")
        print(f"Profile    {active} active")
        if state:
            charging = {0: "not charging", 1: "charging", 2: "charged"}.get(state["charging"], f"state {state['charging']}")
            print(f"Battery    {state['battery']}%  ({charging})")
        else:
            print("Battery    (no live-state report received)")
        for line in compat.lines(compat.review(firmware, pad.info.product_id)):
            print(f"Note       {line}")
    return 0


def cmd_backup(args) -> int:
    with Cyclone2.open_first() as pad:
        blocks = {block: pad.read_block(block) for block in backup.ALL_BLOCKS}
        folder = backup.save(args.dir, pad.info.serial or "unknown", blocks, _details(pad), args.note)
    with open(os.path.join(folder, "manifest.json")) as handle:
        manifest = json.load(handle)
    problems = 0
    for name, entry in manifest["blocks"].items():
        problems += 0 if entry["decodes_exactly"] else 1
        print(f"  {name:9} {entry['bytes']} bytes  {'ok' if entry['decodes_exactly'] else 'ROUND-TRIP MISMATCH'}")
    print(f"Backup written to {folder}")
    return 1 if problems else 0


def cmd_backups(args) -> int:
    found = backup.list_all(args.dir)
    if not found:
        print(f"No backups in {args.dir}")
        return 0
    for entry in found:
        print(f"{entry['id']}   firmware {entry.get('firmware', {}).get('controller') or '?'}   {entry.get('note', '')}")
    return 0


def cmd_restore(args) -> int:
    folder = args.backup if os.path.isdir(args.backup) else os.path.join(args.dir, args.backup)
    stored = backup.load(folder)
    if not stored:
        print(f"error: no backup found at {folder}", file=sys.stderr)
        return 2
    with Cyclone2.open_first() as pad:
        current = {block: pad.read_block(block) for block in backup.ALL_BLOCKS}
        changed = [block for block in stored if stored[block] != current[block]]
        if not changed:
            print("The controller already matches that backup.")
            return 0
        kept = backup.save(args.dir, pad.info.serial or "unknown", current, _details(pad), "Automatic: before restoring a backup", automatic=True)
        print(f"Current settings saved to {kept}")
        for block in changed:
            span = pad.write_block(block, stored[block], current[block])
            print(f"  {protocol.BLOCK_NAMES[block]:9} restored ({span[1]} bytes from offset {span[0]})")
    return 0


def cmd_show(args) -> int:
    block = protocol.LIGHT_BLOCK if args.block == "light" else protocol.SHIFT_BLOCK if args.block == "shift" else int(args.block)
    with Cyclone2.open_first() as pad:
        raw = pad.read_block(block)
    json.dump(backup.decode_block(block, raw), sys.stdout, indent=1)
    print()
    return 0


def cmd_monitor(args) -> int:
    with Cyclone2.open_first() as pad:
        print(f"Watching the controller for {args.seconds:g} s - press buttons, move sticks.")
        last = None
        next_beat = 0.0
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            if time.monotonic() >= next_beat:
                pad.heartbeat()
                next_beat = time.monotonic() + 1.0
            state = pad.state(wait=0.2)
            if not state:
                continue
            # "physical" = what is really pressed, before remapping and dead zones
            inputs = state["physical"]
            pressed = ["SHARE" if name == "CAPTURE" else name for name, down in inputs["buttons"].items() if down]  # as the manual calls it
            pressed += ["DPAD_" + name.upper() for name, down in inputs["dpad"].items() if down]
            line = (
                f"LS{inputs['left_stick']} RS{inputs['right_stick']} "
                f"LT={inputs['left_trigger']:3} RT={inputs['right_trigger']:3} "
                f"[{' '.join(pressed)}]"
            )
            if line != last:
                print(line)
                last = line
        for report in pad.unsolicited:
            print("other report:", report[:20].hex(" "))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cyclone2", description="GameSir Cyclone 2 command-line tools")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="find attached controllers").set_defaults(run=cmd_list)
    sub.add_parser("info", help="firmware, battery and active profile").set_defaults(run=cmd_info)
    root = backup.default_root()
    save = sub.add_parser("backup", help="save everything stored on the controller to disk")
    save.add_argument("--dir", default=root, help=f"where backups are kept (default: {root})")
    save.add_argument("--note", default="Manual backup (command line)", help="a note to recognise it by")
    save.set_defaults(run=cmd_backup)
    listing = sub.add_parser("backups", help="list saved backups")
    listing.add_argument("--dir", default=root, help=f"where backups are kept (default: {root})")
    listing.set_defaults(run=cmd_backups)
    restore = sub.add_parser("restore", help="write a saved backup back to the controller")
    restore.add_argument("backup", help="a backup id from `backups`, or the path of a backup folder")
    restore.add_argument("--dir", default=root, help=f"where backups are kept (default: {root})")
    restore.set_defaults(run=cmd_restore)
    show = sub.add_parser("show", help="print one block as JSON")
    show.add_argument("block", choices=["1", "2", "3", "4", "shift", "light"])
    show.set_defaults(run=cmd_show)
    monitor = sub.add_parser("monitor", help="print live inputs")
    monitor.add_argument("seconds", nargs="?", type=float, default=10.0)
    monitor.set_defaults(run=cmd_monitor)
    args = parser.parse_args(argv)
    started_in = os.environ.get("CYCLONE2_STARTED_IN")  # the installed command moves to the app's own folder first
    if started_in and os.path.isdir(started_in):
        os.chdir(started_in)  # so that a folder typed by the user is the one they mean
    try:
        return args.run(args)
    except (NoController, WriteNotStored, OSError, ValueError) as error:  # OSError: no access, in use, no answer, unplugged, disk full
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
