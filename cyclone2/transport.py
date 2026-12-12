"""Finding the controller and exchanging raw packets with it over hidraw.

No third-party modules: the config channel is an ordinary HID interface, so
plain reads and writes on /dev/hidrawN are all that is needed.
"""

from __future__ import annotations

import fcntl
import glob
import os
import select
import time
from dataclasses import dataclass

VENDOR_ID = 0x3537

PRODUCTS = {
    0x1053: "Cyclone 2 (wired)",
    0x101D: "Cyclone 2 (wired)",
    0x102A: "Cyclone 2 (2.4G dongle)",
    0x100B: "Cyclone 2 (2.4G dongle)",
}

PACKET_LEN = 64
REPORT_COMMAND = 0x0F  # host -> controller
REPORT_REPLY = 0x10  # controller -> host, answers and notifications
REPORT_STATE = 0x12  # controller -> host, live inputs / battery / LEDs

# "Usage Page (0xFFF0)" as it appears in the HID report descriptor.
_CONFIG_USAGE_PAGE = bytes((0x06, 0xF0, 0xFF))


class NoAccess(PermissionError):
    """The device node exists but this user may not open it (udev rule missing)."""


class InUse(OSError):
    """Another copy of this tool already has the controller open."""


@dataclass
class ControllerInfo:
    path: str
    vendor_id: int
    product_id: int
    name: str
    serial: str
    accessible: bool

    @property
    def model(self) -> str:
        return PRODUCTS.get(self.product_id, "unknown GameSir device")


def _read_text(path: str) -> str:
    try:
        with open(path, "r", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _usb_serial(sys_path: str) -> str:
    """Walk up from the hidraw node to the USB device and read its serial."""
    node = os.path.realpath(os.path.join(sys_path, "device"))
    for _ in range(6):
        serial = _read_text(os.path.join(node, "serial")).strip()
        if serial:
            return serial
        node = os.path.dirname(node)
    return ""


def find_controllers() -> list[ControllerInfo]:
    """Every attached Cyclone 2 config channel, whether or not we may open it."""
    found = []
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        fields = {}
        for line in _read_text(os.path.join(sys_path, "device", "uevent")).splitlines():
            key, _, value = line.partition("=")
            fields[key] = value
        try:
            _bus, vendor, product = (int(part, 16) for part in fields.get("HID_ID", "").split(":"))
        except ValueError:
            continue
        if vendor != VENDOR_ID or product not in PRODUCTS:
            continue
        try:
            with open(os.path.join(sys_path, "device", "report_descriptor"), "rb") as handle:
                descriptor = handle.read()
        except OSError:
            descriptor = b""
        if _CONFIG_USAGE_PAGE not in descriptor:
            continue
        path = "/dev/" + os.path.basename(sys_path)
        found.append(
            ControllerInfo(
                path=path,
                vendor_id=vendor,
                product_id=product,
                name=fields.get("HID_NAME", ""),
                serial=fields.get("HID_UNIQ", "") or _usb_serial(sys_path),
                accessible=os.access(path, os.R_OK | os.W_OK),
            )
        )
    return found


class Channel:
    """An open config channel. Sends command packets, receives 64-byte reports."""

    def __init__(self, path: str):
        self.path = path
        try:
            self._fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except PermissionError as error:
            raise NoAccess(
                f"cannot open {path}: permission denied. The access rule is missing: run the "
                "installer (install.sh) again, then unplug and replug the controller."
            ) from error
        try:
            # Two programs reading the same channel steal each other's replies,
            # so only one copy of this tool may hold it at a time.
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            os.close(self._fd)
            self._fd = None
            raise InUse(f"{path} is in use by another copy of this app. Close it first.") from error

    def close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def __enter__(self) -> "Channel":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def send(self, payload: bytes | list[int]) -> None:
        """Send one command. `payload` starts at the command byte."""
        body = bytes(payload)
        if len(body) > PACKET_LEN - 1:
            raise ValueError("payload too long for one packet")
        packet = bytes((REPORT_COMMAND,)) + body.ljust(PACKET_LEN - 1, b"\0")
        os.write(self._fd, packet)

    def receive(self, timeout: float) -> bytes | None:
        """Next report from the controller, or None if nothing arrives in time."""
        ready, _, _ = select.select([self._fd], [], [], max(timeout, 0))
        if not ready:
            return None
        try:
            return os.read(self._fd, PACKET_LEN)
        except BlockingIOError:
            return None

    def drain(self) -> None:
        """Throw away anything already queued."""
        while self.receive(0) is not None:
            pass

    def reports(self, seconds: float):
        """Yield every report that arrives during the next `seconds`."""
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            packet = self.receive(remaining)
            if packet is not None:
                yield packet
