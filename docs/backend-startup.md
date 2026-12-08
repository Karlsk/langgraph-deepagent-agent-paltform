# 后端启动与服务预热

FastAPI 启动等待默认 Agent 和工作区初始化。Workflow 在后台修复引用投影并从数据库加载定义，全部完成后才发布注册表。
加载期间或加载失败后，依赖 Workflow 的接口返回 503。失败或超时后，在底层故障恢复后重启进程以重新加载。

缓存、mem0 长期记忆、Langfuse 鉴权和 MCP 工具分别在后台预热。
这些服务的预热失败或超时会记录降级日志，API 可以继续完成启动。
Langfuse 的 import 阶段只配置客户端和 tracing 回调，不访问鉴权接口。
mem0 同步构造和 Langfuse 同步鉴权在线程中执行，不占用请求事件循环。

## 超时配置

所有配置必须是有限正数；并发数和整数秒配置必须为正整数。

| 配置 | 默认值 | 用途 |
|---|---:|---|
| `STARTUP_WARMUP_TIMEOUT` | 10 秒 | Workflow、缓存、长期记忆和 Langfuse 各自的预热等待预算。也用于 Workflow 启动 PostgreSQL 的单条 SQL 超时（包含锁等待）和记忆首次初始化等待预算 |
| `MCP_WARMUP_SERVER_TIMEOUT` | 5 秒 | 单个 MCP 服务器的预热等待预算 |
| `MCP_WARMUP_TIMEOUT` | 15 秒 | MCP 整批预热等待预算，包含配置查询及队列等待 |
| `MCP_WARMUP_CONCURRENCY` | 4 | 同时预热的 MCP 服务器数 |
| `VALKEY_CONNECT_TIMEOUT` | 2 秒 | Valkey 客户端连接超时 |
| `VALKEY_SOCKET_TIMEOUT` | 2 秒 | Valkey 客户端读取超时 |
| `POSTGRES_CONNECT_TIMEOUT` | 5 秒 | 宿主数据库连接、连接池获取，以及记忆连接超时 |
| `MEMORY_POOL_TIMEOUT` | 5 秒 | 记忆连接池获取和重连预算 |
| `MEMORY_QUERY_TIMEOUT` | 5 秒 | 记忆 SQL 单条查询超时 |
| `LANGFUSE_AUTH_TIMEOUT` | 5 秒 | Langfuse SDK HTTP 超时 |

预热等待超时不等于底层工作立刻终止：同步线程无法通过取消 asyncio waiter 强制终止。
应用关闭时会等待线程收尾。Workflow 查询还有客户端等待超时，连接未返回结果时会被关闭；多次 SQL 的等待可能累计。
这些预算不承诺包含模块导入、必要状态初始化的绝对启动时长。

## 健康检查与降级

- `/live` 返回 `{"status":"alive"}`，不访问数据库或外部服务。
- `/health` 保持原响应结构：数据库可用返回 200，否则返回 503；查询在线程中执行，PostgreSQL 探活 SQL 有 5 秒超时。
- Valkey 不可达时普通缓存允许未命中；客户端保留并可在服务恢复后重连。
- 普通 DeepAgents 的实时 SSE 在 Valkey 回放不可用时继续沿当前连接交付；中途失去回放时保留已收到的回复和审批，并提示断线补读不可用。
- Workflow SSE 和 `/chat/stream_async` 的首帧回放写入必须得到确认，否则在启动执行前返回 503。所有任务的回放读取继续要求缓存可用。
- 长期记忆的预热和首次请求共享一次初始化，失败不缓存，后续请求可以重试。
- MCP 单服务失败不会阻碍其他服务预热；超时只停止预热独占的连接构建，不取消真实请求共享的构建。

## 关闭与诊断

关闭时先取消并等待预热 waiter，再清理 MCP、记忆、缓存和 Langfuse 鉴权线程。
MCP 配置快照使用线程内独立 Session，SQL 超时 5 秒；取消预热后，关闭仍会等待查询线程收尾。
记忆初始化迟到结果不会在关闭后发布；未使用的 checkpoint 连接池不会在关闭时新建。

查看以下结构化日志，可区分必要初始化耗时与服务预热耗时：

- `application_required_initialization_completed`
- `application_ready`
- `service_warmup_finished`（component、outcome、duration_ms）
- `service_warmup_timeout` / `service_warmup_failed`
- `mcp_server_warmup_finished`

## 本次验证（2026-10-12）

- 完整单元测试集：4109 通过，463 个非单元用例未运行。
- 启动及工作流初始化回归：13 通过。
- `make lint`、`make typecheck`、改动文件格式检查及 `git diff --check` 通过。
- 独立代码审查发现的 MCP 取消清理、配置查询线程所有权问题均补充 RED/GREEN 回归测试并修复，复查无剩余严重问题。
- 全量测试尝试：4217 通过；因未配置 `WORKFLOW_TEST_DATABASE_URL`，349 个隔离 PostgreSQL 用例在 fixture setup 报错，另有以下 3 个用例失败：
  - `tests/integration/agents/test_chat_workflow_sse_checkpoint.py::test_disconnect_before_iteration_persists_one_turn_and_success_audit`
  - `tests/integration/workflow/test_history_reset.py::test_reset_fixture_replaces_conflicting_ambient_before_connection`
  - `tests/integration/workflow/test_python_sandbox_pipeline.py::test_guarded_pipeline_does_not_use_ambient_host_engine`

未进行真实网络、LLM 或外部服务联调。当前测试环境没有可选的 `redis` 包，Valkey 超时参数、失败恢复和关闭使用客户端边界替身验证；SSE 严格事务与 HTTP 503 由现有产品链路测试验证。
