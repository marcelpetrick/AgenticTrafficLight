# SPDX-License-Identifier: GPL-3.0-or-later
"""Run mutmut on the production modules and require a minimum mutation score.

The score is killed mutants divided by all mutants. Survived, timed-out,
untested, suspicious and skipped mutants all stay in the denominator.
"""

import json
import os
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "mutation.json"
# The verified baseline from docs/quality.md. Raise it when the score rises.
# Lower it only with a decision recorded there.
MINIMUM_SCORE = "98.34"
# The project-wide floor that no baseline may go below.
FLOOR = "80"


def parse(results):
    """Return a Counter of statuses and the mutants that were not killed."""
    statuses = Counter()
    not_killed = []
    for line in results.splitlines():
        name, separator, status = line.strip().rpartition(": ")
        if not separator or "__mutmut_" not in name:
            continue
        statuses[status] += 1
        if status != "killed":
            not_killed.append(f"{name}: {status}")
    return statuses, not_killed


def score(statuses):
    """Return the exact score as a fraction of 100."""
    total = sum(statuses.values())
    if not total:
        raise ValueError("mutmut reported no mutants")
    return Fraction(statuses["killed"] * 100, total)


def check(statuses, minimum=MINIMUM_SCORE):
    """Return an error message when the score is below the minimum, else None."""
    if Fraction(minimum) < Fraction(FLOOR):
        return f"The minimum {minimum}% is below the {FLOOR}% floor"
    measured = score(statuses)
    if measured < Fraction(minimum):
        return f"Mutation score {float(measured):.2f}% is below {minimum}%"
    return None


def mutmut(*args):
    return subprocess.run(
        ["mutmut", *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        check=True,
    ).stdout


def main():
    try:
        mutmut("run", "--max-children", str(os.cpu_count() or 1))
        results = mutmut("results", "--all", "true")
    except subprocess.CalledProcessError as error:
        print(error.stdout[-4000:], file=sys.stderr)
        return f"mutmut failed with exit code {error.returncode}"
    statuses, not_killed = parse(results)
    measured = score(statuses)
    total = sum(statuses.values())
    print(f"Mutants killed: {statuses['killed']}/{total} ({float(measured):.2f}%)")
    for status, count in sorted(statuses.items()):
        print(f"  {status}: {count}")
    for line in not_killed:
        print(f"Not killed: {line}")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(
        json.dumps(
            {
                "killed": statuses["killed"],
                "total": total,
                "score": round(float(measured), 2),
                "minimum": MINIMUM_SCORE,
                "statuses": dict(sorted(statuses.items())),
                "not_killed": not_killed,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return check(statuses)


if __name__ == "__main__":
    sys.exit(main())
