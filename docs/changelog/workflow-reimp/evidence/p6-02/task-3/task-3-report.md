# P6-02 Task 3 — bounded memory recorder and projection

Status: **DONE_WITH_CONCERNS (implementation candidate; independent reviews pending)**.
BASE: `f0ab3da02b71b2ded34cb36e34494c167e5096ec`, branch `workflow-reimp`, existing checkout. Only TC-P6-02-03 was implemented. Task 4 root outcome/result combination, executor, API, UI, real PostgreSQL proof and product acceptance remain outstanding. No public engine contract or DTO changed.

## Product and test files

- `app/services/workflow/memory_run_recorder.py`: request-local thread-safe structural RunRecorder; actual `(run_id,node_key,execution_id)` pairing from `_NODE_META`/`_LOOP_ACTIVATION`, accepted records only, incremental compact UTF-8 accounting, bounded issue aggregation, incomplete reasons, detached snapshots.
- `app/services/workflow/debug_projection.py`: executor-independent bounded traversal of exact JSON builtins; finite numbers, cycle/depth guards, safe dynamic-key locators, formal text/key redaction, explicit omission and byte-accounted issues.
- `app/services/workflow/_audit_redaction.py`: approved verbatim extraction of `_REDACTED`, `_SECRET_KEY_RE`, `_SECRET_TEXT_RE`, `_mask_text`.
- `app/services/workflow/db_run_recorder.py`: only import/re-export extraction; `_sanitize`, snapshot sanitizer and every recorder method unchanged in AST. No change to formal 500/10,000 truncation semantics, SQL lifecycle or SSE behavior.
- `tests/unit/workflow/test_memory_run_recorder.py`, `test_debug_projection.py`: 48 tests including threads, real registry serial/Send loops and child linkage, 1000/1001 cap, UTF-8 ±1, unsafe values, actual statuses, collector failure, detached copies, and tiny budgets.

Ancillary owned files: this report, the Task 3 evidence subtree, additive Task 3 entries in `../commands.md`; workspace report copy and progress append are local SDD records. Controller/review files were not edited. No schema, registry, node, resolver, definition, migration, network capability, or prior test fixture was changed.

## Interfaces and Task 4 prerequisites

```python
MemoryRunRecorder(*, limits: DebugLimits)
start_run(self, ctx: RunContext) -> None
finish_run(self, run_id: str, result: RunResult) -> None
start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None
finish_node(self, run_id: str, node_key: str, outputs: dict | None,
            error: str | None, meta: NodeMeta) -> None
snapshot(self) -> DebugProcessSnapshot
_project_debug_payload(value: Any, *, max_text: int, max_bytes: int)
    -> tuple[JsonValue | None, list[DebugProjectionIssue], bool]
```

Snapshot has only shared DTOs. It does not expose new result/executor types. Task 4 must supply one recorder to root and all actual children, provide actual engine metadata, wait for workers to finish, and retain authoritative root identity/terminal status/error separately with a bounded summary. An omitted or unfinished process row cannot be the source of truth for root status. Task 4 must combine success outputs versus failed diagnostic outputs under its independent shared result budget and propagate the projection helper's omission flag even if the marker cannot fit. No outcome class or `_project_debug_result` was invented here. Failed node partial outputs remain diagnostic in the process row whose status is failed; no success final result is fabricated.

No-finish records retain `running`; snapshots report `recorder_error` for unfinished starts, without changing stored statuses. Projection exceptions retain the previous accepted row and mark incomplete. Malformed token projections omit tokens and mark incomplete while retaining real node completion. Other unusual malformed engine metadata can omit an update, leaving its prior running row and an explicit incomplete flag.

## Capacity and conservative display boundaries

Normal process accounting includes both compact arrays for runs/nodes and the compact issue array, all brackets/commas, identifiers, meta, tokens, errors and every update. Stored pairing keys/times exist only for accepted records, scale with bounded rows, and never include rejected IDs. Capacity closes admission; existing accepted activations can still finish. Payloads may be omitted to fit actual status/identity. If even an updated mandatory identity cannot fit, the prior running record remains; Task 4's independent authoritative outcome is required. Full definition snapshots, raw inputs at run level, execution logs and output copies are never retained in run records.

**Fixed protocol floor:** the three mandatory empty arrays encode to 6 bytes. For positive process budgets 1–5, no record, issue or pairing entry is retained, but the unavoidable empty-array framing remains 6 bytes; neither the whole snapshot nor HTTP response is claimed to fit 1–5 bytes. At budgets >=6, actual array framing plus all retained contents are <= budget. Fixed `process_incomplete` and the at-most-three distinct reason enums are response-envelope metadata, not an optional payload escape hatch. Payload projection counts the JSON value plus issue-array encoding; when even null/marker framing cannot fit, it returns `(None, [], True)` and stores no payload/marker.

Private conservative guards affect display only, never original execution values or DSL acceptance: maximum traversal path depth 64; raw text scan at most `max(max_bytes, 4*max_text+256)` code points before formal `_mask_text`/`redact`; mapping keys longer than `min(scan_limit,max_text)` are omitted rather than truncated into collisions. Only exact dict/list/string/finite primitive builtins are traversed (tuples, arbitrary objects and subclasses are explicitly omitted); no arbitrary `repr`, `str` or `getattr` is called. Identifiers are retained verbatim only when nonempty, <=500 code points, valid UTF-8, and unchanged by text masking; otherwise no guessed identity is made. Engine integer metadata is restricted to signed-magnitude bit length <=63 for bounded display. Large ints are checked against the available encoding budget before conversion. These guards can conservatively omit JSON that would ultimately fit after redaction. They are not new public configuration or output-contract limits. Generic `<value>` path segments avoid leaking arbitrary dictionary key contents.

## Real RED → GREEN and retained failures

- `red-missing`: exit 2, modules absent during collection; scaffold prerequisite failure, not a behavioral test result.
- `red-behavior`: exit 2, pytest's parameter-ID inspection touched a hostile object's `__getattribute__`; a test-harness error. Factories now construct hostile objects inside the test.
- `red-behavior-2`: **35 failed** against interface-only NotImplementedError stubs, all due to missing product behavior.
- `green-1`: **35 passed** after minimal implementation.
- `red-incomplete-tokens`: **3 failed / 42 passed**, proving unfinished-only snapshots were not flagged and two malformed/redacted token maps prevented truthful completion.
- `green-incomplete-tokens`: **45 passed** after those changes; real registry characterization then reached **48 passed** without further behavior changes.
- `lint-initial`: exit 2, 27 missing test/constructor docstrings and fake-canary lint findings; fixed without suppressing real warnings.
- `typecheck-initial`: exit 2, six narrowing/Literal typing errors; `typecheck-final`: exit 2, one remaining private Literal attribute inference error. Final explicit attribute annotation passes; old logs were not replaced.
- `unit-final`: **3439 passed / 418 deselected**, but a subsequent Literal annotation changed the source SHA; final required suites were rerun on the final source below. The earlier successful gate is historical, not substituted for final same-source evidence.

Every invocation was through `P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh`; no actual network/LLM/PostgreSQL connection or fixture cleanup was used. The runner persists full source bytes BEFORE invocation, exact argv/environment wrapper, baseline, UTC times, exit and unabridged stdout/stderr. `p6-02-env.sh.txt`, `network-guard.py.txt`, and `runner.py.txt` are durable; each command records wrapper/guard hashes. App/tests source snapshots deliberately exclude the massive docs archive. Negative DNS/socket smoke passed; wrapper verifies guarded PG drivers and the real cached tokenizer before imports.

## Final same-source verification

| Check | Actual result and evidence |
| --- | --- |
| 48 new tests + old DB recorder/SSE regression | `focused-coverage-final.log`: 72 passed, exit 0, 2.38 seconds |
| Full required unit | `unit-final-2.log`: 3439 passed, 418 deselected, exit 0, 124.86 seconds |
| Lint | `lint-final-2.log`: exit 0 |
| Types | `typecheck-final-2.log`: exit 0, 0 errors/warnings/informations |
| Compile | `compile-final-2.log`: `python -m compileall -q app`, exit 0 |
| Cold import / frozen contract | `cold-import-audit-final.log`: exit 0; no host config/DB/model/tool/executor/API import, 45 engine files byte-identical to BASE, original DB AST unchanged, four method names/kinds/defaults/type hints equal frozen Protocol |
| Collection scale and accounting | `budget-scale.log`: exit 0; repeated start/finish at 1–3998 byte sample limits never exceed max(limit, 6); internal incremental count equals independently encoded UTF-8 cost; 1000 versus 10000 attempts both retain 1000 rows and 1000 size-map entries, no pending identities |
| Source / added coverage audit | `coverage-audit.log` and `.json`: exit 0; all six product/test files have identical SHA to every final gate's BEFORE snapshot |

72-test focus and both full unit runs contain no captured warning summary in their actual logs. This does **not** close the prior Task 2 Minor: its legacy `test_llm_store.py` SQLite engine fixture still has recorded unclosed-connection ResourceWarnings, independently attributed by the prior warning-origin probe. That fixture, historical logs and warning policy are unchanged; no warning was suppressed. Whole-backend and frontend coverage are not measured by this focused host-module run. No frontend code changed. No PG acceptance or production LLM/platform/SLO claims are made.

## Coverage and source provenance

The original DB recorder's focused coverage is honestly **133/247 statements (53.85%)**, not a new-code failure or whole-backend measurement. Combined four-module focus is **373/499 statements (74.75%)**. New three modules are **240/252 statements (95.24%)**. The exact executable-added-line audit includes the DB import extraction and all new module statements:

**242/254 added executable lines = 95.28%**, above 80%; no uncovered lines excluded from the denominator.

| File | Statements covered/total | SHA-256 | Missing statement lines |
| --- | --- | --- | --- |
| `app/services/workflow/_audit_redaction.py` | 7/7 | `3d7da29286c58231f89646bd1a6e6b27b2bf8522046971db1356eb9cf4371a0c` | none |
| `app/services/workflow/db_run_recorder.py` | 133/247 | `cc056b21a31f12dbb9295c9ea3029ed78a9e29d21575af16cd29f1c0e25ebc63` | 42, 43, 44, 45, 47, 48, 49, 50, 51, 52, 53, 54, 56, 58, 59, 60, 61, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 76, 77, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 146, 147, 149, 154, 155, 156, 159, 160, 161, 162, 163, 164, 165, 166, 167, 168, 169, 186, 187, 188, 189, 190, 192, 194, 196, 198, 248, 249, 250, 266, 267, 268, 286, 287, 288, 290, 293, 294, 314, 315, 316, 317, 327 |
| `app/services/workflow/debug_projection.py` | 75/78 | `31dd41ff2ae584155cb810d547b995bb547e6fef54bf53885af069305118f721` | 72, 91, 94 |
| `app/services/workflow/memory_run_recorder.py` | 158/167 | `ce54a193b221bf41acdce9e1f687022ca70c7bd5fc70a0fa29f5caf40bc3a69d` | 42, 97, 106, 107, 145, 148, 149, 171, 177 |

Raw JSON: `coverage-final.json`, SHA `9bd001d328b1e2671f1f9826b849e20ce7370b0967b3ab14898714f4ef08b0e2`. Raw coverage database: `coverage-final.sqlite`, SHA `e8a4903b73d62d5030fdf2b120bccae323ab981da7b2ea16cfdaf0f7f4fc7436`. Initial focus JSON/raw database are also preserved separately, rather than overwritten. `coverage-audit.json` contains exact added line lists and uncovered added lines; each command JSON maps source SHA to complete `source-snapshots/<sha>.py.txt`.


Uncovered new branches chiefly cover oversized integer/key/collision rejection, issue aggregation variants, invalid integer/duration metadata, duplicate/unknown run transitions. Their omissions remain disclosed; coverage is statement/executable-line coverage, not branch/function coverage. The budget-scale probe additionally verifies hundreds of independent budget samples without modifying final app/test sources. Its 1000 and 10000 attempt timings (0.066s/0.120s) are local fake-port observations only; row encoding sizes differ slightly with measured durations.

## Rulings, costs and remaining concerns

1. Controller approved the minimal host helper extraction, keeping old DB exports and exact rule bodies. Cost if wrong: revert helper/DB imports plus adjust the two new consumers; no data migration.
2. Controller approved conservative private display guards and required disclosure. Cost if wrong: localized traversal/representation changes and affected visible payloads, no execution/DSL relaxation.
3. Tiny positive budgets retain no optional data; the six empty-array bytes are unavoidable protocol framing. Controller explicitly required that floor to be disclosed, not claimed as a <=1–5 byte whole-response guarantee. No minimum configuration was raised and no DTO changed.

No known failing required gate remains. Independent Task 3 contract and quality reviews are **NOT performed/NOT closed** by this implementation agent. Request-level authoritative root fallback and combined result budget still belong to Task 4, while API/worker/real DB product verification remain Tasks 5/7. The process snapshot intentionally makes no completeness or terminal guarantee beyond observed accepted transitions. This candidate is ready for controller review, not a completed P6-02 product.

Staged review: only six product/test files plus this task's evidence and commands index are staged; blobs match verified sources (`staged-review.json`). `git diff --cached --check` reports exit 2 solely for exact raw pytest/Rich output whitespace and two historical BEFORE source blobs; preserving bytes is required for evidence provenance. Product/tests/current report/commands-only check passes (exit 0); no output or old source was stripped. See `staged-whitespace-check.log/.json`.

Same-source scope clarification: the certificate asserts final equality for the six changed app/test files, and independently verifies the 45 frozen engine files against BASE. It does not claim every one of the roughly 340 entries in every command manifest equals its present working copy: the evidence-only `coverage-audit.py.txt` was later adjusted to read `coverage-final.json`/`coverage-final.sqlite`. Its earlier full BEFORE source remains intact. No app/test/frozen dependency changed because of that evidence-path correction.
