# Spec-P6-01B · Workflow SSE、Answer 与实时画布

> 状态：**获批范围已实施、独立复核并完成七维技术验证（2026-09-30）**；产品/测试快照 `b8dee89`，最终验收结论与文档收口核对见[验收报告](evidence/p6-01b/verification-report.md)。契约增补保持 [CONTRACT-v2 §4.12/§4.16/§13](CONTRACT-v2.md) v2.6.1；专项 [EXP](p6-01b-exploration.md)只关闭技术可行性。上位权威：CONTRACT-v2 > 本 spec > [P6 候选清单](spec-p6-streaming-debug-snippet.md)。
> 设计说明：[2026-09-29 P6-01B 书面设计](../../superpowers/specs/2026-09-29-workflow-p6-01b-sse-design.md)；用户已确认的过程、Answer、断线与缓存故障语义见 [P6 进度](p6-progress.md)。

## 1. 范围、依赖与完成定义

01A 已提供完整可执行 DSL v2 编辑器和完成态审计画布。01B 给已发布 workflow AgentApp 的 `/chat/stream` 增加每次节点的过程帧及独立 Answer，给当前定义 task 增加 `/workflows/{id}/tasks/stream` 和实时画布；两条路径都可按短期游标补读且断线不重跑。`features.streaming` 仅控制 workflow chat 的增强，`/tasks/stream` 的显式调用始终开启节点进度。deepagents App 的原聊天帧保持可用，普通 `/tasks` 的 JSON 契约不变。

不包括 P6-02 单节点调试、P6-03 snippet、P7/P8 未注册节点、dispatch 回边精确业务轮次、生产外网 LLM 平台可见性，也不新增 Think 持久表。旧候选清单中“wrapper 直接传 token callback”只是草案，不替代本 spec 经 EXP 选择的运行级桥接。

## 2. 已批准的冻结契约增补

### 2.1 引擎事件与审计身份

`WorkflowRegistry.execute_workflow(...)`、`EventSink.emit(event: RunEvent) -> None`、`NodeDeps`、`RunRecorder`、`RunContext` 的签名保持 CONTRACT §4.11/§4.12；`app/workflow` 仍不 import `app.core`。以下是已冻结的**附默认值追加字段**，旧位置参数/导入路径不变：

```python
# app.workflow.ports.NodeMeta 尾部追加
execution_id: str | None = None

# app.workflow.ports.RunEvent 尾部追加
execution_id: str | None = None
workflow_id: str | None = None
workflow_version: int | None = None
root_run_id: str | None = None
parent_run_id: str | None = None
parent_node_key: str | None = None
sub_run_id: str | None = None
attempt: int | None = None
error: str | None = None
content: str | None = None
```

`RunEvent.type` 新增 `run_started`、`answer_delta`、`answer_reset`；实现现有预留的 `node_started`、`node_finished`、`run_finished`。每次普通节点、loop activation 都有唯一 `execution_id`，同一执行的 started/finished 配对；重试的 `attempt`、loop 的 `iteration_index`、子流 `sub_run_id` 不充当身份。`workflow_node_runs.meta.execution_id` 持久化该值，审计详情原有 `meta` 投影可读；历史行无此键时保留现有审计行 ID 身份。失败节点发送 `node_finished.status=failed` 与脱敏 error；成功为 success。run 事件的 `status` 分别为 running/success/failed。

事件顺序：审计 `start_run/start_node` 调用之后发 started；审计 `finish_node/finish_run` 调用之后发 finished。审计或事件端口自身失败只留下结构化告警，不改变业务状态。子流形成独立 run、共享 `root_run_id` 且带 parent 字段；并行节点按真实完成顺序逐个发结果。普通节点和 `_LoopAudit` 合成 loop 节点都覆盖；不把内部 join/cursor 伪装为业务节点。进程共享 registry/编译节点上不得保存请求级 sink；ContextVar 必须成对 reset，并用重叠根 run、子流、Send/loop 测试隔离。

### 2.2 SSE 帧、游标和终态

宿主统一扩展 `StreamEvent`，SSE 每个 `data:` 为单个 JSON 对象；现有帧字段与 deepagents 行为保留。新类型及最低字段：

| 类型 | 必需载荷和意义 |
| --- | --- |
| `task_init` | `task_id`, `seq=0`；task 路径再含预分配 `run_id`, `workflow_version` |
| `run_started` / `run_finished` | `run_id`, `root_run_id`, `workflow_id`, `workflow_version`, `parent_run_id`, `parent_node_key`, `status`；run_finished 可含 `duration_ms` |
| `node_started` | `run_id`, `execution_id`, `node_key`, `node_type`, `display_kind`, `iteration_index`；事件类型即表示 running；`display_kind=llm` 当且仅当 `node_type=llm`，否则 `tools` |
| `node_finished` | 与 started 同身份字段，另有 `status`, `duration_ms`, `outputs`, `error`, `attempt`, `sub_run_id`；outputs/error 与节点审计同一脱敏和 10,000 字符截断规则 |
| `answer_delta` / `answer_reset` | chat 回复专用；delta 含 `content`、`run_id`、`execution_id`、`attempt`，reset 清掉当前未确认答复 |
| `answer_final` | chat 回复专用，`content=RunResult.output.answer`，前端替换此前 delta 聚合文本，不追加第二份 |
| `task_result` | task 成功专用，含 `run_id`, `workflow_version`, `duration_ms`, 完整业务 `outputs`，与普通 `/tasks` 成功载荷等价 |
| `error` | 已开流后的脱敏错误；不承载凭据/原始异常对象 |
| `done` | 唯一流终态，含交付 `status=success\|failed`、`replay_incomplete`；已知根 run 终态时含 `workflow_status=success\|failed`，尚未启动时省略该字段；chat 兼容既有 `message_count/compressed/interrupted` |

每帧在写缓存**之前**分配任务内递增的整数 `seq`，`task_init=0`，稳定身份为 `(task_id, seq)`；在线与补读的同一帧身份及载荷相同。客户端按该身份去重，维护**最后连续已展示序号**：例如显示 10 后收到 12，先暂存 12、从 cursor=11 补读，得到 11 后才依次展示 11、12，绝不按最大已收到序号跳过缺口。缓存 append 首次失败或确认结果不明（例如 RPUSH 已写入而确认超时）后，停止该任务后续缓存写入；在线帧仍保留原序号并显式携带 `replay_incomplete=true`。缓存列表因此是已确认的连续前缀，最多再含一条结果不明的帧；客户端补读时即使遇到该帧也不会重复展示。`next_cursor` 表示缓存列表的下一索引；缓存完整时列表索引等于事件 seq，写入结果不明后服务端必须报告 `replay_incomplete`，不得把 `next_cursor` 误当作已覆盖所有在线 seq。在线队列有界；队列满则终止该连接的投递，让客户端从最后连续 seq 补读，不阻塞业务执行或无限积压内存。

`run_finished.status` 是对应工作流 run 的业务终态，`done.status` 是本次请求对客户端的交付终态；`done.workflow_status` 保留已知的根 run 业务状态，根 run 未启动时省略。chat 内层 run 成功但外层**等待完成的** checkpointer/结果投影失败时，保留 `run_finished=success`，发 `done=failed`，不能把内层审计改写为失败，也不能发送 `answer_final`。后台任务在整条请求处理完成后生成且只生成一次 `done`；连接可写且缓存正常时可在线收到或补读。传输断开、队列满或缓存同时失效时无法保证该客户端收到 `done`，须以有权审计查询最终状态，不能假称已交付；子流 `run_finished` 不是 SSE 终态。交付成功时 chat 有一次 `answer_final`、task 有一次 `task_result`；交付失败则先清除部分 Answer，再有脱敏 `error` 和 failed `done`，不返回假成功 payload。

### 2.3 HTTP 与权限

- `POST /workflows/{id}/tasks/stream`：登录用户，独立 `workflows_tasks_stream` 限流；body 与 `/tasks` 相同。kind=chat 409、未知 ID 404、输入字段错误 422、缓存初始化失败 503 均在返回 StreamingResponse **之前**发生，沿用统一错误信封。成功为 `text/event-stream`，禁代理缓冲。执行的是开流前已选定的当前 DB 定义和子流 pin 闭包，不因并发 PUT 改跑新版本，且只运行一次。
- `GET /workflows/{id}/tasks/updates?task_id=&cursor=`：登录用户，独立 `workflows_tasks_updates` 限流；返回 `{events,status,next_cursor,replay_state,replay_incomplete,run_id}`，只允许该 task 的创建者或管理员且 workflow_id 匹配。`replay_state=pending|complete|incomplete`，只有完整终态帧及原子完成标记均可读时才为 complete；pending 表示过程仍未获完整性证明，不得当作完整。不存在/越权 404，负 cursor 422，缓冲不可读 503；过期后不承诺 token/过程补读，可凭已知 run_id 调用现有有权审计接口。`/chat/updates` 同样投影这两个完整性字段。
- `/chat/stream`、`/chat/stream_async`、`/chat/updates`、`/chat/task_status` 原路径和会话所有权门槛不变；两个启动入口对 workflow App 共用帧投影、Answer 校准、任务缓冲和一次执行语义，`/chat/stream_async` 返回 task_id 供 updates 补读，不能把未知过程 chunk 当成 `message`。仅已发布并钉选的 workflow App 且 DSL `features.streaming=true` 走增强帧。缓存启动前失败同样 503 且不运行。普通 deepagents / streaming=false 的现行 `message` 兼容，但缓存故障检测与游标去重可共用改进。
- `run_id/root_run_id/node_key/task_id` 都不是授权凭据；不允许利用新的补读入口绕过 P3 会话审计权限。最终审计查询仍由原鉴权管线决定可见性。

任务缓存开流前**原子写入**任务元数据、`task_init`、`replay_state=pending` 及 3600 秒运行中安全 TTL，写入确认后立即建立独立后台 pump，再返回 StreamingResponse；响应生成器尚未首迭代就断线也不取消已启动的唯一业务执行。初始写入无确认则 503 且不运行，可能已写入的孤立记录只能等安全 TTL 过期。运行期间每 60 秒续期并记录心跳，完成后改设 300 秒 TTL；进程崩溃或长期卡住不得留下永久键。`ValkeyCacheService` 的任务缓冲读写在未初始化或命令失败时必须明确报告失败，不能被当前吞异常逻辑误判。开流后缓存写失败，run 继续执行并照常落审计，在线流报告 `replay_incomplete`；任务元数据尽力改为 incomplete，本次运行的本地粘性故障位禁止后来标记 complete。只有先前每帧写入均确认、并把 `done` 与 `replay_state=complete` **原子写入**后，读侧才可报告完整；否则保持 pending/incomplete，过期或心跳失效时明确返回 incomplete/503，绝不把旧连续前缀声称为完整。`replay_incomplete=true` 表示已知缺口或终态仍无完整性证明；运行中且心跳有效的 pending 可为 false，但须显示 pending 状态。单进程内存缓存可用于开发/离线测试；多进程补读部署需共享 Valkey。缓存过期或进程崩溃不承诺完整过程重放，也不触发自动再执行。

### 2.4 Answer 判定与模型调用

只有 chat 未声明 `outputs.answer`、静态证明唯一 `is_answer=true` 的外层终端 `llm.response` 直接成为本轮 Answer，且没有后处理/分支/loop/并发择优或子流投影时，才可把该根 run 的真实 `.stream()` 增量经 `answer_delta` 送出；策略按根 run_id/node_key 隔离，不能误用子流同名节点。其他拓扑在完成后仅发 `answer_final`。以**非空可展示文本片段**计数，至少两个真实片段才发增量；空内容或 usage 元数据块不计数。模型仅给一个完整文本片段时只发最终答复；不得把 `.invoke()` 结果切字冒充 token 流，callback 仅用于 tracing，不能与直接 stream 迭代重复发 token。发生 tenacity 重试时，发 `answer_reset` 后才开始下一 attempt；最终失败清除部分内容。最终 `answer_final` 与 `RunResult.output.answer` 逐字一致；wrapper 的最终 `AIMessage` 只用于 checkpoint/L2，不重复显示。模型 usage、Langfuse 关联、错误映射和审计不回退。

### 2.5 前端投影

聊天过程区按 `node_finished` 的到达次序添加节点 chunk；`node_started` 可先显示 running，随后以相同 `run_id + execution_id` 更新；每个完成 chunk 展示节点、llm/tools 分类、真实结果、状态和耗时。回复区只消费 Answer 帧，不把节点输出拼进回复。断线/刷新根据最后**连续已显示**帧的序号补读并按 `(task_id, seq)` 去重；补读不完整时显示审计入口，不自动重发问题。历史查看通过已有 workflow run/node 审计和权限，不增加 L2 Think 文本。

P6-01A task 画布沿现有稳定 `node.key` 定位节点，运行实例使用 `run_id + execution_id`，并显示轮次、子流层级和审计投影结果；只读完成态叠层仍能工作。任务 `task_result` 显示完整业务 outputs 并保持 run 树入口。在线断流且缓存不完整时显示有权审计入口，不能凭缺帧猜测最终状态。未发布 chat 草稿继续不提供直接聊天入口；P7/P8 节点仍由当前后端能力决定是否可运行。

## 3. 任务卡与 TDD 验收

| 卡 | 实施边界 | RED 行为测试与完成条件 |
| --- | --- | --- |
| **TC-P6-01B-01 事件身份与审计顺序** | `ports/_audit/base/registry/loop` 及 recorder 宿主适配；CONTRACT 已冻结 | 串行、同 key 多轮、fan-out、并行 loop、子流和两个重叠根 run 的 start/finish 身份配对；事件在对应审计调用后；sink/recorder 故障不改变业务结果；`meta.execution_id` 与实时一致 |
| **TC-P6-01B-02 缓存与桥接** | 运行级 ContextVar/线程→async 桥、任务缓冲严格写入和序号 | 真实 Valkey 适配层故障替身下开流前可检测，`RPUSH` 已写但确认丢失时身份稳定且补读去重；首帧原子初始化、运行中续期、完成后 300 秒 TTL，首帧前断线仍只运行一次；append 与缺口标记都失败后 Valkey 恢复、另一进程补读仍不得报告 complete；流中缓存故障不影响业务；有界队列溢出后中间序号缺口从最后连续 seq 补读，缓存同时故障时退回审计；并发隔离与内存单进程可用 |
| **TC-P6-01B-03 task SSE API** | 选定当前定义及 pinned 闭包、预检、`/tasks/stream` 与受权补读 | 401/403/404/409/422/503 开流前无 run；成功一次执行且 outputs 等价 `/tasks`；运行中断线继续、最终审计与画布事件一致；他人 task_id 404，管理员与限流通过 |
| **TC-P6-01B-04 chat 真流式与 checkpointer** | workflow App wrapper/LLM 流式、现有 chat SSE 接线 | 唯一直接终端 LLM 真 token；不确定来源单次最终答复；attempt 失败 reset、最终校准、run 失败无假 answer；`/chat/stream_async` 与同步启动入口同构且不污染回复；隔离 PostgreSQL checkpointer 断线后只一次运行、历史和审计可读；内层成功但外层检查点失败时双层状态准确且无假 `answer_final`；deepagents 兼容 |
| **TC-P6-01B-05 前端过程与实时 task 画布** | chat reducer/过程展示、task stream API/画布叠层 | 节点结果按完成序且输出脱敏、llm/tools 分类、轮次/子流实例不串；答复 final 替换 delta；刷新补读去重、故障显缺口；task 业务 outputs 和完成态叠层保持 |
| **TC-P6-01B-06 跨路径验收** | 用最终产品链而非玩具 EXP 核对、文档收口 | 真实 registry 编译图串并行/loop/子流/并发根 run；离线假 LLM/缓存故障、隔离 PostgreSQL；后端与前端回归、lint/typecheck/构建、覆盖率 ≥80%，独立代码复核与七维报告 |

每卡先行为测试 RED→GREEN→REFACTOR；后端按项目规定运行 `uv run pytest -m unit`、`make lint`、`make typecheck`，相关前端卡运行 Vitest、`npm run type-check`、`npm run build`，最终相关 PostgreSQL integration 及完整回归。新增代码覆盖率至少 80%，零真实外网/真实 LLM。每卡由子代理逐项实施与独立复核，最终整体验收由 `rdp-verification` 完成；状态、导航、报告须与证据一致。用户已选择当前分支工作，不自行 push/merge/deploy。

## 4. 前置门禁和变更管理

01B [EXP](p6-01b-exploration.md) 已验证原生 API/线程/检查点及真实 chat generator 的基础可行性，并发现当时 Valkey 写失败吞异常；它未验证最终产品链。获批 §2 已回写 CONTRACT-v2 §4.12/§4.16/§13；[实施计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)另获用户确认后，按既定子代理逐项实施与复核。最终产品链和冻结公共签名证据见验收报告。实施若发现需改变公开签名或产品语义，仍须先提出差异和影响面，不能私自放宽本 spec。

## 5. 实施与验收记录（2026-09-30）

八项计划任务已实现并逐项复核；整段复核发现的任务恢复协议、非流式模型兼容性、审计弹窗会话切换和连接失效测试同步问题，在唯一一次集中修复与[限定复核](evidence/p6-01b/reviews/final-rereview.md)中关闭。原[整段复核](evidence/p6-01b/reviews/whole-review.md)保留，不以任务测试代替独立复核。

| 原任务卡 | 技术验收 | 证据 |
| --- | --- | --- |
| TC-P6-01B-01 | PASS：事件/审计顺序、执行身份及并发隔离 | [逐卡与 DoD 矩阵](evidence/p6-01b/verification-report.md#tc-and-dod-mapping) |
| TC-P6-01B-02 | PASS：严格缓存、原子终态、连续游标、有界桥接及故障降级 | 同上；真实 Valkey 适配层故障替身 |
| TC-P6-01B-03 | PASS：task 预检、钉选闭包、一次执行、权限与完整业务结果 | 同上；API 与实库产品链 |
| TC-P6-01B-04 | PASS：真流式/重试/校准、两条聊天入口、检查点与非流式兼容 | 同上；隔离 PostgreSQL 与离线模型 |
| TC-P6-01B-05 | PASS：过程/Answer 分离、实时画布、真实首帧恢复及生命周期 | 同上；907 项前端回归及最终受影响 19 项 |
| TC-P6-01B-06 | 产品链、独立复核与七维技术检查 PASS；文档核对结果以报告为准 | 同上；[命令记录](evidence/p6-01b/final-fix/commands.md) |

最终 3168 项后端单元、9 项受影响实库产品链、119 项严格 ResourceWarning 检查及 lint/typecheck/构建/编译通过。新增可执行代码覆盖率为后端 877/927（94.61%）、前端 634/656（96.65%）。前端全量 907 项早于仅测试 fixture 加载方式修正，最终 19 项及类型/构建检查补证；不能写成同一最终测试快照全量重跑。

历史广泛集成命令仍为 exit 1（390 通过、1 个 watchdog 失败）；最终受影响实库 9 项与未变化场景的证据适用性在报告中逐项说明。325 条 SQLite ResourceWarning 未全部证实为基线；缺失历史 RED 原始日志、曾发生的环境联网尝试及测试凭据工具输出事件均保留时间边界。真实部署 Valkey 性能、真实模型平台、历史清理并发、P6-02/03 与 P7/P8 不在本次完成范围；私有 `_run_nested` 的历史示例签名差异保留为文档维护项，不豁免任何冻结公共接口。
