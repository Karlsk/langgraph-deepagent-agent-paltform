# P6 立项与实施进度

> 状态：三项已立项；P6-01A 获批范围已完成实施、独立复核和[七维验收](evidence/p6-01a/verification-report.md)。P6-01B 的[书面 spec](spec-p6-01b-sse.md)、[设计](../../superpowers/specs/2026-09-29-workflow-p6-01b-sse-design.md)及[实施计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)均获用户确认，现已实现、独立复核并完成七维技术验证，最终收口结论见[验收报告](evidence/p6-01b/verification-report.md)。CONTRACT-v2 v2.6.1 不变，产品/测试快照 `b8dee89`。P6-02/03 未实施。
> 开工基准（历史）：`workflow-reimp` 分支 `ec4f3a7e793b3b207e67de50529753f76c04c6c9`；预检开始时工作区干净。01A 最终产品及测试修正截至 `aa57009`。
> 来源：[P6 候选清单](spec-p6-streaming-debug-snippet.md)、[上位契约](CONTRACT-v2.md)。

## 已确认约束与决定

- 用户要求按 `rdp-imp` 实施；沿用当前分支，逐任务由子代理实施并独立复核。
- 用户 2026-09-29 确认 P6-01B 两份书面稿，继续使用 Valkey 作为部署缓存组件；不更换 Redis。CONTRACT-v2 v2.6.1 已据此冻结；实施计划随后另获用户确认并执行。
- 用户已选择三项全部立项，按 SSE、单节点调试、snippet 顺序分别推进。
- SSE 聊天呈现采用两条通道：用户希望像 Think/工具调用记录一样按节点逐步发送执行过程；最终确定的 `answer` 单独流入回复。最新裁决要求**每次节点执行完成推送一个节点结果 chunk**，包含节点身份和输出；不再使用此前讨论的“中间文本仅显式标记才展示”方案。开始/结束状态可实时更新。过程节点输出沿用 `workflow_node_runs` 的脱敏与 10,000 字符截断；task 最终业务输出仍沿用原接口契约。能预先确定直接来自唯一最终 LLM 节点时，answer 逐 token 推送；否则或模型不支持真流式时，在完成后一次发送权威 answer。
- 聊天和 task 的 SSE 连接断开后，服务端继续执行并照常落审计；事件短期缓存、按游标补读，不自动重跑。缓存过期只查询最终记录，不承诺补回逐 token 事件。
- 01B 缓存在开流前不可用时返回 503、不启动工作流；若开流后写入失败，业务 run 继续执行并按真实结果落审计，在线流提示过程补读不完整，重连后以有权限的最终审计为准，不将缓存故障伪装成业务运行失败（用户 2026-09-29 选择 A）。
- 用户确认 SSE 设计第 1 部分：保留现有同步注册表公开执行接口与审计顺序；节点按每次执行发可配对事件，宿主运行级桥接器转成异步 SSE 并按审计规则投影输出；聊天复用 `/chat/stream`，task 新增 `/tasks/stream`；`features.streaming` 控制聊天增强，显式 task 流式调用启用进度。
- 用户确认 SSE 设计第 2 部分：并行节点按实际完成顺序逐个发结果；每次执行有独立标识；task 输入错误在开流前沿用 4xx，开流后始终有一个终态；逐 token 答复以最终 `RunResult.output.answer` 校准，失败时移除未完成答复；断线继续执行并短期补读，缓冲不可用时运行前 503。
- 用户将 P6-01 前端范围扩展为完整 DSL v2 可视化编辑器升级，而非只读 task 运行画布。编辑器完整覆盖 P1–P5 已运行可用的 v2 数据结构、六种已注册节点、loop/分支/并发、发布与试运行；P7/P8 尚未注册的节点先无损保留并提供通用配置后备，专用表单随其后端实现接入。该前置子系统须单列设计、任务和验收，不缩减 P6-01 的 SSE 范围。
- 用户确认 P6-01 拆为 01A 完整 v2 编辑器和 01B SSE 两个独立 spec/计划/验收，顺序为 01A→01B；01B 后端探索可先做，前端接入依赖 01A 稳定 `node.key`。01A 设计包含完整 v2 文档作编辑真源、六种节点表单、结构化条件/变量/loop、子流 pin、task/chat、发布/版本、运行实例画布投影。
- 用户确认新增无写入 `POST /workflows/validate` 作为编辑器保存前权威校验，PUT 仍在保存事务内重新校验。书面设计提议补充结构与安全守卫的字段级诊断码，待用户审阅后冻结到 CONTRACT。
- 用户澄清审计与 SSE 投影：`workflow_runs` 保留整次工作流审计，`workflow_node_runs` 保留每次节点执行；SSE 过程区按实际执行顺序呈现每个节点的结果 chunk，LLMNode 归类为 `llm`，其余节点归类为 `tools`。长期查看沿用运行/节点审计，不另造聊天 Think 历史。
- P6 §1 要求 SSE、单节点调试、snippet 各自拆为独立 spec、冻结契约、独立验收，编码前完成设计和计划门禁。
- P1–P5 已在当前分支交付；不在本轮推送、合并或部署。
- 冻结的 `WorkflowRegistry.execute_workflow`、`EventSink.emit`、`NodeDeps`、`RunContext` 和 `RunEvent` 签名不能由实施者自行改变；引擎不依赖 `app.core`。
- 单元测试不调用真实网络或真实 LLM；按项目门禁执行 lint、typecheck、单元与必要集成测试，新增代码覆盖率至少 80%。

## 立项时预检事实（历史基线）

下列条目记录 01A 开工前状态，用于解释设计动机；其中“待新增”“仍是旧 DTO”等不描述当前实现。当前结论以[01A 报告](evidence/p6-01a/verification-report.md)和[01B 报告](evidence/p6-01b/verification-report.md)为准；P6-02/P6-03 的待办仍有效。

- 立项范围已确定，但各项的产品语义、独立 spec、专项门禁和书面计划尚未获批；不能把原候选清单直接当作已批准的实施契约。
- TC-P6-01：AgentApp 已有 `/chat/stream` 和断线后 Redis 事件查询，但 workflow App 目前只向该流发送最终回复；task `/tasks` 仅返回 JSON。`EventSink`/`RunEvent` 已预留，尚无生产事件发射。P3 已验证 wrapper→worker→内层 workflow 的 tracing callback 关联，但尚未验证 token SSE 与断线/检查点语义。
- TC-P6-01 的聊天事件设计必须区分 Think 节点进度/可展示文本与最终 `answer`，避免把中间输出作为最终回复拼接；分支、loop、并行节点的标识和顺序须保留。
- TC-P6-01 的专项 SSE/checkpointer 断线与重连 EXP 尚未闭环；在该门禁完成前不能编码依赖它的流式能力。
- TC-P6-02：审计模型已允许 `mode=single_node`，而当前过期清理仅删除 `mode=debug` 的完整树；P6 所说短 TTL 尚无对应规则，需在独立 spec 中裁决。
- TC-P6-03：`rewrite_ref_paths` 已实现递归引用与模板路径改写；尚无 snippet 导出/导入接口与前端粘贴行为。
- TC-P6-01 前端前置缺口：`agent-web/src/api/workflow.ts` 与 `useWorkflowGraph.ts` 仍是旧 `name/type/config` DTO 与节点白名单，未包含 DSL v2 的 `key/inputs/outputs/kind` 和 loop；旧 GET→PUT 会丢失 v2 顶层字段、节点端口、结构化条件等，必须先确保无损编辑与保存。现有画布不能原样承接“含 loop 轮次的 task 画布试运行”验收。用户已裁决交付完整当前可执行 v2 编辑器；前端基础需作为独立子系统验收。
- 当前编辑器把 node.name 当稳定 key，旧表单将 LLM/HTTP/Python/React 的端口放在 config，子流表单仍使用旧键，边条件是 S7 字符串，执行弹窗仍调用旧 `/execute`。v2 升级须覆盖稳定 key、inputs/outputs 与变量 catalog、loop/fan-out/结构化条件、子流版本钉选、task/chat 元数据与发布/版本/试运行；未知插件节点要无损往返。P7/P8 的 neo4j/assign/merge 尚未在节点工厂注册，不能伪装成现有可运行能力。
- 现有 AgentApp SSE `StreamEvent` 仅含 `message`/`error`/`done` 等帧；聊天任务断线后继续执行，Redis 事件列表可按 cursor 查询，完成后保留 5 分钟。新 token/进度帧若复用该通道，须明确重放与最终回复去重规则。
- 预检基线：`test_workflow_runtime.py`、`test_llm_node_callbacks.py`、`test_registry_recorder.py` 共 38 项通过。首次直接运行测试因默认 tiktoken 缓存需联网而在收集阶段失败；复用 P5 已记录的本机离线缓存、`APP_ENV=test` 和关闭 Langfuse 网络追踪后通过。该结果只证明已有行为，不证明 P6 SSE。
- 前端预检基线：`use-chat-stream`、`chat-message-list`、`use-workflow-graph`、`workflow-canvas` 四组 Vitest 共 73 项通过；它们覆盖现有旧画布/聊天行为，不代表 DSL v2 运行画布已实现。

| 原任务 | 实现/测试位置 | 验收项 | 状态 | 证据 |
| --- | --- | --- | --- | --- |
| TC-P6-01A | [01A spec](spec-p6-01a-v2-editor.md)；`agent-web/src/workflow/v2*.ts`、`useWorkflowDesignerV2.ts`、编辑器与 `/workflows/validate` | 完整 v2 无损编辑、六类节点、发布/试运行、无写入预检 | **获批范围已验收**；完成态审计叠层已交付，实时 SSE 由独立 01B 交付 | [七维验收](evidence/p6-01a/verification-report.md)；[跨路径证据](evidence/p6-01a/task-8/README.md) |
| TC-P6-01B | [获批 spec](spec-p6-01b-sse.md)、[已执行计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)；engine/cache/bridge/chat/task API 与前端过程/画布 | chat 真流式、task 节点进度与轮次、断线补读和一次执行 | 已实现、独立复核、七维技术 PASS；文档最终核对以报告为准 | [验收报告](evidence/p6-01b/verification-report.md)；[整段复核](evidence/p6-01b/reviews/whole-review.md)与[修复复核](evidence/p6-01b/reviews/final-rereview.md) |
| TC-P6-02 | 待独立 spec 确定；现有 `app/services/workflow/run_retention.py` | 单节点执行、输入替身、审计及 TTL | 已立项，待 SSE 完成后设计 | 本页预检；P6 §3.2 |
| TC-P6-03 | 待独立 spec 确定；现有 `app/workflow/value_resolver.py` | 跨流片段复制及全部引用改写 | 已立项，待前两项完成后设计 | 本页预检；P6 §3.3 |

## 下一步

01B 八任务与整段复核后的唯一集中修复已完成，七维技术检查通过；当前收口核对及最终结论见报告。按原立项顺序，接下来逐项澄清 P6-02 单节点调试，形成独立 spec/设计/计划并获人工确认后编码；P6-03 snippet 随后同样独立推进。01A/01B 的完成不提前关闭这两项。

## 2026-09-30 实施与验证记录

当前产品/测试截至 `b8dee89`；原 SSE 基准为 `e024e6e`。八任务逐项实施/独立复核、一次整段复核、一次集中修复及限定复核完成，公共接口完整签名比对通过。3168 后端单元、9 项最终受影响隔离 PostgreSQL、119 严格 ResourceWarning、907 前端全量及最终测试加载修正的 19 项补证通过；新增可执行覆盖率后端 94.61%、前端 96.65%。

广泛集成历史 exit 1、325 条未完全归因的 SQLite warning、历史环境/证据限制及范围外项目在[报告](evidence/p6-01b/verification-report.md)保留；不声称生产平台已验证。[工程裁决及代价](evidence/p6-01b/reviews/rulings.md)与实现、命令、复核证据已持久保存。未 push/merge/deploy；保留既有独立测试数据库，不执行开发/生产 reset。
