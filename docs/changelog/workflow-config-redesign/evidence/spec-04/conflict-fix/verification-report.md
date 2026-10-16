# Spec 04 S04-03 修复验收

2026-10-16，结论 **PASS（本次两项缺陷已关闭）**。用户在独立验证发现两处 Major 后授权修复；继续本地 `workflow-reimp`，无 worktree。修复基准 `e27477e631dd6bb98db9a1eacee440678f41fdf1`，实际验收对象由 [778份源码/测试/配置指纹](source-sha256.json) 和 [完整修复差异](repair.diff) 标识。此前 [final报告](../final/verification-report.md) 是首次验收的历史记录；本报告补充其未发现的冲突路径，不修改历史证据。

基准：[Spec04](../../../spec-04-editor-orchestration.md) S04-03/E02/E03/E10、[总体设计](../../../00-overall-design.md)、CONTRACT-v2§4.22、AGENTS.md及已批准九任务计划。只修改 `agent-web/src/workflow/v2Graph.ts` 的两个私有检查，新增 `agent-web/tests/workflow/concurrent-graph-edits.spec.ts`；不改变DSL、后端、API/DTO、版本/pin或默认出口语义。

## 问题与修复

| 原条目 | 已证实问题 | 实现/回归 | 证据 | 当前状态 / 下一步 |
|---|---|---|---|---|
| S04-03、E02/E03 | 旧画布删除边，会静默丢掉正文对条件/标签/target的新修改 | 沿用当前边身份解析，删除前检查原始边与当前边是否相同；重叠时报告当前`edges/<index>` | concurrent-graph-edits参数回归及真实coordinator；red/targeted-green日志 | PASS；无 |
| S04-03、E02/E03 | 父对象已替换为scalar/null/array或已删除，旧图嵌套修改仍将其重建为对象 | 递归合并前检查current是否仍是对象；重叠时报告父字段路径 | 同文件四种父值、真实coordinator回归；red/parent-green/targeted-green日志 | PASS；无 |
| S04-01/03、E03 | 失败须保持原子性且可修复 | 直接断言正式正文不变、revision不推进、待修图保留、canSave=false及node/edge定位；正常独立修改、相同修改和删除仍可用 | 新增13项回归全部通过 | PASS；无 |
| E10 | 独立复核及门禁收口 | 本次差异限定复核，无Critical/Important/Minor；未重启原阶段全量评审 | [review.md](review.md)、[commands.json](commands.json) | PASS；无 |

RED为实际 **9 failed /4 passed**，全部失败来自预期的“未抛冲突/graphConflict=false”，不是导入错误。父字段检查后定向8通过/5未选中；删边检查加入后相关 **80/80** 通过。原失败原文保留在 `logs/red.log.gz`，未改变断言迎合实现。

## 七维验证

| 项目 | 状态 | 本次执行与边界 |
|---|---|---|
| 编译/静态 | PASS | compileall、make check（ruff/pyright零错误）、vue-tsc与同一生产配置构建均exit0；构建使用任务自有outDir |
| 单元 | PASS | 后端 **4460 passed /469 deselected /324 warnings，210.48s**；前端 **1589 passed /165文件，65.22s**；相关80/80、新增13/13。strict-markers；真实TCP/HTTP/fetch阻断，无真实LLM/工具 |
| 功能 | PASS | 上表两条Major已关闭；E02/E03/E10补充收口；其余E01/E04–E09与S04语义沿用原[完整矩阵](../final/acceptance-matrix.json)，并由本次前端全量回归正常路径 |
| 公共接口 | PASS | 冻结签名/描述专项 **17 passed，0.30s**；后端/DTO/异常族、前端API/v2Model与两锁文件逐字未改；§4.22行为边界不变 |
| 覆盖 | PASS | workflow **94.225%（7897/8381）**；27个受影响前端模块 **99.19%行 /90.93%分支 /91.62%函数**；v2Graph **94.77%行**，均满足本阶段≥80%门槛 |
| 既有功能/依赖 | PASS；历史格式兼容N/A | 全量回归通过、无新增依赖；禁止真实网络时app.main导入成功。产品未上线，不新增历史兼容层；快照/pin/审计仍保留 |
| 性能冒烟 | PASS | 最慢unit **3.26s**；隔离app.main导入 **4.198s**。无新增模块级I/O或依赖；未执行生产吞吐SLA验证 |

覆盖逐模块/未覆盖行见 [backend-coverage.json](backend-coverage.json)、[frontend-coverage-summary.json](frontend-coverage-summary.json) 和 [前端逐行数据（gzip）](frontend-coverage-final.json.gz)。既有 `sandbox_worker.py` 40%、`store.py` 72.13%未变化；unit父进程统计未并入子进程/PG执行覆盖，完整missing_lines保留。新增核心模块均≥80%；shortcuts仍为80%，富文本/代码焦点宿主路径可独立补测。行覆盖不代表所有输入组合均已证明。

## 证据适用范围

[复用审计](evidence-reuse.json)：原777份源码中776份未变化，仅v2Graph新增两个冲突失败检查，另增加回归文件。后端、测试、DTO、依赖版本、锁和构建/测试配置未改。因此此前真实PG **402项**沿用未变化后端证据；十类真实浏览器记录仅复用于原正常UI路径，不声称本次重跑。新的旧图冲突由本次真实coordinator与pure helper回归直接验证；这不是原生浏览器中人工制造并发事件的证据。

未声称验证：操作系统中文输入法候选窗口、生产负载/吞吐、真实外部LLM/工具、历史DSL格式。此前浏览器IME明确为真实浏览器中的合成CompositionEvent，边界保持。

所有命令、退出状态、环境和日志见 [commands.json](commands.json)。构建既有大chunk提示、Node localstorage提示、后端既有SDK/资源warning均保留，不宣称零警告。证据复用检查首次误用系统Python3.9，导致fastapi元数据不可读；改用项目uv Python3.13.11后通过，该命令错误不是产品失败。

## 交付与裁决

Ruling：复用未受影响的PG及正常浏览器路径证据，新的冲突必须有本次coordinator回归。理由是变更限两个私有失败检查、其余指纹与依赖一致；成本是没有本次完整原生浏览器重跑，不将其冒充新执行。独立复核限定本次修复，不重复审查已完成的整个阶段。

无未解决Critical/Major/Important，无延期Minor。原Spec04、README、总体设计及唯一账本同步本次真实结果。继续保留本地当前分支，不推送、合并、部署或操作业务数据。原final证据保持原字节；本次证据持久校验后只清理本次自有临时目录。
