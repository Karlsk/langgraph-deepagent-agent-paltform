# 业界调研 01：Dify 工作流设计

> 调研日期：2026-09-20
> 调研方式：官方文档（docs.dify.ai）+ GitHub `langgenius/dify` main 分支源码（含 2026 年最新重构，引擎已抽为独立的 `graphon` 包）
> 关注三方面：① 工作流 CRUD 定义（模型/API）② 执行引擎（变量、引用、嵌套、记忆）③ 审计与回溯

---

## 1. 工作流的 CRUD 定义（模型与 API）

### 1.1 应用模式即工作流类型

Dify 在**应用（App）**层面区分运行形态（`AppMode`），工作流表上对应 `WorkflowType` 枚举
（`api/models/workflow.py`）：

```python
class WorkflowType(StrEnum):
    WORKFLOW = "workflow"      # 一次性任务流：无状态、无会话
    CHAT = "chat"              # Chatflow：多轮对话
    RAG_PIPELINE = "rag-pipeline"
    SNIPPET = "snippet"        # 可复用片段（2026 年新增）
```

- **Workflow（任务）**：文档原文 "runs once from start to finish … There's no conversation
  state between calls, so each run is independent of any previous one"（API guide）。
  起点是 User Input 节点或 Trigger（定时/Webhook/集成事件），终点是可选的 Output 节点。
- **Chatflow（对话）**："each message triggers the flow you designed before a response is
  generated"，起点固定 User Input，终点必须是 Answer 节点；可配开场白、内容审核、TTS/STT、
  文件上传等对话特性。
- 二者在引擎层是同一套 graph engine，差异体现在**首尾节点契约与会话能力**上。

### 1.2 版本化的数据模型

`workflows` 表（`api/models/workflow.py:177` 起）每个 App 同时存在：

| 字段 | 含义 |
| --- | --- |
| `app_id` / `tenant_id` | 归属 |
| `type` | workflow / chat / rag-pipeline / snippet |
| `version` (str) | 版本标识（发布后不可变） |
| `version_number` | 递增版本号，由 `workflow_version_counters` 表按 app 维护 |
| `marked_name` / `marked_comment` | 发布版本的命名与备注（可回溯的正式 release） |
| `graph` (LongText) | 完整图 JSON（nodes/edges/viewport） |
| `_features` | 特性配置（文件上传、开场白、审核……） |
| `_environment_variables` | 环境变量（含加密密钥，租户级） |
| `_conversation_variables` | 会话变量声明（仅 chat，带类型/默认值/描述） |

- **草稿与发布分离**：编辑的是 draft 行；发布生成不可变版本行，运行时可以指定历史版本执行
  （Service API 有 Run Workflow 与 **Run Workflow by ID** 两个端点，后者 "execute a specific
  published version"）。
- 每次执行的 `workflow_runs` 行会**快照当时的 graph**（见 §3），旧版本定义即使被删除也能重放。

### 1.3 DSL（导入导出格式）

App 可导出为 YAML DSL（仓库测试夹具即真实样例，如
`api/tests/fixtures/workflow/conditional_hello_branching_workflow.yml`），骨架：

```yaml
app:
  name: if-else
  mode: workflow            # chat / workflow / ...
  icon: 🤖
kind: app
version: 0.3.1              # DSL 格式版本
dependencies: []
workflow:
  environment_variables: []
  conversation_variables: []
  features: { ... }
  graph:
    nodes:
      - id: '1754154032319'
        type: custom
        data:
          type: start       # 节点类型在 data.type
          title: Start
          # ...节点配置、variables...
        position: { x: 0, y: 0 }
    edges:
      - source: '1754154032319'
        target: '1754217359748'
        sourceHandle: source       # 分支节点：sourceHandle=true/false/case-id
        targetHandle: target
        data: { sourceType: start, targetType: if-else, isInIteration: false }
```

- 图是 VueFlow 风格：节点 `data.type` 区分类型，边用 `sourceHandle` 表达分支出口，
  用 `isInIteration/isInLoop` 标记子图归属。
- 1.14 起节点可在不同工作流/不同实例间**复制粘贴**，跨环境依赖（插件、知识库、环境变量）
  需要在目标侧重建；变量失效时需重选（见 1.14.1 release blog）。

### 1.4 对外 API

| 类别 | 端点 | 要点 |
| --- | --- | --- |
| 任务执行 | `POST /v1/workflows/run` | 入参 `inputs`（按 Start 节点声明的表单字段）、`user`、`response_mode=blocking/streaming`、可选 `files` |
| 指定版本执行 | `POST /v1/workflows/run`（by workflow_id） | 执行某个已发布版本 |
| 对话执行 | `POST /v1/chat-messages` | `query` + `conversation_id`（首轮为空、续轮带上）+ `inputs` + `user`；会话历史由 `conversation_id` 串联 |
| 控制 | Stop task（按 `task_id`，仅流式）、Stream Workflow Events（断线续流/HIL 恢复） | 活动中用 `task_id`，落库后用 `workflow_run_id` |
| 历史 | Get Workflow Run Detail、List Workflow Logs | 按 run 查节点级轨迹 |
| 会话变量 | List/Update Conversation Variables | chat 会话变量可被 API 读写 |
| 参数元数据 | Get App Parameters | 返回调用方需要提交的 `inputs` 字段（名称/类型/默认值/必填）——**前端表单靠它渲染** |

控制台侧（Console API，非公开 Service API）负责 draft 保存、发布、DSL 导入导出等 CRUD。

---

## 2. 执行引擎

### 2.1 图执行架构

- `GraphEngine` + 节点 Runner 工厂（每个节点类型一个 Runner，插件节点走插件协议）；
  流式用队列化的 PipelinedRunner，节点产出事件（node_started / node_finished /
  workflow_started / workflow_finished / message chunks…）。
- 2026 年主干引擎被抽成独立包 **`graphon`**（源码中 `from graphon.runtime import
  VariablePool`、`graphon.nodes...`、`graphon.enums.BuiltinNodeTypes`），App 侧只保留装配、
  持久化、插件适配。
- 支持单步调试（single-step run，node execution 的 `triggered_from=single-step`）、
  并行分支（单条执行路径上限 50 节点）、Iteration（按数组逐项跑子图）、Loop（带 break
  condition 的循环子图）、Human Input（中断/恢复）。

### 2.2 变量池（VariablePool）——本调研最关键的设计

源码（`api/core/workflow/`）：

```python
# variable_prefixes.py
SYSTEM_VARIABLE_NODE_ID        = "sys"
ENVIRONMENT_VARIABLE_NODE_ID   = "env"
CONVERSATION_VARIABLE_NODE_ID  = "conversation"
RAG_PIPELINE_VARIABLE_NODE_ID  = "rag"

# system_variables.py
class SystemVariableKey(StrEnum):
    QUERY = "query"; FILES = "files"; CONVERSATION_ID = "conversation_id"
    USER_ID = "user_id"; DIALOGUE_COUNT = "dialogue_count"
    APP_ID = "app_id"; WORKFLOW_ID = "workflow_id"
    WORKFLOW_EXECUTION_ID = "workflow_run_id"; TIMESTAMP = "timestamp"; ...

# variable_pool_initializer.py
def add_node_inputs_to_pool(variable_pool, *, node_id, inputs, aliases=()):
    # 节点输出/输入按 (node_id, key) 选择子写入
    for key, value in inputs.items():
        variable_pool.add((current_node_id, key), value)
```

核心规则：

1. **选择子（selector）寻址**：每个变量是一个路径段数组 `[node_id, output_name, sub_path...]`，
   变量池本质是 selector → 强类型 Variable 对象的映射。
2. **节点输出天然按 node_id 命名空间隔离**：LLM 节点的输出在 `[llm_node_id, "text"]`，
   HTTP 节点在 `[http_node_id, "status_code"/"body"]`，不存在平铺到全局、互相覆盖的问题。
3. **保留根命名空间**：`sys.*`（系统）、`env.*`（环境变量/密钥）、`conversation.*`
   （会话变量）、`rag.*`，用户节点 id 不能占用。
4. **变量有类型**（String/Number/Select/File/Array/Object…），连线/选择器在发布前做类型校验。

引用语法（面向用户文本）：

- 现代文档统一为双花括号 + 节点限定：`{{knowledge_retrieval.result}}`、
  `{{user_question}}`（Start 节点字段可短名）；历史 DSL 中常见 `{{#node_id.field#}}`。
- 编排 UI 里不靠手敲：**变量选择器（variable picker）插入的是结构化 selector**，
  模板字符串只是序列化形态之一。
- 复杂模板支持 Jinja2（沙箱内执行，与普通替换分离）。

变量作用域：

- 串行链路：节点可引用任意上游节点变量；
- 并行分支：分支间互不可见，汇聚后下游能读所有分支；
- Iteration/Loop 子图：有独立变量池，只能看到 item 变量与显式传入，内层不污染外层；
- Variable Aggregator / Variable Assigner 节点专门处理分支汇聚与变量写入
  （聚合器输出一个新变量，assigner 负责对会话变量等赋值）。

### 2.3 Chat vs Workflow 的输入输出契约

- Workflow：**Start（User Input）节点声明类型化输入字段**（text/number/select/file/array…），
  Output/End 节点声明类型化输出；调用方严格按字段提交 `inputs`。
- Chatflow：输入是隐式的 `sys.query`（本轮一句话）+ `sys.files`、`sys.conversation_id`、
  `sys.dialogue_count`、`sys.user_id`；Answer 节点负责流式回复。

### 2.4 嵌套

Dify 提供两条组合路线，且**刻意区分**：

1. **运行时嵌套 = "Workflow as Tool"**：User Input 类型的 Workflow 可发布为工具
   （"Only User Input workflows can be published as web apps, MCP servers, backend service
   APIs, or reused as tools in other Dify apps"），在其他工作流中以工具节点/Agent 调用。
   跨流边界只传 Start 声明的 inputs、只拿回 End 声明的 outputs。
2. **设计时复用 = Snippet（2026 新增，WorkflowType.SNIPPET）**：保存的节点组，插入画布时
   **复制一份节点**（"The snippet is added to your canvas as a copy"），之后两边互不影响；
   snippet 无 Start/End 节点，以 Input Variables 作为连接点，草稿/发布分离，工作区共享、
   可导出 DSL。即 Dify 明确选择**复制组合**而非运行时引用来做大多数"复用"，避免隐式耦合。

### 2.5 记忆

- Workflow（任务）：无记忆、无会话状态，每次 run 独立。
- Chatflow：会话天然存在；LLM 节点有独立的 **Memory 开关**（"Enable Memory to maintain
  context across multiple LLM calls within a Chatflow conversation"，仅 Chatflow，可定制
  历史消息模板，节点级、不跨会话）；
- **会话变量（conversation variables）**：带类型/默认值的键值对，持久化在 conversation 上，
  通过 Variable Assigner 写入，API 可读写——用来在多轮间携带结构化状态（区别于消息历史）；
- 环境变量（environment_variables）：工作区级配置/密钥，加密存储。

---

## 3. 审计与回溯

### 3.1 两张核心表（`api/models/workflow.py`）

**`workflow_runs`（一次工作流执行）**：

```
id, tenant_id, app_id, workflow_id, type, triggered_from(debug/run/app/service-api...),
version, graph(快照!), inputs, outputs, status(running/succeeded/failed/stopped),
error, elapsed_time, total_tokens, total_steps, exceptions_count,
created_by_role(account/end_user), created_by, created_at, finished_at
```

**`workflow_node_executions`（每个节点一次执行）**：

```
id, tenant_id, app_id, workflow_id, triggered_from(single-step/workflow-run/rag-pipeline-run),
workflow_run_id,            -- 归属哪次 run（单步调试时为空）
index,                      -- 全局序号，Tracing 面板按此排序
predecessor_node_id,        -- 前驱节点，用于还原执行路径
node_execution_id,          -- 父节点执行 id：Iteration/Loop/Agent 内层执行靠它挂成树
node_id, node_type, title,
inputs,                     -- 该节点实际使用的全部上游变量内容
process_data,               -- 中间过程数据
outputs, status(running/succeeded/failed), error, elapsed_time,
execution_metadata,         -- total_tokens / total_price / currency 等
created_at, finished_at, created_by_role, created_by
```

另有 `workflow_app_logs`（终端用户消息 ↔ workflow_run_id 的关联，chat 场景把用户发言和一次
run 对应）与 `workflow_archive_logs`（归档/冷数据）。大字段（文件等）走
`workflow_node_execution_offload` 卸载表。

### 3.2 关键设计点

- **run 是审计与 trace 的基本单位**：`sys.workflow_run_id` 直接暴露给工作流；LLM
  observability（Langfuse/LangSmith/OpenTelemetry 回调）以 run 为 trace 单元，
  节点为 span；Iteration 内层节点用 `node_execution_id` 父子链挂树。
- **graph 快照落库**：每次 run 存当时版本与完整 graph，定义后续改动不影响历史回放。
- **inputs/outputs 落节点级明细**：不只是最终结果，每个节点看到了什么、产出了什么都可查，
  Tracing 面板按 `index` + `predecessor_node_id` 还原执行路径与分支。
- 运行中通过 SSE 事件实时推送同样结构，失败 run 也保留部分节点轨迹。
- debug/单步/正式运行用 `triggered_from` 区分。

---

## 4. 对我们最有参考价值的点（小结）

| 主题 | Dify 做法 | 对本项目的启发 |
| --- | --- | --- |
| 类型区分 | AppMode + WorkflowType：workflow（无状态任务）/ chat（会话） | DSL 应显式声明 kind，而不是所有流共用自由 JSON 入参 |
| 变量池 | selector `[node_id, key, ...]` 寻址，节点输出按 node 命名空间隔离，保留 sys/env/conversation 根 | 用统一 VarPool 替代当前扁平 state 与 `{name}_result` 约定 |
| 引用格式 | UI 产出结构化 selector，模板 `{{node.field}}` 只是序列化 | 引用应结构化存储 + 保存期校验，而非多种字符串约定 |
| 契约 | Start 声明输入字段、End 声明输出字段，类型化 | task 流应有 input_schema/output_schema，子流只通过契约交互 |
| 嵌套 | 运行时仅 "workflow as tool"（契约隔离）；复用靠 snippet 复制 | 子工作流按 schema 映射、禁止整状态继承；复用可以另谈复制机制 |
| 记忆 | 任务流无记忆；chat 会话天然存在 + LLM 节点 memory 开关 + 会话变量 | chat 的记忆应可配置开关；task 永远一次性 |
| 版本 | draft/发布分离、不可变版本、run 内快照 graph | 目前只有 version 计数，应补版本快照与运行时快照 |
| 审计 | workflow_runs + node_executions（index/predecessor/parent 链） | 子流 run 独立落库并通过 root/parent 串联，而非把内层日志拍平成字符串前缀 |

## 参考来源

- Dify 官方文档：Chatflow vs Workflow — https://docs.dify.ai/en/cloud/use-dify/build/workflow-chatflow
- Workflow API Guide — https://docs.dify.ai/en/api-reference/guides/workflow
- Run Workflow / Run by ID / Stream Events — https://docs.dify.ai/en/api-reference/workflow-runs/run-workflow
- LLM 节点（Memory 开关、变量语法） — https://docs.dify.ai/en/cloud/use-dify/nodes/llm
- Start / User Input 节点 — https://docs.dify.ai/en/cloud/use-dify/nodes/start
- Snippets — https://docs.dify.ai/en/cloud/use-dify/build/snippet
- 编排逻辑（串行/并行变量可见性、50 节点上限） — https://docs.dify.ai/en/cloud/use-dify/build/orchestrate-node
- Dify 1.14.1 release blog — https://dify.ai/blog/dify-1.14.1-workflows-become-a-team-asset
- 源码：`api/models/workflow.py`、`api/core/workflow/{system_variables.py,variable_prefixes.py,variable_pool_initializer.py}`、DSL 夹具 `api/tests/fixtures/workflow/*.yml` — https://github.com/langgenius/dify
