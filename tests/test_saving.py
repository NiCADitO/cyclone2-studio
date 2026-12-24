"""An edit changes only what was edited, and no request is taken for part of another."""

import http.client
import json
import re
import threading
import unittest
import urllib.request

from cyclone2.device import WriteNotStored
from cyclone2.server import TOKEN_HEADER, make_server

from .fake_controller import ServiceCase


class OnlyWhatWasEdited(ServiceCase):
    def test_two_edits_made_from_the_same_copy_are_both_kept(self):
        base = self.service.get_block(1)
        one, two = self.service.get_block(1), self.service.get_block(1)
        one["general"]["polling_rate_step"] = 1
        two["sticks"]["left"]["deadzone"]["start"] = 25
        two["name"] = "Racing"
        self.service.put_block(1, one, base)
        stored = self.service.put_block(1, two, base)
        self.assertEqual(stored, self.service.get_block(1))
        self.assertEqual((stored["general"]["polling_rate_step"], stored["sticks"]["left"]["deadzone"]["start"], stored["name"]), (1, 25, "Racing"))

    def test_an_edit_in_a_list_leaves_the_rest_of_the_list_alone(self):
        base = self.service.get_block(1)
        first, second = self.service.get_block(1), self.service.get_block(1)
        first["paddles"]["L4"]["macro"]["steps"][0].update(key="A", hold_ms=1000)
        second["paddles"]["L4"]["macro"]["steps"][1].update(key="B", hold_ms=200)
        self.service.put_block(1, first, base)
        steps = self.service.put_block(1, second, base)["paddles"]["L4"]["macro"]["steps"]
        self.assertEqual([(step["key"], step["hold_ms"]) for step in steps[:2]], [("A", 1000), ("B", 200)])

    def test_a_change_refused_half_way_is_announced(self):
        settings = self.service.get_block(1)
        settings["name"] = "New"
        settings["sticks"]["right"]["deadzone"]["start"] = 40  # stored far from the name, so it goes in another packet
        write_block = self.service._pad.write_block

        def half(block, new, old):
            write_block(block, new[:32] + old[32:], old)
            raise WriteNotStored("the rest was not kept")

        self.service._pad.write_block = half
        watcher = self.service.watch()
        self.addCleanup(self.service.unwatch, watcher)
        with self.assertRaises(WriteNotStored):
            self.service.put_block(1, settings)
        kinds = []
        while "changed" not in kinds:  # raises queue.Empty if the pages are never told
            kinds.append(watcher.get(timeout=2)[0])
        self.assertEqual(self.service.get_block(1)["name"], "New")


class OneConnection(ServiceCase):
    """The page sends many requests over one connection, so nothing of one may be left behind for the next."""

    def setUp(self):
        super().setUp()
        self.server, url = make_server(self.service)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with urllib.request.urlopen(url) as reply:
            token = re.search(r'name="cyclone2-token" content="([^"]+)"', reply.read().decode()).group(1)
        self.headers = {TOKEN_HEADER: token}
        self.connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        self.addCleanup(self.connection.close)

    def send(self, method, path, body=None, **headers):
        self.connection.request(method, "/api/" + path, None if body is None else json.dumps(body), {**self.headers, **headers})
        reply = self.connection.getresponse()
        return reply.status, json.loads(reply.read())

    def test_settings_can_be_read_after_reading_the_controller_again(self):
        self.channel.blocks[1][:5] = b"OnPad"  # changed without the app hearing of it
        self.assertEqual(self.send("POST", "reload", {})[0], 200)
        status, settings = self.send("GET", "block/1")
        self.assertEqual((status, settings["name"]), (200, "OnPad"))

    def test_a_refused_request_does_not_spoil_the_next(self):
        self.assertEqual(self.send("POST", "reload", {"x": 1}, **{TOKEN_HEADER: "wrong"})[0], 403)
        self.assertEqual(self.send("POST", "nonsense", {"x": 1})[0], 404)
        self.assertEqual(self.send("GET", "status")[0], 200)

    def test_an_impossible_length_is_refused_at_once(self):
        self.assertEqual(self.send("POST", "vibrate", None, **{"Content-Length": "-5"})[0], 400)

    def test_the_page_sends_the_copy_an_edit_was_made_from(self):
        base = self.send("GET", "block/2")[1]
        other = json.loads(json.dumps(base))
        other["general"]["motors"]["left"] = 25
        self.assertEqual(self.send("PUT", "block/2", {**other, "base": base})[0], 200)
        status, stored = self.send("PUT", "block/2", {**base, "name": "Mine", "base": base})
        self.assertEqual((status, stored["name"], stored["general"]["motors"]["left"]), (200, "Mine", 25))


if __name__ == "__main__":
    unittest.main()
