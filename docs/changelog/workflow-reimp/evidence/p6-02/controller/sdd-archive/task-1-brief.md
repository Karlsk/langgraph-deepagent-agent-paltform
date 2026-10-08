## Task 1: DTO、目标分析与字面绑定（TC-P6-02-01）

**Files:** Create `app/schemas/workflow_debug.py`、`tests/unit/workflow/{p6_debug_fixtures.py,test_node_debug_models.py,test_node_debug_validation.py}`；Modify `app/workflow/validation.py`，按需 `topology.py`。

**Interfaces:**

- HTTP DTO：`DebugPrepareRequest/DebugExecuteRequest/DebugBinding/DebugContext/DebugLimits/DebugRequirement/DebugWarning/DebugPrepareResponse/DebugRunView/DebugNodeView/DebugProjectionIssue/DebugResult/DebugProcessSnapshot`。公开请求/响应字段依 spec §3；`DebugProcessSnapshot` 是宿主内部 runs/nodes/process_incomplete/process_reasons/projection_issues 投影聚合，不新增 HTTP 顶层字段。
- 引擎私有 `_analyze_debug_target(definition: WorkflowDefinition, *, node_key: str, ctx: ValidationContext, allow_pin: bool) -> tuple[_DebugTarget | None, ValidationReport]`。`_DebugTarget` 持 `definition: WorkflowDefinition`、`node: Node`、`requirements: tuple[_DebugRequirement, ...]`、`loop_context: _DebugLoopContext | None`；后两纯描述 dataclass 字段对应 spec，不引用宿主 DTO。
- `_validate_debug_values(target: _DebugTarget, bindings: Sequence[tuple[RefPath, Any]], context: Mapping[str, Any]) -> tuple[dict[str, Any], ValidationReport]` 产出隔离业务 channel 样例/default/模拟历史视图；不包含宿主 secret 或伪造运行 ID，不执行节点。引用规则重用原 _RefSite/_RefScope 及字段检查。

- [ ] **Step 1: 编写 RED。** `test_target_ignores_unrelated_bad_config` 断言所选合法 Python 与坏前驱执行配置、无关未 pin 子流共存时 report.ok；`test_target_rejects_ambiguous_related_scope` 和兄弟/下游/body 外/自引用负例断言现有精确码；`test_bindings_are_literal` 断言 `${x}`/{ref} 样例不二次求值，输入对象被节点读改后原 binding 不变；重复/父子路径、未用路径、bool-as-int、NaN、缺必填含默认、合法 null/缺失区分。对象只引用子字段与 whole-object 契约分别断言，prepare 的 binding_path 无歧义。

  `test_binding_missing_is_not_null`：
  ```python
  with pytest.raises(ValidationError):
      DebugBinding.model_validate({"path": ["input", "payload"]})
  binding = DebugBinding.model_validate({"path": ["input", "payload"], "value": None})
  assert binding.value is None  # DTO 能表达 null，声明类型是否合法另由目标校验决定
  ```
- [ ] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_node_debug_models.py tests/unit/workflow/test_node_debug_validation.py -q`；新模型/行为缺失导致失败，不能把真实联网/依赖收集错误当 RED。
- [ ] **Step 3: GREEN。** 实现 DTO 与上述纯适配、登记五诊断码。共享/ref helper 接收目标值位置/原拓扑相关事实，保留完整 validator 的默认调用与全部规则；不构造补边临时图，不全量预检再丢错误。body only index 默认 0/需 item、chat history/context 拒绝多余；source=config/host/generated 不允许 binding。
- [ ] **Step 4: focused/回归并 refactor。** 新用例，加现有 `test_validation_refs.py/test_subworkflow_validation.py/test_var_pool.py/test_topology.py/test_chat_state.py`，完整 unit/lint/typecheck。复核 shared rules、相关/无关范围、literal/默认和模型容差。
- [ ] **Step 5: 提交实际任务文件。** `feat(workflow): validate isolated node debug inputs`；产出接口/复核记录供 Task 2/3/4。

