# P4 验收与交接

更新：2026-09-26。**原验收发现的依赖冲突已按用户批准的方案 B 修复，并通过独立限定复核；TC-P4-01..06 与 DoD 1–8 全部通过，P4 获批范围正式验收完成。** 不以测试通过替代契约验收，不将 P4 标为后续阶段已完成的前置条件。

## 范围与证据

- 获批范围：[P4 spec](spec-p4-subworkflow-contract.md) TC-P4-01..06；最高契约 [CONTRACT-v2](CONTRACT-v2.md) v2.5.1（原 P4 v2.5.0 书面稿批准记录保留）。
- 原 P4 验证源码：`cf6032d8b78d7b73be7615453b232f4d6e61625b`；方案 B 修复后源码/契约/测试提交：`2dc51bc3345c469b0ec860dd919fccd927badfa0`。两次快照的测试数据在下文分开记录。
- [全范围独立复核](p4-final-review.md)：`3f22711..744e222`；发现的 M1 配置 ID 校验差异已在 `cf6032d` 修复，并通过 [限定复核](evidence/p4-implementation/final-review/final-fix-review.md)。这一复核记录不覆盖随后发现的既有类型导入契约问题。
- [原正式验证报告](evidence/p4-acceptance/verification-report.md) 保留 cf6032d 的 FAILED 结论及 TC、DoD 和七维映射；[方案 B 修复证据](evidence/p4-acceptance/model-fix/README.md) 与 [独立限定复核](evidence/p4-acceptance/model-fix/task-7-model-fix-review.md) 记录新快照。[最终技术验证报告](evidence/p4-acceptance/verification-final.md) 记录新快照 DoD 1–7 通过；失败原件不覆盖。[逐任务证据](evidence/p4-implementation/README.md) 保留修复轮次、有效 RED、执行时序偏差和历史快照结果。

## 原源码 cf6032d 的验证结果（历史失败快照）

| 项目 | 最终源码结果 |
|---|---|
| 完整单元测试 | 2,847 passed，379 deselected；373 条 SQLite ResourceWarnings |
| 完整工作流 PostgreSQL 集成 | 320 passed，无警告摘要；专用隔离数据库 |
| 编译、lint、typecheck | 通过；类型检查 0 errors / 0 warnings |
| 冻结公开签名 | 参数、默认值、类型及默认工厂检查通过 |
| 新增可执行行覆盖 | 630/649，97.07%；新 rules.py 137/142，新迁移 14/14 |
| 依赖方向门禁 | 未通过：ports.py 的 TYPE_CHECKING 内部导入与契约字面规则冲突 |
| 性能与并发 | 深度 3 冷执行中位数 20.585 ms、热执行 8.837 ms；真实宿主、独立 Session、共享 registry 和真实审计器下，两根业务同时进入屏障，审计关联正确 |

迁移覆盖率最初为 8/14，未作为达标结果接受；对子进程补测量后为 14/14，原始数据与路径归一化方法均已归档。性能数字是本机小样本观察，不是生产吞吐或启动 SLA。373 条警告没有逐条归因，不声称整个项目没有资源泄漏。

## 已获批并实施的依赖方向修复

CONTRACT §3、§4.12 明文规定 `ports.py` 不导入本包任何模块；现有 `ports.py` 在 `TYPE_CHECKING` 下导入 `registry.RunResult`，供冻结的 `RunRecorder.finish_run` 签名使用。该代码在 P4 基准之前已存在，运行时不发生此导入，但这不等于获得静态导入例外。

验收者原先将其称为已冻结的标注例外，主代理核对最高契约后否决该解释，要求保留原记录并更正门禁和总评。历史代码或历史验收结论不能自动豁免现行契约。

用户已明确批准方案 B，并澄清设计为由独立的共享数据模型同时供接口和执行器引用。现有 `models.py` 已定义 `ExecutionLog`，因此将 `RunResult` 下沉到该模块，`registry.RunResult` 保留同一类的公开导出；契约仅允许 `ports.py` 依赖纯数据 `models.py`，继续禁止依赖 `registry.py` 等行为模块。修复提交 `2dc51bc` 已通过独立限定复核；最终技术验收与文档/资源收口均已完成。

原失败快照的 DoD 7/8 状态不会追溯修改。新快照 DoD 1–7 已通过独立验证，DoD 8 已由主代理完成文档/资源收口，不重复无关的全范围审查。

## 方案 B 修复快照的已取得结果

`2dc51bc` 上新增两项有效 RED 回归，修复后限定测试 6 项通过；完整单元 **2,850 passed**，专用 PostgreSQL 完整工作流集成 **320 passed**，lint/typecheck 通过。独立限定复核判定源码及契约正文 PASS，无 Critical/Important 问题；其唯一 M1 文档项已在 CONTRACT v2.5.1 顶部及 §13 登记。独立验证者重新计算新增可执行行覆盖率 **650/669（97.16%）**；`models.py` 17/17、`ports.py` 2/2、`registry.py` 108/109。验证者带覆盖率的完整单元复跑仍为 2,850 passed（361 条 SQLite ResourceWarnings），并核对实施者完整实库/静态日志哈希。DoD 7 PASS；[最终验证报告](evidence/p4-acceptance/verification-final.md) 与 [清理记录](evidence/p4-acceptance/cleanup.json) 支持 DoD 8 完成。

## 实施中的六项工程裁决

这些是冻结契约内的工程处理，不包括上述尚未批准的契约变更。

| 顺序 | 处理方式及原因 | 成本与边界 |
|---|---|---|
| 1 | 启动时按现有锁顺序重建当前引用投影，不改历史 pin。 | 增加启动数据库读写成本，坏父定义需隔离处理。 |
| 2 | P3 旧 chat 审计夹具显式构造一致历史数据，保留历史执行回归。 | 绕过新保存门禁，不能证明新版保存支持旧 chat 输入。 |
| 3 | 按所选子版本构造隔离编译副本，审计保留原始快照。 | 增加复制和缓存身份维护成本。 |
| 4 | 现有 loop 审计步骤前后补期限检查，避免超期后先落成功审计。 | 审计模板增加期限控制依赖，游标和预算规则保持冻结。 |
| 5 | 根定义与快照闭包在同一已有读取作用域加载，业务执行前释放连接，修复小连接池漏审计。 | 根锁持有至快照读取结束，不能延伸到业务或破坏调用方事务。 |
| 6 | 合法可选输出先有值、后返回 `{}`，验证完整覆盖。 | 不表示允许保存空 task 输出声明，该门禁继续保留。 |

## 保留边界与资源

子流期限是协作式边界检查，不强杀同步任务；完整工作流 features.timeout、P5 发布规则、P6 流式/取消、P8 回边业务计数不纳入本次。未调用真实 LLM 或 Langfuse 平台进行验收。

当前保留 `workflow-reimp` 分支和工作区；未 push/merge/deploy，未对开发或生产目标 reset。本任务数据库已按完整容器 ID、名称、标签和镜像核对后移除；Docker 随后确认其不存在。五个本任务临时目录在证据持久归档后清理，详见 [清理记录](evidence/p4-acceptance/cleanup.json)。
