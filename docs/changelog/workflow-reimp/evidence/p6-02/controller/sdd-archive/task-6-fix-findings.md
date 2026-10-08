# Task6 fix round1 exact findings

BASE7536374d2a64cf2093cd5755f66dd1612b6fd351. Two distinct Important defects; I1 is duplicated independently by both seats, not two defects. These clear contract violations do not require changing the frozen contract or new product decisions.

## SPEC original Important section

#### Important (Should Fix)

- **I1 — Limit draft capture to actual draft editors.** `agent-web/src/views/workflow/WorkflowDesignerView.vue:72` unconditionally calls `invalidateDebug()` for every bubbled input/change outside `[data-node-debug]`; the handler is mounted on the entire Designer root at `:255`. That root includes `WorkflowActionsV2` at `:282`, whose unrelated, enabled publishing-comment input is at `agent-web/src/views/workflow/WorkflowActionsV2.vue:97`. Therefore typing a release comment after preparing discards the snapshot and all sample values; doing so during execution aborts receipt and loses the pending result even though the definition is unchanged and the server continues. This violates the binding capture requirement and is a functional data-loss boundary, not merely excessive reactivity. Restrict capture to marked draft-editor regions/controls, or explicitly exclude non-draft action surfaces while retaining raw/staged/invalid editor coverage. Add mounted Designer regressions proving publish-comment input preserves ready samples and a running request's signal/result. Existing tests at `agent-web/tests/views/workflow-designer-v2.spec.ts:440` and `:464` exercise required invalidations but omit this negative boundary. Static DOM ancestry and synchronous handler flow establish the issue; no suite rerun was necessary.


## QUALITY original Important section

#### Important (Should Fix)

- **I1 — 非草稿控件会清空样例、结果并丢弃在途调试响应。** [WorkflowDesignerView.vue:72](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:72) 的捕获处理只排除 `[data-node-debug]`，而 [WorkflowDesignerView.vue:255](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:255) 将它挂在整个页面。实际嵌套的 [WorkflowActionsV2.vue:97](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowActionsV2.vue:97) 有独立 `publish-comment` 输入：准备并填写样例后输入一个发布备注字符，即会调用 `reset()`，清空样例、snapshot 和结果；执行中输入备注则 abort 接收，但服务端仍可能继续真实调用，结果无法补读。这不属于 DSL 草稿修改，也违背 review context 对其他控件独立性的明确要求。将捕获限定在真正的草稿编辑区域/显式事件来源，保留无效原文的同步失效；补 mounted Designer 测试证明发布备注输入不会重置 ready/finished，也不会 abort running，而真实草稿输入仍会立即 abort。当前 [workflow-designer-v2.spec.ts:440](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/views/workflow-designer-v2.spec.ts:440) 只测试草稿失效和 debug 样例例外，未覆盖该独立控件。
- **I2 — key 编辑撤销到原值后可能永久保留未提交标记。** [WorkflowDesignerView.vue:77](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:77) 对每次 key `input` 都将 `nodeKeyDraft` 设为字符串，即使该字符串已等于当前已提交 key。清空标记依赖 [WorkflowDesignerView.vue:154](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/WorkflowDesignerView.vue:154) 的 patch；但 [NodeConfigPanel.vue:27](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/src/views/workflow/panel/NodeConfigPanel.vue:27) 仅在原生 `change` 时发 patch。用户在同一次聚焦期间把 `fetch` 改为 `fetchx`，再退格/撤销回 `fetch` 后失焦，最终值未改变，不能依赖浏览器发出 `change`；代码仍留下 `nodeKeyDraft='fetch'`。于是保存、预检、节点选择与 prepare 都持续被锁定，尽管 key 已恢复有效值；即使从未打开调试面板也受影响。应在 input 值等于当前节点 key 时同步清空 draft 标记，或使用可靠的显式 draft/commit 接缝。补只派发真实 input 序列再 blur 的回归测试，不用总会额外派发 change 的 `setValue` 掩盖问题；现有 [workflow-designer-v2.spec.ts:275](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/views/workflow-designer-v2.spec.ts:275) 正使用该辅助方法。


No Critical. Both seats retain the same warnings Minor and Task7 CannotVerify obligations. Fix only I1/I2; do not repair every unrelated warning or start Task7.
