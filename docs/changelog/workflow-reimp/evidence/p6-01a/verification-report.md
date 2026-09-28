# P6-01A DSL v2 编辑器七维验收报告

验证日期：2026-09-28。对象：[Spec-P6-01A](../../spec-p6-01a-v2-editor.md) TC-P6-01A-01..04；基准：[CONTRACT-v2](../../CONTRACT-v2.md) §4.1–§4.9、§4.12、§4.15–§4.17，[实施计划](../../../../superpowers/plans/2026-09-28-workflow-p6-01a-v2-editor.md)和 `AGENTS.md`。最终产品代码、回归测试及顺序断言修正截至 `aa57009`；本报告与状态文档由后续收口提交记录。

**结论：P6-01A 获批范围通过。** 整体后端与前端独立审查曾分别提出 React provider/端口定位、路由复用/键盘节点添加问题；限定修复 `86a3a6b`、`f3c9fee`、`7e61387` 均已再审批准。四张任务卡有实现及测试，新增代码覆盖率超过 80%。01B SSE、P6-02 单节点调试、P6-03 snippet 不在本次结论内。

| 维度 | 结果 | 最终证据 |
| --- | --- | --- |
| 1 编译与静态检查 | 通过 | [compileall](final-verification/compileall.log)、[ruff](final-verification/lint.log)、[pyright](final-verification/backend-typecheck.log) 0 错误；[vue-tsc](final-verification/frontend-typecheck.log)、[Vite 构建](final-verification/build.log) 退出 0 |
| 2 单元测试 | 通过 | [后端全量 unit](final-verification/backend-unit.log) **3046 passed / 405 deselected**；[前端全量 Vitest](final-verification/frontend.log) **853 passed / 87 files**；零真实外部网络与 LLM |
| 3 功能 | 通过 | 四卡映射见下表；[隔离 PostgreSQL 全集成](final-verification/backend-integration.log) **343 passed**，[数据库守卫与恢复记录](final-verification/integration-guard.log)；[Task 8 跨路径记录](task-8/README.md)含实际 Vue Flow 组件 DOM 交互路径 |
| 4 接口契约 | 通过 | `POST /workflows/validate` 实际路由、管理员权限、独立限流、无写入及 PUT 再校验；`AgentAppRead.workflow_version: int \| None = None` 只读，Create/Update 无该字段；签名未改冻结执行端口 |
| 5 覆盖率 | 通过 | [后端机器覆盖](final-verification/backend-coverage.json) 整体 87.05%，[本次新增可执行行](final-verification/backend-changed-line-coverage.json) **153/160 = 95.62%**；[前端机器覆盖](final-verification/frontend-coverage-summary.json) 整体 89.4%，[15 个新增模块](final-verification/frontend-new-module-coverage.json) 最低 94.64% |
| 6 向后兼容 | 通过 | P1–P5 全量 unit/integration 回归绿色；`app.main` 和 `app.workflow` 在离线测试环境导入成功；旧编辑器不会把 DSL v2 经 v1 DTO 写回；无新增引擎到 `app.core` 的依赖 |
| 7 性能冒烟 | 通过 | [原始 importtime 记录](final-verification/importtime.log)显示 `app.workflow` 行累计 1,184 µs；最终 unit 最慢测试调用 1.91 s，最慢 setup 2.04 s，均低于 `rdp-verification` 技能默认 5 s 慢测试观察线；没有导入时网络或 DB 连接要求 |

## 逐卡核对

| 任务卡 | 实现与回归 |
| --- | --- |
| TC-P6-01A-01 | 完整 v2 文档作为编辑真源，画布按稳定 `node.key` 与独立边 ID 投影；字段/未知插件/重复同端点条件边/布局无损往返，旧或无效定义禁止 PUT。`v2Model.ts`、`v2Graph.ts`、`v2Refs.ts`，前端模型/图/引用测试及 PostgreSQL `test_p6_definition_preview.py`。 |
| TC-P6-01A-02 | 六种已注册节点表单、FieldDef/变量 catalog、ConditionTree、loop body/串并行、子流版本 pin、task/chat 元数据和未知插件 JSON 后备；组件与跨路径 fixture 覆盖。 |
| TC-P6-01A-03 | `/workflows/validate` 与 PUT 共用结构/安全/provider/引用/依赖校验和自动 pin；成功预览隔离副本，失败脱敏路径；预检不写定义、快照、引用、镜像、审计或 registry；PUT 独立重判。固定已注册输入端口的路径可定位，任意动态键仍以 `*` 遮蔽；真实 401/403、独立限流、provider 失效与竞态测试覆盖。 |
| TC-P6-01A-04 | 保存/发布/no_change/版本、task 试运行、chat App 发布 pin 只读展示和完成态运行实例画布；真实数据库跨路径覆盖 loop 串并行与子流调用审计；路由复用、无效草稿与过期 GET 的组件回归；运行实例使用持久节点审计 ID 与 run ID 组合，不把审计数据写入 DSL。 |

## 失败诊断、环境与边界

最终验收的 PostgreSQL 首轮为 **342 passed、1 failed**：旧集成测试直接选未排序 ORM `row.nodes[0]`，却把重建后节点索引固定为 0；生产重建按行 ID 排序。见[诊断与测试修正](final-verification/ordering-diagnostic.md)。针对性参数化 **50 passed** 后，全套 **343 passed**。测试前确认本次专用容器端点 `127.0.0.1:15449`、实时库 `workflow_fix01_test`/用户 `workflow_test`，把入场 Alembic `w9e5c1a7f3d4` 临时降到测试基线 v8，结束后在 `finally` 中恢复并核验为 w9，原始输出见[守卫与恢复记录](final-verification/integration-guard.log)。首次临时验收脚本因放在 `/private/tmp` 而缺少仓库导入路径，未运行测试；只修脚本路径后执行上述有守卫的测试。默认 uv 缓存及 tokenizer 曾受沙箱/离线限制；最终命令使用任务已验证的本地缓存。上述失败不计入通过结果，也未触碰开发或生产数据库。

后端 `store.py` 整文件单测行覆盖 70.81%，`sandbox_worker.py` 40.00%；它们主要包含本阶段未改的历史/独立进程代码。本次新增的 store 可执行行 11/11 被覆盖，另有真实 PostgreSQL 集成和沙箱行为测试；未把整体低覆盖伪装成整文件达标。当前交付的浏览器证据是实际 Vue 组件与 Vue Flow DOM 点击走查，传输使用 mock，另由 PostgreSQL 测试证明后端执行；**未做真实浏览器几何/像素、真实登录端到端、真实 LLM/Langfuse 平台可见性测试**。Vite 仍提示既有大 chunk，运行门禁均退出 0。

独立代码审查与逐任务 RED/GREEN 记录见 `task-1`..`task-8`、[后端修复](review-fixes-backend/README.md)、[前端修复](review-fixes-frontend/README.md)及[路由草稿补充修复](review-fixes-frontend-round2/README.md)。未 push、merge、deploy。
