# Task 2 fix round 1: canonical v2 layout

Repair base: `4273fff5da8998ea316c048272291f5f33439074`. I1 in both independent reviews requires reading the actual `ui_layout.nodes[key]` records used by `agent-web/src/workflow/v2Graph.ts:156,250–261`.

`red-layout-01` records the canonical-fixture failures before the initial one-line product repair; `green-layout-01` records all export cases afterwards. `red-layout-container-01` then proves invalid node containers previously raised exceptions; `green-layout-container-01` verifies the minimal shape guard. The initial `final-typecheck-01` failed on the raw JSON union, and `final-unit-01` / `final-lint-01` completed on that interim snapshot. Those records are retained; the final snapshot uses `final-unit-02`, `final-lint-02`, `final-typecheck-02` and `coverage-export-final`.

Final checks have their own pre-command source snapshots and unchanged-after-exit fingerprints. The round runner is `/private/tmp/p6-03-task2-fix1-run-command.py`, separately archived in each applicable manifest; the former runner and all earlier evidence bytes remain unchanged. The verifier's only round-local edit switches its required final gate labels from 01 to 02 after the container guard, before any accepted final gate starts; both script versions remain in the pre-command snapshots.

`changed-line-coverage.json` uses this repair base, while `cumulative-changed-line-coverage.json` uses Task 2's original `be15c24cee82a23755a5b3221af7f9bc519586cb` baseline. Both intersect added lines with final executable statements; old-file coverage is not substituted. The verifier source is archived before execution, and its own manifest receives the actual exit only after return.

All product commands source `/private/tmp/p6-03-env.sh` with `P6_ALLOW_PG=0`; no service/DB/LLM/network was enabled. Existing Task 4 configuration-admission obligations, Task 0 guard/provenance boundaries, the React warnings and the M2 proof-branch suggestions remain outside this layout repair. The implementation report's appended repair section records the actual results and any failures without changing old logs or snapshots.
