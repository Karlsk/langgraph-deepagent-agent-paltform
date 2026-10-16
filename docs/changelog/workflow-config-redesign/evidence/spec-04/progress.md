# SDD ledger — plan: docs/superpowers/plans/2026-10-15-workflow-config-redesign-spec-04.md

# Spec 04 实施账本

- 目标：[Spec04](../../spec-04-editor-orchestration.md)、[总设计](../../00-overall-design.md)、CONTRACT-v2§4.19–21及AGENTS.md；拟新增§4.22全文见[实施计划](../../../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-04.md)，用户2026-10-16批准。
- 工作区：本地workflow-reimp，基准35069cb997c0baa42744c18b8b36d384b5a0a690，初始干净；用户持续要求不使用worktree。
- 执行方式：继承Spec03已批准的当前会话实施，最后一次独立整段复核；不逐任务派实施者/复核者。计划批准前仅调查与文档准备。
- 产品未上线，当前schema_version="2"；无旧版兼容/转换/迁移。保留快照/hash/pin/审计/SSE/chat history/草稿。
- 前置：Spec01–03已实施；刚完成同源复验unit4452/FE1486、静态/构建通过，[基线日志/摘要](preflight/baseline.json)已持久保存。此前真实PG402/浏览器八场景仅作为已完成前置，不代替Spec04验收。Spec03原报告S03-18/19映射写反为已知文档Minor，不在本次暗改。
- 当前：Task1–9全部完成；最终产品源码f75a3dfa的独立复核、真实PG/十类浏览器及七维验收PASS；持久证据校验及任务自有资源/临时workspace清理完成。

## 确认与未决

| 决策 | 来源 | 状态 |
|---|---|---|
| 本地当前分支，不使用worktree；产品未上线 | 用户此前明确指令，持续有效 | 已确认 |
| 无默认出口，手动配置结束/Answer，否则保存校验不过 | 用户2026-10-15异步答复 | 已确认；Spec04已同步，不生成恒真兜底 |
| task使用现有正式output，chat沿现行Answer规则，不新增end/answer节点类型 | 总体设计/CONTRACT-v2§4.20、当前注册表和保存校验 | 沿用现行契约 |
| 九任务实施计划及拟新增§4.22 | 本次已形成的可审阅文档 | 用户2026-10-16确认，已批准 |

## 代码事实与工程安排

- useWorkflowDesignerV2已有definition/nodes/edges/baseline及revision，但updateDefinition不投影、output patch和移动可多次安装；收敛入口且保留三方合并。
- VueFlow使用apply-default=false，但仍对局部store应用位置变化；需实测拖拽生命周期后区分暂态位置与正式提交，不能直接删除维度/选择处理。
- 重复边当前使用v2-edge-index及originalIndex/originalEdges识别；重排和弹窗应捕获revision，歧义拒绝，不能按端点去重。
- 01的planNodeDeletion与03字段草稿可复用；保留原文不依赖组件挂载，活动注册不能卸载后留下过期布尔值。
- 当前task缺outputs为KIND_OUTPUTS_REQUIRED，流字段无正式provider为OUTPUT_BINDING_INVALID；chat缺Answer为ANSWER_OUTLET_MISSING。没有默认出口编辑API，用户已拒绝新增兜底设计。
- history纯内容与服务器元信息分离；保存正规化替换当前项。100个快照包含当前项，clean baseline独立，不扩大到100个past再另加present/future。
- Loop普通移动不改body；明确调整成员时先预览，确认才修改声明与布局。容器+成员多选需按key去重位移；后端完整校验继续为最终权威。

## 任务与验收映射

| 原任务 | 实现/测试位置 | 验收项 | 状态 | 证据位置 |
|---|---|---|---|---|
| E01 | 所有权表、§4.22、真实Flow事件探针 | S04-01/02/20前置 | PASS（原生浏览器属E10） | preflight、计划 |
| E02/E03 | editorDocument/documentEdits、designer/Canvas、v2Graph、片段/删除 | S04-01..03/20/21 | 原子编辑PASS，history属Task4 | task2 |
| E04 | 草稿controller、请求、保存/路由 | S04-04..06 | 自动回归PASS，最终验收待E10 | task3 |
| E05 | editorHistory、shortcuts、规范保存 | S04-20..24 | 自动回归PASS，原生浏览器待E10 | task4 |
| E06 | 添加预览、picker、issues/labels | S04-07..09 | 自动回归PASS，浏览器待E10 | task5 |
| E07 | branchEdits/BranchPanel、条件控件与实际图运行 | S04-11..14 | 自动回归PASS，浏览器待E10 | task6 |
| E08 | loopLayout/容器/成员预览、统一删除 | S04-15..18 | 自动回归PASS，浏览器待E10 | task7 |
| E09 | overlay/debug/审计实例与history隔离 | S04-10/19 | 自动回归PASS，浏览器待E10 | task8 |
| E10 | 独立复核、七维、PG、十浏览器场景、状态导航 | 全部DoD | PASS | final/verification-report.md |

## 下一步

按用户2026-10-16批准的计划Task1→9连续实施，不重复询问已确认的工作区/执行方式。重要未决契约变更仍须用户裁决；契约内工程选择记Ruling。验收前持久保存全部证据，再按归属清理本任务资源，不提前进入分支合并或推送。

## 实施记录（2026-10-16）

- 用户明确“确认，开始实施”；批准计划及§4.22，复用本地分支及当前会话执行方式。
- Pre-flight: Task2→3/4/5/6/7：commitDocument返回成功与revision，所有入口共享；无冲突。
- Pre-flight: Task3→4：草稿阻断/请求代次独立于内容history；保存规范安装保留past，接口一致。
- Pre-flight: Task4→5/6/7/8：原子安装形成单项，选择/预览/运行不提交；无冲突。
- Pre-flight: Task6→7：条件声明槽与Loop边界共用现行DSL；不引入fallback或隐含执行边。
- Pre-flight: Task1→4/7：实际Vue Flow事件配方需本任务证实，未证实前不写拖拽适配。

- Task 1: 4 probes passed (synthetic DOM mouse with measurement patches, not native browser). A continuous drag emitted 3 commits; Task4 RED retained as it.fails until adapter fix. Initial unit4452/FE1489/check/isolated build passed. Raw outputs: preflight/task1.
- Task 1: Ruling: build dist cleanup ENOTEMPTY -> task-owned outDir — same production build without shared artifact cleanup — risk: final build must use the same production settings.
- Task 1/2: Ruling: independent Task2 regression preparation proceeded during Task1 gates — Vue Flow prerequisite was already measured; commits select files per task — risk: mutable-source intermediate runs cannot serve as final snapshot evidence.
- Global: Ruling: reuse backend unit/static evidence for frontend-only tasks while backend/tests/locks remain unchanged — developer instruction prohibits redundant testing without relevant changes; final snapshot still runs all prescribed gates — risk: unrelated environment drift, checked again at final acceptance.
- Task2 RED: immediate projection, four invalid replacements, overlapping scalar conflict (actual assertion failures); helper first run was module assembly failure only, not behavioral RED. Single-node malformed ref falsely reports success: actual RED, fixed by returning commit result.
Task 1: complete (commits 35069cb..cb2e8d6, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- --maxWorkers=2 →    Duration  146.98s (transform 13.23s, setup 14.05s, collect 55.47s, tests 122.48s, environment 37.73s, prepare 11.44s))
- Task2: implemented and verified: full FE1501/150, targeted173/7, type-check/build pass; backend unchanged against Task1 unit4452/check evidence. Failed intermediate RPC timeout retained, subsequent full run had no unhandled errors. Awaiting local commit, then completion marker.
Task 2: complete (commits cb2e8d6..629d4de, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/workflow/editor-document.spec.ts tests/workflow/document-edits.spec.ts tests/workflow/v2-graph.spec.ts tests/composables/use-workflow-designer-v2.spec.ts tests/views/workflow-formal-output.spec.ts tests/views/workflow-designer-real-flow.spec.ts tests/composables/use-workflow-snippet.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  2.78s (transform 1.10s, setup 357ms, collect 2.13s, tests 1.07s, environment 518ms, prepare 267ms))

- Task3: full FE1506/151, targeted21/4, type-check/build pass. Actual RED: load overwrote later edit; old finally released current busy; clean failed save became dirty; missing active registration. Mounted same-owner content update also erased registration (RED), fixed by stable owner ID. Evidence task3/.
- Task1: Ruling: new Loop renderer and drag-cancellation probes run with their implementation in Tasks4/7 — those adapters do not exist at E01; installed underlying lifecycle/handles already characterized — risk: dependent canvas work cannot be accepted until those probes and native browser checks pass.
Task 3: complete (commits 629d4de..3eaef6e, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/composables/use-workflow-editor-drafts.spec.ts tests/views/workflow-field-drafts.spec.ts tests/views/workflow-designer-route-reuse.spec.ts tests/composables/use-workflow-designer-save.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  5.84s (transform 2.42s, setup 666ms, collect 5.58s, tests 1.74s, environment 1.54s, prepare 448ms))

- Task4: full FE1520/154, targeted35/6 and mixed-move19/2, production build/type-check pass. History cap100, isolated content, canonical pins/outputs, version8→undo→redo→version9 and publication refresh failure/retry passed. DOM d3 single/multi drag commits once; Escape/readonly cancels; mixed real/input/note one undo preserves opaque layout keys. Native input undo, platform keys and compositionstart blocking toolbar buttons passed. Invalid document load clears history; redo clean catalog uses canonical content+metadata stamp. Raw RED/GREEN and source hashes: task4/. Native browser remains Task9.
Task 4: complete (commits 3eaef6e..18ac843, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/composables/use-workflow-editor-history.spec.ts tests/workflow/editor-history.spec.ts tests/views/workflow-editor-history.spec.ts tests/workflow/spec04-flow-experiments.spec.ts tests/workflow-publish-v2.spec.ts tests/views/workflow-designer-real-flow.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  3.32s (transform 1.00s, setup 670ms, collect 2.39s, tests 1.39s, environment 717ms, prepare 252ms))

- Task5: full FE1536/156, targeted127/5 and final navigation/canvas37/3, type-check/build pass. Three add entries select/configure a fresh UUID; adjacent preview supports explicit safe connection, cancel, conditional/Loop add-only and revision rejection. Current issue targets highlight Prompt/Bound fields; invalid indices and stale document tokens rejected. Scalar/add/delete conflicts carry node leaf paths; old projections do not resurrect document-deleted nodes. Evidence task5/.
- Task5: Ruling: prior graph regression expected deleting a leaf even after the document changed that same leaf; revised its fixture to a truly independent deletion and added explicit overlapping-delete rejection — approved §4.22 requires retaining both sides on conflict — risk: concurrent edits now require explicit manual resolution instead of silently choosing the canvas.
Task 5: complete (commits 18ac843..09bf62f, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/views/workflow-editor-add.spec.ts tests/workflow/v2-issues.spec.ts tests/workflow/v2-graph.spec.ts tests/components/workflow-canvas.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  1.94s (transform 1.01s, setup 273ms, collect 1.48s, tests 489ms, environment 408ms, prepare 180ms))

- Task6: full unit4460, FE1544/158, make check and type-check/build pass. Actual graph reverse-order comparisons change selected target; existing no-match raises ConditionNotMatchedError. Six real preview/PUT cases reject missing task outputs/provider or chat Answer, leaving no saved asset. Source-slot reorder preserves duplicate declarations/other sources; stale edge modal rejected. No fallback/constant-true branch generation. Evidence task6/; initial mistyped pytest class selected zero tests and is retained as a command error, corrected 16/16 passed.
Task 6: complete (commits 09bf62f..6139d6f, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/workflow/branch-edits.spec.ts tests/views/workflow-branches.spec.ts tests/components/condition-edge-dialog.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  1.97s (transform 1.01s, setup 176ms, collect 2.20s, tests 234ms, environment 445ms, prepare 131ms))

- Task7: full FE1561/160, targeted35/4 + initial60/3, type-check/build pass. Real custom Loop renderer DOM/d3 drag commits once and outer handles retain Loop identity. Container+selected body move once, multi-loop/fallback/opaque layout tests pass; ordinary movement retains body; explicit entry/exit/form changes preview, confirm one history item, cancel restores projection. Shared/nested/output/crossing/fanout/cycle guards locate paths; incomplete topology remains a draft. No implicit execution edges or DSL parentNode fields. Existing keep/delete-member paths still shared. Native browser/actual serial-parallel execution remains E10. Evidence task7/.
Task 7: complete (commits 6139d6f..2657971, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/views/workflow-loop-containers.spec.ts tests/workflow/loop-layout.spec.ts tests/workflow/spec04-flow-experiments.spec.ts tests/views/workflow-designer-real-flow.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  4.14s (transform 1.88s, setup 338ms, collect 4.62s, tests 1.46s, environment 743ms, prepare 277ms))

- Task8: full FE1567/161, targeted25/6 + history/audit11/3, type-check/build pass. Temporary debug label/tab now accurate; run/execution/iteration/sub-run instances remain separate and persisted overlay displays its actual root version. Debug result, live events and completed audit reads leave document/history unchanged. Prior unmount suppression test already passed before guard change (characterization, not RED); new generation guard preserves lifecycle isolation. Evidence task8/.
Task 8: complete (commits 2657971..a24e6aa, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/node-network-guard.cjs npm --prefix agent-web run test -- tests/components/workflow-instance-labels.spec.ts tests/components/workflow-run-overlay.spec.ts tests/views/workflow-editor-history.spec.ts tests/views/workflow-p6-sse-cross-path.spec.ts tests/views/workflow-p6-node-debug-cross-path.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  3.31s (transform 985ms, setup 293ms, collect 2.29s, tests 329ms, environment 1.00s, prepare 232ms))

- Task9 preparation: one owned PG tmpfs container, exact identity/name/labels/15449 endpoint; migrated to w9e5c1a7f3d4. Retained-PG fixture permits suite04 while retaining all existing strict identity assertions. Initial empty random-port resource was verified and replaced, no unrelated container touched. Resource IDs/logs remain in plan workspace until final evidence persistence.

- Task9 final snapshot: f75a3dfa293c63e989deab85cab39f14d9e6b6b5. Unit4460/469deselected/219.72s, workflow94.225%; full PG402/125.45s; FE1576/164/58.68s, changed27 modules99.16% lines/new7 core97.11%; compileall/make check/vue-tsc/production build/frozen17/import/dependency gates exit0. Raw outputs and source digests persisted in final/. Backend source/test/lock/config bytes unchanged during final FE-only corrections; no stale frontend result reused.
- Final review: one fresh-context gpt-6-astra/high reviewer, base35069cb9..b67b6f13; necessary limited fix checks through f75a3dfa, no second whole-range dispatch. Declined to judge: empty.
- Final: fixed publish route busy ownership, stale import ownership, static config false ref, keyed declaration delete overlap, coordinate overlap, node declaration order — six actual RED→GREEN assertions, then full suite1576/1576.
- Final: fixed provenance regression introduced during the same concentrated fix pass — actual coordinator RED→GREEN; original6+new1 external reproductions7/7; same final full suite green.
- Final: Ruling: ordinary edge UUID grade changed from reviewer Minor to Important — users cannot identify endpoints in the ordinary list and S04-09 requires names/disambiguation; fixed with actual RED→GREEN — cost: display strings change, stable identity/DSL and advanced JSON retained.
- Final: fixed browser-discovered bottom context menu outside viewport — native bottom1152.5 at height1000 before fix, actual regression RED→GREEN; after fix bottom992 and resize1000x700 right992/bottom692. Final full suite1576/1576. No deferred Minor remains.
- Task9 real browser: all ten families PASS; actual native handle, mouse Loop/body moves, Control+Space multi-select/Delete/atomic undo/reload, output7/ref undo, explicit missing-provider save rejection, network500/retryv3, dirty guard, retained bad JSON, collision Loop/ref snippet, actual SSE truncation→cursor1 updates→completion, persistent runv2 versus currentv3. CompositionEvent is explicitly synthetic in real browser, not OS-native IME candidate input.
- Task9 PG: first run384pass/2fail/16error was private harness psycopg driver mismatch with existing psycopg2 fixture/observer. Corrected environment only,402/402. Read-only browser script initially used DTO execution_id as SQL column; corrected current id alias, then snapshot1..5/hash/pins and actual branch/loop/audit assertions PASS. Failed outputs retained; no product data or identity gates weakened.
- Task9 test correction: pre-existing stale edge test fabricated an import event without an opened/owned dialog; new ownership correctly rejects it. The test now captures the real coordinator to generate the intended late document update and retains stale edge rejection assertions. TS5097 fixture path copy error corrected before final green build; all failing logs retained.
- Task9 evidence: final/verification-report.md, commands.json, review.md, browser/, source-sha256.json and per-file manifest. One progress ledger; scratch remains until exact-byte preservation and resource ownership cleanup are verified.
Task 9: complete (commits a24e6aa..f75a3df, tests: uv run --no-sync python .superpowers/sdd/2026-10-15-workflow-config-redesign-spec-04/verify_final.py → public surface verified)

- Task9 closing: persistent evidence SHA256 and raw-log round trips verified; task9 completion log compared byte-for-byte before scratch deletion. Owned browser logged out/closed, viewport restored; API/Vite stopped; exact labelled tmpfs PG removed and all three ports released. Only this plan workspace removed; source/node_modules, durable evidence and sibling workspaces preserved.
- Finishing-a-development-branch: following the existing user decision, keep local workflow-reimp and commits; no worktree, push, merge or deployment. Deferred minors: none. All six Rulings and their costs are listed in final/verification-report.md and the user delivery.
