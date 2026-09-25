# Whole-P3 independent code review

Date: 2026-09-25. Base `12744a8`; reviewed head `83c2c56` (13 commits).

This is the single broad integrated code review, using the supplied `review-12744a8..83c2c56.diff` in nonoverlapping production/document/test passes, followed by focused unchanged-code reads. Authority: full CONTRACT-v2 v2.4.0, spec-p3, approved eight-task plan, AGENTS, global constraints and recorded rulings. No subagents, source/test/index/HEAD edits, new worktrees, service operations or broad suite reruns. The only new execution was a focused, local sanitizer/config-validation probe for I1; no database access was needed. This report is the authorized review artifact.

## Strengths

- The audit port remains four void methods. The host owns persisted row IDs and a fresh Session for every operation. Ordinary invocations use isolated immutable ContextVar stacks, while logical loops use run-local opaque activation tags and a separately locked host row map. This correctly addresses the different lifetime of a node call and a loop spanning cursor ticks.
- Registry identity, normalized detached inputs, selected version and full pre-sanitization DSL are derived from the actual selected definition. Children receive separate run IDs and input objects with parent/root/session/trace propagation. API response node counts use the same selected definition, and the old API writer is removed atomically.
- Recorder failures are isolated at all four boundaries. Safe exception logging retains frame locations without passing SQL parameters, original exception chains or locals to renderers; the callable-without-`__name__` regression is covered. Failed finish writes intentionally leave visible running rows.
- The genuine SDK adapter uses a per-attempt probe and exact callback run ID, preserves inherited callbacks/config, deduplicates injected handlers by identity, and avoids shared last-trace state. Tests inspect actual exported span ancestry/usage and persisted IDs, including concurrent same-key Send instances and actual async chatgraph invoke/stream → threadpool → bridge → child LLM execution. DB and SDK masking operate on persistence copies, leaving model messages unchanged.
- A single DB authorization predicate precedes list counts/pages, tree projection, detail/node fetch and global session query. Missing/foreign roots and details are nonrevealing. Old flat responses retain additive fields and deprecation; Sunset is fixed, validated and optional.
- The migration adds only the nonnullable JSON metadata column. Preservation tests inspect the same old IDs/data through real upgrade/downgrade. Debug cleanup uses the documented transaction/isolation/locking boundary and strict terminal/debug predicates. The integrated cross-root fix rejects a whole candidate when an existing ancestor is outside its closure; helper and manual SQL share the conservative behavior, including both-expired roots, deep links, missing ancestors and cycles.

## Issues

### Critical

None found.

### Important — I1 / P2: Snapshot masking corrupts legitimate LLM configuration

**Location:** `app/services/workflow/db_run_recorder.py:186-187` (the generic secret-key branch in `_sanitize_snapshot.scrub`; value replacement at line 174).

The snapshot traversal uses the runtime substring matcher for every dictionary key, without distinguishing DSL/config schema fields from credential values. A valid LLM configuration with `max_tokens: 123` and `api_key_env: EXAMPLE_API_KEY` is persisted as:

```python
{"max_tokens": "***REDACTED***", "api_key_env": "***REDACTED***", "model_name": "example"}
```

Neither original value is a credential. The token limit becomes a string and fails `LLMConfig.model_validate` with `int_parsing`; the environment-variable reference is also lost. This affects normal executable definitions, not the deferred invalid-Python/direct-adapter edge case. The business run can succeed while its stored snapshot no longer records the configuration actually used. It violates the complete selected-DSL DoD and the plan's requirement to preserve nonsecret schema/code and reference mappings.

**Evidence:** focused probe at this head constructed and validated a `WorkflowDefinition` containing one LLM node, validated the original `LLMConfig`, passed its `model_dump(mode="json")` YAML through the production `_sanitize_snapshot`, and validated the persisted config. Original validation succeeded; persisted config changed both fields and failed with `int_parsing`. The probe exited 0 after reporting this expected counterexample. No real model or database was invoked.

**Fix:** make snapshot redaction aware of structural/config locations so documented nonsecret parameters and environment/provider reference slots survive unchanged, while literal credentials remain masked. Do not globally exempt arbitrary strings merely because their key contains `_env`. Add a real stored-snapshot regression containing nondefault `max_tokens`, `api_key_env`, root `secrets.*.env`, refs/templates and a credential canary; assert safe configuration equality and reparse the stored node config. Retain existing literal/container/composed-code masking regressions. Runtime-payload sanitization has a different purpose and need not be weakened.

### Minor — M1 / P3: Descriptive contracts lag the implemented lifecycle and model call

**Locations:** `app/models/workflow_run.py:25`, `:40-41`, `:87`; `app/workflow/ports.py:29-30`. Related descriptive drift also remains in CONTRACT-v2 §4.17's mode/trigger comments (`:1061-1062`).

Model comments omit running, describe obsolete node skipped status and session/schedule triggers, and omit the documented single_node mode. The factory comment promises only `invoke(messages)`, but P3 deliberately calls `invoke(messages, config=...)` and reads the response. These comments can mislead adapter implementers and operational readers. Update descriptions to the already approved semantics; do not alter public Callable/protocol signatures or add a schema change. Nonblocking by itself.

### Minor — M2 / P3: Invalid Python snapshot source remains verbatim for direct adapter calls

**Location:** `app/services/workflow/db_run_recorder.py:47-50`.

On syntax failure `_mask_code_literals` returns the original code, so a direct `DbRunRecorder.start_run` caller can persist a credential literal inside invalid source. The normal engine path constructs `PythonConfig`, whose syntax validator (`app/workflow/nodes/python_node.py:55-62`) rejects that code during resolution/compilation before `start_run`. Therefore this is a bounded adapter-hardening concern, not another reachable normal-path P3 blocker. Preserve the limitation explicitly; a future strict adapter policy can reject/mark unparseable code without claiming it was scrubbed. Do not use an ambiguous regex fallback that again damages valid code/annotations.

## Integrated spec assessment

| Scope | Assessment at reviewed head |
| --- | --- |
| TC-P3-01 | Running → final same-row persistence, worker-local Sessions, metadata migration and payload sinks implemented; complete snapshot preservation fails I1. |
| TC-P3-02 | Root/ordinary/child lifecycle, child links on attempted invocation, partial failure logs, no prefixed flattening, best-effort boundaries and atomic API writer switch are coherent. Pre-initial-state failures intentionally precede audit start under frozen order. |
| TC-P3-03 | Fresh root per chat turn, release/chat/session/creator context and separate child ownership verified in actual invoke and stream integration tests. |
| TC-P3-04/05 | sys/context/DB identity and root-child trace propagation align; genuine SDK IDs and usage are correlated with per-attempt isolation. Actual chat SDK combined-path follow-up is closed by the two Task 7 tests. |
| TC-P3-06 | Four read forms share ownership-before-count/page/projection, full node details and stable ordered tree/session shapes; compatibility/deprecation policy implemented. |
| TC-P3-07 | Execution does not take a workflow-level lock; concurrent runs and rebuild preserve selected definitions. |
| TC-P3-08 | One logical loop row, actual body instance rows/indices, reverse-order Send pairing, failed-instance closure, warning-on-drain, task-child isolation, fan-out join ordering and ordinary cycle activations covered. |
| TC-P3-09 | Seven-day configurable debug retention, entire-tree guards, transaction rollback/cascade, lock/recheck and conservative cross-root ownership are coherent. Manual operation and producer-drain preconditions are explicit. |

Frozen public `RunRecorder`, `RunContext`, `NodeMeta`, `RunResult`, `NodeDeps`, registry and BaseNode signatures were checked against the authority. The unchanged private `_run_nested(workflow_id, payload, caller_label, *, version=None, parent=None)` is deliberately not a textual copy of the §4.11 sketch: CONTRACT §1 freezes **public** signatures, and the existing compatibility header explains its exact three-positional-argument `WorkflowRunner` conformance. P3 did not widen that public port. New engine helpers import engine/third-party/stdlib dependencies, not host models/services/core; SDK integration remains host-side. No new node types, run-level meta, scheduler, UI or P8 business counter were introduced.

## Evidence and deferred-item triage

- Inspected retained task reports/reviews and the current final Task 8 fix logs: full unit **2715 passed, 317 deselected**, retention PG **43 passed**, lint clean, typecheck **0 errors / 0 warnings**. Task 7 actual chat SDK log shows **2 passed, 11 deselected**. These are retained task evidence, not a newly executed whole-P3 acceptance run.
- Task 3 auxiliary coverage command remains **failed**: **1 failed, 1693 passed**, runtime `KeyError('pydantic.root_model')` during bootstrap import. Its isolated test passed and later required full suites passed. Cause/baseline provenance remains unknown; this review does not label it pre-existing. Formal current-snapshot combined verification must investigate/reconcile it, keeping the original failed command visible.
- Task 7 unit-only dotted host coverage selector emitted `module-not-imported`. Its separate PG measurement covers host statements, but the warning is not silently erased. The planned final directory-selector combined coverage must establish the current P3 coverage denominator and ≥80% result.
- Actual chatgraph + SDK ancestry is no longer an uncovered seam: read the actual added test and its retained successful log, rather than treating the earlier synchronous upstream test as equivalent.
- Deferred invalid-syntax fallback is M2; stale model/factory descriptions are M1; private adapter/public port distinction is explicitly accepted above. The former Task 8 cross-root P1 is addressed in the integrated code; no new retention defect found.
- Whole-P3 integration, final coverage, durable acceptance evidence and honest spec/navigation closure remain controller-owned next steps. Unchecked DoD boxes are appropriate until those gates run; do not mark acceptance complete based on this review.

## Declined to judge

- Precise dispatch iteration numbering, max_cycles business counting/failure warnings and `dispatch_max_cycles_hit`: explicitly deferred to P8; actual current cycle activations are reviewed here.
- Live remote Langfuse UI visibility, real-provider pricing/cost and live agent-service integration: approved separate environment follow-up; P3 uses genuine offline SDK/exporter and fake models.
- P4 complete nesting/mapping/version-pin contract and P5 publish/task/chat endpoint redesign: later-phase scope; current P3 lineage and selected-definition identity are reviewed.
- P6 audit checkpoint-resume entry, SSE event API, single-node debug UI and frontend trace drawer: no in-scope resume/debug/UI entry is delivered by this plan; existing ordinary invoke/stream paths are reviewed.
- General Python dataflow/obfuscated-secret detection: a static audit snapshot masker is not a universal secret scanner; known literal positions/composed constants and valid schema preservation are in scope. The concrete invalid-source fallback is retained as M2, not silently dismissed.
- Ancestry backfill after a retention transaction commits: excluded by the approved drained-producer/manual-maintenance precondition; reviewed locking protects the actual transaction, not a nonexistent schema FK guarantee afterward.
- Automatically repairing historical audit rows, deleted-session ownership or abandoned running rows: not authorized by P3; additive preservation and current nonrevealing visibility rules are reviewed instead.
- Formal current-snapshot RDP verification and documentation closure: intentionally scheduled after review/fix closure; no fresh completion claim made here.

## Verdict and next step

**Spec: FAIL pending I1. Quality: WITH FIXES. Ready to merge: NO at this head.**

The integrated implementation is strong across concurrency, lineage, SDK correlation, authorization and retention, but a normal LLM definition loses meaningful configuration in its persisted snapshot. Resolve I1 in one consolidated fix wave, update M1 descriptions if included, and perform a scoped re-review of that fix. M2 can remain an explicit nonblocking limitation. Then execute the planned formal verification/coverage and durable documentation closure; do not repeat a broad review without a new reason.
