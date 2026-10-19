# Web UI Spec09 运行输入、结果与实例停靠实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. 沿用当前会话实施；09A验收后执行本计划，09阶段结束一次独立增量范围复核，不重复09A整段评审。

**Goal:** 在380px右侧复用09A控制器展示Task输入/结果/详情/追踪，按完整运行实例身份安全联动画布。

**Architecture:** 页面保留唯一Task控制器及审计读取源；TaskRunPanel是纯展示容器，右侧隐藏和节点切换不改变控制器。审计读取/选择与DSL分离，经过身份核对的实例才进入画布。列表dialog继续使用09A的同一纯视图和内部控制器。

**Tech Stack:** 现有Vue3/TypeScript/Element Plus/Vue Flow/Vitest，无新增依赖或全局状态框架。

**Spec:** [09](../../changelog/web-ui-redesign/spec-09-run-dock.md)、[09A](../../changelog/web-ui-redesign/spec-09a-run-controller.md)、[09A计划](2026-10-18-web-ui-redesign-spec-09a.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[Spec08](../../changelog/web-ui-redesign/spec-08-inspector-dock.md)。

## 全局约束与基线

- 工作区沿用本地`workflow-reimp/7913c3f8`，无worktree，准备前干净。09实际基线必须在09A验收后登记其commit/指纹，不能将准备基线冒充最终09A接口；不push/merge/deploy。
- **前置硬门禁：09A独立复核、七维及文档收口全部通过后才编写09产品代码。** 当前仅准备计划。原始09命令/截图写本地ignored `evidence/spec-09/`；进度唯一来源继续`evidence/spec-09a/progress.md`。
- 09A导出的WorkflowTaskRunController和纯TaskRunView直接复用，绝不复制SSE/cursor/polling/storage；sessionStorage字段与恢复协议不扩大。停止接收不等于服务端取消，隐藏/换设置仍接收，离页/换ID沿原清理。
- 已保存task输入来源标明schema_version/kind/version；实际run版本来自task_init/result/授权audit。dirty/无效输入只提示保存，不自动PUT/POST。单节点debug是原临时模式；chat仍经已发布AgentApp pin会话入口。
- 当前DSL一个owner，无旧版本解释器、历史数据转换、审计回填、变量写入、费用估算或秘密样本解析。界面开关/tab/实例选择不写dirty/history/DSL。
- backend/HTTP/request/auth/router/依赖不改；可给getWorkflowRun增加可选AbortSignal透传已有request层。日志页继续用原workflowId/runId入口，但TracePanel改用有generation保护的局部审计源，不沿用无竞态保护的useRequest安装结果。
- 审计definition_snapshot当前为YAML，前端不新增解析器或从快照重建编辑器。可信映射证据采用09A输入来源定义：只有workflow ID及实际根run版本均与该已读定义一致，且当前节点与来源节点内容一致（规范对象键顺序后比对）才可映射；缺证据/版本无法确认/节点改变/仅同名或同位置时只展示审计。即使文档version相同但dirty改了该节点，也不能映射。子流只映射已核对的根调用节点，保留原父子运行链。
- 用户已通过异步答复确认交互：节点主体仍进设置；运行状态标记打开实例，多轮/重试提供明确列表，不默认取node_key最后值。此决定已关闭，不再重复询问。
- 单测禁止真实网络/LLM/DB；实际浏览器仅自建loopback fake，使用所有者清理规则，evidence保留且不进Git。Spec10变量/版本摘要及11观测重构不提前实施。

## Review Focus

1. A→B→A实例/子流选择，旧detail/tree的success/error/finally迟到不覆盖新run，tab隐藏不额外发请求；换workflow/卸载清理（Task1/3）。
2. 相同node_key两轮Loop、多个attempt、子流同名节点：选择身份包含run_id+execution_id/audit_id，实时与审计无证据时不能互相猜配（Task1/3）。
3. 实际版本与GET输入来源/当前编辑版本各不相同，或当前图修改但版本尚未递增：保留输入/差异提示，未核对实例不高亮同名节点（Task1/2/3）。
4. 无效节点/边草稿与隐藏运行并存；通过状态标记、Task入口、右/底覆盖或迟到issue切换都先走Spec08守卫，取消保持当前owner和任务（Task2/3）。
5. 业务outputs已到但done失败/缺口未补、tokens=0/缺失、长JSON与窄屏：结果及交付分别可读，视图切换不改变原值或自动执行（Task2/4）。

## Task 1：安全审计源与身份核对（UI09-C前置；T09-05/06）

**Files:** 新`agent-web/src/composables/useWorkflowRunAudit.ts`、`agent-web/src/workflow/runIdentity.ts`及对应`tests/composables/use-workflow-run-audit.spec.ts`、`tests/workflow/run-identity.spec.ts`；改`agent-web/src/views/workflow/panel/WorkflowRunTracePanel.vue`及`agent-web/src/api/workflow.ts`；补trace-panel测试。以下组件省略前缀时均在`agent-web/src/views/workflow/`。

**Interfaces:** `RunInstanceKey = { runId: string; kind: 'execution' | 'audit'; id: string }`（不是node_key）；`useWorkflowRunAudit(workflowId:()=>string, runId:()=>string|null)`返回`detail/tree/detailsByRun/instances/loading/error/selectedRunId/selectedInstance`响应式状态及`load():Promise<void>`、`selectRun(runId:string):Promise<void>`、`selectInstance(key:RunInstanceKey|null):void`。根/子run详情从授权树确定workflow ID，每目标/请求generation独立保护success/error/finally；同任务显式一次读取保留缓存，只在owner变化清理。初始详情可通过root_run_id发现根树，缺失数据明确未记录，不猜当前定义。

纯函数`verifiedCanvasKey(instance:CanvasExecution, source:WorkflowDefinitionV2DTO|null, actualRootVersion:number|null, current:WorkflowDefinitionV2DTO, rootRunId:string, tree:WorkflowRunTreeRow[]):string|null`实现上述身份规则；对来源/当前node规范键顺序比对，UI坐标不参与，节点内未知字段参与。实时与audit数据选择来源明确，不把两份数组按node_key拼成覆盖表；除非正式meta明确关联，不把SSE execution_id当DB audit id。

TracePanel保留原workflowId/runId入口，增加可选共享`audit?:WorkflowRunAuditController`（ReturnType别名）；自有模式只创建一个局部源，外部模式不再请求/复制。保留现有节点审计、execution_logs呈现与空态，新增选择事件携带RunInstanceKey，不改日志页路由或列表分页。

- [x] RED：Review Focus1/2/3：A/B/A迟到成功/错误/finally、跨workflow同run字符串、卸载、重复请求；Loop两轮/重试/子流实例都可独立选中。未记录tokens与0分别保留。
- [x] RED：不同实际版本/无来源/缺root/不完整父链/同名换key/同key换type/dirty改config全部不映射；输入来源实际版本一致且节点完整内容一致才返回key，审计正文永不安装到编辑器。
- [x] 提取有保护的审计读取并接TracePanel，保持原日志页轨迹。只显式读取审计，不按画布卡片逐条请求；root/tree只请求一次，同run详情复用，旧abort不影响新target。
- [x] GREEN：新audit/identity、trace-panel、run-overlay、原logs回归及type-check；本地commit `feat(web): guard run audits and verify canvas identities`。

## Task 2：右侧Task输入与三视图（UI09-A/B；T09-01..04）

**Files:** 新`panel/TaskRunPanel.vue`及`tests/components/task-run-panel.spec.ts`、`tests/views/workflow-run-dock.spec.ts`；改Designer、Actions、useWorkflowInspector；改09A TaskRunView的只读展示选项。补workspace-actions、inspector/history、publish/Chat入口测试。

**Interfaces:** InspectorTarget增加`{kind:'run'}`，与既有node/edge/properties/IO共享request守卫。`TaskRunPanel`消费`controller:WorkflowTaskRunController`、`audit:WorkflowRunAuditController`、`blocked:boolean`、`currentDefinition:WorkflowDefinitionV2DTO|null`，只持有局部tab `result|details|trace`，不持有第二个任务。TaskRunView增加`showResult?:boolean`默认true供列表保持原呈现，停靠时false只复用输入/控制区；结果显示outputs/耗时/run/version；详情显示实际可得inputs/outputs/时间/tokens；追踪复用外部审计源TracePanel。缺字段显示未记录，0不变缺失。

Actions新增可选`taskDock?:boolean`和`request-task`事件（默认列表原wrapper行为），Task按钮与openExecute统一守卫；设计器收到后先request run目标，再controller.open，拒绝守卫不加载/执行。开始新执行仍再次检查blocked。已存在任务可经保留的右面板入口重新展示，dirty时也能读旧结果但不能新执行，不自动换成当前草稿。当前版本/来源版本/实际版本分别标明。

- [x] RED：09A控制器引用/监听身份在run→设置/属性/隐藏→run不变；结果/详情/追踪切换保留输入及实例选择。错误原文切run先处置，取消不卸载owner；右/底覆盖互斥不停止任务。
- [x] RED：Review Focus3/4/5：读取v7→实际v8→当前v9三种版本不混；dirty/无效时无PUT/POST，0/false/[]及optional省略原样。outputs已到但done失败/缺失不显示完整成功，明确停止与未确认提示可读；chat仍创建App pin会话。
- [x] 接入右slot和真实Task入口，保留单节点debug原独立入口，取消设计器Task modal但列表wrapper继续消费09A纯视图。输入源定义不被节点编辑覆盖，结果不生成草稿变更或history。
- [x] GREEN：run-dock、task-run-panel、workspace-actions/inspector/history/publish及09A controller/execute回归、type-check；本地commit `feat(web): dock task inputs results and trace views`。

## Task 3：实例选择与画布联动（UI09-C；T09-05/06）

**Files:** 改Designer、`canvas/WorkflowRunOverlay.vue`、`canvas/WorkflowCanvas.vue`、`canvas/WorkflowNode.vue`、`canvas/LoopContainerNode.vue`；新`tests/views/workflow-run-selection-cross-path.spec.ts`，补Canvas/Overlay/TracePanel/NodePresentation/Loop相关测试。

**Interfaces:** 按已确认交互，节点data增加可选`onSelectExecution?:()=>void`，状态标记为可键盘操作且nodrag/nopan，事件stopPropagation不触发普通节点设置/拖动；Canvas发`select-execution:[nodeKey:string]`，普通select-node保持。Designer以已核对canvas_key过滤完整实例清单，单项可直接选、多项必须列run/iteration/attempt/子流供选择；实例选择调用audit.selectInstance并打开run目标，通过同一草稿守卫。

Overlay改为消费页面同一审计源/实时实例的只读列表，不重复拥有tree/detail请求；保留底部已有实例入口，选中事件携带RunInstanceKey。只有verifiedCanvasKey非null才focus/highlight当前画布；当前图变更重新计算核对结果，不能沿旧徽标保留错误高亮。历史审计无匹配时仍可读实例，定位按钮明确不可用。实时和audit的同一实例无法证明关联时保留来源，不按最后node_key取值。

- [x] RED：Review Focus1/2/3/4：失败节点状态标记→对应实例；两轮Loop+多attempt+嵌套子流独立选择；A审计迟到仍选B。未匹配历史节点/刚被改动节点不出现错误徽标或定位；改显示tab/主题不更改选择身份/DSL/viewport。
- [x] RED：双主题真实Flow状态按钮不拖动、不误开设置，普通节点主体仍设置；无效边/节点草稿切运行需明确处置，取消保持task与owner；选实例不自动执行、保存或读取secret。
- [x] 复用纯投影与页面唯一audit源，底部和右侧同一选择状态；保留source/target、Loop包围、原子删除/undo、原调试生命周期。主体和状态标记分别使用上述明确入口，不并存隐含的运行模式点击规则。
- [x] GREEN：selection-cross-path、run-dock、Canvas/Overlay/Trace/Loop/NodePresentation、真实Flow及type-check；本地commit `feat(web): select run instances without guessing node identity`。

## Task 4：09七维与浏览器收口（UI09-D；验收1–6）

**Files:** 更新09 spec、目录导航、agent-web README和本计划；新`docs/changelog/web-ui-redesign/spec-09-verification.md`，继续唯一09A账本，原始09证据写ignored `evidence/spec-09/`。

- [x] 一次最终全量覆盖+JSON耗时（命令同09A Task3，输出改本阶段目录），顺序type-check/build；每触及生产模块行≥80%，函数/分支明细及>5s慢项如实报告。Python/真实DB/历史兼容为有依据N/A，不用前阶段结果代替当前改动后门禁。
- [x] 自建fake实际生产浏览器，两主题×1440/1280/1920/768，380px长JSON/下拉/输入及resize、Tab/Escape/焦点；运行→隐藏→编辑→返回、明确停止/恢复/离页、乱序缺口、业务结果到但交付失败、GET外部保存、不同版本审计、Loop两轮/重试/子流、选择A→B迟到、列表原wrapper和chat pin分别验证。原生输入法无法人工操作要如实列限制，合成composition不冒称OS候选窗通过。
- [x] 一次fresh-context复核09自身完整增量与本计划五项Review Focus，核对与09A接口集成；不重启09A同范围整段review。集中TDD修复重要问题，后续只复核修复；完整裁决/Declined及代价保存，阻断未清不标完成。
- [x] 清自己的scratch前先归档命令、任务映射、review、环境/依赖/源码指纹和浏览器截图；回rdp-imp按acceptance交接rdp-verification，T09-01..06/UI09-A..D/验收1..6逐项PASS或有依据N/A后才同步状态/报告/导航及本地commit。
- [x] 恢复原主题/视口，关闭自建测试标签页，核对PID/命令/端口后仅停止自己服务，保留evidence/用户数据/当前分支；不push/merge/deploy，10/11仍待实施。

## 自检与审阅状态

UI09-A→2，B→2，C→1/3，D→4；T09-01..04→2，05/06→1/3；验收1→2/4，2→2/4与09A，3→2/4，4→1/3/4，5→1/3/4，6→2/4。五项Review Focus全部落到行为测试；没有新增后台能力、YAML依赖或持久化。

节点点击交互已获用户确认；本具体实施计划已获用户确认并完成。按09A→门禁验收→09执行，沿用当前会话实施方式，不重复询问已确认的本地分支、证据或产品未上线策略。

用户已确认实施两份具体计划；按09A验收门禁后进入09，不再请求重复批准。

完成记录：09A前置门禁6567cbf3关闭后执行；09源码35b5712a，最终1927项/205文件、type/build及逐模块行≥80%通过，独立6项Important一次集中修复，全部7诊断转绿，无延期Minor。真实浏览器与边界见Spec09验证报告。保持原本地分支，无push/merge/deploy。

2026-10-19联合复验补修（用户“修复”已授权）：T09-04/05限制所选run结果回退，T09-01/06与R09-04补齐授权root审计版本提示；本地998c8ec4之后工作区修改，继续无worktree。正式回归3项有效RED→GREEN、2项外来身份控制，相关57项后最终1932项/205文件、type/build及两组件行100%通过；一次独立修复范围review无遗留，双主题380px实际浏览器验证。裁决/失败/指纹在ignored `evidence/spec-09-joint-fix-2026-10-19/`，分享结论见Spec09/09A报告最新补修节；原整段复核不重做，10/11仍未实施。
