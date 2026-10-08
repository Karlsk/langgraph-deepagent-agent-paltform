## Task 0: 关闭 EXP-P6-02（先于依赖执行器）

**Files:** Create `tests/unit/workflow/test_p6_debug_exploration.py`、`docs/changelog/workflow-reimp/p6-02-exploration.md`；更新既有 api-exploration-1x 索引与 CONTRACT §7 状态。只测试/文档，不改产品。

**Interfaces:** 消费实际 BaseNode.build_runnable、registry._selected_versions、运行 ContextVar、_workflow_trace 与 fake 模型/离线 SDK。产出 EXP 的命令、依赖版本、断言、观察与适配配方；没有新产品函数或公开端口。

- [ ] **Step 1: 编写表征探针。** 真实 Python/LLM Runnable 在 threadpool 调用，设置并复位 run/stack/active definition；body 私有 cursor 保存 index+1，NodeMeta 对外为 0；真实 subworkflow→pinned task→loop/并行完整执行，根/子身份和 parent_node_key 正确。两个重叠根分别追踪 callback/span/token，失败/soft timeout 后所有 token 回到原值。测试不以手工回调代替真实 SDK 链。

  `test_real_runnable_body_identity` 的记录器捕获真实 finish_node 参数，断言：
  ```python
  assert recorded_meta.iteration_index == 0
  assert recorded_meta.execution_id is not None
  assert recorded_ctx.mode == "single_node"
  assert _RUN_CONTEXT.get() is original_context
  assert _RUN_STACK.get() == original_stack
  ```
- [ ] **Step 2: 运行探针并记录观察。** `uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -q`；期望全部表征成立。不存在的新实现不是 EXP RED，不为制造失败删除旧代码。观察偏差时只补探针/说明，不绕过节点模板。
- [ ] **Step 3: 形成配方与门禁记录。** 记录已安装 API/版本、模拟游标的真实 channel、callbacks 合并、根栈/active-definition/deadline/reset 顺序和边界；如反例要求变更冻结行为，报告并等待裁决。EXP 只证明可行性。
- [ ] **Step 4: 验证与独立复核。** 完整 unit/lint/typecheck，复核离线 guard、根/子链及失败清理；原始证据可读后才将索引和 CONTRACT 的 EXP 状态改 CLOSED。
- [ ] **Step 5: 提交本任务明确文件。** conventional commit `test(workflow): close single-node debug exploration`；不得提交执行器产品代码或提前关闭 TC-04。

