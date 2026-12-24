"""The app's long-running link to the controller.

One background thread owns the device: it connects when a controller
appears, keeps a copy of every stored block, carries out requests from the
user interface, and streams live inputs to whoever is watching. Everything
that touches the controller runs on that thread, so requests never overlap.
"""

from __future__ import annotations

import concurrent.futures
import glob
import os
import queue
import sys
import threading
import time
import traceback

from . import backup, compat, defaults, protocol, validate
from .device import Cyclone2, NoReply, WriteNotStored
from .transport import InUse, NoAccess, find_controllers

HEARTBEAT_EVERY = 1.0  # the controller streams live state for ~2 s per heartbeat
LIVE_FRAME = 1 / 60  # how often watchers are sent the newest inputs
IDLE_WAIT = 0.25
RUMBLE_LIMIT_MS = 3000

BLOCK_IDS = {"1": 1, "2": 2, "3": 3, "4": 4, "shift": protocol.SHIFT_BLOCK, "light": protocol.LIGHT_BLOCK}


class NotConnected(RuntimeError):
    """A request needs the controller and it is not attached."""


class Rejected(ValueError):
    """A request was refused because its contents are not valid."""


# The app takes a backup by itself before changes. Only the newest ones are kept (see backup.prune).
AUTOMATIC_BACKUPS_KEPT = 20


class RestoreStopped(OSError):
    """Contact with the controller was lost while a backup was being restored."""


class BackupFailed(RuntimeError):
    """A backup could not be saved, so the change that needed it was not made."""


def _compact_inputs(inputs: dict) -> dict:
    pressed = [name for name, down in inputs["buttons"].items() if down]
    pressed += ["DPAD_" + name.upper() for name, down in inputs["dpad"].items() if down]
    return {
        "ls": list(inputs["left_stick"]),
        "rs": list(inputs["right_stick"]),
        "lt": inputs["left_trigger"],
        "rt": inputs["right_trigger"],
        "pressed": pressed,
    }


def live_state(report: bytes) -> dict:
    """A state report in the small form sent to the user interface."""
    state = protocol.decode_state(report)
    return {
        "out": _compact_inputs(state["output"]),
        "phy": _compact_inputs(state["physical"]),
        "battery": state["battery"],
        "charging": state["charging"],
        "light_slot": state["light_slot"],
        "leds": list(state["leds"].values()),
        "recording": state["macro_recording"],
    }


def _usb_text(device: str, name: str) -> str:
    try:
        with open(os.path.join(device, name)) as handle:
            return handle.read().strip()
    except OSError:
        return ""


def other_mode_hint() -> str:
    """If the controller is attached in PS4 or Switch mode, say which ('' if not)."""
    for device in glob.glob("/sys/bus/usb/devices/*"):
        vendor = _usb_text(device, "idVendor")
        product = _usb_text(device, "idProduct")
        maker = _usb_text(device, "manufacturer")
        if (vendor, product) == ("054c", "09cc") and "Chicken Run" in maker:
            return "PS4"
        if (vendor, product) == ("057e", "2009") and (
            "Chicken Run" in maker or _usb_text(device, "product") == "Gamepad"
        ):
            return "Switch"
    return ""


def dongle_without_controller() -> bool:
    """True when the wireless dongle is plugged in but its controller is off or asleep.

    The dongle then shows up as USB device 3537:0575, which has no settings
    channel, and comes back as 3537:100b when the controller is switched on.
    """
    for device in glob.glob("/sys/bus/usb/devices/*"):
        if (_usb_text(device, "idVendor"), _usb_text(device, "idProduct")) == ("3537", "0575"):
            return True
    return False


def only_edits(edited, base, now):
    """`now` with only the edits made to it: whatever is the same in `edited` as in `base` was not touched."""
    if isinstance(edited, dict) and isinstance(base, dict) and isinstance(now, dict):
        return {key: only_edits(edited[key], base[key], now[key]) if key in edited and key in base else now[key] for key in now}
    if isinstance(edited, list) and isinstance(base, list) and isinstance(now, list) and len(edited) == len(base) == len(now):
        return [only_edits(*three) for three in zip(edited, base, now)]
    return now if edited == base else edited


class Service:
    def __init__(self, backup_root: str | None = None):
        self.backup_root = backup_root or backup.default_root()
        self._jobs: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="cyclone2-device", daemon=True)
        self._lock = threading.Lock()  # guards _status and _watchers
        self._status: dict = {"connected": False, "problem": "searching", "detail": "Looking for the controller..."}
        self._watchers: list[queue.Queue] = []
        self._resend_live = False
        # everything below is touched only by the device thread
        self._pad: Cyclone2 | None = None
        self._raw: dict[int, bytes] = {}
        self._firmware: dict = {}
        self._compat: dict = compat.review({"controller": compat.TESTED_FIRMWARE[0]})
        self._active = 0
        self._revision = 0
        self._next_beat = 0.0
        self._next_frame = 0.0
        self._last_live: dict | None = None
        self._rumble_until: float | None = None
        self._backed_up_this_connection = False

    # ---- lifecycle ----------------------------------------------------------

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=15)  # what is being written is finished first: a full restore takes some seconds by dongle

    # ---- called from other threads -----------------------------------------

    def status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def watch(self) -> queue.Queue:
        """Start receiving events; returns the queue they arrive on."""
        watcher: queue.Queue = queue.Queue(maxsize=256)
        with self._lock:
            self._watchers.append(watcher)
            watcher.put(("status", dict(self._status)))
        self._resend_live = True  # the newcomer needs a first frame even if nothing moves
        self._jobs.put((None, None))  # wake the device thread so the stream starts
        return watcher

    def unwatch(self, watcher: queue.Queue) -> None:
        with self._lock:
            if watcher in self._watchers:
                self._watchers.remove(watcher)

    def _request(self, work, timeout: float = 30.0):
        future: concurrent.futures.Future = concurrent.futures.Future()
        self._jobs.put((work, future))
        return future.result(timeout)

    def get_block(self, block: int) -> dict:
        return self._request(lambda: self._do_get_block(block))

    def put_block(self, block: int, settings: dict, base: dict | None = None) -> dict:
        """Store settings. With `base`, the copy they were edited from, only what was edited is changed."""
        return self._request(lambda: self._do_put_block(block, settings, base))

    def reset_block(self, block: int, part: str = "") -> dict:
        """Factory settings for a block, or with part="buttons" only for its button assignments."""
        return self._request(lambda: self._do_reset_block(block, part))

    def set_active(self, slot: int) -> int:
        return self._request(lambda: self._do_set_active(slot))

    def vibrate(self, left: int, right: int, milliseconds: int) -> None:
        return self._request(lambda: self._do_vibrate(left, right, milliseconds))

    def light_preview(self, playing: bool, frame: int) -> None:
        return self._request(lambda: self._need_pad().light_preview(bool(playing), max(0, min(8, int(frame)))))

    def macro_record(self, paddle: str, state: str) -> None:
        paddles = {"L4": 1, "R4": 2}
        states = {"cancel": 0, "start": 1, "finish": 2}
        if paddle not in paddles or state not in states:
            raise Rejected("Unknown paddle or recording step.")
        return self._request(lambda: self._need_pad().macro_record(paddles[paddle], states[state]))

    def reload(self) -> dict:
        return self._request(self._do_reload)

    def make_backup(self, note: str) -> dict:
        return self._request(lambda: self._do_backup(note))

    def list_backups(self) -> list[dict]:
        device = self.status().get("device")
        listed = backup.list_all(self.backup_root)
        for entry in listed:
            entry["this_controller"] = bool(device) and entry.get("serial") == (device["serial"] or "unknown")
        return listed

    def restore(self, backup_id: str, blocks: list[int] | None) -> dict:
        return self._request(lambda: self._do_restore(backup_id, blocks), timeout=60.0)

    # ---- device thread: main loop ------------------------------------------

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self._pad is None:
                    self._try_connect()
                    if self._pad is None:
                        self._serve_jobs_disconnected(wait=1.0)
                        continue
                self._tick()
            except OSError as error:
                # Includes NoReply (a kind of OSError): a command went unanswered after every retry.
                # Dropping the link makes the next loop reconnect and read everything again.
                self._disconnect(f"Lost contact with the controller ({error.strerror or error}).")
            except Exception as error:  # a slip in this program: this is the only thread that talks to the controller, so it goes on
                traceback.print_exc(file=sys.stderr)
                self._disconnect(f"Something went wrong inside the app ({type(error).__name__}: {error}). It is trying again.", problem="error")
                self._serve_jobs_disconnected(wait=1.0)
        if self._pad is not None:
            try:
                self._pad.vibrate(0, 0)
            except OSError:
                pass
            self._pad.close()

    def _tick(self) -> None:
        pad = self._pad
        live = self._has_watchers()
        try:
            work, future = self._jobs.get(timeout=0.008 if live else IDLE_WAIT)
        except queue.Empty:
            pass
        else:
            self._run_job(work, future)
        now = time.monotonic()
        if self._rumble_until is not None and now >= self._rumble_until:
            pad.vibrate(0, 0)
            self._rumble_until = None
        if live and now >= self._next_beat:
            pad.heartbeat()
            self._next_beat = now + HEARTBEAT_EVERY
        pad._drain_keeping_state()
        self._handle_notifications()
        if live and now >= self._next_frame and pad.last_state_report is not None:
            self._next_frame = now + LIVE_FRAME
            frame = live_state(pad.last_state_report)
            resend, self._resend_live = self._resend_live, False
            if resend or frame != self._last_live:
                previous = self._last_live
                self._last_live = frame
                self._publish("state", frame)
                if previous is None or (previous["battery"], previous["charging"]) != (frame["battery"], frame["charging"]):
                    self._set_status(battery=frame["battery"], charging=frame["charging"])

    def _run_job(self, work, future) -> None:
        if work is None:
            return
        try:
            result = work()
        except OSError as error:
            future.set_exception(NotConnected(str(error) if isinstance(error, RestoreStopped) else "Lost contact with the controller."))
            raise error
        except Exception as error:  # reported to the caller, the thread keeps going
            future.set_exception(error)
        else:
            future.set_result(result)

    def _serve_jobs_disconnected(self, wait: float) -> None:
        deadline = time.monotonic() + wait
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or self._stop.is_set():
                return
            try:
                work, future = self._jobs.get(timeout=min(remaining, 0.2))
            except queue.Empty:
                continue
            if future is not None:
                future.set_exception(NotConnected(self.status().get("detail") or "The controller is not connected."))

    # ---- device thread: connecting -----------------------------------------

    def _try_connect(self) -> None:
        controllers = find_controllers()
        if not controllers:
            mode = other_mode_hint()
            if mode:
                self._set_status(
                    connected=False,
                    problem="wrong_mode",
                    detail=f"The controller is in {mode} mode. Hold View + Menu for 2 seconds until the Home light turns green.",
                )
            elif dongle_without_controller():
                self._set_status(
                    connected=False,
                    problem="asleep",
                    detail="The dongle is plugged in, but the controller is off or asleep. Switch the controller on; this page carries on by itself.",
                )
            else:
                self._set_status(
                    connected=False,
                    problem="not_found",
                    detail="No Cyclone 2 found. Plug it in with a USB cable (or plug in its dongle).",
                )
            return
        # Nothing is changed without a backup, so there is no point connecting if none can be kept.
        try:
            os.makedirs(self.backup_root, exist_ok=True)
            writable = os.access(self.backup_root, os.W_OK | os.X_OK)
        except OSError:
            writable = False
        if not writable:
            self._no_backups()
            return
        usable = [info for info in controllers if info.accessible]
        if not usable:
            self._set_status(
                connected=False,
                problem="no_access",
                detail="The controller is plugged in but this account may not open it. Run the installer again to add the access rule, then unplug and replug the controller.",
            )
            return
        try:
            pad = Cyclone2(usable[0])
        except InUse:
            self._set_status(
                connected=False,
                problem="in_use",
                detail="Another copy of this app is already using the controller. Close it, and this one will carry on.",
            )
            return
        except (NoAccess, OSError) as error:
            self._set_status(connected=False, problem="no_access", detail=str(error))
            return
        try:
            self._pad = pad
            self._load_everything()
            state = pad.state(wait=0.5)
        except (OSError, NoReply) as error:
            pad.close()
            self._pad = None
            self._set_status(connected=False, problem="error", detail=f"The controller did not answer ({error}).")
            return
        self._backed_up_this_connection = False
        self._last_live = None
        info = pad.info
        try:
            if not backup.list_all(self.backup_root, info.serial or "unknown"):
                self._save_backup(backup.FIRST_NOTE, automatic=True)
        except (BackupFailed, OSError):
            pad.close()
            self._pad = None
            self._raw = {}
            self._no_backups()
            return
        self._set_status(
            connected=True,
            problem="",
            detail="",
            device={
                "model": info.model,
                "usb_id": f"{info.vendor_id:04x}:{info.product_id:04x}",
                "serial": info.serial,
                "path": info.path,
            },
            firmware=self._firmware,
            compat=self._compat,
            active_profile=self._active,
            names=self._names(),
            revision=self._revision,
            battery=state["battery"] if state else None,
            charging=state["charging"] if state else None,
            backup_root=self.backup_root,
        )

    def _no_backups(self) -> None:
        self._set_status(
            connected=False,
            problem="no_backups",
            detail=f"Backups cannot be saved in {self.backup_root}. The app does not change a controller it cannot "
            "back up first. Check that the folder can be written to and the disk is not full; this page carries on by itself.",
        )

    def _disconnect(self, detail: str, problem: str = "not_found") -> None:
        if self._pad is not None:
            self._pad.close()
        self._pad = None
        self._raw = {}
        self._rumble_until = None
        self._set_status(connected=False, problem=problem, detail=detail)

    def _load_everything(self) -> None:
        pad = self._pad
        self._firmware = pad.firmware()
        self._active = pad.current_profile()
        self._raw = {block: pad.read_block(block) for block in backup.ALL_BLOCKS}
        self._compat = compat.review(self._firmware, pad.info.product_id, self._raw)
        self._revision += 1

    # ---- device thread: notifications from the controller ------------------

    def _handle_notifications(self) -> None:
        pad = self._pad
        changed: set[int] = set()
        for _ in range(16):  # bounded: each re-read can surface more
            if not pad.unsolicited:
                break
            report = pad.unsolicited.pop(0)
            if protocol.command_of(report) != protocol.CMD_PROFILE_CHANGED:
                continue
            block = report[2]
            offset = (report[3] << 8) | report[4]
            length = (report[5] << 8) | report[6]
            if block == protocol.ACTIVE_PROFILE_MARKER:
                self._active = pad.current_profile()
                self._set_status(active_profile=self._active)
            elif block in self._raw:
                total = protocol.block_length(block)
                offset = min(offset, total)
                length = min(length, total - offset)
                data = bytearray(self._raw[block])
                for piece_offset, piece_length in protocol.chunks(length, offset):
                    data[piece_offset : piece_offset + piece_length] = pad.read_span(block, piece_offset, piece_length)
                if bytes(data) != self._raw[block]:
                    self._raw[block] = bytes(data)
                    changed.add(block)
        pad.unsolicited.clear()
        if changed:
            self._blocks_changed(sorted(changed), by="controller")

    # ---- device thread: requests --------------------------------------------

    def _need_pad(self) -> Cyclone2:
        if self._pad is None:
            raise NotConnected("The controller is not connected.")
        return self._pad

    def _do_get_block(self, block: int) -> dict:
        self._need_pad()
        return backup.decode_block(block, self._raw[block])

    def _write(self, block: int, new: bytes) -> None:
        pad = self._need_pad()
        if new == self._raw[block]:
            return
        self._backup_before_first_change()
        try:
            pad.write_block(block, new, self._raw[block])
        except WriteNotStored:
            self._raw[block] = pad.read_block(block)
            raise
        self._raw[block] = new

    def _write_and_tell(self, block: int, new: bytes, by: str) -> None:
        before = self._raw[block]
        try:
            self._write(block, new)
        finally:  # also when it was refused part way: every page then shows what the controller holds now
            if self._raw.get(block, before) != before:
                self._blocks_changed([block], by=by)

    def _do_put_block(self, block: int, settings: dict, base: dict | None = None) -> dict:
        self._need_pad()
        try:
            if base is not None:
                settings = only_edits(settings, base, backup.decode_block(block, self._raw[block]))
            validate.check_block(block, settings)
            new = backup.encode_block(block, settings)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError) as error:
            raise Rejected(f"Those settings are not valid: {error}") from error
        self._write_and_tell(block, new, by="app")
        return backup.decode_block(block, self._raw[block])

    def _do_reset_block(self, block: int, part: str = "") -> dict:
        self._need_pad()
        if part not in ("", "buttons") or (part and block == protocol.LIGHT_BLOCK):
            raise Rejected("That part of the settings cannot be reset on its own.")
        self._read_again([block])
        if block == protocol.LIGHT_BLOCK:
            new = defaults.default_light_bytes()
        elif part == "buttons":
            new = defaults.reset_buttons(self._raw[block])
        else:
            new = defaults.default_profile_bytes()
        if new != self._raw[block]:
            what = protocol.BLOCK_NAMES[block]
            if part == "buttons":
                what = "the buttons of " + ("the Shift layer" if block == protocol.SHIFT_BLOCK else f"profile {block}")
            self._backup_if_new(f"Automatic: before resetting {what}")
            self._write_and_tell(block, new, by="reset")
        return backup.decode_block(block, self._raw[block])

    def _do_set_active(self, slot: int) -> int:
        pad = self._need_pad()
        if slot not in protocol.PROFILE_SLOTS:
            raise Rejected("Profile must be 1 to 4.")
        self._active = pad.switch_profile(slot)
        self._set_status(active_profile=self._active)
        return self._active

    def _do_vibrate(self, left: int, right: int, milliseconds: int) -> None:
        pad = self._need_pad()
        left = max(0, min(255, int(left)))
        right = max(0, min(255, int(right)))
        milliseconds = max(0, min(RUMBLE_LIMIT_MS, int(milliseconds)))
        pad.vibrate(left, right)
        if left or right:
            self._rumble_until = time.monotonic() + milliseconds / 1000
        else:
            self._rumble_until = None

    def _do_reload(self) -> dict:
        self._need_pad()
        self._load_everything()
        self._set_status(active_profile=self._active, firmware=self._firmware, compat=self._compat)
        self._blocks_changed(list(backup.ALL_BLOCKS), by="reload")
        return self.status()

    def _do_backup(self, note: str) -> dict:
        self._need_pad()
        moved = self._read_again()
        if moved:  # changed without the app hearing of it: the pages must not go on from their old copy
            self._blocks_changed(moved, by="controller")
        folder = self._save_backup(str(note)[:120] or "Manual backup")
        return {"folder": folder}

    def _do_restore(self, backup_id: str, blocks: list[int] | None) -> dict:
        self._need_pad()
        # Only a backup that is in the list. No path is ever made from what the request says.
        folder = next((entry["folder"] for entry in backup.list_all(self.backup_root) if entry["id"] == backup_id), None)
        if folder is None:
            raise Rejected("Unknown backup.")
        try:
            stored = backup.load(folder)
        except (OSError, ValueError) as error:
            raise Rejected(f"That backup cannot be read: {error}") from error
        wanted = [block for block in (blocks or backup.ALL_BLOCKS) if block in stored]
        if not wanted:
            raise Rejected("That backup holds none of the requested settings.")
        changed = self._read_again()  # what the controller really holds, not what the app remembers
        if any(stored[block] != self._raw[block] for block in wanted):
            self._backup_if_new("Automatic: before restoring a backup")
        restored = []
        try:
            for block in wanted:
                if stored[block] != self._raw[block]:
                    changed.append(block)  # listed before writing: a refused write is read back and shown too
                    self._write(block, stored[block])
                    restored.append(protocol.BLOCK_NAMES[block])
        except (OSError, WriteNotStored) as error:
            done = f"Restored so far: {', '.join(restored)}." if restored else "Nothing was restored completely."
            kind = RestoreStopped if isinstance(error, OSError) else WriteNotStored
            raise kind(f"The restore stopped part way. {done} Restore the same backup again to finish it.") from error
        finally:
            if changed:  # also when a later block failed, so the page shows what the controller holds now
                self._blocks_changed(sorted(set(changed)), by="restore")
        return {"restored": restored}

    def _read_again(self, blocks=backup.ALL_BLOCKS) -> list[int]:
        """Read blocks from the controller; returns the ones that are not what the app had."""
        fresh = {block: self._pad.read_block(block) for block in blocks}
        moved = [block for block in blocks if fresh[block] != self._raw.get(block)]
        self._raw = {**self._raw, **fresh}
        return moved

    # ---- device thread: helpers ---------------------------------------------

    def _names(self) -> list[str]:
        names = []
        for slot in protocol.PROFILE_SLOTS:
            raw = self._raw.get(slot, b"")
            names.append(raw[:32].split(b"\0", 1)[0].decode("utf-8", errors="replace"))
        return names

    def _blocks_changed(self, blocks: list[int], by: str) -> None:
        self._revision += 1
        if not self._compat["tested"]:  # the look at the stored settings follows what is stored now
            self._compat = compat.review(self._firmware, self._pad.info.product_id, self._raw)
        self._set_status(names=self._names(), revision=self._revision, compat=self._compat)
        ids = [key for key, number in BLOCK_IDS.items() if number in blocks]
        self._publish("changed", {"blocks": ids, "by": by, "revision": self._revision})

    def _save_backup(self, note: str, automatic: bool = False) -> str:
        info = self._pad.info
        details = {
            "model": info.model,
            "usb_id": f"{info.vendor_id:04x}:{info.product_id:04x}",
            "firmware": self._firmware,
            "active_profile": self._active,
        }
        try:
            folder = backup.save(self.backup_root, info.serial or "unknown", dict(self._raw), details, note, automatic)
        except OSError as error:
            # Not "lost contact with the controller": the controller is fine, the disk is the problem.
            raise BackupFailed(
                f"A backup could not be saved in {self.backup_root} ({error.strerror or error}). Nothing was changed."
            ) from error
        if automatic:
            try:
                backup.prune(self.backup_root, info.serial or "unknown", AUTOMATIC_BACKUPS_KEPT)
            except OSError:
                pass  # tidying up old backups is never a reason to stop a change
        return folder

    def _backup_if_new(self, note: str) -> None:
        """Keep a restore point of what is on the controller now, unless the newest one already matches."""
        try:
            existing = backup.list_all(self.backup_root, self._pad.info.serial or "unknown")
        except OSError:
            existing = []
        if existing:
            try:
                if backup.load(existing[0]["folder"]) == self._raw:
                    return
            except (OSError, ValueError):
                pass
        self._save_backup(note, automatic=True)

    def _backup_before_first_change(self) -> None:
        """Once per connection, keep a restore point from just before the first change."""
        if self._backed_up_this_connection:
            return
        self._backup_if_new("Automatic: before changes")
        self._backed_up_this_connection = True  # only now that it worked: until then every change is refused

    def _has_watchers(self) -> bool:
        with self._lock:
            return bool(self._watchers)

    def _set_status(self, **fields) -> None:
        with self._lock:
            self._status.update(fields)
            snapshot = dict(self._status)
        self._publish("status", snapshot)

    def _publish(self, kind: str, payload: dict) -> None:
        with self._lock:
            watchers = list(self._watchers)
        for watcher in watchers:
            try:
                watcher.put_nowait((kind, payload))
            except queue.Full:
                if kind != "state":  # live frames may be skipped, everything else must arrive
                    try:
                        watcher.get_nowait()
                        watcher.put_nowait((kind, payload))
                    except (queue.Empty, queue.Full):
                        pass
