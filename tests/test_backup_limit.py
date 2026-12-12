"""Old automatic backups are tidied away; the user's own and the very first one never are."""

import itertools
import os
import unittest
from unittest import mock

from cyclone2 import backup, defaults, protocol

from .fake_controller import ServiceCase

SERIAL = "FAKE0001"
BLOCKS = {1: defaults.default_profile_bytes()}


class Pruning(unittest.TestCase):
    def setUp(self):
        import tempfile

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        seconds = itertools.count()
        clock = mock.patch("cyclone2.backup.time.strftime", lambda fmt: f"20260101-{next(seconds):06d}")
        clock.start()
        self.addCleanup(clock.stop)

    def save(self, note: str, automatic: bool) -> str:
        return backup.save(self.root, SERIAL, BLOCKS, {}, note, automatic)

    def notes(self) -> list[str]:
        """Notes of the backups that are left, oldest first."""
        return [entry["note"] for entry in reversed(backup.list_all(self.root, SERIAL))]

    def test_keeps_the_newest_automatic_backups(self):
        for number in range(6):
            self.save(f"auto {number}", automatic=True)
        removed = backup.prune(self.root, SERIAL, keep=3)
        self.assertEqual(self.notes(), ["auto 0", "auto 3", "auto 4", "auto 5"])  # the first one, then the newest 3
        self.assertEqual(len(removed), 2)
        self.assertFalse(any(os.path.exists(folder) for folder in removed))

    def test_never_removes_a_backup_the_user_made(self):
        self.save("auto 0", automatic=True)
        self.save("mine, early", automatic=False)
        for number in range(1, 5):
            self.save(f"auto {number}", automatic=True)
        self.save("mine, late", automatic=False)
        backup.prune(self.root, SERIAL, keep=1)
        self.assertEqual(self.notes(), ["auto 0", "mine, early", "auto 4", "mine, late"])

    def test_never_removes_the_very_first_backup(self):
        for number in range(4):
            self.save(f"auto {number}", automatic=True)
        backup.prune(self.root, SERIAL, keep=0)
        self.assertEqual(self.notes(), ["auto 0"])

    def test_nothing_is_removed_while_under_the_limit(self):
        for number in range(3):
            self.save(f"auto {number}", automatic=True)
        self.assertEqual(backup.prune(self.root, SERIAL, keep=20), [])
        self.assertEqual(len(self.notes()), 3)

    def test_backups_from_older_versions_are_told_apart_by_their_note(self):
        self.assertTrue(backup.is_automatic({"note": "Automatic: before changes"}))
        self.assertFalse(backup.is_automatic({"note": "Manual backup"}))
        self.assertFalse(backup.is_automatic({"note": "Automatic: typed by hand", "automatic": False}))

    def test_another_controllers_backups_are_left_alone(self):
        for number in range(4):
            backup.save(self.root, "OTHER", BLOCKS, {}, f"other {number}", True)
            self.save(f"auto {number}", automatic=True)
        backup.prune(self.root, SERIAL, keep=1)
        self.assertEqual(len(backup.list_all(self.root, "OTHER")), 4)
        self.assertEqual(self.notes(), ["auto 0", "auto 3"])


class InTheApp(ServiceCase):
    def test_the_app_tidies_up_after_its_own_backups_only(self):
        with mock.patch("cyclone2.service.AUTOMATIC_BACKUPS_KEPT", 2):
            self.service.make_backup("mine")
            for number in range(5):  # each reset is preceded by an automatic backup of the changed profile
                settings = self.service.get_block(1)
                settings["name"] = f"Name {number}"
                self.service.put_block(1, settings)
                self.service.reset_block(1)
        saved = self.service.list_backups()
        automatic = [entry for entry in saved if backup.is_automatic(entry)]
        self.assertEqual(len(automatic), 3)  # the first one ever, and the newest 2
        self.assertIn("mine", [entry["note"] for entry in saved])
        self.assertIn("Automatic: first time this controller was seen", [entry["note"] for entry in saved])
        for entry in saved:  # every backup still listed is complete
            self.assertEqual(set(backup.load(entry["folder"])), set(backup.ALL_BLOCKS))


if __name__ == "__main__":
    unittest.main()
