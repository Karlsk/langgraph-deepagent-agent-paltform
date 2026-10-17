# Web UI Spec04A 公共分页 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 沿用当前会话实施、每份spec末尾一次fresh-context独立整段复核；不逐任务派发代理。

**Goal:** 提取可供表格和卡片使用的小型分页状态，隔离请求竞态并完成一次末页归一，保持所有现有调用方协议。

**Architecture:** `usePagination<T>`拥有请求参数快照、generation与分页/错误状态；`WebAgentTable`只适配原props、slots、分页事件及refresh。现有API各自继续投影参数，服务端、本地适配器及pagination=false分别验收。04A关闭后才能启动Spec04产品编码。

**Tech Stack:** Vue3/TypeScript strict、Element Plus、Vitest/happy-dom/V8、现有Axios请求层；不加依赖。

**Spec:** [Spec04A](../../changelog/web-ui-redesign/spec-04a-pagination.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、AGENTS.md、agent-web/README.md。

## Global Constraints

- 生产变更仅agent-web；不改后端、API路径/支持参数、DTO、认证、DSL、运行/发布语义、依赖或锁文件。产品未上线，不建设历史兼容层；现有组件消费者保真仍须测试。
- 保留PageQuery/PageResult、WebAgentTable的columns/api/query/pagination/immediate/defaultPageSize、具名slot `{row}`；初始page1/defaultPageSize10。`refresh(): Promise<void>`可不await，Promise表示本轮原请求及最多一次归一处理结束，不作为业务成功标志；失败记录error且不重复toast、不产生未处理rejection。
- query实际结构变化/pageSize改变重置page1；等值对象替换不重读、不重置。refresh保持当前页，仅当前成功响应证明超界时归一。immediate=false保持既有挂载不读规则，后续显式refresh或分页/query变化仍按原触发规则处理。
- 请求捕获独立query快照；page/pageSize由分页状态拥有，业务query只投影过滤条件。迟到success/error/finally及卸载后均不得安装结果、覆盖loading/error或继续归一请求。保留最近成功rows/total，但loading/error必须明确可见。
- pagination=false仍调用原api一次并原样安装其items/total，不自行切片或为填满列表追加请求；已有总览api自行返回全量、回收站详情api自行返回全量的语义保留。
- 所有单元隔离真实网络/模型；原始证据/唯一账本只在本地ignored `evidence/spec-04a/`，保留本地文件、不force-add、不复制整仓库。常规测试源及必要夹具入Git。
- 本地workflow-reimp/no worktree；批准计划后TDD实施，本地conventional commits，不push/merge/deploy。不得改契约或降低门槛来使验收通过。

## 基线与前置

基准`96b7c22f`、干净工作区。workflow-config-redesign01–04已验收（各阶段final报告及Spec04 joint-closeout）；当前权威CONTRACT-v2 §4.19–4.22，前端保持WorkflowDefinitionV2DTO/节点描述和`binding_mode`候选/原子草稿有效性接口，不在本阶段改它们。Web Spec01–03已验收，最新Spec03补修生产`58714833`。

359份源/测试/配置/依赖指纹匹配Spec03补修验收；同代码最近全量1592/171可引用并明确非本次新跑。本次新跑消费者172/13（5.48s）、type-check exit0（2.53s）、build exit0（7.53s），结果登记唯一账本；首条消费者命令多列了不存在的独立ProviderTrashDetail测试名，实际执行13个真实文件，详情回归新增到当前计划，不伪称该文件已跑。前置验收记录见共享README及Spec03报告，原始输出仅本地。

## Review Focus

1. A query慢成功/失败跨越B、page/pageSize/refresh或卸载：B数据/error/loading及参数快照不受A影响（Task1）。
2. 删除末页最后一项及补读中数据再次变化：只一次归一，total0无多余请求，不用空态掩盖失败（Task1/2）。
3. 等值query对象每次render重建、原地过滤条件变化及EP重复分页事件：不重复请求、不意外重置合法页码（Task1/2）。
4. 本地ProviderTrash、单页AgentApp/详情、Chat额外agentAppId及所有具名slot：不裁掉全量或扩展请求参数，不吞消费者操作（Task2）。
5. 失败/加载时保留旧数据：用户必须看出不是当前成功结果；重试保持合法筛选，真实分页键盘/菜单在两主题窄屏可用（Task2/3）。

## Task 1：共享分页状态（UI04P-A/B；P04-01–04）

**Files:** 新`agent-web/src/composables/usePagination.ts`、`tests/composables/use-pagination.spec.ts`。

**Interfaces:** `usePagination<T>(options: UsePaginationOptions<T>)`；options为`api:(query:PageQuery)=>Promise<PageResult<T>>`、`query?:MaybeRefOrGetter<Record<string,unknown>|undefined>`、`pagination?:MaybeRefOrGetter<boolean>`、`immediate?:boolean`、`defaultPageSize?:number`。返回`rows:Ref<T[]>`、`total/page/pageSize:Ref<number>`、`loading:Ref<boolean>`、`error:Ref<unknown>`、`setPage(page:number):void`、`setPageSize(size:number):void`、`refresh():Promise<void>`。defaults与原Table一致，生命周期仅在Vue setup调用。Table与Agent卡片直接消费；不依赖views/API资源模块或全局store。

- [ ] RED行为测试：初始1/10；immediate=false挂载零请求且显式refresh可await；setPage保留过滤、setPageSize重置1；深层query原地变化重置1、等值/键顺序不同对象替换不重置。deferred矩阵覆盖query/page/pageSize/refresh的晚成功及晚失败、finally不清B loading；卸载失效；api捕获参数不会随后变化。缺模块collection单列，不计行为RED。
- [ ] RED末页：page3/size10响应total11→只补page2；两次均超界→停止且error/刷新提示；page3 total0→page1/空rows无补读；补读期间切B→旧补读不安装也不继续；失败保留上次成功数据/error，不回page1、不toast。pagination=false全量items不切片、不归一。重复相同page/pageSize事件不读，显式refresh始终新请求。
- [ ] 最小实现私有generation、参数结构快照/等值检测、成功超界的一次有界补读；当前请求才结束loading。无无限retry/实体缓存/后台新参数。响应page/pageSize不夺取当前请求身份。
- [ ] `npm --prefix agent-web run test -- tests/composables/use-pagination.spec.ts --maxWorkers=2` GREEN；`npm --prefix agent-web run type-check` exit0。提交`feat(web): extract guarded pagination state`。

## Task 2：表格适配与三类消费者（UI04P-A/C；P04-01–04）

**Files:** 修改`src/components/WebAgentTable.vue`、`tests/components/web-agent-table.spec.ts`；新`tests/views/pagination-consumers.spec.ts`，必要扩展既有agent-list/mcp-list/chat-view/permission-group-list/provider-trash-list/agentapp-overview测试；前端README §6.1。

**Interfaces:** 消费Task1原样返回状态和方法。保留原Table props/columns/具名slot/分页layout与事件，expose仅refresh（返回Promise<void>）。错误/加载说明为容器附加状态，不改变业务slot或调用方api。

- [ ] RED：真实Table+EP替身冻结列prop/width/自定义slot `{row}`、expose返回Promise、mount/immediate=false、pagination=false及refresh保页；现有失败测试更新为明确error/重试而不是假空列表。成功空、首次loading、初次失败、有旧成功数据的刷新失败分别断言。
- [ ] RED消费者：服务端Agent/MCP/Skill/SubAgent/Provider/权限列表的原PageQuery投影；Chat agentAppId过滤；ProviderTrash本地过滤/切页；AgentApp全量统计>10行且pagination=false；ProviderTrashDetail全量模型>10行仍不切片。原地query/等值query和分页器重复事件只发预期次数。现有编辑/发布/删除后refresh与所有业务slot仍有效。
- [ ] Table改消费Task1；错误区域role=alert+重试按钮，loading明确标记（aria-busy/status），empty仅成功无行时显示。保留最近成功rows/total时标记加载或错误，不把旧结果当新筛选成功。不使用原useRequest控制本分页请求，其他useRequest调用方不改。
- [ ] `npm --prefix agent-web run test -- tests/components/web-agent-table.spec.ts tests/composables/use-pagination.spec.ts tests/views/pagination-consumers.spec.ts tests/components/agent-list.spec.ts tests/components/mcp-list.spec.ts tests/components/chat-view.spec.ts tests/components/permission-group-list.spec.ts tests/components/provider-trash-list.spec.ts tests/components/agentapp-overview.spec.ts tests/paginate.spec.ts --maxWorkers=2` GREEN；全量`npm --prefix agent-web run test -- --maxWorkers=2`、type-check/build exit0。提交`refactor(web): share pagination across existing table consumers`。

## Task 3：04A独立验收与交接（UI04P-D；P04-01–04）

**Files:** Spec04A、共享README、前端README、新`docs/changelog/web-ui-redesign/spec-04a-verification.md`；原始证据及唯一账本`evidence/spec-04a/`。

**Interfaces:** 无新产品接口；输出已验收Task1接口、当前源/测试/依赖摘要和共享表格协议，作为Spec04编码门禁。

- [ ] 最终全量同时采V8覆盖（usePagination/WebAgentTable核心行≥80，逐模块记录）；type-check/build与范围/参数/依赖审计。Python编译/真实DB/模型不适用于本次纯前端；历史兼容N/A。命令/退出码/耗时保留，错误不计通过。
- [ ] 自建专属loopback假API+前端+浏览器页，真实EP分页、快速关键词/页码/pageSize和延迟响应、删除末页一次归一、补读继续超界错误提示、失败重试及既有slot操作。两主题1440×900/1280×800/1920×1080/768×900/390×844，核验无横向溢出、分页可键盘到达及焦点；额外覆盖本地回收站与单页全量，总览无分页器。fake全为合成数据，不连真实服务。
- [ ] 仅一次fresh-context04A整段复核（含全部五类Review Focus、账本裁决、API投影），重要问题按影响集中一次TDD修复并重跑门禁，不同范围复核不重复。未处理Minor/Declined逐条裁决及成本保存。
- [ ] 删除本计划scratch前保存并核对证据、任务映射、复核、裁决及指纹；rdp-verification七维适用验收后同步Spec/导航/报告/README，必需项全PASS才关闭UI04P-A–D。仅清理本轮自建页/视口/服务，保留evidence；本地提交`docs(web): verify shared pagination delivery`，不push/merge。04A验收关闭后继续已获批准的Spec04计划。

## 自检与批准门禁

UI04P-A→Task1/2，B→Task1，C→Task2，D→Task3；P04-01–04均有RED、正常/失败/竞态及浏览器归属。共享hook返回签名与Table/Spec04消费一致。此计划由writing-plans自检，不另派计划评审代理；当前仅准备文档和只读基线，尚无产品改动。等待用户审阅本计划及关联Spec04计划，确认后沿用inline执行。

批准记录：用户于2026-10-17明确“确认实施”，两份计划依04A→04顺序执行，沿用inline及阶段末尾一次独立复核，不再重复请求实施批准。
