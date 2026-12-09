# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the coverage gate against small coverage.py JSON reports."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "tools" / "check_coverage.py"


def run_gate(lines, statements, branches, branch_total, *args):
    report = {
        "totals": {
            "covered_lines": lines,
            "num_statements": statements,
            "covered_branches": branches,
            "num_branches": branch_total,
        }
    }
    return subprocess.run(
        [sys.executable, GATE, *args],
        input=json.dumps(report),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class CoverageGateTest(unittest.TestCase):
    def test_full_coverage_passes(self):
        result = run_gate(339, 339, 116, 116)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Executable lines covered: 339/339", result.stdout)
        self.assertIn("Branches covered: 116/116", result.stdout)

    def test_one_missed_line_fails(self):
        result = run_gate(338, 339, 116, 116)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("line coverage is below 100%", result.stderr)

    def test_one_missed_branch_fails(self):
        result = run_gate(339, 339, 115, 116)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("branch coverage is below 100%", result.stderr)

    def test_writes_the_counts_for_the_badges(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "reports" / "coverage.json"
            result = run_gate(338, 339, 116, 116, report)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                json.loads(report.read_text(encoding="utf-8")),
                {
                    "lines": {"covered": 338, "total": 339, "percent": 99.71},
                    "branches": {"covered": 116, "total": 116, "percent": 100.0},
                },
            )

    def test_empty_report_fails(self):
        result = run_gate(0, 0, 0, 0)
        self.assertNotEqual(result.returncode, 0)

    def test_missing_branch_data_fails(self):
        report = {"totals": {"covered_lines": 1, "num_statements": 1}}
        result = subprocess.run(
            [sys.executable, GATE],
            input=json.dumps(report),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
