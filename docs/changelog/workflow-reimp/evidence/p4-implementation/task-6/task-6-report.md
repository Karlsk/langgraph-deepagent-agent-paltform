# Task 6 — P4 cross-path acceptance

Source base: `437e2e6` (reviewed Task 4 connection fix `0ad32cf` included). Task 6 commit: `1cc0c97` (`test(workflow): verify P4 composition and persistence boundaries`). Scope: TC-P4-01..06. This worker changed tests only. The controller owns the independent Task 6 and whole-P4 reviews and the final changelog/ledger.

## Result and coverage

- **PASS:** Eight new guarded PostgreSQL cases join the P4 paths: a `pool_size=1`, `max_overflow=0`, `pool_timeout=0.25` host invocation with the real `DbRunRecorder`; child v1 pin replay after v2 save; exact v1 snapshot body in child audit; non-null session and trace linkage; caller-node `sub_run_id`; all four Fix-01 parent/child serial/parallel loop combinations with explicit `iteration_item` mapping and isolated child inputs/cursors; child missing-output failure and corresponding failed run tree; injected child audit write failure preserving business success; and two child versions in one parent run. The tests use the existing guarded `pg_engine` fixture and tmp-path mirror.
- **PASS:** Three machine signature tests compare exact public `inspect.signature` strings (parameter names/order/kinds/defaults/return annotations) for the four rules functions, store/session services, registry, `RunRecorder`, and `NodeDeps`. They verify the three-positional `WorkflowRunner` alias, the public subworkflow config export, and exact model/dataclass field order, types, requiredness and defaults for the P4 config/context/reference/sync DTOs plus `RunResult`/`RunContext`. JSON inventory: `task6-signatures.json`.
- Existing Task 1–5 tests provide the remaining rule/save/delete/deadline matrices (including strict old-field rejection, historical reference protection, caller transaction preservation and concurrent save/delete). This task did not alter those implementations or weaken their fixtures.

The bounded-pool case was first RED on `68026b6`: business output was `{"value":"old"}` but the root `WorkflowRun` query raised `NoResultFound`; recorder logs reported pool `TimeoutError`. The original Task 4 owner fixed the read connection lifetime in `0ad32cf`, independently reviewed and archived at `437e2e6`. The same case then passed. The initial sandbox loopback denial was environmental; the rerun used the authorized isolated endpoint. Intermediate exploratory RED/GREEN outputs were tool-only, disclosed here; final-source gates below have durable logs.

## Final-source commands and evidence

All commands sourced `environment.sh`; PostgreSQL commands also sourced `database-environment.sh` privately. No credentials were printed or archived. PostgreSQL fixture checks URL identity and live `current_database()/current_user` before table cleanup. Resource metadata identifies the owned container `8811f45d32a9703db921491d1913402028a17d26f9b98ae470b72fd341d659af`, label `workflow-p4-2026-09-26`, at `127.0.0.1:15449/workflow_fix01_test`.

| Command | Exit | Evidence/result |
|---|---:|---|
| `uv run pytest tests/integration/workflow/test_p4_contract_acceptance.py -q --tb=line --show-capture=no` | 0 | `task6-focused-pg.log`: 8 passed |
| `uv run pytest tests/unit/workflow/test_p4_signature_contract.py -q --tb=line` | 0 | `task6-signature-test.log`: 3 passed |
| `uv run pytest -m unit -q --tb=line --show-capture=no` | 0 | `task6-full-unit.log`: 2,838 passed, 375 deselected |
| `uv run pytest -m integration tests/integration/workflow -q --tb=line --show-capture=no` | 0 | `task6-full-workflow-pg.log`: 316 passed; integration source unchanged after this run |
| `make lint` | 0 | `task6-lint.log`: all checks passed |
| `make typecheck` | 0 | `task6-typecheck.log`: 0 errors/warnings/information |
| `git diff --cached --check` (after staging) | 0 | No whitespace errors; staged diff contains only two Task 6 test files |

The environment used no real LLM/HTTP calls in unit tests; the integration tests use Python nodes and the dedicated PostgreSQL service. An audit write fault is intentionally best effort: the injected child node row is unavailable, while the business result and run rows stay truthful. A finite pool timeout proves absence of self-starvation for this one-connection setup; it is not a general performance benchmark. Prior Task 3 M1 SQLite warning baseline remains a disclosed upstream limitation; this report does not attribute every warning individually.

## Source SHA-256 at first Task 6 commit (`1cc0c97`)

| File | SHA-256 |
|---|---|
| `tests/integration/workflow/test_p4_contract_acceptance.py` | `dd4b40655bd28c05b80a696c6e007fad697e1eb48ba573b82bfed43f7c4c56a9` |
| `tests/unit/workflow/test_p4_signature_contract.py` | `2fa9bf804d1db22d43f3f164c7554e362619b0f4c467daad69c6e6d6b11b81c7` |
| `app/services/agents/workflow_bridge.py` | `4fe3a9ca4e1bf466495382d60a0bece36d11c92aafa0d45230550ba4da9c20dc` |
| `app/workflow/registry.py` | `9b9d6e8d8386ec892c463b34eb3edaf2137050568c323d33b0fc0250edaf45cf` |
| `app/workflow/rules.py` | `2f079c74640f004ff83ad37929b9ecd894cdc35fbd81598819141e81ab8225bf` |
| `app/workflow/store.py` | `c4926f0945323f405597064f0a3dc030cf52e1c5dff9d1597fb10229204c92cc` |
| `app/workflow/ports.py` | `4b1b7ae24a1f780d6512a703221fdc46ede1833f12ae92750fe703ba0de1def3` |
| `app/workflow/validation.py` | `3964c14ad43a043fc6482f6ed614ca5af591337db518e0473759878ea8080280` |
| `docs/changelog/workflow-reimp/CONTRACT-v2.md` | `6b58d7ce6d1ecb933e6b9d5636a2e5e107fe30e0578dd317bad6b675ed11beff` |
| `docs/changelog/workflow-reimp/spec-p4-subworkflow-contract.md` | `98fda7e896cb058ff55000854e2f575e171f09b2ad064d13fd4a30b0e389f9aa` |

Evidence scan: the seven `task6-*.log/json` files were checked for the disposable password plus URL-encoded variants; `task6-redaction-manifest.txt` records zero matches and no redaction required. Do not archive `database-environment.sh`.

## Review fix round 1 — `9343eb4` (`test(workflow): close P4 acceptance review gaps`)

The scoped `task-6-review.md` identified three Important test gaps. All three are closed in the two Task 6 test files:

1. A pinned child with an optional `value` output now emits `{"value":"stale-child"}` and then `{}`; the parent has its own earlier stale value. The final parent result and persisted parent, caller-node and child audit outputs are exactly `{}`, while the earlier node rows prove the stale values existed. CONTRACT §4.7 permits the successful empty actual result and requires replacement. A task child with `outputs=[]` cannot be saved under the separate `KIND_OUTPUTS_REQUIRED` gate, so the test retains a valid nonempty declaration and makes its sole field optional. The controller recorded this interpretation for review.
2. The injected audit fault now increments a count asserted as exactly one, and the child `emit` node row is asserted absent. The successful business result and persisted parent/child runs remain asserted.
3. JSON dataclass evidence now includes `default_factory`. `RunContext.input_data` must use `dict`; all other frozen `RunContext` and `RunResult` fields must have no factory. The signature test asserts this exact inventory.

All three focused checks were initially GREEN on existing production behavior; no production code was changed. Existing test fixtures remained valid, and no artificial RED was created.

| Final review-fix command | Exit | Evidence/result |
|---|---:|---|
| `uv run pytest tests/integration/workflow/test_p4_contract_acceptance.py -q --tb=line --show-capture=no` | 0 | `task6-fix1-focused-pg.log`: 9 passed |
| `uv run pytest tests/unit/workflow/test_p4_signature_contract.py -q --tb=line` | 0 | `task6-fix1-signature.log`: 3 passed |
| `uv run pytest -m unit -q --tb=line --show-capture=no` | 0 | `task6-fix1-full-unit.log`: 2,838 passed, 376 deselected |
| `make lint` | 0 | `task6-fix1-lint.log`: all checks passed |
| `make typecheck` | 0 | `task6-fix1-typecheck.log`: 0 errors/warnings/information |
| `uv run pytest -m integration tests/integration/workflow` | not rerun | Prior complete 316-pass run on initial Task 6 source; affected PG file retested in full (9/9). Formal verifier owns final full PG gate. |

Review-fix test SHA-256: `tests/integration/workflow/test_p4_contract_acceptance.py` = `412e92eac541e9070a3cf18ba546e637ccba12dc9b39acad81d33c612151d900`; `tests/unit/workflow/test_p4_signature_contract.py` = `0758b54136964ff66f97dea4b6f40ee9d6399b3685c2858afcb1dcd742eb78dc`. Host bridge remains `4fe3a9ca4e1bf466495382d60a0bece36d11c92aafa0d45230550ba4da9c20dc`; frozen CONTRACT remains `6b58d7ce6d1ecb933e6b9d5636a2e5e107fe30e0578dd317bad6b675ed11beff`. Refreshed `task6-signatures.json` is 10,495 bytes. Secret/URL-encoded variant scan of 14 Task 6 log/JSON evidence files found zero matches; refreshed `task6-redaction-manifest.txt` records this. No broader output-contract or performance claim follows from the optional-empty case.
