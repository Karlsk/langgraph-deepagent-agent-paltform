# P6-02 execution context

Plan approved by user on 2026-10-02, baseline f35d569, branch workflow-reimp, direct current checkout. Read target spec and highest CONTRACT-v2 fully before task work.

## Global Constraints

- 仅 TC-P6-02-01..07 与 EXP-P6-02；五类可执行节点 llm/http/python/react/subworkflow、合法 loop body；loop 容器拒绝。根前驱/后继/条件/join/loop 调度零执行，P6-03/P7/P8 不提前实现。
- 已创建根允许未保存草稿；原表达式、正式解析/输出/安全/tracing/深度/次数规则保持。根只检查实际相关输入；子 task 完整引导及校验。无法证明相关原作用域时拒绝，不能改图或全量校验后筛错。
- 根/子流 `mode=single_node` 请求内存记录；不写定义三表、版本、引用、审计两表、镜像、Valkey、聊天或持久化 checkpoint，不提供查询/补读，不保存浏览器历史。真实模型/HTTP/工具行为及部署 tracing 仍生效。
- 预算 `min(WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS, definition.features.timeout)`，部署默认 600 秒；更短节点/子流期限有效。soft deadline 不强杀同步调用，超期返回 failed/TIMEOUT；断线不取消已启动工作、不自动重跑。
- 两入口实际入站上限默认 2,097,152 字节；过程默认 1,000 次 activation 及 2,097,152 字节；最终结果另 2,097,152 字节。收集时限额，标记/配对状态同样有界，展示超限不改业务终态。inputs/meta 文本 500、outputs/error 10,000 字符。
- 管理员 prepare/debug，各独立 `20 per minute` 默认限流；执行前 4xx/503 无执行，已启动业务失败 200/data.status=failed；宿主协议故障仍可 500。DTO extra=forbid，definition 复用现有容差。
- 公共 registry/GraphBuilder/BaseNode/RunRecorder/NodeDeps/RunContext/RunResult/resolver 签名及数据类不变；引擎仅自身/第三方，宿主 DTO/数据库/投影不反向导入引擎。所有新 imports 在文件顶部，structlog/tenacity/限流遵循 AGENTS.md。
- 每任务 RED→GREEN→REFACTOR、完整 unit/lint/typecheck；相关前端 Vitest/type-check/build。新增可执行代码覆盖率 ≥80%，最终同快照七维验收；零真实外网/LLM。
- 当前分支顺序实施。任务实施者不再委派；主代理依次派新的独立契约复核者、质量复核者，重要问题关闭后进入下一卡，最后一次整段复核及必要限定修复复核。不 push/merge/deploy/reset。
- 每次提交前检查 status/staged diff，只暂存本任务实际文件，不使用整个 app/tests 的无差别 git add。持久保存原始失败、命令/exit/source hash、复核及裁决代价，再清理本次临时 workspace；不能删除前阶段保留的测试资源。

## Review Focus

1. **迟到响应的错误旁路**：草稿修改后旧 422/401 仍可能通过全局拦截器弹错或改状态；Task 6 测 request generation/abort、旧 success/error 与认证不重发，当前面板和交互提示都不得被旧请求污染。
2. **“只读”装配的隐含写入**：现有 `_refresh_current_definition` 会更新全局 registry，既有 pg_engine fixture 会清表；Task 2/7 显式证明调试装配不调用这类路径，验收 fixture 只能建/清本次隔离样例，不能清已有数据。
3. **结果是有限 JSON 的前提失败**：Python/工具可产生 NaN、循环对象、巨大多层容器或危险 __str__；Task 3/5 在有界投影时显式省略，不调用任意对象 repr、不丢失真实终态，字节数包括多字节中文。
4. **外部 pin 变动与混用**：prepare 后新 PUT、同子流两版本、旧根、已删除当前根、无关损坏子流；Task 2/4 测精确版本隔离和相关范围，不因 hash 一样跳过事实复核或回退最新。
5. **身份只在 VarPool 看起来正确**：body 样例能读 index，但 NodeMeta 未标轮次，或子 deadline/collector 回到下一请求；Task 0/4 用真实 Runnable、子 registry 与重叠线程证明身份/父链/trace/期限及 finally reset。

## 文件与接口边界

| 文件 | 责任/任务 |
| --- | --- |
| `app/workflow/validation.py`、按需 `topology.py` | TC-01 私有目标分析、共享规则、绑定校验与引用描述；现有完整入口行为不变 |
| `app/schemas/workflow_debug.py` | TC-01 全部 HTTP DTO；spec §3 单点模型，不复制 DSL/RunResult |
| `app/services/workflow/node_debug.py` | TC-02 只读装配/hash/准备；TC-04/05 依赖组合、执行计划与 worker 生命周期 |
| `app/services/workflow/memory_run_recorder.py`、`debug_projection.py` | TC-03 请求内 RunRecorder 与字节预算/脱敏投影 |
| `app/workflow/single_node.py` | TC-04 私有隔离执行入口与纯内部 outcome；只依赖本包/第三方 |
| `app/workflow/graph_builder.py/registry.py/_audit.py/rules.py` | 仅必要共享私有引导/上下文/timeout 原因观察提取，不改公共接口或业务节点 |
| `app/workflow/api.py`、`app/core/config.py` | TC-05 两路由、DI、入站容量、部署项/限流 |
| `agent-web/src/api/workflow.ts`、`src/workflow/v2NodeDebug.ts` | TC-06 类型化 HTTP 调试客户端与返回 DTO |
| `agent-web/src/composables/useNodeDebug.ts`、`src/views/workflow/panel/NodeDebugPanel.vue` | TC-06 临时状态机、输入表单、结果与树 |
| `agent-web/src/views/workflow/{WorkflowDesignerView.vue,panel/NodeConfigPanel.vue}`、`src/utils/request.ts` | TC-06 画布/当前草稿接线及单次请求禁自动重发/失效处理；保持默认业务请求策略 |
| `tests/unit/workflow/p6_debug_fixtures.py` | TC-01 可重复纯 DSL 样例；合法引用、无关坏配置、body/子流，用现有 fake 能力配方 |
| `tests/integration/workflow/p6_debug_pg_fixtures.py` | TC-07 明确身份、隔离样例/事务与无持久化证明；不依赖清表 pg_engine |

宿主复用 DB recorder 的 `_sanitize` 及安全定位/节点 policy 的纯规则；仅必要时抽取宿主共享 helper，保留旧导出兼容。不得为了复用 import app.main、触发 lifespan 或复制 provider/tool/tracing 实现。私有 dataclass/方法是计划内部接缝，若调整名称须同步全部消费者和测试；不得借私有调整改变上述公共冻结。

## 验证环境与命令约定

从[已保留的完整环境/guard](../../changelog/workflow-reimp/evidence/p6-01b/verification-report.md)恢复本轮临时 wrapper `/private/tmp/p6-02-env.sh`，原始可读副本为 evidence/p6-01b/task-8 下 `p6-task8-env.sh.txt` 和 `network-guard.py.txt`；恢复后修正其所引用路径为本轮 workspace，先做负向 guard smoke。持久保存本轮 wrapper/guard 源码为文本及 hash；不能只设 UV_OFFLINE。若模板或缓存路径缺失，先恢复并验证，不尝试在线下载，不默默使用系统默认环境。

完整环境含 `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache`，已记录真实 tokenizer 缓存目录见[宿主环境交接](../../changelog/workflow-reimp/evidence/p6-01b/controller/backend-offline-env.md)。在 app 导入前确认真实 cl100k_base 可用，guard 覆盖 DNS/socket/SDK、psycopg/native pool/子进程；普通测试 `P6_ALLOW_PG=0`。离线 Langfuse 实验只在 mock transport/exporter 已安装的隔离作用域开启 SDK。

PG 只允许既有 `127.0.0.1:15449/workflow_fix01_test`、用户 `workflow_test`、容器 `codex-workflow-p6-db`、task label `workflow-p6-editor`、live Alembic `w9e5c1a7f3d4`，执行前只读核验；私有配置 `/private/tmp/p6-01a-test-env.sh` 不打印。`P6_ALLOW_PG=1` 仍禁止其余网络。不得先调用会清表的旧 fixture 再验证。新验收用独立样例事务/唯一测试 schema，SQL 与审计比较范围明确；迁移/清理等旧用例如需 broad 回归，应先证明 fixture 只作用本轮隔离 schema，不授权 public/已有业务数据清空。无法安全运行则保留 NOT_RUN 与影响面，不标全量通过。

以下命令约定在计划获批、环境 smoke 通过之后执行；每次真实 argv/环境与 exit 写入 `evidence/p6-02/commands.md`，不将模板当已运行证据。

```bash
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app
```

每任务另跑下方 focused pytest（同 wrapper、`P6_ALLOW_PG=0`；只有实库命令取 1）。frontend 在 agent-web 工作目录运行 `npm test -- <指定测试> --maxWorkers=2`，最终 `npm test -- --maxWorkers=2`、`npm run type-check`、`npm run build`；heavy backend/frontend 顺序执行。全量失败、warnings 与网络隔离准备失败原样保留，不冒充预期 RED。

