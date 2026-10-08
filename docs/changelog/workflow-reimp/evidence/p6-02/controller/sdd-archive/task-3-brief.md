## Task 3: 有界内存 RunRecorder 与投影（TC-P6-02-03）

**Files:** Create `app/services/workflow/{memory_run_recorder.py,debug_projection.py}`、`tests/unit/workflow/{test_memory_run_recorder.py,test_debug_projection.py}`；Modify DB recorder/宿主共享脱敏 helper 仅必要提取，保留原 `_sanitize` 路径与语义。

**Interfaces:**

- `MemoryRunRecorder(*, limits: DebugLimits)` 实现冻结四方法；`snapshot() -> DebugProcessSnapshot` 为有限脱敏副本。节点身份读 _NODE_META/_LOOP_ACTIVATION，只在请求内配对；所有共享 recorder 修改加锁，容量之外不记录无限跳过 ID 集合。
- `_project_debug_payload(value: Any, *, max_text: int, max_bytes: int) -> tuple[JsonValue | None, list[DebugProjectionIssue], bool]`：bool 表示整体省略，issue 也计字节；采用有界遍历/编码，不先全量 sanitize 巨物再测长度，不调用任意 repr/str。
- Task 4 才在 `node_debug.py` 新增 `_project_debug_result(outcome: _SingleNodeOutcome, *, prepared: PreparedNodeDebug, recorder: MemoryRunRecorder) -> DebugResult` 组合方法。`debug_projection.py` 只消费纯 payload/共享 DTO，不 import `node_debug.py`、PreparedNodeDebug 或执行器，避免服务与投影循环导入。Task 3 不预先声明或 import 尚不存在的 outcome，不复制 outcome。

- [ ] **Step 1: RED。** 两线程同 key/不同 execution_id、同 run 多轮、不同 run/loop activation、child父链配对；1000 与 1001 activation、UTF-8 字节阈值±1、start/finish更新超限、已拒身份无新增旁路。输入/meta 500、输出/error 10000截断/secret文本与键脱敏，记录不可影响原对象。NaN/循环容器/抛错 __str__/深list/巨大object 明确省略；缺 finish 保留 running，collector异常标 incomplete且有根终态，根 failed partial 只作诊断。

  `test_result_budget_uses_utf8_bytes`：
  ```python
  projected, issues, omitted = _project_debug_payload(["界"] * 1_000, max_text=10_000, max_bytes=128)
  assert omitted is True
  assert projected is None
  assert any(issue.kind == "payload_omitted" for issue in issues)
  ```
- [ ] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_memory_run_recorder.py tests/unit/workflow/test_debug_projection.py -q`。
- [ ] **Step 3: GREEN。** 增量字节计账与有界配对；容量满停止接纳，已接纳更新预算不足省略payload保留可容纳身份/真实状态。root outcome 独立有界兜底，process_reasons 去重；outputs/diagnostic 共用独立 result_bytes，超限 null/result_omitted/issue；禁无界错误、meta/tokens/log副本和路径列表。
- [ ] **Step 4: focused/回归并 refactor。** 新测试、既有 db recorder/SSE 脱敏用例，完整 unit/lint/typecheck。复核不写库、实际byte预算、非JSON安全性、线程配对与collector容错；不得改正式审计截断来迎合新测试。
- [ ] **Step 5: 提交实际任务文件。** `feat(workflow): collect bounded in-memory debug records`。

