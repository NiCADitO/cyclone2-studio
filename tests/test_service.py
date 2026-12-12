"""The background service: connecting, backups before changes, saving and resetting."""

import os
import unittest

from cyclone2 import backup, defaults, protocol
from cyclone2.service import Rejected

from .fake_controller import ServiceCase


class Connecting(ServiceCase):
    def test_reports_the_controller(self):
        status = self.service.status()
        self.assertEqual(status["firmware"]["controller"], "3.3.3")
        self.assertEqual(status["device"]["serial"], "FAKE0001")
        self.assertEqual(status["active_profile"], 1)
        self.assertTrue(status["compat"]["tested"])

    def test_backs_up_a_controller_the_first_time_it_is_seen(self):
        saved = backup.list_all(self.backup_root)
        self.assertEqual(len(saved), 1)
        self.assertEqual(backup.load(saved[0]["folder"])[1], defaults.default_profile_bytes())


class Saving(ServiceCase):
    def test_a_change_reaches_the_controller(self):
        settings = self.service.get_block(1)
        settings["general"]["motors"]["left"] = 50
        self.service.put_block(1, settings)
        self.assertEqual(self.channel.blocks[1][32], 50)
        self.assertEqual(self.service.get_block(1)["general"]["motors"]["left"], 50)

    def test_what_was_there_before_the_first_change_can_be_restored(self):
        settings = self.service.get_block(2)
        settings["name"] = "Racing"
        self.service.put_block(2, settings)
        self.assertEqual(self.service.status()["names"][1], "Racing")
        newest = self.service.list_backups()[0]
        self.service.restore(newest["id"], None)
        self.assertEqual(bytes(self.channel.blocks[2]), defaults.default_profile_bytes())

    def test_invalid_settings_are_refused_and_nothing_is_written(self):
        settings = self.service.get_block(1)
        settings["general"]["motors"]["left"] = 250
        with self.assertRaises(Rejected):
            self.service.put_block(1, settings)
        self.assertEqual(self.channel.writes_sent(), [])

    def test_reset_puts_factory_settings_back(self):
        settings = self.service.get_block(3)
        settings["name"] = "Mine"
        self.service.put_block(3, settings)
        self.service.reset_block(3)
        self.assertEqual(bytes(self.channel.blocks[3]), defaults.default_profile_bytes())

    def test_switching_profile(self):
        self.assertEqual(self.service.set_active(4), 4)
        self.assertEqual(self.channel.active, 4)
        with self.assertRaises(Rejected):
            self.service.set_active(5)

    def test_restore_refuses_paths_outside_the_backups_folder(self):
        for backup_id in ("../../etc", "FAKE0001/../..", "/etc/passwd", ""):
            with self.assertRaises(Rejected):
                self.service.restore(backup_id, None)

    def test_a_whole_session_never_sends_a_firmware_update_command(self):
        settings = self.service.get_block(1)
        settings["name"] = "Session"
        self.service.put_block(1, settings)
        self.service.reset_block(protocol.LIGHT_BLOCK)
        self.service.make_backup("test")
        self.service.reload()
        self.assertTrue(protocol.FORBIDDEN_COMMANDS.isdisjoint(self.channel.commands_sent()))
        self.assertTrue(os.path.isdir(self.backup_root))


if __name__ == "__main__":
    unittest.main()
