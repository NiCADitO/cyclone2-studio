"""Reset buttons: only the button assignments of one profile or of the Shift layer go back to factory."""

import unittest

from cyclone2 import defaults, protocol
from cyclone2 import profile as codec
from cyclone2.service import Rejected

from .fake_controller import ServiceCase


def customise(settings: dict) -> dict:
    """Change button assignments and, separately, things the Buttons page does not own."""
    settings["buttons"]["A"].update(map_on=1, targets=["B", "", ""], turbo_on=1, turbo_speed=20, toggle=1)
    settings["triggers"]["RT"].update(map_on=1, targets=["KEY_SPACE", "", ""], turbo_on=1, turbo_speed=8)
    paddle = settings["paddles"]["L4"]
    paddle.update(map_on=0, targets=["", "", ""])
    paddle["macro"]["flags"] = 1
    paddle["macro"]["step_count"] = 1
    paddle["macro"]["steps"][0] = {"key": "X", "hold_ms": 120, "delay_ms": 0}
    settings["name"] = "Racing"
    settings["general"]["motors"]["left"] = 40
    settings["sticks"]["left"]["deadzone"]["start"] = 22
    settings["triggers"]["RT"]["deadzone"]["start"] = 17
    settings["triggers"]["RT"]["hair_trigger"]["start"] = 33
    return settings


class ResetButtons(ServiceCase):
    def test_only_button_assignments_go_back_to_factory(self):
        self.service.put_block(2, customise(self.service.get_block(2)))
        after = self.service.reset_block(2, "buttons")
        fresh = defaults.default_profile()
        for group in ("buttons", "paddles"):
            self.assertEqual(after[group], fresh[group])
        for field in defaults.BUTTON_FIELDS:
            self.assertEqual(after["triggers"]["RT"][field], fresh["triggers"]["RT"][field])
        # what other pages own is untouched
        self.assertEqual(after["name"], "Racing")
        self.assertEqual(after["general"]["motors"]["left"], 40)
        self.assertEqual(after["sticks"]["left"]["deadzone"]["start"], 22)
        self.assertEqual(after["triggers"]["RT"]["deadzone"]["start"], 17)
        self.assertEqual(after["triggers"]["RT"]["hair_trigger"]["start"], 33)
        self.assertEqual(codec.decode_profile(bytes(self.channel.blocks[2])), after)

    def test_a_profile_with_only_button_changes_ends_up_exactly_factory(self):
        settings = self.service.get_block(1)
        settings["buttons"]["X"].update(map_on=1, targets=["NO_FUNCTION", "", ""])
        self.service.put_block(1, settings)
        self.service.reset_block(1, "buttons")
        self.assertEqual(bytes(self.channel.blocks[1]), defaults.default_profile_bytes())

    def test_the_shift_layer_can_be_reset_too(self):
        settings = self.service.get_block(protocol.SHIFT_BLOCK)
        settings["buttons"]["Y"].update(map_on=1, targets=["KEY_F5", "", ""])
        self.service.put_block(protocol.SHIFT_BLOCK, settings)
        self.service.reset_block(protocol.SHIFT_BLOCK, "buttons")
        self.assertEqual(bytes(self.channel.blocks[protocol.SHIFT_BLOCK]), defaults.default_profile_bytes())

    def test_other_profiles_are_not_written(self):
        self.service.put_block(2, customise(self.service.get_block(2)))
        self.channel.sent.clear()
        self.service.reset_block(2, "buttons")
        self.assertEqual({block for block, _offset, _length in self.channel.writes_sent()}, {2})

    def test_a_restore_point_is_kept_first(self):
        self.service.put_block(2, customise(self.service.get_block(2)))
        before = bytes(self.channel.blocks[2])
        self.service.reset_block(2, "buttons")
        kept = [entry for entry in self.service.list_backups() if "before resetting" in entry["note"]]
        self.assertEqual(len(kept), 1)
        self.service.restore(kept[0]["id"], None)
        self.assertEqual(bytes(self.channel.blocks[2]), before)

    def test_nothing_is_written_when_the_buttons_are_already_factory(self):
        self.service.reset_block(4, "buttons")
        self.assertEqual(self.channel.writes_sent(), [])

    def test_unknown_parts_and_the_lighting_are_refused(self):
        with self.assertRaises(Rejected):
            self.service.reset_block(1, "sticks")
        with self.assertRaises(Rejected):
            self.service.reset_block(protocol.LIGHT_BLOCK, "buttons")
        self.assertEqual(self.channel.writes_sent(), [])

    def test_never_sends_a_firmware_update_command(self):
        self.service.put_block(2, customise(self.service.get_block(2)))
        self.service.reset_block(2, "buttons")
        self.assertTrue(protocol.FORBIDDEN_COMMANDS.isdisjoint(self.channel.commands_sent()))


if __name__ == "__main__":
    unittest.main()
