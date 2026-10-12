# Spec-P6-01A · 完整 DSL v2 可视化编辑器

> 阶段：P6-01A，TC-P6-01 的前端基础交付；书面 spec 已获用户确认，获批范围于 2026-09-28 完成实施、独立复核与七维验收。
> 依据：[CONTRACT-v2](CONTRACT-v2.md) > 本 spec > [P6 候选清单](spec-p6-streaming-debug-snippet.md)。
> 设计：[2026-09-28 P6-01A 设计](../../superpowers/specs/2026-09-28-workflow-p6-01a-v2-editor-design.md)；裁决：[P6 进度](p6-progress.md)。

## 1. 交付和依赖

P1–P5 已提供 DSL v2、六种已注册节点、审计、子流 pin、task、发布和版本；`agent-web` 编辑器仍按 v1 DTO 工作，打开 v2 后保存会丢字段。01A 将画布升级为当前可执行 DSL v2 的完整编辑入口，并为 01B 的节点 SSE 投影提供稳定 `node.key`。01A 不声称已经交付聊天 token 或 task SSE，也不提前实现 P7/P8 节点、P6-02 单节点调试或 P6-03 snippet。

所有数据结构、值语法、验证码和运行限制以 CONTRACT §4.1–§4.9、§4.12、§4.15–§4.17 为准。前端不得继续生成 `state_schema`、S7 条件字符串、旧子流 config 或 `/execute` 请求。后端仍是最终校验真源；客户端版本号和发布状态只读。

## 2. 冻结的 01A 新接口提案

`POST /workflows/validate` 为登录用户、独立限流的无写入预检，接收一个完整 `WorkflowDefinition` JSON。成功时统一信封 `data` 为 `{definition: WorkflowDefinition, catalog: VariableCatalog, warnings: list}`；`definition` 是本次预检所用的隔离规范化副本，允许显示自动钉选的子流版本，**不是**已保存版本或提交承诺。DSL 解析、节点安全规则、`provider_ref` 可用性、引用、子流依赖与自动 pin 使用与 PUT 相同的校验逻辑及读取快照；语义或结构失败返回脱敏 422，`data.metadata.issues` 为稳定定位清单，字段与现有 `ValidationReport.to_http_422()` 一致：`{field, message, code}`，其中 `field` 是 `/` 分隔的 DSL 路径。Pydantic 形状错误与节点安全/provider_ref 守卫当前只返回摘要；为使编辑器定位问题，01A 提议分别新增 `DSL_SHAPE_INVALID` 与 `NODE_POLICY_INVALID` 诊断码，并让预检与 PUT 对这些错误也返回脱敏的同形 issue。认证/授权错误沿用 401/403；DB 不可用为 503。成功或失败都不得写定义、版本、引用、审计、镜像、registry，也不得分配版本。PUT 自行再校验并提交，不能信任预检结果。正式编码前将本段和新诊断码纳入 CONTRACT-v2 §4.5/§4.16 并记录变更；如实现发现必须改动冻结签名或错误语义，先提交契约裁决，不私自调整。

AgentApp 现有只读响应 `AgentAppRead` 增加 `workflow_version: int | null`，从 ORM 已有的发布 pin 投影；deepagents App 为 null。它只用于展示当前 chat App 所钉的 workflow 快照版本，创建/PATCH 请求不接受客户端设置。正式编码前在 CONTRACT-v2 的 P5 App pin 段登记此只读响应扩展。

## 3. 任务卡

### TC-P6-01A-01 · v2 模型、投影与防误存

- 前端 API DTO 与完整 v2 已知结构同形；**已解析为 CONTRACT §4.1 模型的定义**中顶层、节点、边和布局的所有字段可以往返，未知插件 `Node.type` 与其合法 `inputs/config/outputs` 保真；不承诺 CONTRACT 已明确忽略的未知顶层扩展键，Node/Edge 组件的非法额外键必须预检报错并阻止保存。
- 编辑文档是真源，画布只投影 `node.key`、边和位置。`Node.name` 可以重复/修改，不充当 ID。并行条件边使用不会因 source/target 相同而碰撞的 UI 身份，序列化保留 label、ConditionTree 和顺序。
- GET 后无编辑的 PUT 生成语义等价的完整 v2 定义；服务端管理的 status/version 以 PUT 响应为准。遇旧 DSL、解析失败或不能保真的数据，禁用保存并给出明确原因。
- 修改 node.key 时，同步更新 entry_point、edge source/target、loop body、布局和所有合法值语法的节点引用/模板路径；无法原子改写则拒绝编辑。显示名修改不触发引用改写。
- RED：包含所有 v2 顶层字段、重复 source/target 条件边、未知插件、嵌套引用和 loop 的 fixture；断言 round-trip 不丢信息、key/name 分离、错误路径禁止 PUT。

### TC-P6-01A-02 · 节点、端口、变量和条件

- 六种已注册类型 `llm/http/python/react/subworkflow/loop` 提供与冻结 §4.8、P4 实现一致的 `inputs/config/outputs` 可视化表单；未知插件提供保真 JSON 后备，不落入错误类型白名单。
- 顶层 `kind/name/description/inputs/outputs/features/config/secrets/state/max_cycles` 可编辑；`status/version` 只读。字段类型、嵌套 object、required/default 等遵守 FieldDef；`secrets` 只能配置 SecretRef，不暴露明文输入。
- catalog 变量选择器生成规范 ref/template；条件面板生成 ConditionTree，涵盖全部 op 和一元约束。未保存且尚不合法的草稿可根据当前字段声明给出暂定候选，明确以预检/保存校验为准；预检成功改用权威 catalog，已保存定义可读现有 `/catalog`。错误 ref 不得因 UI 过滤而静默消失。
- 子流表单选择已存在的 task 目标及版本，编辑 `inputs_mapping/timeout`，显示自动钉选和具体 issue。loop 表单呈现 items/while、body、exit_when、check_before_first、max_iterations、parallel、max_concurrency、raise_on_max；画布呈现 body 成员、边界、fan-out/汇合；不得把现行禁止的 loop body fan-out 画成可发布能力。
- RED：各节点的真实 v2 fixture、字段递归和引用目录、条件正反例、loop 串/并行和 body 边界、P4 pin/映射错误、未知插件保真。

### TC-P6-01A-03 · 无写入预检接口与错误定位

- 先用同一请求 fixture 对照 PUT 与预检的有效/无效结论和 issue 路径；预检只读 DB 快照，不写任何持久状态，不刷新镜像/registry，不增加版本号。成功回预览定义、catalog 和 warnings；失败按本 spec §2 返回脱敏问题清单。
- 前端保存前调用预检并将 issue 指向工作流字段、节点、端口、边；PUT 再校验的失败仍覆盖预检成功，保留未保存内容。UI 不展示 secrets 或异常原文。
- RED：预检成功/422/DB 503 与权限/限流、保存前后版本/引用/镜像/registry/审计不变、依赖版本在预检与 PUT 间变化时 PUT 重新裁决。

### TC-P6-01A-04 · 保存、发布、试运行和综合画布

- 新草稿与现有定义使用 v2 加载/编辑/保存；PUT 后以服务端定义刷新状态。发布使用 `/publish`，显示门禁 issue、版本与 `no_change`；历史列表使用 `/versions`，不让编辑历史快照伪装成当前草稿。
- task 试运行按声明的顶层 inputs 调用 `/tasks`，展示 outputs、run_id、workflow_version、耗时和运行树入口；错误输入 422 定位字段。chat 运行只进入已发布 AgentApp 会话，基于只读 `AgentAppRead.workflow_id/workflow_version/status` 显示可用 App 与所钉版本；没有发布 App 时不给伪造的聊天试运行入口，不调用旧 `/execute` 或直接运行草稿 chat。
- 为 01B 留画布运行实例层：节点状态按 `run_id + execution_id` 而非仅 key，key 用于定位图节点；loop 轮次、子流层级和并行重复实例可叠加显示，不改变 DSL 本体。01A 可用已有审计结果展示完成态；实时 SSE 属于 01B。
- RED：draft→publish→再次 PUT→publish、子流 pin、task 成功/422、chat App 发布 pin 的只读响应与前端展示/入口约束、deepagents App 的 null、保存/发布失败不丢本地编辑，以及实际画布交互走查。

## 4. 验收门禁与证据

每卡按行为测试 RED→GREEN→REFACTOR。后端相关卡运行 `uv run pytest -m unit`、`make lint`、`make typecheck`；前端运行 Vitest、`npm run type-check`、`npm run build`，最终跑相关集成测试和人工画布走查。新增代码覆盖率 ≥80%；测试不访问真实网络或 LLM。独立子代理逐卡实施与复核，最后整体代码复核，并按 `rdp-verification` 对 spec 做独立验收。所有失败、裁决、命令输出和 UI 走查证据保存在持久报告。原 P6 候选清单、CONTRACT 和 README 的状态必须与实际验收同步；01A 通过时 01B、P6-02、P6-03 仍明确未完成。

01B 在 01A 之后独立写 spec 和实施计划；其 SSE/checkpointer/断线专项 EXP 与事件冻结契约是编码门禁。01A 的画布运行实例接口设计不得抢先宣称通过该门禁。

## 5. 实施验收收口（2026-09-28）

TC-P6-01A-01..04 均按本 spec 和 CONTRACT-v2 获批范围关闭；最终产品/测试修正截至 `aa57009`。逐任务 RED/GREEN 与独立复核见[证据目录](evidence/p6-01a/task-8/README.md)，最终七维核对、四卡映射、首次失败诊断和交付边界见[验收报告](evidence/p6-01a/verification-report.md)。后端 unit **3046 passed**、隔离 PostgreSQL workflow integration **343 passed**、前端 Vitest **853 passed**；lint、pyright、vue-tsc 和生产构建通过。新增后端可执行行 **153/160 = 95.62%**，15 个新增前端模块最低行覆盖 **94.64%**，超过本 spec 80% 门槛。

真实 Vue Flow 组件 DOM 走查覆盖加载、编辑、预检、保存、发布、task 试运行和审计实例选择；传输被测试替身隔离，后端真实执行由独立 PostgreSQL 测试验证。未做真实浏览器像素/拖动手感、真实登录端到端或外部 LLM 平台联调，验收报告未把这些写成已通过。01B SSE、P6-02、P6-03 仍未实现；01A 的完成态审计叠层不等于实时 SSE。
