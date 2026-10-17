# Spec05 资源卡片验证报告

2026-10-17，**PASS：范围内必需项全部通过**。基准：[Spec05](spec-05-resource-cards.md)、[四任务计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-05.md)、共享规则、AGENTS.md及前端规范。前置01–04/04A已关闭。当前本地`workflow-reimp`，无worktree；代码范围`ca11b77a..51a09c34`，本报告后的文档提交不改变受验代码。本轮未推送、合并或发布。

## 七维结果

| 验证项 | 状态 | 证据与适用范围 |
|---|---|---|
| 编译/静态检查 | PASS | `npm --prefix agent-web run type-check` exit0/4.04s；`run build` exit0/7.04s，Vite构建5.42s。保留既有>500kB分块警告，未调整依赖或构建规则。Python compileall/ruff/pyright不适用于本轮仅Vue/TS变更；项目无独立前端lint脚本。 |
| 单元/组件集成 | PASS | 最终全量1728/1728、186文件，命令66.69s（Vitest66.13s）；同次V8覆盖。Node TCP/fetch guard阻止真实网络/LLM；真实页面、分页及API投影运行，厂商UI边界受控替身。几何/焦点另用真实浏览器。 |
| 功能 | PASS | UI05-A–D、T05-01–06映射见下表。三页CRUD和全部辅助入口保留，30组最终布局及30组菜单验收，工具/生成/同步/trace只用假数据。 |
| 接口契约 | PASS | 三包装卡props/emits与获批计划一致，原dialog接口保留；目录报告新增可选applying仅展示原请求pending。API模块、request层、auth、router、backend、DSL及依赖均无差异。真实API投影15项验证page/pageSize/keyword，无新wire参数。 |
| 覆盖率 | PASS | 15个触及模块逐模块行84.31%–100%，均≥80%，见下表。分支/函数未声明全覆盖；报告仅改宽度，其业务用例仍运行。 |
| 当前契约回归/依赖方向 | PASS | 全量回归含Table、Chat、权限、回收站、04统计补修与既有资源payload/表单测试。views继续依赖components/composables/API，未建立反向依赖；受保护路径diff为空。产品未上线，历史兼容/迁移验收为N/A。 |
| 性能冒烟 | PASS | 挂载不逐卡读正文/探活；列表依旧服务端分页，末页删除最多补读一次；搜索300ms防抖及卸载清timer。命令耗时如上，日志无单项>5s；最慢文件workflow-designer-v2的51项合计16.02s，不冒充单项耗时。未声明真实模型或生产负载SLO。 |

原始命令、退出码和耗时：本地ignored `evidence/spec-05/commands.jsonl`；最终输出`final-coverage.log`、`final-type.log`、`final-build.log`。`accepted-snapshot.json`记录`51a09c34`、381份源/测试/配置/依赖SHA256及Node/npm环境。原始文件不纳入Git。

## 原任务与验收映射

| 原条目 | 要求及实现/测试位置 | 证据 | 状态/后续 |
|---|---|---|---|
| UI05-A/B、T05-01/02/03/06 | McpResourceCard/McpList使用Card/Grid/usePagination；未知/失败/成功与enabled独立，主动测试计数，name/hash/token缓存；条件表单分区、精确diff/transport/env/header/manifests和原JSON schema校验保留。mcp-card/list/tools/call测试。 | task1-red/call-red/final/done、review-fixes-red/green、最终全量；browser/flows、final/matrix | PASS |
| UI05-A/C、T05-01/02/04/06 | SkillResourceCard/SkillList、Content/Generate、原刷新/目录报告；正文状态/错误/重试、目标与周期隔离、草稿revision、生成菜单、per-name同步与共享报告归属。skill-card/list/content/generate及cross-path测试。 | task2-dialog-red/page-red/final/done、review-fixes-red/green、最终全量；browser/flows | PASS |
| UI05-A/C、T05-01/02/05/06 | SubAgentResourceCard/List、Test/History/Detail；300ms既有keyword、表单三区、原null/[]/0及未知合法值、同trace不同agent重载。subagent-card/list/test/history/detail及cross-path测试。 | task3-valid-red/green/done、最终全量；browser/flows | PASS |
| UI05-D、T05-01–06 | resource-pagination参数化真实三页+API投影15项，21条末页删除page3→page2、查询乱序/size20/刷新/卸载及错误/空/无匹配、无N+1；最终测试/覆盖/构建、一次独立复核及集中修复、浏览器与文档。 | task4-pagination、final-targeted/coverage/type/build、final-review、accepted-snapshot、browser/final | PASS / 本轮关闭 |

## 核心行覆盖率

| 模块 | 行覆盖率 |
|---|---:|
| McpResourceCard / McpList | 100% / 84.31% |
| McpServerToolsDialog / McpServerToolCallDialog | 94.06% / 87.43% |
| SkillResourceCard / SkillList | 100% / 99.40% |
| SkillContentDialog / SkillGenerateDialog | 90.38% / 100% |
| SkillRefreshReportDialog / SkillWorkspaceSyncDialog | 100% / 100% |
| SubAgentResourceCard / SubAgentList | 100% / 97.46% |
| SubAgentTestDialog | 98.93% |
| SubAgentTraceHistoryDialog / SubAgentTraceDetailDialog | 98.21% / 93.51% |

每模块line/branch/function的原始统计在`core-coverage.json`及`final-coverage/coverage-summary.json`，没有以总平均掩盖模块门槛。

## 浏览器验证

独占回环fake API（49755）与前端（5179），三页×light/dark×1440×900、1280×800、1920×1080、768×900、390×844，共30组布局及30组真实EP菜单。最终修复代码重跑记录`browser/final/matrix.json`和30张截图：实际视口匹配、无横向页面溢出、菜单位于视口内、30组Escape均回到对应触发按钮。长名称/两行摘要/长模型、继承与零绑定均含合成样例；Tab、Enter、方向键、外部点击、危险删除取消及辅助dialog关闭焦点另外实测。

MCP实际走未知→503不可达→504超时→成功1工具；目录、命名空间、默认参数含0/false、嵌套调用结果均通过fake。stdio预览、预览应用与页头直接同步保留；动态args/env/header增行、stdio→sse清对端字段、390px长表单内部滚动且底部按钮可见。技能正文查看、生成菜单/取消/正常回填待保存、等待期间父正文改变保留并提示、磁盘四态和目录预览→应用→结果均可达。子代理fake测试、执行详情、历史→同详情及嵌套关闭可用；390dark与768light长表单记录在`browser/flows.json`和截图。

浏览器发现MCP manifests预览720px与技能刷新报告560px实际面板超出390px，原overlay及document.scrollWidth没有暴露内部越界；用实际`.el-dialog`几何断言复现RED，改为有界宽度后均为358px、left16/right374 GREEN。`final-390-manifest/refresh`断言要求至少一个真实面板且实际视口390，防止把空面板或未更新视口误算通过；此前两条过早测量（final-clean-*）不采纳。最初矩阵一条Popper动画中旧坐标已待渲染稳定复核，不修改产品代码掩盖瞬时读数。两次菜单工具动作超时均按当前DOM从中断点续测，最终30组无缺项。

网络记录仅含合成操作，预期故障为两次探活503/504和三页各一次500，全部正确显示状态/可重试。最初fake的manifests DTO误为数组，产生渲染错误；修正为原StdioSyncReport、重启自有fake后复测，无产品契约修改。原错误保留在`console-before-fixes/all`并归因为测试fixture；最终新页`console-final-clean-tab.json`及`browser/final/console.json`均为[]。未访问真实工具、设备、工作区文件、LLM或DB。

## 独立复核、集中修复与裁决

一次fresh-context整段只读复核（`ca11b77a..d5f74093`）覆盖全部改动源码、原行为和计划五项Review Focus。无Critical/Minor，三个Important均按实际用户影响保留并在一次集中修复完成：

1. I1：合法`constructor`技能继承对象原型属性，误判同步pending。使用无原型字典；可真实发出同步且解除pending的回归RED→GREEN。
2. I2：正文程序读取先完成，被误当手写修改导致生成丢失。仅让未被手写修改的活跃生成快照跟随本次自动读取；content-first RED→GREEN，generation-first原已通过并保留，原手写保护继续通过。
3. I3：h1→h2→h1恢复旧缓存或接受旧pending。成功列表观察到配置变化即永久退休旧身份；cached/pending两项RED→GREEN，正常同hash/分页离开保留及本页删除重建额外回归通过。

集中修复RED为4失败/53通过（两顺序之一原已正确），针对GREEN74/3，最终全量1728/186通过；浏览器宽度修复也有真实几何RED→GREEN。按既定执行器不进行第二次同范围复核。完整复核与唯一账本在本地`final-review.md`及`progress.md`。

**裁决（对应review的全部Declined，共1项）**：未观察到的跨客户端删除并同名同配置重建，当前DTO只有name/content_hash，无法识别世代，继续使用现有身份契约；本页删除和任何已观察配置变化都失效，分页离开不当删除。代价：这类远端重建可能保留上次探测，需再次主动测试；识别它需扩展后端身份，本轮未扩展。无其他裁决、无遗留Minor。

## 交付边界

本轮生产变更仅资源页面及局部辅助弹窗；新测试、计划及验收文档随本地提交。既有证据只在代码/配置/环境适用时引用；最终全量/覆盖/类型/构建与实际修复快照一致。原始账本、复核包、命令与截图先持久保存再清理本任务scratch；仅关闭自建页、恢复主题/视口、停止自有服务，evidence本地保留且继续Git忽略。后续06–11仍未实施。
