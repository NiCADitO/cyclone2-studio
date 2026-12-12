"""Settings blocks must survive decoding and encoding without a single byte changing."""

import random
import unittest

from cyclone2 import defaults, validate
from cyclone2 import profile as codec
from cyclone2.protocol import LIGHT_BLOCK, LIGHT_BLOCK_LEN, PROFILE_BLOCK_LEN


class RoundTrip(unittest.TestCase):
    def test_factory_profile_round_trips(self):
        raw = defaults.default_profile_bytes()
        self.assertEqual(len(raw), PROFILE_BLOCK_LEN)
        self.assertEqual(codec.encode_profile(codec.decode_profile(raw)), raw)

    def test_factory_lighting_round_trips(self):
        raw = defaults.default_light_bytes()
        self.assertEqual(len(raw), LIGHT_BLOCK_LEN)
        self.assertEqual(codec.encode_light(codec.decode_light(raw)), raw)

    def test_bytes_we_do_not_understand_are_kept(self):
        """Any block, even one full of values this app has no name for, comes back identical."""
        source = random.Random(2)
        for _ in range(200):
            profile = source.randbytes(PROFILE_BLOCK_LEN)
            self.assertEqual(codec.encode_profile(codec.decode_profile(profile)), profile)
            light = source.randbytes(LIGHT_BLOCK_LEN)
            self.assertEqual(codec.encode_light(codec.decode_light(light)), light)

    def test_wrong_length_is_refused(self):
        with self.assertRaises(ValueError):
            codec.decode_profile(bytes(PROFILE_BLOCK_LEN - 1))
        with self.assertRaises(ValueError):
            codec.decode_light(bytes(LIGHT_BLOCK_LEN + 1))


class Names(unittest.TestCase):
    def stored(self, name: str) -> str:
        raw = codec.encode_name(name)
        self.assertEqual(len(raw), codec.NAME_LEN)
        return raw.split(b"\0", 1)[0].decode("utf-8")

    def test_names_ending_in_a_multi_byte_character_are_kept_whole(self):
        for name in ("Racing", "Caf\u00e9", "\u00e9", "\u65e5\u672c", "FPS \U0001f3af", "Pok\u00e9mon"):
            self.assertEqual(self.stored(name), name)

    def test_long_names_are_cut_at_31_bytes(self):
        self.assertEqual(self.stored("a" * 40), "a" * 31)

    def test_a_character_cut_in_half_by_the_limit_is_dropped(self):
        self.assertEqual(self.stored("a" * 30 + "\u00e9"), "a" * 30)  # the accent would need bytes 31 and 32
        self.assertEqual(self.stored("a" * 29 + "\u00e9"), "a" * 29 + "\u00e9")  # fits exactly


class Validation(unittest.TestCase):
    def test_factory_settings_are_valid(self):
        validate.check_block(1, defaults.default_profile())
        validate.check_block(LIGHT_BLOCK, codec.decode_light(defaults.default_light_bytes()))

    def test_out_of_range_values_are_refused(self):
        settings = defaults.default_profile()
        settings["general"]["motors"]["left"] = 101
        with self.assertRaises(ValueError):
            validate.check_block(1, settings)

    def test_dead_zone_must_start_below_its_end(self):
        settings = defaults.default_profile()
        settings["sticks"]["left"]["deadzone"].update(start=60, end=40)
        with self.assertRaises(ValueError):
            validate.check_block(1, settings)


if __name__ == "__main__":
    unittest.main()
