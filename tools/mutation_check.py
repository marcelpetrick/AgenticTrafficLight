# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unit suite against isolated, deliberate changes to the USB driver."""

import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USB_MUTATIONS = (
    ("wrong color channel", '"yellow": 0x11', '"yellow": 0x12'),
    ("wrong report ID", "bytes((0, 0,", "bytes((1, 0,"),
    ("wrong return value", "    return 0\n", "    return 1\n"),
    ("never clear other lights", "if color not in colors:", "if False:"),
    ("accept short writes", "!= len(report)", "< 0"),
    ("skip the device lock", "fcntl.flock(device, fcntl.LOCK_EX)", "pass"),
    (
        "give up on the lock at once",
        "deadline = time.monotonic() + wait",
        "deadline = time.monotonic()",
    ),
    (
        "skip cycle cleanup",
        "            time.sleep(1)\n    finally:\n        set_lights(device, ())",
        "            time.sleep(1)\n    finally:\n        pass",
    ),
    (
        "skip flash cleanup",
        "            blinks += 1\n    finally:\n        set_lights(device, ())",
        "            blinks += 1\n    finally:\n        pass",
    ),
    (
        "never switch off during a blink",
        "            set_lights(device, ())\n            time.sleep(interval)\n            blinks",
        "            time.sleep(interval)\n            blinks",
    ),
)


MONITOR_MUTATIONS = (
    ("blocked beats waiting", 'else "red"\n', 'else "green"\n'),
    ("hide a question behind red", 'return "red+yellow" if', 'return "red" if'),
    ("waiting turns yellow", 'return "yellow"\n', 'return "green"\n'),
    ("never blink", "dark if step % 2 == 0 else color", "color"),
    (
        "stop blinking before a slow scan is ready",
        "(scan is not None and not scan.done())",
        "False",
    ),
    (
        "scan after the blink",
        "if prefetch is not None and step == steps - 1:",
        "if False:",
    ),
    ("blink during a dry run", "if not args.dry_run and shown", "if shown"),
    (
        "keep blinking after a failed write",
        "            time.sleep(BLINK_SECONDS * max(steps - step - 1, 0))\n            return\n",
        "            pass\n",
    ),
    ("ignore reset time", "and resets_at > now", "and resets_at >= now"),
    ("trust a Claude cache from the future", "return 0 <= age <=", "return age <="),
    (
        "poll the Codex quota without threads",
        "if states and now >= self.next_quota:",
        "if now >= self.next_quota:",
    ),
    (
        "block on a failed sub-agent",
        'if kind == "systemError" and subagent:',
        "if False:",
    ),
    (
        "treat every thread as a sub-agent",
        'thread.get("threadSource") == "subagent"',
        "True",
    ),
    (
        "inflate repeated color counts",
        "if shown is not None and shown != last_shown:",
        "if shown is not None:",
    ),
    (
        "count failed USB output",
        "\n                    shown = None\n",
        "\n                    shown = color\n",
    ),
    (
        "discard an observed quota block on a refresh error",
        "except READ_ERRORS:\n                    pass",
        "except READ_ERRORS:\n                    self.quota = {}",
    ),
    (
        "skip cleanup during the first USB write",
        "                attempted_output = True\n                try:\n                    show_color(color, args.usb_port)",
        "                try:\n                    show_color(color, args.usb_port)\n                    attempted_output = True",
    ),
)


def run_tests(directory):
    return subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def run_mutation(case, targets):
    filename, _label, before, after = case
    source = (ROOT / filename).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        (directory / "tests").mkdir()
        for production_file in targets:
            shutil.copyfile(ROOT / production_file, directory / production_file)
            test_file = Path("tests") / f"test_{production_file}"
            shutil.copyfile(ROOT / test_file, directory / test_file)
        (directory / filename).write_text(
            source.replace(before, after), encoding="utf-8"
        )
        return run_tests(directory)


def main():
    survivors = []
    targets = {
        "traffic_light.py": USB_MUTATIONS,
        "agent_status.py": MONITOR_MUTATIONS,
    }
    cases = [
        (filename, *mutation)
        for filename, mutations in targets.items()
        for mutation in mutations
    ]
    for filename, label, before, _after in cases:
        source = (ROOT / filename).read_text(encoding="utf-8")
        if source.count(before) != 1:
            sys.exit(f"Expected one match for mutation {label}")
    with ThreadPoolExecutor() as pool:
        baseline_run = pool.submit(run_tests, ROOT)
        results = list(pool.map(lambda case: run_mutation(case, targets), cases))
    baseline = baseline_run.result()
    if baseline.returncode:
        sys.exit(baseline.stderr)
    for (_filename, label, _before, _after), result in zip(cases, results):
        if result.returncode == 0:
            survivors.append(label)
        elif "unittest.loader._FailedTest" not in result.stderr and (
            "FAIL: " in result.stderr or "ERROR: test_" in result.stderr
        ):
            print(f"Detected: {label}")
        else:
            sys.exit(result.stderr)
    if survivors:
        sys.exit(f"Survived: {', '.join(survivors)}")


if __name__ == "__main__":
    main()
