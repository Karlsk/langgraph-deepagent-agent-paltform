# Workflow P6-01A DSL v2 Editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.
> 状态：用户已确认计划；34 个实施步骤已按获批范围完成，P6-01A 独立复核与七维验收于 2026-09-28 关闭。文档收口已提交为 `c30b8e7`，详见 [验收报告](../../changelog/workflow-reimp/evidence/p6-01a/verification-report.md)。

**Goal:** 将现有 v1 工作流画布升级为可无损编辑、发布并试运行当前 P1–P5 可执行 DSL v2 的完整编辑器。

**Architecture:** 完整 `WorkflowDefinition` 文档是前端编辑真源，Vue Flow 只投影节点身份、边和布局。后端新增无写入预检，复用 PUT 的校验与子流钉选；前端预检后 PUT 再校验。01A 为后续 01B SSE 保留稳定 node.key，但本计划不实施 SSE。

**Tech Stack:** FastAPI、Pydantic v2、SQLModel、Vue 3、TypeScript、Vue Flow、Vitest、pytest。

**Spec:** [01A spec](../../changelog/workflow-reimp/spec-p6-01a-v2-editor.md)；[已批准设计](../specs/2026-09-28-workflow-p6-01a-v2-editor-design.md)；[上位契约](../../changelog/workflow-reimp/CONTRACT-v2.md)。

## Global Constraints

- 用户已批准 01A 书面设计与 spec；按当前 `workflow-reimp` 分支、逐任务子代理实施和独立复核，不创建 worktree；不推送、合并或部署。
- CONTRACT-v2 > 01A spec > 本计划。新增 `/workflows/validate`、`DSL_SHAPE_INVALID`、`NODE_POLICY_INVALID`、只读 `AgentAppRead.workflow_version` 必须先回写 CONTRACT，再改产品代码；冻结的执行接口和现有 P1–P5 运行语义不变。
- `app/workflow` 不 import `app.core`（既有 API 组合根例外）。所有新增路由鉴权、独立限流、依赖注入；DB 在异步路由的 worker 中访问。Python imports 在文件顶部，structlog 事件小写下划线。
- 前端遵守 `agent-web/README.md`：请求统一走 `src/utils/request.ts`，配置 JSON 保持严格 JSON；全链路 v2，不再写 `state_schema`、S7 条件、旧子流 config 或 `/execute`。
- 只支持当前已注册 `llm/http/python/react/subworkflow/loop` 专用表单；未知插件节点的合法 v2 字段无损往返与通用 JSON 后备。P7/P8 专用节点、01B SSE、P6-02/03 不在本计划。
- TDD RED→GREEN→REFACTOR；测试零真实网络/LLM，新增代码覆盖率 ≥80%。每张 TC 卡完成时执行 `uv run pytest -m unit`、`make lint`、`make typecheck`；前端相关任务执行 Vitest、`npm run type-check`、`npm run build`。若本机 uv/tiktoken 默认缓存触发联网，沿用 P5 已验证的离线缓存环境，记录具体命令。
- 每任务实施者保留失败/成功命令和改动摘要，再由另一代理分别复核契约符合性与代码质量；最终整体复核和 `rdp-verification` 验收。证据在清理临时 workspace 前写入 `docs/changelog/workflow-reimp/evidence/p6-01a/`。

## Review Focus

1. secret 值藏在 Pydantic extra 字段或 provider_ref 报错中：Task 1 断言 422 issue 与日志不回显值。
2. 两条边的 source/target 相同但条件或 label 不同：Task 2 断言画布 ID 唯一且 GET→PUT 保留两条边。
3. 新建草稿尚未通过后端校验：Task 5 断言暂定变量选择器仍能列出当前字段，且不把候选当作权威通过。
4. 预检和 PUT 间子流或 provider 事实变化：Task 1 断言 PUT 重新校验并可能拒绝，不使用旧预检结果。
5. workflow 新版发布但 AgentApp 尚未重发：Task 7 断言编辑器显示 App 旧 pin，不暗示自动升级。

## File Structure

| 单元 | 文件与职责 |
| --- | --- |
| 后端无写入预检 | `app/workflow/store.py` 共享校验/准备并提供只读预览；`app/workflow/api.py` 解析、安全/provider 守卫和路由投影；`app/workflow/validation.py` 增诊断码；`app/core/config.py` 限流键；`CONTRACT-v2.md` 冻结新接口。|
| v2 前端文档模型 | 新建 `agent-web/src/workflow/v2Model.ts`（DSL 类型/创建与隔离副本）、`v2Graph.ts`（图投影与回写）、`v2Refs.ts`（key 改名与值路径重写）；`agent-web/src/api/workflow.ts` 逐步切到 v2。|
| 编辑状态与错误 | 新建 `agent-web/src/composables/useWorkflowDesignerV2.ts`（完整文档、脏状态、预检/PUT）、`agent-web/src/workflow/v2Issues.ts`（field→界面定位）；`WorkflowDesignerView.vue` 切换并禁用旧保存路径。|
| 工作流级面板 | 新建 `agent-web/src/views/workflow/panel/WorkflowMetaPanelV2.vue` 与 `FieldDefEditor.vue`；逐步退役 `StateSchemaPanel.vue`。|
| 节点与拓扑 | `NodeConfigPanel.vue`、五种现有节点表单、`nodeCatalog.ts`、新增 `LoopNodeForm.vue`、`ConditionEdgeDialog.vue`、`WorkflowCanvas.vue`；共享 `VariablePickerV2.vue`。|
| 管理与运行 | `agent-web/src/api/workflow.ts` 发布/版本/task/预检接口；`WorkflowExecuteDialog.vue` task v2 输入；`app/schemas/agent_apps.py` 与 `agent-web/src/api/agentapps.ts` 只读 pin；`WorkflowDesignerView.vue` 显示发布、版本、审计和 chat App。|

---

### Task 1: 冻结新契约并交付无写入预检（TC-P6-01A-03 后端）

**Files:** Modify `docs/changelog/workflow-reimp/CONTRACT-v2.md`, `app/workflow/validation.py`, `app/workflow/store.py`, `app/workflow/api.py`, `app/core/config.py`; Test `tests/unit/workflow/test_api_validation.py`, `tests/integration/workflow/test_p6_definition_preview.py`。只读 App pin 响应在本任务冻结、Task 7 改 `app/schemas/agent_apps.py`。

**Interfaces:** `_preview_definition(session: Session, definition: WorkflowDefinition, *, max_nesting_depth: int) -> tuple[WorkflowDefinition, ValidationReport]` 在 store 中返回隔离的已钉选定义与报告；`POST /workflows/validate` 成功 data `{definition,catalog,warnings}`，失败 422 `data.metadata.issues` 每项 `{field,message,code}`。PUT 和预检共用解析、节点安全、provider_ref、依赖校验；PUT 仍独立持锁与提交。

- [x] **Step 1: 写入契约提案并核对冻结边界。** 将已获批 spec §2 的路由、诊断码、只读 App pin 响应写入 CONTRACT §4.5/§4.16/P5 pin 段，确认 `WorkflowRegistry.execute_workflow`、`RunRecorder` 等签名未改；提交纯文档变更。
- [x] **Step 2: 写 RED 测试。** `test_preview_matches_put_validation_without_writes` 比较相同定义的预检/PUT issue 与自动 pin；`test_preview_redacts_bad_shape_and_provider_secret` 断言 `field/code/message` 可定位且无凭据；`test_preview_does_not_change_versions_references_mirror_registry_or_runs` 断言全部状态不变；`test_preview_rejects_unsafe_workflow_id` 覆盖不安全 ID；`test_put_revalidates_after_preview_fact_change` 断言依赖或 provider 变化后 PUT 不借用旧结果。集成测试复用 `tests/integration/workflow/conftest.py` 的受控 DB fixture，不接未知数据库。
- [x] **Step 3: 运行 RED。** `uv run pytest -m unit tests/unit/workflow/test_api_validation.py -q` 与隔离 DB 的 `tests/integration/workflow/test_p6_definition_preview.py`，记录失败确为路由/共享预检缺失。
- [x] **Step 4: 实现最小后端。** 在 store 提取保存前共享的校验/钉选函数，预检只读调用，不进入 `_save_definition_committed` 的写入分支；API 使用现有 `run_in_threadpool`、管理员依赖和新限流键。Pydantic/节点安全/provider_ref 错误转成已冻结的新诊断码，禁止回显输入值。
- [x] **Step 5: 验证并提交。** 上述测试 GREEN，再跑 `uv run pytest -m unit`、`make lint`、`make typecheck`；记录 01A-03 API/DB 证据并以 `feat(workflow): add read-only definition preview` 提交。

### Task 2: v2 模型、图投影与 key 改名（TC-P6-01A-01）

**Files:** Create `agent-web/src/workflow/v2Model.ts`, `v2Graph.ts`, `v2Refs.ts`; Modify `agent-web/src/composables/useWorkflowDesigner.ts`（旧入口遇 schema 2 禁止 PUT，待 Task 3 替换）；Test `agent-web/tests/workflow/v2-model.spec.ts`, `v2-graph.spec.ts`, `v2-refs.spec.ts`。

**Interfaces:** `WorkflowDefinitionV2DTO`、`NodeV2DTO`、`EdgeV2DTO`、`FieldDefDTO`、`SecretRefDTO`、`ConditionTreeDTO`、`VariableCatalogDTO` 与 CONTRACT §4.1/§4.6 同形；`definitionToV2Graph(def): {nodes,edges,baseline}`、`applyV2Graph(def, nodes, edges, baseline?): WorkflowDefinitionV2DTO` 只改图/布局路径。`baseline` 为原始文档隔离副本，页面必须保留并传入；三参数调用仅用于可无歧义判定的路径，缺少来源或顺序冲突时明确拒绝合并，不静默丢字段。`renameNodeKey(def, oldKey, newKey): WorkflowDefinitionV2DTO` 原子重写合法 ref/template、边/entry/body/layout；`createBlankWorkflow(id, kind)` 生成 schema_version 2 草稿。

- [x] **Step 1: 写 RED fixture/test。** fixture 覆盖所有 v2 顶层/节点/边字段、同端点两条件边、未知插件合法配置、嵌套 `{ref}`/`${}`、loop body；断言往返除服务端 status/version 外相等，图边 ID 唯一、name 改动不动 key、key 改名全路径重写，非法改名不修改原对象。
- [x] **Step 2: 运行 RED。** `cd agent-web && npm test -- tests/workflow/v2-model.spec.ts tests/workflow/v2-graph.spec.ts tests/workflow/v2-refs.spec.ts`，确认失败来自新纯函数缺失。
- [x] **Step 3: 实现纯模型与安全过渡。** 保留 DSL 全文为真源，Vue Flow 数据存 `key` 与原边对象；只更新用户编辑路径。旧编辑器收到 schema 2 时阻止旧 `graphToDefinition` 保存；旧组件仍可编译，直到 Task 3 切换。
- [x] **Step 4: 验证并提交。** 新测试 GREEN、现有 frontend Vitest 与 `npm run type-check`/`npm run build` 通过；以 `feat(web): add lossless workflow v2 model` 提交。

### Task 3: 切换设计器状态、预检与错误定位（TC-P6-01A-01/03 前端）

**Files:** Create `agent-web/src/composables/useWorkflowDesignerV2.ts`, `agent-web/src/workflow/v2Issues.ts`; Modify `agent-web/src/api/workflow.ts`, `agent-web/src/views/workflow/WorkflowDesignerView.vue`, `agent-web/src/views/workflow/canvas/WorkflowCanvas.vue`; Test `agent-web/tests/composables/use-workflow-designer-v2.spec.ts`, `agent-web/tests/views/workflow-designer-v2.spec.ts`。

**Interfaces:** `useWorkflowDesignerV2()` 暴露完整 `definition`、投影 `nodes/edges`、`isDirty/isSaving/fieldIssues` 与 `load/save`；保存 Task 2 投影生成时的 `baseline`，每次应用画布编辑均作为第四参数传给 `applyV2Graph`，合并冲突保留编辑并显示明确错误。`validateWorkflow(def)` 对接 Task 1 无写入路由；`saveWorkflow` 仍 PUT 整份 v2；`mapV2Issues(issues)` 按 `field` 定位面板、node key 或 edge ID。

- [x] **Step 1: 写 RED。** 加载合法 v2 只投影图、不丢定义字段；解析失败或旧 DSL 禁止保存；save 先 validate 后 PUT；预检失败或 PUT 二次失败保留编辑；成功以 PUT 权威定义刷新 status/version；未知 plugin/组件 extra 错误可定位。
- [x] **Step 2: 运行 RED。** `cd agent-web && npm test -- tests/composables/use-workflow-designer-v2.spec.ts tests/views/workflow-designer-v2.spec.ts`。
- [x] **Step 3: 实现 v2 shell。** 用 Task 2 纯函数驱动画布；暂以通用 JSON 节点/工作流面板承接全部合法字段，后续任务升级专用表单；移除新路径对 `state_schema` 和旧 `graphToDefinition` 的调用。将固化 v1 DTO/S7 的旧测试改写为 v2 行为，同时保留原有安全、脏状态与错误展示断言。
- [x] **Step 4: 验证并提交。** 新旧设计器、画布、API 相关测试、type-check、build 通过；以 `feat(web): switch workflow designer to v2 document` 提交。

### Task 4: 工作流级元数据、字段契约与 secret 引用（TC-P6-01A-02）

**Files:** Create `agent-web/src/views/workflow/panel/WorkflowMetaPanelV2.vue`, `FieldDefEditor.vue`; Modify `WorkflowDesignerView.vue`; Test `agent-web/tests/components/workflow-meta-v2.spec.ts`, `field-def-editor.spec.ts`。

**Interfaces:** `WorkflowMetaPanelV2` 接收/发出 `WorkflowDefinitionV2DTO` 的顶层编辑补丁；`FieldDefEditor` 接收/发出 `FieldDefDTO[]`，递归 object.fields，保留 default 的原 JSON 类型。`status/version` 只展示不编辑。

- [x] **Step 1: 写 RED。** task 输入/输出字段的类型、required/default/object.fields，chat Answer 与 memory，`config/secrets/state/max_cycles` 往返；SecretRef 仅 env/provider，明文及 extra 键不能保存；切换 kind 不清空原字段，显示权威 issue。
- [x] **Step 2: 运行 RED。** `cd agent-web && npm test -- tests/components/workflow-meta-v2.spec.ts tests/components/field-def-editor.spec.ts`。
- [x] **Step 3: 实现面板。** 替换旧 `StateSchemaPanel` 入口，不把 P8 的 assign/dispatch 展示为已可运行；`secrets` 不显示值输入框；编辑只 patch 文档对应字段。
- [x] **Step 4: 验证并提交。** 组件及设计器测试、type-check、build 通过；以 `feat(web): edit workflow v2 contract fields` 提交。

### Task 5: LLM/HTTP/Python/React 表单与变量目录（TC-P6-01A-02）

**Files:** Create `agent-web/src/views/workflow/panel/VariablePickerV2.vue`; Modify `NodeConfigPanel.vue`, `LlmNodeForm.vue`, `HttpNodeForm.vue`, `PythonNodeForm.vue`, `ReactNodeForm.vue`, `agent-web/src/views/workflow/canvas/nodeCatalog.ts`, `agent-web/src/views/workflow/WorkflowDesignerView.vue`, `agent-web/src/composables/useWorkflowDesignerV2.ts`, `agent-web/src/api/workflow.ts`; Test `agent-web/tests/components/workflow-node-forms-v2.spec.ts`, `variable-picker-v2.spec.ts`, relevant designer/API tests。

**Interfaces:** 节点面板更新 `NodeV2DTO` 的 `key/name/inputs/config/outputs/is_answer` 并接入当前设计器所选节点；变量选择器接收 `VariableCatalogDTO | null` 与当前草稿，生成规范 ref/template；在预检未通过时标示暂定候选，不伪称权威 catalog。设计器需提供不保存的显式预检以取得权威 catalog，编辑后使旧 catalog 失效；已保存定义可读现有 `/catalog`。保留完整节点 JSON 作为合法插件及高级字段的无损编辑入口。

- [x] **Step 1: 写 RED。** 四类节点使用 §4.8 真正的 inputs/config 分界、类型化 outputs、LLM/react Answer 标记；未知 plugin 合法 JSON 保留；新建无效草稿仍可选当前字段的暂定变量，预检成功后切换权威目录，非法 ref 原样保留待服务端报错。
- [x] **Step 2: 运行 RED。** `cd agent-web && npm test -- tests/components/workflow-node-forms-v2.spec.ts tests/components/variable-picker-v2.spec.ts`。
- [x] **Step 3: 实现表单。** 删除 `nodeCatalog.ts` 的旧默认 config 键（prompt/url/旧 python inputs 等），使用 v2 默认端口；所有节点配置以已冻结 config 模型为准，插件走通用 JSON 后备。
- [x] **Step 4: 验证并提交。** 组件及设计器测试、type-check、build 通过；以 `feat(web): edit v2 node ports and references` 提交。

### Task 6: 子流、loop、结构化条件与并行画布（TC-P6-01A-02）

**Files:** Create `agent-web/src/views/workflow/panel/LoopNodeForm.vue`; Modify `SubWorkflowNodeForm.vue`, `NodeConfigPanel.vue`, `ConditionEdgeDialog.vue`, `WorkflowCanvas.vue`, `NodePalette.vue`, `nodeCatalog.ts`, `agent-web/src/workflow/v2Graph.ts`, `agent-web/src/views/workflow/WorkflowDesignerView.vue`; Test `agent-web/tests/components/workflow-topology-v2.spec.ts`, `loop-node-form.spec.ts`, `subworkflow-node-form-v2.spec.ts`。

**Interfaces:** `ConditionEdgeDialog` 读写 `ConditionTreeDTO | null`、`label` 与目标；子流表单配置 `workflow_id/version/inputs_mapping/timeout`；loop 表单配置 §4.8 的 items/while/body/exit_when/check_before_first/max_iterations/parallel/max_concurrency/raise_on_max。

- [x] **Step 1: 写 RED。** 全部 ConditionOp、一元 right=null、同端点多边、fan-out/汇合、loop body 可视成员/边界/零轮/并行参数；P4 子流 task 目标与版本选择、缺字段/多余映射定位；loop body fan-out 显示不支持诊断，不误标可发布。
- [x] **Step 2: 运行 RED。** `cd agent-web && npm test -- tests/components/workflow-topology-v2.spec.ts tests/components/loop-node-form.spec.ts tests/components/subworkflow-node-form-v2.spec.ts`。
- [x] **Step 3: 实现画布与表单。** 以 node.key 连接、以独立边 ID 操作，ConditionTree 原形往返；loop body 不靠视觉位置推断而以显式 body 列表为准；子流版本接口读取不可变快照选项。
- [x] **Step 4: 验证并提交。** 新测试、全部设计器/画布测试、type-check、build 通过；以 `feat(web): edit v2 loops branches and subworkflows` 提交。

### Task 7: 发布、版本、task 试运行与 chat pin 展示（TC-P6-01A-04）

**Files:** Modify `app/schemas/agent_apps.py`, `agent-web/src/api/agentapps.ts`, `agent-web/src/api/workflow.ts`, `WorkflowExecuteDialog.vue`, `WorkflowDesignerView.vue`, `agent-web/src/views/workflow/WorkflowListView.vue`; Test `tests/unit/agents/test_agent_app_workflow_pin_read.py`, `agent-web/tests/workflow-publish-v2.spec.ts`, `workflow-execute-v2.spec.ts`, `workflow-chat-pin-v2.spec.ts`。

**Interfaces:** `AgentAppRead.workflow_version: int | None` 仅只读响应；前端 `publishWorkflow(id, comment?)`、`listWorkflowVersions(id,page,pageSize)`、`runTask(id, inputs)`；chat 只通过已发布 AgentApp 会话入口，pin 只随 App 再发布改变。

- [x] **Step 1: 写 RED。** App read 列表/详情/发布响应均含正确 pin，deepagents/null 不受影响；task `/tasks` body 直接是 inputs，不包 `input`；草稿可 task 调试；publish issue/no_change/历史页；chat 新 workflow 版本发布不改 App 旧 pin，未发布 App 无运行入口。
- [x] **Step 2: 运行 RED。** `uv run pytest -m unit tests/unit/agents/test_agent_app_workflow_pin_read.py -q` 与 `cd agent-web && npm test -- tests/workflow-publish-v2.spec.ts tests/workflow-execute-v2.spec.ts tests/workflow-chat-pin-v2.spec.ts`。
- [x] **Step 3: 实现管理闭环。** App response 从已有 ORM 字段投影；前端发布/版本/task 走现有后端 API，试运行提供审计树链接；退役可达 UI 的旧 `/execute` 调用与 v1 DTO 流程。
- [x] **Step 4: 验证并提交。** 后端全量 unit/lint/typecheck 与前端 Vitest/type-check/build 通过；以 `feat(workflow): expose app pin and complete v2 editor actions` 提交。

### Task 8: 跨路径验收、整体复核与文档收口

**Files:** Test `tests/integration/workflow/test_p6_definition_preview.py`, `agent-web/tests/views/workflow-designer-v2.spec.ts`; Modify `docs/changelog/workflow-reimp/spec-p6-01a-v2-editor.md`, `spec-p6-streaming-debug-snippet.md`, `p6-progress.md`, `README.md`; Create `docs/changelog/workflow-reimp/evidence/p6-01a/verification-report.md`。

**Interfaces:** 不新增产品接口；交付 TC-P6-01A-01..04 的逐项证据和 01B 仍待实现的准确状态。

- [x] **Step 1: 补综合回归。** 从丰富 v2 fixture 经 GET→编辑→预检→PUT→发布→task 运行，验证 DB/响应/画布无字段损失；多条件边、loop、子流 pin 和未知插件分别覆盖。新测试暴露缺口时记录 RED 并修复；已通过时不人为制造失败。浏览器/组件人工走查记录实际点击路径和结果。
- [x] **Step 2: 修复综合回归。** 对未通过的行为做针对性 TDD；只修 01A 范围，不提前实现 01B/P6-02/P6-03。
- [x] **Step 3: 最终检查。** `uv run pytest -m unit`、`uv run pytest -m integration tests/integration/workflow`、`make lint`、`make typecheck`、前端全量 `npm test`、`npm run type-check`、`npm run build`；用 pytest-cov 和 Vitest coverage 输出逐新增模块覆盖率，确认新增代码 ≥80%，保留原始输出和环境信息。
- [x] **Step 4: 独立复核与正式验收。** 子代理按 CONTRACT/spec 做完整代码复核；修复重要问题后针对性重验。实施者在清理临时 workspace 前把任务映射、命令输出和复核结论写入持久证据目录；主代理按 `rdp-verification` 独立验收七维度，不以复核代替验收。
- [x] **Step 5: 文档收口与提交。** 只按实际通过证据更新 spec DoD、P6 候选清单、CONTRACT 变更记录、README/进度和验收报告；明确 01B/P6-02/P6-03 未完成。以 `docs(workflow): close P6-01A acceptance` 提交；验收后再进入分支交付决策，不推送/合并/部署。
