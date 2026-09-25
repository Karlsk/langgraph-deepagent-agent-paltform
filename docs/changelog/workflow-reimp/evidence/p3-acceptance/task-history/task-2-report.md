# Task 2 — TC-P3-01 DB RunRecorder

## Scope and source

- Base: `91f17de` on the approved P3 branch.
- Commit: `6dc0952 feat(workflow): persist run and node audit rows`.
- Implemented host adapter `app/services/workflow/db_run_recorder.py` and package initializer; added unit and isolated-PostgreSQL integration tests.
- Kept the frozen four void `RunRecorder` methods. No engine lifecycle wiring, API writer replacement, schema change, or Task 3 behavior was implemented.

## TDD evidence

- RED: `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` produced three expected `NotImplementedError` failures from the initially stubbed `start_run`. The first collection attempt showed the missing host package, so a no-op method scaffold was added to obtain assertion-level RED.
- GREEN: the focused unit module reached `4 passed`; the final isolated-PostgreSQL module reached `2 passed`.
- A later free-text regression test exposed an actual leak: `Authorization: Bearer free-text-canary` persisted the second word after masking only `Bearer`. The targeted test failed, the header sanitizer was corrected, and the focused module returned green.
- Unit tests cover same-key row pairing under copied execution contexts, post-start commit failure leaving a running row and clearing its pending handle, distinct sessions per transition, and opaque/malformed nested payload sanitization. PostgreSQL tests cover all run/context columns, root/child input separation, full DSL snapshot with `secrets.*.env`, input/output caps, typed numeric tokens, node meta and status transitions, canary removal across persisted fields, and two concurrent same-key invocations finishing in reverse order with distinct sessions/row IDs.

## Final checks

All commands used `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh`. The PostgreSQL fixture checks URL and live database/user identity before deleting test rows; its only target was `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`.

| Check | Result | Retained output |
| --- | --- | --- |
| `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 4 passed | `task-2-focused-unit.log` |
| `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 2 passed | `task-2-integration.log` |
| `uv run pytest -m unit` | 2,622 passed, 231 deselected | `task-2-unit.log` |
| `make lint` | passed | `task-2-lint.log` |
| `make typecheck` | 0 errors, 0 warnings | `task-2-typecheck.log` |
| `git diff --check` | passed | command output empty |

## Self-review and handoff

- Each operation opens, commits or rolls back, and closes its own `Session`. A failed write raises to its caller and leaves the already committed `running` row intact; this adapter does not invent a success outcome.
- Node row identity is held in a private immutable `ContextVar` tuple. `finish_node` uses the persisted primary key and removes the local handle even when its transaction fails. Concurrent threads and copied contexts passed pairing tests. Task 3 must keep each start/finish pair in the same activation context; loop activations spanning cursor ticks need the planned private run-local handle.
- Runtime payloads use key and free-text masking; dedicated `NodeMeta.tokens` remains numeric. The selected YAML is parsed and re-emitted without runtime truncation, preserving valid `secrets.*.env` references and nonsecret code/fields. Formatting/comments may change on YAML re-emission, but the parsed DSL contents are retained.
- No recorder-side structured log emits payloads. Best-effort caller logging and actual graph worker context propagation are Task 3 integration concerns.

## Fix round 1 — independent review of `6dc0952`

Review findings: [task-2-review.md](task-2-review.md) identified two Important/P1 defects in the Task 2 adapter. Commit `ab553e4 fix(workflow): preserve audit snapshots and mask credential text` fixes both. No public recorder signature or engine lifecycle behavior changed.

1. The snapshot walker now recognizes DSL structure. It preserves reference dictionaries, `${...}` templates, field schema data, and executable code; it masks literal credential values at secret-named fields. A narrow code scan replaces quoted credential literals while keeping Python quotes and annotations intact. A schema-valid `WorkflowDefinition` regression compares the parsed safe DSL before/after persistence and checks that a literal in config/code is removed.
2. Runtime free-text masking now consumes complete Basic/Bearer Authorization values and complete single/double-quoted colon/equals values. It handles prefixed names such as `db_password`, matching the shared secret-key policy. The original helper's one-token equals replacement and prior regex alternation had left trailing credential text.

RED evidence:

- `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` → 5 failed, 5 passed; Basic and quoted multiword canaries remained in persisted run/node payloads (`task-2-fix-red-unit.log`).
- `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` → 1 failed, 2 passed; a valid DSL lost its `inputs.password` ref, Authorization template, and Python `token: str` annotation (`task-2-fix-red-integration.log`).
- A follow-up prefixed-key regression was RED at 1 failed, 10 passed (`task-2-fix-prefixed-red.log`), then passed after removing the overly narrow key boundary.

Final GREEN evidence, all with `test-env.sh` and the same verified isolated PostgreSQL profile:

| Command | Result | Retained output |
| --- | --- | --- |
| `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 11 passed | `task-2-fix-green-unit.log` |
| `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 3 passed | `task-2-fix-integration.log` |
| `uv run pytest -m unit` | 2,629 passed, 232 deselected | `task-2-fix-unit.log` |
| `make lint` | passed | `task-2-fix-lint.log` |
| `make typecheck` | 0 errors, 0 warnings | `task-2-fix-typecheck.log` |
| `git diff --cached --check` | passed before commit | command output empty |

Self-review: The two reviewed failure modes are covered at persistence boundaries, including runtime inputs, outputs, errors, node meta, and legacy logs. Snapshot YAML may be re-emitted with different formatting, but its parsed nonsecret DSL content is retained. Task 3 still owns actual worker context propagation and best-effort caller logging; Task 7 owns cross-tick loop activation handles. The fix did not change those boundaries.

## Fix round 2 — snapshot review of `ab553e4`

Review: [task-2-fix1-review.md](task-2-fix1-review.md) closed the runtime text issue and reproduced two remaining snapshot defects. Commit `05ad340 fix(workflow): preserve syntax in audit snapshots` addresses both.

- A secret-named DSL value now walks literal containers: `nodes[].inputs.password: {literal: nested-canary}` retains its mapping shape while masking the literal leaf. Exact `{ref: [...]}` objects and templates stay intact.
- Code masking now parses Python and replaces only string literal source spans used as values in secret-named assignments, annotated assignments, dictionary entries, call keywords, and function defaults. It leaves `def main(password: "str")` and other annotations untouched. Replacement retains quote form and parseable Python structure. This is a narrow detector for the named cases, not arbitrary Python secret analysis.
- Self-review added a null-default schema case. A valid `FieldDef(key="password", default=None)` now remains `None`; the earlier walker changed it to a redaction marker.

RED evidence:

- `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` → 2 failed, 2 passed: valid quoted annotation changed and nested literal canary survived (`task-2-fix2-red-integration.log`).
- After the main fix, adding a null-default schema assertion yielded 1 failed, 3 passed (`task-2-fix2-null-red.log`). The failure showed `default: null` rewritten to `***REDACTED***`.

Final GREEN evidence, using `test-env.sh` and the guarded isolated PostgreSQL endpoint:

| Command | Result | Retained output |
| --- | --- | --- |
| `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 11 passed | `task-2-fix2-focused-unit.log` |
| `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 4 passed | `task-2-fix2-green-integration.log` |
| `uv run pytest -m unit` | 2,629 passed, 233 deselected | `task-2-fix2-unit.log` |
| `make lint` | passed | `task-2-fix2-lint.log` |
| `make typecheck` | 0 errors, 0 warnings | `task-2-fix2-typecheck.log` |
| `git diff --cached --check` | passed before commit | command output empty |

Known limit: if code text is not parseable Python, the code masker returns it unchanged rather than guessing with a regex that could corrupt the selected DSL. It also does not attempt arbitrary data-flow/static secret discovery; the covered literal forms are explicit syntax positions. Runtime payload redaction is unchanged from the previous green round. No Task 3 or Task 7 integration behavior was added.

## Fix round 3 — static expression review of `05ad340`

Review: [task-2-fix2-review.md](task-2-fix2-review.md) confirmed the earlier nested-literal and annotation cases, then found that valid Python `password = "expression-canary" + "tail"` persisted both operands because the AST selector accepted only an entire `ast.Constant`. Commit `c94d836 fix(workflow): mask composed audit code literals` closes this reachable case without changing public interfaces.

The code sanitizer now selects literal spans only when the complete value at an already-recognized secret target is a static string expression: a string constant, nested string addition, string repetition by an integer literal, or a constant f-string. The same bounded selector applies to secret-named assignment, dictionary value, call keyword, and default argument positions. Mixed dynamic expressions are left intact; the regression asserts `password = "public-prefix" + secrets["password"]`, the subscript field name, and a quoted type annotation remain unchanged. It does not attempt general Python data-flow analysis.

RED evidence:

- `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` → 1 failed, 4 passed, with `expression-canary` still in the stored code (`task-2-fix3-red-integration.log`).
- An adjacent constant f-string case was separately RED after the addition/repetition fix (`task-2-fix3-fstring-red.log`), then green after the bounded static-f-string branch.

Final GREEN evidence, using `test-env.sh` and the guarded isolated PostgreSQL endpoint:

| Command | Result | Retained output |
| --- | --- | --- |
| `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 11 passed | `task-2-fix3-focused-unit.log` |
| `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 5 passed | `task-2-fix3-green-integration.log` |
| `uv run pytest -m unit` | 2,629 passed, 234 deselected | `task-2-fix3-unit.log` |
| `make lint` | passed | `task-2-fix3-lint.log` |
| `make typecheck` | 0 errors, 0 warnings | `task-2-fix3-typecheck.log` |
| `uv run ruff format --check app/services/workflow/db_run_recorder.py tests/integration/workflow/test_run_recorder.py` | 2 files already formatted | command output in task turn |
| `git diff --cached --check` | passed before commit | command output empty |

Known limits remain as recorded above: syntax-invalid Python source is returned unchanged (a direct-adapter defense-in-depth gap; normal Python-node compilation rejects it before the recorder), and dynamic or other nonliteral Python expressions are not statically evaluated. These limits belong in final review, not a claim of arbitrary secret detection.
