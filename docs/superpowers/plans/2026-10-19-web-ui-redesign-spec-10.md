# Web UI Spec10 只读变量与版本摘要实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 沿用当前会话实施、本地当前分支；结束一次fresh-context整段复核，不派逐任务实施者、不重复09/09A已关闭的整段review。

**Goal:** 在现有工作台底部检查当前声明及所选审计记录中的值，在右侧浏览真实分页的只读版本摘要，保持文档、运行和pin语义不变。

**Architecture:** Designer继续拥有唯一文档、Task controller和runAudit；新增纯变量view model与VariableInspector，不复制请求或VarPool。Workspace复用默认240px底宿主，保留既有运行实例视图。VersionSummaryPanel消费独立只读分页composable，Actions在设计器委托右侧，在列表保留popover并复用同一摘要组件。

**Tech Stack:** 现有Vue3、TypeScript、Element Plus、Vue Flow、Vitest；无新增依赖、Pinia或后端能力。

**Spec:** [Spec10](../../changelog/web-ui-redesign/spec-10-variables-history.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[Spec09](../../changelog/web-ui-redesign/spec-09-run-dock.md)、[09A](../../changelog/web-ui-redesign/spec-09a-run-controller.md)与[最新09补修验收](../../changelog/web-ui-redesign/spec-09-verification.md#2026-10-19-联合复验补修)。

## 全局约束与基线

- 准备基线：本地`workflow-reimp/25545dca`，开始前干净；不使用worktree，不push/merge/deploy。前置配置改造01–04及UI09/09A已验收；413份源/测试/配置/依赖指纹与最后验收一致，采用原1932项/205文件、type-check/build证据；本轮新跑目录/发布/审计/宿主等86项/7文件PASS。原基线Vue测试stub警告如实保留。
- 当前仅探索和计划，尚未编写Spec10产品代码。批准本计划后才执行；沿用已确认的当前会话执行方式与最后一次独立复核方式。
- 产品未上线，只保留一套当前schema2契约；无旧解释器/迁移/审计回填。版本快照、pin、运行审计、用户草稿与undo保留。
- 界面搜索/tab/展开/复制/resize/摘要选择不改变DSL、dirty、undo、pin/status，不新增保存/执行请求，不持久化运行数据或样本；停止/隐藏/离页仍遵守09A。
- 不修改后端、DTO wire、权限、request/auth/router或依赖。允许`listWorkflowVersions(id,page=1,pageSize=20,signal?:AbortSignal)`最小本地透传，signal不进入HTTP参数；请求仍经过既有request层。
- 声明优先当前revision有效的catalog；复用现有失效机制和`catalogEntries`/labels/descriptors。不伪造消费节点调用candidate接口，不把“已声明”说成特定运行位置必然有值；循环scope按catalog事实提示。待处理表单/JSON草稿不能让旧catalog继续标为当前权威。
- 声明只呈现路径、类型、描述、scope/来源等元信息；不展开definition.config值、secrets引用或state/default样本。catalog本身无secrets段。
- 变量运行值只来自`getWorkflowRun`已授权返回的`input_data/output_data`及精确所选audit node的`inputs/outputs`，不从当前目录/default/SSE结果/definition_snapshot补值。所选live execution尚未明确选中持久审计行时显示“尚无所选审计记录/无法确定”，不按node_key、最后一轮或泛型meta自动关联。Spec09实时结果仍在原结果视图可读。
- 实际DTO没有冻结的省略/未执行布尔标志。`status`仅说明已有run/node行的状态，`meta`为任意对象；不把缺键、空对象、无行或meta同名字段判为已省略/未执行。`***REDACTED***`、`...(truncated)`等服务端内容原样保留，不反推隐藏值。未来新增标志需要单独契约授权。
- 已脱敏审计值是本轮可展示来源；展开、单字段与整对象复制使用同一个投影值，不复制原始definition/snapshot/config或旁路源。不读取secret环境变量，不自行另造脱敏/省略协议。
- 仅值区展示返回的额外键，不将其合并进声明。root与child的workflow/version分别标明；未加载child声明时明确“当前根目录不适用”，不按同名节点猜契约。没有完整历史正文接口，不调用version contract伪装正文。
- 单测以TCP/fetch guard禁止真实网络、LLM/DB；浏览器仅自有loopback fake。原始日志/进度/指纹/截图放ignored `evidence/spec-10/`，不得force-add或删除既有证据。

## Review Focus

1. catalog加载后出现尚未提交的表单/JSON错误，或编辑/undo与旧预检响应交错：权威性及时失效，声明不能呈现上个revision的假当前结果（Task1/2）。
2. root/child同名节点、两轮Loop、多attempt、live/audit不同来源及相同path：目标由完整身份限定；没有审计关联时不得回退根值或最后一轮（Task1/2）。
3. JSON键含点、斜杠、空串、`__proto__`，null/false/0/空串、缺键、巨大嵌套对象：只查own-property路径，路径不拼字符串猜解释；展开/复制必须同源，不能泄露隐藏来源或伪造状态（Task1/2）。
4. A版本页→B→A、卸载、迟到401/错误/finally、失败页与新请求重叠：旧页不安装、不toast、不触发旧身份重放；重试同一目标页，发布后刷新不污染别的workflow（Task3）。
5. 无效边草稿与窄屏/矮屏右底互斥，运行仍在接收，当前文档有未保存改动：切版本/开底面板走原草稿处置，取消不丢输入或停止任务，焦点不进入隐藏区域（Task2/3/4）。

## Task 1：声明与审计值投影（UI10-A，T10-01/02/03）

**Files:** 新`agent-web/src/workflow/variableInspection.ts`、`agent-web/tests/workflow/variable-inspection.spec.ts`；复用`v2Catalog.ts`、`labels.ts`、`runIdentity.ts`、原workflow DTO，不新增wire字段。

**Interfaces:** `InspectionTarget { workflowId:string; rootRunId:string; runId:string; instance:RunInstanceKey|null }`；`InspectionSelection { target:InspectionTarget; side:'inputs'|'outputs'; path:string[] }`。run级`instance:null`与node完整RunInstanceKey分开。`InspectionValue`为`{state:'recorded'|'unrecorded'|'unavailable'; value?:unknown; canCopy:boolean}`，不添加无证据的omitted/skipped状态。

`declarationRows(definition:WorkflowDefinitionV2DTO,catalog:VariableCatalogDTO|null,descriptors:NodeDescriptorCollectionDTO|null):DeclarationRow[]`只输出`path,label,type,namespace,description,scopeHint`；权威标签由调用方的有效catalog状态决定。`inspectAuditValue(detail:WorkflowRunDetail|null,target:InspectionTarget,selection:InspectionSelection):InspectionValue`只在detail的workflow/run及所选node audit id匹配时查值，拒绝execution来源、失效身份、无行；从inputs/outputs集合按path逐段own-property查找，null集合没有可推断的字段，集合内实际字段为null则是recorded。

- [x] RED：`declarations_never_read_config_state_defaults_or_secrets`断言catalog路径/类型/scope保留而secret/config/default合成明文不进入投影；无有效catalog用本地暂定条目，已知Loop与未知描述符不伪造可用性。
- [x] RED：`audit_values_preserve_falsy_and_missing`覆盖0、false、null、空串、[]、{}和缺键；空输出不推断未执行。泛型meta中的omitted/skipped不改变状态，脱敏/截断字符串原样保留。
- [x] RED：Review Focus2/3覆盖同名root/child及两轮/多attempt独立值、execution尚无审计、同path身份改变、包含点/空串/原型名的JSON键、字段消失与版本差异；不解析snapshot或读取definition值。
- [x] Run `npm --prefix agent-web run test -- tests/workflow/variable-inspection.spec.ts`，确认有效FAIL后最小实现，再同命令GREEN及type-check。复制只序列化recorded投影值，不提供绕过函数。
- [x] 本地commit `feat(web): project read-only variable declarations and audit values`；进度和真实命令保存唯一账本。

## Task 2：底部变量与既有实例宿主（UI10-B，T10-01–04，验收1/2/3/5/6）

**Files:** 新`panel/VariableInspector.vue`、`tests/components/variable-inspector.spec.ts`、`tests/views/workflow-variable-inspector-cross-path.spec.ts`；改`WorkflowDesignerView.vue`、`WorkflowWorkspace.vue`及其宿主/跨路径测试。只对确有缺口的catalog无效表单状态接线补测试，不重写designer目录协议。

**Interfaces:** VariableInspector props为`definition:WorkflowDefinitionV2DTO`、`catalog:VariableCatalogDTO|null`、`descriptors:NodeDescriptorCollectionDTO|null`、`view:'declarations'|'values'`、`target:InspectionTarget|null`、`detail:WorkflowRunDetail|null`、`currentRevision:number`、`catalogUsable:boolean`。组件只持有本地搜索、路径选择/展开和复制反馈，无API请求或文档patch事件。

Workspace增加`bottomTitle?:string`默认原“运行实例”，统一用于header、toggle、close和resizer的可访问名称；Designer传“变量与运行实例”，`bottomAvailable=!!definition`。底部默认收起/240px沿原布局；局部三页签“声明”“运行值”“运行实例”，后两者仅有root run时提供。第三页继续原WorkflowRunOverlay及selectRunInstance，不移除入口、不新建审计owner。无run仅声明；打开/搜索不自动运行、预检或读取审计，审计仍由09已有明确读取入口提供。

- [x] RED：无run可展开声明、名称搜索、类型/来源/scope提示；有效目录→文档变更/尚未提交错误草稿→暂定或不可用，旧预检不能重新标权威（Review Focus1）。
- [x] RED：runtime目标来自runAudit.selectedRunId/selectedInstance与detailsByRun；保持完整身份，实例切换/字段消失使旧选择显示失效，不自动选新实例同名path或显示旧值。切workflow清理局部选择；新root清空前次数据。当前目录和历史记录标版本，child没有声明不借root声明。
- [x] RED：0/false/null/空串与未记录可辨；已返回长对象按需展开、数组索引可查，copy字段/容器与屏幕投影一致；缺失/不可用禁copy，无snapshot/default/config旁路（Review Focus2/3）。搜索只搜名称/路径，不全文检索隐藏值。
- [x] RED：与原运行实例视图切换保持同一09选择和Task controller，变量展开/主题/resize不变DSL/dirty/undo，不调用任务或保存API；768px及矮屏互斥先走requestInspector守卫，取消保留原草稿/任务/焦点（Review Focus5）。
- [x] Run新两测试及原workspace/inspector/task-controller交叉路径，先FAIL后实现，GREEN并type-check；底面板只占workspace-center，右侧独立，v-show/inert沿原宿主。
- [x] 本地commit `feat(web): dock read-only variables beside run instances`。

## Task 3：右侧只读版本摘要及列表复用（UI10-C，T10-05/06，验收4/5）

**Files:** 新`composables/useWorkflowVersions.ts`、`panel/VersionSummaryPanel.vue`及对应`tests/composables/use-workflow-versions.spec.ts`、`tests/components/version-summary-panel.spec.ts`、`tests/views/workflow-version-summary-cross-path.spec.ts`；改`api/workflow.ts`、`useWorkflowInspector.ts`、Designer、Actions及原publish/actions/API测试。

**Interfaces:** `useWorkflowVersions({workflowId:()=>string,active:()=>boolean,savedVersion:()=>number|null})`返回`items,page,total,loading,error,load(next:number),retry(),refresh()`；pageSize固定20，空态与failed target page单独记录。每次请求独立generation/AbortController，换ID、卸载、被新请求取代时abort，避免request层旧401/通知副作用；不改请求层。

VersionSummaryPanel props为`workflowId:string`、`savedVersion:number|null`、`dirty:boolean`、`active:boolean`，只显示version/kind/status/created_at/comment和翻页/重试；暴露`refresh()`供已有publish成功路径刷新。Designer的当前版本取已保存身份`savedIdentity`，私有未提交草稿也显示未保存提醒。右侧增加`InspectorTarget {kind:'versions'}`，沿原requestInspector处置/隐藏/焦点流程；不根据摘要行调用getWorkflow/getVersionContract或替换编辑定义。

Actions增加可选`versionDock?:boolean`默认false及`request-versions`事件；设计器true时按钮仅委托右侧，不并存旧历史popover。列表false时保留原popover开合，用同一VersionSummaryPanel读取；关闭不新请求，重新打开可重试，发布成功沿原条件刷新已加载摘要。摘要行为不改pin、发布状态或Task/Chat入口。

- [x] RED：真实第1/2页、上一页/下一页禁用、loading/empty/error与重试原目标页；long comment与HTML字样只按文本显示，dirty只提示已保存vN与未保存草稿，没有伪本地快照。
- [x] RED：Review Focus4覆盖A→B→A、两页交错、迟到success/error/finally/401和卸载；API signal转发但wire仍只有page/pageSize，旧响应和通知不污染当前。
- [x] RED：设计器版本入口走既有草稿守卫（Review Focus5）；列表popover仍可分页/发布后刷新。摘要行无预览/恢复按钮，无正文或contract请求，编辑定义/undo/pin/status指纹不变。
- [x] Run新三测试及`workflow-publish-v2`、workspace-actions、inspector和API相关回归，确认FAIL→最小实现→GREEN及type-check；若旧断言需增加signal，保留原ID/page/pageSize和调用次数断言。
- [x] 本地commit `feat(web): dock paged read-only workflow version summaries`。

## Task 4：七维、浏览器、复核与文档收口（UI10-D，验收1–6）

**Files:** 更新原Spec10、目录及frontend README、本计划；新增`docs/changelog/web-ui-redesign/spec-10-verification.md`。进度/原始命令/失败/复核/指纹/截图只放ignored `evidence/spec-10/`。

- [x] 一次最终全量`npm --prefix agent-web run test -- --coverage --coverage.provider=v8 --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json --coverage.reportsDirectory=../docs/changelog/web-ui-redesign/evidence/spec-10/coverage --reporter=default --reporter=json --outputFile=../docs/changelog/web-ui-redesign/evidence/spec-10/tests.json --maxWorkers=2`，由同目录guard runner保留真实退出码；再type-check/build。每个触及生产模块行≥80%，列函数/分支和未覆盖行，慢单项>5s查因。未改Python/历史迁移有依据N/A；不以旧门禁替代新代码。
- [x] 自建fake构建浏览器，两主题×1440/1280/1920/768，底240px与右380px、resize/长JSON/搜索/copy/空态/错误/迟到、Tab/Escape/inert。实际操作两轮同节点/多attempt/child切换和路径失效、声明revision失效、敏感标记不绕过复制、缺失sys/state不补default、版本跨页/失败重试/长comment。对比DSL/dirty/undo/pin及任务/保存请求数，保留声明打开、版本查看均零PUT/任务POST的证据；保留原实例入口、进行中Task隐藏/切版本不增监听，草稿取消后目标与输入不变。
- [x] 一次fresh-context完整Spec10增量复核，携带本计划Review Focus及账本裁决；不重启09/09A整段review。按影响重评级，一次集中TDD修复Critical/Important，Minor记录，阻断未清不标PASS；不无故追加同范围review。
- [x] 删除自有临时workspace前归档命令/身份/失败/任务映射/裁决/复核及可复核指纹到持久evidence，核对可读；回rdp-imp按acceptance交给rdp-verification，T10-01–06/UI10-A–D/验收1–6逐项PASS或有依据N/A后才同步文档。原始证据不进Git。
- [x] 恢复原主题/视口、关闭自建标签页，仅停止核对PID/端口后的自有服务；保留用户数据与evidence。验收后本地文档commit `docs(web): close variables and version summaries acceptance`；不push/merge/deploy，11仍未实施。

## 自检、进度与执行交接

任务映射：UI10-A→1/3，B→2，C→3，D→4；T10-01→1/2，T10-02→1/2，T10-03→1/2，T10-04→2，T10-05→3，T10-06→3；验收1/2/3→1/2/4，4→3/4，5→2/3/4，6→2/4。Task1产出纯类型/投影供Task2消费，Task2和3仅在Designer/Workspace目标接线共享，按顺序执行；Task4消费前三者的完整快照。接口命名在各任务中唯一，不使用候选consumer伪装全局可用性，不引入第二个catalog或审计状态机。

预检结论：Spec10已有书面设计，当前准备把实际DTO与接入方式登记到原spec；没有新的后端/产品语义决策。运行值限定持久审计是“所选审计实例已记录值”的直接落实；未关联实时实例保留身份和无法确定提示，原实时结果能力继续由09提供。底部三页签保留已有实例能力，不另建变量编辑器。现有执行方式沿用当前会话实施，阶段结束一次独立复核。

本计划已自检任务/验收映射、接口和五项Review Focus，用户已于2026-10-19确认实施，沿用当前会话执行。Task1–4已完成并通过验收，见下方关闭记录。


## 执行关闭（2026-10-19）

[Spec10验收报告](../../changelog/web-ui-redesign/spec-10-verification.md)已按原条目逐项收口。最终1971项/212文件、types/build、10模块行99.12%–100%、双主题8组布局及交互通过；一次完整增量复核1 Important已集中修复，无延期Minor。代码提交ac983fdf、74811621、4db1414b、c6530993。唯一账本及命令/失败/浏览器/复核/指纹仅保留本地ignored evidence，未删除。

Task3原savedIdentity前提经实际代码核查修正为designer只读canonical savedMeta，成功持久读取/安装才更新；版本inactive中止请求且隐藏发布后延后GET，重开取第一页。完整原因和代价见报告第5节；没有改冻结HTTP或产品语义。条件边仅隐藏沿原守卫保留草稿，替换为版本目标仍须明确处置。

自建tab/服务已清理，主题/视口/剪贴板恢复；本地当前分支保留提交，不push/merge/deploy，Spec11未实施。
