# Workflow 再设计与 Fix-01 实施索引（2026-10-08）

当前最高契约：**CONTRACT v2.6.3；P6-02获批范围已实施、独立复核并完成[七维验收](evidence/p6-02/verification-report.md)，六项非阻塞Minor保留，P6-03独立[spec](spec-p6-03-snippet-copy-paste.md)/[设计](../../superpowers/specs/2026-10-08-workflow-p6-03-snippet-design.md)/[增补](p6-03-contract-amendment.md)已按书面提交 `ed8c65a1` 获用户批准并同步最高契约；[独立计划](../../superpowers/plans/2026-10-08-workflow-p6-03-snippet-copy-paste.md)已按实际提交 `effdf1b7` 另获批准，Task 0 EXP CLOSED、Task 1/2/3/4/5 已完成，进入 Task 6，产品整体未交付；获批 P6-01B SSE 已实施、独立复核并完成七维技术验证**（产品/测试 `b8dee89`），最终验收与收口结论见[01B 报告](evidence/p6-01b/verification-report.md)。**获批 P6-01A 完整 DSL v2 编辑器已实施并验收**，见[01A 七维报告](evidence/p6-01a/verification-report.md)。**获批 P5 范围已完成正式验收**，见[P5 验收与交接](p5-acceptance.md)。**获批 P3 范围已实现并验收**，最终源码 `963faa4`；
[8 项实施计划](../../superpowers/plans/2026-09-25-workflow-p3-audit-run-tree.md)、独立复核与正式验证已闭环。
当前结果和边界见 [P3 验收与交接](p3-acceptance.md)，问题闭环见 [P3 最终审查](p3-final-review.md)。
七项用户裁决及开工基线见 [P3 开工记录](p3-preflight.md)，EXP 证据见 [P3 回调探索](p3-callback-exploration.md)。以下 Fix-01 的验收结论保持有效。
新 VARCHAN/LOOPCYCLE/SEND 原生门控及 Task 2 独立评审已关闭，有限预算冻结于 CONTRACT §4.9；
十二项任务及最终独立审查已闭环：I1–I5 修正后的唯一一次 scoped 复核为 Spec PASS / Quality APPROVED / Ready to merge，
M1/M2 为非阻塞维护项。实测与交付边界见 [Fix-01 验收与交接](fix-01-acceptance.md)，两份完整原文见 [最终评审归档](fix-01-final-review.md)。
未 push/merge/deploy，未对开发/生产目标执行 reset；P6–P8 完整交付边界保留；P3 以本次获批范围与验收记录为准。

P4 八项裁决及 v2.5.0 书面稿已批准，方案 B 另行获批并修复；**获批 P4 范围已实现、独立复核并完成正式验收**：
[验收与待办](p4-acceptance.md) · [P4 spec](spec-p4-subworkflow-contract.md) · [裁决与进度](p4-progress.md) · [实施计划](../../superpowers/plans/2026-09-26-workflow-p4-subworkflow-contract.md)。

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
| [**CONTRACT v2（编码契约）**](CONTRACT-v2.md) | **最高权威（v2.6.3）**：继承 Fix-01 与 P3/P4/P5/P6-01A/01B；新增获批 P6-02 临时调试和 P6-03 只读 snippet 契约，旧公共签名不变；02计划已获批、EXP CLOSED、TC-01..07已实施/独立复核并完成七维验收；六项非阻塞Minor见02报告。01B 的已验证接口和验收边界仍见其报告 |
| [spec-p1 · DSL v2 骨架](spec-p1-dsl-v2-skeleton.md) | **P1/P2 合并里程碑及获批 Fix-01 范围已验收**；本篇保存 2026-09-22 的 P1 任务卡/过渡清单，现行 DoD 与隔离 PostgreSQL 证据见 §6–7 及 [Fix-01 验收记录](fix-01-acceptance.md)。DSL 骨架、定义三表 DB 真源、版本快照、保存不编译与首次执行懒编译已落地；迁移器已删除，旧 P1 execute 409 已撤销。旧 dev 破坏性迁移计划不等于在真实目标执行。 |
| [spec-p2 · VarPool + Ref + 编排](spec-p2-varpool-ref-validation.md) | **同一里程碑及获批 Fix-01 范围已验收**；VarPool、统一值语法、结构化 Ref、条件树、保存期校验、变量目录、loop 与 fan-out/for-each 编排的当前证据见 §8–9 及 [最终评审归档](fix-01-final-review.md)。旧 P2 自检数字和 `15432` 环境记录仅属历史；P3 已按 [独立验收记录](p3-acceptance.md) 交付；P4 已按 [验收记录](p4-acceptance.md) 交付；P5 已按[验收记录](p5-acceptance.md)交付，P6–P8 另计。 |
| [spec-fix-01 · P1/P2 根依赖修复](spec-fix-01.md) | **实施与最终独立审查已闭环（2026-09-25）**：15 项裁决、DB 真源/hash sync、懒编译、隔离、汇合/loop、版本及历史清理工具；十二任务已评审。最终源码修正 `14a857d`，复核至 `843aa78`：Ready to merge，M1/M2 非阻塞 |
| [spec-p3 · 审计 run 树](spec-p3-audit-run-tree.md) | **获批范围已实现并验收**（`963faa4`）：RunRecorder 三路径 + 离线 Langfuse 关联；复用 P1 审计两表，仅新增节点 meta JSON 的保留数据增量迁移。会话数据按用户隔离；dispatch 精确轮次及上限留 P8，真实平台可见性单列联调 |
| [spec-p4 · subworkflow 契约化](spec-p4-subworkflow-contract.md) | **获批范围正式验收完成（方案 B v2.5.1）**：八项裁决、按钉选版本单向嵌套、映射/输出契约、同事务引用投影、完整依赖链删除保护、节点边界超时及离线显式 pin |
| [spec-p5 · 记忆/端点/发布](spec-p5-chat-memory-endpoints-publish.md) | **获批范围已实施、独立复核并正式验收**：chat memory/query/Answer、task 端点分流、全路径发布门禁、不可变 draft/published 快照、AgentApp 版本 pin。见[验收与交接](p5-acceptance.md)、[设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)、[实施计划](../../superpowers/plans/2026-09-27-workflow-p5-chat-memory-publish.md)与[进度](p5-progress.md) |
| [spec-p6-01a · 完整 DSL v2 编辑器](spec-p6-01a-v2-editor.md) | **获批范围已验收**：无损 v2 画布、六类节点、无写入预检、发布/task 与完成态审计叠层；[七维报告](evidence/p6-01a/verification-report.md)。实时 SSE 仍属 01B |
| [spec-p6-01b · SSE/Answer/实时画布](spec-p6-01b-sse.md) | **已实施、独立复核与七维技术验证**：[验收报告](evidence/p6-01b/verification-report.md)、[执行计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)、[修复复核](evidence/p6-01b/reviews/final-rereview.md)。真实首帧恢复、非流式兼容、同会话检查点隔离已补齐；保留历史集成失败与最终补证、warning/平台验证边界 |
| [spec-p6-02 · 临时单节点调试](spec-p6-02-single-node-debug.md) | **获批范围已实施、独立复核及七维验收（2026-10-08）**；源码7c8620dd，M1/M8关闭、M2–M7六项非阻塞Minor保留；当前完整HTTP契约通过，任意越界索引过滤M7仍失败。详情见[报告](evidence/p6-02/verification-report.md)及[P6进度](p6-progress.md)。 |
| [spec-p6-03 · snippet复制粘贴](spec-p6-03-snippet-copy-paste.md) | **书面稿 `ed8c65a1` 已批准，CONTRACT v2.6.3 已同步；Task 0/1/2/3/4/5 完成、进入 Task 6**：当前草稿、完整loop闭包、显式外部绑定、pin、一次引用改写、只读准备/原子应用。[设计](../../superpowers/specs/2026-10-08-workflow-p6-03-snippet-design.md)/[增补](p6-03-contract-amendment.md)已批准；[独立实施计划](../../superpowers/plans/2026-10-08-workflow-p6-03-snippet-copy-paste.md)已另获批准，EXP CLOSED、TC-01/02/03/04/05 已完成，[Task5收口](evidence/p6-03/controller/task-5-closure.md)保留原始失败、复审与限制；TC06 与整体七维验收未完成 |
| [spec-p6 · 后续增强清单](spec-p6-streaming-debug-snippet.md) | 01A/01B/02分别交付；02的当前范围与六项Minor见[验收报告](evidence/p6-02/verification-report.md)。P6-03书面spec/设计/增补已批准，独立计划已另获批准、EXP CLOSED、Task 1/2/3/4/5 完成、进入 Task 6；loop/并发已前移P2。 |
| [spec-p7 · neo4j 节点](spec-p7-neo4j-node.md) | RDP（已冻结，随 v2.1.0 + §6 回填 v2.1.1）：图数据库 DAG 获取节点（function: plan_supervision/plan_simple）、Neo4jQueryPort（含 current_node 游标形参）、app/utils helper 类、PLAN_JSON 形状与 Cypher 规范（§6 定稿）；关闭缺口 #1 |
| [spec-p8 · state/assign/merge/回边](spec-p8-assign-merge-state.md) | RDP（已冻结，随 v2.1.0）：受限全局 state（reducer add\|last）、assign/merge 节点、dispatch 显式回边 + max_cycles 业务语义保留，Fix-01 recursion_limit 新公式门控 CLOSED、环引用规则（V-22）；关闭缺口 #2/#4/#5 |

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
   **基础列已随 P1 五表 redesign 建齐**（revision `r5a8c2e9d4f1`），
   持久化下沉到引擎端口以覆盖 API/子流/chat 三路径；P3 仅为节点 meta 增列。
5. 获批 Fix-01 对 P1/P2 根依赖的修复与最终独立审查已闭环，其 v2.3.0 规则由当前 **v2.6.2** 继承；
   P5 已单独验收，P6–P8 完整交付边界保留；P3 以本次获批范围与验收记录为准。禁止同图 loop 嵌套，body 显式条件 DAG，子 task loop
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

## Fix-01 工作流时间戳与一次性历史重建

增量迁移 `s6b9d3f0a5c2` 接在 `r5a8c2e9d4f1` 后，仅将 `workflows`、
`workflow_version`、`workflow_runs`、`workflow_node_runs` 的 `created_at`
从 UTC-naive 转为 TIMESTAMPTZ；`workflows.updated_at` 与节点
`started_at/finished_at` 原本已经有时区。迁移不删除任何定义或历史；回退仅恢复
UTC-naive 列类型，不重建表。其他模块时间列不变。

历史重建独立于迁移、启动和日常 sync。操作前先停掉所有工作流写入者和执行器，
备份需要保留的历史，确认目标环境、主机、端口、库名；完成迁移后才执行维护脚本。
下面是运维命令示例，不能直接当作当前开发库的执行授权：

```bash
uv run python scripts/reset_workflow_history.py --env development --dry-run
uv run python scripts/reset_workflow_history.py --env development --apply
```

必须指定 `--env development|staging|production|test`；省略模式时默认 dry-run，
`--dry-run` 和 `--apply` 互斥。脚本先从项目根目录寻找所选环境配置（依次为
`.env.<env>.local`、`.env.<env>`、`.env.local`、`.env`，只采用首个存在的文件），
显式 `POSTGRES_*` 进程变量优先；不读取宿主已构造的全局数据库连接，也不默认补连接凭据。
控制台通过 Rich 输出环境、目标身份（不含凭据）、六表计数、预计基线/镜像数，
以及需要重新发布的 AgentApp ID、工作流 ID 和旧发布指纹。

预检从当前定义三表重建 DSL，发现损坏字段、无法解析的子流或显式旧版本 pin 时阻断。
包括显式 `version: 1`：它也代表旧行为，不能自动重绑成新基线。先人工处理引用定义，
再重跑 dry-run。脚本不会自动修改 AgentApp 发布状态或指纹。

apply 先展示影响范围，再在同一事务里锁定六张工作流表、重新预检，按
`workflow_node_runs → workflow_runs → workflow_version` 清历史，每个当前工作流
重建一份版本 1 的正确正文/hash/快照，快照记录共同 UTC 重建时间及
`reset_workflow_history` 来源。校验当前业务定义不变、运行历史为空、基线完整后只提交一次；
提交前任何异常整体回滚。当前定义三表的业务内容、用户、AgentApp、会话及其他模块均保留。

提交后复用手动 sync 服务重建镜像；孤立 YAML、模板和 examples 不删除。镜像失败返回非零状态，
并明确告知 DB 已提交，应重试手动 `POST /workflows/sync`，不要为修镜像再次 apply。
独立脚本无法清除其他进程缓存：**恢复流量前必须重启所有工作流服务/执行器**，
由它们从 DB 重载定义。再次 apply 会删除上次重建后产生的新历史，不是幂等的日常任务。

本任务验收只针对专用一次性 PostgreSQL `127.0.0.1:15439/workflow_fix01_test`；
测试在连接前核验后端、主机、端口、库名、测试用户，并核验实际数据库名。
所有镜像（含真实脚本 apply 子进程）均位于临时目录，脚本子进程在排除 config 的临时项目副本中运行；
未对真实开发/生产数据库或当前仓库的 `config/user` 执行历史重建。

P3 TC-P3-09 运维入口：[debug 审计手动保留策略](p3-debug-retention.md)（默认 7 天，显式调用，无 scheduler；不表示 P3 整体验收完成）。
