## Task 4: 正式 Runnable 的隔离执行（TC-P6-02-04）

**Files:** Create `app/workflow/single_node.py`、`tests/unit/workflow/{test_single_node_execution.py,test_single_node_isolation.py}`；Modify host `node_debug.py/debug_projection.py`，按必要提取 graph_builder/registry/rules 的私有 helper；EXP 必须已 CLOSED。

**Interfaces:**

- `_SingleNodeOutcome`（引擎 frozen dataclass）含 `result: RunResult`、`failure_reason: Literal['EXECUTION_FAILED','TIMEOUT'] | None`、`diagnostic_outputs: dict[str,Any] | None`；不改 RunResult。`_execute_single_node(target: _DebugTarget, state: dict[str,Any], *, deps: NodeDeps, selected: Mapping[tuple[str,int],WorkflowDefinition], run_ctx: RunContext, timeout_seconds: int, max_nesting_depth: int) -> _SingleNodeOutcome`。
- 宿主 `_prepare_node_debug_execution(prepared: PreparedNodeDebug, request: DebugExecuteRequest, *, secrets_env: Mapping[str,str], created_by: str) -> tuple[NodeDebugExecution | None, ValidationReport]`；重新校验 bindings/context/hash/实际表达式，错误 report 在 worker/run 启动前映射422。`NodeDebugExecution`（宿主 frozen dataclass）含 `prepared: PreparedNodeDebug`、`state: dict[str,Any]`、`run_ctx: RunContext`。`_execute_node_debug(execution: NodeDebugExecution, *, deps: NodeDeps, max_nesting_depth: int) -> DebugResult` 只消费已通过的隔离执行计划，不持 DB session。
- 生成根身份/trace与 bootstrap 同源；pure预检允许预分配本次身份但不开始run/审计，真实执行使用同一身份。Task 1 业务channel加所需正式静态规则，复用 _normalize_chat_payload/_render_history_text/_state_var_default/_resolved_secrets 的纯逻辑，不能补无关必填 input。只解析实际所需宿主 secret；内存结果不包含解析 secret/原全量草稿。

- [ ] **Step 1: RED。** 五正式类型在假能力下实际 Runnable 执行；根前后继spy=0。selected body index=0/用户index、foreach需item/while无item，NodeMeta同值；literal binding进实际node。subworkflow真实compiled task→task/body/fanout/parallel含两版本，深度根计1、chat/环/缺pin拒绝、子不继承root mocks/history/index。

  `test_real_python_single_node` 的 `prepared_python_execution: NodeDebugExecution` fixture 使用 leaf("debug")，经目标分析和纯执行准备、安全配置强制sandboxed后创建；断言实际 Runnable 的响应：
  ```python
  result = _execute_node_debug(prepared_python_execution, deps=NodeDeps(), max_nesting_depth=3)
  assert result.status == "success"
  assert result.outputs == {"value": "v1"}
  assert result.run_id == prepared_python_execution.run_ctx.run_id
  assert result.node_key == "emit"
  assert len(result.nodes) == 1
  ```
- [ ] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_single_node_execution.py tests/unit/workflow/test_single_node_isolation.py -q`；执行器缺失失败。
- [ ] **Step 3: GREEN。** 复用 EXP 配方新建正式节点；HTTP 私网开关同正式构造路径。局部 registry 明确内存 recorder、无 DB fallback/event sink，使用私有 selected-version 作用域；root不调整图 execute，不提取Answer/整流outputs。显式把本次 `_EVENT_SINK` 和 `_ANSWER_STREAM_POLICY` 置为 None，不能仅依靠 deps.event_sink=None，防止继承调用线程的 SSE ContextVar；finally 恢复进入前原值。成对reset stack/active/context/collector/loop/deadline/callbackpolicy等实际设置token。保留正式输出闸门；deadline事实用私有观察关联（不靠error文本猜TIMEOUT、不新增异常族），短child超期能正确分类。
- [ ] **Step 4: 验证实际边界。** Event/Barrier控制两个重叠root及成功/异常后nextrequest，真实callback/离线trace/span/token；进入前已有 SSE sink/answer policy 时断言本次零事件且退出后原值恢复。单调假钟证明总600与草稿更短取min、child更短、已开始同步call返回后failed且后续节点零调用。collector投影失败不改业务；沙箱/SSRF/React限制/output mismatch真负例。focused加现有registry/nesting/deadline/loop/callback，完整unit/lint/typecheck。
- [ ] **Step 5: 提交实际任务文件。** `feat(workflow): execute isolated single-node debug runs`；复核根/子身份、并发/期限reset、deps无隐含DB，复用模板而非execute(pool)。

