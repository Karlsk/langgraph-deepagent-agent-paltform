# Workflow 再设计调研（2026-09-20）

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
| [**CONTRACT v2（编码契约）**](CONTRACT-v2.md) | **最高权威（v2.1.1 已冻结，2026-09-21 两轮评审 + spec-p7 §6 参考代码回填）**：冻结 spec-p1~p8 全部公开签名、异常族、V 系列语义、EXP 项、机器门禁、v1→v2 破坏性变更表、已决问题与遗留门控项 |
| [spec-p1 · DSL v2 骨架](spec-p1-dsl-v2-skeleton.md) | RDP：schema_version/kind/inputs-outputs、v1→v2 迁移器（切换日批量迁移 + needs_migration）、store 回读修复、版本快照表预埋；**与 spec-p2 同一交付里程碑** |
| [spec-p2 · VarPool + Ref + 编排](spec-p2-varpool-ref-validation.md) | RDP：命名空间变量池（只读视图+写入收集）、统一值语法（递归解析器）、结构化 Ref、条件树、保存期校验、变量目录、loop 与 fan-out/for-each 并发；**与 spec-p1 同一交付里程碑** |
| [spec-p3 · 审计 run 树](spec-p3-audit-run-tree.md) | RDP：workflow_run 扩列 + workflow_node_run + RunRecorder 端口三路径覆盖 + Langfuse |
| [spec-p4 · subworkflow 契约化](spec-p4-subworkflow-contract.md) | RDP：inputs_mapping 校验、禁 inherit_input、版本钉选、workflow_reference 表、禁嵌 chat |
| [spec-p5 · 记忆/端点/发布](spec-p5-chat-memory-endpoints-publish.md) | RDP：features.memory 开关、/tasks 端点分流、Answer 出口、draft/published 状态机 |
| [spec-p6 · 可选增强](spec-p6-streaming-debug-snippet.md) | RDP 候选清单：SSE 流式、单节点调试、snippet 复用（loop/并发已前移 P2） |
| [spec-p7 · neo4j 节点](spec-p7-neo4j-node.md) | RDP（已冻结，随 v2.1.0 + §6 回填 v2.1.1）：图数据库 DAG 获取节点（function: plan_supervision/plan_simple）、Neo4jQueryPort（含 current_node 游标形参）、app/utils helper 类、PLAN_JSON 形状与 Cypher 规范（§6 定稿）；关闭缺口 #1 |
| [spec-p8 · state/assign/merge/回边](spec-p8-assign-merge-state.md) | RDP（已冻结，随 v2.1.0）：受限全局 state（reducer add\|last）、assign/merge 节点、dispatch 显式回边 + max_cycles 对齐 recursion_limit 公式、环引用规则（V-22）；关闭缺口 #2/#4/#5 |

## 核心结论（速览）

1. **七项问题全部成立**，且与 Dify/Coze/n8n 的共同演进方向一致，建议改进。
2. 架构级改动为三项：统一 **VarPool 命名空间**（sys/input/nodes/output/config/secrets）、
   **统一值语法**（引用只有 `{ref: [段...]}` 一种；字符串一律按 `${}` 模板处理；
   无 Const/Template 包装类型）、**kind: chat|task 分型**
   （chat 仅 query 入参+可配记忆；task 类型化 inputs/outputs 一次性执行）。
3. 嵌套：仅 chat→task、task→task；父子只经 schema 契约映射，删除 inherit_input 全量透传；
   子流钉版本 + 静态依赖表。
4. 审计：workflow_run 扩为 run 树（root_run_id/parent_run_id/parent_node_key/session_id/
   trace_id + 定义快照），新增 workflow_node_run（sub_run_id 下钻、iteration 行），
   持久化下沉到引擎端口以覆盖 API/子流/chat 三路径。
5. 本期仅设计不改代码；落地按 P1–P8 分期（P1+P2 为合并交付里程碑，AD-V2-13；
   P7/P8 排其后）；CONTRACT v2 当前版本 **v2.1.1**（P1+P2 编码可开工；v2.1.0
   两轮评审冻结 + spec-p7 §6 参考代码回填的签名扩展）。
6. **三轮评审后的定稿修订**（已回写各 spec）：outputs 契约支持嵌套 `fields` 且
   `type: json` 为黑盒（消灭隐藏字段）；python 节点 main 形参/返回值契约校验；
   **loop 节点与并发编排（fan-out + for-each Send）从 P6 前移进 P2**；llm 的
   system_prompt/user_prompt 升级为可引用的 inputs（无隐式 messages 合并）。
7. **CONTRACT v2 四项裁决决策（2026-09-20 用户两次拍板定稿）**：**P1+P2 合并交付**
   （无影子期，切换日一次性批量迁移，error 流置 `needs_migration` 隔离整改）；
   VarPool = 只读视图 + 写入收集；loop = 父图环 + 游标节点（并行用 Send）；
   保存期校验 = 单一入口 `validate_definition` + 结构化报告。
   2026-09-21 全量文档审计修正后冻结为 v2.0.0（补充裁决见契约 §0）。
8. **第二轮评审四项裁决（2026-09-21，契约升级 v2.1.0）**：state 通道
   （StateVarV2 + set_state，assign 覆写 build_runnable 为 §4.7 唯一例外）；
   dispatch 回边环（显式回边 = 调度器表层 loop，max_cycles 默认 25 对齐
   recursion_limit 公式）；新节点 neo4j/assign/merge（spec-p7/p8）；
   M9 手工循环迁移分级——「python 写 state_schema 累积」形态升 **error 级**
   （v2 下语义静默破损），sdn 样例在 P1+P2 里程碑内顺带改写为 dispatch 回边 +
   state/assign 规范形态。环引用规则定稿为方案 C（环外仅 exit 节点末轮 outputs
   + state 可见；跨轮上下文一律走 state）。
