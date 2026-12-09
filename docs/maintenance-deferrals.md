# Maintenance deferrals

This register lists warnings and dependency updates that a maintenance cycle could not fix.
Recheck every entry in each maintenance cycle. Close an entry only after the fix is verified.

| ID | Item | Evidence | Tried | Blocker | Impact | Decision | Status | Next review |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MD-01 | Node DEP0040 `punycode` deprecation warning in the `pages` job | Printed by `actions/deploy-pages` v5.0.1 in [CI run 48289892710](https://github.com/marcelpetrick/AgenticTrafficLight/actions/runs/48289892710). | Checked the latest stable release and the [upstream fix](https://github.com/actions/deploy-pages/pull/433). | v5.0.1 is still the latest stable release. The fix is open and has merge conflicts. | The badge site still deploys. | Owner approved proceeding with this warning for v0.6.1 and v0.6.2 on 2026-12-09. | Approved through v0.6.2 | Next maintenance cycle, or a new `actions/deploy-pages` release |
| MD-02 | Python 3.14.11 to 3.15.3 | See [dependency updates](requirements.md#dependency-updates). | Checked on 2026-12-09. | `pyjson5` 2.0.1 has no CPython 3.15 wheel. | None. Python 3.14 is supported until 2030. | Defer. | Deferred | Next maintenance cycle |
