# Plan

This plan tracks the move of the Cleware USB traffic light out of the
`codingWithGPT` monorepo into this standalone repository.
Each step names its requirement from [the work record](requirements.md).
A step is done when its check passes in `./localPipeline.sh` or on GitHub.

## Steps

| Step | Requirement | Action | Done when | Status |
| --- | --- | --- | --- | --- |
| 1 | USB-06 | Import the project history from `codingWithGPT` with authors, dates and messages kept. | `git log` shows all 45 project commits and tags `v0.2.4` to `v0.4.1`. | Done |
| 2 | USB-03 | Release from plain `vX.Y.Z` tags. | The changelog test passes with plain tags. | Done |
| 3 | USB-03 | Add `localPipeline.sh`. CI runs it on every push and pull request. | The script passes locally and the `ci` workflow passes on GitHub. | Done |
| 4 | USB-06 | Update the README, docs and badges for the standalone repository. | No doc points to the monorepo path or the old tag prefix. | Done |
| 5 | USB-06 | Replace the monorepo folder with a link to this repository. | The old folder holds only a README with the link. | Done |
| 6 | USB-03 | Update all pinned dependencies to the latest stable releases. | The full pipeline passes with the new pins. | Done: all pins current. Python 3.15 deferred, see [dependency updates](requirements.md#dependency-updates). |
| 7 | USB-03 | Review the branch and fix every finding. | The review lists no open finding. | Done: findings 1 to 4 fixed. |
| 8 | USB-03 | Reach 100 % line and branch coverage and kill every mutant. | The coverage gate and mutation check pass at 100 %. | Done: 339/339 lines, 116/116 branches, 21/21 mutants killed. |
| 9 | USB-03 | Release the standalone version from a tag. | The GitHub release has the archive, checksums, SBOM and changelog. | Done: [v0.5.0](https://github.com/marcelpetrick/AgenticTrafficLight/releases/tag/v0.5.0). |
| 10 | USB-02, USB-05 | Fix the full-project review findings and the profiling bottlenecks. | The review findings are fixed and the pipeline passes. | Done |
| 11 | USB-05 | Keep the yellow blink at 1 Hz across a scan. | The on phase after a scan lasts 0.5 s, not 0.5 s plus the scan time. | Done: the next scan runs during the blink, and the blink waits for it. A 2 s scan gave 0.50 s phases. |
| 12 | USB-03 | Release the review fixes as v0.6.0. | The release passes and its monitor prints 0.6.0. | Done: [v0.6.0](https://github.com/marcelpetrick/AgenticTrafficLight/releases/tag/v0.6.0). |
| 13 | USB-03 | Run the 2026-12-09 maintenance cycle and release it as v0.6.1. | Python 3.14.11, a mutmut gate at 98.83% or more, measured badges from GitHub Pages, and a green release. | Done: see [quality gates](quality.md) and [v0.6.1](https://github.com/marcelpetrick/AgenticTrafficLight/releases/tag/v0.6.1). |
| 14 | USB-03, USB-07 | Verify the mutation baseline, deploy the latest verified archive locally, and prepare v0.6.2. | Pass the clean-checkout pipeline and the tag build. Verify the public release assets and confirm one local monitor can write to the light. | v0.6.1 deployed and verified locally. [v0.6.2](https://github.com/marcelpetrick/AgenticTrafficLight/releases/tag/v0.6.2) published with all four verified assets. |
| 15 | USB-03 | Update the tool pins and release v0.6.4 from `master`. | Pass the clean-clone maintenance checks, keep 100% line and branch coverage, and verify the tag workflow and four public assets. | See [the maintenance record](requirements.md#maintenance-on-2026-12-11) and [GitHub releases](https://github.com/marcelpetrick/AgenticTrafficLight/releases). |
| 16 | USB-03 | Update all pins, move to Python 3.15.3 and release v0.7.0. | Pass the clean-clone pipeline on Python 3.15.3 and the tag workflow, and verify the four public assets. | See [the maintenance record](requirements.md#maintenance-on-2026-12-21) and [GitHub releases](https://github.com/marcelpetrick/AgenticTrafficLight/releases). |
| 17 | USB-03 | Run the full repository maintenance cycle and release v0.7.1. | Dependencies current, all Markdown links and Mermaid views verified, Dependabot clean, gates green, and the tag workflow verified. | See [the maintenance record](requirements.md#maintenance-cycle-on-2026-12-21) and [GitHub releases](https://github.com/marcelpetrick/AgenticTrafficLight/releases). |
| 18 | USB-08 | Add the project history chart and release v0.7.2. | `tools/history_chart.py --check` passes locally and in CI, and the tag workflow publishes four assets. | See [Project history](../README.md#project-history) and [GitHub releases](https://github.com/marcelpetrick/AgenticTrafficLight/releases). |
| 19 | USB-03 | Publish the badge metrics without GitHub Pages and release v0.7.3. | No CI job uses `actions/deploy-pages`, the `publish` job updates the `quality-metrics` branch, and the three metric badges load from it. | See [published metrics](quality.md#published-metrics) and [MD-01](maintenance-deferrals.md). |

## Decisions

- The GitHub repository uses SHA-256 object IDs (GitHub public preview, 2026-12-03).
  The import therefore changed every commit ID. Commit IDs quoted in older review
  records refer to the `codingWithGPT` history.
- Old tags lost the `usb-traffic-light-` prefix. Their releases stay in
  `codingWithGPT`. New releases start at `v0.5.0`.
- The owner approved using the existing default branch, `master`, for the
  v0.6.2 maintenance cycle. CI already publishes the quality evidence from that branch.
