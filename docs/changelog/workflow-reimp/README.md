# Workflow 再设计与 Fix-01 实施索引（2026-09-24）

当前最高契约：**CONTRACT v2.3.0 Fix-01 修订**，已获用户批准并授权实施。
新 VARCHAN/LOOPCYCLE/SEND 配方与有限递归预算门控 **OPEN**，由 Task 2 实测后冻结；
本文保留的旧 P1/P2 交付事实不构成 Fix-01 验收。

围绕工作流引擎"变量管理 / 引用契约 / chat-task 分型 / 嵌套规则 / 参数隔离 / 审计串联 /
记忆开关"七个问题，对业界产品与本仓库现状的调研及后端重设计建议。

## 阅读顺序

| 文档 | 内容 |
| --- | --- |
| [01 · Dify 调研](2026-09-20-research-01-industry-dify.md) | workflow/chatflow 分型、VariablePool selector、版本快照、run/node_execution 审计、snippet 与 workflow-as-tool |
| [02 · Coze 调研](2026-09-20-research-02-industry-coze.md) | 结构化引用 `{from_node_key, from_path[]}`、开始/结束契约、子流钉版本、root_execution_id 审计树、静态依赖表 |
| [03 · n8n 调研](2026-09-20-research-03-industry-n8n.md) | items/表达式作用域、子流输入契约与双向 sub-execution、执行快照、callerContext、W3C trace |
| [04 · 本仓库现状](2026-09-20-research-04-codebase-current-state.md) | DSL/state/registry/nodes/store/api/chatflow 逐文件现状与问题证据（带文件:行号） |
| [05 · 问题分析与后端重设计](2026-09-20-analysis-05-issues-and-backend-redesign.md) | **核心交付物**：a–g 逐项判定、DSL v2/VarPool/审计模型设计、分期 P1–P6、风险与待决策点 |
| [**CONTRACT v2（编码契约）**](CONTRACT-v2.md) | **最高权威（v2.3.0 Fix-01 修订冻结，预算门控 OPEN）**：冻结 spec-p1~p8 全部公开签名、异常族、V 系列语义、EXP 项、机器门禁、v1→v2 破坏性变更表、已决问题与遗留门控项 |
| [spec-p1 · DSL v2 骨架](spec-p1-dsl-v2-skeleton.md) | RDP（**前半已实施，2026-09-22**）：schema_version/kind/inputs-outputs；交付 = DSL 骨架（`dsl.py`）+ 保存期校验（`validation.py`，仅 `check_structure`，其余为 stub）+ **五表 DB redesign**（定义三表 `workflows`/`workflow_nodes`/`workflow_edges` 为唯一事实源，`body` 列与磁盘 YAML 只是运行期镜像；审计两表 `workflow_runs`/`workflow_node_runs` 已建齐 P3 全列；快照表 `workflow_version`；revision `r5a8c2e9d4f1`）+ 三表 store 回读与版本快照 + registry uncompiled 集 + DSL-only PUT/GET/execute（历史 P1 execute → 409，现已撤销，首次执行懒编译）+ 7 个样例手工重写；**迁移器已删除（2026-09-21 裁决）：存量 v1 定义不迁移，须以新 DSL 重写**；**与 spec-p2 同一交付里程碑** |
| [spec-p2 · VarPool + Ref + 编排](spec-p2-varpool-ref-validation.md) | RDP：命名空间变量池（只读视图+写入收集）、统一值语法（递归解析器）、结构化 Ref、条件树、保存期校验、变量目录、loop 与 fan-out/for-each 并发；**与 spec-p1 同一交付里程碑** |
| [spec-fix-01 · P1/P2 根依赖修复](spec-fix-01.md) | **已批准并授权实施（2026-09-24），验收待完成**：审查证据与 15 项交互裁决；DB 真源/hash sync、懒编译、变量隔离、汇合与 loop 条件图、版本及一次性历史清理；含契约修订、EXP 门控、任务卡和验收标准。Task 1 契约对齐，Task 2 关闭新 EXP 后推进依赖实现 |
| [spec-p3 · 审计 run 树](spec-p3-audit-run-tree.md) | RDP：RunRecorder 端口三路径覆盖 + Langfuse（审计两表 workflow_runs/workflow_node_runs 已随 P1 五表 redesign 建齐全部 P3 列集，P3 只写/读、无 schema 迁移） |
| [spec-p4 · subworkflow 契约化](spec-p4-subworkflow-contract.md) | RDP：inputs_mapping 校验、禁 inherit_input、版本钉选、workflow_reference 表、禁嵌 chat |
| [spec-p5 · 记忆/端点/发布](spec-p5-chat-memory-endpoints-publish.md) | RDP：features.memory 开关、/tasks 端点分流、Answer 出口、draft/published 状态机 |
| [spec-p6 · 可选增强](spec-p6-streaming-debug-snippet.md) | RDP 候选清单：SSE 流式、单节点调试、snippet 复用（loop/并发已前移 P2） |
| [spec-p7 · neo4j 节点](spec-p7-neo4j-node.md) | RDP（已冻结，随 v2.1.0 + §6 回填 v2.1.1）：图数据库 DAG 获取节点（function: plan_supervision/plan_simple）、Neo4jQueryPort（含 current_node 游标形参）、app/utils helper 类、PLAN_JSON 形状与 Cypher 规范（§6 定稿）；关闭缺口 #1 |
| [spec-p8 · state/assign/merge/回边](spec-p8-assign-merge-state.md) | RDP（已冻结，随 v2.1.0）：受限全局 state（reducer add\|last）、assign/merge 节点、dispatch 显式回边 + max_cycles 业务语义保留，Fix-01 recursion_limit 新公式门控 OPEN、环引用规则（V-22）；关闭缺口 #2/#4/#5 |

## 核心结论（速览）

1. **七项问题全部成立**，且与 Dify/Coze/n8n 的共同演进方向一致，建议改进。
2. 架构级改动为三项：统一 **VarPool 命名空间**（sys/input/nodes/output/config/secrets）、
   **统一值语法**（引用只有 `{ref: [段...]}` 一种；字符串一律按 `${}` 模板处理；
   无 Const/Template 包装类型）、**kind: chat|task 分型**
   （chat 仅 query 入参+可配记忆；task 类型化 inputs/outputs 一次性执行）。
3. 嵌套：仅 chat→task、task→task；父子只经 schema 契约映射，删除 inherit_input 全量透传；
   子流钉版本 + 静态依赖表。
4. 审计：`workflow_runs`（run 树：root_run_id/parent_run_id/parent_node_key/session_id/
   trace_id + 定义快照）与 `workflow_node_runs`（sub_run_id 下钻、iteration 行）两表
   **已随 P1 五表 redesign 建齐全部列**（revision `r5a8c2e9d4f1`），
   持久化下沉到引擎端口以覆盖 API/子流/chat 三路径（P3 只写/读）。
5. 当前按获批 Fix-01 修复 P1/P2 根依赖，CONTRACT **v2.3.0** 为最高权威；
   P3–P8 完整交付边界保留。禁止同图 loop 嵌套，body 显式条件 DAG，子 task loop
   保持隔离；DB 真源、单向 sync、正常删除留历史，reset 只限本次独立维护例外。
6. **三轮评审后的定稿修订**（已回写各 spec）：outputs 契约支持嵌套 `fields` 且
   `type: json` 为黑盒（消灭隐藏字段）；python 节点 main 形参/返回值契约校验；
   **loop 节点与并发编排（fan-out + for-each Send）从 P6 前移进 P2**；llm 的
   system_prompt/user_prompt 升级为可引用的 inputs（无隐式 messages 合并）。
7. **CONTRACT v2 四项裁决决策（2026-09-20 用户两次拍板定稿）**：**P1+P2 合并交付**
   （无影子期；原「切换日一次性批量迁移 + error 流置 `needs_migration` 隔离」已被
   2026-09-21 裁决推翻——**迁移器已删除**：无生产数据、无存量包袱，存量 v1 定义
   不迁移，须以新 DSL 重写）；
   VarPool = 只读视图 + 写入收集；loop = 父图环 + 游标节点（并行用 Send）；
   保存期校验 = 单一入口 `validate_definition` + 结构化报告。
   2026-09-21 全量文档审计修正后冻结为 v2.0.0（补充裁决见契约 §0）。
8. **第二轮评审四项裁决（2026-09-21，契约升级 v2.1.0）**：state 通道
   （StateVar + set_state，assign 覆写 build_runnable 为 §4.7 唯一例外）；
   dispatch 回边环（显式回边 = 调度器表层 loop，max_cycles 默认 25 保留；旧 recursion_limit 安全性结论撤销，
   新公式受 Fix-01 EXP 门控）；新节点 neo4j/assign/merge（spec-p7/p8）；
   M9 手工循环迁移分级——迁移分级项随迁移器删除而失效，「python 写 state_schema
   累积」形态在新 DSL 下语义静默破损的结论保留为重写指引；sdn 样例**已在
   P1+P2 里程碑内手工重写**为 dispatch 回边 + state/assign 规范形态（spec-p8 §2.5，
   明文凭据改 `secrets.sdn_password.env: SDN_PASSWORD`）。环引用规则定稿为方案 C
   （环外仅 exit 节点末轮 outputs + state 可见；跨轮上下文一律走 state）。
