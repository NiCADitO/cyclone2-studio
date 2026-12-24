"""Backups must survive a wrong clock, damage and odd files, and a restore must be honest about what it did."""

import contextlib
import dataclasses
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from cyclone2 import __main__ as command_line
from cyclone2 import backup, defaults, protocol
from cyclone2.device import WriteNotStored
from cyclone2.service import NotConnected, Rejected

from .fake_controller import INFO, ServiceCase

BLOCKS = {1: defaults.default_profile_bytes(), protocol.LIGHT_BLOCK: defaults.default_light_bytes()}


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def save(self, note="", at="20261223-180000"):
        with mock.patch("cyclone2.backup.time.strftime", lambda _format: at):
            return backup.save(self.root, "S", BLOCKS, {}, note, automatic=True)

    def test_a_clock_that_was_behind_does_not_cost_the_first_backup(self):
        first = self.save(backup.FIRST_NOTE)
        self.save("the clock said 2020", at="20200101-000000")
        for day in range(1, 29):
            self.save("later", at=f"202701{day:02d}-180000")
            backup.prune(self.root, "S", keep=20)
        self.assertTrue(os.path.isdir(first))
        self.assertEqual(len(backup.list_all(self.root, "S")), 22)  # the 20 newest, the first, and the one that looks oldest

    def test_newest_first_also_within_one_second_and_whatever_the_folder_is_called(self):
        for note in ("a", "b", "c"):
            folder = self.save(note)
        os.rename(folder, os.path.join(self.root, "S", "A name of my own"))
        self.save("earlier", at="20260101-000000")
        self.assertEqual([entry["note"] for entry in backup.list_all(self.root, "S")][-1], "earlier")
        self.assertEqual([entry["note"] for entry in backup.list_all(self.root, "S") if entry["note"] in "ab"], ["b", "a"])

    def test_damage_is_noticed(self):
        folder = self.save()
        self.assertEqual(backup.load(folder), BLOCKS)
        with open(os.path.join(folder, "profile1.bin"), "r+b") as handle:
            handle.seek(100)
            handle.write(bytes(range(1, 64)))
        with self.assertRaisesRegex(ValueError, "it is damaged.*profile1"):
            backup.load(folder)

    def test_a_missing_part_is_not_passed_over(self):
        folder = self.save()
        os.remove(os.path.join(folder, "light.bin"))
        with self.assertRaisesRegex(ValueError, "light.bin is missing"):
            backup.load(folder)

    def test_a_backup_from_before_checksums_still_loads(self):
        folder = self.save()
        path = os.path.join(folder, "manifest.json")
        with open(path) as handle:
            manifest = json.load(handle)
        for about in manifest["blocks"].values():
            del about["sha256"]
        with open(path, "w") as handle:
            json.dump(manifest, handle)
        with open(os.path.join(folder, "light.json"), "w") as handle:
            handle.write("{}")  # the readable copy may name things differently from today's
        self.assertEqual(backup.load(folder), BLOCKS)

    def test_odd_files_among_the_backups_are_passed_over(self):
        good = self.save()
        for number, text in enumerate(("[]", "null", "7", '"x"', "{", "", "[" * 100000)):
            os.makedirs(os.path.join(self.root, "S", f"odd{number}"))
            with open(os.path.join(self.root, "S", f"odd{number}", "manifest.json"), "w") as handle:
                handle.write(text)
        self.assertEqual([entry["folder"] for entry in backup.list_all(self.root)], [good])
        with open(os.path.join(good, "manifest.json"), "w") as handle:
            json.dump({"taken": 5, "firmware": None, "note": None}, handle)
        self.assertEqual([entry["taken"] for entry in backup.list_all(self.root)], ["5"])


class InTheApp(ServiceCase):
    def made(self) -> str:
        return os.path.basename(self.service.make_backup("mine")["folder"])

    def on_the_controller(self, block, data):
        """Something on the controller changes without the app hearing of it."""
        self.channel.blocks[block][: len(data)] = data

    def test_a_restore_goes_by_what_the_controller_really_holds(self):
        name = self.made()
        self.on_the_controller(1, b"OnPad")
        self.assertEqual(self.service.restore(f"{INFO.serial}/{name}", None), {"restored": ["profile1"]})
        self.assertEqual(bytes(self.channel.blocks[1][:5]), bytes(5))
        kept = [backup.load(entry["folder"])[1] for entry in self.service.list_backups()]
        self.assertTrue(any(raw.startswith(b"OnPad") for raw in kept), "what was there before the restore is in no backup")

    def test_a_reset_backs_up_what_the_controller_really_holds(self):
        self.on_the_controller(2, b"OnPad")
        self.service.reset_block(2)
        kept = [backup.load(entry["folder"])[2] for entry in self.service.list_backups()]
        self.assertTrue(any(raw.startswith(b"OnPad") for raw in kept))

    def test_a_backup_tells_the_page_what_it_found_changed(self):
        self.on_the_controller(3, b"OnPad")
        watcher = self.service.watch()
        self.addCleanup(self.service.unwatch, watcher)
        self.made()
        kind = ""
        while kind != "changed":  # raises queue.Empty if the pages are never told
            kind, news = watcher.get(timeout=2)
        self.assertEqual(news["blocks"], ["3"])

    def stop_after_first(self, error):
        """A backup that differs in two profiles; writing the second one fails."""
        self.service.reset_block(1)
        for slot in (1, 2):
            settings = self.service.get_block(slot)
            settings["name"] = "Old"
            self.service.put_block(slot, settings)
        name = self.made()
        for slot in (1, 2):
            self.service.reset_block(slot)
        write_block = self.service._pad.write_block

        def failing(block, new, old):
            if block == 2:
                raise error
            return write_block(block, new, old)

        self.service._pad.write_block = failing
        return f"{INFO.serial}/{name}"

    def test_a_restore_that_loses_the_controller_says_how_far_it_got(self):
        name = self.stop_after_first(OSError(19, "No such device"))
        with self.assertRaisesRegex(NotConnected, "stopped part way. Restored so far: profile1. Restore the same backup again"):
            self.service.restore(name, None)
        self.wait_until(lambda: self.service.status()["connected"], "the service to connect again")
        self.assertEqual(self.service.restore(name, None), {"restored": ["profile2"]})

    def test_a_restore_that_is_refused_says_how_far_it_got(self):
        name = self.stop_after_first(WriteNotStored("block 2"))
        with self.assertRaisesRegex(WriteNotStored, "Restored so far: profile1"):
            self.service.restore(name, None)
        self.assertTrue(self.service.status()["connected"])

    def test_a_folder_with_a_name_of_your_own_can_be_restored_and_nothing_outside_the_list_can(self):
        folder = self.service.make_backup("mine")["folder"]
        os.rename(folder, os.path.join(os.path.dirname(folder), "Before the tournament"))
        self.assertEqual(self.service.restore(f"{INFO.serial}/Before the tournament", None), {"restored": []})
        for bad in ("", "..", "../..", f"{INFO.serial}/..", f"{INFO.serial}/nope", "/etc"):
            with self.assertRaises(Rejected):
                self.service.restore(bad, None)

    def test_an_unexpected_error_does_not_end_the_app(self):
        with mock.patch.object(self.service, "_handle_notifications", side_effect=TypeError("a slip")), contextlib.redirect_stderr(io.StringIO()):
            self.wait_until(lambda: "a slip" in self.service.status()["detail"], "the error to be shown")
        self.wait_until(lambda: self.service.status()["connected"], "the service to connect again")


class NoSerial(ServiceCase):
    def setUp(self):
        patcher = mock.patch("tests.fake_controller.INFO", dataclasses.replace(INFO, serial=""))
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()

    def test_the_backups_of_a_controller_without_a_serial_number_are_shown(self):
        self.assertTrue(self.service.list_backups()[0]["this_controller"])


class CommandLine(unittest.TestCase):
    def test_a_folder_typed_by_the_user_is_the_one_they_mean(self):
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        seen = []
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.dict(os.environ, {"CYCLONE2_STARTED_IN": folder}), \
                    mock.patch("cyclone2.__main__.cmd_backups", side_effect=lambda _args: seen.append(os.getcwd()) or 0):
                command_line.main(["backups", "--dir", "mine"])
            os.chdir(before)
            self.assertEqual(seen, [os.path.realpath(folder)])

    def test_a_folder_that_cannot_be_written_is_a_sentence_not_a_crash(self):
        with mock.patch("cyclone2.__main__.cmd_backup", side_effect=PermissionError(13, "Permission denied")), \
                contextlib.redirect_stderr(io.StringIO()) as shown:
            self.assertEqual(command_line.main(["backup"]), 2)
        self.assertIn("error: ", shown.getvalue())


if __name__ == "__main__":
    unittest.main()
