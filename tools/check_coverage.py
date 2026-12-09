# SPDX-License-Identifier: GPL-3.0-or-later
"""Require full executable-line and branch coverage, compared without rounding.

Read a coverage.py JSON report on stdin. With a path argument, also write the
measured counts there for the quality badges.
"""

import json
import sys
from pathlib import Path


def summary(covered, total):
    return {
        "covered": covered,
        "total": total,
        "percent": round(covered * 100 / total, 2) if total else 0.0,
    }


def main(argv):
    totals = json.load(sys.stdin)["totals"]
    lines, statements = totals["covered_lines"], totals["num_statements"]
    print(f"Executable lines covered: {lines}/{statements}")
    if "num_branches" not in totals:
        return "The report has no branch data. Enable branch coverage."
    branches, branch_total = totals["covered_branches"], totals["num_branches"]
    print(f"Branches covered: {branches}/{branch_total}")
    if argv:
        report = Path(argv[0])
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(
            json.dumps(
                {
                    "lines": summary(lines, statements),
                    "branches": summary(branches, branch_total),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    if not statements or lines != statements:
        return "Executable-line coverage is below 100%"
    if branches != branch_total:
        return "Executable-branch coverage is below 100%"
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
