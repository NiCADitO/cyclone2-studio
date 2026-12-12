"""The local web API must only answer the app's own page."""

import json
import re
import threading
import unittest
import urllib.error
import urllib.request

from cyclone2.server import TOKEN_HEADER, make_server

from .fake_controller import ServiceCase


class LocalApi(ServiceCase):
    def setUp(self):
        super().setUp()
        self.server, self.url = make_server(self.service)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with urllib.request.urlopen(self.url) as reply:
            page = reply.read().decode()
        self.token = re.search(r'name="cyclone2-token" content="([^"]+)"', page).group(1)

    def get(self, path: str, headers: dict | None = None):
        """(status code, decoded JSON or None) for a GET request."""
        request = urllib.request.Request(self.url + path, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as error:
            return error.code, None

    def test_the_page_token_opens_the_api(self):
        code, status = self.get("api/status", {TOKEN_HEADER: self.token})
        self.assertEqual(code, 200)
        self.assertTrue(status["connected"])

    def test_requests_without_the_token_are_refused(self):
        self.assertEqual(self.get("api/status")[0], 403)
        self.assertEqual(self.get("api/status", {TOKEN_HEADER: "wrong"})[0], 403)

    def test_requests_for_another_host_name_are_refused(self):
        self.assertEqual(self.get("", {"Host": "example.com"})[0], 403)
        self.assertEqual(self.get("api/status", {"Host": "example.com", TOKEN_HEADER: self.token})[0], 403)

    def test_only_interface_files_are_served(self):
        self.assertEqual(self.get("ui/../server.py")[0], 404)
        self.assertEqual(self.get("server.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
