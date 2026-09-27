# P5 最终独立验证：文档收口复核

**结论：PASS。** Spec-P5 TC-P5-01..07 和 §6 六条 DoD 在本次核对的工作树中全部为 PASS；无 FAIL、BLOCKED 或 NOT_RUN 的必需项。检查的文档提交是 `de956c6691527c1cee25b6ae1d520c481b0ad9cb`（2026-09-27）；本报告是在该干净提交上新建的验收证据文件，未修改原报告或产品代码。交付控制者归档本文件时应将其一并提交，使提交态导航链接也成立。

## 两个快照的边界

首次独立 [技术验收原件](verification-report.md)检查的是 `61c4fbf69f4054d93c27a614e9d717e0e5399c24`：所有代码/测试维度 PASS，但原 spec、README、进度仍标未实施，故当时 §6 第 6 条与里程碑整体如实 FAIL。此结论是历史快照事实，未覆盖或改写。

当前 `de956c6` 已更新 [Spec-P5](../../spec-p5-chat-memory-endpoints-publish.md) 顶部和 §6 六个勾选项、[README](../../README.md)、[p5-progress](../../p5-progress.md) 与 [p5-acceptance](../../p5-acceptance.md)，均指向同一已完成 P5 范围和验收证据。旧进度文件第 20 行“P5 代码尚未开始”明确位于 `7cc9d63` 的开工基线段落，是历史记录；文件的当前阶段与下一步已改为验收完成。首次报告保留当时 FAIL，交接文档明确说明两快照差别，因此不是当前状态冲突。

`git diff --name-only 94e28f46b8e20899c021701f817620d310feda2c..de956c6691527c1cee25b6ae1d520c481b0ad9cb -- app alembic tests` 为空；`61c4fbf..de956c6` 的变化仅是 P5 文档和首次验收证据，未改 `app/`、`alembic/`、`tests/`、依赖锁或测试配置。故首次报告在同一代码与测试环境得出的 compileall/lint/typecheck、3,014 项 unit、371 项隔离 PostgreSQL workflow+agents integration、§4.15 签名、覆盖率及性能冒烟证据仍适用；它们在此处标为**复用的原快照实测**，不是声称于新提交重新执行。入场数据库 guard 与验后原迁移 revision 的证据也在原报告中。

## 原条目逐项复核

| 原条目编号 | 要求 | 实现/测试或检查位置 | 证据 | 状态 | 问题/下一步 |
| --- | --- | --- | --- | --- | --- |
| TC-P5-01 | task 字段入参/出参、422 前置及 failed 审计 | `outputs_contract.py`、`registry.py`、`api.py` 与 task 测试 | [首次报告映射及日志](verification-report.md)，同一代码；本次源码差异为空 | PASS | 无 |
| TC-P5-02 | 旧 execute 兼容分流和弃用头 | `api.py`、execute split 测试 | 首次报告中的 unit/integration，复用 | PASS | 无 |
| TC-P5-03 | chat 三种 memory、query/history 私有载荷 | chatflow/state/catalog 与 memory 测试 | 首次报告中的 unit/integration，复用 | PASS | 无 |
| TC-P5-04 | 确定 Answer、字段优先、无效及并发/loop 边界 | Answer 收集器及 chat Answer 测试 | 首次报告中的 unit/integration，复用 | PASS | 无 |
| TC-P5-05 | 原子 publish、全路径证明、子流/App pin 与迁移 | store/topology/validation/AgentApp、publish/pin PostgreSQL 测试 | 首次报告中的 371 项及迁移回归，复用 | PASS | 无 |
| TC-P5-06 | task 跨 run 无记忆 | `test_task_no_memory.py` | 首次报告中的隔离 PostgreSQL 全量集成，复用 | PASS | 无 |
| TC-P5-07 | 版本倒序分页及坏快照失败 | store/API 及 versions 测试 | 首次报告中的 unit/integration，复用 | PASS | 无 |
| Spec-P5 §6 第 1 条 | 各卡实现/复核、门禁、conventional commits、≥80% 新增覆盖率 | [实施归档](../p5-implementation/README.md)、首次报告覆盖率表 | 复用：3,014 unit、lint/typecheck；含 AgentApp 模型 594/608=97.70%，迁移全按零计仍 594/618=96.12% | PASS | 无；TC-P5-06 是既有行为防回归，未捏造失败 RED |
| Spec-P5 §6 第 2 条 | task/chat API、失败审计、三种 memory、Answer | TC-P5-01..04 | 首次报告复用 | PASS | 无 |
| Spec-P5 §6 第 3 条 | 全路径 publish、所钉子流 published 状态 | TC-P5-05 | 首次报告复用 | PASS | 无 |
| Spec-P5 §6 第 4 条 | workflow/App 版本稳定、旧 run、版本列表 | TC-P5-05/07 | 首次报告复用 | PASS | 无 |
| Spec-P5 §6 第 5 条 | lint/typecheck/unit/隔离 PostgreSQL 集成，离线假模型 | [命令证据](command-manifest.json)与首次报告 | 复用：exit 0、3,014 unit、371 integration；原失败与 warnings 如实保留 | PASS | 真实平台联调仍按原设计范围单列 |
| Spec-P5 §6 第 6 条 | 独立复核、正式验证及 spec/README/报告状态一致 | [Spec-P5 §6](../../spec-p5-chat-memory-endpoints-publish.md)、[README](../../README.md)、[进度](../../p5-progress.md)、[交接](../../p5-acceptance.md)、本报告 | **本次新核对**：六项全勾、当前状态一致、历史 FAIL 原件保留、P5 证据链接在本报告生成后均可解析 | PASS | 归档时把本文件随文档提交 |

## 七维度与证据限制

编译、单元、功能/必需集成、接口兼容、覆盖率、向后兼容、性能冒烟七维度均为 **PASS（复用 `61c4fbf` 上的有效实测）**。原始探测失败并未消失：多源覆盖率命令收集期 exit 2；首次沙箱连接的集成命令 exit 1；修正覆盖率源及允许专用本地 DB 连接后，规定命令分别 exit 0。覆盖率运行的 362 条主要为 SQLite `ResourceWarning`，普通 unit 运行无警告摘要；Alembic 子进程没有精确的同进程覆盖率，96.12% 是把其新增 10 行全部算未覆盖后的保守下界。性能只验导入和测试耗时，没有数值吞吐/延迟 SLO。P6 SSE、节点级 memory、前端、P8 dispatch 计数和真实远端 LLM/Langfuse 平台联调不属于 P5 这次本地验收范围。

本次只读复核确认从 `94e28f4` 至 `de956c6` 的产品源码/测试无变化；检查上述四份收口文档与原报告的全部本地 Markdown 链接，本文件写入后目标均存在。**当前无未完成的 P5 必需验收项。**
