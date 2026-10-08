# Task 3 fix round 1 — independent scoped SPEC re-review

## Verdict

**Approved for this scoped repair. I1 ADDRESSED. Open Critical 0 / Important 0 / Minor 0; new breakage found 0.**

Scope: `1c7e7be22ac4b998886e74d00e282d094b4708c3` → `42be9b67859ef2c4f9134090a477e65310e0763d`, the one distinct I1 shared by the original SPEC and QUALITY reports, and new breakage attributable to this fix. This is the original independent SPEC reviewer's re-review, not a replacement for the separately assigned QUALITY seat or final product acceptance.

## Per-finding disposition

### SPEC I1 — ADDRESSED

**Original defect:** optional completion metadata displaced a representable true terminal state; a node could retain `running` after its observed finish while losing its pairing entry. Required by target spec §5.2, `spec-p6-02-single-node-debug.md:201`, and Task 3 brief Step 3.

**Correction verified from the complete two-file diff:**

- `app/services/workflow/memory_run_recorder.py:132–153` computes the row's actual available replacement budget, including other pending reservations. Its fallback sheds diagnostics by positive encoded-byte savings, including duration. It preserves cheap real values when JSON null would be no smaller, so `{}` does not become a larger null. It tries diagnostics before actual nullable iteration/linkage and stops as soon as the record fits.
- `memory_run_recorder.py:46–50,126–132,162` reserves pending node completion growth at admission, credits only that row's old reservation during replacement, and releases it when the terminal row is stored. `_used` remains actual compact UTF-8 bytes; `_reserved` is separate unavailable capacity. No rejected identity set or new per-rejected-record entry is introduced.
- `memory_run_recorder.py:204–210,273–285` gives bounded finish projection access to the old row's replaceable capacity, rather than pretending that all previously retained bytes are unavailable. Other rows' pending completion capacity remains excluded.
- `memory_run_recorder.py:307–308` removes the pending pairing only after `_store` succeeds. Unknown/missing finishes and collector errors are not transformed into guessed terminal statuses.

**Independent assessment of the reservation, rather than adoption of the controller ruling:** for the existing signed-magnitude 63-bit integer guard, 20 JSON characters cover every accepted attempt value, including a minus sign. Reserving `20 - encoded_start_attempt_bytes` therefore covers the only growing nonnullable completion field. Identity strings do not change, success is the same length as running, and failed is shorter. Duration/sub-run/output/error/tokens/meta start null and can remain null or retain a cheaper real value. Iteration can start with fewer than four bytes; the additional `max(0, 4 - encoded_start_iteration_bytes)` covers a later truthful null omission without keeping a stale index. Inputs do not acquire new completion data and are not enlarged to null. Consequently a well-formed admitted finish under the unchanged display guards has a representation within its reserved capacity. Admission and issue insertion preserve that capacity under the same existing lock.

The node admission floor changes from the historical 235-byte running display to **254 bytes of actual plus reserved capacity** for the demonstrated identity: 235 + 19 with null start iteration, or 232 + 22 with iteration 0. Rejecting the smaller start before retaining identity/pairing is a defensible implementation of bounded admission and the original requested mandatory-completion reservation; it does not change DebugLimits, DTO shape, a public configuration minimum, or execution behavior. It is explicitly tested and disclosed. The original **204-byte run remains admitted** and now finishes truthfully.

**Behavioral regression evidence:**

| Scenario | Actual test locator and assertions |
| --- | --- |
| Original 204-byte run, success and failure | `tests/unit/workflow/test_memory_run_recorder.py:407–427`: asserts running admission, actual terminal status after 1000 ms completion, same identity, nullable timing/error, honest `byte_limit`, independently encoded byte bound. |
| Same headroom inside a larger occupied budget | `:407–427` and `:432–469`: both parameterize zero/eight already finished runs and verify those rows remain unchanged. |
| Late node attempt, iteration, child linkage, outputs/error/meta/tokens | `:432–469`: exact 254-byte admission capacity, real 20-character attempt retained, success/failed preserved, oversized optional metadata honestly omitted, inputs remain `{}`, pairing and reserve cleared. |
| Admission protects future completion | `:473–497`: 235/253 reject, 254 admits; a second start cannot consume another pending node's reserve. Actual `_used` is compared with independently encoded rows. |
| Capacity release and cheap real metadata | `:500–516`: successful completion releases reserve, another node can be admitted, short actual index/linkage and empty dicts survive. |
| Avoid needless linkage/timing loss | `:519–539`: dropping a large output suffices, so actual iteration, sub_run_id, duration, tokens and meta remain. |
| One-byte start iteration later requiring null | `:543–567`: former 251-byte admission is rejected; 254 pays 22 reserved bytes; both terminal states and maximum attempt survive without substituting stale index 0. |

The helper at `test_memory_run_recorder.py:377–378` independently encodes the actual three arrays using compact UTF-8 JSON. The tests assert externally visible status/identity and omission behavior, not merely the new internal reservation variable.

### QUALITY I1 — ADDRESSED as the same distinct finding

The exact QUALITY section in `task-3-fix-findings.md` describes the same terminal-loss, growing-null fallback and prematurely consumed pairing. The corrections and regressions above address all of those points, including preserving fitting linkage/timing before shedding it. No second distinct defect is counted or separately invented. The QUALITY seat remains free to reach its own scoped assessment.

## New-breakage review

**None found in the repair diff.**

- Budget arithmetic handles admission separator cost and replacement credit (`memory_run_recorder.py:125–134`); issue additions and aggregate replacement now include pending reserves (`:109–117`), preventing an issue list from spending promised completion capacity.
- The omission loop subtracts exact field encoding savings and only replaces a field when the saving is positive (`:145–153`); it never invents a different non-null value. The DTO is otherwise unchanged.
- Reservation storage adds one aggregate integer (`:74`), derived from accepted pending views; it does not introduce unbounded bookkeeping. It is released on successful replacement (`:162`) before pairing removal (`:307–308`). A failed collector update leaves the existing running view and its reservation intact.
- Public recorder signatures, shared DTOs, pure projection, exact shared redaction helpers, formal DB/SSE behavior and engine code are not modified by the two-file repair. The retained cold audit additionally confirms 45 unchanged engine files, unchanged DB AST and frozen parameter/type-hint compatibility.

## Evidence inspected

Evidence directory: `docs/changelog/workflow-reimp/evidence/p6-02/task-3/fix-round-1/`.

- Read the exact finding sections first, then brief, appended fix report, global constraints and complete `task-3-fix-code-review.diff`. Original spec/DTO requirements and the original independent 204/235-byte proof remain the previously reviewed authority. No duplicate archive/package scan, git derivation or broad code rereview was performed.
- Inspected actual retained RED failure output: `red.log` **13 failed / 26 passed** includes the terminal-state failures and absence of reservation; `red-retain-details.log` **1 failed / 39 passed** shows lost fitting linkage; `red-cheap-iteration.log` **2 failed / 40 passed** shows incorrect 251-byte admission. Corresponding raw GREEN logs show **61**, **62**, and **64 passed**. The final regression retains the failed admission assertion and forces the later large-index omission explicitly.
- Final raw gate output: `focused.log` **88 passed**, including existing DB recorder/SSE tests; `unit.log` **3455 passed / 418 deselected**; lint, typecheck, compile and cold-audit exit 0. Typecheck reports zero errors/warnings/informations. These are the implementer's preserved executions, not reruns by this reviewer.
- Read the actual `reservation-accounting.py.txt` and its raw log: it independently encodes visible rows, checks actual/reserved accounting, and asserts every admitted completion's true status and release. Recorded result: **245 budget samples / 220 admitted true finishes**; actual plus reserved invariant and pending release both true. This supports the bounded accounting proof; it is not a production performance/SLO measurement.
- Inspected `controller/task3-fix1-evidence-check.json`: controller verified **16 commands / 5454 full BEFORE source entries**, **six final gates / 340 same-current subject, dependency, environment and runner sources**, and raw coverage hashes. This provenance check was not redundantly rerun by this seat. Exact focused/accounting argv use `P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh`.
- `coverage-audit.json` and final raw coverage summary distinguish **36/36 added executable statements** from recorder **178/187**, old DB **133/247**, and combined four modules **393/519**. Recorder SHA is `cf50bad8b1751165c685780ca63ff3ccb852e1899e495f39f4693884a48684c9`; raw JSON SHA `cdcbd0257ba47f9a7f49adbc2912ca1658aa3ba38de0b5fbc6542f30edcf833c`; raw SQLite SHA `ab9b36be31e5ad6459e59dff8f080195bd4057b96a13e2cf76dc507556ed7cd0`. No new branch-coverage or whole-backend/frontend claim is made.
- No new unresolved behavioral doubt required a diagnostic. This reviewer ran **no tests/probes/gates**, no real PostgreSQL/network/LLM operations, no subagents, and changed only this owned report. Product, index, branch and HEAD were not mutated.

## Out of scope and remaining acceptance

Task 4's authoritative root terminal/result combination and executor responsibilities, Task 5 HTTP lifecycle, Task 7 real PostgreSQL/product verification, and the previously tracked Task 1/2 Minors remain pending in their original scopes. Unchanged malformed-metadata handling and conservative private display guards were not expanded into unrelated repair work. This verdict closes the exact Task 3 I1 for the scoped SPEC seat; it does not mark P6-02 product delivery or the independent QUALITY re-review complete.
