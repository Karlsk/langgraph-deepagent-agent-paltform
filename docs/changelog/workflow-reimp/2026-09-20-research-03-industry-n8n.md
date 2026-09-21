# 业界调研 03：n8n 工作流设计

> 调研日期：2026-09-20
> 调研方式：官方文档（docs.n8n.io）+ GitHub `n8n-io/n8n` master 分支源码
> （`packages/@n8n/db`、`packages/@n8n/engine`、`packages/nodes-base/nodes/ExecuteWorkflow`）。
> n8n 是通用自动化（非 AI 原生）平台，但其**执行数据模型、子工作流契约、表达式变量系统**
> 成熟度最高，2025–2026 正在落新一代 engine（执行快照、step 级落库、OpenTelemetry），
> 对"审计回溯"主题参考价值最大。

---

## 1. 工作流的 CRUD 定义（模型与 API）

### 1.1 Workflow 实体（`packages/@n8n/db/src/entities/workflow-entity.ts`）

关键字段：

| 字段 | 含义 |
| --- | --- |
| `id` / `name` / `active` | 标识、名称、是否激活（只有 active 的工作流才会被触发器自动执行） |
| `nodes` (JSON) | 节点数组：`{id, name, type, typeVersion, position, parameters, ...}` |
| `connections` (JSON) | 连接映射：`{节点名: {main: [[{node, type, index}...]]}}`，按输出端口下标组织 |
| `settings` | 执行顺序、错误工作流、时区、调用策略等 |
| `staticData` | 工作流私有的持久键值（可在运行中读写） |
| `versionId` | 每次保存变化的版本 UUID（乐观锁/变更识别） |
| `activeVersionId` | 2025 年新增：暂存版本（staging versions）机制，激活版本可与编辑版本不同 |
| `isArchived`、folder、tags | 归档/目录/标签管理 |

图 JSON 是 n8n 的 DSL，可整段导入导出；1.14 之后还支持 `.n8npackage` 打包导出，
导出时可控制子工作流依赖的处理（export-a-package 文档）。

版本治理（企业版）：Workflow Reviews（提交评审 → 可视化 diff → 审批 → 发布）、
source control（Git 同步）。社区版没有内建不可变版本历史，主要靠 versionId 与导出。

### 1.2 对外 API

- **Public REST API（`/api/v1`）**：workflows 的 create / get / list / update / delete、
  activate/deactivate、tags、variables CRUD；executions 查询/删除。
- **执行触发**：生产运行靠触发器（Webhook、Schedule、Chat Trigger…）；手动测试走编辑器；
  Public API 的"create execution"受许可限制。
- **子工作流**通过 Execute Sub-workflow Trigger + Execute Sub-workflow 节点调用（见 §2.4）。

---

## 2. 执行引擎

### 2.1 数据模型核心：Items + 逐节点执行

- n8n 的运行时数据是 **items 列表**：每个节点接收上一节点输出的多个 item，
  默认**逐 item（per-item）执行表达式/节点**，也可 "run once"（拿全部 items）。
- 节点间的连接按输出端口（main[0..n]）组织，条件节点用多端口表达分支。
- 执行器 `WorkflowExecute` 逐跳（hop）调度；队列模式（Redis + workers）可水平扩展；
  Wait 节点支持"暂停—后续恢复执行"（webhook/定时恢复，同一个 execution 继续）。

### 2.2 表达式语言：以"当前 item + 命名节点"为作用域

官方 Expression reference 要点（原文引用）：

```text
{{ $json.fieldName }}              # 当前节点当前 item 的输入字段（= $input.item.json.fieldName）
{{ $input.all() }} / .first() / .last() / .item
{{ $itemIndex }}                    # 当前 item 下标
{{ $("NodeName").item.json }}       # 按 item-linking 取另一节点"对应那条"输出
{{ $("NodeName").first()/last()/all() }}
{{ $("NodeName").isExecuted }} / .params
{{ $vars.KEY }}                     # 实例/项目级变量（Variables，有 CRUD API、UI 管理）
{{ $secrets.KEY }}                  # 仅凭据字段可用，不回显
{{ $workflow.id }} / .name / .active
{{ $execution.customData.set(k,v) }}# 给本次执行打自定义标签（可在执行列表过滤/审计）
{{ $exec.id }} / $exec.mode         # test / production / evaluation
```

- 表达式在 **V8 isolate 沙箱**里求值（可配连接池大小），与节点参数系统一体；
- **item linking（pairedItem）**：每个输出 item 记录它由哪个输入 item 产生，
  `$("Node").itemMatching()` 据此找回对应数据——这是 n8n 在"多 item、分支、合并"
  场景下保持变量引用确定性的机制；
- 变量层级清楚：`$json`（当前）→ `$("节点")`（命名节点，节点名即 key，重命名会断引用）
  → `$vars/$secrets`（全局）→ `$workflow/$execution`（系统元数据）。

### 2.3 聊天与记忆

- Chat Trigger 节点把工作流暴露成聊天端点；**每次聊天消息触发一次工作流执行**，
  会话用 chat session id 区分。
- 记忆不是平台隐式注入，而是节点/Agent 自己持有：AI Agent 节点配 memory
  （Window Buffer Memory 等，按 sessionId 存最近 N 轮）；工作流本身仍然无状态。
- 也就是说 n8n 的心智模型与目标设计一致：**工作流默认一次性，聊天记忆是可配置的能力**。

### 2.4 子工作流：显式输入契约 + 独立执行 + 双向链接

官方节点文档（Execute Sub-workflow / Execute Sub-workflow Trigger）：

1. **子流声明输入契约**：子工作流的 Workflow Input Trigger 节点配置 Input data mode：
   - *Define using fields below*（字段表单：名称/类型）；
   - *Define using JSON example*（给 JSON 样例推断 schema）；
   - *Accept all data*（不校验、全量接收）。
2. **父节点按字段映射**：Execute Sub-workflow 节点 Source 选择 Database（列表/Workflow ID）、
   Local File、Parameter（内联 JSON）、URL；选库中子流时**其输入字段会自动拉取供映射**；
   未填的字段以 `null` 传入，可选 "Attempt to convert types"。
3. **调用模式**：节点自身 Mode = Run once with all items / Run once for each item；
   **Wait for Sub-Workflow Completion** 决定同步等待还是异步触发后继续。
4. **输出**：子流最后一个节点的数据回到父节点；可限制 "This workflow can be called by"
   （调用方白名单）；子流有校验错误时父流无法触发它。
5. **执行记录双向链接**：父节点上有 **"View sub-execution"** 跳到子执行；
   子执行详情里有**指回父执行**的链接；子工作流调用不占生产执行配额
   （"only the parent (top-level) execution counts"）。

另有 Convert to sub-workflows（选中节点抽成子流）等编辑期能力。

### 2.5 执行期快照与新 engine（2025–2026）

新 engine 把执行数据拆成两张表（`packages/@n8n/engine/src/database/entities/`）：

```ts
// workflow_execution
id, workflowId, status, mode,
graph,            // 执行时的图（执行视角快照）
workflow,         // 启动时捕获的完整 workflow 文档；"Stored and reported, never read by the engine"
triggerOutputs,
callerContext,    // 调用方提供的不透明关联信息（userId/projectId/hostMode…）
createdAt, updatedAt, finishedAt

// workflow_step_execution
executionId(FK), nodeId, attempt(序号), status,
inputs(jsonb), outputs(jsonb)   // 每节点的入参与出参
```

设计取向：

- **定义快照**与**执行视角图**都随执行落库，历史可精确重放，定义改名/删除不影响审计；
- `callerContext` 是**调用方自填、引擎不解释**的关联结构——父-子执行、用户、项目等
  跨流串联通过它透传，比强 FK 更解耦；
- 老模型 `execution_entity` 新增 `tracingContext: {traceparent, tracestate}`
  （W3C Trace Context）与 OpenTelemetry 原生对接，执行 id ↔ trace id 可互查。

---

## 3. 审计与回溯

### 3.1 经典执行实体（execution_entity）

`mode`（manual/production/webhook/…）、`status`（running/success/error/waiting/…）、
startedAt/stoppedAt、`workflowId`、`data`（完整执行数据：
`resultData.runData` 按节点名记录每次 run 的 data（入参/出参/时间/错误））、
retry 相关、tracingContext。配合索引
（workflowId+id / workflowId+finished / workflowId+waitTill / workflowId+status）。

### 3.2 回溯能力

- **Executions 列表**：单工作流视图 + 全工作流视图，可按状态/时间/customData 过滤；
- **重放/调试**：Debug executions 支持把历史执行数据复制进当前画布做单节点重跑
  （copy data from a previous execution）、从失败节点重试；
- **部分执行**（types of executions：manual/partial/automatic）与 dirty nodes 机制；
- **数据保留**：执行数据可按成功/失败分别配置保留期自动 prune；支持只存元数据
  （redaction：隐藏 I/O，保留 status/timing/node names）；
- **Insights**：原生运行分析（成功率、耗时、失败节点）；
- **OpenTelemetry**：traceparent 贯穿（含子工作流/队列 worker 边界），可接 Jaeger/
  Tempo/Langfuse 等。

---

## 4. 横向对照与对本项目的启发

| 主题 | n8n 做法 | 启发 |
| --- | --- | --- |
| 变量引用 | 表达式 `$json` / `$("NodeName")`，命名节点作用域 + pairedItem 确定性配对 | 引用必须有明确锚点（节点 key）和可校验路径；多结果场景需要"配对"概念 |
| 全局变量 | `$vars`（受管变量）、`$secrets`（只写不回显）、`$workflow/$execution`（系统） | 系统命名空间与密钥要与业务数据分层 |
| chat/task | 工作流本身无状态；聊天靠 Chat Trigger + 可配 memory（按 session 窗口） | 与"chat 可配记忆、task 一次性"目标一致 |
| 子工作流 | 子流 Trigger 声明显式输入契约（字段/JSON 样例/全量），父侧字段映射；独立执行记录双向跳转；调用白名单；可异步 | 父子参数映射应以子流声明的输入字段为准；子执行独立落库但双向可钻取 |
| 审计 | runData 每节点 I/O；新 engine 执行时快照 graph+workflow；step 表；callerContext；W3C traceparent | 执行记录必须带**定义快照**与**不透明关联上下文**，trace 走标准 W3C/Langfuse |
| 版本 | versionId 每次保存；activeVersionId 暂存/激活分离；评审发布（企业版） | 至少要有不可变发布版本与"运行钉版本" |

## 参考来源

- Execute Sub-workflow 节点 — https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.executeworkflow.md
- Execute Sub-workflow Trigger — https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.executeworkflowtrigger.md
- Expression reference — https://docs.n8n.io/build/work-with-data/transform-data/expression-reference.md
- Understand executions — https://docs.n8n.io/build/understand-workflows/understand-executions.md
- Workflow reviews（版本评审/diff） — https://docs.n8n.io/build/manage-workflows/workflow-reviews.md
- Export a package（子工作流依赖） — https://docs.n8n.io/build/manage-workflows/n8n-packages/export-a-package.md
- 源码：`packages/@n8n/db/src/entities/{workflow-entity,execution-entity}.ts`、
  `packages/@n8n/engine/src/database/entities/{workflow-execution,workflow-step-execution}.entity.ts`、
  `packages/@n8n/engine/src/execution/execution.types.ts`、
  `packages/nodes-base/nodes/ExecuteWorkflow/` — https://github.com/n8n-io/n8n
