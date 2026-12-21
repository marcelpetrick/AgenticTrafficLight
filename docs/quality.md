# Quality gates

This page records how the pipeline measures test quality, the verified baselines, and why each remaining mutant is accepted.
`./localPipeline.sh` runs every gate. CI runs the same script on every push and pull request.

## Coverage

coverage.py measures `traffic_light.py` and `agent_status.py`, the shipped production code.
Tests and the release tools in `tools/` are not shipped, so they are outside the measured scope.
`tools/check_coverage.py` fails the pipeline below 100% of executable lines or 100% of branches.
It compares the raw counts, so rounding cannot hide a missed line.

| Metric | Baseline on 2026-12-09 |
| --- | --- |
| Executable lines | 378/378 (100%) |
| Branches | 122/122 (100%) |

## Mutation testing

Two checks run after the tests.

1. `tools/mutation_check.py` applies hand-written mutants to the key behaviors. Every one must be detected.
2. `tools/mutation_score.py` runs [mutmut](https://github.com/boxed/mutmut) 3.10.0 over both production modules with the tests in `tests/test_traffic_light.py` and `tests/test_agent_status.py`.
   It fails below the minimum score in `MINIMUM_SCORE`. That minimum is the verified baseline, and the project floor is 80%.

The score is killed mutants divided by all mutants.
Survived, timed-out, untested, suspicious and skipped mutants all count against it. No mutant is excluded.

| Date | Killed | Total | Score | Minimum |
| --- | --- | --- | --- | --- |
| 2026-12-09, before new tests | 780 | 1032 | 75.58% | none |
| 2026-12-09 | 1013 | 1030 | 98.35% | 98.34% |
| 2026-12-09, UTF-8 and empty-error tests | 1018 | 1030 | 98.83% | 98.83% |

The release tests in `tests/test_build_release.py` read Git and the work tree.
mutmut runs the tests in a copy without them, so those tests are not part of the mutation run.

To see a mutant, run `.venv/bin/mutmut show <name>` after the pipeline.

### Accepted mutants

Each mutant below survives because no input can tell it apart from the original. The table states why.

| Mutants | Change | Why it is equivalent |
| --- | --- | --- |
| `traffic_light.x_find_device__mutmut_19`, `agent_status.x_claude_quota__mutmut_8` | Read `uevent` or the abtop cache with `"UTF-8"` instead of `"utf-8"` | Both names select the same codec. The tests check the codec, not the spelling. |
| `agent_status.xǁCodexSourceǁ__init____mutmut_5` | Start `quota_expires` at 1 instead of 0 | Before the first quota read, `quota` is empty, and an empty quota never blocks. |
| `agent_status.xǁCodexSourceǁ__init____mutmut_6` | Start `quota` as `None` instead of `{}` | `quota` is only read while `now < quota_expires`, and that holds only after a successful read replaced it. |
| `agent_status.xǁCodexSourceǁstatus__mutmut_92` to `_95` | Change the text of "Invalid Codex thread list" | The same function catches the error and reports `unavailable`. The text is never shown. |
| `agent_status.xǁCodexSourceǁstatus__mutmut_120` | Use `""` instead of `None` for a goal that could not be read | Both are not a `dict`, so the goal becomes `{}` either way. |
| `agent_status.x_main__mutmut_64`, `_84` | Start `previous` or `last_shown` as `""` instead of `None` | A status line and a shown color are never empty, so the first comparison differs either way. |
| `agent_status.x_main__mutmut_66` | Start `attempted_output` as `None` instead of `False` | Both are false in the only place that reads it. |

When a change adds a surviving mutant, kill it with a test or add it here with the reason.
When the score rises, raise `MINIMUM_SCORE` in the same commit.

## Published metrics

After each green push to `master`, the CI `publish` job commits the measured values to the [`quality-metrics` branch](https://github.com/marcelpetrick/AgenticTrafficLight/tree/quality-metrics).
Its README.md lists the counts, the commit, and every mutant that was not killed.
The README badges read the Shields.io endpoint files in `badges/` on that branch, so they show the last measured values, not targets.
CI never commits to `master` to update them. GitHub caches raw files for up to 5 minutes, so a badge can lag a push by that long.

`tools/check_coverage.py` writes `reports/coverage.json`, `tools/mutation_score.py` writes `reports/mutation.json`, and `tools/quality_site.py` builds `reports/site` from both.
To check the report locally, run the pipeline and open `reports/site/README.md`.
Until v0.7.2, GitHub Pages served these files. Its deploy action printed a warning, so v0.7.3 moved them to the branch. See [MD-01](maintenance-deferrals.md).
