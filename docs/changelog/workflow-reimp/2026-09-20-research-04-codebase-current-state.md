# 本仓库 Workflow 实现现状调研

> 调研日期：2026-09-20
> 范围：`app/workflow/` 自研声明式工作流引擎、`app/services/agents/` 的 chatflow 集成、
> `app/models/` 持久化模型、`app/workflow/api.py` HTTP 接口、`agent-web` 对接面。
> 方法：逐文件阅读源码（行号引用对应当前 main 分支）。
> 本文只陈述现状与问题证据，改进建议见
> [2026-09-20-analysis-05-issues-and-backend-redesign.md](2026-09-20-analysis-05-issues-and-backend-redesign.md)。

---

## 0. 一句话总览

引擎已经具备"YAML DSL → LangGraph 编译 → 进程级注册表执行 → 节点日志收集 → DB 双存储
+ 运行历史"的完整骨架，并扩展了 python/react/subworkflow 节点与 chatflow 包装；但在
**变量模型、引用契约、chat/task 分型、嵌套隔离、审计串联、记忆配置**六个方向上仍是
"单图扁平 state + 约定式访问"的早期形态，正是用户提出 a–g 问题的根源。

---

## 1. 模块地图

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `app/workflow/models.py` | 205 | DSL Pydantic 模型、异常族、YAML 加载 |
| `app/workflow/state.py` | 131 | 动态 state 模型工厂（create_model） |
| `app/workflow/graph_builder.py` | 222 | DSL → LangGraph StateGraph 编译、条件路由 |
| `app/workflow/registry.py` | 411 | 进程级注册表、执行/串行锁、运行日志收集、嵌套守卫 |
| `app/workflow/store.py` | 401 | DB + YAML 双存储与同步 |
| `app/workflow/ports.py` | 62 | 三个不透明注入端口（ChatModelFactory/WorkflowRunner/ToolResolver） |
| `app/workflow/utils.py` | 59 | dot-path 解析、state→dict、输出写回 |
| `app/workflow/api.py` | 708 | HTTP CRUD + execute + runs 查询 |
| `app/workflow/nodes/*.py` | — | base/factory + llm/http/python/react/subworkflow 五类节点 |
| `app/models/workflow_definition.py` | 109 | 3 张定义表（definition/node/edge） |
| `app/models/workflow_run.py` | 49 | 1 张运行历史表 |
| `app/services/agents/chatflow_graph.py` | 97 | 把 workflow 包成单节点对话图 |
| `app/services/agents/runtime.py:933+` | — | `WorkflowAppRuntime`（engine="workflow" 的 AgentApp 运行时） |

---

## 2. 工作流 CRUD 定义（模型与接口）

### 2.1 DSL 模型（`models.py`）

```python
class WorkflowDefinition(BaseModel):           # models.py:125
    model_config = ConfigDict(extra="ignore")  # 注意：未知字段静默丢弃
    workflow_id: str
    entry_point: str
    nodes: list[NodeDefinition]
    edges: list[EdgeDefinition] = []
    state_schema: dict[str, StateFieldSchema]  # 唯一的"变量声明"，扁平全局
    ui_layout: dict | None = None
    allow_private_networks: bool = True
    operator_logs: dict[str, OperatorLog]      # 节点 input/output schema 声明位
    execution_history: list[ExecutionLog]      # 仅内存、只留最后一次

class NodeDefinition: name, type: str, config: dict
class EdgeDefinition: source, target, condition: str | None
class StateFieldSchema: type, default, description, reducer("add"|"last"|None)
```

关键事实：

1. **没有工作流类型字段**：不存在 chat/task 之分，所有工作流入参都是自由 dict。
2. **没有工作流级 input_schema/output_schema**：对外契约只有一份扁平 `state_schema`
   （且字段带 default，同时充当"配置项"），开始/结束节点不存在。
3. `extra="ignore"` 导致 YAML 里的 `description:` 等被静默丢弃
   （`config/examples/condition_branch.yaml:15` 写了 description，模型里没有该字段）；
   DB 父表有 `description` 列（`workflow_definition.py:35`）但保存路径从不写入。
4. `operator_logs` 名义上是节点的声明式 input/output schema（`models.py:117`），
   实际注册时被空 schema 自动补齐（`registry.py:375-383`），YAML 中也全是
   `input_schema: {}`（见 sdn 样例 310 行起）——**节点输出契约形同虚设**。

### 2.2 持久化：DB + YAML 双存储（`store.py` + 两张模型）

- 表：`workflow_definition`（PK=workflow_id，body 存完整 YAML，version 计数，
  content_hash）、`workflow_node`、`workflow_edge`（FK CASCADE，node 表有
  state_keys 列但保存时未写入）。
- DB 是 source of truth，YAML 是运行时副本：保存双写，启动以 YAML 目录为准
  （`main.py:194` `build_registry(DEFAULT_CONFIG_DIR=examples + config/user)`，
  **不从 DB 装载**），另有启动 backfill/sync（store.py 末尾）。
- **重要缺陷 1**：`_asset_to_definition()` 重建时写死 `state_schema={}`
  （`store.py:296`），即走 DB 三表重建路径会丢掉全部 state_schema；ui_layout 也未重建。
  之所以暂未爆雷，是因为运行时实际只从 YAML/body 加载。
- **重要缺陷 2**：`version` 只是自增计数（`store.py:187`），没有版本快照表、
  没有 draft/published 区分、没有运行钉版本——PUT 全量覆盖后旧定义不可回溯。
- workflow_id 有白名单 `^[A-Za-z0-9_-]{1,64}$`（store.py:40）。

### 2.3 HTTP 接口（`api.py`，统一信封 `{code,message,data}`，全部需登录）

| 方法/路径 | 权限 | 说明 |
| --- | --- | --- |
| GET `/workflows` | 登录 | 仅返回注册表摘要（id/node_count/entry_point），不含分页 |
| GET `/workflows/capabilities` | 登录 | `{can_edit}`（用户名白名单 `WORKFLOW_ADMIN_USERNAMES`） |
| GET `/workflows/{id}?format=json\|yaml` | 登录 | 全量定义（排除 execution_history） |
| PUT `/workflows/{id}` | 管理员 | **全量替换**（upsert）；校验→编译注册→双写；持久化失败回滚注册表 |
| DELETE `/workflows/{id}` | 管理员 | 注册表 + YAML + DB 一起删 |
| POST `/workflows/{id}/execute` | 登录 | 同步执行（线程池），落一条 WorkflowRun |
| GET `/workflows/{id}/runs` | 登录 | 运行历史分页 |
| GET `/workflows/{id}/runs/{run_id}` | 登录 | 单次运行详情（含 execution_logs） |

- 没有 POST 创建端点（PUT 即 upsert）；没有流式/SSE 端点；没有"按版本执行""单步调试"。
- execute 对请求体有特判：前端发 `{"input": {...}}`，取内层 dict；否则整包当 state
  （`api.py:429-431`）——入参契约没有 schema 校验。
- PUT 侧安全策略：节点类型白名单（llm/http/python/subworkflow/react，api.py:181）、
  http 注册期 SSRF 校验（模板 URL 跳过，执行期兜底）、python 走 HTTP 强制
  sandboxed + AST 预检、llm 的 provider_ref 做存在性校验。

---

## 3. 执行引擎现状

### 3.1 动态 state（`state.py`）

- 编译时用 pydantic `create_model` 按 `state_schema` 动态造字段：
  `reducer=add → Annotated[list, operator.add]`；`last → _last`；其余普通字段；
- **自动注入**：`history`（未显式声明时）为 add channel；为每个节点预声明
  `{node_name}_result: Any = None` 槽位（state.py:113-124，EXP-G8 方案 1）。
- 基类 `extra="allow"`：state 对额外键宽容，理论上任何键都能在运行时写入。

### 3.2 节点输出如何写回 state（`utils.py:34-59`）

```python
def map_output_to_state(node_name, node_output, state, *,
                        dual_write=False, history_increment=True, state_keys=None):
    result = {f"{node_name}_result": node_output}   # 约定槽位
    if dual_write: result.update(node_output)        # 平铺双写（当前无节点启用）
    for key in state_keys or []: ...                 # 指定 key 提升到顶层
    if ...: result["history"] = [f"{node_name}: {str(output)[:100]}..."]
```

**调用事实**：

- llm/http/react/python 节点都以默认 `dual_write=False` 调用 → 节点输出**只进
  `{node_name}_result` 一个槽**（llm_node.py:225、http_node.py:217、react_node.py:149、
  python_node.py:157）。代码注释里的"R3 出口双写"已是**过时描述**。
- python 节点可通过 `state_keys` 把任意输出键提升为顶层 channel
  （python_node.py:95），sdn 样例用它把 `has_next`、`messages` 写到顶层。
- 这就是当前"变量管理"的全部机制：**约定前缀 + 可选键提升**，没有统一变量池抽象。

### 3.3 节点间引用：四种互不相同的语法（用户问题 a/b 的核心证据）

| 场景 | 写法 | 解析位置 |
| --- | --- | --- |
| HTTP URL/header/body 模板 | `{get_token_result.response}`、`{a.b.c}` | http_node.py:38 正则 + `render_template` |
| Python 节点取参 | `inputs: {token_response: get_token_result.response}` | python_node.py:161-163 |
| React 节点取参/提示词 | `inputs:` dot-path；system_prompt 用 `{x}` | react_node.py:90-95, 77-88 |
| Subworkflow 入参映射 | `input_map: {inner_key: outer.dot.path}` + `inherit_input` | subworkflow_node.py:110-120 |
| 条件边 | `prepare_check_result.current_device`、`has_next == 'true'` | graph_builder.py:182-222 |

共同点与问题：

1. 全部解析为对**同一个扁平 dict（整个 state）**的 dot-path 查找
   （`utils.resolve_dot_path`），路径首段可能是 `{node}_result`、被提升的 state_key、
   调用方传入键（`input`/`messages`）或 state_schema 字段——**没有命名空间约束**。
2. **未命中静默返回 None**（utils.py:15-22）：模板里保留原占位符、映射里直接跳过该键、
   条件按 None 处理。引用拼错节点名/字段名在保存期无任何报错。
3. 条件是字符串表达式（仅支持 `path == '字面量'` 或真值，graph_builder.py:216-222），
   不可结构化校验，比较靠 `str == str`（所以 sdn 里有 `has_next == 'true'` 这种字符串标记）。
4. 节点输出结构是各节点私有约定且无 schema：llm=`{response, model}`、
   http=`{status_code,url,response}`、python=任意 dict、react=`{result,messages}`、
   subworkflow=被调流完整最终 state。引用方必须"背"这些隐式字段名。

### 3.4 图编译与执行

- 七步编译（graph_builder.py:58-79）：校验 → 动态 state → StateGraph → 节点
  （`add_node(name, node.build_runnable())`）→ 边（普通/条件互斥，条件走
  add_conditional_edges + path_map）→ entry → `graph.compile()`。
- **workflow 图编译时没有 checkpointer**（graph_builder.py:79），无断点/恢复；
  执行是同步 `workflow.invoke(...)`（registry.py:246），HTTP 侧包一层 run_in_threadpool。
- 没有流式：节点 token 无法透传（chatflow 包装层也只回一个整块，runtime.py 的
  WorkflowAppRuntime._stream 明确说明 MVP 单 chunk）。
- 支持环：边可以回指上游节点（sdn 样例 parse_result→prepare_check 循环），
  依赖 LangGraph 默认 recursion_limit=25 兜底，没有显式 Loop 节点语义。
- 并发模型：每个 workflow_id 一把 RLock，**同一工作流的所有执行完全串行**
  （registry.py:217-267，S10/ADR-004）；不同工作流并行。这在 chat 场景意味着
  同一工作流被两个会话同时使用也要排队。

### 3.5 输入合成与"伪聊天"（registry.py:98-119）

`synthesize_run_input`：若传入含字符串 `input` 且无 `messages`，自动包成
`[{"role":"user","content":input}]`。`input`、`messages` 因此成为两个**魔法顶层键**：
LLM 节点只认 `messages`（llm_node.py:205-208），HTTP 模板常引用 `{input}`。

### 3.6 子工作流（subworkflow 节点，S23/S24）

- 配置（subworkflow_node.py:38-53）：`workflow_id`、`input_map: {内层键: 外层dotpath}`、
  `inherit_input: bool`。
- 执行：registry 自注入 `_run_nested`（registry.py:271-322），守卫**环检测**与
  **最大嵌套深度 3**（栈上计数，含最外层），被调流不存在是运行期错误（允许先存父后存子）。
- 现状与用户诉求的差距：
  - **没有 chat/task 互嵌规则**：任何流可嵌任何流；
  - **没有 schema 契约**：input_map 的内层键是自由字符串，可写入任意顶层键
    （包括 `input`/`messages`/子节点 `{name}_result`）；`inherit_input=true` 时
    **外层整个 state（含 messages）原样拷给内层**（subworkflow_node.py:112），
    没有上下文隔离；
  - 子流输出是**整个最终 state**，仅以 dual_write=False 放在父级
    `{sub_node}_result` 下（避免平铺覆盖），父级要靠 dot-path 自行猜字段；
  - 子流独立编译/独立 state，但隔离只靠"不放平"这一条约定。

### 3.7 记忆

- **引擎自身完全没有记忆概念**：每次 invoke 独立，历史消息要调用方在 `messages`
  里全量带上。
- chat 能力在引擎之外：AgentApp `engine="workflow"` 时由
  `chatflow_graph.build_chatflow_graph` 包一个单节点 LangGraph
  （chatflow_graph.py），**每轮把 checkpoint 里累积的完整 messages 重放给工作流**，
  回复投影规则是"取 output.messages 末尾 AIMessage，否则把整个 output JSON dump"
  （chatflow_graph.py:33-56, 78-91）。
- 因此：① 记忆开关不存在，永远全量重放；② 每轮**整个工作流从头跑一遍**
  （stateless replay）；③ 该路径**不写 WorkflowRun 表**（持久化只在 api.execute
  里做，见 §4）；④ 无 interrupt（runtime.py 注释 D6）。

---

## 4. 审计与回溯现状

### 4.1 持久化的只有一张扁平表（`workflow_run.py`）

```
workflow_run: id, workflow_id(索引), run_id(唯一), status(success/failed),
  input_data(JSON), output_data(JSON, 失败时为空), error_message,
  execution_logs(JSON list), duration_ms, node_count, created_by, created_at
```

- **没有** `parent_run_id` / `root_run_id` / `session_id` / `conversation_id` /
  `trace_id` / `version` / `trigger_source` 列；无法按一次业务数据流或一个会话聚合。
- `execution_logs` 是节点日志数组，每条含 node_name/node_type/input_data/
  output_data/execution_time_ms/error（models.py:105-114），经脱敏+截断 500 字符
  （api.py:127-143），LLM 输入只存 message_count、HTTP 只存 method+url（S15/H6）。

### 4.2 子工作流的审计方式：日志前缀拍平，不独立落库

- 内层执行通过 `_merge_inner_logs` 把内层节点日志**改名为 `caller/node` 后塞进外层
  collector**（registry.py:324-335），多层嵌套形成 `sub_b/sub_c/c1` 字符串前缀；
- 子流的 run_id 仅出现在 subworkflow 节点 output_data 的摘要里
  （subworkflow_node.py:140-144）；**内层 run 不产生独立 WorkflowRun 行**，
  无法单独查询、无法向下钻取、没有父子拓扑，只有一个扁平列表和字符串层级；
- definition.execution_history 只留最后一次（S12）且是内存态，重启即失。

### 4.3 覆盖面缺口

- 只有 POST `/execute` 路径落库；**chatflow（AgentApp 对话）路径完全不落
  WorkflowRun**，对话消息虽在 AgentApp 自己的 session/message 体系里，但和工作流
  run 之间没有任何 id 关联。
- trace 缺失：`app/workflow/` 下 grep 不到任何 langfuse 引用；LLMNode 直接
  `llm.invoke(messages)`（llm_node.py:184）不传 callbacks/config；项目 AGENTS.md
  "所有 LLM 调用必须有 Langfuse tracing"在工作流引擎内未落实。宿主工厂
  `resolve_chat_model`（provider_service.py:45）只构造 client，trace 上下文无法
  跨线程池/子流传播。
- 可回溯但不可重放：有 input/output/log，但没有当时定义快照（PUT 覆盖后只能看现在的图）。

---

## 5. 前端对接现状（为后端设计预留的事实）

- API 客户端：`agent-web/src/api/workflow.ts`——列表/详情/能力/PUT/DELETE/execute/
  runs 列表/详情，类型里节点类型联合写死 `'llm'|'http'|'python'|'subworkflow'|'react'`，
  execute 请求体固定 `{ input }`，超时 600s。
- 视图（`agent-web/src/views/workflow/`）：ListView、DesignerView（VueFlow 画布）、
  NodePalette、5 种节点表单（Llm/Http/Python/React/SubWorkflow）、StateSchemaPanel、
  ConditionEdgeDialog、ExecuteDialog（ExecuteInputFields 从 state_schema 生成输入表单）、
  TraceDrawer、RunHistoryDialog、YamlPreviewDrawer。
- AgentApp 侧已预埋 `engine: 'deepagents'|'workflow'` + `workflow_id` 绑定
  （api/agentapps.ts）。
- 含义：后端 DSL 升级必须考虑 ① 节点类型联合与每节点表单；② state_schema 面板
  （未来要分裂成 input/output schema）；③ execute 对话框的入参形态；④ trace 抽屉
  目前按扁平 logs 渲染。这些在下一阶段前端改造，但**后端契约要一次设计到位**。

---

## 6. 已有的真实样例证据

`app/workflow/config/user/sdn_alert_inspection.yaml`（11 节点生产级样例）集中暴露了
当前模型的所有 workaround：

- 循环用条件边回指（parse_result → prepare_check）+ 字符串标记 `has_next == 'true'`；
- 用 python 节点 + `state_keys: [messages]` 手工把数据"提升"到顶层喂给 LLM；
- 节点间一律 `{xxx_result.field}` / `inputs:` dot-path；
- **把明文密码写进 state_schema 默认值**（sdn_password 默认值，第 253-257 行）——
  全局配置与密钥没有 env/secret 分层；
- operator_logs 全空；ui_layout 手工维护坐标。

---

## 7. 现状问题清单（与用户 a–g 对应索引）

| 编号 | 问题 | 证据节 |
| --- | --- | --- |
| a | 无统一变量池：扁平 state + `{name}_result` 约定 + state_keys 提升 + 魔法键 input/messages/history，命名无保留、可冲突 | §3.1/3.2/3.5 |
| b | 五种引用语法并存、对扁平 dict 解析、未命中静默 None、无保存期校验 | §3.3 |
| c | 无 chat/task 分型；无工作流级 input/output schema；契约字段只有空壳 operator_logs | §2.1/3.5/3.7 |
| d | 子流无类型规则、无契约、可拿全量外层 state、输出为完整内层 state | §3.6 |
| e | 父子参数不经 schema 隔离（inherit_input 全量拷贝 / input_map 自由键） | §3.6 |
| f | 运行表无 root/parent/session/trace 列；子流不独立落库、靠日志字符串前缀；chat 路径不落 run；无 Langfuse | §4 |
| g | task 与 chat 未区分执行模型；记忆无开关（chatflow 永远全量重放）；无一次性显式约束 | §3.7 |
| 附 | 版本仅计数无快照；DB 重建丢 state_schema；description/ui_layout 丢失；同流执行串行；无流式/中断 | §2.2/3.4/4.3 |
