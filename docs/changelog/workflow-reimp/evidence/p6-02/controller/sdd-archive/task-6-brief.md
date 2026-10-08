## Task 6: 临时调试面板与请求失效（TC-P6-02-06）

**Files:** Create `agent-web/src/workflow/v2NodeDebug.ts`、`src/composables/useNodeDebug.ts`、`src/views/workflow/panel/NodeDebugPanel.vue`、`tests/composables/use-node-debug.spec.ts`、`tests/components/node-debug-panel.spec.ts`；Modify `src/api/workflow.ts`、`src/utils/request.ts`、Designer/NodeConfigPanel；extend `tests/request.spec.ts/tests/api/workflow.spec.ts/tests/views/workflow-designer-v2.spec.ts`。

**Interfaces:** `prepareNodeDebug(id: string, key: string, definition: WorkflowDefinitionV2DTO, signal?: AbortSignal): Promise<DebugPrepareResponse>`；`executeNodeDebug(id: string, key: string, request: DebugExecuteRequest, timeoutSeconds: number, signal?: AbortSignal): Promise<DebugResult>`；两者均通过统一request，execute timeout=(timeoutSeconds+15)*1000、单次config `allowAuthReplay=false`。
`useNodeDebug()` 返回 `phase: Ref<'idle'|'preparing'|'ready'|'running'|'finished'|'not_received'>`、prepared/result/fieldIssues的Ref、`prepare(definition: WorkflowDefinitionV2DTO, key: string): Promise<void>`、`execute(bindings: DebugBinding[], context: DebugContext): Promise<void>`、`invalidate(): void`。NodeDebugPanel 接 `definition/nodeKey/canEdit/draftInvalid`，草稿snapshot不回写Designer；仅选中未提交的坏文本阻止prepare，不把无关节点业务配置/完整publish门禁作为开关。

- [ ] **Step 1: RED。** mounted输入准备→引用使用位置/类型/default/null→bindings/context→execute→duration/tree，prepare pin不触发PUT、不覆盖画布，重复点击一次调用。loop提示fulltask，未知禁调试，新建未保存先create；非管理员禁操作。binding_path父子共用、JSON校验与backend422定位，failed partial标诊断、截断/omit/incomplete/未收到区分。

  `executeNodeDebug uses explicit timeout and no auth replay` 复用现有 richWorkflow 与 requestMock：
  ```typescript
  const request = { definition: richWorkflow, definition_hash: '0'.repeat(64), bindings: [], context: {} }
  await executeNodeDebug('demo', 'emit', request, 600)
  expect(requestMock.post).toHaveBeenCalledTimes(1)
  expect(requestMock.post).toHaveBeenCalledWith('/workflows/demo/nodes/emit/debug', request,
    expect.objectContaining({ timeout: 615000, allowAuthReplay: false }))
  ```
- [ ] **Step 2: 验证 RED。** 在agent-web运行 `npm test -- tests/composables/use-node-debug.spec.ts tests/components/node-debug-panel.spec.ts tests/request.spec.ts --maxWorkers=2`。
- [ ] **Step 3: GREEN。** 实现单点TS DTO与typed API、generation+AbortController的本次snapshot状态；execute auth自动重发关闭，仅该请求选择。逐输入手工填写，不改原表达式。以普通文本/JSON展示输出，应用现有tokens/buttons/错误定位/notify约定，不注入HTML或新状态管理。
- [ ] **Step 4: 时序/兼容验证。** 每种草稿修改（包括尚未提交的无效form/JSON编辑）、换node/workflow、close/unmount都同步invalidate；旧prepare/execute success/error和拦截器提示不得写新UI，abort不说已取消server。401无refresh+resend，别的请求原策略保留；network/timeout/500不重试。storage spies zero、audit/SSE/overlay查询zero。执行focused、前端全量/type-check/build及项目unit/lint/typecheck。
- [ ] **Step 5: 提交实际任务文件。** `feat(web): add temporary node debug panel`；复核能调未保存草稿/无关坏配置、请求代次全覆盖与 no storage。

