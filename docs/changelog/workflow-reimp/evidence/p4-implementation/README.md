# P4 实施过程证据

本目录记录逐任务实施与复核，不能替代 P4 最终验收。实施范围基准为 `3f22711`，契约为 CONTRACT-v2 v2.5.0。

## Task 1：纯规则与严格配置

- 代码提交：`60467b9`、`0072555`、`3050de8`；[实施报告](task-1/task-1-report.md)。[独立复核](task-1/task-1-review.md) 发现一处测试假阳性，修正后通过 [限定复核](task-1/task-1-fix1-review.md)。
- [单元测试](task-1/task1-unit.log)：2746 passed；[工作流集成测试](task-1/task1-integration.log)：269 passed。
- [规则覆盖率](task-1/task1-coverage.log)：93%；[lint](task-1/task1-lint-after-integration-fixtures.log)、[类型检查](task-1/task1-typecheck-after-integration-fixtures.log) 通过。
- [首轮集成失败](task-1/p4-pg-baseline.log) 保留：14 项旧 fixture 未显式提供 inputs_mapping；另 1 项失败与 16 项 setup error 来自临时连接串驱动名称和既有精确守卫不一致。修正测试环境及 fixture 后，完整集成测试通过；未放宽业务约束或测试断言。

集成测试使用本任务专用 PostgreSQL：127.0.0.1:15449 / workflow_fix01_test / workflow_test。资源身份记录在临时工作区，凭据不归档。269 项集成测试同时作为 Task 2 开始前的实库基线，不冒充实施前源码的基线。

## Task 2：引用存储与删除影响面

- 代码提交：`496f70f`；[实施报告](task-2/task-2-report.md)，[独立复核](task-2/task-2-review.md) 通过。缺失快照、正文身份不符、历史节点未钉选的独立分支补测列入 Task 3。
- [单元测试](task-2/task2-unit.log)：2746 passed；[完整工作流集成](task-2/task2-final-workflow-integration.log)：273 passed；[迁移/引用定向测试](task-2/task2-final-focused-integration.log)：4 passed；[lint](task-2/task2-final-lint.log)、[类型检查](task-2/task2-final-typecheck.log) 通过。
- 迁移 `v8d4b0f5c3e2` 仅新增引用表，升级/降级保留原定义、版本和审计。父代理已按同一计划创建专用数据库，实施者接手该资源，不另建容器；这履行了计划的资源准备步骤。
- 引用服务目前尚未接入保存/删除事务；既有定义的投影重建策略、跨工作流协调及接口诊断由 Task 3 完成。
