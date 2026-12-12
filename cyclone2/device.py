"""High-level, one-call-per-task access to a connected Cyclone 2."""

from __future__ import annotations

import time

from . import protocol
from .transport import REPORT_STATE, Channel, ControllerInfo, find_controllers


class NoController(RuntimeError):
    """No Cyclone 2 config channel is attached."""


class NoReply(TimeoutError):
    """The controller did not answer a command."""


class WriteNotStored(RuntimeError):
    """A write was acknowledged but reading it back gave something else."""


class Cyclone2:
    REPLY_TIMEOUT = 0.25  # seconds to wait before sending a command again
    ATTEMPTS = 8

    def __init__(self, info: ControllerInfo):
        self.info = info
        self.channel = Channel(info.path)
        self.last_state_report: bytes | None = None
        self.unsolicited: list[bytes] = []
        try:
            self.channel.drain()
            self.heartbeat()
        except BaseException:
            # Close it again, or the lock just taken would block this app's own next attempt.
            self.channel.close()
            raise

    @classmethod
    def open_first(cls) -> "Cyclone2":
        controllers = find_controllers()
        if not controllers:
            raise NoController(
                "No Cyclone 2 found. Connect it by USB cable or its dongle and put it in Xbox mode: "
                "hold View + Menu for 2 seconds until the Home light is green."
            )
        return cls(controllers[0])

    def close(self) -> None:
        self.channel.close()

    def __enter__(self) -> "Cyclone2":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ---- plumbing -----------------------------------------------------------

    def _ask(self, payload: bytes, accept) -> bytes:
        """Send a command and return the first reply `accept` says is the answer."""
        if payload[0] in protocol.FORBIDDEN_COMMANDS:
            raise ValueError(f"command 0x{payload[0]:02x} is never sent by this tool")
        for _attempt in range(self.ATTEMPTS):
            # The kernel keeps only 64 unread reports and drops new ones when
            # full, so empty the queue first or the answer could be lost
            # behind the 1000-a-second state stream.
            self._drain_keeping_state()
            self.channel.send(payload)
            deadline = time.monotonic() + self.REPLY_TIMEOUT
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                report = self.channel.receive(remaining)
                if report is None:
                    break
                if report[0] == REPORT_STATE:
                    self.last_state_report = report
                    continue
                if protocol.is_busy_ack(report):
                    time.sleep(0.05)
                    break
                if accept(report):
                    return report
                self.unsolicited.append(report)
        raise NoReply(f"no reply to command 0x{payload[0]:02x} after {self.ATTEMPTS} attempts")

    def _drain_keeping_state(self) -> None:
        """Read everything already queued, remembering the newest state report."""
        while True:
            report = self.channel.receive(0)
            if report is None:
                return
            if report[0] == REPORT_STATE:
                self.last_state_report = report
            else:
                self.unsolicited.append(report)

    def heartbeat(self) -> None:
        """Tell the controller a config tool is attached (sent about once a second)."""
        self.channel.send(protocol.heartbeat())

    # ---- writing ------------------------------------------------------------

    @staticmethod
    def _is_ok_ack(report: bytes) -> bool:
        return protocol.command_of(report) == protocol.CMD_ACK and report[2] == 0

    def write_span(self, block: int, offset: int, data: bytes) -> None:
        """Store `data` at `offset` in a block, then read it back to be sure."""
        if block not in protocol.BLOCK_NAMES:
            raise ValueError(f"unknown block {block}")
        if offset < 0 or offset + len(data) > protocol.block_length(block):
            raise ValueError("write would run past the end of the block")
        for piece_offset, length in protocol.chunks(len(data), offset):
            start = piece_offset - offset
            self._ask(protocol.write_span(block, piece_offset, data[start : start + length]), self._is_ok_ack)
        stored = bytearray()
        for piece_offset, length in protocol.chunks(len(data), offset):
            stored += self.read_span(block, piece_offset, length)
        if bytes(stored) != bytes(data):
            raise WriteNotStored(
                f"block {block} offset {offset}: the controller did not keep what was written"
            )

    def write_block(self, block: int, new: bytes, current: bytes | None = None) -> tuple[int, int] | None:
        """Bring a stored block to `new`, sending only the part that differs.

        `current` is what the controller holds now (read if not given).
        Returns the (offset, length) written, or None when nothing changed.
        """
        if len(new) != protocol.block_length(block):
            raise ValueError("block has the wrong length")
        if current is None:
            current = self.read_block(block)
        changed = [i for i in range(len(new)) if new[i] != current[i]]
        if not changed:
            return None
        first, last = changed[0], changed[-1]
        self.write_span(block, first, new[first : last + 1])
        return first, last - first + 1

    def switch_profile(self, slot: int) -> int:
        """Make profile 1-4 the active one; returns the slot now active."""
        self._ask(protocol.switch_profile(slot), self._is_ok_ack)
        return self.current_profile()

    def vibrate(self, left: int, right: int) -> None:
        """Run the grip motors at 0-255 until told otherwise (0, 0 stops them)."""
        self.channel.send(protocol.vibrate(left, right))

    def light_preview(self, playing: bool, frame: int = 0) -> None:
        """Play the light animation, or freeze it on keyframe `frame` (1-based)."""
        self.channel.send(protocol.light_preview(playing, frame))

    def macro_record(self, paddle: int, state: int) -> None:
        """Start (1), finish (2) or cancel (0) recording on paddle 1 (L4) or 2 (R4)."""
        self.channel.send(protocol.macro_record(paddle, state))

    # ---- reading ------------------------------------------------------------

    def firmware(self) -> dict:
        reply = self._ask(
            protocol.read_firmware_version(),
            lambda r: protocol.command_of(r) == protocol.CMD_FW_VERSION_REPLY,
        )
        return protocol.firmware_versions(reply)

    def current_profile(self) -> int:
        reply = self._ask(
            protocol.read_current_profile(),
            lambda r: protocol.command_of(r) == protocol.CMD_CURRENT_PROFILE_REPLY,
        )
        return reply[2]

    def read_span(self, block: int, offset: int, length: int) -> bytes:
        def is_answer(report: bytes) -> bool:
            if protocol.command_of(report) != protocol.CMD_READ_REPLY:
                return False
            got_block, got_offset, got_length, _ = protocol.span_of(report)
            return (got_block, got_offset, got_length) == (block, offset, length)

        reply = self._ask(protocol.read_span(block, offset, length), is_answer)
        return protocol.span_of(reply)[3]

    def read_block(self, block: int) -> bytes:
        """A whole stored block: a profile (1-4), the shift layer or lighting."""
        total = protocol.block_length(block)
        data = bytearray()
        self.heartbeat()
        for offset, length in protocol.chunks(total):
            data += self.read_span(block, offset, length)
        if len(data) != total:
            raise NoReply(f"block {block}: got {len(data)} of {total} bytes")
        return bytes(data)

    def state(self, wait: float = 1.0) -> dict | None:
        """The newest live-state report, waiting up to `wait` seconds for one."""
        deadline = time.monotonic() + wait
        newest = None
        while True:
            report = self.channel.receive(0 if newest else max(deadline - time.monotonic(), 0))
            if report is None:
                break
            if report[0] == REPORT_STATE:
                newest = report
            else:
                self.unsolicited.append(report)
        if newest is not None:
            self.last_state_report = newest
        if self.last_state_report is None:
            return None
        return protocol.decode_state(self.last_state_report)
