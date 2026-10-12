# Spec-P5 · chat 记忆、task 端点与发布版本

> 阶段：P5 · **v2.6.0 书面稿已获用户批准并实施；TC-P5-01..07 与 §6 DoD 已验收**（2026-09-27）。[验收与交接](p5-acceptance.md) · [最终独立验证](evidence/p5-acceptance/verification-final.md)。
> 上位依据：[CONTRACT-v2](CONTRACT-v2.md)（v2.6.0 P5 修订已生效）、[书面设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)、[裁决与进度](p5-progress.md)。
> 前置：P1/P2、P3、P4 已验收。TC-P5-01..07 是本阶段完整交付边界；冲突时上位契约优先。

## 1. 目标与范围

task 是无会话记忆的一次性运行，入参和出参均按 DSL 字段契约检查。chat 只通过
AgentApp 会话执行，以 `input.query`、显式历史引用和确定的 Answer 出口返回文本。
工作流发布快照和 AgentApp 绑定分别固定不可变版本，草稿修改不能改变已发布 App。

本阶段不做 P6 SSE、节点级 memory、前端改造或 P8 dispatch 精确轮次/上限计数。
单元测试不得访问真实网络或真实 LLM；图行为使用本地假节点/假模型。

## 2. 已确认语义与版本状态机

1. **PUT** 每次分配 `max(workflow_version.version)+1`，把当前定义三表与一份不可变
   `status=draft` 快照同事务保存；正文相同也不跳过。客户端 version/status
   不决定存储版本或发布状态。当前定义 status/version 始终对应最新快照。
2. **publish** 对当前定义做完整门禁，通过后在同一 workflow ID 锁和事务中再分配
   一个版本，写不可变 `status=published` 快照并更新当前定义；`published_at`
   为新快照 `created_at`。失败整体回滚。当前版已是 published 且没有 intervening
   PUT 时，重复调用返回原版及 `no_change=true`，不写库或镜像；新 comment 也
   不修改旧快照。
3. **AgentApp** 发布 workflow App 时选择当时最新且校验通过的 published chat
   快照，持久化 `workflow_version` pin 与对应指纹。App 发布在与工作流 PUT/
   publish 相同的 workflow ID 锁内选择并提交 pin，以锁内选择为“最新”的边界。
   发布指纹和运行时缓存指纹均包含 `workflow_id`、pin 版本及快照 body_hash；
   同正文新版本重新发布 App 也刷新缓存身份。后续工作流 PUT/publish 不
   自动升级 App，只有再次发布 App 才换 pin。聊天每轮沿该根快照与已钉子流闭包
   运行，memory 配置取同一根快照。旧已发布 workflow App 的 pin 为空时拒绝运行，
   提示重新发布；已删除 workflow 不可凭历史快照继续日常运行。deepagents App 不变。
4. **task 调试**：`/tasks` 与旧 task `/execute` 使用 DB 当前定义，可执行 draft；
   每次 run 固定当时 `(workflow_id, version)`，已开始的 run 不受编辑影响。
5. **chat Answer**：可选声明必填流级 `outputs.answer: str`，此时绝对优先；未
   声明时由 LLM/react 的 `is_answer=true` 节点提供本轮最后**实际完成**的文本
   结果。无效/缺失结果不回退更早候选。不得猜末尾 AIMessage/JSON。

快照状态取不可变正文，读取时核对 hash、workflow_id、version/status。最新 published
按版本倒序选；遇坏快照 fail-fast，不跳过后继续猜。P4 子流发布门禁检查**所钉版本**
是否 published，子流当前新 draft 不使旧 published pin 失效；保存草稿仍可钉 draft。

## 3. 冻结接口与运行数据

沿用 CONTRACT §4.15 的 `FieldError(field,message,code="FIELD_INVALID")` 和三个
公开函数，签名不变：

```python
def validate_inputs(defn: WorkflowDefinition, payload: dict) -> list[FieldError]: ...
def validate_outputs(defn: WorkflowDefinition, output: dict) -> list[FieldError]: ...
def extract_answer(defn: WorkflowDefinition, pool_snapshot: dict) -> str: ...
```

字段函数纯检查，错误按字段稳定排序，不修改传入字典。私有标准化入口与
`build_initial_state(defn,payload,*,secrets_env)` 使用同一规则：required=true
即使有 default 仍须显式提供；仅缺失可选字段时取 default 的隔离副本。拒绝多余
键、标量与 list/object 错类型；递归检查 `object.fields`，`json` 黑盒；bool
不充当 int/float，int 可作 float。task 图执行后、`finish_run` 前检查出参，违反
契约使结果与审计均为 failed；chat 若声明 outputs 也检查。输入 422 在 run 创建前
返回，不伪造失败审计。

chat DSL `inputs=[]`。宿主从本轮最后 HumanMessage 取得字符串 query，要求
`strip()` 后非空；非字符串/多模态内容在 P5 明确拒绝，不隐式拼接。私有 chat
运行载荷恰为 `{query: str, history: list[{role,content}]}`；registry 与
`build_initial_state` 按 kind 走 chat 专用校验，只把 query 放入 input 池，
把 history 放入只读 sys 并生成 history_text。冻结 `validate_inputs` 仅用于
task；多余业务键、非法 query/历史均报错，不把整个 messages 列表交给空 DSL
入参校验器。chat 专用 catalog/ref 检查允许 `input.query`，task 不允许。

会话留档独立于记忆注入。memory 关闭时历史为 `[]`/`""`；window=N 截取**当前
消息之前**最近 N 条 user/assistant 消息；full 包含全部先前 user/assistant
消息。`sys.history` 是按原序隔离的 `[{role: "user"|"assistant", content: str}]`，
`sys.history_text` 每条用 `<role>: <JSON 转义后的 content>` 独占一行，
控制字符留在转义串中，二者只读。系统/工具消息与
当前 query 不进入历史。LLM/react 不隐式读取全局历史；须由模板或类型检查过的
引用显式使用这些 sys 键。

`outputs.answer` 使用 V-23 同名唯一终端投影。两种出口的回复都须是字符串且
`strip()` 后非空，返回原字符串，空白文本不回退更早候选。无字段出口时，图节点包装层以每 run
独立、线程安全的收集器记录成功完成的标记 LLM `response` 或 react `result`，
以实际完成单调序号取最后一个，覆盖条件分支、并行和 loop 多轮。收集器不靠执行
日志或最终私有 channel 猜结果，finally 清理。冻结的 `RunResult` 不增字段：
成功回复写入 `RunResult.output.answer`，chatflow 只据此生成单条 AIMessage；
失败在审计结束前处理。

保存期 `validate_definition`：chat 必有至少一种 Answer 出口，完全缺失用
`ANSWER_OUTLET_MISSING`；`outputs.answer` 非必填/非 str，或 `is_answer` 标于
非 LLM/react 节点，用新增 `ANSWER_OUTLET_INVALID`。草稿不要求所有路径输出保证。
publish 的 `check_publish_gate` 必须证明每条可能成功到 END 的路径都有 task
必填 outputs、chat 所有已声明必填 outputs 和 chat Answer；即使节点 Answer
存在，也不豁免其他必填 chat 输出。条件互斥、并行汇合、loop 零轮/退出、已有
回边出口均纳入。无法证明时保守拒绝：字段缺失用
`PUBLISH_OUTPUTS_INCOMPLETE`，chat Answer 缺失用 `ANSWER_OUTLET_MISSING`，
issue 定位字段、节点或边。子流 pin 未发布用
`PUBLISH_DEP_NOT_PUBLISHED`。运行时仍核验实际产出。

## 4. API 约定

新增端点均须鉴权、独立限流、依赖注入及统一 `{code,message,data}` 信封；
422 的字段/门禁清单位于 `data.metadata.issues`，每项 `{field,message,code}`，
不回显密钥值或内部异常。异步路由中的同步 DB/文件工作适配到 worker。

| 端点 | 权限与行为 |
| --- | --- |
| `POST /workflows/{id}/tasks` | 登录用户；body **直接是 inputs 对象**，不解包 `{"input":...}`。task 成功 data `{outputs,run_id,workflow_version,duration_ms}`；输入错 422，输出违约脱敏失败且有 failed run；chat 409 并提示会话入口。 |
| `POST /workflows/{id}/execute` | 旧兼容端点；task 共用 /tasks 内部服务与响应形状，始终加 `Deprecation: version="workflow.execute"`；chat 409。保留已约定的一个版本周期；无固定下线日期时不造 Sunset。 |
| `POST /workflows/{id}/publish` | 登录用户；body 可省略或 `{comment}`。成功 `{version,published_at}`；无 intervening PUT 时含 `no_change:true`；门禁 422 返回完整清单。 |
| `GET /workflows/{id}/versions` | 登录用户；`page`/`pageSize` 默认 1/20、size 最大 100，复用 PageResult；version 倒序稳定分页，每项 `{version,kind,created_at,comment,status}`，只读 DB 快照。 |

AgentApp chat 使用会话端点与已发布 App pin，不提供裸 chat /tasks 或 /execute。
publish 不复用会单独提交的公开 `save_version_snapshot` 组成两段写入；私有事务
路径保持 store 公开签名。P5 仅为 AgentApp nullable `workflow_version` 列做
保留数据增量迁移，不重建审计、定义或快照表。

## 5. 任务卡与 RED 验收点

### TC-P5-01 task 端点与契约校验

- `tests/unit/workflow/test_api_tasks.py`：合法值、可选 default 隔离、缺必填、
  多余键、标量/嵌套类型错及 bool/int 边界 → 422 结构化 issues；chat → 409。
- 缺/多/错 task 输出在图执行后失败，run 审计 failed；输入错不产生 run。
- GREEN：`outputs_contract.py`、初态私有标准化、registry 出参检查、task 路由。

### TC-P5-02 旧 execute 分流

- `tests/unit/workflow/test_api_execute_split.py`：task 与 /tasks 同一执行和错误
  规则并带弃用头；chat 409；旧 `{"input":...}` 特判移除。
- GREEN：共用内部执行服务，保留原入口一个版本周期。

### TC-P5-03 chat memory

- `tests/unit/agents/test_chatflow_memory.py`：关闭/窗口 N 条/full；
  当前 query 与历史分离、系统/工具消息排除、快照配置固定、未显式引用则不进
  prompt、会话记录照常留档；`input.query` 仅 chat 可引用。直接 registry
  chat 执行接受封闭私有载荷，拒绝多余键、错类型历史/角色与空 query。
- GREEN：App pin 加载、包装层裁剪、初态与 catalog/ref 检查。

### TC-P5-04 Answer 出口

- `tests/unit/agents/test_chatflow_answer.py`：字段出口优先且错值不回退；
  LLM `response` / react `result`；条件互斥、并行完成序、loop 重复与无有效
  文本、空白回复、非字符串/多模态当前消息；出口缺失/非法标记保存 422；
  无跨 run 泄漏。
- GREEN：收集器、`extract_answer`、保存期校验；删除旧 `extract_reply` 猜测。

### TC-P5-05 publish、依赖与 App pin

- `tests/unit/workflow/test_api_publish.py`：PUT draft/publish 新 published 快照、
  no_change 严格口径、同正文 PUT 后再发布、事务回滚/并发版本、坏快照 fail-fast。
- task/chat 路径不完整、chat 额外必填输出缺失、分支/并行汇合/loop 零轮/
  回边不能证明、钉选子流 draft
  → 422；子流当前 draft 但钉选旧 published 可发布。旧 run 不变。
- AgentApp 发布钉选最新 published chat 版；与工作流 publish/PUT 并发时按
  同 ID 锁线性化；后续 PUT/publish 不改旧 App，重发 App 才升级；同正文
  新版重发也更换指纹/缓存；旧空 pin 和已删除 workflow 失败关闭。
- GREEN：store 私有原子 publish、`check_publish_gate`、App 模型/迁移与选版服务。

### TC-P5-06 task 无记忆

- `tests/integration/workflow/test_task_no_memory.py`：同一 task 连续执行，第二次
  VarPool 无第一次节点输出；相同输入在确定性假节点下产出相同。
- GREEN：防回归；若 RED 暴露跨 run 共享状态，仅修该缺陷。

### TC-P5-07 版本列表

- `tests/unit/workflow/test_api_versions.py`：版本号降序、稳定分页/边界、五个字段、
  draft/published 历史并列，镜像不参与读取；坏快照明确失败。
- GREEN：快照只读查询与端点。

## 6. DoD 与验收

- [x] TC-P5-01..07 均有 RED/GREEN/复核证据；每卡全量 `uv run pytest -m unit`、
  `make lint`、`make typecheck` 通过并按 conventional commits 提交；新增代码
  覆盖率 ≥ 80%。
- [x] task/chat API 分流、字段失败审计、chat 三种 memory 与确定 Answer 通过。
- [x] 全路径 publish 门禁与子流所钉版本状态检查通过；无法证明的路径被拒。
- [x] 工作流发布版本/App pin 稳定；旧 run 按旧快照查看或重放；版本列表正确。
- [x] `make lint`、`make typecheck`、全量单元及隔离 PostgreSQL 工作流集成通过；
  真实网络/LLM 零调用，未做的环境联调单列。
- [x] 独立任务复核、最终代码复核和正式 `rdp-verification` 验收完成，原 spec、
  README 与报告状态一致；证据见[验收与交接](p5-acceptance.md)。

建议最终命令（使用项目隔离环境的 DB 与离线缓存）：

```bash
uv run pytest -m unit
uv run pytest -m integration tests/integration/workflow
make lint
make typecheck
```

## 7. 依赖与前端对接

P4 提供按版本子流加载与不可变快照；P5 将发布门禁升级为所选 pin 必须 published。
前端后续按 kind 将 task 表单发给 /tasks、chat 跳转 AgentApp 会话，并显示版本列表、
publish issue 与 memory 选项；前端实现不属于 P5。
