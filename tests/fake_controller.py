"""A simulated controller for tests: it answers the same packets a real one does.

Nothing here touches hardware. `FakeChannel` stands in for
`cyclone2.transport.Channel`, and `ServiceCase` runs the app's background
service against it with backups going to a temporary folder.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from collections import deque
from unittest import mock

from cyclone2 import defaults, protocol
from cyclone2.device import Cyclone2
from cyclone2.service import Service
from cyclone2.transport import PACKET_LEN, REPORT_REPLY, REPORT_STATE, ControllerInfo

INFO = ControllerInfo(
    path="/dev/fake", vendor_id=0x3537, product_id=0x1053, name="Simulated Cyclone 2", serial="FAKE0001", accessible=True
)


class FakeChannel:
    """Holds six settings blocks in memory and replies like the controller's settings channel."""

    def __init__(self):
        self.blocks = {slot: bytearray(defaults.default_profile_bytes()) for slot in protocol.PROFILE_SLOTS}
        self.blocks[protocol.SHIFT_BLOCK] = bytearray(defaults.default_profile_bytes())
        self.blocks[protocol.LIGHT_BLOCK] = bytearray(defaults.default_light_bytes())
        self.active = 1
        self.firmware = "333"  # reported as 3.3.3
        self.battery = 87
        self.sent: list[bytes] = []  # every packet the app sent, for tests to inspect
        self.closed = False
        self.refuse_writes_to: set[int] = set()  # blocks that acknowledge a write but do not keep it
        self._replies: deque[bytes] = deque()
        self._state_reports_owed = 0

    # ---- the methods of the real Channel ------------------------------------

    def close(self) -> None:
        self.closed = True

    def drain(self) -> None:
        self._replies.clear()

    def send(self, payload) -> None:
        body = bytes(payload)
        self.sent.append(body)
        command = body[0]
        if command == protocol.CMD_HEARTBEAT:
            self._state_reports_owed = 3
        elif command == protocol.CMD_FW_VERSION:
            reply = bytearray(PACKET_LEN)
            reply[0], reply[1] = REPORT_REPLY, protocol.CMD_FW_VERSION_REPLY
            reply[4 : 4 + len(self.firmware)] = self.firmware.encode()
            self._replies.append(bytes(reply))
        elif command == protocol.CMD_CURRENT_PROFILE:
            self._reply(protocol.CMD_CURRENT_PROFILE_REPLY, self.active)
        elif command == protocol.CMD_SWITCH_PROFILE:
            self.active = body[1]
            self._reply(protocol.CMD_ACK, 0)
        elif command == protocol.CMD_READ:
            block, offset, length = body[1], (body[2] << 8) | body[3], body[4]
            data = self.blocks[block][offset : offset + length]
            self._reply(protocol.CMD_READ_REPLY, block, offset >> 8, offset & 0xFF, length, *data)
        elif command == protocol.CMD_WRITE:
            block, offset, length = body[1], (body[2] << 8) | body[3], body[4]
            if block not in self.refuse_writes_to:
                self.blocks[block][offset : offset + length] = body[5 : 5 + length]
            self._reply(protocol.CMD_ACK, 0)

    def receive(self, timeout: float):
        if self._replies:
            return self._replies.popleft()
        if self._state_reports_owed:
            self._state_reports_owed -= 1
            return self._state_report()
        return None

    # ---- helpers ---------------------------------------------------------------

    def commands_sent(self) -> set[int]:
        return {packet[0] for packet in self.sent}

    def writes_sent(self) -> list[tuple[int, int, int]]:
        """(block, offset, length) of every write packet so far."""
        return [(p[1], (p[2] << 8) | p[3], p[4]) for p in self.sent if p[0] == protocol.CMD_WRITE]

    def _reply(self, *body: int) -> None:
        self._replies.append(bytes((REPORT_REPLY, *body)).ljust(PACKET_LEN, b"\0"))

    def _state_report(self) -> bytes:
        report = bytearray(PACKET_LEN)
        report[0] = REPORT_STATE
        for base in (0, 53):  # what games receive, then what is physically pressed
            report[base + 1 : base + 5] = b"\x80\x80\x80\x80"  # both sticks centred
            report[base + 5] = 0x0F  # D-pad centred, no face buttons
        report[36] = self.battery
        return bytes(report)


class DeviceCase(unittest.TestCase):
    """A `Cyclone2` connected to a simulated controller, as `self.pad` / `self.channel`."""

    def setUp(self):
        self.channel = FakeChannel()
        for patcher in (
            mock.patch("cyclone2.device.Channel", lambda path: self.channel),
            mock.patch.object(Cyclone2, "REPLY_TIMEOUT", 0.01),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.pad = Cyclone2(INFO)


class ServiceCase(unittest.TestCase):
    """The background service connected to a simulated controller, as `self.service`."""

    def setUp(self):
        self.channel = FakeChannel()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.backup_root = folder.name
        self.config_home = os.path.join(folder.name, "config")  # the app's preferences file goes here, never in the real home folder
        for patcher in (
            mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.config_home}),
            mock.patch("cyclone2.device.Channel", lambda path: self.channel),
            mock.patch("cyclone2.service.find_controllers", lambda: [INFO]),
            mock.patch.object(Cyclone2, "REPLY_TIMEOUT", 0.01),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = Service(backup_root=self.backup_root)
        self.service.start()
        self.addCleanup(self.service.stop)
        self.wait_until(lambda: self.service.status()["connected"], "the service to connect")

    def wait_until(self, condition, what: str, seconds: float = 5.0) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.02)
        self.fail(f"timed out waiting for {what}")
