# P5 验收与交接

更新：2026-09-27。**Spec-P5 TC-P5-01..07 与 §6 六条 DoD 已完成获批范围验收。** 代码最后提交 `94e28f46b8e20899c021701f817620d310feda2c`；实施与独立复核证据已在 `61c4fbf` 归档，文档收口由后续提交记录。冻结的 CONTRACT v2.6.0 保持最高权威。

[首次独立技术验收原件](evidence/p5-acceptance/verification-report.md)在文档收口前快照确认代码与测试均 PASS，但因原 spec 和 README 仍写“未实施”，如实将最后一条 DoD 及当时里程碑判为 FAIL；不追溯改写这个结论。[最终独立验证](evidence/p5-acceptance/verification-final.md)核对文档收口后的新快照与全部六条 DoD。逐任务 RED/GREEN、九次独立复核、全局代码审查及两轮修复复核见[实施证据](evidence/p5-implementation/README.md)。

| 验收项 | 已核实结果 |
| --- | --- |
| 完整单元测试 | 3,014 passed、398 deselected；普通必需运行无 warning summary |
| 隔离 PostgreSQL workflow + agents 集成 | 371 passed；专用容器身份与 DB/用户双重守卫，验后迁移 revision 恢复入场 v8 |
| 编译、lint、typecheck 与公开接口 | 全部通过；CONTRACT §4.15 三个公开函数及 `RunResult` 形状逐字核对 |
| P5 新增可执行行覆盖率 | `app/` 594/608 = 97.70%，含 AgentApp 模型；Alembic 10 行全按未覆盖计入仍为 594/618 = 96.12%，高于 80% |
| TC-P5-01..07 | 全部 PASS；task/chat 分流、显式记忆与 Answer、全路径发布门禁、不可变版本和 App pin、旧 run 重放、版本列表均有实现与回归 |

覆盖率运行单独报告 362 条主要为 SQLite `ResourceWarning` 的警告，来源未归因；不把普通单元测试无警告写成覆盖率运行也无警告。一次多源覆盖率探测因重复导入失败，改用单一 `app` 源后通过；首次集成尝试受沙箱本地 socket 权限限制，确认专用容器与守卫后完整重跑为 371 passed。两次原始失败均保留在技术报告及日志，未伪装成通过。迁移由子进程执行，故 96.12% 是保守下界，不是迁移的精确插桩覆盖率；真实升降级保留数据回归已通过。

P6 SSE、节点级 memory、前端改造和 P8 dispatch 精确轮次不属于本轮。未访问真实外部 LLM；Langfuse 真实平台可见性仍是独立环境联调项，不由本次离线验收证明。当前只保留 `workflow-reimp` 分支；未 push、merge、deploy，也未重置任何开发或生产数据库。
