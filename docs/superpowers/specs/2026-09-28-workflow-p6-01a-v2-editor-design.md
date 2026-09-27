# Workflow P6-01A · DSL v2 可视化编辑器设计

> 状态：书面设计已获用户确认（2026-09-28）；实施计划待审，产品代码尚未实施。
> 上位依据：[CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md)、[Spec-P6 候选清单](../../changelog/workflow-reimp/spec-p6-streaming-debug-snippet.md)。
> 执行任务：[Spec-P6-01A](../../changelog/workflow-reimp/spec-p6-01a-v2-editor.md)；裁决：[P6 进度](../../changelog/workflow-reimp/p6-progress.md)。

## 目标和阶段边界

用户要求 P6-01 同时交付完整 DSL v2 可视化编辑器与 SSE。两者分为独立可验收的 01A、01B：01A 先让画布无损读写、管理和运行当前 P1–P5 后端已经能执行的 v2 工作流；01B 再把节点事件和最终回复接到同一画布及聊天界面。01A 完成不意味着 SSE 已完成。

01A 覆盖完整 v2 已知数据结构和六种已注册节点 `llm/http/python/react/subworkflow/loop`；包括 task/chat 元数据、字段契约、变量、结构化条件、loop、fan-out 并行、子流钉选、发布和 task 试运行。P7/P8 的 `neo4j/assign/merge` 等尚未注册，不提供声称可运行的专用控件；未知插件类型必须保留其 v2 节点数据并提供通用 JSON 配置入口，服务端能否保存或运行仍由已注册插件及权威校验决定。单节点调试与 snippet 分属 P6-02/P6-03。

## 方案与数据边界

采用“完整 DSL 文档为编辑真源、Vue Flow 为投影视图”的方案。现有 `agent-web/src/api/workflow.ts` 的 v1 DTO、`name` 作为节点 ID、S7 字符串条件和 `graphToDefinition` 从画布重新组装定义的方式会丢失字段，必须替换。前端 v2 DTO 与 CONTRACT §4.1 同形：顶层 `schema_version/workflow_id/kind/name/description/status/version/entry_point/inputs/outputs/features/config/secrets/state/max_cycles/nodes/edges/ui_layout`；节点含 `key/type/name/inputs/config/outputs/is_answer`；边含 `source/target/condition/label`。`key` 是稳定身份，`name` 仅是显示名。`status/version` 在界面只读，由服务端保存/发布响应刷新；客户端不伪造版本。

从 GET 加载后，保存时仅对用户实际编辑的路径作变更并序列化完整 v2 文档；**已能解析为 CONTRACT §4.1 模型的定义**中未触碰的字段、未知插件节点的合法 `inputs/config/outputs` 及嵌套配置不丢失。Node/Edge 组件模型仍是 `extra="forbid"`，其未定义的外层键要由预检报错，不能伪装成可保留字段。Vue Flow 节点 ID 用 `key`，边使用本地稳定 UI ID，避免同一 source/target 的多条条件边冲突；保存时边顺序、条件树和 `label` 保留。画布位置只写 `ui_layout`。编辑 `name` 不改变引用。若允许修改 `key`，必须在同一次原子编辑中改写入口、边端点、loop `body`、布局及值语法中的全部 `{ref}`/`${}` 路径；无法安全改写时阻止提交并给出定位，不能留下半改状态。

三种方案中选择完整文档模型：继续补丁式扩展 v1 DTO 会在每次新字段出现时再次产生破坏性保存；纯 YAML 编辑虽能保真，但不能满足完整可视化编辑和运行画布；完整 v2 模型加投影层能够让表单、预览、执行标记共享同一身份与数据。

## 表单与画布行为

工作流面板编辑 `kind`、名称/说明、task `inputs/outputs`、chat Answer 出口、`features`、`config/secrets/state/max_cycles`。`secrets` 只接收冻结的 `env/provider` 引用，不能输入明文密钥。`state/max_cycles` 为完整 v2 文档保真和高级编辑提供入口，但界面不能暗示 P8 的 assign/dispatch 已可执行。切换 task/chat 不能默默清空不适用字段；必须展示服务端诊断，要求用户明确修正。

六种已注册节点各有 v2 表单：节点公共的 `key/name/inputs/config/outputs/is_answer` 分层显示；LLM/react 的消息与提示词、HTTP 请求字段和 Python 参数在 `inputs`，静态参数在 `config`；子流使用已冻结的 `workflow_id/version/inputs_mapping/timeout`，版本从现有版本接口选择；loop 以 `items` 或 `while`、显式 `body`、`exit_when`、串/并行、上限与并发参数配置，并在画布标出 body 成员与边界。变量选择器基于 v2 catalog，插入规范 `{ref}` 或模板 `${}`；条件编辑器写入 `ConditionTree{op,left,right}`，覆盖 CONTRACT 中所有运算符与一元约束。fan-out 是同一节点多出边而非新节点类型；画布允许并行分支和汇合，仍遵守保存期对 loop body fan-out 的现行拒绝规则。未知插件节点提供保真 JSON 编辑和类型标识，不强制转为某个内置类型。

发布面板使用 `/publish` 和 `/versions`，展示当前 draft/published 与历史版本；保存新草稿不覆盖历史发布快照。task 试运行调用 `/tasks`，按顶层 `inputs` 构造请求并展示 `{outputs,run_id,workflow_version,duration_ms}` 及审计链接。chat 工作流只经已发布 AgentApp 会话运行；编辑器提供可用 App 会话入口和 pin 状态，不另造直接执行 draft chat 的入口。现有 AgentApp ORM 已存 `workflow_version`，但 `AgentAppRead` 没有返回；01A 给 App 的只读响应增加 `workflow_version: int | null`（非 workflow App 为 null），前端用它和 `workflow_id/status` 显示“这个 App 当前钉选哪一版”，不提供客户端改 pin 输入，更新 pin 仍只能通过 App 发布。01B 才加入 SSE 的逐节点状态、轮次和脱敏结果投影；01A 先确保运行标记可按 `key` 对应节点。

## 保存前权威校验

新增管理员接口 `POST /workflows/validate`，请求体是完整 v2 草稿；接口先解析、执行与 PUT 共用的结构/值引用/节点安全/**provider_ref 可用性**/子流依赖及版本钉选校验，读取必要的 DB 快照但不写 DB、镜像、registry、版本或审计。成功返回规范化的预览定义、变量目录和非阻断提示；失败使用脱敏 422 问题列表，每项沿用 `{field,message,code}`，`field` 是 `/` 分隔的 DSL 路径。Pydantic 形状和节点安全、provider_ref 守卫目前只返回摘要，需在 CONTRACT 中补齐 `DSL_SHAPE_INVALID`、`NODE_POLICY_INVALID` 两个诊断码，让预检与 PUT 对这些错误也能定位到字段或节点。新增独立限流键，沿用管理员鉴权和统一信封。保存按钮先使用该接口预检并定位问题；随后 PUT 仍在自己的事务内重新执行权威校验，因为依赖版本可能在两次请求间变化。预览中的版本与自动钉选只是当时事实，不能作为保存承诺。PUT 返回的权威定义重新加载到编辑状态。

为避免“预检一套、保存另一套”，两条路由共享纯校验/解析逻辑和相同的依赖读取规则；预检不调用持久化 helper，也不能通过 ORM 隐式 flush 留下写入。提交事务与历史快照只属于 PUT。任一报错摘要和问题列表都不能回显 secrets 或请求中的凭据值。未保存且尚不合法的草稿由前端基于当前字段声明生成**暂定**变量候选，明确不能代替服务端校验；预检成功后改用权威 catalog，已保存定义可继续读取现有 `/catalog`。这样新建空白流时变量选择器仍可用。

## 失败处理和验收

编辑器加载失败或接收到非 v2 定义时禁用保存并显示原因，绝不调用旧 v1 序列化路径。422 将问题绑定到工作流字段、节点、端口或边；409/503 等服务端错误保持文档内容和未保存状态，用户可重试。发布门禁失败显示完整 issue 列表；试运行失败指向 run 审计，不把失败输出当成功。保存、发布、运行接口都沿用鉴权和限流。

行为测试先 RED 后 GREEN，重点是复杂 v2 fixture 的 GET→无编辑 PUT 字段等价、未知插件保真、显示名与 key 分离、key 改名引用改写、全部六类表单、结构化条件与 loop/fan-out 正反例、子流 pin、task/chat 分流、发布和版本、预检零写入及并发 PUT 再校验。前端执行 Vitest、类型检查和构建；后端按每张任务卡执行 `uv run pytest -m unit`、`make lint`、`make typecheck`，最终运行相关集成测试；新增代码覆盖率至少 80%，测试不访问真实网络或真实 LLM。界面人工走查必须确认画布加载、编辑、错误定位、发布与试运行的实际操作闭环。现有 73 项前端目标测试和 38 项后端目标测试只是旧行为基线，不能替代 v2 验收。

实施按模型保真与防误存 → 表单、变量与拓扑 → 校验接口 → 发布/试运行与综合验收分卡；一项由子代理实施、另一子代理独立复核，当前分支工作，不创建 worktree。01A 经单独验收后再进入 01B 的 SSE 专项 EXP、事件契约冻结和实施计划；P6-02/P6-03 随后各自走独立 spec 与验收。
