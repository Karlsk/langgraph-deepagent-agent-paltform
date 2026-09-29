# P6-01B · SSE / checkpointer / 断线专项 EXP

> 日期：2026-09-28—29；基线：`workflow-reimp` `0fe2085`，工作区起始干净。状态：**SSE/checkpointer/断线的原生 API 可行性已验证；真实 registry→wrapper→HTTP 事件接线及完整验收仍待 01B 实施。报告形成时书面 spec/事件契约尚未获批；现已于 2026-09-29 获批并冻结，实施计划待审，产品编码未开始。**
> 范围：验证 LangChain token 行为、线程上下文、会话检查点、实际 `chat_stream` generator 关闭路径和游标补读的基础能力。以下脚本均为标记为 throwaway 的离线探针，不是产品实现或最终验收测试。

## 探索问题与方法

已确认的产品方向见 [P6 进度](p6-progress.md)：同步 `WorkflowRegistry.execute_workflow` 签名与审计顺序不改；聊天节点过程逐节点推送、确定来源时独立 answer 逐 token；断线后继续执行、短期游标补读、完成后以 `RunResult.output.answer` 校准。候选 [Spec-P6 §6](spec-p6-streaming-debug-snippet.md) 要求先证明 SSE 与 checkpointer 的交互。

探针使用本机安装的 `langgraph 1.2.11`、`langchain-core 1.5.4`、`langgraph-checkpoint 4.2.0`，假模型、内存缓存及仅监听 `127.0.0.1:15449` 的隔离 PostgreSQL 测试容器；没有访问外部网络或真实 LLM。PostgreSQL 探针校验 URL 的 host/port/库/用户和服务器实时库/用户/容器内端口，只写唯一 `p6-01b-exp-*` 检查点 thread，并在 `finally` 删除该 thread；容器内 `inet_server_port()` 是 5432，宿主映射端口是 15449。首次守卫误把两端口视为相同，因断言失败未执行 `setup()` 或图；确认端口映射后重跑通过。

| 问题 | 实测结论 | 可复跑探针与原始输出 |
| --- | --- | --- |
| `.invoke` 与 `.stream` 能否提供真实增量？ | 同一 `FakeListChatModel("abc")` 下，`invoke` 的 `on_llm_new_token` 为空，`stream` 为 `a,b,c`。当前 `LLMNode._invoke_with_retry` 调用 `.invoke`，不能假定已有 token 流。 | [模型/线程探针](evidence/p6-01b/exp/p6-01b-exp.probe.txt) · [输出](evidence/p6-01b/exp/context-and-tokens.log) |
| 同步 worker / 并行 LangGraph 节点的运行上下文会串线吗？ | 两个重叠玩具图 run 的 `ContextVar` 分别到达各自 fan-out 分支，内存检查点也按 `thread_id` 隔离。这支持运行级上下文桥接的设计假设；真实编译图的 loop/Send/子流/失败和进程共享 registry 隔离仍须在生产测试证明。 | [模型/线程探针](evidence/p6-01b/exp/p6-01b-exp.probe.txt) · [输出](evidence/p6-01b/exp/context-and-tokens.log) |
| 关闭 SSE 消费者后，独立执行与内存检查点能否共存？ | 探针把工作线程停在首 token 后，确认生产者仍未完成；显式关闭异步消费者，再放行工作线程。后台只执行一次，游标 1 在内存事件列表补到剩余 token、最终 answer、终态；检查点保存 `abc`。这是玩具图/列表，不是生产 HTTP/Redis。 | [内存检查点探针](evidence/p6-01b/exp/p6-01b-disconnect-exp.probe.txt) · [输出](evidence/p6-01b/exp/memory-checkpoint-disconnect.log) |
| 生产所用 `AsyncPostgresSaver` 是否保持结束状态？ | 同样在首 token 后关闭异步消费者、确认生产者未完成再放行；隔离 PostgreSQL 上一次执行，游标 `1..4` 来自探针内存列表；新的 saver 连接能重新读到最终检查点答复 `abc`，随后删除该 thread。它不证明 Redis 或进程崩溃恢复。 | [PostgreSQL 探针](evidence/p6-01b/exp/p6-01b-postgres-exp.probe.txt) · [输出](evidence/p6-01b/exp/postgres-checkpoint-disconnect.log) |
| 现有聊天 SSE generator 的断开分支是否真的留下 producer？ | 让伪 runtime 发出首帧后停住，关闭实际 `chat_service.chat_stream()` generator，此时 producer 尚未结束；放行后事件缓存记录第二帧和 `done`，伪 runtime 仅调用一次。使用 SQLite 测试替身与伪缓存；没有模拟真实 HTTP 传输。 | [实际聊天服务探针](evidence/p6-01b/exp/chat-service-disconnect.probe.txt) · [输出](evidence/p6-01b/exp/chat-service-disconnect.log) |
| 现有 Redis 缓存失效语义是否符合已确认方向？ | 伪缓存下 `create_task` 失败会返回 `False`，但聊天主路径目前忽略该返回值；`push_event` 中途失败被记录后吞掉，不能再承诺完整补读。游标从实际已收帧的下一序号开始可避免重复。 | [缓存探针](evidence/p6-01b/exp/p6-01b-buffer-exp.probe.txt) · [输出](evidence/p6-01b/exp/buffer-failure-cursor.log) |
| 真实 Valkey 适配层是否把写失败传给缓冲层？ | **没有**：`ValkeyCacheService.hset/rpush` 自己吞异常并返回 `None`。离线故障客户端下 `create_task` 仍误报 `True`，`push_event` 也无法报告失败。因此生产 503 与中途补读缺口不能只靠现有 `task_buffer` 返回值实现，需在 01B 引入可观测的严格写入边界。 | [真实适配层反例](evidence/p6-01b/exp/p6-01b-valkey-swallow.probe.txt) · [输出](evidence/p6-01b/exp/valkey-swallow.log) |
| 当前相关产品基线是否健康？ | registry 审计、loop 审计、LLM callback、chat 包装图 Answer/memory 的 55 个 unit 测试通过。 | [基线输出](evidence/p6-01b/exp/baseline-unit.log) |

## 结论与实施门槛

**运行级桥接器是有实验支撑的候选方案，尚未在现有 registry→wrapper 接线上得到端到端证明。** 现有冻结的同步 `execute_workflow` 签名无须先行修改即可提出该设计：执行线程向异步队列投递，事件缓存按严格递增序号供 SSE/游标补读共用；包装图检查点保存会话状态，不把连接断开解释为重跑。生产 registry 是进程共享且编译图缓存节点实例，绝不能按请求改写共享 `NodeDeps.event_sink`；必须把 sink 与本次 run 绑定并在并发/子流测试中证明隔离。逐 token 的安全来源要由已冻结 Answer 语义保守判定；模型不支持真流式、分支/loop/后处理或来源不唯一时，完成后发送一次权威 answer。

EXP 只关闭 API/线程/检查点的**技术可行性**，不宣称现有产品已满足 SSE。书面 01B spec/CONTRACT 必须冻结每次节点执行的唯一标识与配对、节点输出脱敏/截断、chat/task 帧和游标去重、LLM 重试时部分 token 清除、`RunResult.output.answer` 最终校准、失败终态、缓存启动失败 503 与中途失败降级。生产测试仍须用真实 `WorkflowRegistry` 编译图验证串并行 loop、fan-out、子流、两个并发根 run、审计顺序；以真实 `AsyncPostgresSaver` 和模拟 Redis 故障覆盖断线/重放。EXP 的玩具图不代替这些验收。
