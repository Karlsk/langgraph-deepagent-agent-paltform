# Web UI Spec05 MCP、技能与子代理卡片 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 沿用当前会话实施；阶段末尾一次fresh-context整段独立复核，不逐任务派代理。

**Goal:** 三类资源使用已验收卡片/分页和分区表单，原有CRUD、探活/工具调用、技能生成/同步、子代理测试/追踪入口保持可用且不串目标。

**Architecture:** 三个薄资源卡包装Spec04 Card；各页面直接消费04A usePagination，继续拥有原API、表单及辅助dialog。仅为既有异步流程补请求身份/目标/草稿守卫，不改全局useRequest或建立新的运行状态机。

**Tech Stack:** Vue3/TS strict、Element Plus、现有token与图标包、Vitest/happy-dom/V8；不加依赖。

**Spec:** [Spec05](../../changelog/web-ui-redesign/spec-05-resource-cards.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[04验收及补修](../../changelog/web-ui-redesign/spec-04-verification.md)、[04A](../../changelog/web-ui-redesign/spec-04a-pagination.md)、AGENTS.md及agent-web/README.md。

## Global Constraints

- 基线`workflow-reimp`/`ca11b77a`，干净；前置workflow-config01–04及Web01–04/04A已验收，04统计M1已关闭。继续本地当前分支、无worktree，本地conventional commits，不push/merge/deploy。产品未上线，单一当前契约，无历史兼容/迁移层。
- 生产改动只在agent-web；不改后端、API路径/参数/payload、认证、DSL、路由、依赖或持久化。所有HTTP走现有API/request。现有useFormSubmission及原精确create/patch、diff、required、未知合法值、零值/null/数组语义保留。
- 直接使用`usePagination<T>({api,query?,...})`的rows/total/page/pageSize/loading/error/setPage/setPageSize/refresh():Promise<void>；三页服务端分页，不本地过滤冒充全量。MCP/技能保留keyword300ms防抖；子代理补同样搜索框，调用已有keyword投影，卸载均清timer。删除成功调用同一refresh归一，错误不当空成功。
- Card/Grid使用已验收props/slots/events与原生主按钮、成熟dropdown焦点/Escape处理；各页保留工具栏创建/搜索/刷新及网格创建卡。不抽象通用资源配置引擎，不重写Table或共享分页。图标从现有Element Plus图标包选择，不下载资产。
- MCP卡展示description、transport、enabled及独立health。列表DTO无tool_count；仅复用主动测试本就返回的工具数组作为最近探测数量，未读取显示“工具数未读取”，成功空数组显示0；不额外自动探活/N+1，不展示command/args/env/url/header敏感值。
- MCP健康/数量按稳定name与content_hash关联；普通分页/同配置刷新保留，编辑成功/删除/配置hash变化失效。探活per-name pending和请求身份隔离，旧探活不能覆盖新配置/同名重建或清其他操作loading；错误仍沿现有504超时/422配置错误/其他不可达，不由enabled推断健康。
- 技能卡只用SkillRow元数据，不取正文填列表；主入口编辑，菜单查看正文/编辑/生成正文/同步/删除。“生成正文”复用打开原编辑表单再进入既有生成弹窗，不自动提交；生成成功仍回填草稿，不新增生成策略/接受状态机。取消、换目标、卸载、用户修改正文后旧结果不得覆盖草稿。
- 子代理主入口编辑，菜单测试/历史/编辑/删除。摘要用description，模型及绑定数用现有字段，不用system_prompt。展示区分skill_names=null继承与[]=0；提交保留当前实现（表单空skill_names/allowed_tools→null、MCP空数组→[]、max_turns用显式null/undefined判断，0不被truthiness改写），不借卡片修改继承/清空契约。
- 辅助dialog保留现有props/emits/API与报告、JSON入参/schema校验、trace字段/样例语义；目标+可见周期+generation/unmount同时保护success/error/finally。不能仅在useRequest.execute后检查身份而让其data/loading先被旧请求安装；需要时只在该dialog内部用受保护状态替换，不改全局hook。关闭不宣称取消已发服务端调用。
- 原有stdio manifests预览/直接同步、技能磁盘刷新、目录预览→应用/结果及确认文案保持；不增加额外审批。原始证据/唯一账本为本地ignored `evidence/spec-05/`，只小日志/截图/指纹，不复制整个源码，不force-add或删除既有evidence。

## Review Focus

1. A/B不同实体、同名配置改动、删除重建及探活乱序：健康/工具数量与pending属于实际name/hash，不把enabled当成功；菜单探活不误开编辑（Task1）。
2. MCP工具目录/调用切server/tool、关闭重开、schema零/false/default与晚错误：不显示另一目标结果、不误发工具，不改JSON校验语义（Task1）。
3. 技能正文/生成A慢、取消重开B、加载期间手写、生成期间父草稿变化：最新目标与手写正文保留，报告同步保留预览/结果身份（Task2）。
4. 子代理null/[]/0/未知模型与工具名、测试或历史切目标/详情同traceId不同agent：原payload和新卡片绑定信息准确，旧请求不清新loading/串trace（Task3）。
5. 三页快速keyword/page/pageSize、末页删除、长名称/长模型/空态与500重试、390/768两主题、嵌套弹窗关闭：分页筛选、菜单几何、表单滚动和焦点可用（Task1–4）。

## Task 1：MCP卡片、分页与探活/工具身份（UI05-A/B；T05-01/02/03/06）

**Files:** 新`agent-web/src/views/mcp/McpResourceCard.vue`及`tests/components/mcp-resource-card.spec.ts`；修改`McpList.vue`、`McpServerToolsDialog.vue`、`McpServerToolCallDialog.vue`及已有三个对应components测试（全部位于各自views/mcp和tests/components）。

**Interfaces:** McpResourceCard props `{server:McpServerRow;health?:McpHealthView;testing?:boolean}`，导出`McpHealthView {status:'up'|'down'|'timeout'|'unknown';message:string;toolCount?:number}`，emit `edit/tools/test/remove:[]`；primary编辑，menu四动作。Page缓存hash/request token为私有实现，不进入API/卡片展示。工具dialog对外接口不变。

- [x] RED：迁移原13项测试的Table选择器到真实卡片，保留payload/diff/transport/env/header/manifests/confirm断言；新增卡片安全摘要、enabled与health独立、未知数量/成功0、两卡探活及晚请求跨编辑/删除/hash变化、取消不触发编辑。期望示例：`expect(card.text()).toContain('未探测'); expect(card.text()).toContain('工具数未读取'); expect(card.text()).not.toContain('SECRET_MARKER')`；探测空工具后`expect(card.text()).toContain('0 工具')`。
- [x] RED：ToolsDialog A→B/关后重开及卸载丢弃旧工具目录；CallDialog server/tool切换/关闭丢弃晚success/error/finally，当前JSON必填/default/false/0校验保持，POST仍仅`{tool_name,arguments}`。不新增自动调用。所有RED须实际失败于行为，不以stub渲染异常代替。
- [x] 最小实现Card+Grid+共享分页/300ms搜索timer清理/刷新；探活请求捕获name/hash并管理per-name pending，成功缓存工具数、错误数量未知；配置变动与删除失效。移除旧Table列/truncation但保留业务函数。MCP表单用WebAgentFormSection分“基础信息”“连接”“高级参数”，维持transport切换清对端字段、args/env/header动态行及patch diff。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/mcp-resource-card.spec.ts tests/components/mcp-list.spec.ts tests/components/mcp-server-tools-dialog.spec.ts tests/components/mcp-server-tool-call-dialog.spec.ts --maxWorkers=2`、`run type-check` exit0；提交`feat(web): migrate MCP resources to cards`。

## Task 2：技能卡片、正文/生成及同步入口（UI05-A/C；T05-01/02/04/06）

**Files:** 新`views/skill/SkillResourceCard.vue`、`tests/components/skill-resource-card.spec.ts`、`skill-content-dialog.spec.ts`、`skill-generate-dialog.spec.ts`；修改`SkillList.vue`、`SkillContentDialog.vue`、`SkillGenerateDialog.vue`及现有`skill-list.spec.ts`。路径前缀均为`agent-web/src/`或`agent-web/tests/`；必要的报告dialog只做局部窄屏/滚动样式及按钮pending展示。

**Interfaces:** SkillResourceCard props `{skill:SkillRow;syncing?:boolean}`，emit `edit/content/generate/sync/remove:[]`；primary编辑。SkillContentDialog/GenerateDialog既有props/emits及`generated:[draft:string]`不变；生成菜单只编排原handleEdit→生成入口。报告仍由现有SkillRefreshReport/SkillSyncReport DTO驱动。

- [x] RED：原CRUD/生成/同步/目录报告/草稿及提交身份测试保留；卡片description/version/技能身份，菜单互斥、创建入口、分页直接消费。正文加载中仍可见status，失败为error/retry不当空正文；查看/编辑切目标或卸载不安装旧body，既有bodyRevision手写保护不退化。
- [x] RED：生成点击后取消/换目标/卸载，不emit旧draft或清新pending；父编辑目标/可见周期/bodyRevision变化时不覆盖新草稿，保留正文并给可读提示，正常生成仍自动回填待保存。期望：`expect(body.value).toBe('manual draft'); expect(createSkill).not.toHaveBeenCalled()`；新生成请求结束前旧finally不得解锁。
- [x] RED：单条同步按name pending，最近报告操作身份决定共享报告；磁盘全量/单条四态、目录五分支、预览取消不apply、apply失败保留预览、成功切applied并共享refresh，payload不扩展。报告刷新不丢当前列表query。
- [x] 最小实现Card/Grid/usePagination，补timer卸载清理、刷新和创建卡；表单分“基础信息”“正文与生成”，保留原body加载/手动输入。仅为现有dialog补局部identity/generation，报告保原容器；不把全文当列表description、不改生成模型或同步策略。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/skill-resource-card.spec.ts tests/components/skill-list.spec.ts tests/components/skill-content-dialog.spec.ts tests/components/skill-generate-dialog.spec.ts tests/views/form-surfaces-cross-path.spec.ts --maxWorkers=2`、`run type-check` exit0；提交`feat(web): migrate skill resources to cards`。

## Task 3：子代理卡片、搜索与原测试/追踪（UI05-A/C；T05-01/02/05/06）

**Files:** 新`views/agent/SubAgentResourceCard.vue`、`tests/components/subagent-resource-card.spec.ts`、`subagent-test-dialog.spec.ts`；修改`SubAgentList.vue`、`SubAgentTestDialog.vue`、`SubAgentTraceHistoryDialog.vue`、`SubAgentTraceDetailDialog.vue`及已有`subagent-list.spec.ts`、`subagent-trace-history.spec.ts`、`subagent-trace-detail.spec.ts`。

**Interfaces:** SubAgentResourceCard props `{agent:SubAgentRow}`，emit `edit/test/history/remove:[]`；primary编辑；仅展示description/版本/模型/绑定数。现有`open-trace(traceId)`、`open-detail(traceId)`及agentName/traceId props保持，父页仍持有详情入口；不新建运行/追踪协议。

- [x] RED：原精确create/patch/required/未知模型工具回填/命名空间/新旧提交隔离、删除取消与test/history→detail入口保留。卡片不包含system_prompt；`skill_names:null`显示继承，`[]`显示0技能；max_turns提交0仍为0，null仍null，空数组投影保持既有payload规则。
- [x] RED：现有keyword API前端接入300ms防抖，timer卸载清理，page/size/query/refresh交给04A；测试/历史/详情切agent（含相同traceId）、关闭重开/卸载及页码乱序不展示旧结果、不清新loading/error。样例与trace数据沿原接口，零真实LLM。
- [x] 最小实现Card/Grid/共享分页与工具栏搜索/刷新/创建卡；长表单按“基础信息”“模型与提示词”“资源”分区，现有绑定选择和数值约束不改。辅助dialog只补目标/周期请求守卫及窄屏滚动，不改trace后端或运行状态机。
- [x] GREEN：`npm --prefix agent-web run test -- tests/components/subagent-resource-card.spec.ts tests/components/subagent-list.spec.ts tests/components/subagent-test-dialog.spec.ts tests/components/subagent-trace-history.spec.ts tests/components/subagent-trace-detail.spec.ts tests/views/form-surfaces-cross-path.spec.ts --maxWorkers=2`、`run type-check` exit0；提交`feat(web): migrate subagent resources to cards`。

## Task 4：联合回归、独立复核、浏览器与文档收口（UI05-D；T05-01–06）

**Files:** 新`agent-web/tests/views/resource-pagination.spec.ts`，更新本Spec/共享README/前端README，新增`docs/changelog/web-ui-redesign/spec-05-verification.md`；唯一账本与证据`evidence/spec-05/`。

**Interfaces:** Task1–3三个包装卡各自事件不交叉；统一Card/Grid/分页/FormSection/useFormSubmission不改变已验收接口；后续06–11不实施。

- [x] 参数化集成回归运行真实三页+API投影：21条末页删除只读page3→page2，keyword300ms+迟到A/B、size20/刷新保合法筛选、无新wire参数；三页loading/empty/no-match/error/retry，查看操作不额外逐卡取正文/探活。既有Table/Chat/权限/回收站/04统计补修回归保留。
- [x] 最终一次全量test带V8覆盖与测试时长，所有本轮受影响业务核心模块逐模块行≥80%；type-check/build exit0。只样式触及的辅助报告记录适用范围，其业务回归同样保留。审计API、auth、router、DSL、backend与依赖无改动；性能只冒烟计数/有界补读，不宣称真实模型/生产负载SLO。
- [x] 专属loopback fake浏览器：三页×两主题×1440×900/1280×800/1920×1080/768×900/390×844共30布局与30菜单边界组合；长名称/摘要/模型、零绑定、错误、Tab/Enter/方向键/Escape、外部点击及菜单→确认/辅助dialog→关闭焦点恢复。长表单三区与env/header/args行、可见操作区、嵌套dialog滚动；MCP健康未知/失败/成功与count、stdio预览/同步、工具目录/调用、技能正文/生成取消/回填/报告、子代理测试/历史/详情均用fake。记录实际console/network与预期故障，不调用真实工具/文件工作区/LLM/DB。
- [x] 一次fresh-context完整Spec05独立review覆盖Task1–3及五项Review Focus；按用户实际影响重评级，Critical/Important集中一轮TDD修复并重跑最终门禁；Minor及全部Declined逐项裁决/成本持久记录，不重复同范围review。
- [x] **清理scratch前**保存可读日志、任务映射、复核、裁决、源/测试/配置/依赖指纹及浏览器证据，再以rdp-verification逐项验收适用七维。全部必需项PASS/有依据N/A后更新原Spec任务/当前状态、导航、报告与规范；历史实验保留时点。仅清理owned临时页/视口/服务/本计划scratch，evidence保留ignored；提交`docs(web): verify resource card delivery`，保持本地分支不push/merge。

## 自检与批准门禁

UI05-A→Task1–3，B→1，C→2/3，D→4；T05-01/02/06→1–4，03→1，04→2，05→3。三个页面稳定key=name，Card事件与各Task的消费者一致；分页只消费04A，表单只用03，API字段来自当前DTO。没有新增公开后端协议/业务状态机。四任务约原预算3人天；执行时若超预算，先记录并缩小/拆分而非删除验收。计划已自检，不派额外计划review。

用户已于2026-10-17确认实施，四任务已完成。inline、当前分支、无worktree、末尾一次独立复核已执行；最终1728项/186文件、type/build及30组浏览器布局/30组菜单通过。详见[验收报告](../../changelog/web-ui-redesign/spec-05-verification.md)。
