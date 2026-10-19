# Web UI Spec11 观测页面与全站验收实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 沿用当前会话实施、当前本地分支；完成后一次fresh-context完整增量复核，不重复已关闭的前置整段review。

**Goal:** 统一日志、监测、访问API及保留管理明细的呈现，保护真实数据来源与异步身份，并完成本轮全站黄金路径、双主题和性能比较。

**Architecture:** 继续由现有日志/监测composable各自拥有页面请求，增加generation/AbortController，不修改通用useRequest。日志详情复用09的WorkflowRunTracePanel/useWorkflowRunAudit；API页只生成正式定义的占位示例。保留明细使用既有表格/表单及token，不改成资源卡片。

**Tech Stack:** 现有Vue3/TypeScript/Vite、Element Plus、Vue Flow、ECharts、Vitest；无新增依赖或全局状态框架。

**Spec:** [Spec11](../../changelog/web-ui-redesign/spec-11-observability-validation.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[前端规范](../../../agent-web/README.md)；前置04A、04–10（含09A）及workflow-config-redesign01–04沿已关闭记录。

## 全局约束与基线

- 本地`workflow-reimp/8fc73d14`，准备前干净，无worktree。用户已于2026-10-19确认本计划，当前会话按任务实施。
- 最新Spec10复验同HEAD：1971项/212文件、type-check/build通过；本轮423份源/测试/配置/依赖指纹已保存，新跑观测/保留页面等128项/12文件通过。原始输出、命令退出码、唯一账本位于ignored `evidence/spec-11/`。
- 产品尚未上线，采用一套当前schema2契约；不增加历史解释器、迁移或旧契约验收。用户草稿、audit、App pin、版本摘要和任务补读仍是产品能力。
- 无新增后端代码或HTTP端点、query/body字段、权限、认证、router及依赖改动。仅允许两个既有前端包装增加可选本地signal；其不进入HTTP参数，继续经过原request层。通用useRequest及已通过的09审计owner不重写。
- 样式、面板、主题、搜索、复制不得写DSL、dirty、undo、status或App pin，不额外保存/运行；SSE补读不表述为执行恢复。Task跑当前已保存定义，Chat经已发布App pin，回收站不新增恢复。
- 统计直接使用后端UTC自然日labels/四列/totals；token_cost显示Token消耗，人均调用使用服务端totals，不能对每日distinct或平均值再求和。
- 单测用TCP/fetch guard，零真实网络/LLM/DB。浏览器只用自有loopback fake与合成数据；不触碰现有真实服务或用户凭据。
- 先保存同机/同浏览器/同合成fixture的变更前性能基线，再修改产品代码。真实中文IME、内存/监听观察无法取得时明确NOT_RUN/BLOCKED；不得以合成CompositionEvent或截图替代，并不得把仍缺必需项的总体验收标完整。
- 任务证据/复核裁决先归档再清理本任务临时资源，回rdp-imp/rdp-verification收口后才做分支交付。本地commit按任务进行，不push/merge/deploy；evidence不进Git、不删除。

## Review Focus

1. 日志A工作流/筛选/页→B→A、选中同名run、刷新错误或卸载后旧500/401/finally到达：列表、详情、页码、通知及认证重放必须属于当前请求；输入尚未应用的关键词不能冒充已查询条件（Task1）。
2. 7/30天与workflow并发切换、当前范围刷新失败、零运行但有UTC补零labels：不显示别的窗口/工作流数据，不把每日distinct相加；主题切换保留图表实例、输入与统计请求数（Task2）。
3. 正式字段名含单引号、反引号、换行、Unicode及原型名，workflow ID需URL编码，object有必填子字段，定义读取失败/切ID/复制迟到：占位示例可复制且shell边界安全，不能使用default/token/config值或提示成新目标复制成功（Task3）。
4. 保留列表长字段/窄表格、配置Bundle选择/预览/重新选择、嵌套模型与危险确认、聊天审批尚未处理时切主题：呈现不能丢选择、扩大操作或绕过原预览/确认（Task4/5）。
5. 100节点含Loop/条件/子流、长审计、多轮与片段操作，窄屏切页/面板及中文组合输入：无新请求/监听增长，文档与实例身份保持，焦点不落入隐藏区域；性能必须和变更前同机数据比较（Task5）。

## Task 1：日志列表归属与页面（UI11-A/B，T11-01/05）

**Files:** 改`agent-web/src/composables/useWorkflowRuns.ts`、`src/views/workflow/WorkflowLogsView.vue`、`src/api/workflow.ts`；扩展`tests/composables/use-workflow-runs.spec.ts`、`tests/views/workflow-logs-view.spec.ts`、`tests/api/workflow.spec.ts`；新增`tests/views/workflow-observation-request-ownership.spec.ts`。复用TracePanel及其测试。

**Interfaces:** 保留`useWorkflowRuns(workflowId:()=>string,options:UseWorkflowRunsOptions={})`与原返回方法/类型，新增`hasAppliedFilters:ComputedRef<boolean>`，仅由本次请求快照推导；`listWorkflowRuns(workflowId:string,query:WorkflowRunListQuery={},signal?:AbortSignal):Promise<PageResult<WorkflowRunSummary>>`。pageSize仍20，status/q/start_time/end_time原映射不变。

- [x] 先建立自有fake、保存当前build和fixture指纹，采集约100节点图、默认页大小卡片、150项长审计对象的变更前交互/请求/监听及可用内存指标；同时检查本机原生中文输入法可测性。Expected：保存真实baseline或明确缺项；没有此基线不开始产品修改。
- [x] RED：`isolates_workflow_filter_page_and_late_errors`断言A→B→A/页2与页3交错/卸载后旧成功、失败、finally均不能安装；换ID同步清空旧行和selectedRunId，迟到结果不触发新ID详情。真实Axios旧500/401不toast、不refresh token、不导航；signal只在本地config。`distinguishes_applied_empty_from_unsubmitted_search_and_error`覆盖无筛选空列表、已应用无匹配、初始错误及刷新错误；未按筛选的输入文本不改变空态口径。
- [x] Run相关新旧测试，Expected：有效FAIL来自缺少归属/空态区分；最小实现每请求generation/AbortController、同目标pending合并、dispose及换ID失效。ID重用只由owner触发一次当前读取，去掉view重复watch；初始仍挂载读取一次，改筛选回第一页，原当前页选择存在则保留、不在则首行。
- [x] 统一紧凑筛选条、app-btn/control边界、列表与右侧详情容器、长run/error换行和窄屏叠放。`!loading&&!error`才显示真实空态，失败显式重试；不安装snapshot、不新增审计源/可见范围。
- [x] Run日志owner/view/API/real request/TracePanel相关测试及type-check。Expected：全部PASS，只有显式筛选/翻页/刷新请求，旧响应没有新副作用。归档RED/GREEN及裁决后commit `feat(web): isolate and unify workflow run logs`。

## Task 2：监测归属与稳定主题（UI11-A/B，T11-02/05）

**Files:** 改`src/composables/useWorkflowMonitoring.ts`、`src/views/workflow/WorkflowMonitoringView.vue`、`src/api/workflow.ts`；扩展对应composable/view/API测试及Task1的observation ownership测试；复用`src/components/EChartCard.vue`及其测试，只有实际呈现缺口才改其样式。

**Interfaces:** 保留`useWorkflowMonitoring(workflowId:()=>string):UseWorkflowMonitoringReturn`和7/30枚举、load/setRange返回`Promise<WorkflowStatistics|null>`；`getWorkflowStatistics(workflowId:string,days=7,signal?:AbortSignal):Promise<WorkflowStatistics>`，HTTP仍只有days。换workflow保留用户已选days，但同步撤销前一身份数据；owner负责身份变化读取一次，移除view重复watch。

- [x] RED：`isolates_statistics_identity_and_range`覆盖A→B→A、7→30→7交错、卸载、旧500/401及finally；旧数据不能标成当前窗口。`preserves_server_utc_totals_and_same_target_refresh`使用每日users=[2,1]但totals.users=2、人均totals=1.5，断言原值，不重新聚合；同目标刷新失败可保留本目标结果并明确失败，换目标失败不留旧数据。
- [x] RED/既有断言增强：`theme_switch_preserves_four_chart_instances_and_request_count`真实监测view+主题+mock ECharts；切主题仅setOption，init4/dispose0、resize监听4，统计GET不增加，卸载dispose4且listener对称清理；全零但labels补齐显示空态。Expected：新归属测试FAIL；既有主题行为若已PASS则保留证明，不破坏源码制造RED。
- [x] 最小实现目标快照/generation/AbortController与去重，保留服务端列及totals。统一时间筛选、四指标卡、UTC提示、loading/error/retry/empty及窄屏grid；同目标失败展示明确，避免错误分支卸载已存在图表，主题不重新请求或重建。
- [x] Run监测/API/ownership/EChartCard测试及type-check。Expected：PASS、无货币格式、范围切换次数正确；归档后commit `feat(web): unify target-scoped workflow monitoring`。

## Task 3：正式契约占位示例与复制（UI11-A/B，T11-03/05）

**Files:** 新`src/workflow/apiExamples.ts`、`tests/workflow/api-examples.spec.ts`；改`src/views/workflow/WorkflowApiView.vue`及`tests/views/workflow-api-view.spec.ts`，扩展Task1真实request测试。

**Interfaces:** `WorkflowApiExample {key:'task'|'stream'|'publish';title:string;code:string}`；`buildWorkflowApiExamples(definition:WorkflowDefinitionV2DTO):WorkflowApiExample[]`仅投影正式inputs类型及object.fields，生成schema占位值；task三例、chat仅发布例。使用字面`$BASE_URL`/`$TOKEN`占位，BASE_URL为服务origin、不含`/api/v1`；URL编码workflow ID，JSON通过单引号shell安全转义，不执行示例。复制函数归属当前definition/workflow/generation，失败保留可手动选择的pre；不写storage、不读取authStorage。

- [x] RED：`examples_use_only_declared_placeholders_and_safe_shell_boundaries`覆盖单引号/反引号/换行/Unicode/`__proto__`字段名、编码路径、嵌套object必填字段、str/int/float/bool/json/list；放入敏感default/config/secrets sentinel，断言code没有它们或真实凭据。保留当前task saved/Chat App pin/409、发布只固定快照及SSE补读语义断言。
- [x] RED：`copies_exact_visible_example_and_discards_stale_feedback`覆盖copy成功/失败、切ID与迟到clipboard结果；成功复制文本必须等于当前pre，失败提示可手动复制。`aborts_definition_reads_on_identity_change_and_unmount`覆盖读取失败/重试、同ID重新读失败不提供不确定旧示例、旧401不产生新目标通知。getWorkflow沿已存在第三参signal，无新HTTP字段。
- [x] 实现纯helper及共享代码容器/复制按钮，定义请求使用generation+AbortController；加载/失败时禁用或隐藏不确定示例，API页本身不发执行/发布请求。输入契约保留字段名、类型、必填与说明；nested object示例只依据正式fields，不读default。
- [x] Run API view/纯helper/真实request/API现有测试及type-check。Expected：PASS，复制全程没有新增API调用；归档后commit `feat(web): provide safe copyable workflow API examples`。

## Task 4：保留明细与管理入口（UI11-A/B，T11-04/05）

**Files:** 主要改`src/views/bundle/BundleImportExport.vue`，新`tests/components/bundle-import-export.spec.ts`；必要的局部呈现修正限`src/views/settings/PermissionGroupList.vue`、`src/views/provider/ProviderTrashList.vue`、`ProviderTrashDetailDialog.vue`、`ProviderModelDialog.vue`。扩展对应既有测试及`tests/views/observability-retained-surfaces.spec.ts`；路由、Chat/HIL、认证流程不改。

**Interfaces:** 保留Bundle的getBundleCatalog/exportBundle/previewBundleImport/importBundle原签名、selection及文件内容，保留权限组CRUD/tool_names及提供商详情/硬删确认。页面继续批量列表和现有分区表单，无新增restore/credential/token/审批能力；本任务不产出新跨任务API。

- [x] 先做characterization：Bundle五类目录、全选/部分导出、文件→预览→只选create→显式导入、skip禁用、重选与结果、原始bundle+selection逐字保留；Expected：原行为通过并记录当前没有专用Bundle组件测试，不能冒称这些是新行为RED。新呈现/入口缺口用RED覆盖，异步预览若暴露真实身份缺陷，先复现再最小修复，不能通过删验收点消除。
- [x] 检查保留页面在长名字、空列表、错误、390px下的局部滚动；Bundle接page-view标题/content-card与app-btn，控制边界及表格密度沿01/03。已符合的权限组/提供商明细不为统一而重写，必要样式限scoped。
- [x] `retained_routes_and_confirmations_preserve_payloads`验证配置迁移/权限组/回收站/模型路由入口及认证、原预览/危险确认/批量选择；Chat及登录注册只跑主题/共用壳回归，保留HIL流与pin。Expected：无新生产业务请求/新增能力，原payload仍逐字段一致。
- [x] Run新Bundle/retained与原permission/provider/Chat/router/theme测试及type-check。Expected：PASS；归档后commit `style(web): align retained management detail surfaces`。

## Task 5：全站黄金路径、性能、复核与收口（UI11-C/D，T11-05及最终矩阵）

**Files:** 更新原Spec11、目录README、frontend README、本计划；新增`docs/changelog/web-ui-redesign/spec-11-verification.md`。必要跨路径回归新`tests/views/web-ui-golden-paths.spec.ts`；原始命令、失败、截图、前后性能、复核、fingerprint只在ignored evidence。

- [ ] 对原§4的11条矩阵逐行核对实现/测试/真实浏览器：主题→资源弹窗→刷新；卡→编排/API/日志/监测；LLM/HTTP/Python→output保存运行；精确pin/Loop/条件；文本/JSON错稿恢复与issue；拖拽/连线/删除/片段undo/redo；Task断线补读到追踪/变量；Chat会话流与HIL；多轮/子流实例；摘要/监测/日志；权限/迁移/回收站。前置截图不能代替当前黄金路径；fake需覆盖实际API/SSE DTO，不接真实模型。Expected：每行明确PASS/FAIL/BLOCKED/NOT_RUN及路径证据，不伪造全state或旧schema兼容。
- [ ] 本轮两主题各1440×900、1280×800、1920×1080、768工作台与390资源表单；记录实际canvas和面板尺寸、表单scroll、菜单键盘/焦点、真实IME（若不可用如实标未验证）、长图/多实例、console/network。所有确认/审批测试只操作自有fake。主题、复制、查看不增加请求/监听；Task隐藏仍接收，导航沿原dirty/auth守卫。Expected：必需场景无丢值/串身份/横向页面溢出或隐藏焦点。
- [ ] 使用Task1保存的同机同浏览器同fixture基线，比对100节点图、默认页卡片和长返回对象；重复20次主题/面板/选择/路由回环，记录交互耗时、请求数、图表/监听对称清理和可取得的内存采样。无新请求/持续增长；有明显卡顿或增长先复现定位并修正，不能凭单测耗时宣称浏览器性能通过。
- [x] 完成实现后一次fresh-context完整Spec11增量review，携带本计划五项Review Focus及账本裁决；由执行器按影响重评级，一次集中TDD修复Critical/Important，Minor如实延期记录，不无故重派复核。Expected：阻断清零；明确处理reviewer未判定项，不能将其默认为通过。
- [x] 最终一次全量`npm --prefix agent-web run test -- --coverage --coverage.provider=v8 --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json --coverage.reportsDirectory=../docs/changelog/web-ui-redesign/evidence/spec-11/coverage --reporter=default --reporter=json --outputFile=../docs/changelog/web-ui-redesign/evidence/spec-11/tests.json --maxWorkers=2`，再type-check/build及diff范围/依赖检查。Expected：全部零失败；触及生产模块行≥80%，函数/分支及缺失行单列；慢单项>5s查因。没有Python/后端修改，相关运行时导入/数据库迁移有依据N/A。
- [x] 删除自有临时workspace前先归档任务映射、真实命令退出码、失败、复核/裁决、环境与实际脏快照指纹；读rdp-imp acceptance并按rdp-verification七维核对T11-01..05/UI11-A..D/矩阵11行。Expected：必需项全部PASS或有依据N/A才完整关闭；环境不足和未测项保留，未通过不改文档迎合代码。
- [ ] 同步原spec/导航/frontend规范/验收报告；01–11状态一致并标出范围外与人工限制。恢复主题/视口/剪贴板，仅关自建tab/经PID核对的服务，evidence保留。本地commit `docs(web): close observability and full-site acceptance`，不push/merge/deploy。

## 任务依赖、自检与执行交接

Task1/2共享workflow API包装与真实request回归，Task3也扩展同一回归；按序实施，不并行改共享文件。三类页面各自拥有读取，Task4不引入第二套文档/运行owner；Task5只消费前四项与前置产品链路。Task1基线先于所有生产修改。

映射：UI11-A→1/2/3/4，B→1/2/3/4，C/D→5；T11-01→1，02→2，03→3，04→4/5，05→所有任务；§4前10行→5+1/2/3，最后1行→4/5。所有新行为有RED→GREEN；原样保留能力先characterization再回归，不制造RED。

已自检原条目覆盖、输入输出签名、五项Review Focus及最终矩阵，无新的后端/产品语义待决。沿用已有当前会话执行及最后一次独立复核选择。本计划已于2026-10-19获用户确认，当前会话开始执行；确认前仅进行了探索和准备。

## 当前执行结果（2026-10-19）

Task1–4完成，提交358bf9ea/088c9b8a/50de3923/ea90e181；完整增量复核后R11-01集中修复219691f7，最终2009项/216文件、types/build和模块行门槛通过。Task5完成自动门禁、独立复核、部分完整浏览器黄金路径与同机耗时比较，剩余原生IME、持续heap/监听、完整键盘焦点/路由回环等保持BLOCKED/NOT_RUN，未达全部Expected，不标Task5完成。

裁决：不新增重复的umbrella测试来镜像已覆盖业务；当前216文件中的真实flow、request、router、SSE与组件用例结合本轮浏览器逐行映射，缺实测项明确保留。文档按真实状态收口，提交采用`docs(web): record observability acceptance and remaining checks`，而非宣称完整关闭。详见[验收记录](../../changelog/web-ui-redesign/spec-11-verification.md)。

## 2026-10-20 Task5 补修

用户复验后要求修复，沿原Task5执行，不重新审批已有计划或重复整段review。实际补测复现资源卡片第二项Escape关闭丢焦点；一处capture修改+一个保持EP self边界的回归用例RED→GREEN，`cb5f232f`，一次聚焦复核0问题。82项定向与2010项全量、types/build通过，9生产模块行100%。本轮补齐4组菜单、4组弹窗Tab/焦点、双主题overlay隐藏焦点、高级JSON焦点、20次SPA回环（DOM648/预期GET固定7）、墓碑三处名称验证取消链。没有DELETE或剪贴板操作；既有API复制代码未变，沿用有效原证据。

Chrome不是契约要求，只是曾尝试的原生工具备选；调用超时后使用IAB完成可行场景，不能用脚本注入或其他自动化绕过工具限制。仍缺原生IME和持续heap/监听两项必需实测，Task5/UI11-C保持未完成。文档只同步真实进展，不降低门槛；原19日未测项由[最新报告§6](../../changelog/web-ui-redesign/spec-11-verification.md#6-2026-10-20-修复与补验)逐项更新。
