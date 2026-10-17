# Spec06 提供商与模型界面验证报告

2026-10-18，**PASS：范围内必需项全部通过**。基准：[Spec06](spec-06-provider-surfaces.md)、[四任务计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-06.md)、共享规则、前端规范及AGENTS.md。当前代码范围`256a67e8..67c58963`，原始验收截至`20596746`，本次追加的同周期刷新补修见末节；原始验收与后续复验的时间边界分别保留。当前本地`workflow-reimp`、无worktree；未推送、合并或发布。

## 七维结果

| 验证项 | 状态 | 证据及范围 |
|---|---|---|
| 编译/静态检查 | PASS | `npm --prefix agent-web run type-check` exit0/8.08s；`run build` exit0/10.96s，Vite构建8.75s。保留既有>500kB分块警告。仅Vue/TS变更，Python compileall/ruff/pyright为N/A；项目无独立前端lint脚本。 |
| 单元/组件集成 | PASS | 补修后全量1789项/191文件全部通过，同次V8覆盖及JSON耗时；命令65.90s，Vitest65.17s。Node TCP/fetch guard隔离真实网络/LLM；真实页面、共享分页与API投影运行。过期HTTP回归使用真实Axios/interceptor，仅替换adapter。 |
| 功能 | PASS | UI06-A–D、T06-01–05映射见下表。原始20组页面布局、10组菜单、6组嵌套编辑/发现、6组墓碑详情及两项复核补修浏览器通过；本次仅追加私有读取守卫，复用未变模板/样式的布局证据，未新跑浏览器。既有回收站查看/永久删除保留；恢复按用户决定排除。 |
| 接口契约 | PASS | 原弹窗props/emits及HTTP路径、参数、payload、确认header不变。2026-10-18用户明确批准`api/provider.ts`增加可选本地isCurrent并转发现有请求层；不进入序列化数据，不改变request.ts或认证策略。未提供回调的现有聚合调用仍运行原路径。 |
| 覆盖率 | PASS | 本轮7个生产模块逐模块行97.2%–100%，均≥80%；分支77.41%–96%，未声明全分支覆盖，见下表。 |
| 当前契约回归/依赖方向 | PASS | 全量含原凭据/模型CRUD/表单提交身份/回收站、Chat和工作流测试。生产修改限views/provider及批准的API包装文件；backend、request、auth、router、解析装配、依赖、共享组件/hook/styles无差异。产品未上线，历史兼容和迁移门禁N/A。 |
| 性能冒烟 | PASS | 服务端分页、300ms名称搜索防抖、卸载清timer；末页删除最多一次补读，无自动探活/逐卡详情或模型N+1。最慢单项1.473s，无>5s单项。仅合成环境冒烟，不声明真实上游或生产负载SLO。 |

原始证据均在本地ignored `evidence/spec-06/`：`commands.jsonl`、`accepted-full-coverage.log`、`vitest-accepted.json`、`coverage-accepted/`、`guard-types.log`、`completed-build.log`、`browser/`、`guard-browser/`、`accepted-snapshot.json`及唯一`progress.md`；不纳入Git。本次新增`overlap-fix-red/green/full/types/build.log`、`vitest-overlap-fix.json`、`coverage-overlap-fix/`、`overlap-fix-snapshot.json`和针对性复核记录，未覆盖原始证据。快照记录`20596746`、388份源/测试/配置/依赖SHA256和Node v25.6.1/npm11.9.0。`protected-paths-final.diff`为空，API目录仅provider.ts有差异。

## 原任务与验收映射

| 原条目 | 要求、实现与测试 | 证据 | 状态/后续 |
|---|---|---|---|
| UI06-A/B、T06-01/02/03/05 | ProviderResourceCard/ProviderList复用Card/Grid/usePagination；主模型管理，菜单编辑/测试/软删；enabled/health/count独立、0与未知分开，计数标注“已启用模型”，仅masked；原留空/替换密钥、OLLAMA创建语义及表单提交身份保留。provider-resource-card/list测试。 | task1-red/card-red/green/types/done、最终全量；browser/matrix、matrix-menu | PASS |
| UI06-A/C、T06-03/04/05 | ProviderModelDialog/ModelDiscoverDialog保留紧凑表格和正式ref，0/null/false及原CRUD/串行批量payload；列表失败可重试，目标/可见周期/请求身份隔离，宿主变化关闭两个子dialog。批次开始捕获原provider和targets，旧批次继续写原目标，当前可见选择可继续更新供下一批使用。provider-model-dialog/model-discover-dialog/cross-path测试。 | task2-red/green/types-fixed/verified/done、review-selection-red/green、guard-owners-red/green、最终全量；browser/nested-flows、guard-browser/result | PASS |
| UI06-A/C、T06-02/04/05 | ProviderTrashList/Detail保留本地筛选分页、墓碑模型全量、精确名称确认及原header；确认前捕获目标和周期，当前模型硬删立即刷新子表，旧结果不关新详情；同一详情内每次读取另有独立序号，旧500/401不触发提示或认证副作用；取消/错名/404/422/500保留数据。provider-trash-list/detail测试。 | task3-red/clean/types/done、真实拦截器旧hard-delete401回归、最终全量；browser/trash-details、错名/失败截图 | PASS |
| UI06-D、T06-01–05 | provider-pagination的5项真实API投影覆盖21条末页唯一项软删page3→3→2、A/B查询乱序、size20/刷新、加载/失败/空/无匹配、无N+1及分页离开不失效探活。provider-request-ownership12项验证真实拦截器错误/认证隔离；provider-api-context4项锁定HTTP参数、模型身份、0/null/false及确认header。 | integration、guard-focused-adjusted101/7、api-context-contract4/1、overlap-fix-full1789/191、原一次整段复核及集中修复、追加小范围针对性复核、浏览器、文档 | PASS |

## 逐模块覆盖

| 模块 | 行 | 分支 |
|---|---:|---:|
| api/provider.ts | 97.20% | 89.65% |
| ProviderResourceCard.vue | 100% | 90.32% |
| ProviderList.vue | 100% | 89.47% |
| ProviderModelDialog.vue | 100% | 90.27% |
| ModelDiscoverDialog.vue | 100% | 96.00% |
| ProviderTrashList.vue | 100% | 84.00% |
| ProviderTrashDetailDialog.vue | 100% | 77.41% |

新纳入API包装的第一次补修快照全量1783项通过，但该模块行79.72%未达80%；补充4项HTTP边界契约测试后，当时最终全量1787项及逐模块门禁通过；本次追加补修后1789项及逐模块门禁再次通过。失败、覆盖率不足和中间快照证据保留，不冒充最终结果。

## 浏览器证据与修复

仅自建loopback合成API与Vite，未访问真实后端、LLM、设备或数据库。活跃列表/回收站×两主题×1440×900、1280×800、1920×1080、768×900、390×844共20组，菜单额外10组；实际viewport和卡片/菜单边界均测量。墓碑详情测量实际`.el-dialog`，不以overlay尺寸替代面板。

两主题390/768/1440的6组模型管理→第16行编辑→Tab/Escape→发现/勾选/Escape验证：两个实际面板有界，内层位于父工具栏下；关闭只移除内层，焦点返回原“编辑”或“从上游发现”，父25行数据和滚动位置保留。6组墓碑详情保留25模型独立scroll。额外验证菜单Enter/方向键/Enter进入编辑、空白密钥、禁用菜单、软删取消、硬删错名/取消/合成422、列表/模型500重试、发现2项创建后父列表为27行；未删除真实数据。

浏览器RED→GREEN：390px回收站长端点原单行1029px，局部横向表格+两行完整title后63px，页面宽390px；内层原top88遮住父工具栏96.5–128.5，改top152并限制高度后通过6组实际几何/焦点检查。首次矩阵在dropdown退出动画未完成时resize造成瞬时scrollWidth741，等待原菜单hidden后复测；不改产品动画规避测试。一次自动浏览器权限检查超时，允许的一次重试成功，后续完成。

复核补修使用当前`20596746`代码的独立合成服务：暂停第一批创建，取消第一行并改选第二行，释放请求后再创建；网络记录精确为`discovered-1`、`discovered-2`，父表27行。暂停探活→打开编辑→释放原探活500，编辑弹窗保留、密钥仍空，错误toast数量0；真实拦截器测试另覆盖旧401不触发refresh/clear/router重放，当前500仍报错。最终控制台warn/error为空，预期合成422/500状态在网络证据保存。回调补修没有修改CSS或布局结构，前述几何/主题证据仍适用。

## 独立复核、全部裁决与交付

一次fresh-context整段复核范围`256a67e8..2e2d9145`，覆盖五项Review Focus：0 Critical、2 Important(P2)、0 Minor。按计划只进行一次集中修复，不进行第二次同范围复核。

1. 旧探活/发现/批次HTTP错误在组件catch之前触发全局错误通知：真实Axios/interceptor回归扩展为10项，RED9失败/1通过、GREEN10通过。用户2026-10-18批准API包装转发已有isCurrent；页面/模型/墓碑已有身份守卫贯穿HTTP边界。表单也收敛错误，避免失效响应rejection成为未处理事件。路径/payload/header/request.ts保持，当前错误提示保留，旧错误/认证重放隔离。修复`20596746`，最终全门禁及浏览器通过。
2. 创建期间改选被丢弃导致下一批重复提交旧模型：RED`flash,flash`，预期`flash,pro`；改为允许当前选择更新，正在执行的targets快照固定。定向15项通过，修复`8311d5c6`；当前浏览器两批真实请求验证不同模型。

全部Declined裁决（2项）：

- 恢复功能按用户明确决定排除；代价为没有undelete入口，现有回收站查看/永久删除保留。
- 未被客户端观察到的跨客户端同名删除重建，继续按当前name寻址、无实体版本前置条件的后端契约处理；代价为不能保证隐藏并发下后续写入仍指向旧实体，需要后端并发契约消除。本轮已观察到的id/配置变化及可见周期保护已验证。

无未解决Critical/Important，无延期Minor。原始命令、截图、复核包、任务映射、裁决和指纹先持久保存再清本计划scratch；仅关闭本轮自建页、恢复主题/视口、停止已核实自有服务，evidence本地保留并继续Git忽略。沿用当前分支本地提交，不推送或合并；后续07–11（含09A）尚未实施。


## 2026-10-18 复验追加修复：同一墓碑详情重叠刷新

原始验收后，用户再次调用验证。复验时原全量1787项仍通过，但追加真实Axios/interceptor诊断发现一项Major/P2：连续删除两个模型引发两次重叠列表读取，较新读取成功后，旧读取仍因宿主可见周期未变而被视为当前；旧500会弹错，旧401会触发认证刷新，失败后清会话并跳登录。该诊断使原通过结论不足以覆盖此场景，用户明确“修复”后实施本次补修。

`ProviderTrashDetailDialog.modelApi`新增独立读取序号，每次开始读取即递增，并组合既有目标/可见周期/卸载守卫。较新读取启动后旧读取就在现有HTTP拦截器边界失效；删除操作的周期不因刷新改变，仍向原目标执行。未修改API包装、共享请求层、认证实现、后端或HTTP字段。

永久回归位于`tests/views/provider-request-ownership.spec.ts`，通过真实按钮、页面、API和Axios拦截器，仅替换传输adapter及厂商UI/auth依赖；依次删除两个不同模型，暂停首个刷新，释放新刷新，再让旧刷新分别返回500/401。RED为2失败/10通过，确认为旧错误提示；GREEN验证新列表保留、无错误提示、无refresh/clear/reset/router副作用，相关回归38项/3文件通过。

补修后七维结果采用上方新命令与覆盖数据：1789项/191文件全部通过、类型和构建通过。388份指纹相对原验收仅本次生产文件与回归文件变化；模板、样式和其他模块未变，因此复用原20/10/6/6几何/主题及补修浏览器证据，不宣称本次新跑浏览器。原`accepted-snapshot.json`、原始失败与中间诊断保留，本次快照另存`overlap-fix-snapshot.json`。后续07–11仍未实施，两个范围裁决保持。

本次补修提交`67c58963`。追加一次fresh-context针对性复核仅覆盖本次两文件及必要调用链，0 Critical、0 Important、0 Minor；完整结论在本地ignored `overlap-fix-review.md`。当前无未解决验收阻断项。
