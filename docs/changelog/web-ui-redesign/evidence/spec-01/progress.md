# SDD ledger — plan: docs/superpowers/plans/2026-10-16-web-ui-redesign-spec-01.md

## 范围、授权与工作区

- 用户2026-10-16调用 rdp-imp 实施 [Spec01](../../spec-01-theme.md)；上一轮“只探索、不改代码”限定上一轮，本轮进入实施准备。新实施计划及颜色方案尚待审阅，产品代码未修改。
- [计划](../../../../superpowers/plans/2026-10-16-web-ui-redesign-spec-01.md)；共同门槛见[README](../../README.md)。沿用当前会话实施、最后一次独立整段复核；本地 workflow-reimp，无 worktree。
- 基准4db17c0029e348f8547f5b59106906db083ebf82，初始干净。仅前端/相关测试/交付文档；不改后端/依赖/API/业务语义，不 push/merge/deploy。
- 产品未上线，仅当前契约，无兼容层/双格式解释器/历史迁移。快照、pin、审计、聊天、草稿仍保留。
- 本文件是唯一账本；后续执行器 scratch 中的 progress.md 指向本文件，不再创建互相矛盾的进度源。

## 前置门槛

- workflow-config-redesign 01–04已实施验收，四份阶段报告及最新补修链接登记在计划。当前763份验收源码摘要与基准一致。
- 当前DSL为schema2，NodeDescriptorCollectionDTO，consumer含state来源与必填binding_mode；useWorkflowDesignerV2/editorDocument/editorHistory是文档/undo入口，useWorkflowFieldDrafts为字段草稿所有者。Task控制仍在WorkflowExecuteDialog，临时debug在useNodeDebug；本阶段不改它们的业务实现。
- 本轮重新跑前端基线1453/158，42.17s；type-check/build exit0，build5.55s，有原有大chunk提示。无产品失败。详见[基线](baseline/README.md)。未重跑后端、PG或浏览器，不冒充主题完成证据。

## 原任务映射

| 原任务/语义 | 实现/测试计划 | 验收 | 状态 | 证据 |
|---|---|---|---|---|
| UI01-A；T01-01/02 | Task1 useTheme/main/App；use-theme/theme-bootstrap/app-shell | 系统/手动/异常存储/跨标签页/按钮可访问性 | 待计划确认 | baseline；后续task1 |
| UI01-B；T01-03/04 | Task2 index.css；design-tokens/theme-contrast | 正式双主题及EP/原生映射、对比度 | 待计划确认 | 计划token表；后续task2 |
| UI01-C；T01-04/05 | Task3 EChartCard/Canvas/现有颜色引用；theme-cross-path | 图表不重建、草稿/焦点/SSE保持、全仓token收敛 | 待计划确认 | 后续task3 |
| UI01-D；T01-01–05 | Task4全门禁、真实浏览器、一次独立复核、七维收口 | 全必需项PASS，证据先持久再清理 | 待计划确认 | 后续final |

## 已定约束与待确认项

- 复用Spec01完整行为，不重新讨论系统/手动策略、持久化键或第三种主题。工程方案：轻量composable、根data-theme、图表原实例setOption；仅样式/主题状态改动，不重排页面。
- 8个缺失旧color token引用直接改正式名称；不会建立旧名别名。单色主按钮、text-on-solid与独立控件边界保证深浅对比。
- 当前唯一待确认：具体实施计划及其中登记的双主题颜色值；依据rdp-imp §3 / writing-plans handoff，计划实际呈现后等待确认。没有后端契约未决项。
- 实施前读执行器/TDD要求；每任务专项及FE全量/type/build后commit。最后独立复核与验收分开，先持久化原始证据并验证，再删本任务scratch/测试资源，最后进行分支交付。

## 当前进度

- 计划自检：UI01-A–D/T01-01–05及五类Review Focus均有任务和验证映射；模块接口一致；后续布局spec未纳入。
- 准备期间两次只读探查路径不存在（tests/setup.ts、旧schema单数路径）已按实际文件定位纠正，不当作“无结果”或产品失败；无源文件变更。
- 当前：基线完成，计划待审阅，Task1尚未开始。
- 准备收口：38个计划/基线/导航链接与diff空白检查通过；三份原始基线日志解压逐字一致、manifest核对后，仅删除本任务baseline临时目录；未启动浏览器/服务/数据库。计划已在面板打开，等待确认。

## 实施（用户2026-10-16确认）

- 用户“确认实施”，批准四任务计划及token颜色；当前会话实施/最终独立复核、本地当前分支安排继续。
- Pre-flight Task1→Task2/3：useTheme.theme与根data-theme一致，Task2/3不另建主题状态；Task2→Task3：正式token及组件缺失引用迁移范围明确，最终全仓收敛；Task1/2/3→Task4：最终快照与完整浏览器/证据先保存再清理，无接口冲突。
- Task1进行中：先写主题/启动/按钮测试，等待实际RED。
- Task1：新增19项主题状态、3项启动和1项按钮测试；首轮缺模块收集失败单列，接口骨架后Node25全局localStorage遮蔽happy-dom的环境错误已用真实happy-dom Storage隔离。随后实际21失败/6通过的行为RED，完成后27/27 GREEN。storage getter拒绝测试清理问题先修正，失败日志均保留。当前全量/type/build执行中。
- Task1: Ruling: 将env.d.ts与src/main.ts纳入现有test TypeScript project — 真实启动测试首次导入main，原composite文件清单缺main且未包含Vite HMR类型，导致TS6307/TS2339 — 成本：测试类型检查范围包含启动层；保持strict JSON与现有类型严格度，不改依赖。
- Task1最终：专项27/27，FE全量1476/160（45.21s），type-check修正后exit0，build exit0（6.83s）；失败/通过原始日志与7份源码摘要已持久保存task1/，确认后提交。
Task 1: complete (commits 4db17c0..331fd07, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-16-web-ui-redesign-spec-01/node-network-guard.cjs npm --prefix agent-web run test -- tests/composables/use-theme.spec.ts tests/theme-bootstrap.spec.ts tests/app-shell.spec.ts --maxWorkers=2 --silent=passed-only →    Duration  918ms (transform 141ms, setup 182ms, collect 114ms, tests 158ms, environment 483ms, prepare 136ms))
- Task2：实际RED5失败/5通过，包含浅色弱文字对比2.976不足4.5、缺dark palette、渐变主按钮与旧画布边映射；实现后10/10 GREEN。root双主题、EP/原生控件映射、独立control边界、single色按钮与color-scheme到位，设计规范已同步。main仅按计划调整厂商CSS先加载/平台CSS后加载。组件旧引用仍按Task3明确范围待迁移；不冒充全仓清零。
- Task2最终：专项10/10，全量1479/161（46.94s），type-check/build exit0（build6.85s）；原始RED/GREEN/完整门禁与源码指纹持久保存task2/，无新增业务接口或数据持久化。
Task 2: complete (commits 331fd07..e12a845, tests: env NODE_OPTIONS=--require=/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-16-web-ui-redesign-spec-01/node-network-guard.cjs npm --prefix agent-web run test -- tests/design-tokens.spec.ts tests/theme-contrast.spec.ts --maxWorkers=2 →    Duration  316ms (transform 52ms, setup 181ms, collect 47ms, tests 9ms, environment 0ms, prepare 90ms))
- Task3：最终有效RED3失败/11通过（旧图表不随theme更新、监测四图不更新、32条旧颜色/未定义引用），实现后14/14 GREEN；跨路径草稿/SSE本来即通过，按保真回归记录，不伪造RED。
- Task3测试准备纠正：authStorage mock补全实际导出、运行按钮改为已有run-task、关闭节点弹窗后才测undo；监测首屏现有loading会先建/卸载一组图，改为加载完成后记录四个活跃实例与初始计数，检查主题切换无新增。上述均为测试夹具/基线修正，不更改业务行为。
- Task3实现：EChart现有实例setOption更新tooltip/坐标/线，CSS及当前Vue Flow颜色props接token，控件/handle/选中/minimap跟随；13类现有页面只改颜色/阴影，solid文字用text-on-solid。类型检查exit0，全量/生产build和完整相关套件执行中。
- Task3最终：专项14、完整相关36/7文件、全量1484/163文件（下方原日志耗时为准）、type-check与build（9.39s）通过；原始失败/通过/完整门禁及当前变更源码指纹已保存task3/。开始Task4真实浏览器准备；专用IAB页6（初始about:blank），无真实后端或DB。
