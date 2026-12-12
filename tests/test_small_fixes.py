"""Small robustness fixes in the local service, and the wording of its help messages."""

import concurrent.futures
import dataclasses
import json
import os
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from cyclone2 import server as web
from cyclone2.service import Service

from .fake_controller import INFO, ServiceCase


class LocalApi(ServiceCase):
    def setUp(self):
        super().setUp()
        self.server, self.url = web.make_server(self.service)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with urllib.request.urlopen(self.url) as reply:
            self.token = re.search(r'name="cyclone2-token" content="([^"]+)"', reply.read().decode()).group(1)

    def call(self, method: str, path: str, body=None) -> int:
        """The status code of an API request made with the page's token."""
        request = urllib.request.Request(
            self.url + path, method=method, headers={web.TOKEN_HEADER: self.token},
            data=None if body is None else json.dumps(body).encode(),
        )
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_wrong_value_types_are_a_bad_request_not_a_server_error(self):
        self.assertEqual(self.call("POST", "api/active", {"slot": "abc"}), 400)
        self.assertEqual(self.call("POST", "api/vibrate", {"left": None}), 400)
        self.assertEqual(self.call("POST", "api/light-preview", {"frame": [1]}), 400)
        self.assertEqual(self.call("POST", "api/active", {"slot": 2}), 200)

    def test_a_request_that_times_out_says_so(self):
        """On Python 3.10 this error is not the built-in TimeoutError and used to give a 500."""
        with mock.patch.object(self.service, "get_block", side_effect=concurrent.futures.TimeoutError()):
            self.assertEqual(self.call("GET", "api/block/1"), 504)

    def test_interface_files_load_when_the_app_folder_is_reached_through_a_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            link = os.path.join(folder, "ui")
            os.symlink(web.UI_ROOT, link)
            with mock.patch.object(web, "UI_ROOT", link):
                self.assertEqual(self.call("GET", "ui/style.css"), 200)
                self.assertEqual(self.call("GET", "ui/../server.py"), 404)


class HelpMessages(unittest.TestCase):
    def test_no_access_points_at_the_installer(self):
        locked = dataclasses.replace(INFO, accessible=False)
        with tempfile.TemporaryDirectory() as folder:
            service = Service(backup_root=folder)
            with mock.patch("cyclone2.service.find_controllers", lambda: [locked]):
                service._try_connect()
        status = service.status()
        self.assertEqual(status["problem"], "no_access")
        self.assertIn("installer", status["detail"])
        self.assertNotIn("README", status["detail"])


if __name__ == "__main__":
    unittest.main()
