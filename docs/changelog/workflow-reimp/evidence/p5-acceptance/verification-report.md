# P5 独立正式技术验收报告（文档收口前快照）

**验收对象**：Spec-P5 TC-P5-01..07 与 §6 全部 DoD；上位依据 CONTRACT-v2 v2.6.0、获批设计和计划、AGENTS.md、rdp-verification 与 rdp-imp 验收交接规则。
**验收日期**：2026-09-27（Asia/Shanghai）。
**检查快照**：`61c4fbf69f4054d93c27a614e9d717e0e5399c24`；P5 最后生产代码提交 `94e28f46b8e20899c021701f817620d310feda2c`。验收开始时工作区干净；两提交之间 `app/`、`alembic/`、`tests/` 无差异（[记录](post-production-code-diff.log)）。本次仅新增本目录的报告与证据，未修改产品代码、测试、spec、导航或提交。

## 结论

**代码与测试验收：PASS。P5 里程碑整体：FAIL（仅文档状态收口未完成）。** 现有 [Spec-P5](../../spec-p5-chat-memory-endpoints-publish.md) 顶部仍称“尚未实施”、§6 六项均未勾选；[README](../../README.md) 仍称“未实施”，[p5-progress](../../p5-progress.md) 称正式验证未完成。已执行的检查证实 §6 最后一条“原 spec、README 与报告状态一致”在此快照不成立。按验收规则不能以“有条件通过”代替完整 PASS。交付控制者完成这些文档的真实状态收口后，须对新提交另行复核并另存最终结论；本报告保留原快照事实。

编译、lint、typecheck、全量单元、隔离 PostgreSQL 工作流与 agents 集成、冻结接口、覆盖率、依赖方向和性能冒烟均通过。没有发现当前有效代码检查的阻断缺陷。无外部真实 LLM 调用；测试使用假节点/假模型及本地隔离 DB。远端 Langfuse 平台联调不在 P5 本地验收范围，按设计单列，不冒充已验证。

## 环境、隔离与命令证据

所有 Python 检查均以 `APP_ENV=test`、`LANGFUSE_TRACING_ENABLED=false`、`UV_NO_SYNC=1`、`UV_OFFLINE=1`、`UV_CACHE_DIR=/private/tmp/p5-uv-cache` 及已有离线 `TIKTOKEN_CACHE_DIR` 运行。测试依赖来自当前锁定的本地环境；未同步或下载依赖。逐命令退出码、证据文件时间戳、Python 版本和 `uv.lock` 摘要见 [命令清单](command-manifest.json)。集成目标是专用容器 `codex-workflow-p5-db`，Docker 标签 `codex.task=workflow-p5`，仅映射 `127.0.0.1:15449`；容器 ID 前缀 `5ef9071abf14`。夹具 [conftest.py](../../../../../tests/integration/workflow/conftest.py) 在删除测试行之前同时核对 URL 后端/主机/端口/库名/用户及实时 `current_database(), current_user`，分别为 `workflow_fix01_test`、`workflow_test`。验后只读查询确认数据库与用户不变、Alembic revision 恢复到入场 `v8d4b0f5c3e2`。未访问其他 DB，也未移除容器；凭据未归档。

| 检查 | 当前快照结果 | 证据 |
| --- | --- | --- |
| `compileall -q`（P5 代码、迁移及 tests） | exit 0 | [compileall.log](compileall.log) |
| `make lint` | exit 0，All checks passed | [lint.log](lint.log) |
| `make typecheck` | exit 0，0 errors / 0 warnings | [typecheck.log](typecheck.log) |
| `uv run pytest -m unit -q` | exit 0；**3,014 passed，398 deselected，61.36s** | [unit-required.log](unit-required.log) |
| 全量 unit + `--cov=app --durations=10` | exit 0；**3,014 passed，398 deselected，362 warnings，84.78s** | [unit-coverage-final.log](unit-coverage-final.log)、[unit-coverage.json](unit-coverage.json) |
| `uv run pytest -m integration tests/integration/workflow tests/integration/agents -q` | exit 0；**371 passed，95.14s** | [integration.log](integration.log) |
| PostgreSQL 迁移保留数据定向回归 + 覆盖率探测 | exit 0；1 passed，6.19s；该例已包含在上方 371 项中 | [migration-coverage.log](migration-coverage.log) |
| 冻结签名 / `RunResult` 同一类重导出 | exit 0；逐字匹配 §4.15，`RunResult` 字段未扩大 | [signatures.log](signatures.log) |
| 目标包及 `app.main` 导入耗时冒烟 | exit 0；无导入异常、外部连接失败或异常慢单测 | [importtime.log](importtime.log)、[unit-coverage-final.log](unit-coverage-final.log) |

**真实失败历史**：首次将多个 `--cov` 源分别指向包和模型的探测命令在收集期 exit 2（76 errors），重复导入触发 SQLAlchemy `user` 表重复注册；原始 [unit-coverage.log](unit-coverage.log) 保留。改为单一 `--cov=app` 后通过，且随后独立运行 spec 原样的全量 unit 命令通过。首次 sandbox 内 PostgreSQL 连接被 OS 拒绝，测试 exit 1（2 failed、81 passed、288 errors），[脱敏摘要](integration-sandbox-failure.log) 保留真实状态；确认容器及夹具守卫后，以允许的本地连接权限重跑同一完整集成集为 371 passed。上述两次环境/探测失败没有被写成通过，也未作为产品代码失败；后续有效检查覆盖了原目标。

覆盖率运行的 362 条警告主要是已有 SQLite 连接 `ResourceWarning`，普通必需 unit 命令无警告摘要。归属原因未在本次只验收范围内定位，不能称覆盖率运行“零警告”；它不影响全部断言和 ≥80% 门槛的结果。最慢单测执行体 0.84s，无单项 >5s；spec 没有独立数值性能 SLO，故只作导入与测试耗时冒烟，不据此声明吞吐/延迟基准达标。

## 新增可执行行覆盖率

使用 `git diff 78af9f6331adfd67385109442e95dbc0d4a56f82..94e28f46b8e20899c021701f817620d310feda2c --unified=0` 提取 P5 新增行，与 coverage.py 识别的可执行语句及本次全量 unit 执行行取交集；逐文件分子、分母和缺行在 [changed-coverage.json](changed-coverage.json)。这是新增可执行行覆盖率，区别于全 `app` 语句覆盖率 87%。

* `app/` 的 P5 新增行：**594/608 = 97.70%**，明确包含 `app/models/agent_assets.py` 的 **1/1**，修正了 Task 9 旧 98.69% 数值漏算模型的问题。
* Alembic revision 的新增可执行语句是 **10 行**。迁移由测试经独立 Alembic 子进程执行，未被 unit 进程的 coverage JSON 观测；不能冒称 10/10 已测量。把这 10 行全按未覆盖纳入分母的最保守合并值仍是 **594/618 = 96.12%**，超过 80%。实际升级/降级及 workflow/deepagents 旧行保留由 PostgreSQL 迁移定向回归通过验证。该合并值是下界，不是跨进程插桩得出的迁移精确覆盖率。

## 七维度判定

| 维度 | 状态 | 判定依据及界限 |
| --- | --- | --- |
| 1 编译/静态检查 | PASS | compileall、lint、pyright 全为 exit 0；检查范围含迁移与测试。 |
| 2 单元测试 | PASS | 原样全量 unit 3,014 passed、零失败/错误；P5 各卡测试存在。 |
| 3 功能与所需集成 | PASS | TC-P5-01..07 对应实现/测试与 371 项隔离 workflow+agents PostgreSQL 集成均通过；无外部真实 LLM。 |
| 4 接口及异常兼容 | PASS | §4.15 三个公开函数签名、FieldError 默认码、`build_initial_state` 关键字参数、`RunResult` 同类重导出核对；API 错误及发布码由专用测试通过。 |
| 5 覆盖率 | PASS | 含 AgentApp 模型 97.70%；把未观测迁移 10 行保守计零仍 96.12%，高于 80%。 |
| 6 向后兼容 | PASS | P1–P4 全量 unit 与集成回归通过；旧 `/execute` 弃用头/形状、旧 run 固定快照、旧 App 增量迁移有专门测试；P5 引擎改动文件无 `app.core.*` / `app.services.*` 导入，现有组合根 `api.py` 例外不扩散。 |
| 7 性能冒烟 | PASS | 导入成功、最慢单测执行体 0.84s；同步 DB 发布路径在 worker 的 PostgreSQL 响应性回归包含于 371 项。无冻结吞吐或延迟数字，数值基准 N/A。 |

## 原条目逐项映射

| 原条目编号 | 要求 | 实现/测试或检查位置 | 证据 | 状态 | 问题/下一步 |
| --- | --- | --- | --- | --- | --- |
| TC-P5-01 | task 直接输入、字段类型/默认/多余键、输出违约 failed 审计、输入 422 不建 run | `outputs_contract.py`、`graph_builder.py`、`registry.py`、`api.py`；`test_outputs_contract.py`、`test_api_tasks.py`、`test_registry_recorder.py` | 当前 3,014 unit、371 integration；归档 Task 1/2 报告与独立复核 | PASS | 无 |
| TC-P5-02 | 旧 execute 共用 task 服务、持续弃用头、chat 409、无旧 input 解包 | `api.py`、`app/main.py`；`test_api_execute_split.py`、`test_save_workflow.py` | 当前全量测试；归档 Task 2 RED/GREEN/复核 | PASS | 无 |
| TC-P5-03 | chat memory off/window/full、历史只读与 query 分离、封闭私有载荷及 chat 专有引用 | `chatflow_graph.py`、`graph_builder.py`、`catalog.py`、`validation.py`；`test_chatflow_memory.py`、`test_chat_state.py`、`test_chat_catalog.py` | 当前全量测试；归档 Task 3/8 及复核 | PASS | 无 |
| TC-P5-04 | 字段 Answer 优先、实际完成序收集器、非法/空白失败、无跨 run 泄漏 | `outputs_contract.py`、`graph_builder.py`、`registry.py`、`validation.py`；`test_chat_answer.py`、`test_chatflow_answer.py` | 当前全量测试；归档 Task 4/8 RED/GREEN/复核 | PASS | 无 |
| TC-P5-05 | publish 全路径门禁、原子版本、坏快照 fail-fast、子流 pin、AgentApp pin/并发/迁移 | `topology.py`、`validation.py`、`store.py`、`workflow_bridge.py`、`agent_apps_service.py`、模型及 `w9e5c1a7f3d4`；publish/pin/version integration | 当前 371 integration、迁移定向 1 passed；归档 Task 5–7 及两轮整体验码复核 | PASS | 无 |
| TC-P5-06 | task 连续执行无上次 VarPool 输出；确定性输入产出一致 | `tests/integration/workflow/test_task_no_memory.py` | 当前 371 integration；归档 Task 9 报告/复核 | PASS | 无 |
| TC-P5-07 | 版本倒序稳定分页、五字段、历史状态、坏快照失败 | `store.py`、`api.py`；`test_api_versions.py` | 当前 unit、integration；归档 Task 6 报告/复核 | PASS | 无 |
| Spec-P5 §6 第 1 条 | 七卡 RED/GREEN/独立复核、逐卡全量 unit/lint/typecheck 与 conventional commits、新增覆盖率 ≥80% | [实施档案](../p5-implementation/README.md) Task 1–9 报告/复核、[执行账本](../p5-implementation/progress.md)、Git 提交历史；本次覆盖率计算 | 17 个 P5 conventional commits；各卡历史门禁及当前三项门禁；97.70%（含模型） | PASS | Task 9 为集成回归而非新生产行为，无人为编造 RED；见归档说明 |
| Spec-P5 §6 第 2 条 | task/chat 分流、字段失败审计、三种 memory、确定 Answer | TC-P5-01..04 对应实现/测试 | 当前 unit + integration | PASS | 无 |
| Spec-P5 §6 第 3 条 | 全路径 publish 及所钉子流状态门禁、无法证明则拒绝 | `topology.py`、`validation.py`；`test_publish_gate.py`、`test_api_publish.py`、版本 pin 集成 | 当前 unit + integration | PASS | 无 |
| Spec-P5 §6 第 4 条 | 工作流/App 版本固定、旧 run 历史/重放、版本列表 | `store.py`、bridge/App 服务；`test_version_pinning.py`、`test_p5_agent_app_pin.py`、`test_api_versions.py` | 当前 unit + integration | PASS | 无 |
| Spec-P5 §6 第 5 条 | lint/typecheck/全 unit/隔离 PostgreSQL 集成、零真实网络/LLM；环境联调单列 | 静态检查、全量两类测试；offline/fake fixtures | 上述命令日志；隔离容器与夹具守卫 | PASS | 仅本地 PostgreSQL socket；远端平台联调不在 P5 本地门禁 |
| Spec-P5 §6 第 6 条 | 独立任务/整体代码复核、正式验证、原 spec/README/报告状态一致 | [独立复核档案](../p5-implementation/README.md)、本报告、Spec-P5/README/p5-progress | 最后限定复核无 Critical/Important；本报告已生成，但导航和 DoD 尚称未实施 | **FAIL** | 控制者按本报告更新原 spec、README、p5-progress 与验收导航；新提交复核后另出最终报告 |

## 保留问题与验收边界

没有当前代码阻断问题。唯一里程碑阻断项是 Spec-P5 §6 第 6 条文档状态不一致，不能由本验证者在此工作范围修改。覆盖率插桩的 SQLite `ResourceWarning` 和旧多源探测失败属于保留的非阻断证据；如未来要治理连接释放，应另立任务定位，不能在本次报告中推断责任代码。

原设计排除的 P6 SSE、节点级 memory、前端、P8 dispatch 精确计数及远端真实 LLM/Langfuse 联调均不作为本次 P5 必需条目。该 N/A 边界不替代 §6 明列的 PostgreSQL 集成门禁；本次已实际执行。
