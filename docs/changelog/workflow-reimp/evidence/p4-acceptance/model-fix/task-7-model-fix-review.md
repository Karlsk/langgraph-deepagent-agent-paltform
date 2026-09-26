# P4 scheme B: independent scoped review

Reviewed source/test/CONTRACT commit `2dc51bc3345c469b0ec860dd919fccd927badfa0` against `ed1fb4c` (production baseline `cf6032d`). Review was read-only; the controller owns the concurrent uncommitted P4 closure edits.

## Verdict

**PASS for the approved scheme B source and scoped contract body.** No Critical or Important code/contract findings. One documentation closure item remains before the whole P4 acceptance can be marked final.

### M1 — version and approval record still need closure (documentation)

The newly approved dependency rule and `RunResult` ownership appear in CONTRACT §3/§4.11/§4.12, but the current top status remains `v2.5.0 P4 开工修订` and says this conflict awaits a ruling (`CONTRACT-v2.md:3-4`), while §13 still describes P4 as not coded/accepted (`:1518-1522`). The user's approval of scheme B came **after** the original v2.5.0 freeze, so the controller should label this as a new, explicitly approved revision (a patch version such as v2.5.1 is reasonable), add a dated change entry identifying the shared-model dependency exception and original public export, and update linked spec/acceptance status after the final evidence is archived. This is not a defect in the five-file source commit; do not silently imply that v2.5.0's original eight rulings already authorized it.

## Evidence and scope

- `models.py:109-127` contains the sole `RunResult` definition. Comparing it with the previous `registry.py` body shows the same frozen dataclass fields, ordering, defaults, annotations, frozen decorator, and `duration_ms` calculation. `ExecutionLog` remains in that same pure module; it imports only stdlib and Pydantic and no `app.workflow` module.
- `registry.py:47-52` imports the class without a wrapper or duplicate definition. Thus `registry.RunResult is models.RunResult`; the old import path remains usable by the host recorder and tests.
- `ports.py:18,55` imports only the shared model and retains the exact `RunRecorder.finish_run(self, run_id: str, result: RunResult) -> None` signature. No static or runtime import from `registry` remains. An independent fresh-process check imported `ports` without loading `registry` and resolved `get_type_hints(RunRecorder.finish_run)['result']` to `models.RunResult`.
- `CONTRACT-v2.md:169-173,785-803,852-868` now states the precise dependency allowance and same-object export. It does not broaden the port to arbitrary behavior-module imports or weaken the frozen signature.
- New tests check runtime type hints, class identity, and AST imports including code under `TYPE_CHECKING`. Pre-fix RED evidence records the original `NameError` and missing shared class (2 expected failures); focused GREEN has 6 passing tests. Final worker evidence: 2,850 unit passed; 320 workflow PostgreSQL integration passed; Ruff passed; Pyright 0 errors. I did not repeat broad suites because there is no changed source after those runs and no remaining code risk requiring a rerun.

Scope limit: class relocation changes `RunResult.__module__` from `app.workflow.registry` to `app.workflow.models`. The user approved the shared-model design and said the system is not live with no historical data; no existing contract freezes the class's `__module__` or pickle compatibility. Public import-path and class-identity compatibility are preserved.
