# P3 验收与交接

结论：**获批 P3 范围已完整实现并验收通过（2026-09-25）**。源码范围 `12744a8..963faa4`，8 项实施任务逐项复核完成；最终代码审查、修复后的独立复核和正式 RDP 验证均已闭环。9 张任务卡与原 spec 的 8 条 DoD 全部 PASS。该结论限于本次批准的 P3 范围，后续阶段和真实平台联调继续单列。

[完整正式验证报告](evidence/p3-acceptance/verification-report.md) 给出每项实现、测试、命令、退出码和证据。首轮 `176a48d` 因公共注册参数不符而 [未通过的报告](evidence/p3-acceptance/verification-176a48d-report.md) 原样保留；接口已按当前最高契约修复，未修改契约以迎合实现。

## 交付范围

P3 接通 API、子工作流、会话三条审计路径；开始持久化 running，结束更新同一记录。运行树包含独立子运行、节点实例、真实 SDK span 与 token 使用；按会话所有者过滤列表、树和详情。串行与并行 loop 保留每次实际实例，清理只面向符合条件的完整 debug 树。数据库仅增加节点 meta JSON 列，保留既有数据。

用户批准的七项选择见 [开工记录](p3-preflight.md)，实现计划见 [八项任务](../../superpowers/plans/2026-09-25-workflow-p3-audit-run-tree.md)，审查结论见 [最终审查](p3-final-review.md)。[历史证据](evidence/p3-acceptance/task-history/README.md) 保留失败与通过记录，不把历史失败改写成通过。

## 实施中的工程裁决与代价

以下为执行器账本中全部七项 `Ruling:`，均保持在已批准契约内：

1. 隔离 PostgreSQL 使用 15449，避开被无关容器占用的 15439；若选择不当，代价是重新配置和复核测试环境，不修改既有数据库。
2. 旧时间戳迁移测试恢复进入测试时的迁移头，不永久写死旧版本；代价是需要保留目标身份与数据保留断言，防止夹具失去隔离。
3. 将 callable 无 `__name__` 时审计容错失效纳入 Task 4；代价是一处小型辅助函数及回归用例的维护，无公共接口扩张。
4. 显式 trace_id 优先；未指定时继承有效上游 trace，否则新建；代价是宿主 trace 边界与离线断言需要随策略一起维护。
5. 用运行内私有标记保留已命中 loop 上限的事实，确保后续 body 失败不丢告警；代价是私有收尾状态与回归用例的维护，不把数据库 ID 带入引擎。
6. 手动清理使用全新 READ COMMITTED PostgreSQL 事务并锁定审计运行表；须先停写并排空生产者，禁止事后补写旧根。代价是清理事务期间审计写入等待，且清理调用方须满足数据库与事务前提。
7. 运行树若引用自身闭包外仍存在的祖先，则保留整个候选树，包括两边都过期的冲突树；代价是有歧义的 debug 数据可能超过 TTL 保留，直到关系被修正。

## 验收边界与后续工作

- dispatch 的精确轮次与 max_cycles 业务计数/告警留 P8。
- 真实 Langfuse 平台可见性须单独联调；自动验收使用真实 SDK、离线 exporter 和假模型。
- 正常引擎会在记录前拒绝无效 Python 语法；直接调用 recorder 传入非法源码时，静态脱敏回退可能保留原文。适配器直接调用方必须遵守有效定义前提；不声称静态扫描能识别任意动态构造的秘密。
- 崩溃或审计结束写入失败可留下 running 记录；本阶段无自动恢复、历史修复任务或清理调度器。
- P4–P8 的完整实现、发布、前端及外部环境部署不属于本次交付。

## 最终检查（源码 `963faa4`）

| 检查 | 结果与证据 |
| --- | --- |
| 全量单元测试 | [2,716 passed，328 deselected](evidence/p3-acceptance/refreshed-unit.log)，严格 markers，退出码 0 |
| 全部工作流集成测试 | [269 passed](evidence/p3-acceptance/refreshed-integration.log)，真实隔离 PostgreSQL，退出码 0 |
| 原 spec API/runs 选择命令 | [283 passed](evidence/p3-acceptance/refreshed-spec-selector.log)，退出码 0 |
| 编译、lint、typecheck | 均通过；[typecheck](evidence/p3-acceptance/refreshed-typecheck.log) 为 0 errors / 0 warnings |
| 冻结接口 | [26/26 检查通过](evidence/p3-acceptance/refreshed-signatures.json)，另核对 BaseNode 和异常族；私有 `_run_nested` 是既有适配器，不冒称与契约示意逐字一致 |
| 新增代码覆盖率 | [653/696 可执行行 = 93.82%](evidence/p3-acceptance/refreshed-changed-coverage.json)，高于 80%；新增分支 182/206，无未测量的变更文件；[HTML](evidence/p3-acceptance/refreshed-coverage-html/index.html) |
| 依赖方向与导入 | [机器门禁](evidence/p3-acceptance/refreshed-machine-gates.json) 和 [离线导入](evidence/p3-acceptance/refreshed-import-smoke.log) 通过；导入禁用 socket，未进入服务 lifespan |
| 数据保留与迁移 | 实际升级/回退保留既有行，最终 [迁移头恢复为 u7c3a9e4b2d1](evidence/p3-acceptance/refreshed-db-after.log) |

最终单元覆盖率运行有 **371 条 SQLite 连接未关闭 ResourceWarning**，完整保留；首轮同为 371，较早 Fix-01 为 356，尚不能确定来源或把差额直接归因于本次变更。作为非阻断维护项记录，不声称输出无警告。此前工作流覆盖率单跑的 Pydantic 导入错误，在 `176a48d` 重跑时 1,763 项通过；最终全量单元又覆盖该集合，不推测历史失败原因。

性能仅做冒烟：最终单元最慢调用 0.66 秒、集成最慢调用 2.63 秒、离线应用导入 3.45 秒；P3 没有定义吞吐或延迟 SLO，不据此宣称生产性能达标。

## 交付与资源收尾

保留当前 `workflow-reimp` 分支及本地提交，不执行 push、merge 或 deploy。最终源码 `963faa4` 与后续文档提交区分记录；后续文档修改仅更新状态与证据，不改变源码。

任务测试库为 `codex-workflow-p3-db`，仅绑定 `127.0.0.1:15449`、数据库 `workflow_fix01_test`。证据保存后已清理该容器并核验不存在，见 [清理记录](evidence/p3-acceptance/resource-cleanup.json)；对应临时记录在完整归档后清理。未操作其他容器、开发或生产数据库。

[debug 保留期与手工维护说明](p3-debug-retention.md) 仍要求停止并排空生产者、核验操作目标与 cutoff；本次测试通过不构成在真实环境执行历史清理的授权。
