# Workflow 配置与编排改造 specs

> 2026-10-16：`evidence/` 为本地验收产物，保留在磁盘但不纳入 Git。下文指向该目录的链接仅供本地查阅，新克隆不包含这些文件；阶段结论与重要决策仍以本目录已提交文档为准。

> 2026-10-16 联合复验补修已完成：纠正S03-18/19报告映射、清理不可达旧编辑链并补充有效覆盖；当前验收见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。

> 2026-10-14 文档收口。**产品尚未上线，采用一套当前契约，无历史版本兼容要求。**
> Spec 01–04 已实施、验收并完成文档收口；Spec04同日复验的两处冲突缺陷已[修复验收](evidence/spec-04/conflict-fix/verification-report.md)（2026-10-16）。
> 产品调查基线：Python `workflow-reimp` / `f0ec797b`；Go 对照 `go-hify` / `59d701c`。

## 1. 产品前提与范围

保留 Python 的 LangGraph 调度、变量池、发布快照、版本钉选、运行审计、SSE、聊天历史和临时调试，降低节点配置与流程编排成本。Go 作为表单与交互参照。

后续改造直接更新当前 DSL 和执行契约，不建设旧版本兼容层、双解释器、旧版设计器、转换预览或历史数据迁移方案。开发样例和测试夹具随当前契约调整；此前文档收口本身不授权数据库清理；Spec02另获用户确认实施，代码及当前夹具按其批准计划交付。未删除用户快照或草稿。

快照正文/hash不可变、所钉版本准确、用户草稿保真与权限/安全门禁仍是产品正确性要求，不属于旧版本兼容。

## 2. 文档导航与状态

| 文档 | 用途 | 状态 | 前置依赖 |
|---|---|---|---|
| [00-overall-design.md](00-overall-design.md) | 共享规则、决策、范围与实施顺序 | 设计已收口 | 无 |
| [spec-01-node-descriptors-consistency.md](spec-01-node-descriptors-consistency.md) | 配置一致性、节点描述、静态准入与参数装配 | 已实施、已验收、文档已收口 | 总设计 |
| [spec-02-output-contract.md](spec-02-output-contract.md) | 正式输出映射、统一输出检查、LLM结构化结果 | 已实施、已验收、文档已收口 | Spec 01 |
| [spec-03-node-forms-references.md](spec-03-node-forms-references.md) | 专用表单、所钉子流契约、上下文变量选择 | 已实施、已验收、文档已收口 | Spec 01–02 |
| [spec-04-editor-orchestration.md](spec-04-editor-orchestration.md) | 原子变更、分支、Loop容器、撤销重做 | 已实施、已验收、文档已收口 | Spec 01–03 |
| [spec-01-contract-proposal.md](spec-01-contract-proposal.md) | 2026-10-13 已批准契约修订记录 | 已归档；不是第二份实施spec | 当前接口以权威契约为准 |

实施顺序：`01 → 02 → 03 → 04`。02分正式输出与结构化LLM两组；04分状态收敛与编排体验两组。03可先做不依赖新输出契约的控件，但阶段验收仍需前置接口实现。

## 3. 契约与授权

当前已实现接口以 [CONTRACT-v2.md](../workflow-reimp/CONTRACT-v2.md) 为单一权威，Spec 01 的DTO/注册/API集中于§4.19，归档提案不再承担接口定义的唯一来源。

用户先授权收口01–04文档及明确上线前产品前提，后另行确认Spec02实施计划与CONTRACT-v2§4.20；该阶段现已实施验收。Spec03另获用户确认十任务计划与§4.21，现已实施验收；Spec04另获用户确认九任务计划与§4.22，现已实施验收。设计收口不代表实现完成，不自动授权部署、数据库清理或发布。

现行DSL的 `schema_version="2"` 作为当前格式标识继续使用，02直接更新其task输出语义，不新增 `"3"` 或两套执行规则。工作流 `version` 仍标识不可变正文，和DSL格式标识分开。chat与task按kind区分业务能力。

## 4. 当前实施事实

- Spec 01 的N01–N09已完成：配置分区保真、明确模型绑定、参数零值与重试、统一删除、草稿错误所有权、纯描述、共同准入与服务端描述消费。
- Spec01收口时全量复验（历史时点）：后端4198、前端1418/127；compileall、lint/typecheck、前端type-check/build通过；workflow覆盖94.47%。造成类型错误的10份未跟踪副本已清理，当前工作区前端检查通过。
- 真实浏览器与PostgreSQL48项使用此前实际通过的证据，本次复验没有重新执行；相关源码指纹一致。详见[当前收口报告](evidence/spec-01/prelaunch-closeout/verification-report.md)。
- Spec02 O01–O12与S02-01..16已完成：正式output、共同写/必填路径证明、结构化LLM及UI、统一准入、精确pin/debug/snippet/audit闭环。最终unit4381、PG400、前端1386，workflow覆盖94.37%（合并host LLM94.13%），前端核心99.81%，静态与构建门禁通过。见[Spec02最终报告](evidence/spec-02/final/verification-report.md)，包括复核修复、浏览器证据及已纠正的记忆请求隔离事件。
- Spec03 F01–F09和S03-01–24已完成：类型/资源表单、字段草稿、consumer候选、精确子流契约及缓存/保存竞态。最终unit4452、完整workflow集成402、前端1486、后端覆盖94.26%与前端核心98.73%；[最终报告](evidence/spec-03/final/verification-report.md)含一次独立复核、一轮修复、真实PG与本机资源CSP浏览器八场景。Spec03验收时Spec04任务框未完成；其当前状态见下方Spec04交付记录。

此前[原验收](evidence/spec-01/final/verification-report.md)、[参数补修](evidence/spec-01/history-compat-fix/verification-report.md)及[执行账本](evidence/spec-01/progress.md)保留各自时点的实验事实，兼容目标和副本错误说明不再作为当前要求或当前状态。

## 5. 验证与交付

每阶段执行行为RED→GREEN、后端unit/lint/typecheck/coverage、前端type-check/test/build及设计token门禁。涉及版本/事务使用一次性PostgreSQL；涉及编辑交互使用真实浏览器，使用fake模型和测试资源。当前功能回归、安全和类型检查继续有效。

文档收口检查所有相对链接、任务编号、前后依赖、阶段状态与契约来源。原始验收日志保留真实结果，不改写旧报告为本次通过。

2026-10-14 Spec02已按获批[计划](../../superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md)与CONTRACT§4.20完成实施、复核及验收；[账本](evidence/spec-02/progress.md)和[最终报告](evidence/spec-02/final/verification-report.md)是当前状态与证据来源。

2026-10-15 Spec03已按获批[十任务计划与§4.21](../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-03.md)完成实施、独立复核与七维验收；[账本](evidence/spec-03/progress.md)和[最终报告](evidence/spec-03/final/verification-report.md)为该阶段进度与证据来源；当时Spec04仍待实施。

2026-10-15 Spec04已形成[九任务实施计划及拟新增§4.22](../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-04.md)，待用户审阅批准；[唯一账本](evidence/spec-04/progress.md)记录当前准备状态。用户已明确不提供默认出口，沿用手动配置正式output/chat Answer及当前保存校验；产品编码尚未开始。

2026-10-16 Spec04已按获批[九任务计划与§4.22](../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-04.md)完成E01–E10、S04-01–24、一次独立整段复核及集中修复、七维/真实PG/十类浏览器验收。最终unit4460、PG402、前端1576/164通过，后端覆盖94.225%、受影响前端覆盖99.16%行。见[最终报告](evidence/spec-04/final/verification-report.md)、[独立复核](evidence/spec-04/final/review.md)及[唯一账本](evidence/spec-04/progress.md)。全部01–04已实施验收；无默认出口、无历史格式兼容层，未推送/合并/部署。

2026-10-16 Spec04补充复验发现的S04-03两处Major已获用户授权修复：新增13回归RED→GREEN，相关80、最新前端1589/165、unit4460及静态/类型/构建通过；限定独立复核无遗留，E02/E03/E10补充关闭。当前补充结论见[修复报告](evidence/spec-04/conflict-fix/verification-report.md)；PG402及原浏览器正常路径沿用未变化范围证据，未冒充新跑。

2026-10-16 联合复验补修：纠正Spec03历史报告S03-18/19映射；移除8个不可达旧编辑链源模块及专属测试/夹具，API与节点renderer仅保留当前DTO；新增worker/LLM/API有效行为测试。unit4474、完整PG402、前端1453/158与静态/类型/构建通过。前端减少来自删除140条旧实现断言并新增4条API断言，现行编辑器回归保留。worker98.82%、LLM service90.43%、store实际unit+PG合并91.31%（unit72.13%、单PG86.72%）、前端受影响65模块99.38%行。限定独立复核无遗留；最新证据与浏览器复用边界见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。
