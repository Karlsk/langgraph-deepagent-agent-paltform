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
- Task 2 完成时引用服务尚未接入保存/删除事务；既有定义的投影重建策略、跨工作流协调及接口诊断由 Task 3 完成。

## Task 3：保存校验、自动钉选与引用事务

- 代码提交：`da66132`；[实施及修复报告](task-3/task-3-report.md)。[独立复核](task-3/task-3-review.md) 发现历史子流输出声明可能掩盖实际钉选版本的类型错误，已在 `4e71349` 修复，并通过 [限定复核](task-3/task-3-fix1-review.md)。
- 初始实现快照：全单元 2786、完整工作流集成 292 通过，新增可执行行覆盖率 242/250（96.80%）。证据：[单元](task-3/task3-verified-unit.log)、[集成](task-3/task3-verified-integration.log)、[覆盖率](task-3/task3-changed-coverage.log)。
- 修复快照：全单元 2788、保存实库 16、引用/迁移实库 8 通过，修复新增可执行行 8/8 覆盖；lint/typecheck/格式检查通过。证据：[单元](task-3/task3-fix1-full-unit.log)、[保存](task-3/task3-fix1-green-pg.log)、[引用/迁移](task-3/task3-fix1-reference-pg.log)、[修复覆盖率](task-3/task3-fix1-changed-coverage.log)。前述 292 和 96.80% 属于修复前快照，不冒充修复后的全量结果。
- 新回归包含真正失败的历史类型链、合法链、事实不变以及 API 拒绝后的五表/镜像零写入。最初测试数据的投影错误与真正产品 RED 已在报告中分开记录。
- [两项工程裁决](task-3/task-3-controller-decisions.md)：启动时逐父定义重建引用投影；P3 旧 chat 审计测试使用明确的历史数据构造。分别保留启动数据库开销和绕过新保存门禁的适用限制。
- 全应用覆盖率运行记录了 372 个 ResourceWarnings；已有两个未修改 SQLite fixture 的基线复现及临时副本释放连接实验，不声称每条警告均已归因。修复后的非覆盖率单元运行无警告摘要，不替代该限制。
- 归档经过凭据扫描；早期连接失败日志的测试密码已机械替换，保留行边界和失败事实，见 [脱敏清单](task-3/redaction-manifest.json)。不归档环境凭据。

## Task 4：固定快照执行与离线显式版本

- 实现提交 `2e847813`；[实施报告](task-4/task-4-report.md) 包含运行、宿主快照闭包、CLI、冷缓存和旧 fixture 的适配。
- [独立复核](task-4/task-4-review.md) 发现默认分支配置仍按 ID 存储，能改变旧版本冷编译和活动运行的实际路线。已在 `6bcccc6` 修复，并通过 [限定复核](task-4/task-4-fix1-review.md)；编译选项现在逐版本保存，与定义原子选定，并参与缓存匹配。
- 修复后的 [完整单元](task-4/task-4-fix1-unit.log)：2810 passed；[定向单元](task-4/task-4-fix1-focused.log)：112 passed；[相关实库](task-4/task-4-fix1-pg.log)：27 passed；[lint](task-4/task-4-fix1-lint.log)、[类型检查](task-4/task-4-fix1-typecheck.log) 通过；[修复新增可执行行](task-4/task-4-fix1-changed-coverage.json) 31/31 覆盖。
- 原实现的 [完整实库](task-4/task-4-integration.log) 297 passed，发生于最终异常路径及复核修复之前；之后补跑相关实库，不把该数字描述为最终修复快照的整套结果。原实现新增行覆盖 116/118（98.31%）。
- [工程裁决](task-4/task-4-controller-decisions.md)：按所选子输出契约构造隔离编译副本，审计保留原始选定快照。成本是额外复制及缓存身份维护，不改写历史。
- 原始 8 项 RED 在核心实现前执行；宿主冷缓存/坏快照探针是在核心编辑后临时还原基线确认，报告保留实际时序，不冒充全程严格先 RED。默认分支修复的两项路线 RED 均在修复前执行。
- 广域覆盖率单元仍报告 373 个 SQLite ResourceWarnings；原实现的定向严格警告测试 69 passed，不意味着所有既有警告已解决。宿主快照查询保留只读连接到业务结束的资源观察移交 Task 6 最终审查、Task 7 性能验证。
- [归档扫描](task-4/redaction-manifest.json) 无凭据匹配。

Task 5 期限控制及后续联合验收仍待完成；本页不是 P4 最终验收。
