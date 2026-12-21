# Work record and requirements

Linux detects the light. Cleware's source gives the control reports.
The attached light reports the requested steady channel states after the user grants access.

## Plan

1. Identify the light and record its USB interface. Allow 5 minutes.
2. Verify the command bytes against Cleware's source. Allow 10 minutes.
3. Write tests and implement the Python commands. Allow 15 minutes.
4. Run checks from a clean clone and review the commits. Allow 20 minutes.
5. Cycle the light and test a pair of colors when access is available. Allow 5 minutes.

## Requirements

| ID | Source | Priority | Outcome | Decision and implementation | Acceptance check | Tests and evidence |
| --- | --- | --- | --- | --- | --- | --- |
| USB-01 | Owner, 2026-11-26 | Medium | Identify the hardware and describe what it can do. | Compare the USB descriptors with Cleware's Linux source and the controller data sheet. Record observed and inferred details in [hardware](hardware.md). | Match the IDs and report sizes against the attached light. Check the controller claim against both sources. | Manual: needs the physical light. Evidence in [hardware](hardware.md#hardware-and-firmware). |
| USB-02 | Owner, 2026-11-26 | High | Change the light from Python. | Use the Python standard library and Linux hidraw to avoid a third-party runtime dependency. Implement steady colors, a color cycle, all off, and a software blink at 0.5, 1 and 2 seconds. | Check the reports for each operation with a fixture. Confirm changes with the attached light when the account can open its control port. | `tests/test_traffic_light.py` (unit and CLI integration), `USB_MUTATIONS` in `tools/mutation_check.py`. Live colors: manual, needs the light. |
| USB-03 | Owner, 2026-11-26; AGENTS.md, 2026-12-08 | High | Keep tests, documentation and release checks in this repository. | Use Python unittest, Ruff, Black, coverage.py and pinned check tools. `localPipeline.sh` runs every check. The GitHub Actions workflow `ci.yml` calls it. | Run `./localPipeline.sh` from a clean clone. Check the release archive, checksum, SBOM and changelog. Record the hosted workflow status. | `tests/test_build_release.py`, `tests/test_check_coverage.py`, `./localPipeline.sh` in the `ci` workflow. |
| USB-04 | Owner, 2026-11-26 | Medium | Keep access after reboot and replug. | Install a udev rule for the USB-Ampel hidraw interface. Let systemd grant access to the active local login. | Verify the rule and simulate events for the light and an unrelated device. Replug after installation and check the account ACL. | `udevadm verify` in `./localPipeline.sh`. Replug ACL: manual, needs the light and a login seat. |
| USB-05 | Owner, 2026-11-26 | High | Show the state of local agents. | Use the profile status interfaces and color priority in the [monitor work record](agent-status.md). | Verify mixed states and read back live USB output. | `tests/test_agent_status.py` (unit, socket integration and CLI end-to-end), `MONITOR_MUTATIONS` in `tools/mutation_check.py`. Live agents: manual, needs signed-in profiles. |
| USB-06 | Owner, 2026-12-08 | High | Run the project as a standalone repository. | Import the history from `codingWithGPT` and leave a link there. See [the plan](plan.md). | `git log` shows the imported commits. No file points to the monorepo path. The monorepo folder links here. | Manual: `git log` and the link in `codingWithGPT`. Recorded in [the plan](plan.md). |
| USB-07 | Owner, 2026-12-08 | High | Start the monitor only when the owner says so. | No systemd unit, autostart entry, cron job or udev `RUN` action. The udev rule only grants access. Start it by hand as in [agent status](agent-status.md#install-and-run). | The release archive and the udev rule contain nothing that starts a program. | `test_release_ships_nothing_that_starts_the_monitor` and `test_rule_check_finds_programs_and_units` in `tests/test_build_release.py`. |
| USB-08 | Owner, 2026-12-21 | Low | Show how the project grew, as in the tokenUsage2 README. | `tools/history_chart.py` measures every first-parent commit from Git objects and writes `docs/history/loc-history.svg` and `docs/history/loc-current.md`. The README shows the chart under Project history. | `python tools/history_chart.py --check` passes in `./localPipeline.sh` and CI. The chart shows release tags and the current version without overlapping labels. | `tests/test_history_chart.py` (unit, and integration with a real Git repository). |

Choose one Linux source distribution for all supported CPU architectures.
The manual controller uses only the standard library. The monitor also needs `websockets`.
Use GNU GPL v3 or later for the source.
Use Python 3.15 for the verification and release pipeline.

## Chronological status

| Time (CET) | Step | Result |
| --- | --- | --- |
| 16:37 | Identify device | Linux sees `0d50:0008`, USB serial string `63813` and release field `0.80`. |
| 16:39 | Check the protocol | Cleware's source and the device descriptor agree on three output bytes. |
| 16:40 | Set the project boundary | Keep all changes below the project directory and commit on `master`. |
| 16:43 | Verify Python control reports | Nine fixture tests passed. Linux denied the live write. |
| 16:45 | Render the diagrams | Chromium rendered both Mermaid views with all relationship labels. |
| 16:46 | Verify a clean clone | Lint, format, coverage, mutation and release artifact checks passed. |
| 16:53 | Test the attached light | The user granted access. HID reports confirmed the cycle, red plus yellow, off, and green. |
| 16:54 | Check persistent access | The staged udev rule tagged the light in a simulation. |
| 17:10 | Verify the installed rule | The root-owned system file matches the project file. The existing connection has yet to get the tag. |

## Resume here

Requirements USB-01 to USB-06 pass. The latest release is on the [releases page](https://github.com/marcelpetrick/AgenticTrafficLight/releases/latest).
See [the plan](plan.md) for open steps. Releases up to v0.4.1 are in `codingWithGPT`.
Monitor 0.3.1 fixes a false red from failed Codex sub-agents. See [review 2026-12-07](review_20261207.md).
The local monitor runs from the released archive in `~/.local/opt/cleware-traffic-light`.

The workflow `.github/workflows/ci.yml` runs `./localPipeline.sh` on every push and pull request.

To check the light again:

1. Run `lsusb -d 0d50:0008` to check for the light.
2. Run `getfacl /dev/input/by-id/usb-Cleware_GmbH_USB-Ampel_63813-hidraw`. Look for your account with `rw-`.
3. Run `python3 traffic_light.py cycle`. Look for red, yellow, green, then off.
4. Run `python3 traffic_light.py flash 1 yellow --count 3`. Look for three yellow blinks, then off.
5. Run `.venv/bin/python agent_status.py --once --dry-run` to see the agent colors.

## Python checks

The first test run failed at import because the project had no controller module.
The implementation then passed all nine tests.
The fixture writes to a regular file and checks the bytes that would reach hidraw.
The CLI also ran with `--help` as a separate process. Coverage recorded 64 of 64 executable lines.
The live `cycle` command reached the correct device path. Linux denied access before the first report.

## CI and release decisions

Use one Linux archive for Python 3.15. Build and verify it with the version in
`.python-version`. The distro supplies the kernel HID driver.
The archive contains the controller, license and user documentation. Manual control uses the standard library. The optional monitor uses the pinned WebSocket dependency.
The dependency lock contains the development and lint tools. The release does not ship them.
The coverage gate counts all executable lines and branches in `traffic_light.py` and `agent_status.py`.
On 2026-12-08 the owner raised the gate from 99 % of lines to 100 % of lines and 100 % of branches.
Build scripts, checks and fixtures are development tools outside the released application.

The workflow runs `./localPipeline.sh` on every push and pull request.
The release job uses GitHub's `GH_TOKEN` from the workflow context. No project secrets are required.
The release job starts on tags such as `v1.2.3`. Use the major, minor and patch rules in Semantic Versioning.
The changelog selects Conventional Commit subjects since the highest reachable previous release tag.
The monorepo used the tag prefix `usb-traffic-light-`. The standalone repository uses plain tags.

To release:

1. Set `__version__` in `agent_status.py` to the new version and commit. The release job fails when the tag does not match it.
2. Run `./localPipeline.sh`. Look for `All checks passed`.
3. Run `git tag -a vX.Y.Z -m "Agentic Traffic Light vX.Y.Z"` and push the tag.
4. Wait for the release job. It builds the archive, checks it and creates the GitHub release.

Both Mermaid views rendered with Mermaid CLI 12.2.0 and Chromium.
They describe the Python process and the Linux HID driver observed on the host.
GitHub renders both views in this repository.

## Dependency updates

On 2026-12-09 all 23 PyPI pins, Python 3.14.11, `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0 and actionlint 1.7.12 were the latest stable releases.

On 2026-12-09 the mutation gate added mutmut 3.10.0, pytest 9.2.0 and their dependencies to `requirements-dev.txt`. They are development tools under MIT, BSD-2-Clause or BSD-3-Clause and are not shipped. See [quality gates](quality.md).

| Deferred update | Blocker | Check to retry |
| --- | --- | --- |
| Python 3.14.11 to 3.15.3 | `pyjson5` 2.0.1 has no CPython 3.15 wheel. `pymarkdownlnt` needs it through `application-properties`. The pipeline installs binary wheels only. | In a temporary directory, run `python3 -m pip download --only-binary=:all: --python-version 3.15.3 pyjson5==2.0.1`. Retry the interpreter upgrade once a wheel is available. Resolved on 2026-12-21: `pyjson5` 2.1.0 ships CPython 3.15 wheels, and the pipeline moved to Python 3.15.3. |

## Maintenance on 2026-12-11

The owner requested a public patch release under USB-03 and excluded mutation testing from the local maintenance run.
GitHub still runs its established quality checks on `master` and version tags.

The dependency review checked 36 PyPI pins against PyPI and checked the pinned Actions and binary tools against their upstream releases.
[Ruff 0.17.7](https://pypi.org/project/ruff/0.17.7/) was the only compatible update.
The [deferral register](maintenance-deferrals.md) records the Python and Pages findings.

The v0.6.2 baseline passed its [branch workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/48333990967) and [tag workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/48334414018).
The clean-clone maintenance checks with Python 3.14.11 and Ruff 0.17.7 passed 119 tests and covered all 378 executable lines and 122 branches of the shipped Python modules.
The archive passed both the packaged CLI smoke check and SHA-256 verification.
To reproduce the coverage and release checks, run the pipeline described in [Build and test](../README.md#build-and-test).

## Maintenance on 2026-12-21

The owner asked for all open work to be finished, pushed and released under USB-03.

The dependency review checked every PyPI pin, the pinned Actions and the binary tools against their upstream releases.
Nine PyPI pins and `actions/upload-pages-artifact` v5.0.1 had stable updates. All were applied.
`pyjson5` 2.1.0 ships CPython 3.15 wheels, so the pipeline moved to Python 3.15.3 and MD-02 is closed.
Python 3.15 argparse adds a closest-choice hint to invalid-choice errors. The CLI error test expects the new message.
The release is v0.7.0. The supported Python series changed, so the minor version goes up.

The clean-clone pipeline on Python 3.15.3 passed 119 tests, covered all 378 executable lines and 122 branches, and killed 1018 of 1030 mutants (98.83%, the baseline).
The [branch workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/50765372150) passed. MD-01 still applies.

## Maintenance cycle on 2026-12-21

After v0.7.0, the owner ran the full repository maintenance cycle under USB-03.

1. Release check: [v0.7.0](https://github.com/marcelpetrick/AgenticTrafficLight/releases/tag/v0.7.0) has four assets. Its [tag workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/50765854518) and [branch workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/50765849401) passed.
2. Dependencies: all 36 PyPI pins, Python 3.15.3, four Actions, actionlint and ShellCheck were the latest stable releases. Nothing changed.
3. Documentation: the 12 Markdown files had no broken internal link or anchor. All 48 external links returned HTTP 200.
   Mermaid CLI 12.2.0 rendered both C4 views. In the container view, the operator arrows crossed the boundary title. The edge order and title layout now keep them clear.
4. README: all 12 badge images load. The coverage and mutation badges show the values CI measured for v0.7.0.
5. Dependabot: alerts are on and GitHub lists no alert, pull request or issue.
6. Gates: 100% of lines and branches, and 1018 of 1030 mutants killed (98.83%). Both match the baseline.

## Badge publishing on 2026-12-21

The owner asked to work around MD-01 instead of accepting the warning (USB-03).
A `gh-pages` branch was checked first and rejected. GitHub builds branch-based Pages with its own workflow, and that workflow also runs `actions/deploy-pages` v5. Its log in another repository showed the same DEP0040 warning.
CI now uploads `reports/site` as an artifact. The `publish` job downloads it with the `gh` CLI, because `actions/download-artifact` v8.0.2 prints a Node DEP0005 warning. It commits it to the `quality-metrics` branch, and the badges read it through `raw.githubusercontent.com`.
Trade-off: `publish` needs `contents: write`, and the branch keeps one generated commit per green `master` push. `master` gets no generated commits.
Acceptance check: the `master` workflow runs `publish` with no warning annotation, and Shields.io renders the three metric badges from the branch.

## Commit review

| Commit | Requirement | Findings and evidence |
| --- | --- | --- |
| `328bf1a66cd8f8ca0e16091562245382da1a9857` | USB-01 | USB identity and report sizes match sysfs. Cleware's source identifies the controller marker. The chip marking still needs a physical check. |
| `e7237c46d1eb620f128a0a9ad2c389a21253a76b` | USB-02 | The fixtures cover channel selection, short writes, flash rates, cycle cleanup and access errors. The live test initially lacked write access. The user granted access and the steady states passed. |
| `f9a7e2e5a4e656e999e224fdb9619886fd0616dd` | USB-03 | The clean clone passed dependency, lint, format, workflow syntax, coverage, mutation and archive checks. Hosted CI and release publishing remain unverified. |
| `fdea77dc41baf25ae0cf72027f02286061612fbd` | USB-02 | The live input reports confirm the requested steady states. The flash interval needs visual confirmation. |
| `281737ae2ce2ea2d5c5ceda4d05d91cbd6d12e52` | USB-04 | Rule simulation matched the light only. The clean clone passed the rule and workflow checks. The archive contained the rule and its checksum matched. |
| `2c969e5dbd9125f6dd975409424f74e0cb5c613ac121584ec1a118738100064c` | USB-03 | The Ruff update passed lint, format, dependency and archive checks in an isolated clone. All 119 tests passed at the baseline line and branch coverage. |
| `89463d3f106cfa1bb064c968873c02595061223a98e08da5b493843fdb189b2e` | USB-03 | The pin updates passed the full pipeline on Python 3.14.11. `pip check` passed on 3.15.3 and found no new transitive dependencies. Coverage and mutation score stayed at baseline. |
| `9c69593609137d4fb0609b1b8c21ae09d48fb72a126c68733a3c93e3d3b4bdcd` | USB-03 | Only the edge order and boundary title changed. Mermaid CLI 12.2.0 rendered the view with no label overlap. Every relationship is unchanged. |
| `f27a512bbf6dfa529634bf1c64aad2f70ad04926afa86e694a05ee48102b41e3` | USB-03 | The first 3.15.3 run failed one CLI error test on the new argparse hint. After the test update, the clean clone and the branch workflow passed. |
| `71503934114296398b78d198825d459dfa0a04b842e5cc8ef28259bc0f90f44a` | USB-03 | The quality site test failed first on the missing README.md, then passed. actionlint, yamllint and the full pipeline passed. Shields.io rendered the badges from the new branch. The removed Pages job was the only use of `actions/deploy-pages`. |
| `161a381ebb57a407b0994783b5d07ad36d27e66c887cb7556b0b9f006e4f140e` | USB-03 | The [branch workflow](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/50818979161) passed and `publish` updated the branch. Its log showed a DEP0005 warning from `actions/download-artifact`. The next commit downloads with `gh` instead. |

The clean clone used Python 3.14.10 and installed all 22 pinned development dependencies.
The coverage gate counted 64 of 64 executable lines. The unit suite detected all six deliberate mutations.
The archive check ran the installed entry point from an extracted copy and verified its missing-device error.
The SHA-256 check matched the archive, SPDX SBOM and changelog.
The development dependency license metadata and bundled license text cover permissive, MPL 2.0 and GPL v3 licenses.
The release archive includes no development dependencies.

## Live hardware test

The user granted a temporary ACL and the controller accepted each command.
A separate process recorded six-byte HID input reports during each command.
Cleware's `GetSwitch` uses bits 0, 2 and 4 in the first byte for red, yellow and green.

| Command | Confirmed state | HID input |
| --- | --- | --- |
| `cycle` | Red, yellow, green, then off. | `8b`, `8e`, `9a`, `8a` in the first byte |
| `set red yellow` | Red and yellow together. | `8f 00 00 00 00 00` |
| `flash 0.5 yellow` | Steady yellow on 2026-12-04. The firmware ignores the hardware flash state. | `8e 00 00 00 00 00` |
| `flash 2 red yellow green` | Steady red, yellow and green for 10 s on 2026-12-04. | `9f 00 00 00 00 00` |
| Software `flash 1 yellow --count 30` | The owner saw the yellow blink. On for 1 s, then off for 1 s. | `8e` and `8a` changing about every second |
| `off` | All three channels off. | `8a 00 00 00 00 00` |
| `set green` | Green on at the end of the test. | `9a 00 00 00 00 00` |

## Persistent access test

The user asked to keep access across USB connections.
The rule matches only HID raw nodes with USB vendor `0d50` and product `0008`.
File number 70 loads before the system's seat access rule.
The `uaccess` tag grants an ACL to the active local login.
[systemd seat access](https://www.freedesktop.org/software/systemd/man/262/sd-login.html)

`udevadm verify` accepted the rule.
`udevadm test --extra-rules-dir` added `uaccess` to the attached light.
The same check before the rule did not add that tag.
The rule did not match the attached Dell dock HID node.
The user installed and reloaded the rule. The installed file matches the project file and passes `udevadm verify`.
After a replug on 2026-12-04 the node had the `uaccess` and `seat` tags and an ACL for the account. The replug test passed.
