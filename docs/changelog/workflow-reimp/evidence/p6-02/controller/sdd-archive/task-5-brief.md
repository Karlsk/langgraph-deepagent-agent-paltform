## Task 5: API 入站、DI 与断线生命周期（TC-P6-02-05）

**Files:** Modify `app/workflow/api.py`、`app/core/config.py`、`app/services/workflow/node_debug.py`；Create `tests/unit/workflow/{test_api_node_debug.py,test_node_debug_lifecycle.py}`。

**Interfaces:** 两新 async 路由消费 Task 1 DTO 与 Task 2/4 服务，路径/信封依 spec。`_read_debug_body(request: Request, *, max_bytes: int) -> bytes` 在JSON解码前累计真实bytes，超过即413；不能先由FastAPI完整解析请求体再查限额。host `NodeDebugWorkers.submit(action: Callable[[],DebugResult]) -> asyncio.Task[DebugResult]` 持活跃task至真实结束；`async wait(task: asyncio.Task[DebugResult]) -> DebugResult` shield客户端取消；仅生命周期集合，无查历史方法/缓存。execute 先消费 _prepare_node_debug_execution 的 report，ok 后才 submit；prepare 不提交任何执行任务。

- [ ] **Step 1: RED。** prepare/debug 401/403/429/404/413/422/503均zero node/recorder；每个独立rate key、默认20/min。schema未知键、身份/hash/unpin/缺值、安全/provider问题定位无敏感回显。实际流式请求无Content-Length、虚假短头及UTF-8阈值±1；decode前413。runtime成功/failed/timeout/省略JSON含spec全部字段，200不把failed当success。

  `test_body_limit_before_json_decode` fixture `oversized_request: Request` 的 receive 分两块返回实际129字节、伪Content-Length=1，断言：
  ```python
  with pytest.raises(HTTPException) as rejected:
      await _read_debug_body(oversized_request, max_bytes=128)
  assert rejected.value.status_code == 413
  assert node_calls == 0
  ```
- [ ] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_api_node_debug.py tests/unit/workflow/test_node_debug_lifecycle.py -q`。
- [ ] **Step 3: GREEN。** 新配置五个正整数量及两限流键；管理员DI、读事务worker，节点执行不持DB session。能力deps从宿主现有注入factories/resolver只读获取，clone新NodeDeps并明确替换recorder/event sink；tracing仍走正式宿主adapter，不import app.main/初始化全局。worker先启动并受跟踪再等待JSON；成功/异常finally删除引用，响应断线不取消底层调用。
- [ ] **Step 4: transport/回归验证。** 实际ASGI receive/send断线而非仅mock AbortController：开始一次→断开→worker真正完成/失败→集合归零；late无自动重跑。终态交付serializer故障安全500；readonly事实异常503发生启动前。新测试及旧tasks/chat/SSE/auth/validation/publish，完整unit/lint/typecheck。复核无Valkey/DBrecorder/checkpointer旁路、fake能力只调用一次。
- [ ] **Step 5: 提交实际任务文件。** `feat(api): expose temporary node debug endpoints`。

