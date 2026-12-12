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

from cyclone2 import prefs
from cyclone2.server import TOKEN_HEADER, make_server

from .fake_controller import ServiceCase

DEFAULTS = {"sidebar": "open", "theme": "emerald"}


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
        self.assertEqual(prefs.load(self.path), {"sidebar": "collapsed", "theme": "daylight"})

    def test_unknown_names_and_values_are_refused_and_nothing_is_written(self):
        for bad in ({"sidebar": "sideways"}, {"sidebar": 1}, {"sidebar": ["open"]}, {"colour": "red"}, {"theme": "neon"}, {"theme": None}):
            with self.assertRaises(ValueError):
                prefs.save(bad, self.path)
        self.assertFalse(os.path.exists(self.path))

    def test_a_damaged_or_hand_edited_file_reads_as_defaults(self):
        os.makedirs(os.path.dirname(self.path))
        for text in ("", "not json", "[1, 2]", '{"sidebar": "sideways"}', '{"sidebar": null, "other": 5}', '{"theme": "neon"}', '{"theme": ["ocean"]}'):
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
        self.assertEqual(self.put({"theme": "daylight"}), (200, {"sidebar": "collapsed", "theme": "daylight"}))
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
        self.page()
        self.assertEqual(len(self.channel.sent), sent)


if __name__ == "__main__":
    unittest.main()
