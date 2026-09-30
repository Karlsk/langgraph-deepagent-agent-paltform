# P6-01B · 工作流 SSE 与实时画布设计

> 状态：书面设计及独立实施计划已获用户确认，获批范围已实现、独立复核并完成七维技术验证（2026-09-30），产品/测试 `b8dee89`；最终验收及文档收口核对见[报告](../../changelog/workflow-reimp/evidence/p6-01b/verification-report.md)。`CONTRACT-v2` v2.6.1 的冻结语义不变。P6-01A 已验收；P6-02 单节点调试与 P6-03 snippet 尚未实施。
> 依据：[P6 进度及逐项裁决](../../changelog/workflow-reimp/p6-progress.md)、[候选清单](../../changelog/workflow-reimp/spec-p6-streaming-debug-snippet.md)、[最高契约](../../changelog/workflow-reimp/CONTRACT-v2.md)、[01B 专项 EXP](../../changelog/workflow-reimp/p6-01b-exploration.md)。

## 目标与使用场景

用户在已发布的 workflow AgentApp 中提问时，过程区按实际完成顺序展示本轮每个节点的名称、`llm`/`tools` 分类、状态、耗时和经过审计规则处理的输出；最终 `answer` 独立出现在回复区。确定唯一终端 LLM 是回复源且模型支持真流式时，回复逐 token 增长；否则完成后一次给出权威答复。用户在 P6-01A 的 v2 task 编辑器试运行时，画布按每次节点执行更新状态和轮次，最后获得原 `/tasks` 语义的完整业务 outputs。两条路径断线后都由服务端继续执行并保存 run/node 审计，短期事件可按游标补读，不自动重跑。

成功的边界是：节点过程与业务答复不会混淆；并发、loop 和子流的每次执行可区分；异常、重试、断线及缓存故障不会制造假成功、重复答复或越权补读。长期历史以 `workflow_runs`/`workflow_node_runs` 为准，不增加第二份 Think 原文表。产品代码测试不访问真实外网或真实 LLM。

## 已选方案及替代方案

采用用户已确认的**同步 registry + 运行级事件桥接器**。`WorkflowRegistry.execute_workflow`、`NodeDeps`、`EventSink.emit`、`RunRecorder` 等公开签名及六步审计顺序不变。引擎通过调用范围内的 `ContextVar` 找到本次运行的 sink；同步节点/子流向它投递事件，宿主桥接器把事件安全交给异步队列和短期缓冲。进程共享 registry/编译图绝不为请求改写 `NodeDeps.event_sink` 或节点实例字段。

两个未采用的路径：把整个引擎改成 async `astream` 会改变冻结接口，并牵动子流、loop 与审计顺序；只在 HTTP 层读取完成态审计轮询无法做到实时 token 和节点结果，也不能精确表达并发完成顺序。技术 EXP 当时只证明候选桥接方式在玩具图和现有 chat generator 中可行；最终真实 registry 接线与产品链证据另见验收报告。

## 事件、审计与数据流

引擎 `RunEvent` 保留现有字段并提出增量字段：`execution_id`、`root_run_id`、`parent_run_id`、`parent_node_key`、`sub_run_id`、`attempt`、`error`、`content` 和 `workflow_id`。新增事件 `run_started`、`answer_delta`、`answer_reset`，既有 `node_started`、`node_finished`、`run_finished` 落实发射；公共 SSE 帧由宿主投影，绝不把未经处理的 `RunEvent.outputs` 直接发送。`NodeMeta` 增加默认空的 `execution_id`，普通节点进入模板时生成，loop 的合成审计边界按其 activation 生成；同一次调用的 start/finish 使用同一 ID，重试 attempt 和 loop iteration 单独记录。节点审计行的既有 `meta` JSON 保存该 ID，便于实时画布与完成态审计对齐；历史行没有 ID 时继续以审计行主键识别。

`node_started` 在 `recorder.start_node` 之后、业务节点之前发出；`node_finished` 在 `recorder.finish_node` 之后发出；`run_started`/`run_finished` 同理相邻于 run 审计写入。审计端口仍是 best-effort：故障不使业务 run 失败，事件真实反映业务状态；事件端口故障也不得成为业务失败。loop 的 `_LoopAudit` 合成行、并行 `Send` 实例和子流独立 run 均进入同一桥接器。并行结果按实际完成时刻入队，不按 DSL 节点列表重排。子流事件带自身 run ID 与根/父关系，父节点的 `sub_run_id` 在完成事件中出现。P8 尚未交付的 dispatch 精确业务轮次仍按 P3/P8 边界，不以本阶段事件伪造。

宿主使用 `DbRunRecorder._sanitize(..., max_len=10_000)` 的同一投影策略处理每个节点 outputs/error；过程区展示 `llm` 仅指 `LLMNode`，其余已运行类型归 `tools`。最终 task 业务 outputs 按 `/tasks` 原契约返回，不施加审计截断；回复区最终 `answer` 使用 `RunResult.output.answer`，与节点过程文本分离。新事件向旧 deepagents App 保持兼容：它们继续使用原 `message/tool_call/summary/interrupt/done` 帧。

## 真流式 Answer 与终态

仅当 chat 未声明 `outputs.answer`，且静态拓扑及 Answer 出口能证明**唯一 `is_answer=true` 的外层终端 `llm` 节点，其 `response` 直接成为本轮 Answer**、不经后续转换、分支、loop、并发择优或子流投影时，才为该根 run 启用模型 `.stream()`；其他情况沿用现有 `.invoke()`，在图完成后一次发送 `answer_final`。策略只绑定根 run 的 node key，不能让子流中的同名节点抢占回复。不能用节点声明顺序或最终 channel 猜测。`react` 内部 LLM 本阶段不承诺增量 Answer，仍会作为节点过程结果出现。

符合条件的模型由 `.stream()` 迭代这一处发送 `answer_delta`；callback 仍负责 tracing，不作为第二个 SSE token 源。首个**非空可展示文本片段**暂存，到第二个真实文本片段到达再发增量；空内容/usage 元数据块不计数。若模型只返回一个完整文本片段，则直接走最终一次答复，不能把单条结果切字冒充真流式。同一 LLM attempt 若已发 token 后重试，先发 `answer_reset` 清除未确认文本，再发新 attempt；最终失败同样清除并发送失败终态。节点完成后以实际 `RunResult.output.answer` 发一次 `answer_final`，前端以它**替换**暂存 token 文本，避免 token 聚合差异或 wrapper 最终消息造成重复。Langfuse callback、usage、tenacity 重试及节点审计继续有效。

一个 SSE 任务只运行一次，后台处理完成时生成且只生成一帧 `done`；`done.status` 表示**本次对客户端的交付状态**，`run_finished.status` 表示对应工作流业务 run 的审计终态。task 无包装图，正常情况下两者一致；chat 可能出现内层 run 成功、外层等待完成的 checkpointer/结果投影失败，此时根 `run_finished=success` 而 `done=failed`，不能篡改已落库业务结果。现有后台尽力写入的 L2 不改变交付状态。`done.workflow_status` 保留已知的根 run 业务状态供前端解释，根 run 未启动时省略。task 成功在 `done` 前有 `task_result`（完整 outputs、run_id、version、duration）；chat 只有整轮交付成功才有 `answer_final`，检查点失败时清除未确认回复。启动前的鉴权、kind、输入或缓存预检错误维持 HTTP 401/403/404/409/422/503，不建立 SSE；启动后错误使用脱敏 `error` 和 failed `done`，不产生假成功 payload。关闭浏览器连接不取消执行任务；传输已断或缓存又失效时不能保证客户端收到 `done`，只由有权审计提供最终状态。

## 缓冲、游标与权限

以下保留冻结设计时的背景与要求；当时吞异常的任务缓存路径已按 01B 改为严格操作，最终故障证据见报告。

现有 `task_buffer` 的任务元数据/事件列表和 5 分钟完成后 TTL 可复用，但缓存写入必须可确认。现有 `ValkeyCacheService.hset/rpush` 吞异常，离线反例证明 `create_task()` 可能误报成功；01B 要使仅供任务缓冲使用的严格操作在无客户端/写失败时显式失败，保留普通记忆缓存的尽力行为。开流前先完成定义/输入预检，**原子写入**任务元数据、`task_init` 首帧、`replay_state=pending` 及 3600 秒运行中安全 TTL，确认后立即创建独立后台 pump，然后才返回 StreamingResponse。即便响应生成器尚未首迭代便断线，pump 也只运行一次并最终关闭任务；初始化无确认则 503 且不运行，可能已写入但确认丢失的孤立缓存只等待安全 TTL 过期。运行中每 60 秒续期并记录心跳，完成后改设 300 秒 TTL；进程崩溃/永久卡住不会留下永久键。单进程开发可用内存实现；多进程部署的跨进程补读要求配置共享 Valkey，不能把每进程内存缓存宣称为跨实例可靠。

初始 `task_init` 告知 `task_id`，task 路径同时告知预分配 `run_id` 与所选版本。每帧在写缓存**之前**分配该任务自 0 递增的 `seq`，稳定身份为 `(task_id, seq)`；在线帧和缓冲内帧必须保留同一身份。客户端只推进**最后连续已展示的序号**：若看到 10 后先收到 12，暂存 12 并从 cursor=11 补读，拿到 11 才依次展示二者；按身份去重，不能按最大收到序号跳过 11。Valkey `RPUSH` 超时可能是“已写入但确认丢失”；第一次写入结果不明也标记 `replay_incomplete=true`，停止该任务后续缓存写入，继续向在线连接发送带原序号的事件。因此列表是已确认连续前缀，**最多再含这一次不确定帧**；其余在线帧不缓存。缓存完整时列表索引等于 seq；结果不明后 `next_cursor` 只是列表下一索引，不能被解释为已覆盖所有在线事件。若恢复补读读到该不确定帧，稳定身份让客户端去重；未读到则不虚构已保存。

跨进程读侧采用保守证明：初始 `replay_state=pending`，只有此前所有帧写入已确认且 `done` 与 `replay_state=complete` **原子写入**后才报告完整。任一 append 失败/结果不明，生产者本地设置不可复位的故障位，禁止最终标记 complete，尽力写入 incomplete；若故障标记也失败，另一进程仍只能看到 pending，不能凭连续前缀或旧 `running` 状态推断完整。updates 同时返回 `replay_state=pending|complete|incomplete` 与 `replay_incomplete`；pending 且心跳有效可继续补读现有前缀，但表示尚未证明完整，心跳失效/过期后返回 incomplete 或 503。只有完整终态帧及完成标记都可读时才是 complete。以“append 和标记写都失败→Valkey 恢复→另一个进程补读”作为强制故障测试。缓存故障不修改业务 run 的成功/失败状态。在线队列有界；断线后不再入在线队列，队列满时终止该连接投递，客户端从最后连续序号补读，不能阻塞业务节点或无限积压内存。若缓存也不可用，只能退回有权审计，不能宣称终态帧已交付。

聊天继续复用 `/chat/stream`、`/chat/stream_async`、`/chat/updates`、`/chat/task_status`：两个启动入口必须共用同一 workflow 帧投影、Answer 校准、任务缓冲及一次执行语义，异步入口直接返回 task_id 后由 updates 补读，不能把未知过程 chunk 回退成 `message`。仅 `features.streaming=true` 的 workflow App 增加过程与 Answer 帧；会话所有权检查不变。task 新增 `POST /workflows/{id}/tasks/stream` 与按 task_id/cursor 补读的 `GET /workflows/{id}/tasks/updates`，均鉴权、独立限流；补读按任务创建者 ID（管理员可查）及 workflow_id 绑定核对，未知或无权一律 404。最终审计查询继续使用现有 run 权限，不用缓存身份绕过。`task_init` 与后续事件短存；长期只留既有审计。SSE 客户端收到过程节点完成帧时更新画布运行实例，使用稳定 node.key 定位、execution_id 区分重复执行，选择节点可见脱敏输出；task 结束仍可读 P6-01A 完成态叠层。

## 验收与阶段边界

先用假 LLM、离线缓存故障替身和真实 registry 编译图验证串行、fan-out、串并行 loop、子流、同一 registry 的两个并发根 run：节点 start/finish 一一配对、顺序与审计一致、输出脱敏、轮次/父子链正确。再以隔离 PostgreSQL checkpointer 路径验证聊天断开后只执行一次、最终历史/审计可见，以及内层成功而检查点写入失败时的双层状态；以模拟 Valkey 适配层异常验证开流前 503、`RPUSH` 已写却确认失败、流中补读缺口和业务结果独立。API/前端测试覆盖 `/chat/stream_async` 同构、首帧前断开、初始/续期/完成 TTL、慢客户端有界队列、任务 4xx、鉴权/限流、游标去重、Answer 重试/校准、画布与过程区交互；全量 lint/typecheck/单测/集成和新增代码覆盖率 ≥80%。EXP 只算技术前置，不代替这些测试。

本设计不增加 DSL 节点类型或持久 Think 表，不改变已冻结的 registry、recorder、EventSink、NodeDeps、RunContext 公共签名。新增的 `RunEvent`/`NodeMeta` 字段及 SSE 帧/API 已随用户批准的 01B spec 冻结于 `CONTRACT-v2`；实施计划随后单独确认并按 TDD 执行，整段复核发现的四项问题已经唯一集中修复与限定复核关闭。P6-02/03 在 01B 验收后各自走独立 spec/计划/验收。

最终证据保留范围：广泛集成历史 exit 1 与最终受影响 PG9/未变化场景的适用性；907 前端全量和最终测试 fixture 加载修正的 19 项补证；325 SQLite warning 的部分归因；历史环境/证据限制。部署 Valkey 的性能、真实模型平台、历史清理并发等不由离线产品链测试证明。
