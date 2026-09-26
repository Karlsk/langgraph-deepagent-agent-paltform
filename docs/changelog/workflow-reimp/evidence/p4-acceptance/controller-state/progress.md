# SDD ledger — plan: docs/superpowers/plans/2026-09-26-workflow-p4-subworkflow-contract.md

用户于 2026-09-26 回复“确认”，批准提交 3f22711 的实际计划。当前 workflow-reimp checkout，用户明确选择在当前分支实施。无 worktree 创建。
基准：3f22711（生产源码相对 518c22b 未变）。2716 unit / lint / typecheck 基线见 docs/changelog/workflow-reimp/evidence/p4-baseline/。
权威：CONTRACT-v2.md v2.5.0 > P4 spec > 计划。rdp-imp 的冻结契约裁决及验收规则优先于 SDD 自主裁决/先清workspace的默认建议。重要缺陷不因修复轮次耗尽而标完成。
最终范围基准为本次 P4 3f22711，不使用 main merge-base 把已独立验收 P1–P3 再审一遍。

## Plan preflight — shared interfaces/files

| Tasks | Producer / consumer | Check |
|---|---|---|
| 1/2 | rules.Config → store引用服务 | 同一模型重导出；mapping 必填兼容构造需调整 |
| 1/3 | 四规则/版本路径 → validation | 保持原公开签名；私有路径提供停止边界供生成issues |
| 1/4 | 严格Config → runtime | runtime 缺pin守卫由Task4开启，非Task1提前越界 |
| 1/5 | rules模块 → deadline私有函数 | 公共纯规则不读取期限；私有控制上下文与数据规则分区 |
| 1/6 | p4 fixtures / rules → 联测 | 复用真实数据构造，不复制业务规则 |
| 1/7 | signatures / tests → 验收 | 配置准确字段/默认值进入签名与覆盖率核对 |
| 2/3 | reference DTO/services → 事务入口 | helpers不commit；写协调由Task3原入口承担 |
| 2/4 | _load_version_definition → host bridge | 明确只读指定快照，不回退current/cache |
| 2/5 | PG fixtures → deadline audit | 自己的测试实例，Session不能传入并行节点 |
| 2/6 | migration / refs → 联测 | 迁移保留数据，坏/空投影不导致误放行 |
| 2/7 | owned PG / logs → 正式验收 | 记录资源完整ID；归档早于清理 |
| 3/4 | persisted normalized pin / outputs → execute | 校验和持久化同副本语义；host选定快照是运行事实 |
| 3/5 | 保存timeout/depth → runtime | 期限从调用开始；maxdepth双端同配置 |
| 3/6 | API/schema/locks → 联测 | 精确响应和多连接竞争，不将最新ID互指当实际cycle |
| 3/7 | writes / config files → coverage | core/config实际新增行也必须统计 |
| 4/5 | _ACTIVE_DEFINITION / runner → deadline | Task4选版解析必须在Task5移入deadline_scope后，包含compile耗时 |
| 4/6 | selection/cache/CLI → 联测 | 同ID多版本、冷cache、删除重建、四loop组合 |
| 4/7 | public signatures / bridge → 验收 | runner三参数保持；静态DB依赖边界 |
| 5/6 | timeout / audit → 联测 | 不返回假finished；已启动工作真实结束后finish_run |
| 5/7 | runtime boundary / scope → 验收 | 非强杀、非features.timeout，保留限制 |
| 6/7 | whole-change review → formal verification | 单一有效最终复核；证据归档后才验收/清理 |

## Plan preflight — each task

| Task | Internal consistency |
|---|---|
| 1 | 新模型移至rules并重导出；fixture构造显式mapping；不提前启用runtime缺pin检查 |
| 2 | PG服务测试rollback证明不自行commit；影响面用权威定义复核；迁移仅新表 |
| 3 | 单ID→全局xact锁固定顺序；锁内raw读取不拿其他ID锁；schema和API一起接入避免漏窗口 |
| 4 | explicitloaded版本独立于compiledcache；公开registry接口不改；CLI重复冲突行为有测试 |
| 5 | 私有_monotonic避免全局时钟patch；并行真实完成需要实测，不假定future超时就是终止 |
| 6 | 已有成功行为不删除代码制造RED；完整变更最终代码复核一次 |
| 7 | 所有实际改动模块进coverage；归档/验收/收口在清理和分支交付前 |

## Tasks

- [x] Task 1: rules/config — complete
- [x] Task 2: reference storage — complete
- [x] Task 3: save transaction/validation — complete
- [x] Task 4: pinned execution — complete
- [x] Task 5: deadline — complete
- [x] Task 6: joint regressions/final review — complete
- [ ] Task 7: formal verification/closure — running

## Active work

Task 1 base: 3f22711
Task 1 implementer: /root/p4_t1 (gpt-6-sol high); running.
Owned PostgreSQL: database-resource.json; credentials database-environment.sh (never archive credentials). Initial schema target u7c3a9e4b2d1; other containers untouched.

Task 1 baseline follow-up: full workflow integration attempted on stable Task 1 code before Task 2, 238 passed / 15 failed / 16 errors (p4-pg-baseline.log). Investigation: 14 missing-inputs_mapping fixture failures in test_fix01_persistence.py/test_p3_langfuse_offline.py; 1 failure + 16 setup errors from temporary URL driver spelling postgresql:// vs the preexisting exact reset guard postgresql+psycopg2://. Controller corrected only secret scratch environment driver, endpoint/password unchanged. Original Task 1 worker owns two minimal integration-fixture updates and rerun. No production change or weakened guard.

Task 1 implementation: 60467b9 + 0072555; 2746 unit / 269 integration passed, rules coverage 93%, lint/typecheck/format green. Read full task-1-report.md and relevant raw logs. Independent reviewer /root/p4_t1_review (gpt-6-sol high) reviewing 3f22711..0072555 package; no task completion claim yet.
P4 PostgreSQL baseline before Task 2: task1-integration.log, stable code 0072555 (only final fixture changes since unit run). 269 passed in 55.91s. Earlier failure retained in p4-pg-baseline.log; temporary URL driver corrected, test assertions and database guard unchanged.

Task 1 review: spec issues / quality needs fixes, one Important: unknown-key test omitted required mapping and could pass for the wrong reason (test_subworkflow_node.py:181). Controller inspected lines171–188 and confirmed. Fix round1/5 dispatched to original p4_t1 at0072555; targeted test file/lint/typecheck only. Review ⚠️ save normalization and runtime pin enforcement are planned Tasks3/4, not missing Task1 outputs; retained as downstream acceptance obligations.

Task 1: fix round 1/5 (1 addressed, 0 open — extra-key test isolates its requirement; commits 0072555..3050de8). Scoped independent review approved, no new breakage.
Task 1: complete (commits 3f22711..3050de8, review clean)
Task 2 base: 3050de8. Ready to dispatch; owned PG baseline269passed; parent evidence-only docs pending commit.

Task 2 implementer: /root/p4_t2 (gpt-6-sol high); running.

Task2 necessary harness adaptation authorized: full integration253passed/1failed/19errors after new migration; old timestamp/P3 migration fixtures hard-code prior head. Controller inspected exact revision whitelist/restore logic and asked worker to add only approved v8 revision to explicit order, enter historical test baseline and restore incoming revision in finally, preserving endpoint/live guards and all data assertions. Verify remaining failure root cause, then whole integration rerun. Files added to Task2 scope: test_workflow_timestamp_migration.py and test_p3_meta_migration.py. Plan file-table revision identity omitted by brief extractor was supplied and added to brief; worker safely downgrades owned DB before replacing transient migration ID, restores approved v8d4b0f5c3e2. No deployed DB affected.

Task2 implementation at496f70f: full unit2746, workflow integration273, static gates green; independent reviewer /root/p4_t2_review examining all production/test changes against3050de8. Full package retained; task-2-code-review.diff omits only controller Task1 evidence docs from b45c02b. Implementation report read fully. Task3 handoff obligation: explicit safe strategy for existing-current reference projection rebuild per CONTRACT1176–1179; no historical pin mutation, no empty-projection delete bypass. Migration intentionally creates only schema; do not claim projection backfill already delivered.

Task 2: complete (commits 3050de8..496f70f, review clean)
Task 2: minor (deferred to Task3): test missing snapshot, body ID/version mismatch, and unpinned historical node individually (task-2-review.md).
Task2 review environment question resolved: parent provisioned the SAME plan-owned codex-workflow-p4-db before dispatch, explicit task2 dispatch/database-handoff.md instructed reuse; resource ownership and identity are recorded. No external container reuse/exception. Task3 integration and existing-projection rebuilding remain obligations, not claims of Task2 completion.

Task3 base: 3ef398b (includes archived Task2 evidence, no later concurrent controller commits planned).
Task3 implementer: /root/p4_t3 (gpt-6-astra high), running; architecture model selected for pure-validator/persistence/API coordination and cross-ID lock correctness. Read task-3-brief.md + task-3-handoff.md. Tasks4/5 runtime implementation explicitly separate. No frozen-contract changes authorized beyond v2.5.0.

Task3 pure validation RED:25failed +2 initially-green regressions (worker update; raw logs pending report).
Ruling: existing-current reference projections will be rebuilt by the existing host startup worker, per current parent under own ID lock → global dependency transaction lock; only projection rows change, never versions/history/pins. Malformed/unpinned parents are isolated with secret-safe diagnostics and deletion remains authoritative/fail-closed — this satisfies CONTRACT §4.17's rebuild obligation without migration backfill against mutable application models or new public APIs — cost if wrong: added startup DB work/latency; ensure idempotence, failure isolation and coordination tests before acceptance. Necessary host bridge initialization edits belong to Task3, followed sequentially by Task4 runtime edits.

User resumed after usage interruption with “continue”; Task3 original agent resumed against preserved dirty code, HEAD3ef398b. Parent read-only verified exact owned Docker ID/label/running; no resource mutations.
Ruling: retain three existing P3 legacy-chat runtime audit regressions using an explicitly named test-only historical seed, initially writing coherent current structured rows/body/hash/snapshot through low-level persistence; do not save task then mutate only current.kind, which would invent same-version inconsistency — new save validation must continue rejecting legacy chat inputs, while P5 owns chat input semantics redesign — cost if wrong: these fixtures bypass the new save gate by design and cannot prove new-save support, so label them legacy compatibility and keep separate P4 save422 evidence. Never mutate an existing historical snapshot or relax production validation/audit assertions.

Task3 gate progress: coverage-enabled full unit2782passed/351deselected with371 ResourceWarnings, workflow integration292passed, lint/typecheckgreen; no final completion until report/commit/review. Warning triage: worker reproduced two untouched agent fixtures in read-only archive3ef398b (21passed/12warnings), then only temporary-copy engine.dispose changes made identical experiment21passed/zero warnings. Current touched API+newvalidator withcoverage/-W error::ResourceWarning234passed/zero warnings. Do not claim all371warnings individually attributed; record proven pre-existing fixture leak outside P4, preserve raw logs. Baseline copy at /private/tmp/p4-task3-warning-baseline is Task3-owned temporary resource for final cleanup (verify exact ownership before deletion).

Task3 self-review continued within approved scope: full historical snapshots now receive structural/node-contract checks (2 observedRED +2 initially-green cases added); 2786unit/292integration passed at that point. Subsequent observedRED corrected nested historical mapping diagnostics to point to current first-hop config rather than nonexistent root mapping key. Await final amended-snapshot gates/report/commit, then independent review; earlier coverage counts cannot be relabeled latest.

Task3 implementation committed da66132; report read in full. Final amended snapshot2786unit/292integration passed; static gates green; changed lines242/250=96.80%. Independent /root/p4_t3_review reviews3ef398b..da66132. Parent credential scan blocked initial archive because raw denied-connection traceback contained disposable PG password; archive copies mechanically redacted (manifest retained), raw affected logs chmod600/excluded; report statement corrected. No secret-bearing evidence was committed.

Task3 independent review: spec issues / quality needs fixes. Important I1 reproduced: historical parent check_contracts/check_refs reads stale subworkflow outputs before selected descendant output normalization, so invalid str→llm.messages can pass new parent save. Controller confirmed validation.py visit ordering; original p4_t3 receives fix round1/5 at da66132 with historical-invalid/valid/purity/API-zero-write regression requirements. No historical mutation or automatic historical pin allowed. Minor M1 retains bounded existing ResourceWarnings disclosure for final review/verification. Runtime pin/deadline ⚠️ belongs explicitly to Tasks4/5 and remains pending.

Task3 fix1 implementation4e71349: source-pure selected-output view for historical refs/contracts, true RED pure invalid-chain accepted and API200instead422 (earlier fixture OUTPUT_KEY_UNPROJECTED failures separately documented), API five-table/mirror zero-write evidence. Full unit2788; savePG16 +reference/migrationPG8; static gates green; fix executable8/8 covered. New independent p4_t3_fix1_review (gpt-6-sol high) reviewing only da66132..4e71349 and I1; reports/commands inspected, no completion claim until verdict.

Task 3: fix round 1/5 (1 addressed, 0 open — historical selected-output validation; commits da66132..4e71349). Scoped independent review passed, no new breakage. Runtime ⚠️ obligations transferred to Tasks4/5; M1 baseline warnings retained for final review.
Task 3: complete (commits 3ef398b..4e71349, review clean)

Task4 base: 3031ad6 (Task3 evidence archived after independent approval). Implementation changes begin after this baseline; no concurrent controller commits planned. Task4 worker will consume pinned snapshot / legacy-fixture / output-view handoff, not reopen approved scope. Task3 task archive scan clean; one raw denied-connection traceback mechanically redacted with manifest before commit.
Task4 implementer: /root/p4_t4 (gpt-6-astra high), running; architecture-level immutable run selection and concurrent registry semantics justify model. Parent owns task review after report; worker no subagents. Base3031ad6.

Task4 RED update:8 valid failures for old-version resolution, serial/parallel different pins, missing-pin acceptance, stale historical output contracts, active-run replacement, CLI ordering/conflicting duplicate versions.
Ruling: use an isolated compilation view to synchronize historical subworkflow output FieldDefs from actual selected pins, while retaining the exact selected immutable definition for audit snapshots — Task3 selected-output validation must match the runtime central output gate without rewriting history or expanding public interfaces — cost if wrong: extra copying/cache validity complexity; require fact immutability and cache-selection regressions, preserve raw selected-version audit provenance.

Archival follow-up before final cleanup: archive-task-evidence.py now includes task-prefixed .txt evidence (Task3 fix1 report references task3-fix1-redaction-manifest.txt, currently scratch only). Re-run Task3 archive after next task review and include this small evidence addition in the next controller docs commit, not during Task4 implementation.

Task4 progress: core8RED→GREEN; persistence2RED cold-root useslatest / warmcache hidescorruptsnapshot. Targeted registry/bridge/CLI/P3recorder59passed; PG64 initially60passed/4failed from missing explicit pin in oldloopfixtures, now corrected without weakening audit assertions. Worker begins full gates. Existing test_history_reset remains in approved fullworkflow integration using ONLY owned PG identity guards; this is isolated test reset behavior, not authorization for user dev/prod maintenance reset. Controller confirmed no external data/maintenance command allowed.

Task4 final report read:2806unit withcoverage/342baseline-categorywarnings; completeworkflowPG297 pre-final2contextfixes, finalrelatedPG27; focusedcoverage69 under ResourceWarning/UnraisableExceptionWarning-as-error clean; staticgreen; changed116/118=98.31%. Worker to record finalcommit/scan. Host behavioralbaseline probe occurred after core registry edits, temporarily restoring originalHEAD registry then finally restoring taskchanges; requested transparent chronology, not claiming allhost tests strictly preceded implementation. No redoing implementation to manufacture TDD chronology.

Task4 implementation2e847813, report and evidence inspected, clean production worktree; archive27files scan zero matches. Independent reviewer /root/p4_t4_review (gpt-6-astra high) reviewing3031ad6..2e847813 fulltask package plus specific context/cache/DB risks. Task4 remains uncompleted until independent verdict/fix loop. Parent created only untracked evidence aftercodecommit; no controller commits during review.

Task4 independent review identified reproducible Important: default_edges remains mutable ID-level compile state outside selected facts/cache identity. Old v1 cold compile takes v2 route, and public same-v1 registration inside parent recorder.start_run redirects already-selected run without any privatecache manipulation. Controller inspected register_workflow/_selected_versions/_resolve and confirmed missing edge identity. Await reviewer complete report then original worker fixround1; no Task5 dispatch until closed.

Task4 review complete: spec/quality CHANGES REQUESTED, ImportantI1 default_edges isolation. Original p4_t4 receives fixround1 at2e847813; two actual-route RED cases + version/run option capture/cache identity/atomic fact+options capture required, signatures and refresh semantics preserved. Task4 remains active.
Task 4: minor (deferred): host snapshot closure queries begin an AUTOBEGIN read transaction outside the root refresh lock and retain a pool connection through business execution; no Session cross-thread or held advisory lock, but additional contention with DbRunRecorder. Reviewer did not measure exhaustion/failure. Carry to Task6 final review and Task7 performance verification, do not silently drop or rollback arbitrary external Sessions.

Task4 fix1 progress: both actual-route RED→GREEN;112 focused registry/nesting/bridge/CLI tests pass. Added atomic publication-vs-selection test and nestedscope exceptional reset. Worker uses ExitStack to enter selected context within same metadata lock then releases lock before execution; perversion option facts+cache identity. Await full gates/report/commit, then scoped review.

Task4 fix1 committed6bcccc6, report read with2810unit/373baselinecategorywarnings,112focused,27PG/staticgreen, changed31/31covered. Independent scoped reviewer /root/p4_t4_fix1_review (gpt-6-sol high) reviewing2e847813..6bcccc6; caller-private shape plus rawcache tuple consumers/atomic capture highlighted. Final completion pending re-review.

Task 4: fix round 1/5 (1 addressed, 0 open — immutable default routes across versions and active runs; commits2e847813..6bcccc6). Scoped review passed, no new blocking issues.
Task 4: complete (commits3031ad6..6bcccc6, review clean; nonblocking connection observation retained for final review/verification)

Task5 base:e6b33d0 (reviewed Task4 production6bcccc6 plus durable evidence). Ready to dispatch deadline task; no concurrent controller commits planned. Existing root-inclusive depth and version/options selection must remain. Task3 deferredtxtmanifest is now durably archived as promised.
Task5 implementer:/root/p4_t5 (gpt-6-astra high), running; concurrency/deadline/audit boundaries justify architecture model. Worker no subagents, parent review afterreport. Deadline scope must precede resolution/compilation, actual started work returns before auditfinish. Installed BackgroundExecutor wait source observation passed as clue, required realgraph test still mandatory.

Task5 initialRED:16failed/1initialGREEN/2nonapplicable skipped (serial Send/finalize absent). Realparallel probe confirms blockedrunningwork keepsfuturepending/recorderunfinished and independentroot succeeds; afterrelease baseline wronglysuccess -> validRED. scopehelper absent expectedfailures retained. PGfirstsandboxdenial is environment, approvedsameendpoint escalation pending; noendpointchange. Finalreport must distinguish skips as matrix-nonapplicable and ensure allactualboundaries covered.

Task5 GREEN milestone:21deadlineunit (nonapplicableparamskipsremoved, addedgrandchild/sibling/serialparallel successor-zero behaviors);27PG deadline+P3registry+loop passed, blockedroot/child/node running until release thenfailed/outputempty/no successor. Staticgreen. One PGselection filename typo exit4 retained separately; correcttest_loop_audit.py run passed. Fullunitcoverage inprogress. Initialresolve-clock injection advanced during parent compile contract sync beforechildcall; refined to activeparent-start to test intended timing, report must distinguishfixturecorrection.

Task5 initialwholeunit2831passed/370baselinecategorywarnings and added48/48linecoverage before finalselfreviewloopboundary. Worker detected loop._audited_step writes successful terminal audit before graph_builder outer deadline wrapper can reject elapsedstep; controller inspected lines283–317 and confirmed ordering.
Ruling: permit a minimal Task5 file-scope extension into nodes/loop_node.py's existing _audited_step so deadline checks precede successful loop audit completion, contingent on a reproducing regression — required by approved TC-P4-03 true failure audit, since an outer compiler wrapper runs after the inner success write — cost if wrong: an extra deadline dependency in the loop audit template; preserve cursor/budget/public signatures and prove serial/parallel/P3 audit regressions on final source. No new user-facing behavior or frozen contract changes.

Task5 loopaudit selfreview confirmed effectiveRED2unit+2PG: serialcursor/parallelfinalize overdeadline aggregation still loop_end.errorNone/DBsuccess before inner checks. Minimal loop_node change1import+2checks in audittry. Focused37passed with ResourceWarning/PytestUnraisableExceptionWarning-as-errors; finalPGexit0. Finalwholeunit/static rerun for amendedsource underway. Previous2831/48linescoverage not relabeled as final.

Task5 implementation committed8828825; finalreport fullyread, sourcehasheschecked byworker;2833unit/372warnings,29PG,37focusedstrictwarnings,staticgreen,51/51addedstatements. Independent p4_t5_review (gpt-6-astra high) reviewing e6b33d0..8828825 withloopfileextensionRuling anddeadline/audit riskmap. Parent archived34artifacts aftercredentials scan0; auxiliary Python script saved.py.txt, rawenvexcluded. Task5 completion pendingreview. Broadwarnings not individually attributed despiteworkerfinalshorthand.

Task5 review found confirmed Important: _run_nested deadline scope exits before final output FieldDef filtering/deepcopy/envelope preparation; slow copy can cross timeout with no _DEADLINE and stillsuccess. Controller inspected registry422–471. Await fullreport, then original Task5 fix1; maintain alreadyfinishedchild audit truth when expiry occurs onlyduringparent-call return packaging, failparentcall/root and withholdsuccessoutput. No Task6 dispatch until closed.

Task5 fullreview complete: spec/quality needsfix, Critical0 Important1 Minor0. Originalp4_t5 fixround1 dispatched at8828825 with fullreportI1: completeenvelope preparation inside deadline, parentfailed/nooutput/nosuccessor/tokenreset, preserve pre-expiry childsuccess. Required wholeunit/static + relevantPG aftersourcechange, no newpublicstate/tracker. Reviewhash/evidence boundary checks accepted; historicalPG not rerunbyreviewer.

Task5 fix1 progress: effectiveunitRED1+PGRED1 for envelope deadline; minimalregistry existingif/log/return nowinside scope. Returnexpressionfullyevaluatedbefore contextmanager exitcheck; no completedchildaudits rewritten. Focused38strictwarnings +PG30 +staticgreen. Wholeunitcoveragefinalrunning. Awaitcommit/reportthenlimitedreview.

Task5 fix1 committed154c662; report fullyread:2834unit/361warnings,30PG,38strictfocused,static/signaturesgreen,5/5diffexecutable statements (reindentedexistingbody, notfive newbehaviors). Independent p4_t5_fix1_review (gpt-6-sol high) reviews8828825..154c662. Parent archive includes helper scripts as.py.txt and reviewreport; credentials scan zero matches. Completionpendinglimitedreview.

Task 5: fix round 1/5 (1 addressed, 0 open — envelope preparation stays inside deadline scope; commits 8828825..154c662). Scoped independent review PASS; report read fully.
Task 5: complete (commits e6b33d0..154c662, review clean). Final source full unit2834, PG30, strict focused38, static gates green. Archive50files, zero credential matches.

Task6 base68026b6; implementer /root/p4_t6 (gpt-6-sol high) dispatched. Priority bounded-pool audit starvation regression; original Task4 owner retains production fix ownership if demonstrated.

Task6 bounded-pool PG regression proves Task4 deferred observation is a real gap: business succeeds but DbRunRecorder start/finish cannot acquire pool_size1/max_overflow0 connection and no root audit persists. Original /root/p4_t4 resumed for focused fix round2; /root/p4_t6 paused source edits and PG, may do read-only preparation. Not a frozen-contract change; preserve caller transaction ownership and release all owned reads/locks before business.

Ruling: materialize the current root and its pinned snapshot closure within the existing same-root _workflow_lock ownership boundary, then exit before registry business execution — bounded-pool PG evidence proves the extra implicit snapshot read otherwise starves DbRunRecorder; reuse existing caller-write/explicit/external transaction guards rather than ad hoc rollback — cost if wrong: snapshot reads hold the root lock slightly longer and incorrect scope could serialize business or discard caller state; require bounded-pool audit, transaction preservation and pre-business release regressions.

Task4 fixround2 implementation0ad32cf: bridge-owned root+closure scope closes before business, bounded PG RED→GREEN, unit2835/PG36/lint/typecheck/5of5changedlines. Reviewer /root/p4_t4_fix2_review reviewing68026b6..0ad32cf; Task6 paused pending outcome.

Task 4: fix round 2/5 (1 addressed, 0 open — bounded-pool audit starvation; commits68026b6..0ad32cf). Independent scoped spec/quality PASS. Task4 complete remains valid with this new fix; deferred connection observation closed, exact54artifact archive credentialscan zero. Task6 may resume after docs commit.

Task6 resumed /root/p4_t6 after clean fix2 review; test-only continuation base437e2e6. Task4fix remains part of whole P4 base3f22711 review.

Task6 implementation1cc0c97: test-only twofiles, fullunit2838/fullworkflowPG316/signatures3/focusedPG8/lint/typecheck. Read report fully; reviewer /root/p4_t6_review reviewing437e2e6..1cc0c97. Source range includes earlier owned fix independently reviewed0ad32cf via full final P4 package. Initial exploratory greens were toolonly; finalsource logs durable.

Task6 review1cc0c97 spec issues/qualityneedsfixes: I1 successful empty-output acceptance absent; I2 audit fault has no invocation or missing-row proof; I3 dataclass default_factory absent from inventory. Report read fully. Fixround1 to original /root/p4_t6, two testfiles only, firstGREEN valid for existingbehavior. Do not drop required testcase; publiccontract unchanged.

Ruling: test successful empty runtime outputs using a valid optional output field, with a prior value followed by {} and no stale channel/audit value; do not create a task with an empty declared output contract — CONTRACT §4.7 Fix-01 decision15 explicitly freezes optional-value→{} replacement, while the existing task save gate requires nonempty declared outputs; reviewer I1 wording must not create an invalid fixture — cost if wrong: this does not claim support for saving empty task contracts, which remains rejected; preserve that boundary and review the actual overwrite assertions.

Task6 fixround1 implementation9343eb4 (two testfiles), originalI1-I3 addressed by claimed testassertions; read fullfix report. FocusedPG9/signature3/unit2838/staticgreen. Reviewer /root/p4_t6_fix1_review examines1cc0c97..9343eb4 with documented optional-output interpretation.

Task 6: fix round 1/5 (3 addressed, 0 open — empty result overwrite, proven audit fault, default factory; commits1cc0c97..9343eb4). Scoped spec/qualityPASS, report read fully. Task6 implementation/taskreview complete; taskincludes single whole-P4 review still pending before formalTask7.

Single whole-P4 review dispatched /root/p4_final_review (gpt-6-astra high), base3f22711..744e222. Full10MBpackage retained, sourcecompanion492KB excludesonly evidencearchives. SixRulings inledger and durabledecisionfiles; no open taskreviewfinding. Formal environmentinventory prepared task-7-environment.json (credentialfree), not an acceptance result.

Whole-P4 review complete3f22711..744e222, report docs/changelog/workflow-reimp/p4-final-review.md read fully. Critical0/Important0/MinorM1: direct shared config accepts illegal workflow IDs rejected by save, offline execution demonstrated. Will fix before acceptance despite Minor label; no contract change. Single finalfixwave covers M1 only. SixRulings accepted. Declined-to-judge items1–7 accepted as scoped: mapping-only child payload remains; P5 wholeworkflowgate/port redesign excluded; explicitP6/P8 exclusions; warningpopulation bounded; Task7 obligations retained; no unrelatedP1-P3 reopen. No actual demonstrated P4 failure discarded by these scope dispositions.

Finalfixbase9c645d2 (whole-review744e222 plus reportonlycommit); worker /root/p4_final_fix gpt-6-sol high, onewaveM1sharedIDvalidation. Fullbroadreview will not repeat; scopedreview thenTask7.

Single finalfix cf6032d: M1 shared ID whitelist, validation redundantcheck removed, sixfiles; effectiveRED6, focused140/fullunit2847/PG4/staticgreen. Read report. Reviewer /root/p4_final_fix_review scoped9c645d2..cf6032d; no new broadreview. Asked worker append exactfocusedcommands/status and disclose overwritten harnesssyntax-error logs; doesnotinvalidate finalpassingresults.

Single finalfix review M1 ADDRESSED/PASS atcf6032d, no newregression; report readfully and finalfixlogs/archive credentialscanclean. Initial syntax-error unit/lint logs overwritten by corrected runs (exit2/2), disclosed in report; genuine6RED retained and finalgates valid.
Task 6: complete (whole review3f22711..744e222; singlefix9c645d2..cf6032d; all findings closed). Task7 formal verification next; final production/testsourcecf6032d.

Task7 independentverifier /root/p4_verification (gpt-6-sol high) dispatched finalsourcecf6032d/currented1fb4c. No production/test edits; controllerdefers tracked status/doc edits until acceptanceproof. Seven dimensions/freshfullunit+workflowPG/changedline&newfilecoverage/finiteofflineperformance required.

Task7 interim: finalunit2847/379deselected/373warnings, fullworkflowPG320, compile/lint/typecheck/import/signatures/redlines pass; offlineperf done. Combinedcoverage624/649=96.15%, newrules137/142=96.48% but newmigration8/14=57.14% dueunmeasuredAlembicsubprocess. Controller requires closing per-newfile>=80% evidencegap via measured migrationregression; initialcoverage retained, no technicalPASSyet, no productionchange/fullsuite repeat needed.

Task7 measurement completed: migration subprocess coverage14/14, combined630/649=97.07%; actualhostPG two roots reach barrier concurrently, real recorder links correct. Controller then rejected the verifier invented frozen TYPE_CHECKING exception: CONTRACT §3/§4.12 forbid all internal imports in ports.py, but its line20 static registry.RunResult import predates P4. Verifier corrected overallFAIL/DoD7FAIL/DoD8NOT_RUN and preserved superseded runtime-only gate. User question pending A narrow explicit annotation exception with precise guard vs B result DTO layering redesign. No source/frozen-semantic change authorized yet. Independent docs updated to honest partial status, DoD1–6 checked,7–8 open. Resources retained until disposition and finalarchive/cleanup.

Final scheme B source/contract commit2dc51bc; independent scoped review PASS, M1 contract version header/log closed as v2.5.1. Formal verification-final.md DoD1–7 PASS, final added executable coverage650/669 97.16%, independent2850unit, worker320PG/loghashes, import/AST/typehints. Initial cf6032d failed report preserved. DoD8 awaits controller archive/link/resource cleanup. Ten >500KiB raw coverage artifacts losslessly gzipped with original+compressed hashes; unfiltered reviewdiff compressed package split into three ordered parts with reconstruction hashes. No branch merge/push/deploy.
