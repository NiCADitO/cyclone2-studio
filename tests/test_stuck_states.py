"""Ways the app used to get stuck or show settings the controller no longer held."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

from cyclone2 import backup
from cyclone2.device import Cyclone2, WriteNotStored
from cyclone2.service import BackupFailed, Service

from .fake_controller import INFO, FakeChannel, ServiceCase


class FailedFirstPacket(unittest.TestCase):
    def test_the_channel_is_closed_again(self):
        """Otherwise its lock blocks the next attempt: "another copy is using the controller"."""
        channel = FakeChannel()
        channel.send = mock.Mock(side_effect=OSError(5, "Input/output error"))
        with mock.patch("cyclone2.device.Channel", lambda path: channel):
            with self.assertRaises(OSError):
                Cyclone2(INFO)
        self.assertTrue(channel.closed)


class BackupsCannotBeSaved(ServiceCase):
    def test_a_failed_backup_stops_the_change_and_says_why(self):
        shutil.rmtree(os.path.join(self.backup_root, INFO.serial))  # so the change needs a fresh backup
        settings = self.service.get_block(1)
        settings["name"] = "Changed"
        with mock.patch.object(backup, "save", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(BackupFailed) as raised:
                self.service.put_block(1, settings)
        self.assertIn("No space left on device", str(raised.exception))
        self.assertEqual(self.channel.writes_sent(), [])  # nothing was changed without a backup
        self.assertTrue(self.service.status()["connected"])  # and the controller was not dropped


class BackupsFolderUnusable(unittest.TestCase):
    def test_the_app_says_so_instead_of_searching_forever(self):
        channel = FakeChannel()
        with tempfile.TemporaryDirectory() as folder:
            blocker = os.path.join(folder, "a-file-not-a-folder")
            open(blocker, "w").close()
            service = Service(backup_root=os.path.join(blocker, "backups"))
            with mock.patch("cyclone2.device.Channel", lambda path: channel), \
                    mock.patch("cyclone2.service.find_controllers", lambda: [INFO]):
                service._try_connect()
        self.assertEqual(service.status()["problem"], "no_backups")
        self.assertEqual(channel.sent, [])  # the controller was not touched


class RestoreFailsPartWay(ServiceCase):
    def test_the_page_is_told_about_the_blocks_already_restored(self):
        restore_point = self.service.make_backup("before")["folder"]
        for slot in (1, 2):
            settings = self.service.get_block(slot)
            settings["name"] = f"Profile {slot}"
            self.service.put_block(slot, settings)
        events = self.service.watch()
        while not events.empty():
            events.get()

        self.channel.refuse_writes_to.add(2)  # profile 1 restores, profile 2 does not
        backup_id = f"{INFO.serial}/{os.path.basename(restore_point)}"
        with self.assertRaises(WriteNotStored):
            self.service.restore(backup_id, None)

        changed = [payload["blocks"] for kind, payload in list(events.queue) if kind == "changed"]
        self.assertEqual(changed, [["1", "2"]])
        self.assertEqual(self.service.status()["names"][:2], ["", "Profile 2"])  # what the controller really holds


if __name__ == "__main__":
    unittest.main()
