# SPDX-License-Identifier: GPL-3.0-or-later
"""Require full executable-line and branch coverage, compared without rounding."""

import json
import sys

totals = json.load(sys.stdin)["totals"]
lines, statements = totals["covered_lines"], totals["num_statements"]
print(f"Executable lines covered: {lines}/{statements}")
if "num_branches" not in totals:
    sys.exit("The report has no branch data. Enable branch coverage.")
branches, branch_total = totals["covered_branches"], totals["num_branches"]
print(f"Branches covered: {branches}/{branch_total}")
if not statements or lines != statements:
    sys.exit("Executable-line coverage is below 100%")
if branches != branch_total:
    sys.exit("Executable-branch coverage is below 100%")
