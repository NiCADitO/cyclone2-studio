"""The app's own preferences: kept in a small file, never on the controller."""

import json
import os
import re
import stat
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request

from cyclone2 import prefs, themes
from cyclone2.server import TOKEN_HEADER, make_server

from .fake_controller import ServiceCase

DEFAULTS = {"sidebar": "open", "theme": "emerald", "custom_scheme": "dark", "custom_tint": "", "custom_highlight": ""}


class PreferencesFile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "app", "preferences.json")

    def test_defaults_when_there_is_no_file(self):
        self.assertEqual(prefs.load(self.path), DEFAULTS)

    def test_a_saved_choice_is_read_back(self):
        self.assertEqual(prefs.save({"sidebar": "collapsed"}, self.path), {**DEFAULTS, "sidebar": "collapsed"})
        self.assertEqual(prefs.load(self.path), {**DEFAULTS, "sidebar": "collapsed"})

    def test_one_choice_does_not_undo_another(self):
        prefs.save({"sidebar": "collapsed"}, self.path)
        prefs.save({"theme": "daylight"}, self.path)
        self.assertEqual(prefs.load(self.path), {**DEFAULTS, "sidebar": "collapsed", "theme": "daylight"})

    def test_the_picks_of_the_custom_theme_are_read_back(self):
        picks = {"theme": "custom", "custom_scheme": "light", "custom_tint": "#ffe9c2", "custom_highlight": "#00796b"}
        self.assertEqual(prefs.save(picks, self.path), {**DEFAULTS, **picks})
        self.assertEqual(prefs.load(self.path), {**DEFAULTS, **picks})

    def test_a_colour_is_kept_in_small_letters(self):
        self.assertEqual(prefs.save({"custom_tint": "#FFE9C2"}, self.path)["custom_tint"], "#ffe9c2")
        with open(self.path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["custom_tint"], "#ffe9c2")

    def test_unknown_names_and_values_are_refused_and_nothing_is_written(self):
        for bad in ({"sidebar": "sideways"}, {"sidebar": 1}, {"sidebar": ["open"]}, {"colour": "red"}, {"theme": "neon"}, {"theme": None},
                    {"custom_scheme": "dim"}, {"custom_tint": "red"}, {"custom_tint": ""}, {"custom_tint": "#fff"}, {"custom_highlight": 255},
                    {"custom_highlight": "#12345g"}, {"custom_highlight": "#ffffff; }"}, {"custom_highlight": None}, {"custom_highlight": ["#ffffff"]}):
            with self.assertRaises(ValueError):
                prefs.save(bad, self.path)
        self.assertFalse(os.path.exists(self.path))

    def test_a_damaged_or_hand_edited_file_reads_as_defaults(self):
        os.makedirs(os.path.dirname(self.path))
        for text in ("", "not json", "[1, 2]", '{"sidebar": "sideways"}', '{"sidebar": null, "other": 5}', '{"theme": "neon"}', '{"theme": ["ocean"]}',
                     '{"custom_scheme": "dim"}', '{"custom_tint": "red", "custom_highlight": 7}', '{"custom_tint": "#fff", "custom_highlight": ["#ffffff"]}',
                     '{"custom_highlight": "#ffffff; } body { display: none"}'):
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(text)
            self.assertEqual(prefs.load(self.path), DEFAULTS, text)

    def test_saving_repairs_a_damaged_file(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("not json")
        prefs.save({"sidebar": "collapsed"}, self.path)
        with open(self.path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {**DEFAULTS, "sidebar": "collapsed"})

    def test_the_folder_is_private_and_no_temporary_file_is_left(self):
        prefs.save({"sidebar": "collapsed"}, self.path)
        folder = os.path.dirname(self.path)
        self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode) & 0o077, 0)
        self.assertEqual(os.listdir(folder), ["preferences.json"])

    def test_the_file_goes_in_the_config_folder(self):
        with unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/somewhere/config"}):
            self.assertEqual(prefs.default_path(), "/somewhere/config/cyclone2-studio/preferences.json")


class PreferencesOverTheApi(ServiceCase):
    def setUp(self):
        super().setUp()
        self.server, self.url = make_server(self.service)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.token = re.search(r'name="cyclone2-token" content="([^"]+)"', self.page()).group(1)

    def page(self) -> str:
        with urllib.request.urlopen(self.url) as reply:
            return reply.read().decode()

    def put(self, body, token: bool = True):
        headers = {"Content-Type": "application/json", **({TOKEN_HEADER: self.token} if token else {})}
        request = urllib.request.Request(self.url + "api/prefs", data=json.dumps(body).encode(), headers=headers, method="PUT")
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as error:
            return error.code, None

    def test_the_page_starts_with_the_menu_open(self):
        self.assertIn('data-sidebar="open"', self.page())

    def test_a_collapsed_menu_is_remembered_by_the_next_page(self):
        self.assertEqual(self.put({"sidebar": "collapsed"}), (200, {**DEFAULTS, "sidebar": "collapsed"}))
        self.assertIn('data-sidebar="collapsed"', self.page())
        self.assertTrue(os.path.isfile(os.path.join(self.config_home, "cyclone2-studio", "preferences.json")))

    def test_the_page_starts_in_the_default_theme(self):
        self.assertIn('<html lang="en" data-theme="emerald">', self.page())

    def test_a_chosen_theme_is_used_by_the_next_page_and_the_menu_is_left_alone(self):
        self.put({"sidebar": "collapsed"})
        self.assertEqual(self.put({"theme": "daylight"}), (200, {**DEFAULTS, "sidebar": "collapsed", "theme": "daylight"}))
        page = self.page()
        self.assertIn('data-theme="daylight"', page)
        self.assertIn('data-sidebar="collapsed"', page)
        self.assertNotIn("{{", page)  # nothing left for the page to fill in

    def test_a_theme_the_app_does_not_have_is_refused(self):
        self.assertEqual(self.put({"theme": "neon"})[0], 400)
        self.assertEqual(self.put({"theme": '"><script>'})[0], 400)
        self.assertIn('data-theme="emerald"', self.page())

    def test_bad_values_are_refused(self):
        self.assertEqual(self.put({"sidebar": "sideways"})[0], 400)
        self.assertEqual(self.put({"sidebar": '"><script>'})[0], 400)
        self.assertEqual(self.put({"colour": "red"})[0], 400)
        self.assertIn('data-sidebar="open"', self.page())

    def test_the_token_is_needed(self):
        self.assertEqual(self.put({"sidebar": "collapsed"}, token=False)[0], 403)
        self.assertIn('data-sidebar="open"', self.page())

    def test_nothing_is_sent_to_the_controller(self):
        sent = len(self.channel.sent)
        self.put({"sidebar": "collapsed"})
        self.put({"theme": "ocean"})
        self.put({"theme": "custom", "custom_scheme": "light", "custom_tint": "#ffe9c2", "custom_highlight": "#00796b"})
        self.colours({"scheme": "dark", "tint": "#2a1a5e", "highlight": "#ffc83d"})
        self.page()
        self.assertEqual(len(self.channel.sent), sent)

    # ---- the custom theme ----

    def colours(self, picks, token: bool = True):
        """Ask for the colours of a custom theme: (status, the block of styles or None)."""
        headers = {"Content-Type": "application/json", **({TOKEN_HEADER: self.token} if token else {})}
        request = urllib.request.Request(self.url + "api/custom-theme", data=json.dumps(picks).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, json.loads(reply.read())["css"]
        except urllib.error.HTTPError as error:
            return error.code, None

    def custom_block(self, page: str) -> str:
        return re.search(r'<style id="custom-theme">\n(.*?)\n</style>', page, re.S).group(1)

    def test_the_page_carries_the_custom_theme_even_when_another_is_in_use(self):
        # so that its tile can show a sample, and choosing it needs no second look-up
        page = self.page()
        self.assertIn('data-theme="emerald"', page)
        self.assertEqual(self.custom_block(page), themes.css(themes.from_prefs({})))
        self.assertLess(page.index('href="/ui/style.css"'), page.index('<style id="custom-theme">'))  # later in the page, so it is the one that counts

    def test_the_picks_of_a_custom_theme_are_used_by_the_next_page(self):
        picks = {"theme": "custom", "custom_scheme": "light", "custom_tint": "#ffe9c2", "custom_highlight": "#00796b"}
        self.assertEqual(self.put(picks), (200, {**DEFAULTS, **picks}))
        page = self.page()
        self.assertIn('<html lang="en" data-theme="custom">', page)
        self.assertEqual(self.custom_block(page), themes.css(themes.custom("light", "#ffe9c2", "#00796b")))
        self.assertIn("color-scheme: light;", self.custom_block(page))
        self.assertNotIn("{{", page)

    def test_asking_for_the_colours_of_a_custom_theme_stores_nothing(self):
        status, block = self.colours({"scheme": "dark", "tint": "#2a1a5e", "highlight": "#ffc83d"})
        self.assertEqual((status, block), (200, themes.css(themes.custom("dark", "#2a1a5e", "#ffc83d"))))
        self.assertFalse(os.path.exists(os.path.join(self.config_home, "cyclone2-studio", "preferences.json")))
        self.assertEqual(self.custom_block(self.page()), themes.css(themes.from_prefs({})))

    def test_picks_that_are_not_colours_are_refused(self):
        for bad in ({}, {"scheme": "dim", "tint": "#000000", "highlight": "#ffffff"}, {"scheme": "dark", "tint": "red", "highlight": "#ffffff"},
                    {"scheme": "dark", "tint": "#000000"}, {"scheme": "dark", "tint": "#000000", "highlight": 5},
                    {"scheme": ["dark"], "tint": "#000000", "highlight": "#ffffff"}, {"scheme": {"dark": 1}, "tint": ["#000000"], "highlight": {}},
                    {"scheme": "dark", "tint": "#000000", "highlight": "#ffffff; } body { display: none"}):
            self.assertEqual(self.colours(bad), (400, None), bad)
        self.assertEqual(self.put({"custom_tint": "</style><script>"})[0], 400)
        self.assertEqual(self.put({"custom_highlight": "red"})[0], 400)
        self.assertNotIn("<script>", self.custom_block(self.page()))

    def test_the_colours_need_the_token_too(self):
        self.assertEqual(self.colours({"scheme": "dark", "tint": "#2a1a5e", "highlight": "#ffc83d"}, token=False)[0], 403)

    def test_a_hand_edited_file_cannot_put_anything_but_colours_in_the_page(self):
        folder = os.path.join(self.config_home, "cyclone2-studio")
        os.makedirs(folder)
        with open(os.path.join(folder, "preferences.json"), "w", encoding="utf-8") as handle:
            json.dump({"theme": "custom", "custom_tint": "</style><script>alert(1)</script>", "custom_highlight": "#ffffff; } * { display: none"}, handle)
        page = self.page()
        self.assertIn('data-theme="custom"', page)
        self.assertEqual(self.custom_block(page), themes.css(themes.from_prefs({})))


if __name__ == "__main__":
    unittest.main()
