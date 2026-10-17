# Web UI Spec06 提供商与模型界面 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. 沿用当前会话实施，阶段末尾一次fresh-context整段独立复核，不逐任务派代理。

**Goal:** 提供商接公共卡片和分页，模型管理/发现/回收站保留紧凑表格与原业务，并让弹窗、异步操作和确认始终归属正确目标。

**Architecture:** 新增薄ProviderResourceCard，ProviderList直接消费04A usePagination；模型与回收站继续拥有现有表格、表单和API，仅补局部请求/宿主身份及scroll/focus。原DTO与凭据、模型装配、软删/硬删语义不变。

**Tech Stack:** Vue3/TS strict、Element Plus、现有tokens/icons、Vitest/happy-dom/V8；不新增依赖。

**Spec:** [Spec06](../../changelog/web-ui-redesign/spec-06-provider-surfaces.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[前端规范](../../../agent-web/README.md)、03表单/04卡片/04A分页/05验收及AGENTS.md。

## Global Constraints

- 当前基线`workflow-reimp`/`256a67e8`，干净；workflow-config01–04/Web01–05+04A已完成。381源/测试/配置/依赖指纹匹配当前05复验：1728/186通过、type/build通过；本阶段新跑定向51/6通过3.00s。沿用inline、本地当前分支、无worktree、本地conventional commits；不push/merge/deploy。产品未上线，单一当前契约，无历史兼容/迁移。
- 生产改动为`agent-web/src/views/provider/`，以及用户2026-10-18明确批准的`agent-web/src/api/provider.ts`可选本地isCurrent转发；相关测试、规范/计划/验收文档随任务交付。不改backend/API路径参数payload/认证/request/provider解析/模型装配/router/依赖/共享Card/Grid/Table/FormDialog/usePagination。HTTP全部通过原API。
- **已确认范围（2026-10-17）：** 用户明确选择“按现有能力收口，不新增恢复”。T06-02及验收4已同步为现有查看详情、永久删除及原确认；不添加恢复按钮或后端接口。用户随后明确“开始实施”，四任务计划已批准；并要求再次核实已有回收站能力。
- 原接口`ProviderRowWithMeta {provider:ProviderRow;model_count:number;health:ProviderHealthSnapshot}`足够卡片；model_count统计enabled且non-deleted模型，文案为“已启用模型”，不当总模型数。0显示0、缺失显示未知，health UNKNOWN显示未探测，enabled与health分开；不逐provider读取详情/模型来拼卡片、不自动探活、不伪造时间。
- 主入口模型管理；菜单编辑/测试连接/软删除。disabled时测试disabled及可读原因，handler同样guard，其他操作不受影响；per-provider测试pending，捕获id/name/配置快照及请求token，编辑/软删或观察到配置变化/卸载使旧响应失效。结果沿原POST test→通知→刷新分页行健康，不新增持久健康缓存或改服务端探测语义。
- 分页直接消费`usePagination<T>({api,query})`的rows/total/page/pageSize/loading/error/setPage/setPageSize/refresh():Promise<void>。当前providers/page已交付keyword，补300ms服务端名称搜索并清卸载timer；只传page/pageSize/keyword。回收站继续GET deleted全量+paginateLocal本地keyword/type/分页，不向服务端伪传过滤，不改为卡片。
- 仅展示已有`api_key_masked`；编辑初始api_key为空，空白不传auth_config，非空才替换；创建非OLLAMA需要key，OLLAMA空key省略auth_config、enabled仍true。保留当前base_url表单必填与原type枚举/name编辑不可变。labels中文业务化，原精确create/patch和useFormSubmission身份守卫保留，不新增启用切换功能，不缓存/持久化明文。
- 模型name/model_id/ref互不替代；模型列表显示后端正式ref，不从model_id/显示名生成绑定。原model表单、context_size的0/null、enabled:false、extra_params未编辑时不额外提交保持。ANTHROPIC仍禁发现，原选择/串行批量创建payload与部分失败计数保持。
- 批量创建开始捕获providerName和targets，整批只写该provider；换目标/关闭后已开始批次仍依原串行流程属于原目标，不宣称关闭取消服务端调用，但不把旧列表、通知、created事件或finally安装到新周期。未点击创建就取消不发create。重复发起guard与每次发现清选择保留，不新建批量任务/运行状态机。
- 模型管理宿主关闭/换目标同步关闭编辑和发现；只关内层不清父models/滚动/数据。列表、发现和墓碑子表按目标+可见周期+generation/unmount保护success/error/finally，错误可识别且可重试；保留原props/emits/API，不在useRequest已写入后才判断过期。旧确认不允许转向新provider；硬删仍精确输入名称、hard=true与确认header，不能减少原确认。
- 原始日志、coverage、截图、指纹、唯一账本保存本地ignored `evidence/spec-06/`，不force-add、不删除既有evidence。先保存复核包/任务映射/裁决，再清本计划scratch，之后rdp-verification七维收口，最后finishing流程按既定保持本地分支。

## Review Focus

1. 名称相同但id/配置改变、两张卡同时探活、disabled被程序事件触发、旧失败晚到：pending/通知/刷新属于实际目标，不替换新实体健康或误开模型管理（Task1）。
2. masked值与真实用户输入完全分开，编辑空白/换type/零模型/UNKNOWN及长endpoint：不把masked当凭据提交、不将未知显示0或enabled当健康（Task1）。
3. 发现A慢→关闭/重开B、批量期间换provider/父关闭、较早请求finally：B不出现A结果/选择，后续批量仍只写已批准的原A，旧结果不清新pending；当前部分失败报告保留（Task2）。
4. 墓碑详情A→B及等待名称确认期间切目标、模型硬删成功/失败：不删B的同名模型，不让A结果关B，当前成功删除立即更新打开的子表且精确确认/header不变（Task3）。
5. 模型管理长表格→内层编辑/发现→Escape/关闭焦点、保留父数据；两主题390/768及桌面长endpoint/模型ref，页3最后一项软删、回收站筛选及失败重试（Task1–4）。

## Task 1：提供商卡片、真实分页及原凭据/探活（UI06-A/B；T06-01/02/03/05）

**Files:** 新`agent-web/src/views/provider/ProviderResourceCard.vue`、`agent-web/tests/components/provider-resource-card.spec.ts`、`agent-web/tests/fixtures/provider-surfaces.ts`；改`ProviderList.vue`和`tests/components/provider-list.spec.ts`。首轮不改provider.ts；集中补修按2026-10-18批准增加可选本地isCurrent，HTTP契约保持。

**Interfaces:** ProviderResourceCard props `{row:ProviderRowWithMeta;testing?:boolean}`，emits `models/edit/test/remove:[]`；消费04 Card/Grid及04A usePagination冻结接口。主models→现有ProviderModelDialog，三个菜单事件只进相应处理函数，stable key=provider.id。仅在所属页面内部管理probe身份，不作为公开DTO或存储。

- [x] RED：保留原18项API/payload/软删/disabled/未知健康/表单提交身份回归，仅改Table展示选择器。新增卡片元数据/模型数0及未知/健康独立/只masked；主模型管理与菜单不交叉。示例：`expect(card.text()).toContain('已启用模型：0'); expect(card.text()).toContain('未探测'); expect(submit).not.toHaveProperty('auth_config')`（编辑key空白）。新建非OLLAMA缺key不保存，OLLAMA空key仍成功；masked不回填form，不加请求字段。
- [x] RED：两卡pending独立、当前test成功后共享refresh、disabled handler不发请求、失败不留pending；旧test跨编辑/软删/同名新id/可见配置变更/卸载不通知或清新pending。不把分页离开当配置变化。keyword299ms不发/300ms发，卸载清timer。
- [x] 最小实现薄Card/Grid与共享分页，查询只用已有keyword；toolbar创建/刷新/回收站与网格创建卡。中文labels“名称/类型/接入地址/API密钥”，保留原表单控件及payload，不给短表单强增多层分区；创建缺凭据提示采用错误/警告语义。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/provider-resource-card.spec.ts tests/components/provider-list.spec.ts --maxWorkers=2`及`run type-check` exit0；提交`feat(web): migrate provider list to resource cards`。

## Task 2：模型管理、发现与嵌套弹窗（UI06-A/C；T06-03/04/05）

**Files:** 改`agent-web/src/views/provider/ProviderModelDialog.vue`、`ModelDiscoverDialog.vue`及现有`tests/components/provider-model-dialog.spec.ts`、`model-discover-dialog.spec.ts`。共享FormDialog不变。

**Interfaces:** ProviderModelDialog原props `{providerName:string;providerType?:ProviderType;modelValue:boolean}`、emit update:modelValue；ModelDiscoverDialog原props `{providerName:string;modelValue:boolean}`、emit update:modelValue/created 保持。`list/create/update/deleteProviderModel`和discoverProviderModels的HTTP契约/payload不变；集中补修按2026-10-18批准增加可选本地isCurrent。

- [x] RED：保留现有11项模型与8项发现用例（CRUD/取消/提交及列表归属等），补充ANTHROPIC入口、context_size=0/null、enabled:false、name/model_id/ref身份区分，以及模型列表失败error/retry不当无模型；A/B/关闭重开晚success/error/finally及卸载不装旧结果。内层关闭不重读父数据，宿主关闭/换名同时关闭两个子dialog。
- [x] RED：发现A慢→B较新/关闭重开、两次fetch乱序、晚失败不清B数据/选中/pending。`selection-change`只选当前结果，fetch开始按原规则清选择；取消不create。批量捕获A和targets后props切B，所有create仍`('A',{name:id,model_id:id,enabled:true})`，不向B写；旧batch完成不emit当前created/不通知新目标/不清新creating，当前全成功/全失败/部分失败原文案与created规则保持。
- [x] 最小实现局部generation/目标守卫，模型refresh catch可见error并retry；真实ref只读列、中文labels、保留表格与payload。外层有界960px且表格独立scroll，内层编辑/发现约560/720px并留下父标题/操作区的空间；用provider专属class/scoped样式约束尺寸/位置，保留03 footer/body行为。禁止修改共享表单/全局CSS以影响其他模块；成熟EP焦点栈/Escape沿用。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/provider-model-dialog.spec.ts tests/components/model-discover-dialog.spec.ts tests/views/form-surfaces-cross-path.spec.ts --maxWorkers=2`及`run type-check` exit0；提交`feat(web): refine provider model dialog surfaces`。

## Task 3：回收站与墓碑详情（UI06-A/C；T06-02/04/05）

**Files:** 改`agent-web/src/views/provider/ProviderTrashList.vue`、`ProviderTrashDetailDialog.vue`、现有`tests/components/provider-trash-list.spec.ts`；新`tests/components/provider-trash-detail-dialog.spec.ts`。

**Interfaces:** TrashDetail原props `{modelValue:boolean;provider:DeletedProviderRow|null}`、emits update:modelValue/hard-deleted保持；继续Table+paginateLocal和既有API。按用户确认仅保留现有查看详情和永久删除流程，不实现restore。

- [x] RED：保留10项列表/本地keyword/type/25模型不切片/脱敏和精确确认测试；补永久删除取消、错名、404/422/500失败不移除或成功提示，原hard query/header投影保持。目标name在确认前捕获，确认期间切provider/关闭/卸载不发往新目标；当前target合法确认仍只删除其目标。
- [x] RED：详情可见切A→B（不只watch visible）、关后重开与迟到子列表/后续检查不装A数据或关B；当前模型硬删成功刷新本详情模型表，失败保留原表；父provider硬删成功仍关闭其所属详情并刷新外表，模型硬删不误关provider。筛选/翻页后的刷新仍用当前query。
- [x] 最小实现原紧凑墓碑表格、可换行toolbar、中文labels与有界详情/子表scroll。Table api稳定，详情key包含目标id与可见周期，清理只影响当前实例；每次确认/写请求捕获目标并验证周期。保留原确认数量与exact-name validator，不新增恢复按钮或额外确认层。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/provider-trash-list.spec.ts tests/components/provider-trash-detail-dialog.spec.ts --maxWorkers=2`及`run type-check` exit0；提交`feat(web): refine provider trash surfaces`。

## Task 4：联合验收、整段复核与文档收口（UI06-D；T06-01–05）

**Files:** 新`agent-web/tests/views/provider-pagination.spec.ts`、`provider-request-ownership.spec.ts`及`tests/provider-api-context.spec.ts`；更新本Spec、共享README/前端README、计划，新增`docs/changelog/web-ui-redesign/spec-06-verification.md`。唯一账本与原始证据`evidence/spec-06/`。

**Interfaces:** Task1卡片→原模型dialog、Task2原created→所属模型refresh、Task3原hard-deleted→当前回收站refresh，事件及DTO不扩展。后续07–11不实施。

- [x] 参数化真实ProviderList+API投影验证21条末页唯一项软删page3→2有界补读、keyword300ms+A/B晚响应、size20/刷新保query、loading/empty/no-match/error/retry、零自动test/详情/模型N+1；回收站本地分页与硬删headers原测试仍在。普通模型列表与批量不转卡片。
- [x] 最终全量Vitest一次带V8及耗时/JSON报告，所有本轮触及业务核心逐模块行≥80%，type-check/build exit0；按受影响失败/修复才重跑门禁。审计backend/request/auth/router/解析装配/依赖无修改；API仅批准的本地isCurrent转发。单元测试TCP/fetch guard隔离真实网络/模型；性能只报告有界补读/无N+1/时长，不声明生产SLO。
- [x] 专属loopback fake：活跃卡片与回收站两页×两主题×1440×900/1280×800/1920×1080/768×900/390×844共20布局，活跃菜单10组合；额外两主题390/768及桌面模型管理→编辑/发现、长表格/多模型/endpoint/ref、滚动/选中/hover/disabled/0/UNKNOWN、Tab/Enter/方向键/Escape逐层关闭、内层关闭焦点回原父按钮且父数据保留、软删取消及硬删输入错名/取消/错误。模型fetch/create及测试connection均fake，不调用真实上游/凭据/LLM/数据库或删除真实数据；记录实际.el-dialog边界、console/network，不能只量overlay或把零面板当通过。
- [x] 一次fresh-context整段最终代码复核覆盖完整变更及五项Review Focus，Critical/Important按真实影响分级后集中一轮TDD修复+全量门禁；无二次同范围review。全部Declined逐项裁决及成本、Minor延期逐项保存并在最终答复完整列出；轮次耗尽不降级阻断项。
- [x] **清scratch前**持久保存可读命令/退出码、任务映射、复核包/裁决、源/测试/配置/依赖指纹及浏览器截图。随后rdp-verification逐项验收七维；所有必需PASS或有依据N/A后同步Spec/README/报告/计划真实状态。只清本计划owned页/视口/主题/服务/scratch，evidence保留忽略；提交`docs(web): verify provider surface delivery`，最后finishing按既定保持当前分支，不push/merge。

## 自检与批准

覆盖UI06-A→Task1/2/3、B→1、C→2/3、D→4，T06-01→1/4、02→1/3/4、03→1/2/4、04→2/3/4、05→1–4。Card主models与原dialog消费者一致；模型created及trash hard-deleted签名未变；所有共用接口复用03/04/04A，无新资源契约。五类Review Focus各有拥有者与对应回归。预算2–3人天的既有领域展示及身份修正，无新provider服务或运行状态机。

**当前：四任务已完成实施与验收，见Spec06验证报告。** 再核实确认已有软删除、墓碑列表/详情/模型与永久删除；无恢复端点。后端同名创建自动清墓碑，页面旧提示随Task1纠正。沿用inline/当前分支/无worktree/末尾一次整段复核。


## 整段复核与最终关闭（2026-10-18）

一次fresh-context复核发现0 Critical、2 Important、0 Minor，按计划集中一轮修复。选择错位修复`8311d5c6`，RED→GREEN15项，当前改选不改变执行中targets快照。用户明确批准API包装可选isCurrent扩展后，旧HTTP错误归属修复`20596746`；真实Axios/interceptor10项RED9失败/1通过→GREEN10通过，另4项API边界契约锁定原字段和确认头。

最终受验代码`256a67e8..20596746`，1787项/191文件、type-check/build、7模块逐模块行97.2%–100%通过。首次补修API行79.72%未达到80，补充契约测试后重跑最终全量通过，未以旧结果冒充新证据。20页面/10菜单/6嵌套/6墓碑详情及两项补修真实浏览器通过；回调补修无CSS/布局结构变化，原几何证据继续适用。无第二次同范围review。

全部Declined及成本：恢复按用户排除，无undelete入口但现有查看/永久删除保留；未观察的跨客户端同名删除重建仍依当前name写接口，缺少实体版本前置条件不能保证隐藏并发下后续写入仍指向旧实体。无延期Minor。完整复核、账本、源/测试/环境指纹、命令和截图保存在本地ignored evidence/spec-06/，先持久保存后清本计划scratch及owned服务/页，主题/视口恢复；rdp-verification七维报告PASS。按既定保留当前分支、本地提交，不push/merge。


## 复验后追加修复（2026-10-18）

用户再次验证发现一项新的同周期刷新P2，并明确“修复”。原整段复核的两项结论保留；本轮仅针对新问题复核，不重复整段review或改变四任务范围。

- [x] `ProviderTrashDetailDialog.modelApi`增加独立读取序号，与原宿主可见周期组合；读取刷新不使已开始的永久删除owner失效，HTTP接口、精确名称确认、headers、request.ts和后端不变。
- [x] 永久回归增加同一详情连续删除两个模型、后发刷新成功后旧500/401到达的两项真实拦截器测试。RED2failed/10passed；GREEN相关38/3通过。断言旧错误不弹提示、不refresh/clear/reset/router，较新列表保留。
- [x] 补修后全量1789项/191文件、type-check8.08s/build10.96s、七模块行97.2%–100%通过；最慢1.473s。证据为本地ignored `overlap-fix-*`、`coverage-overlap-fix/`及`vitest-overlap-fix.json`，原证据不覆盖。388份指纹仅本次两个文件变化，浏览器几何证据复用于未变模板/样式，未新跑浏览器。

补修提交`67c58963`；针对性独立复核0 Critical/Important/Minor。[验证报告](../../changelog/web-ui-redesign/spec-06-verification.md)与唯一账本已同步。两个范围裁决保持，沿用当前分支本地提交，无worktree、不推送合并。
