### Spec Compliance

- ❌ Issues found：TC-P6-02-06 的请求隔离、临时 DTO/API、输入与结果展示基本符合 CONTRACT-v2 §4.16 / spec §6；但 Designer 将非草稿输入也视为草稿修改（I1），并引入恢复原 key 后仍锁定编辑器的边界（I2）。两项均须修复后再批准。
- ⚠️ CannotVerify：Task 7 实际 PG 隔离与零写入、真实后端生成 golden、完整实现范围复核及同快照七维验收仍待 controller 完成。当前合成 fixture 和前端通过结果不证明这些义务；参见 [task-6-review-context.md:3](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-6-review-context.md:3)。

### Strengths

- [useNodeDebug.ts:16](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/composables/useNodeDebug.ts:16)、[request.ts:116](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/utils/request.ts:116)：同步 generation/abort 与拦截器信号检查相互配合；迟到结果、401、422、网络错误，以及延迟 422 提示均有防护。prepare 和 execute 均显式禁 refresh/replay 是合理的局部选择：调试请求不进入会在 await 内部修改认证状态的 refresh 路径，其他请求未显式 opt out 时继续原认证策略。
- [workflow.ts:231](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/api/workflow.ts:231)、[useNodeDebug.ts:31](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/composables/useNodeDebug.ts:31)：客户端通过统一 request，执行等待窗口为预算加 15 秒；prepare 规范化副本与 execute 使用的 snapshot/hash 隔离，不走 PUT 或回写 Designer。
- [useNodeDebug.ts:10](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/composables/useNodeDebug.ts:10)、[v2Model.ts:8](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/workflow/v2Model.ts:8)、[v2NodeDebug.ts:3](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/workflow/v2NodeDebug.ts:3)：递归 JSON DTO 与可选 FieldDef.default 保留线协议中的 absence/null；prepared/result 只整体替换，shallowRef 不损失当前消费者所需的嵌套更新，并避免递归 Vue 类型展开。未发现需要修改 StateVar 或后端冻结接口的理由。
- [NodeDebugPanel.vue:24](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeDebugPanel.vue:24)、[NodeDebugPanel.vue:77](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeDebugPanel.vue:77)、[NodeDebugPanel.vue:115](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeDebugPanel.vue:115)：binding_path 合并使用最短实际引用的契约，必填/default/null、有限 JSON、严格 history role 与 context 校验清楚；后端 bindings/context 错误定位到本地输入，只有 definition 问题改变 Designer 选择。
- [NodeDebugPanel.vue:166](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeDebugPanel.vue:166)、[node-debug-panel.spec.ts:29](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/components/node-debug-panel.spec.ts:29)、[use-node-debug.spec.ts:86](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/composables/use-node-debug.spec.ts:86)：展示区区分业务失败、未收到、诊断部分输出及过程/投影省略；普通文本插值避免 HTML 注入，真实 Axios adapter/interceptor 和 mounted 组件测试覆盖重复提交、旧代次、storage 零写入及局部错误定位，超出纯 mock 状态断言。

### Issues

#### Critical (Must Fix)

- 无。

#### Important (Should Fix)

- **I1 — 非草稿控件会清空样例、结果并丢弃在途调试响应。** [WorkflowDesignerView.vue:72](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:72) 的捕获处理只排除 `[data-node-debug]`，而 [WorkflowDesignerView.vue:255](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:255) 将它挂在整个页面。实际嵌套的 [WorkflowActionsV2.vue:97](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowActionsV2.vue:97) 有独立 `publish-comment` 输入：准备并填写样例后输入一个发布备注字符，即会调用 `reset()`，清空样例、snapshot 和结果；执行中输入备注则 abort 接收，但服务端仍可能继续真实调用，结果无法补读。这不属于 DSL 草稿修改，也违背 review context 对其他控件独立性的明确要求。将捕获限定在真正的草稿编辑区域/显式事件来源，保留无效原文的同步失效；补 mounted Designer 测试证明发布备注输入不会重置 ready/finished，也不会 abort running，而真实草稿输入仍会立即 abort。当前 [workflow-designer-v2.spec.ts:440](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/views/workflow-designer-v2.spec.ts:440) 只测试草稿失效和 debug 样例例外，未覆盖该独立控件。
- **I2 — key 编辑撤销到原值后可能永久保留未提交标记。** [WorkflowDesignerView.vue:77](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:77) 对每次 key `input` 都将 `nodeKeyDraft` 设为字符串，即使该字符串已等于当前已提交 key。清空标记依赖 [WorkflowDesignerView.vue:154](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:154) 的 patch；但 [NodeConfigPanel.vue:27](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeConfigPanel.vue:27) 仅在原生 `change` 时发 patch。用户在同一次聚焦期间把 `fetch` 改为 `fetchx`，再退格/撤销回 `fetch` 后失焦，最终值未改变，不能依赖浏览器发出 `change`；代码仍留下 `nodeKeyDraft='fetch'`。于是保存、预检、节点选择与 prepare 都持续被锁定，尽管 key 已恢复有效值；即使从未打开调试面板也受影响。应在 input 值等于当前节点 key 时同步清空 draft 标记，或使用可靠的显式 draft/commit 接缝。补只派发真实 input 序列再 blur 的回归测试，不用总会额外派发 change 的 `setValue` 掩盖问题；现有 [workflow-designer-v2.spec.ts:275](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/views/workflow-designer-v2.spec.ts:275) 正使用该辅助方法。

#### Minor (Nice to Have)

- **M1 — 最终门禁输出仍有噪声，不能称为 pristine。** [frontend-all-final-4.log:9](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/frontend-all-final-4.log:9) 保留 Node localstorage 配置警告，[frontend-all-final-4.log:45](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/frontend-all-final-4.log:45) 保留 Vue 未解析组件警告，[unit-final.log:53](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/unit-final.log:53) 保留未关闭 SQLite 连接 ResourceWarning，[build-final-4.log:76](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/build-final-4.log:76) 保留大 chunk 警告。未将这些历史/共享环境问题归因于本次产品改动；controller 应保留最终 triage 所有权，修复测试资源/组件 stub/环境配置或逐项明确后续处置，不能过滤日志冒充消失。

### Checks

- 完整代码视图：[task-6-code-review.diff:1](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-6-code-review.diff:1)，Base `b818c42cda9cabfe6c5b592835de1515134e2b95` → Head `7536374d2a64cf2093cd5755f66dd1612b6fd351`，14 个产品/测试文件、2879 行分批读完；首次工具输出被截断的部分定向补读。未读取另一席报告、未运行 git、未修改产品/测试/索引/分支、未派子代理。
- 唯一差异外产品检查针对命名风险“根级 DOM 捕获是否误伤非草稿控件”：读取 [WorkflowActionsV2.vue:1](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowActionsV2.vue:1)，确认其独立发布备注输入及父级嵌套关系；未扩大为全仓扫描。I1/I2 为可直接从事件与状态路径判定的静态缺陷，本席未重跑 suite 或额外测试，亦未访问 PG。
- 已读最终原始结果：[frontend-all-final-4.log:492](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/frontend-all-final-4.log:492) 为 92 文件 / 960 tests passed；[typecheck-final-4.log:3](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/typecheck-final-4.log:3) 为强制 vue-tsc rebuild；[unit-final.log:2113](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/task-6/unit-final.log:2113) 为 3588 passed / 418 deselected / 324 warnings；lint/pyright 最终日志通过。通过的现有测试没有覆盖 I1/I2。
- 已读 [task6-candidate-evidence-check.json:1](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-02/controller/task6-candidate-evidence-check.json:1)：controller 证书关联该 head、32 次命令、514836 条受控来源引用、16183 个完整 before blobs 与 301/301 新增 mapped statement lines；228 条 runtime 引用明确豁免而非虚称全部原文仍在。本席使用该证书作为证据完整性/源码适用性元数据，未重复重算整个 351 MB 证据包。

### Assessment

**Task quality: Needs fixes.**

**Reasoning:** 请求状态机、认证副作用隔离和本地诊断边界可靠，工程选择整体适合 TC-06；但新增页面级捕获同时扩大了失效范围并改变 key 草稿生命周期，造成用户输入丢失/结果接收丢失与正常编辑锁定。关闭 I1/I2 并保留 Task 7 CannotVerify 后方可批准本任务。
