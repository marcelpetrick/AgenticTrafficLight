# Maintenance deferrals

This register lists warnings and dependency updates that a maintenance cycle could not fix.
Recheck every entry in each maintenance cycle. Close an entry only after the fix is verified.

| ID | Item | Evidence | Tried | Blocker | Impact | Decision | Status | Next review |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MD-01 | Node DEP0040 `punycode` deprecation warning in the `pages` job | Printed by `actions/deploy-pages` v5.0.1 in [CI run 50765372150](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/50765372150). | Rechecked the latest stable action on 2026-12-21. v5.0.1 is unchanged. | v5.0.1 is still the latest stable release. The fix is open and has merge conflicts. Direct API deployment would require this project to maintain authentication and deployment polling. | The badge site still deploys. | On 2026-12-12 the owner approved shipping v0.6.4 with this warning. On 2026-12-21 the owner asked for a release with all work done. The warning has no project-side fix, so v0.7.0 ships with it. | Carried into v0.7.0 (USB-03) | Next maintenance cycle, or a new `actions/deploy-pages` release |
| MD-02 | Python 3.14.11 to 3.15.3 | See [dependency updates](requirements.md#dependency-updates). | On 2026-12-11, `pip download --only-binary=:all: --python-version 3.15.3 pyjson5==2.0.1` found no matching distribution. | `pyjson5` 2.0.1 has no CPython 3.15 wheel. Installing from source would add a compiler and build dependencies to the pinned pipeline. | Python 3.14.11 is the latest patch of the supported 3.14 series. | On 2026-12-12 the owner approved retaining Python 3.14.11 for v0.6.4. | Closed on 2026-12-21: `pyjson5` 2.1.0 ships CPython 3.15 wheels. The pipeline passed on Python 3.15.3 (USB-03). | None |
