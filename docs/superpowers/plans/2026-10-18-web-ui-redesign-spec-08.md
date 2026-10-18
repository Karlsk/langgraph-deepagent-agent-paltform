# Web UI Spec08 节点设置停靠实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. 沿用当前会话实施，结束时一次独立整段复核；修复后只针对修复复核。

**Goal:** 将现有节点、边、输入/结果契约和文档属性接入380px右侧宿主，保持字段草稿、调试生命周期及原子文档操作。

**Architecture:** `useWorkflowDesignerV2`继续独占可提交DSL；新增小型页面展示控制器只管理面板目标、显示及切换确认的generation。Workspace继续管尺寸/焦点，现有专用表单和debug保持唯一实例；隐藏用v-show/inert，实际换节点才按原草稿策略更换节点表单。边继续显式应用，不复制整份工作流作第二文档。

**Tech Stack:** 现有Vue3/TypeScript/Element Plus/Vue Flow/Vitest，无新依赖。

**Spec:** [Spec08](../../changelog/web-ui-redesign/spec-08-inspector-dock.md)；[共享规则](../../changelog/web-ui-redesign/README.md)；[Spec07](../../changelog/web-ui-redesign/spec-07-workspace-canvas.md)；前置workflow-config Spec03/04与[总设计](../../changelog/workflow-config-redesign/00-overall-design.md)。

## 全局约束与基线

- 本地`workflow-reimp`，基准`3898f0db`，准备前工作区干净，不使用worktree；不push/merge/deploy。用户指定本地分支的决定持续有效。
- 前置workflow-config01–04（含联合清理/并发补修）、Web03和07已验收。当前397份源/测试/配置/依赖指纹与Spec07修复源码`7ea2912c`一致；新跑相关82项/11文件通过（命令5.44s）。此前全量1847/197及type/build是同源码既有证据，本轮最终重新执行。
- 单一当前`schema_version="2"`，无旧版兼容、转换或迁移。发布快照、pin、审计、用户草稿及聊天历史保留。
- 仅前端生产代码、测试及交付文档；不改backend、HTTP/DTO、request/auth/router、依赖或存储。局部展示接口可以提取，不修改专用值控件的业务语义。
- UI状态不进DSL/dirty/history/storage；原子变更、100项history、声明顺序、Loop成员、output、参数/引用consumer及revision规则复用原实现。没有默认出口，不新增节点类型。
- 节点设置/临时调试切换和宿主隐藏保留实例与有效输入；定义或节点变化按原规则失效。隐藏不停止接收、不自动执行；“停止接收”独立操作，不声称服务端取消。不提前实施09A整图控制器或09/10视图。
- 无效草稿处理发生在卸载之前；沿用key/path草稿登记和既有保留/放弃能力，不用子组件false清全局锁，不缓存两份独立可提交文档。旧原生输入、IME、字段级放弃、只读和保存锁保持。
- 用户2026-10-18明确选择：边有未应用修改时切换对象，提示“应用后切换 / 继续编辑 / 放弃修改”；无效条件仅继续编辑或明确放弃。隐藏宿主保留该边草稿，不隐式应用或取消。应用失败留在原处。
- 真实浏览器仅自建loopback合成API，单测Node TCP/fetch guard，零真实网络/LLM/DB。原始日志、截图、覆盖、指纹和唯一账本仅本地ignored `docs/changelog/web-ui-redesign/evidence/spec-08/`，不force-add、不删除。

## Review Focus

1. 无效A草稿隐藏后选B、再回A：原文/owner和阻断仍准确；取消确认或迟到确认不能卸载当前表单或切到已过期目标（Task1/2）。
2. 重复边相邻且期间重排、外部正文更新：旧edge index/revision不能写入另一条边；应用失败仍保留原输入（Task2）。
3. 调试执行中隐藏、切结构/属性再回来：同一请求只接收一次；停止接收/改定义/切节点后迟到结果均无效，不误称取消（Task3）。
4. issue跳到隐藏tab/折叠高级区，期间又换workflow或改文档：只定位当前、可见且归属正确的字段；不在隐藏Secrets/JSON或同名节点误聚焦（Task3）。
5. 768覆盖、嵌套下拉/高级JSON、输入法和连续resize：Escape层级、Tab、焦点恢复及背景Delete/undo守卫保持；关闭前无效草稿仍可修复（Task1/4）。

## Task 1：节点停靠与切换/隐藏协议（UI08-A/B；T08-01..03/06）

**Files:** 新`agent-web/src/composables/useWorkflowInspector.ts`；改`views/workflow/WorkflowDesignerView.vue`、`WorkflowWorkspace.vue`、`panel/NodeConfigPanel.vue`；新`tests/composables/use-workflow-inspector.spec.ts`、`tests/views/workflow-inspector-dock.spec.ts`；补`tests/components/workflow-workspace.spec.ts`、`node-config-panel.spec.ts`及`tests/views/workflow-field-drafts.spec.ts`。下列源码路径无前缀时均相对`agent-web/src/`，测试路径相对`agent-web/`。

**Interfaces:** 控制器定义`InspectorTarget = { kind:'structure'|'properties'|'input'|'output' } | { kind:'node'; key:string } | { kind:'edge'; id:string }`；`useWorkflowInspector(beforeChange:(from:InspectorTarget,to:InspectorTarget|null)=>Promise<boolean>)`返回`target`、`visible`、`request(next:InspectorTarget|null):Promise<boolean>`及`reset():void`。null只隐藏；同目标重开不重建。它不持有DSL/字段/请求。异步请求顺序、reset和scope dispose使过期确认失效。

Workspace增加有默认值的`rightTitle?:string`和标题slot，原right/bottom props/emits/slots保持；父通过受控`update:rightOpen`转发request，×、入口、Escape和覆盖模式自动互斥统一走守卫。overlay不冒称阻止画布交互的modal，提供准确aria区域/标题、展开状态与焦点返回点。节点表单仍使用原props/emits；标题用labels消歧，稳定key收进可复制高级信息，删除进更多菜单并调用原requestNodeDeletion/Loop选择。

- [x] RED：`node_select_opens_dock_not_modal`、`blank_click_never_opens_properties`、`hide_preserves_component_and_draft_registration`、`switch_invalid_continue_keep_discard_are_owner_scoped`；A两个无效字段/其他节点保留草稿、放弃单字段不需卸载、有效@change文本先提交再切换。保留现有跨节点草稿恢复断言，不以布局变更删保护。
- [x] RED：`stale_confirmation_cannot_switch_after_new_request_route_or_dispose`、`close_escape_toggle_are_one_guard`、`hidden_inputs_are_inert`、`modal_owns_focus_during_responsive_transition`；记录有效失败。
- [x] 实现控制器及Designer单一入口：点击、右键配置、添加成功、问题定位、运行实例选中都进入相同request。隐藏保留选中owner/节点表单/debug；切其他节点只保留页面字段草稿，不KeepAlive多个可写节点表单。属性仅工具栏显式打开；空白点击不意外选择属性。
- [x] 当前节点无效时继续编辑保持可见；既有“保留草稿”入口仅隐藏/保留，换目标按原owner协议；明确放弃只清对应owner并重建其字段。修改各种guard时区分“宿主可见”与“未提交编辑阻断”，不能因停靠常驻永久禁用拓扑、分支或history。
- [x] 无其他生产调用者后移除`NodeConfigDialog.vue`及专属容器测试；原关闭/只读/错误草稿断言迁入新宿主测试，不保留空re-export壳。节点JSON暂保留原owner，下一任务链的高级入口迁移不改变正文解析。
- [x] GREEN：运行新测试、上述原回归及`npm --prefix agent-web run type-check`；通过后本地提交`feat(web): dock node settings with guarded inspector visibility`。

## Task 2：条件边、输入/结果与文档属性接入（UI08-A/B；T08-01..03/06）

**Files:** 新`views/workflow/canvas/ConditionEdgePanel.vue`、`views/workflow/panel/WorkflowIoPanel.vue`；改Designer、`panel/WorkflowMetaPanelV2.vue`、`canvas/BranchPanel.vue`及Task1控制器接入；新`tests/components/condition-edge-panel.spec.ts`、`workflow-io-panel.spec.ts`；补`tests/views/workflow-inspector-dock.spec.ts`、`workflow-branches.spec.ts`、`workflow-io-nodes.spec.ts`、`workflow-structured-output-flow.spec.ts`及组件meta测试。

**Interfaces:** ConditionEdgePanel消费原edge/definition/catalog/consumer/nodeNames/readonly及打开时revision；内部只持有单条边编辑草稿，复用ConditionTreeEditor。暴露`pending`、`invalid`、`captureDraft():{patch:Pick<EdgeV2DTO,'target'|'condition'|'label'>;revision:number}|null`、`discardDraft():void`；发`apply`请求由父调用既有onEdgeConfirm，父返回成功后才结束待应用状态，失败不清文本。Workspace隐藏不卸载它。

WorkflowIoPanel消费`definition/catalog/readonly/slot:'input'|'output'`，转发原`patch`/`draft-validity`/`semantic-validity`，提供`discardDraft():void`仅重置当前IO未提交文本。复用FieldDefEditor/ChatAnswerOutlet，输入/结果草稿按`$workflow`及inputs/outputs独立字段path归属，切展示不清另一槽。Meta继续原patch/validity并接同一页面草稿登记，`discardDraft():void`仅复位其无效文本，保留已提交DSL。

- [x] RED：边改label/target/条件→切节点/另一边，三种处置各有断言；无效条件只能继续/明确放弃，隐藏重开原文仍在；应用发生一次原子commit，取消不写文档。重复边、重排/定义变化、迟到确认均核对revision，失败不安装旧patch。
- [x] RED：开始输入、真实output节点、工具栏返回结果/Chat Answer、属性切换；nested默认值错JSON关闭/重开仍在，放弃只清当前slot/字段；属性Config/State错误保留，不能通过切节点卸载而解锁保存。readonly/保存中所有写入口仍被拒绝。
- [x] 提取现有容器内容接入Dock，不重写条件/IO控件；边保持明确应用，分支顺序继续reorderSourceBranches；结果声明和真实output绑定仍分别沿原路径。所有边目标使用正式labels，不增加默认出口。属性普通字段在前，高级Config/State折叠但保留挂载值。
- [x] 修改切换守卫接入用户已确认的边处置；先检查invalid/pending，成功应用再次校验当前目标/revision才切换。宿主隐藏保留待应用边，保存/复制/离页继续看到相应阻断；取消编辑是明确动作。
- [x] `ConditionEdgeDialog.vue`、`IoSchemaDialog.vue`、`WorkflowPropertiesDialog.vue`目前均仅设计器调用；迁移后再全库确认无调用才移除及迁移专属测试。若实际发现其他生产调用，保留真实wrapper并复用同一个Panel，不留破坏性壳。
- [x] GREEN：新组件/宿主测试、branches/IO/structured-output/meta/field-drafts/history回归和type-check；本地提交`feat(web): dock edge io and workflow property editors`。

## Task 3：高级JSON、临时调试与可见错误定位（UI08-C；T08-02..06）

**Files:** 新`views/workflow/NodeAdvancedJsonDialog.vue`；改Designer、`panel/NodeConfigPanel.vue`、`panel/NodeDebugPanel.vue`，必要时仅调整`WorkflowAdvancedJsonDialog.vue`焦点返回；新`tests/views/workflow-inspector-debug.spec.ts`；补`tests/components/node-debug-panel.spec.ts`、`tests/views/workflow-p6-node-debug-cross-path.spec.ts`、`workflow-designer-v2.spec.ts`、`workflow-workspace-actions.spec.ts`与新dock测试。

**Interfaces:** NodeAdvancedJsonDialog为私有展示容器，消费`open/text/invalid/readonly/title`，发`input(event)`、`request-close`、`restore-focus`、`draft-input/change(event)`；节点JSON解析、fieldDrafts及selectedNodeText仍由父独占。全文JSON现有接口保持。NodeDebugPanel保留原props/issue/暴露invalidate及useNodeDebug的API/生命周期；原close动作显示改为准确“停止接收”，与宿主隐藏独立。未接入历史实例时不显示“所选运行”空tab。

- [x] RED：settings/debug切换保留有效样例/已准备快照；执行中隐藏/重开和切结构/属性不自动prepare/execute、不增加监听、仍接收同一结果；改节点、definition、无效输入或route后旧prepare/execute响应不回写。明确停止接收走原reset/abort且说明不等于取消，正常离页沿原清理。
- [x] RED：高级节点JSON错稿→关闭→A/B切换继续/保留/放弃，原文和owner不丢；表单→高级JSON→表单保留未知合法字段，全文JSON原三方合并/history及capture失效规则保持，拒绝覆盖时保留两侧待修输入。
- [x] RED：issue指向节点name、嵌套inputs/config、边条件、inputs/outputs/属性及未知高级字段；展开目标宿主/设置tab/所属details后再scroll/focus。同名节点按key定位；等待守卫/nextTick后再次校验文档token，过期/取消不focus隐藏区或旧workflow。
- [x] 最小迁移高级入口和debug展示，不新增调试控制器、持久化/续跑或“上次运行”。高级JSON/Secrets/导入Teleport仍沿原捕获与焦点层级；右380px正文复用Spec03 token/展示类，局部换行不复制六类控件尺寸。
- [x] GREEN：新debug/JSON/issue及原debug、snippet、history、模型/子流契约回归和type-check；本地提交`feat(web): preserve inspector debug and advanced draft ownership`。

## Task 4：联调、独立复核、七维验收与收口（UI08-D；全部验收）

**Files:** 新`tests/views/workflow-inspector-cross-path.spec.ts`；补真实VueFlow、branches、Loop、snippet、formal-output及Task/SSE相关回归；更新Spec08、目录README、agent-web README、本计划，新建`docs/changelog/web-ui-redesign/spec-08-verification.md`。原始证据及唯一账本在ignored spec-08 evidence。

**Interfaces:** 使用Task1–3统一切换及原文档/运行入口，原consumer/ref/参数、save/preflight/debug、边/Loop/删除和undo公共契约不变。

- [x] RED→GREEN联调：节点/边/属性/IO→保存→reload，正式inputs/output、重复边顺序、Loop成员和未知字段保真；删除/Loop策略/一次undo仍原子；隐藏/主题/目标切换不改DSL/dirty/history/viewport，真实Flow点击选择不意外拖动。路由重用中确认/目录/debug迟到不回写。
- [x] 相关回归通过后执行一次全量：`npm --prefix agent-web run test -- --coverage --coverage.provider=v8 --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json --reporter=default --reporter=json --maxWorkers=2`；coverage.reportsDirectory和outputFile写入本地spec-08 evidence。用现有Node网络guard，保留有效RED及退出码。所有触及生产模块逐一行覆盖≥80%，记录V8函数/分支及慢项，不把Vue行100%说成全分支覆盖。
- [x] 顺序执行`npm --prefix agent-web run type-check`、`npm --prefix agent-web run build`，保存退出码/时间。无Python生产改动时compileall/ruff/pyright、真实PG/旧版本兼容为有依据N/A；不为凑七维启动真实后端。既有证据仅按指纹/影响范围复用，最终全量不复用上一轮数字。
- [x] 实际浏览器自建fake：两主题×1440×900/1280×800/1920×1080/768×900，共8组宿主布局，实际380px及320/480 resize。LLM/HTTP/Python/子流/output黄金配置保存重载并经原fake调试/Task入口验证原请求形状（不以fake证明后端正确）；ReAct/Loop表单也检查可达。
- [x] 双主题380px真实模型/子流下拉、messages排序、长schema/对象默认值、同名labels、光标引用/文本undo、无效草稿关闭与明确放弃、边应用处置/分支顺序/Loop操作。组合事件明确标为合成；OS输入法无法人工操作则如实列限制，不伪称系统候选窗验证。
- [x] 双主题1440→768及900→550覆盖切换，设置/debug/属性和高级JSON/Secrets打开期间，×/Escape/覆盖关闭、Tab/焦点返回、下拉Escape先关闭、全局Delete/undo不抢输入；运行中隐藏重开与明确停止接收分别检查。console/network检查，预期合成错误单列。CSS尺寸复验遵守Spec07门槛。
- [x] 一次fresh-context独立整段代码复核覆盖全部变化/跨Task接口及五项Review Focus；集中TDD修复Critical/Important并重跑受影响门禁，后续只针对修复复核，不重复整个阶段。所有Declined原因/代价和遗留Minor如实保留，阻断未清不标完成。
- [x] **清自己的临时workspace之前**，先将命令输出、任务映射、裁决/评审、浏览器截图、源码/测试/配置/依赖与环境指纹保存到项目evidence并核对可读。回rdp-imp按acceptance交接rdp-verification七维；全部必需PASS或有依据N/A才同步Spec任务框/状态、报告、导航和前端规范并本地commit。
- [x] 最后执行既定“保留当前本地分支”；只关闭自建测试页，恢复原主题/视口，按PID/命令/端口核对后停止自建服务，保存清理记录。不删evidence或用户数据，不push/merge/deploy。

## 自检与批准状态

映射：UI08-A→Tasks1–3，B→1/2，C→3，D→4；T08-01→1/2/3，02→1/2/3，03→1/2，04→3，05→3，06→1/2/3/4；验收1→2/3/4，2→1/3/4，3→3/4，4→2/4，5→3/4，6→4。五项Review Focus均有所属任务回归，无新增后端或后续Spec能力。

用户已发起Spec08并确认边切换采用明确应用处置；当前会话实施/一次最终独立复核、本地无worktree和证据策略沿用。**本具体实施计划已于2026-10-18获用户“确认实施”批准，开始依序实施四任务。** 不再重复询问已确认的边策略或工作区选择。


## 交付关闭（2026-10-18）

Tasks1–4完成，本地提交86f65d58、7afb3ea3、218b0c3c、4ec0fae3及集中补修bc70cdbe。最终1875/200、type-check/build通过，11个生产模块行100%；一次整段复核2 Important/1 Minor全部采纳关闭，后续仅修复范围复核通过。七维与逐条映射、历史失败、范围裁决/代价及OS输入法人工验证边界见[Spec08报告](../../changelog/web-ui-redesign/spec-08-verification.md)。复选框完成表示约定证据范围完成，不将合成事件冒充系统候选窗验证。

当前源/测试/依赖/配置402份指纹与bc70cdbe一致；唯一账本、命令、评审包、截图及scratch归档仅本地ignored evidence。先归档后清自己的临时目录/自建资源，保留evidence与用户数据。按既定选择保留当前本地workflow-reimp，无worktree、无push/merge/deploy；09A/09–11未实施。
