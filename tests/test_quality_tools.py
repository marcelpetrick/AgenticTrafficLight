# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the mutation gate and the quality site with small inputs."""

import json
import subprocess
import tempfile
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools import mutation_score, quality_site

RESULTS = """\
    traffic_light.x_main__mutmut_1: killed
    traffic_light.x_main__mutmut_2: survived
    agent_status.x_blink__mutmut_3: timeout
    agent_status.x_blink__mutmut_4: no tests
    agent_status.x_blink__mutmut_5: killed
warnings.warn("not a mutant: line")
"""


class MutationScoreTest(unittest.TestCase):
    def test_every_mutant_that_is_not_killed_counts_against_the_score(self):
        statuses, not_killed = mutation_score.parse(RESULTS)
        self.assertEqual(
            statuses, Counter(killed=2, survived=1, timeout=1, **{"no tests": 1})
        )
        self.assertEqual(
            not_killed,
            [
                "traffic_light.x_main__mutmut_2: survived",
                "agent_status.x_blink__mutmut_3: timeout",
                "agent_status.x_blink__mutmut_4: no tests",
            ],
        )
        self.assertEqual(mutation_score.score(statuses), Fraction(40))

    def test_gate_compares_without_rounding(self):
        statuses = Counter(killed=9835, survived=165)
        self.assertIsNone(mutation_score.check(statuses, "98.35"))
        statuses = Counter(killed=9834, survived=166)
        self.assertEqual(
            mutation_score.check(statuses, "98.35"),
            "Mutation score 98.34% is below 98.35%",
        )

    def test_the_baseline_cannot_drop_below_the_floor(self):
        self.assertEqual(
            mutation_score.check(Counter(killed=1), "79.99"),
            "The minimum 79.99% is below the 80% floor",
        )
        self.assertIsNone(mutation_score.check(Counter(killed=1)))

    def test_no_mutants_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "^mutmut reported no mutants$"):
            mutation_score.score(Counter())

    def test_main_writes_the_report_and_fails_below_the_minimum(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(mutation_score, "REPORT", Path(directory) / "m.json"),
            patch.object(mutation_score, "mutmut", side_effect=["", RESULTS]) as run,
            patch("builtins.print"),
        ):
            self.assertEqual(
                mutation_score.main(), "Mutation score 40.00% is below 98.83%"
            )
            report = json.loads(mutation_score.REPORT.read_text(encoding="utf-8"))
        self.assertEqual(run.call_args_list[1].args, ("results", "--all", "true"))
        self.assertEqual(
            (report["killed"], report["total"], report["score"]), (2, 5, 40.0)
        )
        self.assertEqual(len(report["not_killed"]), 3)

    def test_main_reports_a_failed_mutmut_run(self):
        error = subprocess.CalledProcessError(2, ["mutmut"], output="boom")
        with (
            patch.object(mutation_score, "mutmut", side_effect=error),
            patch("builtins.print"),
        ):
            self.assertEqual(mutation_score.main(), "mutmut failed with exit code 2")


class QualitySiteTest(unittest.TestCase):
    def test_builds_one_endpoint_per_metric_and_a_readme(self):
        coverage = {
            "lines": {"covered": 378, "total": 378, "percent": 100.0},
            "branches": {"covered": 121, "total": 122, "percent": 99.18},
        }
        mutation = {
            "killed": 85,
            "total": 100,
            "score": 85.0,
            "not_killed": ["agent_status.x_main__mutmut_1: survived <&>"],
        }
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            quality_site.build(coverage, mutation, "abc123", site)
            badge = json.loads(
                (site / "badges" / "mutation-score.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                badge,
                {
                    "schemaVersion": 1,
                    "label": "mutation score",
                    "message": "85.00%",
                    "color": "yellow",
                },
            )
            branch = json.loads(
                (site / "badges" / "branch-coverage.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                (branch["message"], branch["color"]), ("99.18%", "brightgreen")
            )
            page = (site / "README.md").read_text(encoding="utf-8")
            self.assertFalse((site / "index.html").exists())
        # GitHub shows README.md when someone opens the quality-metrics branch.
        self.assertIn("Measured by CI on commit `abc123`.", page)
        self.assertIn("| Branch coverage | 121/122 | 99.18% |", page)
        # Mutant lines go in a code block, so Markdown cannot change them.
        self.assertIn("```text\nagent_status.x_main__mutmut_1: survived <&>\n```", page)

    def test_colors_follow_the_score(self):
        for percent, expected in (
            (99, "brightgreen"),
            (90, "green"),
            (80, "yellow"),
            (79.99, "red"),
        ):
            with self.subTest(percent=percent):
                self.assertEqual(quality_site.color(percent), expected)

    def test_commit_prefers_the_ci_sha(self):
        with patch.dict(quality_site.os.environ, {"GITHUB_SHA": "cafe"}):
            self.assertEqual(quality_site.commit(), "cafe")


if __name__ == "__main__":
    unittest.main()
