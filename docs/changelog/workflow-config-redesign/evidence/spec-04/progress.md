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

## S04-03 复验后修复（2026-10-16）

- 用户在独立验证发现两处 Major 后明确要求“修复”；继续本地 workflow-reimp，无 worktree。修复基准 e27477e6，初始工作区干净。
- 原 E02/E03/E10 的 S04-03 当前结论重新打开：旧画布删边会丢掉正文的新条件/标签；对象父字段已整值替换/删除后，旧画布嵌套修改会静默重建对象。冻结契约 §4.22 无需变化。
- 实施顺序：新增真实 pure helper/coordinator 行为回归并确认 RED → 分别修复删边重叠检查、父容器类型变化检查 → 专项及前端全量/type/build、后端规定门禁 → 限定本次修复的独立代码复核 → 七维适用证据与文档收口。
- 目标代码仅 agent-web/src/workflow/v2Graph.ts；回归 agent-web/tests/workflow/concurrent-graph-edits.spec.ts。失败须保留正文与待修图、revision 不推进、定位到 edges/<index> 或 nodes/<index>/inputs/payload；不改变正常独立修改合并及重复边身份规则。
- 证据暂存 /private/tmp/spec04-conflict-fix-gafk1sum，清理前持久保存到 evidence/spec-04/conflict-fix/；唯一账本仍为本文件。
- 当前：回归已加入，等待 RED；未宣布恢复验收。
- RED：新增13项回归实际9失败/4通过，失败均为预期的“未抛冲突/graphConflict=false”，不是加载错误；父对象guard后定向8通过/5未选中；再加删边guard后完整相关80/80通过。
- 修复：mergeChangedPaths 对变更中的对象先确认 current 仍是对象；删边解析当前身份后逐值对比再删除，重叠时携带当前文档索引。只新增两处私有guard，公共函数签名、正文成功路径与正常三方合并不变。
- Ruling: 复用此前PG402与十类浏览器中未受影响的正常路径证据，补充冲突使用本次真实coordinator测试 — 后端/DTO/依赖/配置逐字未改，777份原指纹中仅v2Graph变化且变更限两个失败guard — 成本：这不是本次完整浏览器重跑，不能据此声称已原生操作新的并发冲突；新冲突必须由本次回归直接证明。
- 前端最终快照1589/165、相关80/5、type-check/build/make check/compileall已通过；受影响27模块99.19%行，v2Graph94.77%行。后端全量仍在执行，独立限定复核进行中。
- 最终：后端4460/469 deselected/324 warnings，210.48s，workflow94.225%；前端1589/165，65.22s，27模块99.19%行；相关80、新增13、冻结17，全部通过；make check/compileall/vue-tsc/生产构建通过；隔离应用导入4.198s，最慢unit3.26s。
- 独立限定复核：fresh-context spec04_conflict_fix_review（gpt-6-astra/high），Critical/Important/Minor均无；自行执行52/52及6项内存探针，验证重排后的当前路径和独立sibling修改。Declined to judge为空；无延期Minor；未重启原阶段整段复核。
- rdp-verification补充验收PASS；S04-03两项Major与E02/E03/E10重新关闭，当前报告conflict-fix/verification-report.md。原final证据保持原字节，本次完整RED/green/门禁/coverage/源码指纹/复核持久保存conflict-fix/。
- 证据复用检查曾误用系统Python3.9，fastapi元数据不可读；改用项目uv Python3.13.11后验证通过，无产品修改。当前修复未触及真实DB/浏览器资源。
- 持久化核对：778份当前源码指纹、原final全部223份证据字节及修复文档链接通过；本次logs逐字解压比对后生成manifest。仅删除本次自有/private/tmp/spec04-conflict-fix-gafk1sum，未动此前验证目录、原final或用户数据。保留当前本地分支，按既有计划作单次修复提交；不推送/合并。

## Spec01–04 联合复验后补修（2026-10-16）

- 用户在联合复验后明确“修复”；基准ec6a42a4，本地workflow-reimp、初始干净，不使用worktree。范围：S03-18/19报告编号、联合覆盖建议及已证实不可达的旧编辑链；不更改冻结DSL/后端接口、不触碰业务数据。
- 实施：核对完整引用闭包后删除旧editor/图转换/state_schema控件及其专属测试，API与Node渲染仅保留当前契约；补现有有效API路径、沙箱协议和LLM回退行为测试；独占PG采集存储覆盖；完整门禁/限定独立复核/证据持久化/文档收口后当前分支commit。
- Ruling: 删除只被旧编辑链及其测试引用的完整闭包，而非给未使用组件补空测试 — 产品未上线、单一当前契约，无路由或产品消费者 — 成本：移除旧模块的内部导出；以类型检查、模块引用检查和现行编辑器全量回归防止误删。
- 补测是已有行为刻画；不为制造RED而改坏产品。当前真实不足80%的覆盖是基线，修复以相同范围的新覆盖与行为断言为依据。所有真实LLM/外网阻断；PG须独占资源身份门禁。
- 清理实际闭包：8个未被路由或当前页面引用的源模块（useWorkflowDesigner/useWorkflowGraph/useExecuteForm、s7Condition/workflowErrors、StateSchemaPanel/ExecuteInputFields/NodePortsFormV2）及8个专属测试/夹具；保留现行workflow全部行为测试。API只接受当前WorkflowDefinitionV2DTO，WorkflowNode只读data.node，删除仅旧链使用的nextNodeName。
- 新增API测试覆盖审计筛选wire键、run错误透传、统计时间窗及精确快照失败不回退；当前API测试夹具改为真实完整schema2。相关47/3与前端type-check通过。
- 已有行为补测139项通过：sandbox_worker98.82%、LLM service90.43%；协议成功/编译错误/运行错误/非dict/序列化错误/坏stdin/受限import/limit独立拒绝，临时模型参数与schema回退隔离、工具绑定保持、超时取消。首轮因pytest保留参数名request收集失败，改为payload；未冒充行为RED。新测试docstring门禁问题已纠正。
- 一次性PG：独占pml-spec04-final-pg-aa845c2b，ID9bf2efb5289088244f259529d1c2d354bf1bc78f6491af77b8727b7709814977，127.0.0.1:15449，tmpfs，无持久业务数据。严格fixture身份/迁移门禁后完整workflow集成402/402（136.05s）通过；store单PG覆盖86.72%，待最终unit合并，不伪装成unit覆盖。生产后端代码未改。
- 前端全量1453/158文件通过（73.55s）；相比1589减去140条已删除旧实现专属测试、增加4条有效API测试，现行编辑器测试未删。65个现存受影响模块99.38%行，全部模块≥80%；api/workflow与nodeCatalog均100%。make check零错误/警告，生产构建/类型通过。

- 最终：unit4474/469 deselected/332 warnings，220.82s，目标包94.65%、workflow94.82%；store unit72.13%/真实PG86.72%/原生执行数据合并91.31%，合并目标包95.96%。worker98.82%、LLM service90.43%。compileall/app.main隔离导入3.675s/15冻结签名+10DTO字段通过，最慢unit3.62s。
- 限定独立复核joint_cleanup_review（fresh-context gpt-6-astra/high）PASS，无Critical/Important/Minor；独立复跑后端27、前端40，通过；Declined to judge为空（限定代码范围，未将主代理全量/PG数字冒充独立执行）。
- rdp-verification七维补充验收PASS；原S03报告仅纠正编号并在manifest保留原hash/更正链，原Spec04 final/conflict-fix证据不改写。当前S04-06映射改为现行coordinator/历史/保存测试，原旧矩阵作为历史保留。
- 资源：独占PG精确ID/name/双标签/15449/tmpfs复核后已移除，端口可绑定；其他容器和业务数据未动。浏览器本轮未重跑，沿用未改正常路径历史证据，完整Vue Flow/画布/coordinator测试本轮重跑，不冒充原生浏览器新证据。
- 本次证据持久保存joint-closeout/，含原始失败/通过日志、unit/PG/combined覆盖和原生合并数据、当前源码指纹、删除清单、复核和验收映射；只清理本次自有临时目录，保留本地workflow-reimp作一次常规提交，无push/merge/deploy。
- 持久化最终核对：763份当前源码指纹、16条删除路径、123个文档链接通过；原S03更正后338份、原S04 final223份/conflict-fix26份证据均匹配manifest。所有本次日志逐字解压核对且确认无生成PG凭据后，仅删除/private/tmp/spec01-04-cleanup-jfwvovlp；此前联合验证目录保留。收口脚本曾误用系统Python导致UTF-8解析错误，改用项目Python后通过，无产品修改。
