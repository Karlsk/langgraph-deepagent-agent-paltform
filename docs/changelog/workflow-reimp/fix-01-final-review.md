# Fix-01 最终独立评审归档

归档日期：2026-09-25。分支：`workflow-reimp`。
**最终状态：Spec PASS / Code quality APPROVED / Ready to merge。**
首轮整分支审查 `1725133..f3704b4` 提出 0 Critical / 5 Important / 2 Minor；
源码修正提交 `14a857d`，验收证据文档提交 `843aa78`。
唯一一次 scoped 修正复核覆盖 `f3704b4..843aa78`，确认 I1–I5 全部 ADDRESSED，
新增问题 0 Critical / 0 Important / 0 Minor。M1/M2 为非阻塞维护项。

下方完整保留两份真实报告原文，包括首轮的历史 With fixes / 未完成结论；
这些历史阻塞状态已由后一次复核关闭，不代表当前仍待评审。
原文中的 scratch 文件名、临时日志路径和行号保留为当时的来源记录；
本归档包含报告全文，不依赖这些临时文件继续存在。
实际命令、测试结果、覆盖率、维护项与 P3–P8 边界见 [验收记录](fix-01-acceptance.md)。
Ruling 36 已由 Ruling 37 撤回：宿主尚不转发子流程 `config.version`，不新增历史后代 resolver，
P4 version 转发、历史 DB 加载及永久 pin 未交付。
专用测试容器已清理；没有开发/生产目标 reset，没有 push/merge/deploy。

- [首轮整分支独立终审原文](#initial-review)
- [唯一一次 scoped 修正复核原文](#scoped-re-review)

<a id="initial-review"></a>

# Fix-01 final whole-branch independent review

Date: 2026-09-25. Reviewed range: `1725133..f3704b4` (HEAD verified as `f3704b4cc5e1f5a8bb6cecedecf014e0155bfdb9`). This is the single broad first-pass review, after the twelve scoped reviews. No production, test, index, branch, or commit mutation; no subagents. This report is the only repository artifact written by this review.

**Spec compliance: Not yet complete. Ready to merge: With fixes.**

**Finding counts: Critical 0; Important 5; Minor 2.** The implementation substantially delivers the approved architecture, but the five composition gaps below remain. Existing green suites and scoped approvals do not cover these exact cases. All findings are presented together for the one combined correction wave and scoped re-review.

## Strengths

- DB commit is the actual success boundary. `store.py:100` pins a PostgreSQL connection and uses a session advisory lock across commit and mirror publication; the host's late publication at `api.py:320` reacquires that coordination and rereads current DB truth. A delayed save cannot simply publish its stale request object. Version allocation uses historical snapshot max+1, including first creation and recreation after deletion (`store.py:260,267`). Pending/flushed caller writes are rejected instead of silently rolled back.
- Startup, API reads, and AgentApp execution now converge on the host DB adapter (`workflow_bridge.py:50,68,112`; `main.py:102`). Registry queries return detached definitions; identical refreshes preserve successful builds; failed compilation publishes nothing (`registry.py:181,194,388,423`). The execution path releases registry coordination before graph invocation, so an already resolved graph survives an edit.
- The pure topology layer is shared by validation, catalog, projection, and compiler. Branch completion tokens and native barriers are derived from structured regions, including shared nested joins and effective fallback edges (`topology.py:340`; `graph_builder.py:77`). The immutable per-compiled-graph cost ledger counts synthetic nodes and is checked against the actual generated node set (`graph_builder.py:153,236`). The recipe is finite and measurable, not a large fallback recursion constant.
- Serial loop cleanup writes outputs/meta through channels before the next round, so checkpoints preserve cleanup. Parallel instances invoke actual conditional child graphs with separate B+1 budgets, complete-instance semaphores, and only completed entries returned to the parent (`loop_node.py:275,371,390`). VarPool deep copies reads, pending writes, and drain results; the ordinary BaseNode wrapper publishes even `{}` (`var_pool.py:100,153,190`; `nodes/base.py:93`).
- The incremental migration changes workflow-owned timestamps without rebuilding current tables. Reset has a fresh locked preflight, exactly three history-table deletes, baseline verification before commit, postcommit mirror handling, and explicit service restart guidance (`scripts/reset_workflow_history.py:215,265`). PostgreSQL migration/reset tests bind subprocess settings to the guarded engine and compare protected business/module rows.

## Important findings

### I1 — Workflow-output aliases bypass the new reference timing and visibility checks

- **Location:** `app/workflow/validation.py:971` and `:979` (especially the return at `:991`); producer projection is `app/workflow/graph_builder.py:485`.
- **Trigger:** A single terminal Python node `a` declares output `value:int`, with `inputs.x = {ref: [output, value]}` and `def main(x): return {"value": x}`; workflow outputs also declare `value:int`. The same problem extends to an uncompleted/conditionally skipped provider reached through `output.<key>` rather than `nodes.<provider>.outputs.<key>`.
- **Observed:** `validate_definition` returns no issues. Actual registry/compiler execution returns `status="failed"`, `MissingRefError: ref not found: output.value`. Replacing the input with `{ref: [nodes, a, outputs, value]}` correctly yields `REF_NOT_GUARANTEED` at `nodes/0/inputs/x`.
- **Consequence:** A different spelling for the same future product circumvents the newly promised save-time self/downstream/conditional visibility checks. An accepted definition deterministically fails its first execution, or can read a previous projected value in a cyclic graph.
- **Basis/severity:** Important; Fix-01 §8.1/§10.2 and CONTRACT V-05 require evaluation-time producer guarantees, not merely a declared field. This is an existing schema-only branch left unresolved by the new shared visibility architecture, not a claim that this branch was newly introduced.
- **Correction:** Resolve each `output.<key>` through the same unique V-23 provider facts and apply the relevant node/loop/cycle evaluation phase before accepting the reference. Preserve type/fields checks and precise existing issue codes. Do not blanket-ban `output` reads: the positive probe has `a` with an explicit conditional END alternative, followed by `b`; both `a`'s outgoing condition and `b` can legitimately read already projected `output.value`, and the real compiled graph succeeds.
- **Required regression:** Self alias, downstream/sibling/optional-path aliases, cyclic aliases, plus already-projected downstream and post-node-condition positive cases. A real PUT must reject the invalid cases before persistence.

### I2 — Raw Boolean interpretations disagree with the frozen LoopConfig parser

- **Locations:** `app/workflow/state.py:106,140`; `app/workflow/graph_builder.py:729`; `app/workflow/validation.py:838`. In contrast, `validation.py:879`, `graph_builder.py:159`, and `nodes/loop_node.py:131` use `LoopConfig`.
- **Trigger:** A valid one-member foreach loop has `parallel: "true"` or `parallel: 1`. The frozen `LoopConfig` uses ordinary Pydantic Boolean parsing (`ConfigDict(extra="forbid")`, not strict), so these are accepted and become `True`. Raw `is True` tests still classify them as serial when allocating channels and partitioning parent nodes. Separately, `check_before_first: "false"` becomes `False` in LoopConfig but is truthy in `_RefScope.build`.
- **Observed:** Both coerced-true examples produce no save issues, then actual compilation fails with `WorkflowValidationError: compiled node set differs from the execution cost ledger`. Boolean `True` executes successfully with one collected item. For an exit condition reading the current iteration index, Boolean `False` validates and executes one round; string `"false"` is wrongly rejected with `CHECK_BEFORE_FIRST_SCOPE`.
- **Consequence:** The same admitted config has incompatible validation, state, compiler, and runtime meanings. Legitimate parser-accepted definitions either fail execution or are rejected under the wrong phase rule.
- **Basis/severity:** Important; CONTRACT §4.8 freezes this non-strict model, and Fix-01 requires shared facts, save-time loop-config consistency, and correct finite compile recipes. Some raw tests predate the branch; the new state channels and ledger make the unresolved mismatch explicit.
- **Correction:** Give every consumer the same safely parsed/normalized loop facts, including initial-state aggregation channels, body partition, budget, and precheck visibility. Preserve the frozen signatures, draft error reporting, dependency direction, and Pydantic's accepted input contract; do not introduce a new strict Boolean DSL restriction as an incidental fix. The budget already reads typed `max_iterations`; its presence check is a different concern.
- **Required regression:** Boolean and all supported coercion counterparts for `parallel` and `check_before_first`, with both save validation and actual compiled execution. Confirm failed model shapes still become the approved structured issue codes.

### I3 — Clearing a terminal's optional output leaves its old workflow-level projection behind

- **Locations:** `app/workflow/graph_builder.py:490` and `app/workflow/state.py:38`.
- **Trigger:** An ordinary single-entry cycle has terminal/provider `a` with optional `value:int` and required `done:bool`. Its two responses are `{"value": 7, "done": false}` followed by `{"done": true}`; conditional edges repeat while false and go to END when true. Workflow output `value` is optional. This is a valid supported ordinary cycle with one V-23 provider.
- **Observed:** Validation passes. A real compiled two-round graph ends with `nodes__a__outputs == {"done": True}` but `output == {"value": 7}`. The producer correctly clears the optional field, while `_projected_runnable` emits an empty patch and `_merge_output` preserves the obsolete value.
- **Consequence:** The public workflow result silently reports a value that the producer explicitly stopped returning. The empty-output replacement fix therefore does not compose through the outward projection; a caller cannot distinguish the final result from a stale earlier-round value.
- **Basis/severity:** Important; Fix-01 decision 15, §9.5 and CONTRACT V-23's direct projection must compose with the provider's complete replacement. The contract does not spell out a projection tombstone representation; the reasonable user expectation is that a unique provider's final projected fields match its final output, while other providers' distinct fields remain intact. This finding concerns output semantics, not P8 business cycle counting.
- **Correction:** Make projection replace the complete contribution owned by that provider, including removal of now-absent optional keys, while preserving other terminals' contributions. Use an internal representation/adapter; do not change the DSL, turn missing into arbitrary `None`, or revert workflow output to whole-dictionary LastValue.
- **Required regression:** Actual cyclic provider returning an optional field then `{}`/omitting it, combined with a distinct second terminal contribution, and checkpoint state. Preserve the existing multi-terminal merge and duplicate-provider rejection tests.

### I4 — Execution may resolve a different dependency tree from the one the host refreshed

- **Location:** `app/services/agents/workflow_bridge.py:93` through `:109`, especially the unpinned final `registry.execute_workflow(workflow_id, payload)`; final registry resolution occurs at `registry.py:248,437`.
- **Trigger:** The host refreshes parent v1 referencing `old_child`. While it refreshes that child, another normal save/GET publishes parent v2 referencing `new_child`. The final execute resolves v2 from the mutable current registry. `new_child` was not visited by this request; it can be absent, stale from another worker's update, or stale after deletion.
- **Observed:** A deterministic host-adapter probe substitutes only the DB refresh boundary with committed-definition stand-ins and schedules the same legal registry publication. Actual compiler/nested registry execution records reads `['parent', 'old_child']`, runs parent version 2, and returns stale `new_child` v1's `{"value": 1}` even though authoritative `new_child` v2 is `{"value": 2}`. With an empty child cache it instead fails `WorkflowNotFoundError: workflow not found: new_child`. Stable parent-v2 control reads `['parent', 'new_child']` and returns 2.
- **Consequence:** Valid saved workflows can execute stale child behavior or fail based on a process's cache history during concurrent edits. The host's new DB-authoritative child refresh promise is bypassed by root replacement between traversal and resolution. The same class of gap can occur when an intermediate child changes its descendant set.
- **Basis/severity:** Important; Fix-01 §4.1(6), §6, the approved transitive-current-refresh ruling, and the adapter's explicit stale/deleted-cache guarantee. This does **not** demand a global DB snapshot or P4's full historical dependency pinning. It demands that every definition actually selected for this invocation follows the current-definition resolution boundary rather than silently selecting an unvisited cache branch.
- **Correction:** Bind execution to the definition/dependency resolution actually refreshed, or refresh through a host-aware boundary when each selected current child is resolved. Keep DB ownership in the host, frozen public ports, independent sessions, and immutable active-run graphs; do not hold DB/advisory/registry locks through whole workflow execution. Merely doing a second unpinned traversal leaves the same final race.
- **Required regression:** Deterministic pause between root refresh/descendant refresh/final resolution, with another publication switching to a new child; cover stale, absent, and deleted target caches and a changing intermediate dependency. Existing tests cover child updates before request start and edits after run resolution, not this gap.
- **Probe limit:** The interleaving probe deliberately uses stand-ins for DB reads; it proves the host/registry composition race, not PostgreSQL lock behavior. Existing real-PG tests establish the individual refresh/publication locking paths. No additional database test suite was run during review.

### I5 — Authoritative reconstruction silently accepts falsey malformed JSON rows

- **Location:** `app/workflow/store.py:387` through `:402`, notably `"config": asset.config or {}` and corresponding parent/node list/dictionary fallbacks.
- **Trigger:** A workflow's non-null JSON column contains a wrong-type falsey JSON value, e.g. parent `config=[]`, JSON `null`, or `false`; equivalent problems exist for other list/dict columns. These can result from corrupt rows or external maintenance—the explicitly supported corrupt-row diagnostic case.
- **Observed:** Calling the real `_load_definition` reconstruction against row stand-ins yields `config={}` for each value, while `WorkflowDefinition.model_validate` rejects each raw value. Thus the host never reaches its `ValueError` corrupt-row isolation path, and sync can render a successful normalized mirror instead of `failed/DEFINITION_INVALID`. Reset already explicitly detects this exact hazard in its separate preflight (`scripts/reset_workflow_history.py:121`), confirming the two paths disagree.
- **Consequence:** Startup/GET/execute/sync can conceal corrupted DB content as a valid empty configuration instead of identifying the affected definition. This defeats the stated fail-fast reconstruction and per-item corruption reporting requirements and can alter execution behavior silently.
- **Basis/severity:** Important; CONTRACT §4.17 `load_definition` fail-fast on corrupted rows, §4.16 damaged-row isolation, and sync's `DEFINITION_INVALID` distinction. The falsey normalization is inherited code, but it remains on the newly authoritative server paths and within the explicit Fix-01 obligation.
- **Correction:** Validate stored list/dict shapes or pass them faithfully into DSL validation; valid empty `[]`/`{}` must remain valid, while a wrong-type falsey value must not be converted into a legal value. Keep errors location-based and sanitized. Reuse the appropriate pure reconstruction check rather than making reset and normal loading diverge further.
- **Required regression:** Parent and node wrong-type falsey JSON through load/startup/GET/sync, with a healthy definition in the same batch and valid-empty positive controls. Preserve whole-DB outage classification and no YAML fallback.
- **Probe limit:** This is a direct parser/reconstruction probe using row stand-ins, not a fresh database corruption exercise. No database mutation was necessary to establish the unconditional fallback behavior.

## Minor findings / explicit deferred-item triage

### M1 — Remaining SQLite resource warnings require attribution and fixture cleanup

`docs/changelog/workflow-reimp/fix-01-acceptance.md:243` accurately records **373** SQLite ResourceWarnings in the full-unit coverage run. I counted 373 `ResourceWarning: unclosed database in` records in the saved final log. Warning stack locations are GC/observation sites, not engine-origin proof. The proven prior MCP origin and now-disposed SSRF fixture do not explain all 373; the static candidate list is only a lead.

Keep an explicit follow-up to attribute the remaining connections and close/dispose their owning fixtures without suppression. This is Minor for this branch: no remaining origin has been demonstrated to be a newly introduced production defect, and workflow unit/coverage/integration runs are separately clean. Do not describe the full run as warning-free, all origins as pre-existing, or this debt as closed.

### M2 — The pre-existing yanked multidict lock remains dependency-maintenance debt

`uv.lock:1773` retains `multidict==6.3.0`; the base lock has the same version and source hash. `/private/tmp/task11-rich-resolution.log:3` records the resolver's exact reason, `Memory Leak: https://github.com/aio-libs/multidict/issues/1117`. Rich resolution exposed the warning; it did not introduce this multidict version.

Retain a separate dependency-maintenance follow-up to assess applicability and select/test an upgrade. No local leak reproduction, security classification, or verified fixed-version assertion follows from the present evidence. An unrelated dependency upgrade is not required in this Fix-01 correction wave.

### Other previously deferred items

| Item | Final triage |
| --- | --- |
| Task 4 pre-acquisition Events did not prove contention | **Closed.** `test_sync_api.py:36` observes a real ungranted advisory lock with matching key and known blocker PID. Save-before-sync, delete-before-sync, and sync-replace-before-delete retain outcome assertions. Observation is bounded; held scopes/paused writers/listeners clean up in `finally`. |
| Literal `_result\b` gate | **Closed.** Private adapters and callers are coherently renamed; saved literal machine-gate evidence has no hits. No regex exemption was added. |
| Existing CLI `print` and `current_node` broad-scan hits | **Disclosed valid exceptions.** Three established JSON-envelope print sites and the frozen Neo4j port parameter; not zero literal hits and not business-field special cases. |
| Rich / standalone ConsoleRenderer traceback incompatibility | **Closed for the scoped standalone path.** `logging_conf.py:131` explicitly chooses plain traceback; `format_exc_info` remains before redaction; `test_logging_conf.py:130` checks retained traceback plus masked value. No claim about all host logging configurations. |
| Task 11 CLI acceptance target divergence | **Closed.** `test_history_reset.py:69,85,448` derives all five process values from the validated engine and refuses conflicting targets before connection; subprocess and migration helpers use those exact values. |
| Legacy sandbox integration ambient engine | **Closed.** API/readback depend on guarded `pg_engine`; the retained pipeline regression makes the ambient engine unusable and still exercises the restricted subprocess. |
| Task 5 child DB freshness / cross-task cache obligation | **Partially implemented; I4 remains.** Existing pre-request update/deletion and active-run tests pass, but traversal-to-resolution replacement is uncovered. |
| Task 6–10 production versus native experiment obligations | Main recipe matrix is present and exercised through the real compiler; I1–I3 identify remaining boundary gaps. Native EXP is not substituted for these production claims. |
| Task 12 final acceptance metadata | Controller-owned after this report/corrections. Existing pending statements are truthful process markers, not evidence of completed final approval. |

## Checks, evidence, and limitations

- Read the final review brief, global constraints, full current CONTRACT-v2 and Fix-01, relevant active P1/P2 clauses, Fix-01 EXP appendices, final acceptance matrix, Task 12 scoped report, and all ledger `Ruling:`/minor/deferred lines. Earlier rulings were treated as scope/history, not severity instructions.
- Indexed the range by file and reviewed in bounded component passes. Read every changed production surface (store/API/host startup and execution/registry; topology/compiler/loop/state/VarPool/base/validation/catalog; migration/ORM/reset/logging/config/dependency delta), plus relevant unchanged ports, node factory/subworkflow/sandbox implementation and targeted tests. I did not re-review every line of every historical test or repeat the twelve scoped reviews.
- Compared existing public function/method argument/return AST signatures in changed `app` files against the base. Only the intended DB dependency additions to list/detail/catalog route handlers changed; the frozen store, registry, GraphBuilder, VarPool, BaseNode, NodeDeps and RunRecorder ports were not widened. Sync additions match the approved DTO/service fields and ordering. This comparison does not re-adjudicate pre-existing documentation shorthand for parameter names.
- Checked no active server calls to the retained legacy bidirectional/backfill helpers; inspected sync path whitelist, symlink/nonregular-file handling, stable errors, admin dependency, independent limiter, executor use, and full-DSL PUT envelope. Existing sandbox enforcement, rendered-URL SSRF checks and provider validation were retained. No external requests or real LLM calls were made.
- Inspected real test assertions for all five Review Focus scenarios: late save publication, unequal conditional fan-out, alternating body cleanup, nested copy boundaries, and Python callable binding. Main bindings/default parameters remain separate from arbitrary Python program evaluation.
- Inspected compiler tests for measured long-chain and ordinary-cycle budgets, nested/repeated completion barriers, conditional serial and parallel B+1/W+1 boundaries, actual concurrency barriers, empty/truncated/raising Send, completed-instance ordering, and MemorySaver resume/cleanup. The child interruption test explicitly permits replayed pre-interrupt effects. Independent task-child tests exercise separate initial state/budgets; they do not implement full P4.
- Inspected PostgreSQL fixture target guards, actual advisory-lock observer, migration old/new UTC instants/table OIDs, reset preflight/pins/deletes/rollback/postconditions/protected sentinel rows, CLI target resolution, and postcommit failure handling. These are existing acceptance evidence, not fresh database runs. No reset, migration, or DB connection was performed by this review.
- Existing final logs inspected: workflow unit **1575 passed**; integration **117 passed**; full unit **2515 passed / 176 deselected / 373 warnings**; lint/typecheck clean. Saved changed-line coverage JSON confirms **1317/1368 = 96.27%**, with **447/478** added-line branch arcs. Saved machine-gate JSON confirms 15 contract scans with no matches, plus the separately disclosed inherited exceptions. These remain results for the reviewed HEAD, not an assurance that the new edge cases pass.
- Focused new probes only: `/private/tmp/fix01-final-review-probes.py` and `...-additional.py`, with corresponding `.log` files. They use actual DSL validation and compiled execution; the host-race and damaged-row probes replace only the DB boundary with explicit stand-ins. The durable trigger/outcome descriptions above are sufficient to reconstruct each case without relying on temporary files. Final probes use `APP_ENV=test`, the supplied offline tokenizer cache, and existing environment dependencies. One initial scratch invocation failed because `/private/tmp` was not on the repository import path, then succeeded with explicit `PYTHONPATH`; the signature scanner initially used system Python 3.9, then was rerun successfully under the project's Python 3.13. Neither setup failure is a product finding.
- The complete five-issue set was identified before any correction dispatch. No broad tests, paid evals, package resolution, native experiment reruns, or second broad review were performed.

## Declined to judge

- Full P3 recorder persistence, node attempt/iteration/sub-run audit, callback tracing and production checkpoint configuration: explicitly deferred; current ports and MemorySaver tests do not establish delivery.
- P4 historical snapshot loading, permanent dependency pinning, full kind/depth/cycle/mapping/timeout/reference-table/delete-impact semantics: explicitly deferred. I4 concerns the already approved current-DB host boundary, not those future features.
- A globally atomic multi-workflow DB snapshot during concurrent edits: not promised. Per-ID freshness and correct resolution composition still apply.
- P5–P8 endpoints, publication/memory/chat behavior, SSE/debug/snippets, Neo4j, assign/merge implementations, and exact business `max_cycles` accounting: excluded. The measured recursion budget is a safety bound, not a business counter.
- Arbitrary Python evaluation (decorator return values, called helper side effects, dynamic wildcard exports, dynamic return-key/type inference): no new static interpreter is required by Fix-01. Existing explicit AST binding checks and sandbox/runtime output guards remain the scoped boundary; the wildcard ruling is not being converted into a broader allowance for the I1/I2 defects.
- Remote deployment topology, network filesystem crash durability, real-target reset and live cross-process cache restart: no authorization/evidence for execution here; the tool and runbook boundaries were reviewed, not deployed.
- Full independent origin attribution for 373 SQLite warnings and local applicability/fixed-version selection for the multidict leak: bounded evidence is insufficient; retained as M1/M2 rather than silently dismissed.
- An all-host logging-format/redaction guarantee and full security re-audit of unchanged sandbox/HTTP/provider implementations: beyond this change review. Inspected retained integration guards and the exact standalone formatter change; no weakening was found in those paths.
- Unchanged legacy registry/source-document signature shorthand, legacy offline sync helpers, and pre-existing synchronous run-history listing routes: no new interface redesign/removal/whole-host async conversion requested. Active DB-definition routes and the new sync worker boundary were reviewed.

## Final assessment

The main DB lifecycle, structured graph recipe, loop isolation, measured budgets, and maintenance boundaries are well implemented and supported by meaningful tests. The five remaining issues are reproducible failures of their final composition or explicit authoritative-data requirements. **Resolve I1–I5 in the combined correction wave and perform the planned scoped re-review before final approval.** M1/M2 may remain explicit owned follow-ups. No Critical issue was established.

---

<a id="scoped-re-review"></a>

# Fix-01 scoped final correction re-review

| Original finding | Verdict | Implementation evidence at reviewed HEAD |
| --- | --- | --- |
| I1 — output-root reference timing | **ADDRESSED** | `app/workflow/validation.py:989–998` resolves the unique terminal provider and applies the existing visibility rules after schema/type checks. |
| I2 — inconsistent Boolean normalization | **ADDRESSED** | `app/workflow/loop_config.py:14,42`; `state.py:114,147`; `graph_builder.py:724,732`; `validation.py:837` share the unchanged non-strict model. |
| I3 — stale provider-owned projection | **ADDRESSED** | `app/workflow/graph_builder.py:491–495`; `app/workflow/state.py:39–58` replace the provider's complete owned contribution while preserving other providers. |
| I4 — refreshed tree differs from executed tree | **ADDRESSED** | `app/services/agents/workflow_bridge.py:95–112`; `app/workflow/registry.py:432–444,458–480` bind detached selections to the invocation and prevent stale publication. |
| I5 — malformed falsey JSON normalization | **ADDRESSED** | `app/workflow/store.py:388–408,418–432`; `scripts/reset_workflow_history.py:121–129` faithfully validate stored values and share sanitized reconstruction. |

Date: 2026-09-25. Reviewed correction range: **`f3704b4..843aa78`**, exact HEAD **`843aa787b99fd36f8135911e26bca0cfac1c6bf2`**. Production/test correction is commit `14a857d`; `843aa78` changes only acceptance documentation. This is the requested single scoped re-review of I1–I5 and their correction diff, not a second whole-branch review. The original broad review remains `final-review.md` for `1725133..f3704b4`.

## Per-finding verification

### I1 — ADDRESSED

The output alias retains declared field/depth/black-box/type checks and the original reference site. Provider discovery uses `_terminal_nodes` and `effective_outputs`, matching V-23 projection ownership. A unique provider goes through `_check_visibility`, so node timing, loop ownership and dispatch-cycle guarantees cannot be bypassed by spelling the reference `output.<key>`. Missing or ambiguous ownership remains with the existing output-contract diagnostic instead of adding duplicate generic issues. No new public reference policy was introduced.

Inspected `tests/unit/workflow/test_final_fix01.py:22–99`: self, future, sibling, optional-path and cycle cases assert precise codes and DSL locations; the successful compiled positive reads an already projected output in both the provider's outgoing condition and a downstream node. Inspected `tests/unit/workflow/test_api.py:2053–2062`: each invalid case goes through real PUT and asserts no current row or version snapshot. This addresses the original defect without a blanket ban on output references.

### I2 — ADDRESSED

The frozen `LoopConfig` fields, defaults, aliases, validators and `extra="forbid"` configuration are unchanged. The old node-module import exports the identical class from the new pure module. State allocation, body partition, initial-state allocation and pre-body reference phase now consume parsed facts; budget and runtime consume that same class. The helper catches Pydantic validation failures only so the existing validation gate can produce structured issues. Source search found no remaining raw Boolean interpretation of these loop knobs in the engine. The contract clarification reflects this narrow data-model ownership change without widening public signatures or imposing strict booleans.

Inspected `test_loop_boolean_coercions_compile_and_execute`, `test_loop_precheck_uses_normalized_phase`, `test_loop_invalid_bool_is_structured`, and `test_loop_public_model_remains_the_shared_parser` in `tests/unit/workflow/test_final_fix01.py:102–178,330–333`. These exercise the real compiler/runtime across true/false booleans, 0/1 numeric forms, canonical strings/capitalization and bytes. False-like prechecks complete a round with a cursor reference; true-like prechecks reject that reference and execute a valid zero-round alternative. Invalid shapes retain the precise existing issue path.

### I3 — ADDRESSED

The projection update carries the complete owned key set and present values in a private JSON-native list. The reducer first removes only those owned keys, then applies present values, leaving distinct providers untouched. Ordinary bootstrap dictionary updates remain supported. Stored/final public `output` remains a dictionary; no tombstone, missing-to-None substitution, new DSL field, whole-output LastValue, additional graph node or budget change was added. Unique-provider validation supplies the ownership invariant needed for distinct writes to coexist.

Inspected the four cyclic omission/empty-output cases at `tests/unit/workflow/test_final_fix01.py:201–248`, with and without a parallel terminal. They checkpoint after the initial value and verify node output, final workflow output and saved state after resume. More importantly, `test_projection_pending_clear_survives_failed_peer_resume` at `:251–327` persists real MemorySaver pending writes before the peer fails, verifies the serialized clear is `[['value'], {}]` while the prior checkpoint still has `value: 7`, and resumes to only the peer's retained field without rerunning the completed clearing producer. This is actual pending-write deserialization/replay evidence, not just inspection of a final snapshot. The final dynamic state model also validates and dumps an ordinary output dictionary.

### I4 — ADDRESSED

The host records every root/intermediate/child definition it actually refreshed, including missing children as `None`. Its private scope deep-copies selections and is registry-specific. Actual `_resolve` consults that selection rather than the concurrently changing current store; missing or unselected entries fail rather than falling back to global cache. Cache reuse requires equal selected content, and a superseded selection is not republished over the current definition. Scope tokens reset in `finally`. Existing metadata coordination ends before graph invocation; the correction adds no invocation-wide lock, DB dependency in the engine or public port change.

Inspected `tests/unit/agents/test_workflow_bridge.py:54–126`: root and intermediate replacement, each with stale/absent/deleted new-child cache, executes the refreshed old tree, preserves concurrent version 2, and refreshes the new tree on the next request with fresh success or proper missing failure. The tests substitute only the DB refresh boundary; graph building, registry and nested execution are real. Inspected `:129–242`: registry isolation, nested scope restoration, exceptional cleanup, no unselected-cache fallback, actual parallel Send propagation, and two simultaneous graph invocations synchronized inside execution. Existing PostgreSQL integration evidence continues to cover separate Sessions and current child update/deletion/active runs.

R37 is respected. `SubWorkflowNode.execute` still calls the frozen three-argument runner at `app/workflow/nodes/subworkflow_node.py:98`; it does not forward `config.version`. Host execution has no version parameter. No speculative historical descendant resolver, on-demand fallback or test-only forwarding adapter remains in the correction diff. Direct registry cached-version behavior remains in `_resolve` and is covered by the unchanged `tests/unit/workflow/test_registry.py:184–205`, as well as the scoped cached-version control. This closes the current-tree race without claiming P4 historical descendant delivery or a globally atomic dependency snapshot.

### I5 — ADDRESSED

All seven affected parent and three node list/dict JSON fields now reach DSL validation exactly as stored. Wrong-type falsey JSON can no longer become a legal empty value. The shared loader rebuilds Pydantic errors using field locations, generic messages and `input=None`, discards original validator context, hides input, and suppresses the original exception chain for formatted diagnostics. Reset uses that loader and its field locators, removing the divergent normalization/shape path. Valid empties retain their declared meanings; outage classification and mirror behavior are unchanged.

Inspected `tests/integration/workflow/test_sync_api.py:328–443`: 50 real guarded PostgreSQL corruption cases span the ten fields and five wrong falsey shapes each. Each asserts loader failure, bootstrap isolation with a healthy peer, current registry eviction, GET `500/DEFINITION_INVALID`, sync per-item failure with batch `ok=false`, and no overwrite of the existing mirror. The valid-empty control covers load/bootstrap/GET/sync. The nonempty marker case checks `str(ValidationError)`, `.errors()`, formatted chained traceback, actual structlog exception formatting and API/sync responses. Sanitization is implemented at the shared source, not only in an API wrapper. No new direct database experiment was needed for this re-review.

## New Breakage

**None found in the scoped correction diff. New findings: Critical 0, Important 0, Minor 0.**

Inspected the new private adapters' immediate callers and invariants: projection reducer initialization and checkpoint representation; LoopConfig import identity and dependency direction; selection scope nesting/cache publication/concurrent execution; shared loader/reset errors. Existing public signatures remain intact. The correction does not change the finite W+1/B+1 recipe, graph topology, sandbox/SSRF/provider guards, synchronization protocol or authorized reset deletion set. This statement is scoped to the reviewed correction and its direct effects, not a claim that every untouched future feature has been re-audited.

## Out-of-Scope Observations

- **M1 remains open, nonblocking maintenance:** the latest full-unit log contains **356 SQLite `ResourceWarning: unclosed database in` records**, replacing the earlier review's count of 373. Clean workflow/integration runs and a lower count do not prove cleanup or full origin attribution. Owning-fixture attribution/disposal remains required follow-up; no suppression was added.
- **M2 remains open, nonblocking maintenance:** the pre-existing yanked `multidict==6.3.0` lock and upstream memory-leak reason remain documented. This correction does not establish local leak applicability or select a fixed version; no unrelated dependency upgrade occurred.
- The original review's declined scopes remain declined: P3 production audit/checkpoint wiring, P4 historical loading/DSL version forwarding/permanent pins and broader nested semantics, P5–P8, exact business max-cycle counting, global cross-workflow DB snapshots, arbitrary Python static interpretation, real deployment/reset/filesystem durability, all-host logging/security guarantees, and unrelated legacy API/helper redesign. R36 was withdrawn; R37 preserves the current-tree boundary and direct cached-version API. None of these deferred items is being presented as newly delivered.
- Controller-owned durable report/status archival follows this review. No additional code correction or broad review is requested by these observations.

## Checks and Evidence

- Read `final-re-review-brief.md`, `final-fix-brief.md`, `final-fix-report.md`, the original five findings and declined scopes, global constraints, and the relevant approved contract clarification. Indexed the supplied correction package by file/hunk and inspected the complete production correction plus every added regression and their immediate source context. Checked the documentation-only final commit and exact current HEAD; working tree was clean before writing this report.
- Inspected saved final post-freeze outputs rather than rerunning suites: workflow unit **1666 passed in 22.44s** (`/private/tmp/final-fix-final-workflow.log`); full project unit **2615 passed, 228 deselected, 356 warnings in 67.10s** (`...-fullunit.log`); workflow PostgreSQL integration **169 passed in 26.29s** (`...-integration.log`); lint/typecheck clean with **0 errors, 0 warnings, 0 informations** (`...-check.log`). These are the existing final runs, not new reviewer executions.
- Inspected `/private/tmp/final-fix-final-changed-coverage.json`: **89/89 added executable lines covered (100%)**, **23/24 changed-origin branch arcs (95.83%)**, including the moved pure model. This exceeds the agreed 80% requirement and does not substitute for the behavioral checks above.
- Inspected the saved public-signature/source-manifest result (`/private/tmp/final-fix-final-signatures.log`). The controller independently verified actual SHA-256 manifest, literal machine gates and source alignment; those gates were not regenerated here. The source diff itself preserves the model declaration and existing public arguments/returns. The final commit's only changed file is acceptance documentation, so it does not alter tested source.
- No suite/native experiment rerun, focused probe, database connection/reset, network/LLM request, dependency resolution, production/test edit, git mutation or subagent was used. The existing tests directly answer the correction-specific risks; no unresolved concrete question justified another execution. This report is the sole artifact written by the reviewer.

## Verdict

**All five original Important findings are addressed. No new Critical or Important breakage found.**

**Spec compliance: PASS for the approved Fix-01 correction scope, including R37. Code quality: APPROVED. Final review verdict: Ready to merge, with M1/M2 retained as explicit nonblocking maintenance follow-ups.**

The first broad review and this single scoped re-review together satisfy the requested review sequence. No merge, push, deployment or real-target reset was performed or implied by this verdict.
