"""Reading and writing through the settings channel, against the simulated controller."""

import unittest

from cyclone2 import protocol
from cyclone2.device import WriteNotStored

from .fake_controller import DeviceCase


class Reading(DeviceCase):
    def test_reads_firmware_and_active_profile(self):
        self.assertEqual(self.pad.firmware()["controller"], "3.3.3")
        self.channel.active = 3
        self.assertEqual(self.pad.current_profile(), 3)

    def test_reads_whole_blocks(self):
        for block, stored in self.channel.blocks.items():
            self.assertEqual(self.pad.read_block(block), bytes(stored))


class Writing(DeviceCase):
    def test_only_the_changed_bytes_are_sent(self):
        current = self.pad.read_block(1)
        new = bytearray(current)
        new[100] ^= 0xFF
        new[103] ^= 0xFF
        self.assertEqual(self.pad.write_block(1, bytes(new), current), (100, 4))
        self.assertEqual(self.channel.writes_sent(), [(1, 100, 4)])
        self.assertEqual(bytes(self.channel.blocks[1]), bytes(new))

    def test_nothing_is_sent_when_nothing_changed(self):
        current = self.pad.read_block(2)
        self.assertIsNone(self.pad.write_block(2, current, current))
        self.assertEqual(self.channel.writes_sent(), [])

    def test_a_write_the_controller_did_not_keep_is_reported(self):
        current = self.pad.read_block(1)
        new = bytes([current[0] ^ 0xFF]) + current[1:]
        self.channel.refuse_writes_to.add(1)
        with self.assertRaises(WriteNotStored):
            self.pad.write_block(1, new, current)

    def test_writes_past_the_end_of_a_block_are_refused(self):
        with self.assertRaises(ValueError):
            self.pad.write_span(1, protocol.PROFILE_BLOCK_LEN - 1, b"\0\0")
        self.assertEqual(self.channel.writes_sent(), [])


class FirmwareSafety(DeviceCase):
    def test_firmware_update_commands_are_refused(self):
        for command in protocol.FORBIDDEN_COMMANDS:
            with self.assertRaises(ValueError):
                self.pad._ask(bytes((command,)), lambda reply: True)
        self.assertTrue(protocol.FORBIDDEN_COMMANDS.isdisjoint(self.channel.commands_sent()))


if __name__ == "__main__":
    unittest.main()
