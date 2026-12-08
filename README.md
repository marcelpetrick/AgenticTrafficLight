# Agentic Traffic Light

[![Pipeline status](https://github.com/marcelpetrick/AgenticTrafficLight/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/AgenticTrafficLight/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/marcelpetrick/AgenticTrafficLight?sort=semver)](https://github.com/marcelpetrick/AgenticTrafficLight/releases/latest)
[![Coverage: 100% lines and branches](https://img.shields.io/badge/coverage-100%25%20lines%20%26%20branches-brightgreen)](docs/requirements.md#ci-and-release-decisions)
[![Mutants: all killed](https://img.shields.io/badge/mutants-all%20killed-brightgreen)](tools/mutation_check.py)
[![Python 3.14.10](https://img.shields.io/badge/python-3.14.10-3776AB?logo=python&logoColor=white)](.python-version)
[![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624?logo=linux&logoColor=black)](#setup-and-use)
[![Code style: Black](https://img.shields.io/badge/code%20style-black-000000)](https://github.com/psf/black)
[![Linter: Ruff](https://img.shields.io/badge/linter-ruff-D7FF64)](https://github.com/astral-sh/ruff)
[![Conventional Commits](https://img.shields.io/badge/commits-conventional-FE5196?logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org/)
[![Last commit](https://img.shields.io/github/last-commit/marcelpetrick/AgenticTrafficLight)](https://github.com/marcelpetrick/AgenticTrafficLight/commits/master)

![A USB traffic light beside a monitor that prints the agent monitor log](docs/agentic-traffic-light.jpg)

Illustration from the blog post [USB Traffic Light for the agent fleet](https://marcelpetrick.bplaced.net/wp_solutionsnotcode/?p=2351).

Show the state of your local Claude and Codex agents on a Cleware USB-Ampel traffic light.
Control the light on Linux from Python. The light has red, yellow and green channels.

## Hardware and firmware

| Item | Finding |
| --- | --- |
| USB identity | Cleware GmbH USB-Ampel, vendor `0d50`, product `0008`. |
| USB release | `bcdDevice = 0x0080`, shown as `0.80` by `lsusb`. |
| USB interface | Low speed at 1.5 Mbit/s. HID 1.11, interface 0. Linux uses `usbhid` and `hid-generic`. |
| Endpoints | Interrupt IN `0x81` and OUT `0x02`. Each advertises an 8-byte maximum packet and a 10 ms interval. |
| Reports | Vendor-defined, with 6 input bytes and 3 output bytes. Reports have no report ID. |
| Power | The attached unit reports bus power and a 100 mA maximum in its descriptor. Cleware lists up to 440 mA for the product. Actual current was not measured. |
| Controller | Likely Cypress CY7C63813 enCoRe II. It has an M8C core, 8 KiB of flash and 256 bytes of RAM. The chip marking and package remain unverified. |

The USB descriptor presents `63813` as the serial string. Cleware's Linux source treats it as a controller marker.
The source assigns hardware revision 13 and reads the unit's actual serial from device memory.
The controller part is an inference from that marker and the Cypress part number.
The available sources give host software and a controller data sheet. The device firmware image and PCB schematic remain unknown.
[Cleware Linux sources](https://www.cleware.info/downloads/Linux_Ubuntu.zip) ·
[Infineon controller data sheet](https://www.infineon.com/assets/row/public/documents/30/49/infineon-cy7c63310-cy7c638xx-encore-ii-low-speed-usb-peripheral-controller-datasheet-en.pdf)

The standard shop model is article 37-1. Cleware lists a 40 × 90 × 23 mm IP30 indoor housing and a range of −20 to +80 °C.
Cleware describes seven LEDs of about 200 mcd each in each color area.
The shop offers cable length and splash protection options. The USB descriptors do not identify the fitted options.
[Shop product page](https://www.cleware-shop.de/USB-Ampel-EN) ·
[Cleware hardware description](https://www.cleware.info/data/usbampel_E.html)

## What the light can do

| Function | Evidence |
| --- | --- |
| Show red, yellow or green | Cleware documents three independent channels. |
| Show two colors together | Cleware shows red and yellow together in the device manual. The Python command sends one report per channel. |
| Switch all channels off | Cleware provides a command to clear all channels. |
| Flash a channel | Cleware documents states 16, 17 and 18 for firmware version 104 or later. The attached unit (`0x0080`) shows steady light for them, so `flash` blinks in software. |
| Report switch state | Cleware's API defines `GetSwitch`. This reports the logical switch state. |
| Run as USB-WatchLight | Cleware documents a heartbeat mode for supported firmware. It shows one color at a time and starts at red. |

[Device manual](https://www.cleware.info/downloads/english/devices.pdf) ·
[Cleware API](https://www.cleware.info/data/API_E.pdf) ·
[Cleware command FAQ](https://www.cleware-shop.de/FAQs/en)

The attached light reported red, yellow, green, off, and red plus yellow during live tests.
On 2026-12-04 the hardware flash states gave steady light at 0.5 s and 2 s. The software blink passed the same test.

## USB control

Write `00 channel state` as three bytes to interrupt endpoint `0x02`.
Use channel `0x10` for red, `0x11` for yellow and `0x12` for green.
Use state `0` for off and `1` for steady on.
Add a zero report ID byte at the start when you use Linux hidraw.
For example, send `00 00 10 01` to hidraw to turn red on.
[Cleware Linux sources](https://www.cleware.info/downloads/Linux_Ubuntu.zip) ·
[Linux hidraw documentation](https://docs.kernel.org/7.0/hid/hidraw.html)

## Cleware software

| Tool | Use |
| --- | --- |
| ClewareControl | Windows interface for timers, sensor actions, device configuration and remote display. |
| USBampel / USBtrafficLight | Small Windows interface for manual control. |
| USBswitchCMD | Command-line control. The Linux package provides `USBswitchCmd` with source and example programs. |
| USBaccess | Windows DLL and Linux C and C++ source for integration. Cleware also provides LabVIEW samples. |

[Cleware downloads](https://www.cleware-shop.de/Software-E) ·
[Cleware Linux downloads](https://www.cleware-shop.de/Software-E/Linux)

The official Linux CLI built on Manjaro. It prints usage with `./USBswitchCmd -h`.
Its source uses the older `/dev/usb/hiddev*` interface.
Use `./USBswitchCmd -l` to list the available devices once you have access to that interface.
With one accessible light, use `./USBswitchCmd r y` for red and yellow or `./USBswitchCmd o` for all off.

## Setup and use

Linux with Python 3.14 is the supported target. The program uses only the standard library.
Run the commands from the repository root.

![Terminal output from the Python command help](docs/cli-help.png)

1. Check that Linux sees the light.

   ```sh
   lsusb -d 0d50:0008
   ```

2. Install the udev rule once.

   ```sh
   sudo install -m 0644 udev/70-cleware-ampel.rules /etc/udev/rules.d/70-cleware-ampel.rules
   sudo udevadm control --reload-rules
   ```

   Unplug the light and plug it in again. The active local login gets access after each replug or reboot.
   Check for an entry with your account and `rw-` in the output of `getfacl`.

   ```sh
   getfacl /dev/input/by-id/usb-Cleware_GmbH_USB-Ampel_63813-hidraw
   ```

3. Cycle through all three colors. Each stays on for one second. The cycle ends with all lights off.

   ```sh
   python3 traffic_light.py cycle
   ```

4. Set a color or a combination.

   ```sh
   python3 traffic_light.py set green
   python3 traffic_light.py set red yellow
   python3 traffic_light.py set red yellow green
   python3 traffic_light.py flash 0.5 yellow --count 10
   python3 traffic_light.py off
   ```

Use `set` to replace the full light state. It switches off any color you do not name.
Use `flash` with an interval of `0.5`, `1` or `2` seconds. Each color stays on for the interval, then off for the interval.
`flash` runs until you press Ctrl+C, or for the number of blinks in `--count`. It ends with all lights off.
Each command holds an exclusive lock on the light until it ends. While `flash` or `cycle` runs, the monitor skips its writes and prints `usb=busy`.
After the command ends, or after `set` and `off`, the monitor sets its own color within five seconds.
The program sends changes in separate reports, one per channel.
The channel changes can therefore take effect at slightly different times.
If you connect more than one light, use `--usb-serial` when the USB descriptor strings differ.
If the strings match, use `--usb-port` with the physical port path, for example `3-2.1.4`.
Use `udevadm info -q path -n /dev/hidraw9` to see a node's USB path. Use the node name for your light.

### Temporary access

Use this command if you need access for one USB connection.

```sh
sudo setfacl -m "u:$(id -un):rw" /dev/input/by-id/usb-Cleware_GmbH_USB-Ampel_63813-hidraw
```

### Small Python example

```python
from traffic_light import open_device, set_lights

with open_device("63813") as device:
    set_lights(device, ("red", "yellow"))
```

Use `open_device` to hold the same lock as the CLI. Pass `wait=` in seconds to fail with `LightBusyError` instead of waiting for another holder.

## Monitor Claude and Codex agents

Run the optional Python monitor to show the combined state of Claude, Claude DMO, Codex and Codex DMO.
Red stays steady for a blocker. Yellow blinks when an agent waits for you, also beside red.
The monitor prints its version at startup and keeps color counts for the current run.
See [agent status](docs/agent-status.md) for installation, color priority and coverage.

## Build and test

Run `./localPipeline.sh` from a clean clone. It stops at the first failure and prints `==> All checks passed` at the end.
You need Python 3.14.10 (see `.python-version`), Git, curl, tar and systemd 254 or later for `udevadm verify`.
Set `PYTHON` when `python3` is another version, for example `PYTHON=python3.14 ./localPipeline.sh`.
No secrets are needed. The script runs these steps in order. [localPipeline.sh](localPipeline.sh) is the reference.

1. Check the Python version. Build `.venv` with the pinned tools when `.python-version` or a requirements file changes. Delete `.venv` to force a rebuild.
2. Fetch actionlint and ShellCheck into `.cache` and check their SHA-256 sums.
3. Lint and format: Ruff, Black, PyMarkdown, yamllint, ShellCheck on every tracked `*.sh`, actionlint, `udevadm verify` and the README Python badge.
4. Run the tests under coverage. The gate needs 100 % of lines and 100 % of branches.
5. Run the mutation check. Every mutant must fail the tests.
6. Build the release archive and check its checksums.

The tests check reports without a USB device. The release build runs the packaged command and checks the missing-device error.
The build writes a Linux source archive, SHA-256 checksums, an SPDX SBOM and a changelog in `dist/`.
The build takes its version from `__version__` in `agent_status.py`. A release tag must match it. For a release, use the version and the steps in the [work record](docs/requirements.md#ci-and-release-decisions).
The workflow `.github/workflows/ci.yml` runs `localPipeline.sh` on every push and pull request.
It also runs actionlint on its YAML and embedded shell commands.
See the [architecture](docs/architecture.md) and [work record](docs/requirements.md).

## History

The project started in the [codingWithGPT](https://github.com/marcelpetrick/codingWithGPT) monorepo.
Its history moved here on 2026-12-08 with authors, dates and messages kept.
Releases v0.2.4 to v0.4.1 are on the [codingWithGPT releases page](https://github.com/marcelpetrick/codingWithGPT/releases) under the tag prefix `usb-traffic-light-`.

## License

The project uses GNU GPL v3 or later. See [LICENSE](LICENSE).
