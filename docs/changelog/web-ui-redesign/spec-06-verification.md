# Spec06 提供商与模型界面验证报告

2026-10-17，**未完成：独立复核发现2项P2；选择错位已定向修复，旧HTTP错误归属待用户确认API包装范围后修复**。基准：[Spec06](spec-06-provider-surfaces.md)、[四任务计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-06.md)、共享规则、前端规范和AGENTS.md。当前本地`workflow-reimp`，无worktree；代码范围`256a67e8..2e2d9145`，本报告后的纯文档提交不改变受验代码。未推送、合并或发布。

## 七维结果

| 验证项 | 状态 | 证据与范围 |
|---|---|---|
| 编译/静态检查 | PASS | `npm --prefix agent-web run type-check` exit0；`run build` exit0/10.03s，Vite构建5.55s。既有>500kB分块警告保留。仅Vue/TS变更，不强加Python compileall/ruff/pyright；项目无独立前端lint脚本。 |
| 单元/组件集成 | PASS | 最终全量1772项/189文件全部通过，同次V8覆盖与JSON耗时；命令62.89s，Vitest62.22s。Node TCP/fetch guard隔离真实网络/LLM；真实页面、共享分页与API投影运行，厂商UI边界受控替身。 |
| 功能 | PASS | UI06-A–D、T06-01–05映射见下表。20组页面布局、10组菜单、6组嵌套编辑/发现及6组墓碑详情通过。新增恢复功能按用户明确裁决排除，已有回收站能力保留。 |
| 接口契约 | PASS | ProviderResourceCard的row/testing和models/edit/test/remove与计划一致，原弹窗props/emits及API签名/payload保持。分页仅page/pageSize/keyword；回收站仍全量GET后本地筛选分页。硬删参数和确认header经真实API投影测试。 |
| 覆盖率 | PASS | 本轮6个生产模块逐模块行100%，均≥80%；分支74.13%–95.74%，未声称全分支覆盖，见下表。 |
| 当前契约回归/依赖方向 | PASS | 全量含原凭据/模型CRUD/表单提交身份/回收站、Chat和工作流测试。生产变更仅views/provider，原API/request/auth/router/backend/解析装配/依赖及共享组件/hook未改。产品未上线，历史兼容和迁移门禁N/A。 |
| 性能冒烟 | PASS | 服务端分页、300ms名称搜索防抖、卸载清timer、末页删除最多一次补读；无自动探活、逐卡详情或模型N+1。最慢单项0.754s，无>5s单项；仅合成环境冒烟，不声明真实上游或生产负载SLO。 |

原始证据均在本地ignored `evidence/spec-06/`：`commands.jsonl`、`final-full-coverage.log`、`vitest-final.json`、`coverage-final/`、`final-types.log`、`final-build.log`、`browser/`和唯一`progress.md`。不纳入Git。

## 原任务与验收映射

| 原条目 | 要求/实现及测试 | 证据 | 状态/后续 |
|---|---|---|---|
| UI06-A/B、T06-01/02/03/05 | ProviderResourceCard/ProviderList接Card/Grid/usePagination；主模型管理、菜单编辑/测试/软删；enabled/health/count独立，0与未知分开，计数标注“已启用模型”，仅masked；原留空/替换密钥、OLLAMA创建语义和表单提交身份保留。provider-resource-card/list测试。 | task1-red/card-red/task1-green/types/done；joint-final；最终全量；browser/matrix、matrix-menu | PASS |
| UI06-A/C、T06-03/04/05 | ProviderModelDialog/ModelDiscoverDialog保留表格与正式ref，0/null/false、原CRUD与串行批量payload；目标/可见周期/请求身份隔离，批次开始捕获原provider和targets，原批次继续写原目标，旧完成不影响新目标；模型列表失败可重试，宿主变化关闭子dialog。provider-model-dialog/model-discover-dialog/cross-path测试。 | task2-red/green/types-fixed/verified/done；joint-final；browser/nested-flows、other-flows | PASS |
| UI06-A/C、T06-02/04/05 | ProviderTrashList/Detail保留本地筛选分页、墓碑模型全量、精确名称确认与原header；确认前捕获目标/周期，当前模型硬删立即刷新子表，旧结果不关新详情；取消/错名/404/422/500保留数据。provider-trash-list/detail测试。 | task3-red/clean/types/done；最终全量；browser/trash-details、hard-delete-wrong-name/failure截图 | PASS |
| UI06-D、T06-01–05 | provider-pagination的5项真实API投影集成覆盖21条末页唯一项软删page3→3→2、A/B查询乱序、size20/刷新、加载/失败/空/无匹配及无N+1、分页离开不失效探活；整段复核/文档收口另见下节。 | integration/integration-fixed；最终全量/覆盖；browser/matrix和nested-flows；独立复核2项P2 | 未完成 |

## 逐模块覆盖

| 模块 | 行 | 分支 |
|---|---:|---:|
| ProviderResourceCard.vue | 100% | 90.32% |
| ProviderList.vue | 100% | 91.30% |
| ProviderModelDialog.vue | 100% | 91.17% |
| ModelDiscoverDialog.vue | 100% | 95.74% |
| ProviderTrashList.vue | 100% | 84.00% |
| ProviderTrashDetailDialog.vue | 100% | 74.13% |

## 浏览器证据与修复

仅自建loopback合成API与Vite，未访问真实后端、LLM、设备或数据库。活跃列表/回收站×两主题×1440×900、1280×800、1920×1080、768×900、390×844，共20组；菜单额外10组。实际viewport和卡片/浮层边界均测量，墓碑详情不是以overlay尺寸替代面板尺寸。

两主题390/768/1440的6组模型管理→第16行编辑→Tab/Escape→发现/勾选/Escape验证：两个实际`.el-dialog`有界，内层位于父工具栏下，关闭只移除内层，焦点回原“编辑”或“从上游发现”，父25行数据和滚动位置保留。6组墓碑详情保持25模型独立scroll。额外验证菜单Enter/方向键/Enter进入编辑、空白密钥、禁用菜单、软删取消、硬删错名/取消/合成422、列表/模型500重试、发现2项创建后父列表变为27行；没有执行真实数据删除。

浏览器RED→GREEN：390px回收站长端点原单行1029px，局部横向表格+两行完整title后63px、页面宽390px；内层原top88遮住父工具栏96.5–128.5，改top152并限制高度后通过6组实际几何/焦点检查。首次矩阵在dropdown退出动画未结束时resize产生瞬时scrollWidth741，等待原菜单hidden后复测；不改产品动画规避测试。一次浏览器自动权限检查超时，允许的一次重试成功，后续全部完成。最终控制台warn/error为空，合成422/500请求与UI错误提示在network/截图保存。

## 独立复核与交付

整段独立复核范围`256a67e8..2e2d9145`，按五项Review Focus检查，0 Critical、2 Important(P2)、0 Minor；不做第二次同范围复核。

1. 旧探活/发现/批次HTTP错误先被真实request拦截器弹出，组件catch无法隔离；新穿过真实Axios/interceptor的4项回归为3失败/1通过（可恢复的待修复用例暂存本地`evidence/spec-06/pending-regression/`，未将故意失败的草稿留在当前测试集）（当前错误仍可见）。`provider.ts`需转发已有`isCurrent`；HTTP路径/payload/header/request.ts均无需修改，但已批准计划限制仅views/provider且原helpers签名不变。已向用户请求最小范围扩展，答复前暂停此项代码。**验收阻断，当前不宣告通过。**
2. 创建期间checkbox允许改选，但handler丢弃selection-change，下一批误发旧模型。RED复现请求`flash,flash`，预期`flash,pro`；已允许当前选择持续更新，正在执行的targets快照仍固定，定向15项通过。仍需第一项完成后跑最终全门禁。

上表1772项/覆盖/类型/构建通过属于`2e2d9145`快照，不冒充复核后最终结果。后续修改使对应最终验收仍待重跑。

全部Declined裁决（2项）：恢复功能按用户明确排除；代价是无undelete入口，现有查看/永久删除保留。未被客户端观察到的跨客户端同名删除重建按当前按name寻址、无实体版本前置条件的后端契约处理；代价是不能保证这种隐藏并发下写入仍指向旧实体，需后端并发契约才能消除。本轮已观察的id/配置变化与可见周期保护仍必须通过。无遗留Minor。

最终收口前不将UI06-D或里程碑标为完成。全部命令/截图/任务映射/复核包先持久保存，再清本计划scratch；evidence本地保留忽略。
