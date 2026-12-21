# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the quality evidence that CI publishes to the quality-metrics branch.

Read reports/coverage.json and reports/mutation.json. Write a Shields.io
endpoint file for each README metric badge and a README.md with the counts.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"


def color(percent):
    if percent >= 99:
        return "brightgreen"
    if percent >= 90:
        return "green"
    if percent >= 80:
        return "yellow"
    return "red"


def badge(label, percent):
    return {
        "schemaVersion": 1,
        "label": label,
        "message": f"{percent:.2f}%",
        "color": color(percent),
    }


def commit():
    if sha := os.environ.get("GITHUB_SHA"):
        return sha
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=True,
    ).stdout.strip()


def build(coverage, mutation, sha, site):
    lines, branches = coverage["lines"], coverage["branches"]
    badges = {
        "line-coverage": badge("line coverage", lines["percent"]),
        "branch-coverage": badge("branch coverage", branches["percent"]),
        "mutation-score": badge("mutation score", mutation["score"]),
    }
    (site / "badges").mkdir(parents=True, exist_ok=True)
    for name, data in badges.items():
        (site / "badges" / f"{name}.json").write_text(
            json.dumps(data) + "\n", encoding="utf-8"
        )
    rows = [
        ("Line coverage", lines["covered"], lines["total"], lines["percent"]),
        (
            "Branch coverage",
            branches["covered"],
            branches["total"],
            branches["percent"],
        ),
        ("Mutation score", mutation["killed"], mutation["total"], mutation["score"]),
    ]
    table = "".join(
        f"| {name} | {done}/{total} | {percent:.2f}% |\n"
        for name, done, total, percent in rows
    )
    survivors = "".join(f"{line}\n" for line in mutation["not_killed"])
    (site / "README.md").write_text(
        "# Agentic Traffic Light quality\n\n"
        f"Measured by CI on commit `{sha}`.\n\n"
        "| Check | Count | Score |\n| --- | --- | --- |\n"
        f"{table}\n"
        "## Mutants not killed\n\n"
        "docs/quality.md on master explains why each one is equivalent.\n\n"
        f"```text\n{survivors}```\n",
        encoding="utf-8",
    )
    return badges


def main():
    coverage = json.loads((REPORTS / "coverage.json").read_text(encoding="utf-8"))
    mutation = json.loads((REPORTS / "mutation.json").read_text(encoding="utf-8"))
    for name, data in build(coverage, mutation, commit(), REPORTS / "site").items():
        print(f"{name}: {data['message']}")


if __name__ == "__main__":
    sys.exit(main())
