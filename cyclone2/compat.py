"""Which setups this tool has actually been tried on, and what to say about the rest.

The settings layout was worked out on one firmware version. A firmware
update could move things around, and nothing in the controller's replies
says so. This module is how the app admits that: it names the versions a
person has really used the tool with and describes anything else as untested.
"""

from __future__ import annotations

from . import backup, protocol, validate

# Controller firmware versions a person has used this tool with on a real controller.
TESTED_FIRMWARE = ("3.3.3",)

# The 2.4G receiver. Reading, verified writing and profile switching were
# checked through product 100b on receiver firmware 1.1.8. The other product
# id the official tool lists for a receiver has not been seen.
WIRELESS_PRODUCTS = (0x102A, 0x100B)
TESTED_WIRELESS_PRODUCTS = (0x100B,)
TESTED_DONGLE_FIRMWARE = ("1.1.8",)


def unexpected_values(raw: dict[int, bytes]) -> list[str]:
    """Stored settings that do not look the way this tool expects, one line per block."""
    found = []
    for block in sorted(raw):
        try:
            validate.check_block(block, backup.decode_block(block, raw[block]))
        except Exception as error:  # a changed layout could trip the decoder anywhere
            found.append(f"{protocol.BLOCK_NAMES.get(block, f'block {block}')}: {error}")
    return found


def review(firmware: dict, product_id: int = 0, raw: dict[int, bytes] | None = None) -> dict:
    """Describe how far this setup has been tested.

    Returns {"tested", "firmware_tested", "headline", "notes", "unexpected"}.
    `raw` (block number -> bytes as read) adds a basic look at the stored
    settings when the setup is an untested one.
    """
    version = (firmware or {}).get("controller") or ""
    dongle = (firmware or {}).get("dongle") or ""
    firmware_tested = version in TESTED_FIRMWARE
    wireless = product_id in WIRELESS_PRODUCTS
    wireless_tested = not wireless or (product_id in TESTED_WIRELESS_PRODUCTS and dongle in TESTED_DONGLE_FIRMWARE)
    result = {
        "tested": firmware_tested and wireless_tested,
        "firmware_tested": firmware_tested,
        "tested_firmware": list(TESTED_FIRMWARE),
        "headline": "",
        "notes": [],
        "unexpected": [],
    }
    if result["tested"]:
        return result

    known = " and ".join(TESTED_FIRMWARE)
    notes = result["notes"]
    if not firmware_tested:
        if version:
            result["headline"] = f"Firmware {version} has not been tried with this app"
            notes.append(
                f"This app was worked out and checked on firmware {known}. "
                "On other versions, settings may be shown or saved wrongly."
            )
        else:
            result["headline"] = "The controller did not report its firmware version"
            notes.append(
                f"This app was worked out and checked on firmware {known}, "
                "and cannot tell whether this controller matches."
            )
    if not wireless_tested:
        if firmware_tested:
            which = f"Dongle firmware {dongle}" if dongle and product_id in TESTED_WIRELESS_PRODUCTS else "This wireless dongle"
            result["headline"] = f"{which} has not been tried with this app"
        notes.append(
            f"The wireless dongle was checked on its firmware {' and '.join(TESTED_DONGLE_FIRMWARE)} only. "
            "If anything looks wrong, switch to the USB cable."
        )
    notes.append(
        "Every change is still read back from the controller to confirm it was stored, "
        "and a backup is taken before the first change."
    )
    if raw:
        result["unexpected"] = unexpected_values(raw)
        if result["unexpected"]:
            notes.append(
                "The settings stored on the controller hold values this app does not expect, "
                "a sign that they are laid out differently. Changes to these parts will be refused:"
            )
        else:
            notes.append("A basic check of the stored settings found nothing out of place, though that is not proof.")
    return result


def lines(report: dict) -> list[str]:
    """The same description as plain lines, for the terminal."""
    if report["tested"]:
        return []
    return [report["headline"] + ".", *report["notes"], *(f"  - {item}" for item in report["unexpected"])]
