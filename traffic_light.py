#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Control a Cleware USB-Ampel (0d50:0008) through Linux hidraw."""

import argparse
import contextlib
import fcntl
import os
import time
from pathlib import Path

CHANNELS = {"red": 0x10, "yellow": 0x11, "green": 0x12}
FLASH_INTERVALS = ("0.5", "1", "2")
DEVICE_DIR = Path("/dev")
HIDRAW_SYSFS_DIR = Path("/sys/class/hidraw")
HID_ID = "0003:00000D50:00000008"


def find_device(serial, port=None):
    devices = []
    for entry in sorted(HIDRAW_SYSFS_DIR.glob("hidraw*")):
        try:
            hid = (entry / "device").resolve(strict=True)
            # Other HID devices may report names that are not valid UTF-8.
            uevent = (hid / "uevent").read_text(
                encoding="utf-8", errors="surrogateescape"
            )
        except FileNotFoundError:
            continue
        properties = dict(
            line.split("=", 1) for line in uevent.splitlines() if "=" in line
        )
        if properties.get("HID_ID") != HID_ID:
            continue
        if serial is not None and properties.get("HID_UNIQ") != serial:
            continue
        if port is not None and port not in hid.parts:
            continue
        devices.append(DEVICE_DIR / entry.name)
    if not devices:
        raise OSError("No matching Cleware USB-Ampel found")
    if len(devices) > 1:
        raise OSError(
            "Multiple Cleware USB-Ampel devices found. Use --usb-serial or --usb-port."
        )
    return devices[0]


class LightBusyError(OSError):
    """Another command holds the light."""


@contextlib.contextmanager
def open_device(serial=None, port=None, wait=None):
    """Open the light and hold an exclusive lock while the caller writes.

    Wait up to wait seconds for another holder to finish. None waits forever.
    """
    with find_device(serial, port).open("wb", buffering=0) as device:
        if wait is None:
            fcntl.flock(device, fcntl.LOCK_EX)
        else:
            deadline = time.monotonic() + wait
            while True:
                try:
                    fcntl.flock(device, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise LightBusyError(
                            "The light is busy. Another command holds it."
                        ) from None
                    time.sleep(0.01)
        yield device


def write_channel(device, color, state):
    # hidraw expects a leading zero for an unnumbered report.
    report = bytes((0, 0, CHANNELS[color], state))
    if os.write(device.fileno(), report) != len(report):
        raise OSError(f"Incomplete USB report for {color}")


def set_lights(device, colors, state=1):
    """Set the selected colors and switch all other colors off."""
    for color in CHANNELS:
        if color not in colors:
            write_channel(device, color, 0)
    for color in CHANNELS:
        if color in colors:
            write_channel(device, color, state)


def cycle(device):
    try:
        for color in CHANNELS:
            set_lights(device, (color,))
            print(color, flush=True)
            time.sleep(1)
    finally:
        set_lights(device, ())


def flash(device, colors, interval, count=0):
    """Blink the colors in software until count blinks or an interrupt.

    Firmware 0x0080 ignores Cleware's flash states 16 to 18 and shows steady light.
    """
    blinks = 0
    try:
        while count == 0 or blinks < count:
            set_lights(device, colors)
            time.sleep(interval)
            set_lights(device, ())
            time.sleep(interval)
            blinks += 1
    finally:
        set_lights(device, ())


def blink_count(text):
    count = int(text)
    if count < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usb-serial", help="USB descriptor serial string")
    parser.add_argument("--usb-port", help="Linux USB port path, for example 3-2.1.4")
    commands = parser.add_subparsers(dest="command", required=True)
    steady = commands.add_parser("set", help="Turn on the listed colors")
    steady.add_argument("colors", nargs="+", choices=CHANNELS)
    commands.add_parser("off", help="Turn all colors off")
    commands.add_parser("cycle", help="Show red, yellow and green for one second each")
    blink = commands.add_parser("flash", help="Blink the listed colors until Ctrl+C")
    blink.add_argument(
        "interval", choices=FLASH_INTERVALS, help="On time and off time in seconds"
    )
    blink.add_argument("colors", nargs="+", choices=CHANNELS)
    blink.add_argument(
        "--count",
        type=blink_count,
        default=0,
        help="Stop after this many blinks (0: never)",
    )

    args = parser.parse_args()
    try:
        with open_device(args.usb_serial, args.usb_port) as device:
            if args.command == "cycle":
                cycle(device)
            elif args.command == "set":
                set_lights(device, args.colors)
            elif args.command == "flash":
                flash(device, args.colors, float(args.interval), args.count)
            else:
                set_lights(device, ())
    except KeyboardInterrupt:
        return 130
    except OSError as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
