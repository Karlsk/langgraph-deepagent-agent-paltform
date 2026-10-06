# P6-02 Task 4 implementation report

Scope: TC-P6-02-04 only, current `workflow-reimp` checkout, baseline `fef80f4035d7920081523b45604ec2c93458e7c8`. Candidate commit subject: `feat(workflow): execute isolated single-node debug runs`. No worktree, subagent, API/UI/worker/snippet implementation, push, merge, deployment, migration or live PG operation. Independent specification/quality reviews belong to the controller after this candidate.

## Implemented behavior and private costs

- Host pure admission rechecks the canonical draft hash, bindings/context, actual original expressions, real allocated run/trace IDs, formal chat message shape, state defaults, and only relevant host secrets. It starts no run and holds no session. Dynamic React admission handoff is `execution.state["_debug_resolved_inputs"]["tools"]`; Task 5 must pass the already-resolved literal directly to `_resolved_tool_facts`, without expression reevaluation.
- A new private engine adapter constructs the actual selected formal node and invokes its actual Runnable. No root graph scheduler, predecessor, successor, condition, join or output extraction runs. Five actual types are exercised. Subworkflow nodes use a request-local registry and exact detached selected versions to run complete child task graphs, including fanout and serial/parallel child loops with two versions.
- All actual ContextVar tokens are immediately registered for finally reset. Root stack, active definition, run context, legacy collector, node/loop/LLM metadata, answer collector, event sink, answer stream policy, deadline and factual deadline observation are isolated. Child bootstrap does not inherit root mock nodes, chat history or simulated iteration context. Body cursor and NodeMeta use the same public zero-based iteration index.
- MemoryRunRecorder remains the process source. The host combines authoritative status and independently bounded process/result projection; output mismatch retains diagnostics. Arbitrary nonfinite, huge, cyclic and dangerous-string outputs cannot silently change the business terminal. Result outputs and diagnostics share one result budget. Display recorder failure is separately marked.
- Private graph-builder helper extraction shares real identity generation and formal constructor/audit-input behavior, including HTTP private-network policy. Existing full workflow consumers reuse it. No public signature or dataclass field changed; engine imports remain self/third-party only. Low-level `debug_projection.py` is unchanged and never imports the host combiner or executor.
- `single_node` mode explicitly uses collector=None, result `execution_logs=[]`, and empty `definition_snapshot`. Actual child-path tests reject any YAML dump or RunLogCollector construction. `inner_log_count` means retained result logs (zero), not node activations; activation data remains in the bounded recorder. Ordinary release/debug behavior is covered by legacy registry tests.
- Private rules Event/ContextVar observes only actual `_check_deadline` expiry. Root timeout is min(request limit, draft timeout), child deadlines remain shorter when configured, no error-string matching or new exception class. Synchronous calls are allowed to return before terminal timeout classification; later child nodes are not invoked. Root recorder start is inside the deadline scope before node construction, so start projection cannot renew the budget. Event/overlap and next-request tests prove reset.
- Actual no-sink REDs justified minimal guards at BaseNode and `_LoopAudit.finish`: terminal RunEvent construction/sanitization happens only with an actual contextual/fallback sink. Recorder finish remains unconditional; existing with-sink SSE compatibility is retained. No global sanitizer monkeypatch, custom fake node handler or Runnable bypass was used.
- Installed LangGraph 1.2.11 actually rejects `create_react_agent(recursion_limit=...)`; prior fake factory tests hid that mismatch. Approved repair moves exactly the same `max_iterations * 2` limit into actual invoke config via existing `_invocation_config`, preserving callbacks/metadata/configurable. Old FakeAgent fixtures accept invoke(config=...). New actual prebuilt-agent/fake-model/StructuredTool tests verify repeated tool bounds at 1/2/3 and actual inherited callback delivery. SDK graceful step-exhaustion responses remain successful results; this does not promise exact business-iteration semantics. No factory replacement in those new regressions, API migration, warning suppression or formula change.

These extra-file extensions were proposed to and approved by the controller before edits: common construction/identity helpers; factual deadline observer; BaseNode and child-loop no-sink construction guards after actual REDs; explicit registry legacy-log/snapshot suppression; React invocation compatibility repair after actual installed SDK RED; and recorder-start deadline ordering after real recorder/fake-monotonic RED. Costs are local private helper/context/state handling and a formal React config-placement repair. No data migration or frozen port extension.

## Behavior matrix

50 new parameterized cases in the two single-node files cover actual Python exact fixture/result, LLM/HTTP/React/subworkflow, root neighbor zero calls, literal bindings, foreach/while indices 0/7 and item metadata, nested children/grandchildren/two versions/fanout/parallel, child isolation, actual identities and expression validation, required-secret filtering, dynamic tools literal handoff, root-counted depth, chat/cycle/missing-pin admission, sandbox enforcement, dynamic HTTP SSRF guard, formal output mismatch, root/child/600-budget deadlines, false timeout strings, synchronous completion, process/result budgets, actual unsafe output projection, real offline Langfuse SDK overlapping roots/span/token/callback identity, inherited SSE/policy suppression and restoration, and next-request success after failure/timeout. Existing focused compatibility tests include registry/nesting/recorder/concurrency/deadline/parallel-loop/SSE/EXP/React/LLM callback consumers; whole unit includes bootstrap, formal output and remaining loop consumers.

## Evidence and preserved failures

Every `*.command.json` carries actual argv, working directory, baseline, wrapper/guard hashes, BEFORE source inventory with full content-addressed bytes, UTC start/end and actual exit. Corresponding `*.log` is full raw stdout/stderr. `../commands.md` links every execution. Sources include all app/tests and dependency files; after the SDK mismatch investigation the inventory was expanded to all installed LangGraph/LangChain-core/Langfuse Python sources (final inventory 1,025 entries). Earlier records faithfully retain their smaller inventories; expanded dependency snapshots are not claimed to have been captured before earlier runs. The wrapper and guard are preserved byte-for-byte as `.txt`. Final manifests explicitly detect any source change during execution.

Expected actual REDs: `red-missing-executor` and `red-execution-matrix` exit 2 (missing adapter imports); `red-no-sink` exit 1 (actual BaseNode dangerous string hook); `red-loop-no-sink` exit 1 (actual compiled child loop hook); `real-react-capability` exit 1 (installed constructor rejects kwarg); `red-actual-messages` exit 1 (pure admission failed to reject actual invalid role); `red-start-budget` exit 1 (slow real start recorder incorrectly yielded success). Their GREEN descendants are retained, including final regression coverage.

Harness/implementation iterations are separately retained, not relabeled as expected RED: `green-initial` exit 1 (HTTP fixture incorrectly supplied a dict where formal mock response is string); `focused-expanded` exit 1 (real React defect plus an incorrect test assumption that formal interpolation rejects null); `lint-initial` exit 2 (docstring/unused test import); `typecheck-initial` and `typecheck-2` exit 2 (output narrowing and heterogeneous ContextVar generic types, corrected through typed private binding helper); `focused-final` exit 4 (two guessed nonexistent test filenames, corrected to actual files). Formatting runs intentionally alter owned sources. Exploratory `boundary-matrix-3` is not used to assert an immutable source snapshot because formatting may overlap; all final gates run after the last formatter and product change.

The pre-ordering `unit-final`, coverage JSON/SQLite and `source-coverage-audit-initial.json` remain preserved: 3,504 passed, 418 deselected, 329 warnings; added 188/191=98.4293%. Final results below supersede that earlier source.

## Verification boundaries and remaining concerns

The actual offline environment is recorded in `environment-final.log`: APP_ENV=test, LANGFUSE_TRACING_ENABLED=false, UV_NO_SYNC=1, UV_OFFLINE=1, P6_ALLOW_PG=0, real cl100k_base tokenizer cache and guard PYTHONPATH. Initial smoke precedes app tests; `guard-full` and `sdk-guard-full` verify denial of DNS/socket/connect_ex, HTTPX sync/async, OpenAI transport, psycopg/native/pool and subprocess escapes. Real Langfuse SDK activation occurs only in isolated mock transport/exporter fixtures. Zero real network, real LLM or real PG tests were authorized/run.

This is offline runtime-capability and statement-coverage evidence. It is not deployed-service, real model, external HTTP, PG persistence, cancellation/worker/API lifecycle, frontend, load/SLO or whole-backend production acceptance. Task 5 owns readonly transaction release, dynamic-tool admission and worker/API assembly; later tasks own UI and persistent-store integration acceptance. Prior Task 1 indexed DTO serializer Minor and Task 2 SQLite ResourceWarnings are deferred to controller final review; this task did not silently repair them. Installed React deprecation warning is retained, not suppressed, and is distinct from harness errors and existing SQLite ResourceWarnings. Deadline is intentionally soft.

## Final same-source gates

| Label | Actual result |
| --- | --- |
| green-start-budget | 1 passed, 5 deselected; exit 0 |
| focused-final-3 | 271 passed, 4 React deprecation warnings, 59.76s; exit 0 |
| unit-final-2 | 3,505 passed, 418 deselected, 327 warnings, 167.96s; exit 0 |
| lint-final | make lint, all checks passed; exit 0 |
| typecheck-final | make typecheck, 0 errors/warnings/informations; exit 0 |
| compile-final | python -m compileall -q app; exit 0 |
| source-audit-final | old callable signatures unchanged, frozen files unchanged, no engine-host imports; exit 0 |

Each of the six final gates (focused/unit/lint/typecheck/compile/source-audit) captured the exact same 1,025 source entries, all still byte-identical now, with no mutation during commands. `final-proof.json` verifies the cross-command identity and current bytes; only report/evidence packaging was added after gates. `packaging.py.txt` is source-only and captures that verification logic. The earlier green-start-budget regression has identical product/test/dependency bytes; its audit.py.txt still names the prior coverage JSON and is the sole differing evidence source. The packaging-initial assertion mistakenly required that earlier evidence helper to match too; its exit 1 and exact pre-repair script/error are retained separately. The verifier now compares the six final gates. No product source changed, and no duplicate passing suites were rerun after evidence-only changes.

Added executable statement coverage is **188/191 = 98.42931937172774%** (not branch coverage). Denominator is baseline-to-final inserted/replaced lines intersected with coverage.py executed+missing statement lines for the eight owned product files; each exact line, missing line and source SHA-256 is in `source-coverage-audit.json`. Existing moved lines are counted under this deliberately explicit diff rule. Whole-app unit statement coverage is separately **13,541/15,182 = 89.19114741140825%**; this is not a claim that every backend runtime/integration path ran.

Raw coverage bytes and hashes:

| File | SHA-256 | Bytes |
| --- | --- | --- |
| unit-initial.coverage | `a0e0c36428f3c4e618ee6c1410c794cccd3b55aa4a855a412e05ddfe2f1f2be7` | 94208 |
| unit-coverage.json | `a149e52b3b9a142df299f699a6f951e4e76a08f764e8275efd19c9a5c0a1316f` | 860624 |
| unit-final-2.coverage | `a0e0c36428f3c4e618ee6c1410c794cccd3b55aa4a855a412e05ddfe2f1f2be7` | 94208 |
| unit-final-2-coverage.json | `f284d5df891eecd83d73ded30217a0d18822eb234524f1f420eb57010f013a98` | 860624 |
| source-coverage-audit.json | `028ca4663e951ccbd39d0245d2c05b5a380f61edeabbd06275bf580b37d06aa1` | 11108 |

## Exact owned product/test files

- `app/services/workflow/node_debug.py` — `1eb7948f47edfea6186f5557888da7ccc4e1bdac1b9bdf2289529735628fecdd`
- `app/workflow/single_node.py` — `7e837e74a6f7fdc041a7c2fbf6fca3c455923be867f551df3ea7cd5d46cb890d`
- `app/workflow/_audit.py` — `e8ef0060ef5539df72acb4fc9762bd8f2652bd163d048da2098f1d67c10828e3`
- `app/workflow/graph_builder.py` — `71f8cc1ffecb52d4e1744f62346013ccb94445491c3cc899c999bac48dfbf1a9`
- `app/workflow/nodes/base.py` — `c0f9539b396fa7c62a7dc100626c06d4a76fb62fe408770e23d61122044d6916`
- `app/workflow/nodes/react_node.py` — `32e64aa6f932957b20866859694c27402ddcffe9e4d170fcd59d5e49664dec82`
- `app/workflow/registry.py` — `e61bcf381692efbde97f3d172a67e3ac9f075aba926c9516a046430d63eeae41`
- `app/workflow/rules.py` — `8083ed7cc053b5ecda4b62c2c9bc6d5ff265018c8e6a0cc79a6b252ee549c88e`
- `tests/unit/workflow/nodes/test_react_node.py` — `5f273c6c97177b97d986f7b59d341984aed613a8851a4cbeb024b54e52a5b046`
- `tests/unit/workflow/test_single_node_execution.py` — `76ed3c6e53f3ce963739be188e377565cc8ababc23b78ec5a982ea529638eeec`
- `tests/unit/workflow/test_single_node_isolation.py` — `517da6ff1ed137c045d85c41fe5c2db586ccfa4c339fca917ca5efc1cfce5fbe`

Additional owned paths: this durable report and all new evidence files enumerated exactly in `owned-files.txt`, the corresponding `.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-4-report.md`, and only Task 4 appended command entries in `docs/changelog/workflow-reimp/evidence/p6-02/commands.md`. `owned-files.txt` includes every snapshot/log/manifest/helper/raw coverage file individually; no controller/review files or old test resources are owned or staged.
