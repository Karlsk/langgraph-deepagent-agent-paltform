# 业界调研 02：Coze（扣子 / coze-studio）工作流设计

> 调研日期：2026-09-20
> 调研方式：开源仓库 `coze-dev/coze-studio`（Go 后端，基于 CloudWeGo Eino 编排框架）源码，
> 路径均在 `backend/domain/workflow/` 下；辅以公开资料。
> 关注三方面：① CRUD 定义 ② 执行引擎（变量/引用/嵌套/记忆）③ 审计回溯。
> coze-studio 是字节 Coze 的开源版，workflow 领域模型与商业版同源，工程化程度高，
> 尤其适合参考"结构化变量引用"和"父子执行链"两个主题。

---

## 1. 工作流的 CRUD 定义（模型与版本）

### 1.1 草稿 / 在线 / 版本 / 快照 四件套

DAL 模型（`internal/repo/dal/model/`）：

| 表 | 作用 |
| --- | --- |
| `workflow_meta` | 工作流元信息（名称、所属空间/应用） |
| `workflow_draft` | 画布草稿（自动保存，调试运行用 draft） |
| `workflow_online` | 已发布版本（线上运行只读它） |
| `workflow_version` | 发布历史版本（带 version 字符串，可回溯） |
| `workflow_snapshot` | 执行/发布时的画布快照 |
| `workflow_reference` | **工作流之间的静态依赖关系**（见 §2.5） |
| `app_static_conversation_*` / `app_dynamic_conversation_*` | chatflow（多轮对话流）的草稿/在线表 |

执行表 `workflow_execution` 上同时记录 `version`（发布版本，空表示 draft 调试）与
`commit_id`（草稿提交 id），运行记录可精确对应到某次画布内容。

### 1.2 画布模型（Canvas → Schema 两层）

- 前端画布结构：`entity/vo/canvas.go`、`vo/node.go`，节点 `Node{ID, Data{Meta.Title,
  Inputs...}}`，连线为边；
- 编译期转换成内部执行 schema：`internal/canvas/adaptor/to_schema.go`、
  `internal/schema/{workflow_schema,node_schema,branch_schema}.go`；
- 每种节点类型一个 adaptor（`internal/nodes/<type>/<type>.go`），负责把画布配置
  转换成类型化的 `NodeSchema`（含输入/输出 TypeInfo），**转换阶段做完整校验**。

### 1.3 节点类型清单（`entity/node_meta.go` 等）

内置类型覆盖：`Entry`（开始）、`Exit`（结束/输出）、`LLM`、`Code`、`HTTPRequester`、
`Knowledge`（检索/索引/删除）、`Plugin`（插件工具）、`Selector`（条件选择器）、
`IntentDetector`（意图识别）、`Batch`（批处理）、`Loop` + `Break`/`Continue`、
`SubWorkflow`（子工作流）、`VariableAggregator`（变量聚合）、`VariableAssigner` /
`VariableAssignerWithinLoop`（变量赋值）、`QuestionAnswer`（问答输出）、
`InputReceiver`/`OutputEmitter`（流式交互）、`Database*`（数据库 CRUD/SQL）、
`TextProcessor`、JSON 序列化/反序列化、以及一组 **Conversation 显式操作节点**
（创建/列出/更新/删除会话与消息、读取/清空会话历史）、`Interrupt`（人机中断）。

### 1.4 对外 API 形态（Coze 开放平台，开源版由 api 层实现）

- **任务型工作流**：`POST /v1/workflow/run`（同步）与 `/v1/workflow/stream_run`
  （SSE 流式），入参核心是 `workflow_id` + `parameters`（对象，键值由开始节点的输入
  参数声明决定），一次调用一次结果，**无 conversation_id 概念**。
- **对话（Bot/Chatflow）**：`/v3/chat` 系列，带 `conversation_id` 多轮串联、`bot_id`，
  Bot 在编排中把工作流作为插件/能力调用；chatflow 则是多轮形态的工作流。
- 调试端另有"试运行（debug run）"与"单节点调试（node debug）"，由执行模式字段区分。

---

## 2. 执行引擎

### 2.1 变量引用：结构化的 node_key + path（与本项目关系最密切）

`entity/vo/node.go` 原文：

```go
type NodeKey string

type FieldInfo struct {
    Path   compose.FieldPath `json:"path"`
    Source FieldSource       `json:"source"`
}

type Reference struct {
    FromNodeKey NodeKey           `json:"from_node_key,omitempty"` // 来源节点 key
    FromPath    compose.FieldPath `json:"from_path"`                // 节点内字段路径段数组
    VariableType *GlobalVarType   `json:"variable_type,omitempty"`  // 引用全局变量时的类型
}

type FieldSource struct {
    Ref       *Reference `json:"ref,omitempty"` // 引用别处变量
    Val       any        `json:"val,omitempty"` // 或：常量
    FileExtra *FileExtra `json:"file_extra,omitempty"`
}

type GlobalVarType string
const (
    ParentIntermediate GlobalVarType = "parent_intermediate" // 父工作流中间变量（嵌套时）
    GlobalUser         GlobalVarType = "global_user"         // 用户自定义全局变量
    GlobalSystem       GlobalVarType = "global_system"       // 系统变量
    GlobalAPP          GlobalVarType = "global_app"          // 应用级变量（数据库/长期变量）
)
```

要点：

1. **每个节点入参字段在 DSL 里要么是常量（val），要么是引用（ref）**，引用是
   `{from_node_key, from_path[]}` 的**结构化对象，不是字符串模板**。这就是
   "node_key.xxx" 格式固定化的落地形态：路径段数组天然支持嵌套对象/数组，且
   保存时可以做存在性与类型校验。
2. 类型系统 `TypeInfo{Type, ElemTypeInfo, FileType, Required, Desc, Properties}`，
   节点 schema 带类型化输入输出，连线/引用在 adapt 阶段按类型校验。
3. 全局变量三分：用户变量、系统变量、应用变量；嵌套场景另有 `parent_intermediate`
   （父工作流中间变量，由专门 store 桥接，见 `internal/nodes/parent_intermediate.go`，
   属**显式 opt-in**，默认看不到父级任何数据）。
4. 变量变更不走"写共享 state"，而通过专用节点：`VariableAggregator`（多分支汇聚成一个
   变量）、`VariableAssigner`（对全局/会话变量赋值，Loop 内外各有变体）。

### 2.2 开始/结束节点即类型契约

- `internal/nodes/entry/entry.go`：开始节点 `Config.DefaultValues` + 节点 schema 的
  OutputTypes 定义该工作流对外暴露的**输入参数及类型**；执行时 ConvertInputs 做类型
  转换与必填校验（FailFast/SkipRequireCheck）。
- `internal/nodes/exit/exit.go`：结束节点 id 固定，支持返回变量（ReturnVariables 计划）
  与流式 content；**输出必须按声明类型**。
- 这与"task 类型工作流 = 结构化 input_schema/output_schema"的诉求完全一致。

### 2.3 条件、循环、批处理

- Selector 节点（`internal/nodes/selector/`）：结构化条件树，
  `OneClause{Single Operator | Multi{Clauses, Relation(and/or)}}`，Operator 左值是
  FieldInfo（引用）、右值常量/引用，支持丰富比较符——条件是**数据结构**，不是
  `"path == 'xxx'"` 字符串，因此可校验、可可视化编辑。
- Loop/Batch 是复合节点（composite）：子节点执行时记录
  `composite_node_index` / `composite_node_items` / `parent_node_id`，
  第 N 次迭代在审计里是独立节点执行明细。

### 2.4 子工作流：版本钉选 + 契约映射 + 中断传播

`internal/nodes/subworkflow/sub_workflow.go`：

```go
type Config struct {
    WorkflowID      int64
    WorkflowVersion string                    // 钉选被调用工作流的发布版本
}
// 编译期：ns.SubWorkflowSchema 内嵌被调工作流的完整 schema，
// 可据此做字段级类型检查、流式能力推导（FieldStreamType）
```

- 子工作流以 `Runner.Invoke/Stream` 执行，**独立的输入 map**，只拿到父节点显式组装的数据；
- 流式契约类型化：仅当内外都要求流式、内层结束节点为流式 content 时才透传流；
- **Checkpoint 分层命名**：子流 checkpoint id =
  `父checkpoint_子执行id_节点执行id`，Interrupt（人机中断）事件可穿透子流向上抛
  （`SubWorkflowInterruptInfo`）并支持 resume（`workflow_execution.resume_event_id`）；
- 嵌套层级/环检测在执行上下文（execute ctx）中维护。

### 2.5 静态依赖表 workflow_reference

```go
type WorkflowReference struct {
    ID int64
    WorkflowReferenceKey {
        ReferredID       int64 // 被引用的工作流
        ReferringID      int64 // 发起引用的工作流
        ReferType
        ReferringBizType
    }
    Enabled bool
}
```

发布/校验时即可知道"谁引用了谁"，支撑：删除被引用工作流时的拦截、嵌套合法性校验
（哪类流能调哪类流）、影响面分析。

### 2.6 会话与记忆

- 任务型工作流：一次性执行，不涉及记忆；
- Bot/Chatflow：会话是显式实体（`entity/conversation.go`、`message.go`、
  `chatflow_role.go`），历史消息通过 LLM 节点属性 `IsEnableChatHistory`、
  `IsEnableUserQuery` 控制（`vo/node.go` NodeProperty），并提供**独立的会话操作节点**：
  读取会话历史/列表、清空历史、创建会话、消息增删改——即"记忆能力"以显式节点/开关
  提供，而不是隐式注入；
- 工作流变量（global_user）与会话/应用级变量分离，长期数据走 Database 节点/应用变量。

---

## 3. 审计与回溯（本项目问题 f 的直接参照）

### 3.1 `workflow_execution`（每次工作流执行，含子流）

源码 `internal/repo/dal/model/workflow_execution.gen.go`：

| 字段 | 含义 |
| --- | --- |
| `id` | execute id |
| `workflow_id` / `version` / `commit_id` | 定义与版本快照定位 |
| `mode` | **1 调试运行 / 2 正式运行 / 3 单节点调试** |
| `sync_pattern` | **1 同步 / 2 异步 / 3 流式** |
| `operator_id` | 触发用户 |
| `connector_id` / `connector_uid` | 触发渠道（Bot/API/webhook 等）与渠道用户 |
| `app_id` / `agent_id` | 归属应用/智能体（被 Bot 调用时绑定） |
| `status` | 1 running / 2 success / 3 fail / **4 interrupted** |
| `input` / `output` | 实际输入输出 |
| `duration`、`input_tokens`/`output_tokens`、`error_code`/`fail_reason` | 性能/成本/错误 |
| **`root_execution_id`** | **最顶层执行 id（根行为空）——一次数据流的主-子执行全靠它串联** |
| **`parent_node_id`** | **触发本次执行的父工作流中的子工作流节点 key** |
| `resume_event_id` | 当前正在 resume 的中断事件 |
| `log_id` | 日志/trace 关联 id |

### 3.2 `node_execution`（每个节点的执行明细）

| 字段 | 含义 |
| --- | --- |
| `execute_id` | 归属的 workflow_execution |
| `node_id`(key) / `node_name` / `node_type` | 节点三元组 |
| `status`（waiting/running/success/fail）、`duration`、tokens、error | 执行状态 |
| `input` / `output` / `raw_output` | 实际输入 / 处理后输出 / 原始输出 |
| **`sub_execute_id`** | **若该节点是子工作流节点，指向子流的 execute id（向下钻取）** |
| `parent_node_id` | 作为 Loop/Batch 内层节点时，指向复合节点 |
| `composite_node_index` / `composite_node_items` | 第几次迭代/批处理及该次 item |
| `extra` | 扩展信息 |

### 3.3 一次数据流的完整拓扑

```
root_execution_id = E1（主工作流执行）
  node_execution(n1 subworkflow) ──sub_execute_id──▶ E2（子工作流执行）
        E2.root_execution_id = E1, E2.parent_node_id = n1
          └─ node_execution(...)  // 子流内部各节点
              若再有 subworkflow 节点 → E3，E3.root_execution_id 仍 = E1
```

- 查 `root_execution_id = E1` 即得到**一次业务数据流横跨所有主/子工作流的执行记录集合**；
- 从节点向下用 `sub_execute_id` 钻取，从子流向上用 `parent_node_id` 回溯；
- 前端"试运行"调试页据此展示带嵌套层级的时间线；错误可挂 debug URL（WorkflowError.
  DebugURL 带 workflow/space/execute 三个 id）。

---

## 4. 对本项目最有参考价值的点

1. **引用即数据结构**：`{from_node_key, from_path[]} | const`，保存期可校验存在性/类型，
   画布编辑器天然可做变量选择器——直接回答用户问题 b 的"格式固定 node_key.xxx"。
2. **输入输出即节点契约**：开始/结束节点的 TypeInfo 就是工作流的 input/output schema；
   子流调用只按契约映射字段（回答问题 c/e）。
3. **子工作流钉版本**（WorkflowVersion）+ 静态依赖表（删除拦截/嵌套规则）+
   分层 checkpoint/中断传播，是工程上最完整的一套嵌套方案（回答问题 d）。
4. **审计三件套**：`root_execution_id`（一次数据流串联主-子）、`parent_node_id`
   （回流到父节点）、`node_execution.sub_execute_id`（下钻子流），外加
   mode/sync_pattern/connector/log_id（回答问题 f）。
5. **记忆显式化**：history 开关是节点属性，会话操作是显式节点，任务流无记忆
   （回答问题 g）。
6. draft/online/version/snapshot + 执行记录带 version/commit，可精确回放任意历史版本。

## 参考来源

- coze-studio 源码（main 分支，路径均在 `backend/domain/workflow/`）：
  - 变量引用模型：`entity/vo/node.go`
  - 全局变量处理器：`variable/variable.go`、`internal/nodes/parent_intermediate.go`
  - 节点类型：`entity/node_meta.go`、`internal/nodes/`（entry/exit/selector/loop/batch/subworkflow…）
  - 子工作流：`internal/nodes/subworkflow/sub_workflow.go`
  - 静态依赖：`entity/workflow_reference.go`
  - 审计表：`internal/repo/dal/model/{workflow_execution,node_execution,workflow_reference,workflow_draft,workflow_version,workflow_snapshot}.gen.go`
  - https://github.com/coze-dev/coze-studio
- Coze Open API（workflow run / chat）：https://www.coze.cn/open/docs（开发者文档·工作流 API / 对话 API）
- coze-py SDK 示例（workflow 一次性执行）：https://gitee.com/coze-dev/coze-py/blob/event_handlers/examples/workflow_no_stream.py
