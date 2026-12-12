"""The wireless dongle is plugged in, but its controller is off or asleep."""

import os
import tempfile
import time
import unittest
from unittest import mock

from cyclone2 import service
from cyclone2.service import Service


def usb_devices(*ids):
    """A stand-in for /sys/bus/usb/devices holding devices with these (vendor, product) ids."""
    root = tempfile.TemporaryDirectory()
    folders = []
    for number, (vendor, product) in enumerate(ids):
        folder = os.path.join(root.name, f"1-{number + 1}")
        os.mkdir(folder)
        for name, text in (("idVendor", vendor), ("idProduct", product)):
            with open(os.path.join(folder, name), "w") as handle:
                handle.write(text + "\n")
        folders.append(folder)
    return root, mock.patch("cyclone2.service.glob.glob", lambda pattern: folders)


class Asleep(unittest.TestCase):
    def status_with(self, *ids) -> dict:
        root, devices = usb_devices(*ids)
        self.addCleanup(root.cleanup)
        backups = tempfile.TemporaryDirectory()
        self.addCleanup(backups.cleanup)
        with devices, mock.patch("cyclone2.service.find_controllers", lambda: []):
            running = Service(backup_root=backups.name)
            running.start()
            self.addCleanup(running.stop)
            deadline = time.monotonic() + 5
            while running.status()["problem"] == "searching" and time.monotonic() < deadline:
                time.sleep(0.02)
            return running.status()

    def test_a_dongle_without_its_controller_is_recognised(self):
        root, devices = usb_devices(("1d6b", "0002"), ("3537", "0575"))
        self.addCleanup(root.cleanup)
        with devices:
            self.assertTrue(service.dongle_without_controller())

    def test_other_usb_devices_are_not_mistaken_for_it(self):
        root, devices = usb_devices(("1d6b", "0002"), ("3537", "100b"), ("046d", "0575"))
        self.addCleanup(root.cleanup)
        with devices:
            self.assertFalse(service.dongle_without_controller())

    def test_the_app_says_the_controller_is_asleep(self):
        status = self.status_with(("3537", "0575"))
        self.assertEqual(status["problem"], "asleep")
        self.assertIn("off or asleep", status["detail"])
        self.assertFalse(status["connected"])

    def test_with_nothing_plugged_in_the_app_still_says_no_controller(self):
        self.assertEqual(self.status_with(("1d6b", "0002"))["problem"], "not_found")


if __name__ == "__main__":
    unittest.main()
