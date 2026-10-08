## Task 2: 只读事实、pin 与准备响应（TC-P6-02-02）

**Files:** Create `app/services/workflow/node_debug.py`、`tests/unit/workflow/test_node_debug_preparation.py`；仅必要时提取 API/store 中既有纯 policy/安全定位/provider 事实 helper，旧入口行为回归。

**Interfaces:**

- `PreparedNodeDebug`（宿主 frozen dataclass）含 `target: _DebugTarget`、`selected: dict[tuple[str,int],WorkflowDefinition]`、`definition_hash: str`、`limits: DebugLimits`。
- `_assemble_node_debug(session: Session, definition: WorkflowDefinition, *, workflow_id: str, node_key: str, allow_pin: bool, limits: DebugLimits, max_nesting_depth: int) -> tuple[PreparedNodeDebug | None, ValidationReport]`；readonly/no_autoflush、一致事实。prepare allow_pin=True，execute False。
- `_debug_definition_hash(definition: WorkflowDefinition) -> str` 按 spec UTF-8/sorted mapping/compact/finite JSON；`_debug_prepare_response(prepared: PreparedNodeDebug, report: ValidationReport) -> DebugPrepareResponse` 映射 Task 1 描述，不返回 secret 值。

- [ ] **Step 1: RED。** 根不存在/key不存在、ID/version身份非法、old base 合法；未 pin prepare 选最高已提交并同步有效 outputs，execute 未 pin 422。同 ID 两版本、prepare 后 PUT、相关 child 损坏与无关 child 损坏区别，canonical hash 键序不敏感/数组序敏感/不含替身。spy 断言 zero create_node/model/tool、零 commit/flush/DB审计/镜像/cache、全局 registry 不变；保留原输入对象未改。

  `test_hash_canonicalizes_mapping_not_arrays` 复用现有 `p4_fixtures.leaf`：
  ```python
  left, right = leaf("debug"), leaf("debug")
  left.config, right.config = {"b": 2, "a": 1}, {"a": 1, "b": 2}
  assert _debug_definition_hash(left) == _debug_definition_hash(right)
  left.config, right.config = {"items": [1, 2]}, {"items": [2, 1]}
  assert _debug_definition_hash(left) != _debug_definition_hash(right)
  ```
- [ ] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_node_debug_preparation.py -q`；装配/投影缺失失败。
- [ ] **Step 3: GREEN。** 读取当前 root 存在性、依据快照、必要 source 契约和实际 child 完整闭包；只对本次执行节点装配能力事实/安全。source 节点只作契约/作用域证据，不执行或实例化；execute 不自动 pin。复用原快照读取/节点 policy/provider 校验规则，不调用 _refresh_current_definition/_preview_definition 整流路径。读事务不跨 Task 4 执行。
- [ ] **Step 4: focused/回归并 refactor。** preparation 与现有 API validation/publish/version/policy 用例，完整 unit/lint/typecheck；复核无隐藏写入与敏感定位，错 pin 不回退最新。实库证明留 Task 7。
- [ ] **Step 5: 提交实际任务文件。** `feat(workflow): prepare read-only node debug snapshots`。

