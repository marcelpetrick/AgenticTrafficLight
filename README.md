# Agentic Traffic Light 🚦

[![Pipeline status](https://github.com/marcelpetrick/AgenticTrafficLight/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/AgenticTrafficLight/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/marcelpetrick/AgenticTrafficLight?sort=semver)](https://github.com/marcelpetrick/AgenticTrafficLight/releases/latest)
[![Line coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FAgenticTrafficLight%2Fquality-metrics%2Fbadges%2Fline-coverage.json)](https://github.com/marcelpetrick/AgenticTrafficLight/tree/quality-metrics)
[![Branch coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FAgenticTrafficLight%2Fquality-metrics%2Fbadges%2Fbranch-coverage.json)](https://github.com/marcelpetrick/AgenticTrafficLight/tree/quality-metrics)
[![Mutation score](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fmarcelpetrick%2FAgenticTrafficLight%2Fquality-metrics%2Fbadges%2Fmutation-score.json)](https://github.com/marcelpetrick/AgenticTrafficLight/tree/quality-metrics)
[![Python 3.15.3](https://img.shields.io/badge/python-3.15.3-3776AB?logo=python&logoColor=white)](.python-version)
[![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624?logo=linux&logoColor=black)](#quick-start)
[![Code style: Black](https://img.shields.io/badge/code%20style-black-000000)](https://github.com/psf/black)
[![Linter: Ruff](https://img.shields.io/badge/linter-ruff-D7FF64)](https://github.com/astral-sh/ruff)
[![Conventional Commits](https://img.shields.io/badge/commits-conventional-FE5196?logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org/)
[![Last commit](https://img.shields.io/github/last-commit/marcelpetrick/AgenticTrafficLight)](https://github.com/marcelpetrick/AgenticTrafficLight/commits/master)

![A USB traffic light beside a monitor that prints the agent monitor log](docs/agentic-traffic-light.jpg)

Illustration from the blog post [USB Traffic Light for the agent fleet](https://marcelpetrick.bplaced.net/wp_solutionsnotcode/?p=2351).

See at a glance what your AI coding agents need from you.
The agent monitor works with **Claude Code** and **OpenAI Codex**, side by side.
It watches every local session of both, in two profiles each (for example a private and a work account), and shows their combined state on a Cleware USB-Ampel traffic light on your desk.
You look up from other work and know whether an agent is blocked, waits for an answer, or still works.

## What the colors mean

| Light | Meaning | What to do |
| --- | --- | --- |
| Red, steady | An agent is blocked: a system error, a blocked Codex goal, or a used-up quota or spend limit. | Open the blocked session and fix the cause. |
| Yellow, blinking | An agent waits for your answer or approval. | Answer the question or approve the step. |
| Red and blinking yellow | One agent is blocked and another waits for you. | Answer the waiting agent, then fix the blocker. |
| Green | At least one agent works, none is blocked or waiting, and every profile can be read. | Nothing. Let them work. |
| Off | All agents are idle, no session runs, or a profile cannot be read. | Start new work, or check the monitor output for `unavailable`. |

Red wins over green and off. Yellow blinks beside red, so a question is never hidden. An unreadable profile turns green off, because the monitor cannot vouch for it.
The monitor scans again five seconds after each scan ends. A scan usually takes well under a second, but a slow Claude CLI call can take up to 10 seconds.

## Quick start

You need Linux, Python 3.15, the light on a USB port, and Claude Code, Codex or both. The monitor skips a profile folder that does not exist.
The monitor never starts by itself, also not after a reboot. You start it when you want it.

1. Check that Linux sees the light. Look for `Cleware GmbH USB-Ampel` in the output.

   ```sh
   lsusb -d 0d50:0008
   ```

2. Install the udev rule once, so your login can write to the light. Then unplug the light and plug it in again.

   ```sh
   sudo install -m 0644 udev/70-cleware-ampel.rules /etc/udev/rules.d/70-cleware-ampel.rules
   sudo udevadm control --reload-rules
   ```

   Check the access. Look for your account with `rw-` in the output.

   ```sh
   getfacl /dev/input/by-id/usb-Cleware_GmbH_USB-Ampel_63813-hidraw
   ```

3. Install the monitor's one dependency from a clone or an unpacked [release](https://github.com/marcelpetrick/AgenticTrafficLight/releases/latest).

   ```sh
   python3.15 -m venv .venv
   .venv/bin/python -m pip install -r requirements-monitor.txt
   ```

4. Check what the monitor sees, without touching the light.

   ```sh
   .venv/bin/python agent_status.py --once --dry-run
   ```

5. Start the monitor. Press Ctrl+C to stop it. It switches the light off when it stops.

   ```sh
   .venv/bin/python agent_status.py
   ```

## Reading the output

The monitor prints its version, then one line each time the state changes. Example output over a few minutes:

```text
Cleware agent monitor 0.7.3
green claude=idle,running,running claude-dmo=idle,running codex=idle,idle,running codex-dmo=idle shown=red:0,red+yellow:0,yellow:0,green:1,off:0
yellow claude=idle,running,waiting claude-dmo=idle,running codex=idle,idle,running codex-dmo=idle shown=red:0,red+yellow:0,yellow:1,green:1,off:0
red+yellow claude=blocked,waiting claude-dmo=idle codex=running codex-dmo=idle shown=red:0,red+yellow:1,yellow:1,green:1,off:0
off claude=idle claude-dmo=idle codex=idle codex-dmo=idle usb=busy shown=red:0,red+yellow:1,yellow:1,green:1,off:0
```

Read each line from left to right:

| Part | Example | Meaning |
| --- | --- | --- |
| Color | `yellow` | What the light shows now: `red`, `red+yellow`, `yellow`, `green` or `off`. |
| Profile | `claude=idle,running,waiting` | One state per session in that profile, sorted. A used-up quota adds `blocked`, a failed read adds `unavailable`. `claude` and `claude-dmo` are Claude Code profiles, `codex` and `codex-dmo` are Codex profiles. A profile without sessions shows `idle`. |
| USB note | `usb=busy` | Only when the write failed. `busy`: a `traffic_light.py` command holds the light. `unavailable`: the light is unplugged or not accessible. |
| Counts | `shown=red:0,...,green:1` | How often each color started since the monitor started. A dry run says `planned=` instead. |

### Session states

| State | Claude Code | Codex | Light |
| --- | --- | --- | --- |
| `blocked` | The session failed or is blocked, or the account quota is used up. | A thread hit a system error, its goal is blocked or over budget, or the account reached its quota or spend control. | Red |
| `waiting` | The session waits for your reply. | A thread waits for your approval or input. | Yellow, blinking |
| `running` | The session works. | A thread is active. | Green |
| `idle` | The session finished its turn or stopped. | A thread is idle or not loaded. A failed sub-agent also counts as idle, because its parent handles it. | Off |
| `unavailable` | The CLI call failed or returned bad data. | The socket or a thread read failed. | Off, unless another session is blocked or waiting. It also stops green. |

## What the monitor watches

| Source | How the monitor reads it |
| --- | --- |
| Claude profiles `~/.claude` and `~/.claude-dmo` | `claude agents --json` for each profile. |
| Claude quota | The `abtop-rate-limits.json` cache in each profile, written by the separate tool abtop. Without a cache file from the last five minutes, a Claude quota limit does not turn the light red. |
| Codex profiles `~/.codex` and `~/.codex-dmo` | The local App Server socket: loaded threads, goals and, once a minute, the quota. A failed sub-agent does not turn the light red. |

The monitor reads all profiles at the same time, five seconds after the previous scan ends. A quota counts only for a profile with at least one session. It writes only to the light.
See [agent status](docs/agent-status.md) for the full color rules, detached start, released versions and options such as `--usb-port`.

## Control the light by hand

`traffic_light.py` sets the light directly. It uses only the Python standard library.
While a `flash` or `cycle` command runs, the monitor skips its writes and prints `usb=busy`.

![Terminal output from the Python command help](docs/cli-help.png)

1. Cycle through all three colors. Each stays on for one second. The cycle ends with all lights off.

   ```sh
   python3 traffic_light.py cycle
   ```

2. Set a color or a combination.

   ```sh
   python3 traffic_light.py set green
   python3 traffic_light.py set red yellow
   python3 traffic_light.py flash 0.5 yellow --count 10
   python3 traffic_light.py off
   ```

`set` replaces the full light state and switches off any color you do not name.
`flash` takes an interval of `0.5`, `1` or `2` seconds and blinks until Ctrl+C or `--count` blinks. It ends with all lights off.
After `set` or `off`, a running monitor sets its own color again within five seconds.
With more than one light, select one with `--usb-serial`, or with `--usb-port` (for example `3-2.1.4`) when the serials match.
Use `udevadm info -q path -n /dev/hidraw9` to see a node's USB port path.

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

## Hardware

The light is a Cleware USB-Ampel (`0d50:0008`) with red, yellow and green channels.
[Hardware and USB protocol](docs/hardware.md) records the device details, the report format and Cleware's own software.

## Build and test

Run `./localPipeline.sh` from a clean clone. It stops at the first failure and prints `==> All checks passed` at the end.
You need Python 3.15.3 (see `.python-version`), Git, curl, tar and systemd 254 or later for `udevadm verify`.
Set `PYTHON` when `python3` is another version, for example `PYTHON=python3.15 ./localPipeline.sh`.
No secrets are needed. The script runs these steps in order. [localPipeline.sh](localPipeline.sh) is the reference.

1. Check the Python version. Build `.venv` with the pinned tools when `.python-version` or a requirements file changes. Delete `.venv` to force a rebuild.
2. Fetch actionlint and ShellCheck into `.cache` and check their SHA-256 sums.
3. Lint and format: Ruff, Black, PyMarkdown, yamllint, ShellCheck on every tracked `*.sh`, actionlint, `udevadm verify` and the README Python badge. Then check that the [project history chart](#project-history) matches `HEAD`.
4. Run the tests under coverage. The gate needs 100 % of lines and 100 % of branches.
5. Run the mutation checks. Every hand-written mutant must fail the tests. mutmut must reach the minimum score in `tools/mutation_score.py`.
6. Build the quality report and badge files in `reports/site`.
7. Build the release archive and check its checksums.

The tests check reports without a USB device. The release build runs the packaged command and checks the missing-device error.
The build writes a Linux source archive, SHA-256 checksums, an SPDX SBOM and a changelog in `dist/`.
The build takes its version from `__version__` in `agent_status.py`. A release tag must match it. For a release, use the version and the steps in the [work record](docs/requirements.md#ci-and-release-decisions).
The workflow `.github/workflows/ci.yml` runs `localPipeline.sh` on every push and pull request.
It also runs actionlint on its YAML and embedded shell commands.
On `master`, CI commits the measured coverage and mutation score to the [`quality-metrics` branch](https://github.com/marcelpetrick/AgenticTrafficLight/tree/quality-metrics). The coverage and mutation badges show those values.
See [quality gates](docs/quality.md) for the baselines and the accepted mutants.
See the [architecture](docs/architecture.md) and [work record](docs/requirements.md).

## Project history

![Lines of code per area across the Agentic Traffic Light history](docs/history/loc-history.svg)

The chart measures every first-parent commit from Git objects. It never checks out or changes the work tree.
It stacks non-blank, non-comment lines for the light controller, the agent monitor, tests, tooling and documentation.
The black line uses the right axis and shows tests divided by product code (controller and monitor).
Red dashed lines are release tags. The blue line is the current version. The generated chart files are not counted.

- Current counts: [docs/history/loc-current.md](docs/history/loc-current.md).
- Refresh: run `git fetch --tags && .venv/bin/python tools/history_chart.py`, then commit both files with the change they describe. To add them to your last commit, run `git commit --amend --no-edit` after the script. The script reads `HEAD`, so commit first and generate second.
- Check: `./localPipeline.sh` runs the script with `--check`. A stale chart stops the pipeline and CI.

The chart and the table are documentation. The release archive does not ship them.

The project started in the [codingWithGPT](https://github.com/marcelpetrick/codingWithGPT) monorepo.
Its history moved here on 2026-12-08 with authors, dates and messages kept.
Releases v0.2.4 to v0.4.1 are on the [codingWithGPT releases page](https://github.com/marcelpetrick/codingWithGPT/releases) under the tag prefix `usb-traffic-light-`.

## License

The project uses GNU GPL v3 or later. See [LICENSE](LICENSE).
