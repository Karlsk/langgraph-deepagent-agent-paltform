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
- 广域覆盖率单元仍报告 373 个 SQLite ResourceWarnings；原实现的定向严格警告测试 69 passed，不意味着所有既有警告已解决。宿主连接占用观察在 Task 6 联测中被证实会导致审计缺失，处理见下一条。
- 联合验收补充：单连接池下业务成功但审计缺失，真实 RED 后在 `0ad32cf` 修复。根定义与快照读取统一置于现有所有权作用域，执行前释放连接；调用方写入及事务保留。通过 [限定复核](task-4/task-4-fix2-review.md)，[全单元](task-4/task-4-fix2-unit.log) 2835、[实库](task-4/task-4-fix2-pg.log) 36 通过；[修复覆盖率](task-4/task-4-fix2-changed-coverage.json) 5/5。
- [归档扫描](task-4/redaction-manifest.json) 无凭据匹配。

## Task 5：子流期限与真实失败审计

- 实现 `8828825`，返回边界修复 `154c662`；[完整报告](task-5/task-5-report.md) 记录期限传播、节点及 loop 边界、真实同步等待和审计关联。
- 自查通过 2 项单元及 2 项实库 RED 发现 loop 聚合已过期却先写成功审计，最小扩展到原 loop 审计模板，见 [工程裁决](task-5/task-5-controller-decisions.md)。未改变预算、游标或公开接口。
- [独立复核](task-5/task-5-review.md) 发现返回数据复制发生在期限作用域之外；修复让完整返回数据准备受到同一期限保护，并通过 [限定复核](task-5/task-5-fix1-review.md)。复制阶段超期时父调用失败、不发布输出，已经按时完成的子运行保持真实成功审计。
- 修复后 [全单元](task-5/task-5-fix1-unit.log) 2834 passed，[相关实库](task-5/task-5-fix1-pg.log) 30 passed，[严格警告定向测试](task-5/task-5-fix1-focused.log) 38 passed；[lint](task-5/task-5-fix1-lint.log)、[类型检查](task-5/task-5-fix1-typecheck.log)、[签名及红线](task-5/task-5-fix1-gates.log) 通过。
- 初始实现新增可执行语句 51/51 覆盖；修复的重新缩进差异行 5/5 覆盖，不将这 5 行描述为五种新增行为。见 [修复覆盖与哈希](task-5/task-5-fix1-added-coverage.json) 及 [可复查辅助脚本](task-5/task-5-fix1-evidence.py.txt)。
- 真实图与 PG 证明已启动的同步任务在释放前仍 running，实际返回后才 finish_run；已有执行器满足等待语义，未新增追踪器。超期无后继业务调用、无成功输出；祖先期限取最早值，兄弟及其他根隔离。
- 完整覆盖率运行有 361 条警告，未逐条归因或全局压制；定向严格警告测试与 PG 通过，不扩张为整个项目无资源问题。初始无效矩阵组合、时钟注入修正、选错测试文件名等过程均在报告中区分。
- [归档凭据扫描](task-5/redaction-manifest.json) 无匹配；辅助脚本作为文本归档，不加入生产代码。

## Task 6：跨路径联合测试

- 测试提交 `1cc0c97`、`9343eb4`；[报告](task-6/task-6-report.md) 覆盖冷缓存旧 pin、真实审计快照/关联、四种父子 loop 串并组合、失败传播、审计故障与同父多版本。
- [独立复核](task-6/task-6-review.md) 发现空输出场景缺失、故障注入缺少触发断言、默认工厂核对不完整；修复后通过 [限定复核](task-6/task-6-fix1-review.md)。合法可选输出先有值再返回 `{}`，父子审计均完整覆盖旧值；不放宽 task 的输出声明规则。
- 修复后 [单元](task-6/task6-fix1-full-unit.log) 2838、[联合实库](task-6/task6-fix1-focused-pg.log) 9、[签名](task-6/task6-fix1-signature.log) 3 通过，lint/typecheck 通过；[签名清单](task-6/task6-signatures.json) 可核查。
- [完整工作流集成](task-6/task6-full-workflow-pg.log) 316 passed 属于首次 Task 6 测试快照；修复后完整重跑受影响的实库文件，最终整套复跑由 Task 7 执行。此前单连接池真实 RED 及修复证据见 Task 4 fix2。
- [工程裁决](task-6/task-6-controller-decisions.md) 记录连接释放边界和空结果测试口径；[凭据扫描](task-6/redaction-manifest.json) 无匹配。

## 完整代码审查及最终修复

[完整审查](../../p4-final-review.md) 覆盖 `3f22711..744e222`，发现一项直接配置与保存校验不一致的合法 ID 问题。`cf6032d` 修复后通过 [限定复核](final-review/final-fix-review.md)；[修复报告](final-review/final-fix-report.md) 和 [扫描清单](final-review/redaction-manifest.json) 已归档。当前无未闭环审查问题。

Task 7 初次验收发现既有类型导入与最高契约冲突，失败快照保留在 [原报告](../p4-acceptance/verification-report.md)。用户批准方案 B 后，修复及独立限定复核完成；[最终验收](../../p4-acceptance.md) 与 [最终报告](../p4-acceptance/verification-final.md) 记录 DoD 1–8 通过。本页保留逐任务过程证据。
