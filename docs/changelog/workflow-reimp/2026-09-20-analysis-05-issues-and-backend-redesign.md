# Workflow 问题分析与后端重设计建议（a–g）

> 日期：2026-09-20
> 范围：**仅后端设计**（DSL、引擎、持久化、API、审计），但所有契约均给出前端对接说明；
> 本阶段不改代码，本文是决策输入。
> 配套文档：
> - 业界调研 [Dify](2026-09-20-research-01-industry-dify.md) / [Coze](2026-09-20-research-02-industry-coze.md) / [n8n](2026-09-20-research-03-industry-n8n.md)
> - [本仓库现状调研](2026-09-20-research-04-codebase-current-state.md)
>
> 结论先行：**a–g 全部成立，且与三家业界产品的演进方向一致，建议改进**。
> 其中 a/b（变量池与引用）、c（chat/task 分型）、f（审计串联）是架构级改动，建议作为
> DSL v2 统一设计；d/e/g 可在 v2 骨架上分阶段落地。

---

## 0. 目标形态总览（先给答案）

```
┌──────────────────────────────────────────────────────────────────────┐
# DSL v2：WorkflowDefinition
  kind: "chat" | "task"                  # c：显式分型（替代当前无类型）
  version: { current_draft, published } # 草稿/发布分离 + 不可变版本
  inputs:  [FieldDef]   # task 才有：结构化入参契约（类型化）
  outputs: [FieldDef]   # task 才有：结构化出参契约（类型化）
  features: { memory: {enabled, window?} | null, streaming, ... }  # g
  nodes: [{ key, type, inputs: {字段: 值}, outputs: [FieldDef(可嵌套 fields)], config }]
  #   值 = 递归解析（spec-p2 §3.2）：{ref:[...]} 类型保真引用 / 字符串即模板 ${} /
  #   非字符串 YAML 字面量；不设 Const、Template 显式包装类型
  edges: [{ source, source_handle, target, condition: 结构化条件树 }]
  loop 节点：游标 + body 显式成员 + 三通道退出（items 耗尽/max_iterations/exit_when）
  并发：多出边 fan-out（原生）+ loop.parallel for-each（Send + max_concurrency）
  subworkflows 依赖声明（引用 id + 版本钉选）                              # d/e
# 运行时：VarPool
  sys.*     系统命名空间（run_id/root_run_id/session_id/workflow_id/user_id…）
  input.*   本次入参（task 经 inputs schema 校验；chat 只有 input.query）
  nodes.<node_key>.outputs.<field>   节点输出命名空间（强类型）            # a/b
  output.*  仅结束节点可写（task 出参契约）
# 审计：run 树
  workflow_run(id, root_run_id, parent_run_id, parent_node_key,
                session_id, trace_id, workflow_version, mode, …)
  workflow_node_run(run_id, node_key, attempt, sub_run_id?, iteration_index?, …)
```

七项诉求与业界对照速查：

| 诉求 | 本仓库现状 | Dify | Coze | n8n | 结论 |
| --- | --- | --- | --- | --- | --- |
| a 统一变量池 | 扁平 state + `{node}_result` 约定 | selector 变量池 `[node,key]` | node_key+path 结构化引用 | 命名节点作用域 `$("Node")` | **改** |
| b 引用固定格式 | 5 种语法/静默 None | picker selector，`{{node.field}}` | `{from_node_key,from_path[]}` | `$("Node").item.json` | **改** |
| c chat/task 区分 | 无；自由 dict 入参 | workflow vs chatflow 显式两类 | workflow/Bot·chatflow | 工作流无状态+Chat Trigger | **改** |
| d 嵌套规则 | 任意互嵌、深度 3 | 任务流发布为工具才可被调；snippet 复制 | subworkflow 节点（可钉版本） | 显式 Trigger+节点，调用白名单 | **改** |
| e 契约隔离 | inherit_input 全量透传 | 仅 Start inputs / End outputs | 仅显式 mapping + 类型校验 | 子流 Trigger 声明输入字段 | **改** |
| f 审计串联 | 单表无父子/会话；子流日志字符串前缀 | node_execution 父子链 + run 快照 | root_execution_id+sub_execute_id | 双向 sub-execution + traceparent | **改** |
| g 一次性/记忆开关 | chat 永远全量重放，无开关 | 任务流无记忆；LLM 节点 Memory 开关 | 历史节点/开关显式化 | 记忆按 session 可配 | **改** |

---

## 1. 逐项分析

### a. 内部变量管理：需要独立的动态 VarPool

**现状**

- 运行时是一个 pydantic 动态 model（`state.py:81-131`），字段来源混杂：
  `state_schema` 声明字段、自动 `history`、预声明的 `{node}_result`、
  调用方传入键、python 节点用 `state_keys` 提升的键（`utils.py:34-59`）。
- `extra="allow"`（state.py:55）使任意键都能写；魔法键 `input`、`messages`
  被 LLM 节点和 `synthesize_run_input` 隐式依赖（registry.py:98-119,
  llm_node.py:205）。
- 节点输出键是各节点私有约定（`response/model`、`status_code/url/response`、
  `result/messages`、任意 dict），没有统一标识也没有类型登记；
  `operator_logs` 设计为声明位但全空（registry.py:375-383）。
- sdn 生产样例不得不靠 python 节点 + `state_keys: [messages]` 手工"提升"变量
  （sdn_alert_inspection.yaml:122-135）。

**问题判定**

- 顶层命名空间可冲突：state_keys 可覆盖任何 schema 字段/其他节点依赖的键；
  `messages` 既被输入合成用、又被 python 节点写出、又是 chatflow 的投影来源；
- 变量"从哪来、什么类型"无法在保存期回答，前端只能展示一张扁平 state_schema 表；
- 与三家对比：Dify 的 VariablePool 用 selector 段寻址并保留 sys/env/conversation
  根；Coze 用 `from_node_key + from_path[]`；n8n 用命名节点作用域。**没有任何一家
  把节点输出平铺到全局 state。**

**目标设计（VarPool v2）**

1. 运行时变量池是一棵有保留根的逻辑树（实现可继续用 LangGraph state channels，
   但对外只有 VarPool 抽象）：

   ```
   sys.   run_id, root_run_id, parent_run_id, session_id?, workflow_id,
          workflow_version, node_key?, iteration_index?, user_id, triggered_at
   input. 本次调用入参（只读）：
          task → 按 inputs schema 校验后的字段
          chat → 仅 { query: str, files?: [...] }
   nodes.<node_key>.outputs.<field>   # 节点输出；字段来自节点声明的 outputs 契约
   nodes.<node_key>.meta              # status/duration/tokens/error（审计同源）
   output. 结束节点写出；task 必须符合 outputs 契约；chat 为 { answer, messages? }
   ```

2. 节点只允许写自己的 `nodes.<key>.outputs.*`；不允许写顶层、不允许写其他节点空间
   （删除 dual_write/state_keys 提升通道；LangGraph 侧用每节点私有 channel 或
   统一 dict channel + 写入守卫实现）。
3. 每个节点类型/配置声明 outputs 的字段与类型（把空壳 operator_logs 升级为真正的
   output 契约），保存期登记进图的变量目录（variable catalog）。
4. 配置型常量（当前 state_schema 里的 sdn_base_url、用户名密码默认值）拆出为
   `config` / `secrets` 两类：config 是工作流设置，密钥只允许 env 引用或
   provider/secret 引用（对齐 Dify environment_variables、n8n `$secrets`；
   顺带消灭 sdn 样例中明文密码进 YAML 的问题）。
5. LangGraph 迁移成本可控：现有 `create_model + reducer` 机制保留，VarPool 是其上
   的命名空间与读写守卫层；循环场景的迭代变量走显式 Loop 节点（见 d），不再依赖
   顶层可变键。

**前端对接**：提供 `GET /workflows/{id}/catalog`（变量目录：每个节点可引用字段+类型+
来源），画布变量选择器据此渲染，前端不再自行拼 `{node}_result.xxx`。

---

### b. 节点间引用：统一为结构化 Ref，文本模板只是序列化形态

**现状**

五种语法（http `{a.b}`、python `inputs:` map、react `inputs:`+`{}`、
subworkflow `input_map`、条件边字符串），全部对扁平 state 做 dot-path；
`resolve_dot_path` 未命中静默 None（utils.py:15-22）；条件是
`"path == 'literal'"` 字符串（graph_builder.py:216-222）。

**业界做法**

- Coze 最彻底：节点配置里每个字段都是 `{val: 常量} | {ref: {from_node_key,
  from_path[]}}` 的 JSON（coze `vo/node.go`），保存期 adapt 阶段做存在性+类型校验；
- Dify：picker 插入 selector 数组，模板文本 `{{node.field}}` 只是表现层；
- n8n：表达式锚定命名节点 `$("NodeName").item.json.field`，pairedItem 保证多分支
  数据配对。

**目标设计（评审定稿 v2：值语法统一，见 spec-p2 §3.2）**

1. DSL 中节点入参**不设 Const/Template 包装类型**，由单一递归解析器处理三种叶子：

   ```yaml
   nodes:
     - key: get_alerts
       type: http
       config:
         url: "${config.sdn_base_url}/monitor/v2/alert/page"  # 字符串一律按模板处理
         headers: {Authorization: "Bearer ${nodes.extract_token.outputs.access_token}"}
         body:                                  # 复合结构，叶子各自解析
           interval: {ref: [input, hours]}      # 类型保真引用（唯一引用语法）
           category: "PE端口Down"               # 无 ${} 即字面量
           page_num: 1                          # 非字符串 = YAML 字面量
   ```

   规范引用形态唯一：`{ref: [段, ...]}` 路径段数组；`nodes.<key>.outputs.<field>`
   只是它的点分序列化，且**只允许出现在 `${}` 模板内**；转义 `$${`。
   校验管线唯一：`extract_ref_paths`（含模板内嵌）→ `RefValidator`。

2. **保存期静态校验（fail-fast at PUT）**：
   - 引用的 node_key 必须存在、字段必须在该节点 output 契约内，
     **引用深度 ≤ 契约声明深度**（`fields` 嵌套声明）；`type: json` 为黑盒，
     禁止子路径引用（要拆必须过 python 节点投影）；
   - 引用类型与目标参数类型做兼容校验（Coze adapt、Dify 发布校验同款）；
   - 禁止引用下游节点；**并行兄弟分支互不可见**（Dify 同款）；
   - loop body 节点的 outputs 只能被 body 内引用，body 外只见
     `nodes.<loop_key>.outputs.collected`；
   - 条件边升级为结构化条件树（对齐 Coze selector）：
     `{op, left: 值, right: 值|None}`（左右值同走统一值语法），废弃字符串表达式。
3. 运行时缺失引用从"静默 None"改为：契约必填 → 执行前校验失败；可选 → 显式默认值。
4. 兼容迁移：v1 YAML 在加载期自动改写（`{node}_result.x` →
   `{ref: [nodes, node, outputs, x]}`；http 裸 `{var}` → `${var}` 模板），并输出迁移报告；
   不合法（指向不存在字段）的旧定义在 v2 保存时报错而不是继续静默。

---

### c. 工作流分型：chat 与 task 显式区分

**现状**

无类型字段；所有流吃自由 dict；字符串 input 被自动包成 messages
（registry.py:98-119）；chat 能力在引擎外由 chatflow_graph 包装产生。

**目标设计（对齐 Dify chatflow/workflow，复用本项目 AgentApp 体系）**

```yaml
kind: task
inputs:                         # 仅 task；结构化、类型化（扩展现有 StateFieldSchema）
  - key: alert_ids; type: List[str]; required: true
outputs:                        # 仅 task；结束节点必须产出且通过校验
  - key: report; type: str
features:
  timeout: 600
---
kind: chat
# 无 inputs：入参固定为 input.query(+ files)，系统提供 sys.conversation/session
features:
  memory: { enabled: true, window: 20 }   # g：显式开关
  streaming: true
```

规则：

1. **task**：一次性、无记忆、无会话；入参按 `inputs` 校验（422 给字段级错误），
   出参按 `outputs` 校验；执行通道是 API（同步 + 后续 SSE）。
2. **chat**：唯一业务入参是 `query`（字符串；files 作为 sys.inputs.files 预留）；
   必须产出 assistant 回复；通过现有 AgentApp（engine="workflow"）+ 会话体系运行，
   `conversation_id/session_id` 由会话层提供，不再允许把 chat 工作流当裸 task 调
   （execute 端点对 kind=chat 返回 409/引导走会话端点）。
3. 结束语义：引入虚拟 End/Answer 节点概念（不必新增画布节点也可先由约定字段实现：
   task 的 `outputs` 映射、chat 的 answer 字段），消除当前"最终 state 整个返回 +
   extract_reply 靠猜末尾 AIMessage"（chatflow_graph.py:33-56）。
4. `synthesize_run_input` 这类隐式转换在 v2 中删除，由分型后的显式适配取代。

**API 形态建议**（前端可直接对接）：

- `POST /workflows/{id}/tasks`：body 即 inputs 对象；返回 `{outputs, run_id,...}`；
- chat 走既有 AgentApp 会话发消息接口（无需新聊天协议），workflow 只是其引擎；
- 保留 `POST /execute` 一个迁移周期，按 kind 内部分流并标注 deprecated。

---

### d. 嵌套规则：chat 可嵌 task、task 可嵌 task、task 禁嵌 chat

**现状**

subworkflow 节点可引用任意流（subworkflow_node.py），仅环检测 + 深度≤3
（registry.py:296-303）；被调流可后于父流保存。

**业界**

- Dify：任务型工作流发布为工具后才能被调用（契约=Start/End），chat 能力不通过
  嵌套扩散；snippet 是复制而非引用；
- Coze：subworkflow 节点钉 `WorkflowID + WorkflowVersion`，编译期持有子流 schema；
  另有 workflow_reference 静态依赖表支撑删除拦截与规则校验；
- n8n：子流必须装 Execute Workflow Trigger（声明可被调用与输入契约），并可设
  "This workflow can be called by" 白名单。

**目标规则**

| 父 \ 子 | chat | task |
| --- | --- | --- |
| chat | ✗ | ✓ |
| task | ✗ | ✓ |

理由：chat 子流意味着会话/记忆语义泄漏进一次确定性计算（输出依赖历史→不可预测、
难审计、难复用），三家产品事实上都不让对话状态反向流入任务。

工程落点：

1. subworkflow 节点配置：`workflow_id` + `version`（钉发布版本，对齐 Coze/n8n），
   只能选 kind=task 的流；保存期校验被引用流存在、已发布、类型合法；
2. 新增**静态依赖表** `workflow_reference(workflow_id, referenced_id,
   referenced_version, node_key)`（Coze 同款）：保存时重算；删除/下线被引用流时
   阻断并列出影响面；深度（默认 3，可配）与环检测保留并前移到保存期 + 运行期双检；
3. 保留"被调子可以晚保存"的灵活性，但**发布父流时**所有依赖必须存在且已发布
   （草稿可引用草稿，发布做强校验，对齐 Dify 发布门禁）。

---

### e. 父子参数交互：仅经 input/output schema，上下文隔离

**现状**

`inherit_input=true` 把外层整个 state（含 messages）拷给内层
（subworkflow_node.py:112）；`input_map` 可写任意内层键；子流输出是整个最终 state。

**目标设计（契约映射，对齐 Coze mapping / n8n Trigger fields）**

```yaml
- key: enrich_alerts
  type: subworkflow
  inputs:
    workflow_id: alert_enricher
    version: "3"
    inputs_mapping:                  # 父侧值 -> 子 inputs 字段（统一值语法），按子契约校验
      alert_ids: { ref: [nodes, fetch, outputs, ids] }
      dry_run:   false               # 非字符串 = 字面量；字符串值即模板语法
  outputs: [enriched, stats]         # 来自子流 outputs 契约；本节点 output 契约
```

1. 内层运行只构建 `{input: {...mapping...}}` + `sys`（含 parent_run_id 等），
   **删除 inherit_input 全量透传**；需要上下文时显式逐字段映射（opt-in，
   Coze parent_intermediate 同理）；
2. 父节点可见的子结果**仅子流 outputs 契约字段**，不回传整个内层 state；
3. 父子 VarPool 完全独立（当前已用独立 LangGraph 执行，天然成立），契约是唯一边界；
4. 映射在保存期按子流已发布 schema 做字段存在性/类型校验（子流未发布时用草稿
   schema 并在发布时复验）。

---

### f. 审计与回溯：run 树 + session/trace 串联

**现状（最弱的一项）**

- 单表 `workflow_run` 无 root/parent/session/trace/version 列
  （workflow_run.py）；
- 子流不独立落库，只靠日志改名前缀 `sub_b/sub_c/c1`（registry.py:324-335），
  子 run_id 藏在节点 output 摘要里；
- chatflow 路径完全不落 workflow_run；
- 无定义快照、无 Langfuse 关联、不可重放。

**业界标杆**

- Coze：`workflow_execution.root_execution_id/parent_node_id/log_id` +
  `node_execution.sub_execute_id/composite_node_index`（一次数据流一棵完整树）；
- Dify：run 快照 graph，node_executions 有 index/predecessor/parent 链；
- n8n：执行带 graph/workflow 快照、callerContext、W3C traceparent，父子执行
  双向跳转。

**目标数据模型（后端 v2）**

```
workflow_run
  id(run_id), workflow_id, workflow_version,          # 钉版本
  kind, mode(debug|release|single_node), trigger(api|chat|subworkflow)
  root_run_id,            # 最顶层 run；自己为根时 = id
  parent_run_id NULL,     # 直接父 run
  parent_node_key NULL,  # 父流中的 subworkflow 节点
  session_id NULL,        # chat 会话（复用现有 AgentApp session 体系）
  trace_id,               # Langfuse/OTel trace（根 run 生成，子流传播）
  status, input(JSON, 已按 schema), output(JSON), error,
  duration_ms, token_in/out, created_by, created_at, finished_at,
  definition_snapshot(JSON/Text)   # 本次运行的完整定义（Dify/n8n 同款）

workflow_node_run
  id, run_id(FK), node_key, node_type, attempt,
  iteration_index NULL, iteration_item 摘要 NULL,   # loop/并发每次迭代一行（spec-p2 §5）
  sub_run_id NULL,        # subworkflow 节点 -> 子 workflow_run.id（下钻）
  status, inputs(JSON, 脱敏/截断), outputs(JSON), error,
  started_at, finished_at, duration_ms, tokens, span_id
  索引(run_id), (sub_run_id), (root via join)
```

关键机制：

1. **持久化下沉到引擎层**：当前落库发生在 api.py（仅一条调用路径）。v2 在
   registry 执行层引入 RunRecorder 端口（ports.py 模式，宿主注入 DB 实现，引擎仍不
   import app.core），保证 API 执行、subworkflow 嵌套、chatflow 包装三条路径**每一层
   run 都独立落库**并共享 root_run_id；日志前缀方案废弃（节点名回归干净，层级用
   parent_run_id/sub_run_id 表达）。
2. **一次数据流查询**：`GET /runs?root_run_id=` / `?session_id=` 返回 run 树；
   `GET /workflows/{id}/runs/{run_id}` 内含 nodes 明细与子 run 引用（前端 Trace
   抽屉从扁平列表升级为树）。
3. trace 传播：根执行生成 trace_id 注入 `sys` 并沿 _run_nested 透传；LLMNode 调用
   改为带 callbacks/config（满足 AGENTS.md 的 Langfuse 红线），节点 span 与
   workflow_node_run 互相关联（span_id）。
4. mode=debug（画布试运行/单节点）与 release 区分（Coze 同款），debug 不进正式
   历史或可单独清理；失败 run 也落节点部分轨迹（现状已具备，保留）。
5. 保留策略：节点 I/O 沿用脱敏+截断（500/10000），增加按状态配置保留期。

---

### g. 一次性调用与记忆开关

**现状**

task/chat 不分；chatflow 每轮全量重放历史且无开关（chatflow_graph.py:78-91）；
workflow 引擎自身无记忆。

**目标规则（与 c/f 联动）**

1. **task 永远一次性**：无 session、无历史加载、无记忆；每次调用只由 inputs 决定
   输出（纯函数语义，便于缓存/审计/重放）。
2. **chat 记忆可配置**：`features.memory = {enabled: bool, window?: int,
   strategy?: "full"|"window"}`：
   - enabled=false：每轮只带当前 query（会话记录仍在会话表留档，但不进入工作流上下文）；
   - enabled=true：chatflow 包装层按 window 加载历史消息注入（当前实现是"全量"，
     加窗口裁剪即可，复用 runtime 已有的压缩/记忆设施）；
   - 配置存工作流定义并随版本快照；
   - chat 工作流内可通过 `sys.session_id` 关联外部长期记忆（mem0 是平台既有能力，
     后续按需暴露为节点，而不是隐式生效）。
3. 流式：chat 默认应支持 SSE/流式（当前 wrapper 只能单 chunk，是已知限制 D4）；
   建议作为 v2 后续阶段目标，先在 features 中声明 streaming 能力位，前端按能力渲染。

---

## 2. DSL v2 建议草案（汇总）

```yaml
schema_version: "2"
workflow_id: sdn_alert_inspection
kind: task                      # chat | task
name: SDN 告警巡检              # 修复 description/name 丢失
status: draft                   # draft | published（配合版本）
inputs:  [{key, type, required, default?, description?}]
outputs: [{key, type, description?}]
features:
  memory: null                  # chat: {enabled, window}
  allow_private_networks: true
  timeout: 600
config:                         # 工作流级静态配置（由 state_schema 中的常量迁移）
  sdn_base_url: { value: "https://192.168.118.176:8711" }
secrets:                        # 只允许引用，不落明文
  sdn_password: { env: SDN_PASSWORD }
nodes:
  - key: get_token              # 统一叫 key（替代 name 歧义）
    type: http
    config:                     # 值语法：字符串=模板，{ref}=类型保真，其余=字面量
      url: "${config.sdn_base_url}/oauth/token"
      method: POST
      body: {username: {ref: [secrets, sdn_username]}, device_id: 12345}
    outputs:                    # 嵌套声明消灭隐藏字段；type: json 为黑盒禁子路径引用
      - {key: status_code, type: int}
      - {key: response, type: object, fields: [{key: access_token, type: str}]}
  - key: loop_alerts            # loop（P2 落地）：游标 + 显式 body + 三通道退出
    type: loop
    config:
      items: {ref: [nodes, get_alerts, outputs, response, data]}
      body: [inspect_interface, enrich]
      max_iterations: 50
      exit_when: {op: le, left: {ref: [nodes, enrich, outputs, remaining_count]}, right: 0}
      parallel: false           # true => Send 分发 + max_concurrency（for-each 并行）
    outputs: [{key: collected, type: list}]
edges:
  - {source, source_handle?, target}
  - source: prepare_check
    branches: [{when: {condition 树}, target: ...}, ...]
  - {source: classify, target: check_a}     # 多出边 = fan-out 并发（兄弟分支互不可见）
  - {source: classify, target: check_b}
subworkflow: { max_depth: 3 }
ui_layout: { ... }              # 持久化修复：DB 重建不丢
```

迁移要点：v1 定义在加载层自动升级为 v2 内存模型（state_schema 常量 → config、
`{node}_result` refs → namespaced refs、state_keys 提升 → 显式 outputs/映射、
kind 推断：被 AgentApp 绑定的流→chat，其余→task，允许人工修正）；DB 增加
schema_version 双读，PUT 一律写 v2。

---

## 3. 后端实施分期建议（本期只设计，后续按 RDP 落地）

| 阶段 | 内容 | 可独立交付的价值 | 对前端的契约预告 |
| --- | --- | --- | --- |
| P1 | DSL v2 骨架：schema_version、kind、name/status、inputs/outputs、v1→v2 加载迁移与校验；修复 store 丢 schema/ui_layout | 分型与契约基础 | GET/PUT DTO 增字段，旧前端继续可用 |
| P2 | VarPool 命名空间 + **统一值语法（递归解析器）** + 结构化 Ref + 变量目录 API + 条件树 + **loop 节点（items/while）+ fan-out/for-each 并发编排**；保存期引用校验 | 消除静默 None/变量冲突；循环与并发显式化 | 节点表单接 catalog，变量选择器替换手输；loop/并发面板 |
| P3 | 审计 v2：workflow_run 扩列 + workflow_node_run 表 + RunRecorder 端口（三条路径全覆盖）+ root/session/trace 串联 + 定义快照；Langfuse 回调接入 LLMNode | 子流可钻取、chat 有审计 | Trace 抽屉升级树、runs API 形态变化（保留旧端点一版） |
| P4 | subworkflow 契约化：mapping 校验、禁 inherit_input、版本钉选、workflow_reference 表与嵌套规则（task 禁嵌 chat） | 隔离与复用 | 子流表单改"选流+字段映射" |
| P5 | chat memory 开关/窗口 + task/chat 端点分流（/tasks）+ 发布/草稿与不可变版本表 | 记忆可配、可回溯版本 | 执行对话框按 kind 切换表单/对话；版本 UI |
| P6（可选） | SSE 流式、单节点调试、snippet 式复制复用（Loop/Batch 与并发编排已前移至 P2） | 对齐业界完整体验 | 流式调试面板 |

> 各阶段的详细研发计划（TC 卡 / 冻结契约 / TDD / DoD / 前端契约）见本文件夹
> `spec-p1` ~ `spec-p6`；**表与本节草案如与 spec 冲突，以 spec 为准**（评审后的
> 值语法统一、契约嵌套声明、loop/并发前移等修订已回写 spec）。

建议顺序理由：P1/P2 是后面一切的数据基础；P3 独立价值高且不破坏 DSL；P4 依赖 P1
的 kind 与 P2 的 Ref；P5 收口分型语义。每阶段独立 TDD（引擎红线不变：app.workflow
不 import app.core，新增能力继续走 ports 注入）。

**需要同步更新的治理文档**：`docs/workflow-reimpl-plan/spec/CONTRACT.md` 的冻结签名
（§4）与行为语义（S1–S24）将被 v2 取代，应在 P1 立项时先出 CONTRACT v2 草案，
避免代码先动、契约后补。

---

## 4. 风险与待决策点

1. **v1 存量迁移**：`config/user/*.yaml`（尤其 sdn 样例，含循环+state_keys 提升+
   明文密钥）需要自动迁移工具 + 人工复核；建议迁移器输出"无法自动转换"清单。
2. **同流串行锁**：per-workflow RLock（registry.py）在 chat 分型后会让同流多会话
   排队；v2 应改为按 run 隔离（锁只保护注册表变更），属于 P3/P5 顺带修正。
3. **workflow_id 语义**：当前 id 既是文件名又是 PK；引入版本后建议
   `(workflow_id, version)` 唯一、运行按版本，id 保持稳定（子流引用稳定）。
4. **chat 回复投影**：取消"整个 state 返回 + 猜 AIMessage"后，需要定义 chat 工作流
   的 Answer 出口（建议 LLM/react 节点可标记为 answer 来源，或引入 answer 节点）。
5. **会话存储边界**：chat 记忆窗口在 chatflow wrapper 层做，还是下沉到引擎节点做
   （Dify 节点级 memory toggle vs 平台级会话）——建议第一版放包装层（改动小、与
   AgentApp 会话体系一致），后续再开放节点级控制。
6. **版本与发布**：是否本期就上 draft/published（建议上，子流钉版本依赖它）；
   若资源紧张，P1 可先存不可变快照表，发布门禁放 P5。

---

## 5. 对用户七项诉求的直接回答

- **a 成立**：建独立 VarPool，保留根命名空间（sys/input/nodes/output/config/secrets），
  节点只写自己的 outputs，废弃顶层提升与魔法键。
- **b 成立**：引用统一为结构化 Ref（node_key + 字段路径），模板只有一种写法，
  保存期强校验、未命中即报错。
- **c 成立**：DSL 增加 `kind: chat|task`；chat 只有 query 入参，task 有类型化
  inputs/outputs。
- **d 成立**：chat→task、task→task 允许；task→chat 禁止；发布期校验 + 依赖表 +
  版本钉选。
- **e 成立**：父子只通过 inputs/outputs 契约映射交互，删除 inherit_input 全量透传，
  子结果仅暴露声明字段。
- **f 成立**：run 树模型（root_run_id/parent_run_id/parent_node_key/session_id/
  trace_id + 节点行 sub_run_id），三路径全落库，按 root/session 查一次数据流；
  Langfuse 贯通。
- **g 成立**：task 强制一次性无记忆；chat 的记忆通过 features.memory 显式开关
  （+窗口），关闭则只带当前 query。
