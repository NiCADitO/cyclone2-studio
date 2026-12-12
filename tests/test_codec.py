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
