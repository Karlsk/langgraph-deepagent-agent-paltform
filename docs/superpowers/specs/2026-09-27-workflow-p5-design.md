# Workflow P5 · chat 记忆、task 端点与发布版本设计

> 状态：书面设计待用户审阅；2026-09-27 已逐项确认五项产品语义和三部分口头设计。
> 上位依据：[CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md)；执行任务：[Spec-P5](../../changelog/workflow-reimp/spec-p5-chat-memory-endpoints-publish.md)；裁决记录：[P5 进度](../../changelog/workflow-reimp/p5-progress.md)。本设计说明待批准的 P5 契约修订，不宣称代码已实现。

## 目标与边界

task 是一次性、有类型化输入输出、无会话记忆的运行；chat 只经 AgentApp 会话运行，以显式的 `input.query` 和可配置的历史提供上下文，并产生确定的文本回复。发布后的快照与 AgentApp 绑定必须稳定，使草稿编辑不改变正在服务的聊天应用。P1/P2/P3/P4 的已验收行为与冻结公开签名保留。

本轮交付 TC-P5-01..07。SSE、节点级 memory、前端功能和 P8 的 dispatch 精确业务计数均不在本轮。单元测试无真实网络或 LLM；需要 LangGraph 行为时使用本地假节点/假模型。

## 已确认的产品语义

1. 每次 DB PUT 仍分配 `max(version)+1` 并原子写当前定义三表及不可变 **draft** 快照。publish 校验当前草稿，再分配新版本、写不可变 **published** 快照，更新当前定义；历史快照不修改。
2. AgentApp 发布时钉选当时最新的已发布 **chat** 快照；每轮沿用该版本及其子流闭包。后续 PUT 或工作流 publish 不自动升级 App；只有再次发布 AgentApp 才更换 pin。`/tasks` 与旧 task `/execute` 使用当前定义，可执行草稿以供调试。
3. chat 可选声明 `outputs.answer: str`，它优先于 `is_answer` 节点；未声明字段出口时，LLM/react 的 `is_answer` 节点可以提供回复。
4. publish 必须证明每条可能成功到 END 的路径都能产生 task 的必填输出或 chat 回复；无法静态证明即拒绝。运行时仍校验实际产出。
5. 只有当前定义已是 published 且期间没有 PUT 时，重复 publish 返回原版本和 `no_change=true`，不写库；即使 PUT 正文与上次发布相同，它也产生新 draft，后续 publish 产生新 published 版本。

## 方案选择与组件边界

采用现有 `workflow_version` 作为唯一不可变版本真源。快照正文中的 `status` 是该版本的 draft/published 身份；读取时核对 body hash、workflow_id、version 与状态。当前定义三表仍是当前编辑视图的真源，`workflows.version/status` 必须与最新快照正文一致。publish 与 PUT 使用同一 workflow ID 锁、版本分配和数据库事务；写库失败不发布 registry 或镜像，提交后沿用现有权威回读及镜像尽力更新。`published_at` 为新发布快照的 `created_at`。重复 publish 不改写快照、当前定义、引用投影或镜像；即使带新 comment，也不改变既有版本。

不另建发布版本表，也不向冻结的 `RunResult` 添加 `pool_snapshot` 字段。这两种做法会引入第二份版本状态或扩大公开结果和审计面。需要的唯一新增持久列是 AgentApp 的 nullable `workflow_version`（仅 `engine=workflow` 使用），以保留数据的增量迁移添加。旧已发布 workflow App 若 pin 为空，运行时明确拒绝并要求重新发布；deepagents App 不受影响。发布 workflow App 时取得与工作流 PUT/publish 相同的 workflow ID 锁，在该锁内验证当前 workflow 存在、选取最新且校验通过的 published chat 快照并提交 App pin；锁内选择时刻为“最新”的线性化边界。workflow App 的发布指纹与运行时缓存指纹均包含 `workflow_id`、所钉 `workflow_version`、该快照 `body_hash`；相同正文的新版本重新发布 App 也须生成新缓存身份，deepagents 指纹算法不变。运行前仍检查当前 workflow ID 存在，已删除工作流不能因保留旧快照而继续作为日常入口执行。

快照的 `status` 从已验证的不可变正文取得，最新发布版按版本倒序查找，不取当前草稿的 `status` 推断历史版本。遇损坏快照不跳过继续猜选；返回明确的存储错误。P4 的子流发布门禁也检查**所钉版本**的快照状态，而不是子流当前定义状态；旧 published pin 在子流新 draft 产生后仍有效。正常保存仍可钉 draft，父流 publish 才强制所有已钉依赖为 published。

## chat 单轮数据与 Answer

chat 的 DSL `inputs` 仍为空，`input.query: str` 是运行时保留键，而非用户声明字段；其余业务输入不隐式透传。chatflow 包装层从本轮最后一条 HumanMessage 提取字符串文本，要求 `strip()` 后非空；P5 不接受非字符串/多模态 message content，不做隐式拼接或字符串化。当前消息不计入历史。包装层保存完整会话记录，但只给工作流注入所选快照允许的历史：`enabled=false` 为 `sys.history=[]`、`sys.history_text=""`；`strategy=window, window=N` 为最近 N **条消息**；`strategy=full` 为所有先前 user/assistant 消息。历史按原顺序转成隔离的只读 `sys.history`，文本采用稳定的角色标识与安全转义；不把系统/工具消息或当前 query 偷偷并入历史。只在节点模板显式引用 `${sys.history_text}`（或受类型检查的 `sys.history` 引用）时影响提示词，LLM/react 默认消息构造不读取全局历史。

`sys.history` 元素固定为 `{role: "user"|"assistant", content: str}`；`sys.history_text` 每条输出一行 `<role>: <JSON 转义后的 content>`，换行等控制字符留在转义字符串中，不能伪造新的角色行。

宿主先选 AgentApp 钉选的完整不可变定义闭包，随后从**同一根快照**读取 memory 配置并裁剪历史，再以私有 chat 运行载荷 `{query: str, history: list[{role,content}]}` 调用冻结的 `WorkflowRegistry.execute_workflow`。registry 在 `kind=chat` 时走专用载荷校验分支（恰好这两个键、非空 query、历史元素的类型与角色合法），不调用仅面向 task 的 `validate_inputs`；`build_initial_state(defn,payload,*,secrets_env)` 签名不变，按同一形状复核，只将 query 放入 `input`、将历史放入只读 `sys` 并确定性生成 history_text。私有载荷键不出现在 VarPool 变量目录。变量目录和保存期引用检查新增 chat 专用 `input.query`；task 目录及普通 task payload 不获得这些 chat 键。非法 query 类型、空文本或载荷中多余键明确失败，不把整段 `messages` 交给空 `inputs` 的 DSL 校验器。

若 chat 声明 `outputs.answer`，它必须是必填 `str`，按既有 V-23 唯一终端投影优先读取；即使另有 `is_answer` 节点，字段缺失、类型错误或仅空白文本也不退回节点猜测。未声明 `outputs.answer` 时，仅允许 LLM/react 节点标 `is_answer=true`。图中成功完成的标记节点把自身文本结果（LLM 的 `response`、react 的 `result`）交给**每次 run 新建、线程安全**的私有 Answer 收集器；它按实际完成时的单调序号选择最后一个，覆盖 loop 内重复执行与并行分支，不依赖节点声明顺序、LangGraph 最终私有 channel 或已脱敏的执行日志。回复必须为字符串且 `strip()` 后非空，保留原字符串原样返回；最后完成者无效时该 run 失败，不回退更早候选。

收集通过编译图的私有运行包装接入，不改 BaseNode.build_runnable 冻结模板或节点公开方法。

`extract_answer(defn,pool_snapshot)->str` 公开签名不变；传入 registry 组装的私有隔离快照（含 `output` 与 Answer 完成记录），不向 VarPool 注入新可引用键。registry 得到最终图状态后、`recorder.finish_run` 前提取回复。若声明了 chat outputs，先验证原投影输出；未声明时不把规范化后的 `answer` 误判为多余字段。成功时把回复置入现有 `RunResult.output.answer`（无需新增 dataclass 字段）；chatflow 只使用这个显式字段生成单条 AIMessage，删除猜末尾 AIMessage/JSON 的旧逻辑。失败时 `RunResult.status=failed`，运行审计同样为 failed；LLM 输入和回复内容不写入新增执行日志字段。每个 run 的收集器在 finally 中复位，不跨会话/并行 run 泄漏。

## 保存、发布和运行校验

保存期统一 `validate_definition` 检查 chat 至少有一种 Answer 出口，`outputs.answer` 的类型/必填性，以及 `is_answer` 仅标在 LLM/react 上；缺出口用 `ANSWER_OUTLET_MISSING`，标记或字段非法用明确的新 `ANSWER_OUTLET_INVALID`。保存草稿不要求路径保证，以允许逐步编辑。publish 阶段 `check_publish_gate` 使用现有拓扑事实与 P4 选定快照事实：对每一条可能成功的条件分支、并行汇合、loop 零轮/退出和已有回边出口，证明 task 所有必填 outputs、chat **所有已声明的必填 outputs**及 chat Answer 均可得；chat 即使由 `is_answer` 提供回复，也不能豁免其他必填字段。静态分析无法证明时保守拒绝，issue 指向字段、节点或边；字段缺失用 `PUBLISH_OUTPUTS_INCOMPLETE`，chat Answer 缺失用 `ANSWER_OUTLET_MISSING`。发布门禁同时检查每个实际 pin 的子流快照为 published，未发布用 `PUBLISH_DEP_NOT_PUBLISHED`。publish 422 以现有统一信封的 `data.metadata.issues` 返回完整定位清单。

`FieldError` 与 `validate_inputs`、`validate_outputs`、`extract_answer` 保留 CONTRACT §4.15 签名。前两者做纯检查、返回稳定排序的字段错误列表，不修改调用方字典；私有标准化函数与 `build_initial_state` 共用校验/默认值规则。缺少必填字段一律报错，`required=true` 即使同时声明 default 也不免除；缺少可选字段时才填隔离的 default。多余键报错；str/int/float/bool、list/object 与 object.fields 递归检查类型，bool 不作 int/float，float 可收 int，json 保持黑盒。声明的 chat outputs 同样做类型校验。task 出参校验位于冻结执行序的图 invoke 之后、审计 finish_run 之前；不匹配时 run 与审计都为 failed。输入 422 在 run 开始前返回，不伪造审计记录。

## API 与兼容

- `POST /workflows/{id}/tasks`：登录用户、独立限流；body 就是 inputs 对象，不支持 `{"input": ...}` 隐式解包。chat 返回 409；字段错误返回 422、`data.metadata.issues` 含 `{field,message,code}`；成功 data 为 `{outputs,run_id,workflow_version,duration_ms}`。执行后输出违约返回清晰脱敏错误并留 failed run。
- 旧 `POST /workflows/{id}/execute`：task 复用同一内部执行服务与响应形状，加 `Deprecation: version="workflow.execute"`；chat 返回 409 与会话入口提示。仅保留已冻结的一个版本周期，不编造 Sunset 日期。
- `POST /workflows/{id}/publish`：管理员、独立限流，可选 `{comment}`；新发布返回 `{version,published_at}`，当前已发布且没有 PUT 返回同版本与 `no_change:true`。版本号由快照 max+1 分配，事务失败整体回滚。镜像或提交后缓存刷新失败只按现有已提交写入规则告警。
- `GET /workflows/{id}/versions`：登录用户、独立限流；按 version 降序稳定分页，沿用 `page` / `pageSize`（默认 1/20，pageSize 最多 100）和现有 PageResult 信封。每项含冻结的 `version/kind/created_at/comment`，额外返回 `status` 以区分草稿与已发布版；只读历史快照，不从 YAML 镜像推测版本。

所有新增路由遵守项目鉴权、依赖注入、限流及异步路由的线程池 DB 适配。错误摘要脱敏，字段/门禁 issue 不包含 secret 值。`/tasks`、`/execute` 和 AgentApp chat 运行均走同一注册表输出校验与审计规则，但按 kind 选择不同入口与版本。

## 验收与风险控制

先按 TC-P5-01..07 写能暴露缺口的行为测试，确认 RED，再逐卡完成 GREEN/REFACTOR；每张卡执行项目要求的全量 `uv run pytest -m unit`、`make lint`、`make typecheck`，按 conventional commits 提交；最终还运行隔离 PostgreSQL 工作流集成测试、独立任务复核和整体代码复核。新增代码覆盖率至少 80%。实施前基线为 2850 个单元通过，lint/typecheck 通过，离线 tiktoken 缓存已定位；该基线不代替最终验收。

重点覆盖：输入缺/多/错类型和默认值；输出缺/多/错类型后的 failed 审计；旧 execute 分流与弃用头；三种 memory 与未显式引用；chat 直接 registry 私有载荷/多余键、非字符串消息及空白回复；Answer 字段优先、条件互斥、并行完成次序、loop 重复执行与零轮；chat 额外必填输出缺失的发布拒绝；发布的分支/并行汇合/回边静态保证、依赖选版而非当前状态；PUT/publish/App publish 的并发版本与事务回滚；同正文 PUT 后再次 publish、App 同正文改 pin 的缓存换代、新旧 run/App pin、版本列表分页及坏快照 fail-fast。任何环境联调缺项单列，不能冒充已通过的本地验收。

实施计划按可独立复核的边界拆分：输入输出契约与运行链、chat 数据/Answer、发布与 App pin、API/版本读端点、跨路径集成与文档验收。每项使用子代理实施、另一代理做契约与质量复核；当前分支工作，不创建 worktree。正式验收和文档收口完成前不执行合并、推送或发布。
