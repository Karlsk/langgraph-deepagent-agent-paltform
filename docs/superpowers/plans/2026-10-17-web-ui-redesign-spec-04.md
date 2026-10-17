# Web UI Spec04 工作流与应用卡片 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. 沿用当前会话实施及每份spec最后一次fresh-context独立整段复核，不逐任务派发代理。

**Goal:** 以统一卡片网格承载工作流、Agent管理和AgentApp只读总览，保留各自数据源、身份与生命周期。

**Architecture:** 轻量通用Card/Grid只负责展示、状态和成熟菜单；资源包装组件负责已有字段投影和事件，页面保留API/路由/表单业务。分页Agent直接消费已验收04A；全量工作流和App总览用小型latest-list hook及本地筛选，统计始终来自全量App。工作流实体版本与App pin分别标识。

**Tech Stack:** Vue3/TS strict、Element Plus dropdown/dialog、现有token、Router/API层、Vitest/happy-dom/V8；不加依赖。

**Spec:** [Spec04](../../changelog/web-ui-redesign/spec-04-application-cards.md)、[04A及其计划](2026-10-17-web-ui-redesign-spec-04a.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、AGENTS.md、前端README。

## Global Constraints

- **04A必须先通过验收**，不得仅hook存在就开始卡片编码。前置workflow-config01–04/Web01–03及当前CONTRACT/DTO来源见04A计划和共享README；基线96b7c22f，实际卡片编码基线为04A关闭提交。
- 仅agent-web生产代码/测试/前端规范及本阶段计划报告；不改后端、认证、API支持参数/payload、DSL、路由定义、运行/发布或pin语义。无旧版本兼容层、Pinia/SSR/新UI框架或新增持久化。
- 工作流稳定key=workflow_id、App稳定key=id；工作流保留全量名称/ID/描述关键词+kind本地筛选，Agent保留/apps/page keyword服务端分页与300ms防抖；总览/apps全量、本地关键词，统计不取分页Agent或过滤后的计数。不新加状态/类型/排序请求。
- Agent没有独立description字段，统一显示“暂无描述”，不截取/泄露system_prompt或伪造所有者/编辑时间。只展示已返回的模型、引擎、绑定数量/ID和workflow_version；不N+1补详情。
- workflow App有非空workflow_id才可检查目标；总览每轮至多一次全量listWorkflows核对所有绑定，不逐卡getWorkflow。目标缺失提示前往Agent管理修正绑定；目录请求失败与确实缺失区分，提供重试，不猜目标。路由仅到现有workflow-design/workflowId；pin仅在App卡显示，不作为历史画布query，不改pin或发布。
- deepagents总览到/agent；现有Agent页无路由选中编辑机制，不新增详情接口或假选中参数。总览保持只读，创建卡/入口只导航管理页。Agent管理页主体仍编辑当前App（包括workflow引擎App），不混成工作流实体。
- 所有提交继续使用Spec03的useFormSubmission；原create/patch精确payload、已发布编辑回退说明、必填、生成和未知合法值保真。系统default禁删由既有服务端继续执行，卡片菜单补明确禁用及原因，handler同时守卫；不新增后端权限规则。
- 资源主入口用真实button/已有导航与成熟EP dropdown隔离，无嵌套交互控件。菜单键盘可达、Escape/外部点击关闭并恢复焦点；危险确认/loading不丢。chat不调用task，任务试运行复用已有弹窗。API/日志/监测均保留已有路由入口。
- 证据/唯一账本本地ignored `evidence/spec-04/`；不复制整仓库、不删除旧evidence、不force-add。沿用本地workflow-reimp/no worktree、inline实施、conventional commits，无push/merge/deploy。

## Review Focus

1. App pin v2与图当前v7不同、绑定不存在/为空/目录读取失败、同名不同ID：身份/反馈准确，不假装打开历史图、不猜其他实体（Task4）。
2. 卡片主体/菜单/确认/取消/发布pending交错及两卡并发发布：只执行所选动作、loading归属于实际请求，default禁删且不误触打开（Task1/3）。
3. Agent快速keyword/page/pageSize、删除末页及关闭重开表单：直接使用04A，草稿/loading隔离、payload/计数/合法筛选不退化（Task3）。
4. 全量列表并发刷新/卸载、总览>10行、过滤无匹配及请求失败：旧成功统计不被晚请求覆盖，错误/旧数据与空成功不混淆，无N+1（Task1/2/4）。
5. 无空格长名称/ID/模型引用、两行摘要和Teleport菜单，390/768双主题及键盘：网格不溢出，菜单可见、主入口/操作可达、焦点恢复（Task1/5）。

## Task 1：公共卡片/网格与全量读取（UI04-A/B；T04-01/03/06）

**Files:** 新`agent-web/src/components/WebAgentResourceCard.vue`、`WebAgentResourceGrid.vue`、`src/composables/useLatestList.ts`及对应`tests/components/web-agent-resource-card.spec.ts`、`web-agent-resource-grid.spec.ts`、`tests/composables/use-latest-list.spec.ts`。

**Interfaces:** Card导出`ResourceCardAction {key:string;label:string;disabled?:boolean;loading?:boolean;danger?:boolean;hint?:string}`；props为`title:string;identityLabel:string;description?:string;primaryLabel:string;primaryDisabled?:boolean;primaryHint?:string;statusText?:string;statusType?:'success'|'warning'|'info'|'danger';actions?:ResourceCardAction[]`，emit `open:[]`及`action:[key:string]`，slots `icon`/`metadata`。没有API/Router依赖，展示图标默认首字；主入口按钮覆盖主体命中区，菜单独立层级。

Grid props `loading:boolean;error?:unknown;hasData:boolean;filtered:boolean;emptyMessage:string`，emit `retry:[]`，default slot放资源卡，create slot放原创建按钮/链接。保留旧卡时显示加载/错误状态，首次错误优先于空成功；`aria-busy`/status/alert明确。CSS auto-fill/minmax(min(100%,280px),1fr)、16px gap，局部token样式和两行摘要，响应式不固定列数。

`useLatestList<T>(api:()=>Promise<T[]>, options?:{immediate?:boolean})`返回`rows:Ref<T[]>;loading:Ref<boolean>;error:Ref<unknown>;refresh():Promise<void>`；默认immediate=true，私有generation/卸载保护，只缓存本hook最近成功数组，失败不toast。供全量页面使用，不更改全局useRequest或服务端分页hook。

- [x] RED：Card主体/Enter事件与菜单各action互斥，禁用/loading动作不派发，description缺失为空态而非系统提示；metadata/icon正常传递。Grid首次loading/error/空/无匹配/旧数据刷新错误各有独立状态，创建入口可访问。真实菜单焦点/几何由Task5验证，单元按规范stub EP边界。
- [x] RED：latest-list A/B乱序success/failure/finally、卸载不安装、保留最近成功rows并明确error、无重复toast。最小实现generation；Card采用EP dropdown/command，危险色/禁用/焦点token，不能手写第二套menu焦点平台。
- [x] `npm --prefix agent-web run test -- tests/components/web-agent-resource-card.spec.ts tests/components/web-agent-resource-grid.spec.ts tests/composables/use-latest-list.spec.ts --maxWorkers=2` GREEN，type-check exit0。提交`feat(web): add shared resource card surfaces`。

## Task 2：工作流卡片精简与创建入口（UI04-A/C；T04-01–04/06）

**Files:** 修改`src/views/workflow/WorkflowAppCard.vue`、`WorkflowListView.vue`、`tests/components/workflow-app-card.spec.ts`、`tests/workflow-list-view.spec.ts`。

**Interfaces:** WorkflowAppCard保留summary prop及design/logs/monitoring/api/execute/remove事件，消费Task1 Card/Grid/latest-list；页面保留WorkflowCreateInit及原new-design路由，不预先create/save。卡片高级信息小型EP dialog仅展示已返回workflow_id/entry_point，不增加详情API。

- [x] RED：标题/主体进design，主卡显示“工作流”身份、kind/status/version/node_count；原始ID/entry仅高级信息（无name时以ID回退标题）；两行description/空态；API/日志/监测/删除完整保留到菜单，task试运行现有弹窗、chat不发task。未返回的状态/版本明确未知，不编造v1已发布信息。
- [x] RED：名称/ID/description与kind本地组合筛选，刷新保留合法筛选；全量晚响应/失败不覆盖新列表；错误不同时声称暂无工作流。工具栏和网格创建卡共用原open，onCreated仍只进入workflow-new-design并携带原query，未提前保存。
- [x] 迁移到Task1组件并保留原confirm/execute路由/事件；高级信息不持有DSL，不新增发布/运行请求。`npm --prefix agent-web run test -- tests/components/workflow-app-card.spec.ts tests/workflow-list-view.spec.ts tests/components/workflow-create-dialog.spec.ts --maxWorkers=2` GREEN、type-check exit0；提交`feat(web): simplify workflow cards and entry actions`。

## Task 3：Agent分页卡片与原CRUD（UI04-A/C；T04-01–04/06）

**Files:** 新`src/views/agent/AgentAppCard.vue`、`tests/components/agent-app-card.spec.ts`；修改`src/views/agent/AgentList.vue`、`tests/components/agent-list.spec.ts`，必要扩展form-surfaces-cross-path测试；新`tests/views/application-pagination.spec.ts`。

**Interfaces:** AgentAppCard props `app:AgentAppRow;mode:'manage'|'overview';publishing?:boolean;primaryDisabled?:boolean;primaryHint?:string`，emit `open/edit/publish/remove:[]`；只投影数据与操作，不调用API。manage主体编辑、菜单发布/编辑/删除；overview仅主入口，无写菜单。显示“AgentApp”身份及引擎、App version；workflow pin=`workflow_version`（null显示未钉选），不混为App version或图当前version。Task4也消费此组件。

- [x] RED：原精确create/patch和deepagents/workflow切换、已发布提示/名称禁用、手输回填、提交身份及required回归保留；删除确认/取消不打开卡片，default菜单禁用含原因且handler不发DELETE。两卡发布同时pending各自保留loading直到所属请求完成，失败不发成功提示；后续仅共享refresh，不自动发布/升级pin。
- [x] RED：原keyword300ms防抖、卸载清timer、query改动page1；deferred A/B不回退、pageSize/refresh保留合法筛选，删除末页最后一项归一一次。主卡只显示已有模型/资源数量或workflow绑定pin、缺描述“暂无描述”，DOM/tooltip不包含system_prompt、凭据或工具输入；禁止新增引擎/状态服务端筛选。
- [x] AgentList改直接消费04A usePagination及Task1 Grid；现有表单保留且用hook.refresh替换tableRef.refresh。请求保留listAgentAppsPage投影与原选项加载，不额外取每个App详情。发布pending采用私有per-ID集合，避免A完成清B状态，不改变请求/payload/成功后刷新语义。菜单与主体各自可达，保留工具栏创建+刷新+搜索。
- [x] `npm --prefix agent-web run test -- tests/components/agent-app-card.spec.ts tests/components/agent-list.spec.ts tests/views/application-pagination.spec.ts tests/views/form-surfaces-cross-path.spec.ts --maxWorkers=2` GREEN，全量test/type-check/build exit0。提交`feat(web): migrate agent management to paged cards`。

## Task 4：只读总览与绑定目标（UI04-A/C；T04-01–03/05/06）

**Files:** 修改`src/views/agent/AgentAppOverview.vue`、`tests/components/agentapp-overview.spec.ts`；新`tests/views/application-card-navigation.spec.ts`。

**Interfaces:** 消费Task1 latest-list/Grid与Task3 AgentAppCard的overview模式。数据仍listAgentApps全量；单独listWorkflows全量核对绑定，Map只由已有summary派生。刷新App/目录各自有独立错误/代际，deepagents管理不因目录失败被禁用；没有总览POST/PATCH/DELETE。

- [x] RED：>10个App统计全量published/draft，总览keyword只过滤卡片不改统计、不走/apps/page；并发刷新乱序及卸载不改新rows/统计。无数据/无匹配/失败/刷新旧结果状态准确，刷新保留keyword。
- [x] RED：deepagents→/agent（无假选中参数）；workflow有效ID→现有workflow-design参数；App pin v2与summary v7同时存在仍在App卡显示pin v2，不假冒v2历史编排、不修改pin。空绑定、目标缺失给“前往Agent管理修正绑定”提示；目录失败给读取失败/重试，不能当目标不存在。同名App/workflow按ID区分，不猜其他目标。
- [x] 只读创建入口/网格卡仅链接/agent，卡片无发布/删除/edit写入口；每次总览刷新至多一个/apps和一个/workflows全量请求、零逐实体详情，无N+1。现有路由及认证守卫不改。
- [x] `npm --prefix agent-web run test -- tests/components/agentapp-overview.spec.ts tests/views/application-card-navigation.spec.ts tests/router.spec.ts --maxWorkers=2` GREEN，全量test/type-check/build exit0。提交`feat(web): route read-only app cards by binding identity`。

## Task 5：独立复核、七维验收与收口（UI04-D；T04-01–06）

**Files:** Spec04、共享README、前端README、新`docs/changelog/web-ui-redesign/spec-04-verification.md`；唯一账本/原始证据`evidence/spec-04/`。

**Interfaces:** 输出本阶段卡片/网格迁移规范供Spec05复用，04A已冻结协议不重写。没有后续资源页或画布布局实施。

- [x] 最终全量单次带V8覆盖，受影响核心逐模块行≥80，type-check/build exit0；API/payload/参数投影、认证/DSL/后端/依赖/路由范围审计。保留04A table/slot/Chat/权限/回收站/单页总览消费者回归；性能只冒烟请求计数/无N+1，不宣称生产负载SLO。
- [x] 使用专属loopback fake和浏览器验证三页×两主题×1440×900/1280×800/1920×1080/768×900/390×844共30组合：长名称/连续ID/模型引用、两行摘要、无溢出、创建卡/菜单边界。真实EP dropdown鼠标/键盘Enter/方向键/Tab/Escape、外部点击及焦点恢复；菜单删除确认/取消/发布pending不能主入口；新建工作流仍进入未保存页面。
- [x] 浏览器另检：Agent快速关键词/分页旧响应和删除归一；三个列表loading/空/无匹配/error重试与筛选保留；总览App pin≠图version、缺失/空绑定/目录失败反馈、deepagents与workflow正确导航；task试运行和chat不调用task；只fake无真实设备/LLM/DB。console/network留回执，控制台异常逐项解释。
- [x] 单次fresh-context完整Spec04 review，覆盖Task1–4及全部Review Focus/04A接口；重评级，Critical/Important集中一次TDD修复并重跑全量，Minor及Declined逐条记录裁决/成本，不重复派相同范围review。
- [x] **删除scratch前**持久保存/核对日志、任务映射、指纹、复核、裁决和浏览器证据；rdp-verification适用七维全PASS后同步原Spec/导航/报告/README，保留历史边界及未测事项。仅清理本轮owned页/视口/服务，保留evidence；本地提交`docs(web): verify application card delivery`，沿用保留当前分支，不push/merge。后续05–11仍未实施。

## 自检与批准门禁

UI04-A→Task1–4；B→Task1/3；C→Task2–4；D→Task5。T04-01→1–4，02→2/3/4，03→1–4，04→2/3，05→4，06→1–5。Task3/4共用AgentAppCard props/事件，Table与卡片共用已验收04A hook；全量hook与分页hook职责分开。五类Review Focus均有具体测试/浏览器归属。计划已自检，不派重复计划评审；当前仅准备，待用户同时审阅04A/04计划确认后依序实施。

批准记录：用户于2026-10-17明确“确认实施”，两份计划依04A→04顺序执行，沿用inline及阶段末尾一次独立复核，不再重复请求实施批准。


完成记录（2026-10-17）：Task1–4及Task5完成；04A前置已于98b1b8cb关闭，卡片最终代码cfd64254。唯一独立整段复核无重要/严重问题；一次集中浏览器TDD修复3项焦点回归，1667/179/type/build及9模块行100%通过。最终30布局+20菜单矩阵、分页/状态/绑定/创建/键盘实测完成。报告与唯一裁决见[Spec04验收](../../changelog/web-ui-redesign/spec-04-verification.md)，MinorM1明确保留，D1/D2由执行者完成；证据持久保存后仅清理本轮scratch/服务/页，证据仍本地ignored。


后续授权补修（2026-10-17）：用户在联合验证后明确“修复”M1。执行原Task4/5范围的小型修复：hook增加受generation/unmount保护的hasLoaded，统计首次成功前占位，刷新中/失败独立标记旧统计；新增3项RED→GREEN，1670/179、type-check/build、10模块行100%及双主题桌面/窄屏四组合实测通过。M1已关闭；原review/验收记录保持历史时点，当前结论见报告末节。仅本地当前分支，不重派整段review，不扩展API或兼容范围。
