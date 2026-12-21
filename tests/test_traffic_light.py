# SPDX-License-Identifier: GPL-3.0-or-later
import codecs
import contextlib
import fcntl
import io
import os
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import traffic_light as light

NO_LIGHT = "No matching Cleware USB-Ampel found"
MANY_LIGHTS = (
    "Multiple Cleware USB-Ampel devices found. Use --usb-serial or --usb-port."
)


def help_text(*args):
    """Return the help output of the CLI with its line breaks removed."""
    output = io.StringIO()
    with (
        patch.dict(os.environ, {"COLUMNS": "200"}),
        patch.object(sys, "argv", ["traffic_light.py", *args, "--help"]),
        contextlib.redirect_stdout(output),
        contextlib.suppress(SystemExit),
    ):
        light.main()
    return " ".join(output.getvalue().split())


class ReportsTest(unittest.TestCase):
    def test_short_write_fails(self):
        device = Mock()
        with (
            patch.object(light.os, "write", return_value=3),
            self.assertRaisesRegex(OSError, "Incomplete USB report for red"),
        ):
            light.write_channel(device, "red", 1)


class CommandsTest(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.directory = Path(workspace)
        self.enterContext(patch.object(light, "DEVICE_DIR", self.directory))
        self.sysfs = self.directory / "sysfs"
        self.sysfs.mkdir()
        self.enterContext(patch.object(light, "HIDRAW_SYSFS_DIR", self.sysfs))
        self.wait = self.enterContext(patch.object(light.time, "sleep"))
        self.stdout = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.device = self.add_device("63813")

    def add_device(self, serial, port=None):
        index = len(list(self.sysfs.iterdir()))
        node = f"hidraw{index}"
        port = port or f"1-{index+1}"
        entry = self.sysfs / node
        entry.mkdir()
        hid = self.directory / "devices" / port / f"{port}:1.0" / node
        hid.mkdir(parents=True)
        (entry / "device").symlink_to(hid, target_is_directory=True)
        (hid / "uevent").write_text(
            f"HID_ID=0003:00000D50:00000008\nHID_UNIQ={serial}\n", encoding="utf-8"
        )
        device = self.directory / node
        device.touch()
        return device

    def run_cli(self, *args):
        with patch.object(sys, "argv", ["traffic_light.py", *args]):
            return light.main()

    def check_cli_error(self, expected, *args, code=1):
        with (
            contextlib.redirect_stderr(io.StringIO()) as stderr,
            self.assertRaises(SystemExit) as error,
        ):
            self.run_cli(*args)
        self.assertEqual(error.exception.code, code)
        lines = stderr.getvalue().splitlines()
        self.assertTrue(
            any(line == expected or line.endswith(f": {expected}") for line in lines),
            stderr.getvalue(),
        )

    def test_two_colors_and_all_three(self):
        self.assertEqual(self.run_cli("set", "red", "yellow"), 0)
        self.assertEqual(
            self.device.read_bytes(), bytes.fromhex("00001200 00001001 00001101")
        )
        self.assertEqual(self.run_cli("set", "red", "yellow", "green"), 0)
        self.assertEqual(
            self.device.read_bytes(), bytes.fromhex("00001001 00001101 00001201")
        )

    def test_off(self):
        self.assertEqual(self.run_cli("off"), 0)
        self.assertEqual(
            self.device.read_bytes(), bytes.fromhex("00001000 00001100 00001200")
        )

    def test_flash_blinks_in_software_and_ends_off(self):
        on = "00001000 00001100 00001201 "
        off = "00001000 00001100 00001200 "
        for interval, seconds in [("0.5", 0.5), ("1", 1.0), ("2", 2.0)]:
            with self.subTest(interval=interval):
                self.device.write_bytes(b"")
                self.wait.reset_mock()
                self.assertEqual(
                    self.run_cli("flash", interval, "green", "--count", "2"), 0
                )
                self.assertEqual(
                    self.device.read_bytes(), bytes.fromhex(on + off + on + off + off)
                )
                self.assertEqual(
                    [call.args for call in self.wait.call_args_list], [(seconds,)] * 4
                )

    def test_flash_without_count_runs_until_interrupted(self):
        self.wait.side_effect = [None] * 5 + [KeyboardInterrupt]
        self.assertEqual(self.run_cli("flash", "1", "red", "yellow"), 130)
        self.assertEqual(self.wait.call_count, 6)
        self.assertTrue(
            self.device.read_bytes().endswith(
                bytes.fromhex("00001000 00001100 00001200")
            )
        )

    def test_cycle(self):
        self.assertEqual(self.run_cli("cycle"), 0)
        self.assertEqual(self.stdout.getvalue(), "red\nyellow\ngreen\n")
        self.assertEqual(
            [call.args for call in self.wait.call_args_list], [(1,), (1,), (1,)]
        )
        self.assertEqual(
            self.device.read_bytes(),
            bytes.fromhex(
                "00001100 00001200 00001001 "
                "00001000 00001200 00001101 "
                "00001000 00001100 00001201 "
                "00001000 00001100 00001200"
            ),
        )

    def test_interrupted_cycle_switches_all_colors_off(self):
        self.wait.side_effect = KeyboardInterrupt
        self.assertEqual(self.run_cli("cycle"), 130)
        self.assertEqual(
            self.device.read_bytes(),
            bytes.fromhex("00001100 00001200 00001001 00001000 00001100 00001200"),
        )

    def test_selects_exact_usb_serial(self):
        other = self.add_device("café-信号-🚦")
        self.assertEqual(self.run_cli("--usb-serial", "café-信号-🚦", "off"), 0)
        self.assertEqual(
            other.read_bytes(), bytes.fromhex("00001000 00001100 00001200")
        )
        self.assertEqual(self.device.read_bytes(), b"")

    def test_missing_duplicate_and_invalid_arguments(self):
        self.check_cli_error(NO_LIGHT, "--usb-serial", "missing", "off")
        self.add_device("another")
        self.check_cli_error(MANY_LIGHTS, "off")
        self.check_cli_error(
            "invalid choice: 'blue' (choose from 'red', 'yellow', 'green')",
            "set",
            "blue",
            code=2,
        )
        self.check_cli_error(
            "must be 0 or more", "flash", "1", "red", "--count", "-3", code=2
        )

    def test_identical_descriptor_serials_require_a_usb_port(self):
        other = self.add_device("63813", port="1-2")
        self.check_cli_error(MANY_LIGHTS, "--usb-serial", "63813", "off")
        self.assertEqual(self.run_cli("--usb-port", "1-2", "set", "red"), 0)
        self.assertEqual(
            other.read_bytes(), bytes.fromhex("00001100 00001200 00001001")
        )
        self.assertEqual(self.device.read_bytes(), b"")

    def test_ignores_disappeared_and_unrelated_hid_nodes(self):
        (self.sysfs / "hidraw9").mkdir()
        unrelated = self.add_device("other")
        event = self.sysfs / unrelated.name / "device" / "uevent"
        event.write_text("HID_ID=0003:00000000:00000000\n", encoding="utf-8")
        self.assertEqual(light.find_device(None), self.device)

    def test_ignores_a_hid_node_with_a_non_utf8_name(self):
        unrelated = self.add_device("other")
        event = self.sysfs / unrelated.name / "device" / "uevent"
        event.write_bytes(b"HID_NAME=Caf\xe9\nHID_ID=0003:00000000:00000000\n")
        self.assertEqual(light.find_device(None), self.device)

    def test_open_device_holds_an_exclusive_lock(self):
        with light.open_device() as device:
            device.write(b"x")
            with self.device.open("rb") as other, self.assertRaises(BlockingIOError):
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with self.device.open("rb") as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_open_device_gives_up_on_a_busy_light(self):
        with self.device.open("rb") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            for wait in (0, 0.05):
                with (
                    self.subTest(wait=wait),
                    self.assertRaisesRegex(light.LightBusyError, "busy"),
                    light.open_device(wait=wait),
                ):
                    pass

    def test_open_device_waits_for_a_holder_that_finishes(self):
        other = self.device.open("rb")
        fcntl.flock(other, fcntl.LOCK_EX)
        release = threading.Timer(0.05, other.close)
        release.start()
        self.addCleanup(release.cancel)
        with light.open_device(wait=2) as device:
            device.write(b"x")
        self.assertTrue(other.closed)

    def test_help_describes_every_command_and_option(self):
        for command, phrases in (
            (
                (),
                [
                    "Control a Cleware USB-Ampel (0d50:0008) through Linux hidraw.",
                    "USB descriptor serial string",
                    "Linux USB port path, for example 3-2.1.4",
                    "Turn on the listed colors",
                    "Turn all colors off",
                    "Show red, yellow and green for one second each",
                    "Blink the listed colors until Ctrl+C",
                ],
            ),
            (
                ("flash",),
                [
                    "{0.5,1,2}",
                    "{red,yellow,green}",
                    "On time and off time in seconds",
                    "Stop after this many blinks (0: never)",
                ],
            ),
        ):
            text = help_text(*command)
            for phrase in phrases:
                with self.subTest(command=command, phrase=phrase):
                    pattern = rf"(?<!\S){re.escape(phrase)}(?!\S)"
                    self.assertRegex(text, pattern)

    def test_rejects_an_unknown_interval_color_or_missing_command(self):
        # An accepted value would blink forever. Fail instead of hanging.
        self.wait.side_effect = AssertionError("the command was accepted")
        self.check_cli_error(
            # Python 3.15 argparse suggests the closest choice.
            "invalid choice: '0.3', maybe you meant '0.5'? (choose from '0.5', '1', '2')",
            "flash",
            "0.3",
            "red",
            code=2,
        )
        self.check_cli_error(
            "invalid choice: 'blue' (choose from 'red', 'yellow', 'green')",
            "flash",
            "1",
            "blue",
            code=2,
        )
        self.check_cli_error("the following arguments are required: command", code=2)
        self.assertEqual(self.device.read_bytes(), b"")

    def test_count_zero_blinks_until_interrupted(self):
        self.wait.side_effect = [None] * 7 + [KeyboardInterrupt]
        self.assertEqual(self.run_cli("flash", "0.5", "red", "--count", "0"), 130)
        self.assertEqual(self.wait.call_count, 8)

    def test_flash_stops_after_the_requested_count(self):
        self.wait.side_effect = [None] * 6 + [AssertionError("flash did not stop")]
        self.assertEqual(self.run_cli("flash", "2", "yellow", "--count", "3"), 0)
        self.assertEqual([c.args for c in self.wait.call_args_list], [(2.0,)] * 6)

    def test_flash_without_a_count_blinks_until_interrupted(self):
        self.wait.side_effect = [None] * 5 + [KeyboardInterrupt]
        with (
            self.device.open("wb", buffering=0) as device,
            self.assertRaises(KeyboardInterrupt),
        ):
            light.flash(device, ("red",), 0.5)
        self.assertEqual(self.wait.call_count, 6)

    def test_cycle_flushes_each_color_name(self):
        with patch("builtins.print") as output:
            self.assertEqual(self.run_cli("cycle"), 0)
        self.assertEqual(
            output.call_args_list,
            [call(color, flush=True) for color in ("red", "yellow", "green")],
        )

    def test_skips_unusable_nodes_listed_before_the_light(self):
        (self.sysfs / "hidraw-gone").mkdir()
        hid = self.directory / "devices" / "9-9" / "other"
        hid.mkdir(parents=True)
        (hid / "uevent").write_text("HID_ID=0003:00000000:00000000\n", encoding="utf-8")
        (self.sysfs / "hidraw-other").mkdir()
        (self.sysfs / "hidraw-other" / "device").symlink_to(hid)
        self.assertEqual(light.find_device(None), self.device)

    def test_skips_lights_with_another_serial_or_port_listed_first(self):
        hid = self.directory / "devices" / "9-9" / "9-9:1.0" / "early"
        hid.mkdir(parents=True)
        (hid / "uevent").write_text(
            "HID_ID=0003:00000D50:00000008\nHID_UNIQ=early\n", encoding="utf-8"
        )
        (self.sysfs / "hidraw-early").mkdir()
        (self.sysfs / "hidraw-early" / "device").symlink_to(hid)
        self.assertEqual(light.find_device("63813"), self.device)
        self.assertEqual(light.find_device(None, port="1-1"), self.device)

    def test_serial_may_contain_an_equals_sign(self):
        other = self.add_device("key=value")
        self.assertEqual(light.find_device("key=value"), other)

    def test_reads_uevent_as_utf8(self):
        with patch.object(
            light.Path, "read_text", autospec=True, side_effect=Path.read_text
        ) as read:
            light.find_device(None)
        encoding = read.call_args.kwargs.get("encoding")
        self.assertEqual(codecs.lookup(encoding or "locale").name, "utf-8")

    def test_device_permission_error(self):
        with patch.object(
            Path, "open", side_effect=PermissionError("permission denied")
        ):
            self.check_cli_error("permission denied", "off")
