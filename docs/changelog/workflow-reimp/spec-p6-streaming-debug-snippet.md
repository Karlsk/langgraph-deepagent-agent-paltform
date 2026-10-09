# Spec-P6 · SSE 流式 / 单节点调试 / snippet 复用候选清单

> 阶段：P6（三项已立项；各项独立 spec、独立验收）
> 前置依赖：P1–P5 已在当前分支完成实施与验收；当前分支未 push/merge/deploy
> 上游文档：[analysis-05 §3 P6 行](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 修订记录：v2 —— **Loop/Batch 与并发编排（for-each 并行、fan-out）经评审前移至
> spec-p2（TC-P2-09/10/12）**，本阶段不再包含；P6 仅剩三项体验增强
> 状态：三项经用户选择已立项（2026-09-28）；本文件仍是原候选清单，不等于各项已实施。
> P6-01 扩展为完整 v2 编辑器与 SSE 两个独立验收单元：
> [01A 完整 v2 编辑器（已验收）](spec-p6-01a-v2-editor.md) → 01B SSE（[独立 spec](spec-p6-01b-sse.md)与[实施计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)已获批执行，实施/独立复核/七维技术验证完成；最终收口结论见[报告](evidence/p6-01b/verification-report.md)）；
> P6-02[独立spec](spec-p6-02-single-node-debug.md)、设计/计划及v2.6.2增补均获批准，获批范围已于2026-10-08完成实施、独立复核和[七维验收](evidence/p6-02/verification-report.md)，六项非阻塞Minor保留。P6-03九项决策、架构A和五部分设计已确认；[独立spec](spec-p6-03-snippet-copy-paste.md)、[设计](../../superpowers/specs/2026-10-08-workflow-p6-03-snippet-design.md)及[契约增补](p6-03-contract-amendment.md)已按ed8c65a1获批，最高契约已同步v2.6.3；[独立实施计划](../../superpowers/plans/2026-10-08-workflow-p6-03-snippet-copy-paste.md)已按实际提交 `effdf1b7` 另获批准，EXP CLOSED、Task 1/2/3/4/5 完成、进入 Task 6，产品整体未交付；裁决见[P6进度](p6-progress.md)。

## 1. 阶段定位

P1–P5 交付后，引擎已具备分型、契约、审计、版本四大支柱；循环与并发编排也已在
P2 落地（loop 节点串行/并行、fan-out 分支并发）。P6 是对齐 Dify/Coze/n8n 完整
调试/流式体验的增强项，**每项独立交付、独立验收**，不阻塞主线。立项时从本文件拆出
独立 spec 并冻结契约后再开发。

用户已将完整 DSL v2 可视化编辑器纳入 P6-01 交付。该范围超出本文件原来的“task 画布
试运行”草案；[01A](spec-p6-01a-v2-editor.md) 的当前可执行 v2 编辑和管理已按
[七维报告](evidence/p6-01a/verification-report.md)验收。01B 已按独立 spec 实施 SSE 与实时节点流，
独立复核和七维技术验证完成；这项能力的证据归 [01B 报告](evidence/p6-01b/verification-report.md)，不由 01A 的完成态叠层验收替代。

## 2. 已前移项（仅记录去向，不在本阶段实现）

| 项 | 去向 |
| --- | --- |
| loop 节点（items / while / exit_when / 三通道退出） | spec-p2 §5、TC-P2-09 |
| 分支并行 fan-out（多出边并发 + 兄弟分支互不可见） | spec-p2 §6.1、TC-P2-10 |
| for-each 并行（Send + max_concurrency，前置 EXP-SEND） | spec-p2 §6.2、TC-P2-12 |

## 3. 候选项与设计要点

### 3.1 TC-P6-01 SSE 流式执行（优先级最高）

本节保留立项时草案，以下 callback 设想不构成现行契约；最终采用的运行级事件桥接、节点身份、真 Answer 与 Valkey 补读语义以[01B spec](spec-p6-01b-sse.md)及其验收报告为准。

- 范围：chat 路径（AgentApp 会话）优先；task 路径提供 run 进度事件流
- 契约草案：

```python
# POST /workflows/{id}/tasks/stream（task）
# 事件类型（SSE data 为 JSON）：
#   {"type": "node_started", "run_id", "node_key", "node_type", "iteration_index"}
#   {"type": "node_finished", "run_id", "node_key", "outputs", "duration_ms"}
#   {"type": "run_finished", "run_id", "outputs", "status"}
# chat 流式复用 AgentApp 现有 SSE 通道，wrapper 图把内部 workflow 的 token
# 事件转发（需要 registry 暴露事件流端口）：

class EventSink(Protocol):       # ports.py 扩展
    def emit(self, event: RunEvent) -> None: ...
```

- 技术要点：chatflow_graph 当前单 chunk 限制（D4）的根因是内层 workflow 在
  独立 callback context；需要把 callback manager 从包装层透传进 registry 执行；
  loop/并行实例的事件需带 `iteration_index`（P3 的 NodeMeta 已预留）
- 验收：聊天界面 token 级流式；task 画布试运行时节点级进度推送（含循环轮次）

### 3.2 TC-P6-02 单节点调试（mode=single_node）

- 范围：`POST /workflows/{id}/nodes/{key}/debug`——只执行单节点，
  入参由调用方直接提供（变量选择器取自 P2 catalog）。原候选目标为
  审计落 workflow_runs（mode=single_node，短 TTL）；用户于 2026-09-30 确认改为
  **临时调试记录仅在本次请求内存中收集**：包括选中节点与实际调用的子流，
  脱敏后随结果返回；不写 workflow_runs/workflow_node_runs 或 Valkey，不保存定义版本，
  请求结束后服务端不保留、不提供调试历史查询。正式运行审计与已有 LLM tracing 要求不变。
- 设计要点：保留原表达式，按实际合法引用填业务样例，用隔离 VarPool 和正式解析器求值；
  loop body 模拟 iteration_index（默认 0），foreach 仅读取 item 时提供模拟 item，while 不提供 item。
- 已确认执行边界：不调试 loop 容器，支持 body 内单个可执行节点；不运行所选节点前驱或后继。
  subworkflow 执行钉选子 task，React 执行内部工具调用与迭代，沿用正式安全与次数限制。
  已创建工作流支持未保存草稿的隔离调试，不自动保存；全新工作流先创建一次。
- 验收目标：前端节点面板“临时调试”；本次内存运行树可区分单节点调试，刷新后无历史。
  完整接口、输入替身与验收细则见[获批独立 spec](spec-p6-02-single-node-debug.md)；
  书面稿及增补已获批不等于独立计划获批/EXP关闭或实现验收，见 [P6-02 决策记录](p6-progress.md)。

### 3.3 TC-P6-03 snippet 复制复用

以下为原候选摘要；2026-10-08已逐项确认九项决策、架构A与五部分设计，并生成[独立书面稿](spec-p6-03-snippet-copy-paste.md)及[增补](p6-03-contract-amendment.md)，实际书面提交ed8c65a1已获批准并同步最高契约；独立计划已另获批准、EXP CLOSED、Task 1/2/3/4 完成、进入 Task 5；实施遵循独立 spec 与计划。

- 范围：选区节点复制为可粘贴片段（Dify snippet 同款），**复制而非引用**
  （不做跨流共享依赖，避免引入新治理面）
- 契约：`POST /workflows/{id}/snippet`（导出选区）+ 前端粘贴导入；
  导入时节点 key 冲突自动重命名并**递归改写值内的全部 `{ref}` 路径与
  模板 `${}` 内嵌路径**（复用 spec-p2 §3.2 的 extract_ref_paths）
- 验收：跨 workflow 复制一段节点（含 loop 容器），引用自动改写正确

## 4. 统一约束（立项时必须遵守）

- 引擎红线不变：`app/workflow` 不 import `app.core`（组合根例外），新能力走
  ports 注入（EventSink 等）
- 所有新事件/节点类型进 CONTRACT v2 冻结清单后才可编码
- 严格 TDD，零真实网络 / 真实 LLM 测试
- 每项 DoD 模板：单测 + integration + lint + typecheck + 覆盖率 ≥ 80% +
  前端契约说明

## 5. 立项时优先级建议（历史）

| 项 | 价值 | 成本 | 建议 |
| --- | --- | --- | --- |
| SSE 流式 | chat 体验刚需（当前单 chunk） | 高（callback 透传改造） | 第一优先 |
| 单节点调试 | 画布调试效率 | 中 | 第二 |
| snippet | 复用效率 | 低 | 随前端画布迭代顺手做 |

## 6. 立项时风险与当前边界

- SSE 与 chatflow checkpointer 的专项 [EXP](p6-01b-exploration.md)已先于编码关闭；真实产品链的断线、检查点与双层终态另由[01B 报告](evidence/p6-01b/verification-report.md)验证，不能用 EXP 替代验收。
- 若 EXP-SEND（spec-p2 TC-P2-11）结论为"Send 与 checkpointer 组合受限"，
  for-each 并行会在 P2 降级为串行 map——该降级不影响本阶段任何候选项

P6-02获批TC-01..07已实施、独立复核并完成七维验收，六项非阻塞Minor及历史证据限制见独立报告；P6-03仍未实施。02书面稿/增补/计划已批准、EXP CLOSED；03 独立书面spec/设计/增补已生成待审阅，尚未冻结、生成实施计划或实施。01B 保留历史广泛集成 exit 1 与最终受影响实库补证的适用性说明、SQLite warning 归因限制；无真实生产 Valkey/模型平台的性能或可见性结论。

2026-10-09 TC-P6-03-05 收口：前端源码 `863529ed`；两席初审发现解析异常丢失请求上下文的 I1，经真实 RED（16FAIL/67PASS）修复和两席限定复审关闭，无新增 Critical/Important。最终 137 专项、1108 前端全量、3950 后端 unit（442 deselected、4 条既有告警）、强制前端类型/构建和后端 lint/typecheck 同源通过，修复产品行6/6、累计321/323（99.38%）；1421个提交文件与复核字节一致。见[Task5收口](evidence/p6-03/controller/task-5-closure.md)。原 Minor 证据缺口和浏览器数值限制保留到最终复核；额外全原始证据空白检查 FAIL 与当前14源码检查 PASS 分开记录。真实PG、后端生成golden、完整产品链/性能和整体七维验收继续待完成，进入Task6。
