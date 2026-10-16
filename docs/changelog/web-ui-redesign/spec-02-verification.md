# Spec02 平台导航与工作流应用壳验收

2026-10-16，**PASS**。基准 [Spec02](spec-02-navigation-shell.md)、[共享规则](README.md)、AGENTS.md 与[获批四任务计划](../../superpowers/plans/2026-10-16-web-ui-redesign-spec-02.md)。范围仅前端、测试及文档；保留当前 `workflow-reimp`，不使用 worktree、不推送或合并。

实现快照：`14b4e255..4024acb3`，任务提交 `0026b0a5`、`0c381fcc`、`e8d33655`，集中修复 `4024acb3`。后续本报告与导航提交不改变受验生产代码。28 份前端文件 SHA256、命令及退出码保存在本地 `evidence/spec-02/`；该目录受 Git 忽略，新克隆没有原始证据。

## 七维结果

| 维度 | 状态 | 实际依据与边界 |
|---|---|---|
| 编译 | PASS | `npm --prefix agent-web run type-check` exit0（1.93s）；`npm --prefix agent-web run build` exit0，包含 vue-tsc，Vite 7.61s。沿用已有 chunk>500KB 提示，无新增依赖。 |
| 单元及集成回归 | PASS | 最终一次全量带 V8 coverage：1537/1537、168 文件、59.13s；TCP/fetch guard 阻断真实网络和 LLM。包含真实 App/memory router、路由守卫、当前编辑器/运行组件及 Axios adapter 链路。 |
| 功能 | PASS | 下表 UI02-A–D、T02-01–06 全部满足；真实浏览器使用专属 loopback fake，未连接真实数据库/设备/模型。 |
| 当前接口契约 | PASS | 19 个具名路由和认证 redirect 通过回归；API 路径、payload、DSL、auth 模块、后端、package/lock 均无改动。新增内部 props/hooks 与计划一致，布局 meta 不参与授权。 |
| 覆盖率 | PASS | 本次受影响 Header/App/identity/Shell/四页合计行99.79%、分支88.26%、函数91.61%。identity 行100%/分支94.73%，Shell 行100%/分支85.71%；均超过核心80%门槛。CSS 由浏览器几何验证，不以代码覆盖率代替。 |
| 既有功能回归与边界 | PASS；历史兼容 N/A | 全量保存、发布、撤销、草稿、节点、SSE 回归通过；生产改动仅 agent-web。产品未上线，不设置历史数据/旧 DSL 兼容门禁。Python编译/后端测试/DB集成不适用于此次纯前端变更。 |
| 性能冒烟 | PASS | 导航开闭不新增 getWorkflow/stream 调用；运行实例保持、SSE 跨断点补读完成。浏览器统计请求计数9→9，四个 ECharts DOM实例标识不变。未定义吞吐/延迟 SLA，本结论仅为生命周期及请求数量冒烟。 |

最终命令完整参数、失败及重跑均在本地 `runs.jsonl` 与 `final-complete-{coverage,types,build}.log`。首轮全量暴露旧版本标签断言，保留业务语义迁移到文档/共享布局断言；一次主机长暂停导致旧路由测试超时，未改超时值，原样重跑通过。覆盖率命令初次 glob 未加引号被 zsh 拒绝，未算测试执行，随后已修正。没有把这些失败当成通过。

## 原任务与验收映射

| 条目 | 实现/测试或检查位置 | 证据与状态 | 问题/下一步 |
|---|---|---|---|
| UI02-A、T02-01 | PlatformHeader/platformNavigation、platform-header.spec、router.spec | PASS；11 个旧目的地逐个真实点击，窄屏菜单保留11链接；19具名路由不变 | 无 |
| UI02-B、T02-02 | App、WorkflowAppShell、workflow-layout-cross-path | PASS；已有四页/新建单一侧栏和用户菜单；新建无辅助 href，验证失败仍禁用，成功保存进入 canonical 路由/v8 | 无 |
| T02-03 | router meta、PlatformHeader；router/app-shell tests | PASS；hideShell仅登录/注册；实际注销后直达日志含 query/hash 回登录并保留完整 redirect，认证页头/用户菜单为0 | 无 |
| T02-04 | useWorkflowAppIdentity、API 局部 generation；identity 及 App 集成测试 | PASS；A→B→A、迟到成功/失败、旧 summary、source 清理、卸载/注销；未知身份明确降级，不回写编辑文档 | 无 |
| UI02-C、T02-05 | Shell/Designer/Canvas flex；实际 App + 原 real-flow/SSE tests | PASS；无重复壳层/工作流面包屑；取消顶部/侧栏/后退保留原文与路由；开闭/断点不重挂运行实例 | 无 |
| T02-06 | workflow-navigation.spec、App trigger、Shell media/focus | PASS；200px border-box，≥1280常驻，1279/768/390覆盖；Tab循环、反向Tab、Escape、关闭、遮罩、modal/inert解除、焦点恢复、媒体监听清理 | 无 |
| UI02-D、浏览器矩阵 | 本地 browser/matrix-final.json、focus-breakpoints-final.json | PASS；四子页×1440×900/1280×800/1920×1080/768×900/390×844×双主题，共40组合；header56px，单侧栏/菜单，根无外层滚动，画布下沿不超过视口 | 无 |

真实浏览器还覆盖长标题、省略显示、API错误、summary失败时日志正文可用、新建→保存、延迟A在B之后返回、草稿改名取消/放弃、无效JSON顶部及后退取消、SSE gap补读与图表保留。浏览器跨应用通过现有列表入口；同组件 A/B 路由复用由真实 App/memory router 的 deferred 集成测试验证。没有注入应用路由或运行私有状态。

## 独立复核与集中修复

单次 fresh-context `gpt-6-astra/high` 只读复核覆盖 `14b4e255..e8d33655`、五类 Review Focus 与账本裁决；2 Important、0 Critical、0 Minor。修复后用针对性 RED→GREEN、最终全量和浏览器验收闭环，没有再派同范围复核。

1. 画布 `height:100%` 加顶部连线区使下沿995.5>900：实际几何 RED→GREEN，改为纵向 flex、VueFlow 占剩余高度，长连线区有滚动边界；底部 Controls/MiniMap 保持可见。
2. 放弃改名后身份缓存残留：真实 App 测试 RED→GREEN；只缓存最近 clean 文档的最小身份投影，接受离页时恢复，取消保持草稿。补充新建转已存路由复用的 RED→GREEN，不修改 DSL/dirty/history。
3. 浏览器额外发现 CSS 在 media 事件前先 blur：模拟该顺序的测试 RED→GREEN，保留最后有效焦点；最终两主题1279↔1280均正确恢复。属于同轮集中修复。

## 裁决与限制

- 测试 composite 增加 `src/components/**/*.ts`：原清单只含组件 .vue，新增导航 .ts 导致 TS6307；保持严格类型。若判断有误，成本是扩大组件 TS 检查范围。
- 原 async logout 时序按冻结认证行为原样保留。若判断有误，既有注销时序问题仍需独立认证修复。
- 窄屏内部工具栏/JSON面板重排仍由 Spec03/07承担，本次仅约束高度和导航。若判断有误，窄屏编辑控件拥挤会持续到后续阶段。
- 无延期 Minor。未验证真实模型、DB、设备或原生操作系统 IME；本轮不改变这些行为。Task弹窗的原有模态行为保留，浏览器运行中检验视口变化；导航开闭时的实例保留另由挂载集成测试验证。
- 模拟器部分范围外接口有预期404，故不声称11个目标业务页面均完成业务验收；此次核验其导航可达。一次人为延后释放 SSE 补读超过15秒产生超时降级，连续操作重跑在超时内完成补读并展示权威结果；未调整生产超时或运行状态机。
- HMR期间曾出现过期开发实例，最终身份/焦点验收均先完整重载当前脚本；不以 HMR 临时实例作为生产验收结果。

原始输出、复核、失败/成功几何、截图及资源清理均保存在本地 `evidence/spec-02/`，约4.2MiB（收口时）。专属5178/49742服务已停止，端口确认无监听；6个专属页已关闭、viewport已reset。`git ls-files` 中 evidence 文件为0，未强制添加、未删除本地 evidence。Spec03及其余阶段仍未实施。
