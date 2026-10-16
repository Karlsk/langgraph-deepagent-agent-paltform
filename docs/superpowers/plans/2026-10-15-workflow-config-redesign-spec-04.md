# Workflow 配置改造 Spec 04 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> 状态：用户2026-10-16批准九任务计划及§4.22，开始实施。继承当前会话逐项实施、最后一次独立整段复核，不逐任务派实施子代理。

**Goal:** 完成E01–E10/S04-01–24，统一原子文档编辑、会话内撤销重做、显式添加与分支编排、Loop容器及准确运行实例展示。

**Architecture:** DSL为唯一可提交真源；纯文档操作先构造完整next，再由页面composable一次安装和重新投影。history仅保存可编辑内容，元信息、未提交草稿、请求和运行实例独立管理；Vue Flow只持有交互中的临时投影。

**Tech Stack:** Vue 3、TypeScript、Element Plus、已安装Vue Flow、Vitest；现有FastAPI/pytest/PostgreSQL用于接口与产品回归，不新增框架或执行器。

**Spec:** [Spec04](../../changelog/workflow-config-redesign/spec-04-editor-orchestration.md)、[总设计](../../changelog/workflow-config-redesign/00-overall-design.md)、[CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md) §4.19–21。本计划末尾为拟同步的§4.22。

## Global Constraints

- 本地`workflow-reimp`，基准`35069cb997c0baa42744c18b8b36d384b5a0a690`，初始工作区干净；用户明确不使用worktree。不push/merge/deploy，不删除业务数据。
- 产品未上线，仅当前schema_version="2"；无兼容解释器、转换器、旧编辑器或历史数据迁移。保留快照/hash/pin/审计/SSE/chat history及用户草稿。
- Spec01–03已实现。刚完成的同源复验4452 unit、1486 FE、lint/typecheck/build通过，作为本阶段基线；不是Spec04验收。原Spec03报告S03-18/19编号映射写反为已知文档Minor，本阶段不改写历史报告。
- 用户2026-10-15明确没有默认出口。编辑器不自动生成恒真条件、无条件fallback或结束节点；task沿用正式output，chat沿用现行Answer出口和保存校验。GraphBuilder冻结签名及既有离线编译能力不变。
- 保留v2Graph的baseline/provenance、未知合法字段、声明存在性和数组顺序。重复边按声明位置/来源区分，不能按source/target去重；身份歧义须报冲突。
- 不新增节点类型、Pinia、持久化图、自动布局平台、AND/OR、嵌套Loop/body fan-out、列表元素schema、执行恢复或运行重放。
- Node.key只读；新建使用新UUID，undo恢复原身份，name仅展示。output为真实执行节点，开始只展示inputs与entry_point。
- history固定最多100个内容快照（含当前项；clean baseline另存），仅会话内。dirty比较全部持久化可编辑字段，保留数组顺序，不包含workflow_id/kind/version/status、预检与运行状态。
- 输入焦点原生文本undo优先；弹窗、组合输入、未提交无效文本和保存锁下不执行画布undo。macOS Command及其他平台Control均覆盖。
- request/notify/确认框/设计token沿用现有封装。纯workflow helper不依赖视图、API或Vue Flow store；宿主冻结API/DTO/异常族不变。
- 每任务RED→GREEN并记录失败原因、原始输出、源码/锁文件摘要；全量unit、make check、相关FE专项与全量/type-check/build通过再commit。最终workflow覆盖≥80%、新增前端核心行覆盖≥80%。
- 测试阻断真实LLM/工具/外网；PG使用可证明归属的一次性资源。真实浏览器十场景及实际Vue Flow鼠标/handle事件不可被内部状态注入替代。

## Review Focus

1. 保存把自动pin和派生outputs正规化后undo/redo，服务器version/status始终最新，redo恢复实际pin；Task4覆盖保存→undo→redo→再保存及发布元信息安装。
2. 相同source/target甚至逐字相同的边排序、删除和迟到弹窗确认，不能改错边；Task2/6覆盖重复边、来源失效和冲突保留。
3. Loop成员也在多选集合中时容器拖动不能双倍位移，不能顺带改变body；Task7覆盖混合选择、取消成员预览和带未知布局字段。
4. 已关闭节点的半段JSON/数字草稿仍可恢复，但组件卸载不能留下过期布尔阻断；Task3/4覆盖活动注册释放、持久草稿阻断与原生undo焦点。
5. 导入、片段准备、加载、预检或运行响应迟到时不能覆盖新文档或污染history；Task2/3/8覆盖revision、路由代次、实例身份与两份文档冲突。

## 文件与接口边界

| 单元 | 文件 | 职责/供后续任务使用的接口 |
|---|---|---|
| 内容与结构边界 | 新`agent-web/src/workflow/editorDocument.ts` | `EditorDocumentMeta=Pick<WorkflowDefinitionV2DTO,'workflow_id'\|'kind'\|'version'\|'status'>`；`EditableWorkflowContent=Omit<WorkflowDefinitionV2DTO,keyof EditorDocumentMeta>`；`getEditableContent(definition:WorkflowDefinitionV2DTO): EditableWorkflowContent`、`assembleEditorDocument(meta:EditorDocumentMeta,content:EditableWorkflowContent): WorkflowDefinitionV2DTO`、`editableFingerprint(content:EditableWorkflowContent): string`，均深拷贝，不改调用者 |
| 原子操作 | 新`documentEdits.ts`；复用`v2Deletion.ts`、`taskOutputs.ts`、`v2Graph.ts` | `addWorkflowNode(definition:WorkflowDefinitionV2DTO,node:NodeV2DTO,position:IoPositionDTO): WorkflowDefinitionV2DTO`、`patchWorkflowNode(definition:WorkflowDefinitionV2DTO,key:string,patch:Partial<NodeV2DTO>): WorkflowDefinitionV2DTO`、`moveWorkflowNodes(definition:WorkflowDefinitionV2DTO,positions:Record<string,IoPositionDTO>): WorkflowDefinitionV2DTO`；其他已有入口计算next后调用同一commit，不引入通用命令总线 |
| history纯状态 | 新`editorHistory.ts` | `EditorHistoryState={past:EditableWorkflowContent[],present:EditableWorkflowContent,future:EditableWorkflowContent[]}`；`createEditorHistory(content:EditableWorkflowContent): EditorHistoryState`；`commitEditorHistory(state:EditorHistoryState,next:EditableWorkflowContent): EditorHistoryState`；`undoEditorHistory(state:EditorHistoryState): EditorHistoryState`、`redoEditorHistory(state:EditorHistoryState): EditorHistoryState`；`replaceEditorHistoryPresent(state:EditorHistoryState,next:EditableWorkflowContent): EditorHistoryState`；均返回隔离的新state，总快照数≤100 |
| 页面协调 | 修改`useWorkflowDesignerV2.ts`、`WorkflowDesignerView.vue`；按责任拆`useWorkflowEditorDrafts.ts`、`useWorkflowEditorShortcuts.ts` | 新`commitDocument(next): boolean`统一安装；现有updateDefinition/updateNodes/updateEdges/updateNodeJson/applySnippetPatch保留调用边界并委托；Task4新增undo/redo/canUndo/canRedo。元信息与history分开，不把API响应当普通用户commit |
| 草稿 | 复用`fieldDrafts.ts`、`useWorkflowFieldDrafts.ts`、NodeConfigPanel/ConditionEdgeDialog/全文与属性弹窗 | 页面所有者管理保留原文；活动组件注册按token释放，保留原文的错误仍作为独立待处理草稿阻断保存；不再以卸载false清除别的来源 |
| 添加与定位 | NodePickerDialog、WorkflowNode、WorkflowCanvas、v2Issues、labels | 三种添加入口同一操作；节点旁先预览连线；定位通过当前revision的path与node key，不按名字猜身份 |
| 分支 | 新`workflow/branchEdits.ts`、`canvas/BranchPanel.vue`；复用ConditionTreeEditor/ConditionEdgeDialog | `reorderSourceBranches(definition,source,orderedIndexes:readonly number[]): WorkflowDefinitionV2DTO`；确认索引全覆盖/无重复且来源仍匹配。只重排该source占据的声明槽，其他边顺序不变 |
| Loop | 新`workflow/loopLayout.ts`、`canvas/LoopContainerNode.vue`、`LoopMembershipDialog.vue`；修改WorkflowCanvas/LoopNodeForm | `moveLoopWithMembers(definition,loopKey,delta:IoPositionDTO,selectedKeys:readonly string[]): WorkflowDefinitionV2DTO`，每个key位移一次；`setLoopMembership(definition,loopKey,members:readonly string[],positions:Record<string,IoPositionDTO>): WorkflowDefinitionV2DTO`只在用户确认后一次提交 |
| 实例展示 | v2RunOverlay、WorkflowRunOverlay、WorkflowNode/LoopContainerNode、NodeDebugPanel | 复用execution_id/instance_id/iteration_index/sub_run_id，不改变事件格式；运行overlay不写文档或history |

上述新增函数为当前前端模块内部协作接口；权威§4.22冻结行为边界，不新增后端公共签名。实施中拆小私有helper可记录工程裁决，不能更改冻结语义。

## E01 现有编辑入口与所有权

| 入口 | 当前所有者与风险 | 计划去向 |
|---|---|---|
| 表单/单节点JSON/output字段 | View→updateNodeJson→图合并；output再updateDefinition，现为两次安装 | Task2同一next含node和流outputs，一次commit |
| 全文JSON/import、元信息/inputs/config/secrets/state | View→replaceDefinition/updateDefinition，图baseline刷新不一致 | Task2统一结构边界与投影；Task3保留未提交文本 |
| 画布真实节点、开始、便签移动/缩放/内容 | View拆成updateNodes及多个updateDefinition | Task2统一动作；Task4拖拽只在结束形成一项 |
| handle连线/入口、边编辑/删除 | View直接replace；选边依赖v2-edge-index | Task2统一；Task6带revision验证的来源身份与排序 |
| 面板/键盘/右键/批量删除 | 共用planNodeDeletion，确认捕获文档指纹 | 直接复用；Task2保持原子，Task7容器选择同入口 |
| picker/右键添加、片段粘贴 | View组装节点，snippet已有一次安装 | Task2共用commit；Task5补工具栏/节点旁/选中配置 |
| load/startNew/save/publish | composable/API；保存返回正文，publish在actions入口 | Task3过期隔离；Task4分别安装上下文、规范内容及元信息 |
| 节点/全文/元信息/条件弹窗语法草稿 | fieldDrafts+多个布尔值+局部弹窗draft | Task3按来源登记；语法草稿与文档revision分离 |
| catalog/preview/资源请求、live/history/debug | 分散composable/view | Task3请求token；Task8运行实例独立，不进入history |

文档revision只在成功内容安装、上下文切换或规范保存安装时增加；草稿另有失效代次用于取消候选/debug/片段准备。失败不更新正式文档；交互中的位置预览不作为可提交内容。

## Task 1: E01 契约同步与Vue Flow前置验证

**Files:** 同步CONTRACT-v2新增§4.22、Spec04；新增`agent-web/tests/workflow/spec04-flow-experiments.spec.ts`，证据`evidence/spec-04/preflight/`。继承EXP-P6-03已关闭事实，补本阶段尚未证明的事件，不重新声明已关闭实验未通过。
**Interfaces:** 确认安装版本的nodeDragStart/nodeDrag/nodeDragStop、selectionDrag、位置change的dragging=false终态、dimensions/selection事件和screenToFlowCoordinate的实际形状；后续canvas仅按实测配方适配。

- [x] 使用真实已安装VueFlow挂载，探测多选拖动、Loop自定义renderer与外层handle、取消拖动/只读、父props回投是否触发位置回环；保存实际事件序列。禁止用stub声称原生鼠标已通过。
- [x] 对S04-01/20所需的“只有尺寸/选择变化不dirty”和“一次移动只提交一次”写行为RED；确认失败来自现有adapter而非依赖加载；产品修复归Task2/4。
- [x] 用户批准后同步末尾§4.22，固定前置记录和E01所有权表；unit/make check、FE原有全量/type-check/build，commit `docs(workflow): freeze spec 04 editor contract`。实验未证实则只阻断依赖它的canvas任务。

## Task 2: E02/E03 原子文档操作与受控画布

**Files:** 新editorDocument/documentEdits及`tests/workflow/editor-document.spec.ts`、`document-edits.spec.ts`；修改v2Graph、designer composable/View/Canvas；扩展现有v2-graph、designer-real-flow、保存/片段测试。
**Interfaces:** 产出上表纯helper及`commitDocument(next): boolean`；所有成功内容安装重新建立baseline/provenance并仅一次revision。失败保留正式文档和待修冲突投影。

- [x] RED `one_action_installs_one_complete_document`：output字段+流outputs、真实/伪节点/便签移动、批量删除均一次安装；失败不得仅更新半份；no-op不dirty。表单、全文、图入口对同一合法编辑得到同一内容。
- [x] RED `projection_keeps_unknown_presence_order_and_duplicate_edges`：未知合法嵌套字段、缺省/null/0/false、两个逐字相同边、声明顺序、body数组与布局扩展键保真；并行全文/旧图独立修改合并，重叠冲突有定位且两份输入均保留。
- [x] RED `replacement_and_snippet_are_atomic`：重复/非法节点key、悬空边、非法ref形状拒绝并保留原稿；删除产生的语义缺失引用可留待修草稿；片段冲突/溢出失败零安装，成功一项；全文不按旧位置认节点。
- [x] 实现纯next计算和唯一commit；结构/引用语法边界与保存语义区分，正式校验仍调用原validate API。保留baseline三方合并，不添加另一份持久化图或执行校验器。
- [x] 运行上述专项确认RED→GREEN，再每任务门禁；commit `refactor(web): commit workflow document edits atomically`。

## Task 3: E04 草稿登记、请求隔离与保存baseline

**Files:** 新useWorkflowEditorDrafts；修改fieldDrafts/useWorkflowFieldDrafts、designer composable/View、相关弹窗及snippet；新`tests/composables/use-workflow-editor-drafts.spec.ts`，扩展route-reuse/field-drafts/save测试。
**Interfaces:** 按nodeKey/fieldPath/弹窗source登记原文及阻断原因；活动注册释放与用户选择保留原文分离。load/save/preflight带文档上下文代次、revision及独立请求序号。

- [x] RED `unmount_releases_only_its_registration`：A卸载不清B，旧token的false不清新挂载错误；保留关闭重开原文，修复/放弃只清本来源；被删节点草稿可定位但不漂移到新UUID。
- [x] RED `late_requests_never_replace_later_edits`：A加载后编辑再返回、A→B→A路由、同revision旧请求finally、预检时继续编辑、save期间新编辑被现行锁拒绝；过期结果不安装catalog/正文/错误或解开新请求锁。
- [x] GREEN统一语法未提交、语义issue、网络busy、只读状态；语义错误不阻止修复。保存失败保留history/clean baseline与原文，成功安装正规内容，preview不改pin。
- [x] 专项命令 `npm --prefix agent-web run test -- tests/composables/use-workflow-editor-drafts.spec.ts tests/views/workflow-field-drafts.spec.ts tests/views/workflow-designer-route-reuse.spec.ts tests/composables/use-workflow-designer-save.spec.ts`；全门禁，commit `fix(web): isolate editor drafts and request lifecycles`。

## Task 4: E05 有界history与交互事务

**Files:** 新editorHistory/useWorkflowEditorShortcuts及对应workflow/composable测试；修改designer/View/Canvas/WorkflowActionsV2。
**Interfaces:** 产出history纯函数及undo/redo/canUndo/canRedo；drag开始捕获基线，期间只预览，结束一次commit，取消恢复。普通提交清future；保存调用replaceEditorHistoryPresent，不新增用户操作项。

- [x] RED `history_is_isolated_bounded_and_content_only`：101次编辑总快照≤100、所有嵌套不共享、undo后新操作清redo、回到clean内容不dirty；恢复完整nodes/edges/body/outputs/fields/ui_layout，网络/选择/run不入栈。
- [x] RED `save_normalization_survives_undo_redo_and_resave`：保存version8/pin2/派生outputs→undo保留version8/status→redo恢复实际pin2→再保存version9；更早用户项仍可undo，保存失败栈不变；publish元信息同规则，不回退快照编号。
- [x] publish当前只emit published再触发load；改为在同一上下文锁内回读当前正文，调用规范保存安装边界替换当前项，不走清history的普通load。回读失败显示状态待刷新并阻断后续保存，不能用陈旧version继续提交；重试成功仍保留较早用户项。
- [x] RED真实VueFlow连续位置事件、混合伪节点/便签与多选拖动只一项，原地点击/尺寸事件零项；路由切换、全文切workflow身份或kind清history，不能恢复另一文档/格式。
- [x] GREEN接入纯history及事务结束；元信息独立安装。输入/代码/contenteditable/组合输入/弹窗/语法草稿优先保持原生undo，canvas支持平台快捷键及可见按钮。
- [x] 专项+全门禁，commit `feat(web): add bounded workflow undo and redo`。

## Task 5: E06 三种添加入口与错误定位

**Files:** 新`canvas/NodeAddPreview.vue`；修改picker/View/Canvas/WorkflowNode/v2Issues/labels；新组件和视图`workflow-editor-add.spec.ts`。
**Interfaces:** 工具栏、右键、节点旁复用描述defaults、UUID及Task2 add/commit；节点旁payload携带source和预览锚点，确认前不改文档。

- [x] RED `all_add_entries_select_and_open_configuration`：三入口相同defaults，task可手动添加真实output、chat现行Answer配置；新UUID不重用；目录失败刷新保留文档，END不伪装可执行结果节点。
- [x] RED `adjacent_add_previews_connection_without_replacing_branches`：普通合法source预览显式连线；已有条件出口/Loop边界时默认只添加或让用户明确选择；取消零变更，确认添加+可选连线一项history。
- [x] RED `issue_navigation_uses_current_paths_and_identity`：同名node/重复边、错误索引、迟到issue；高亮/滚动/打开正确字段；失效引用可列举跳转，key仅高级信息可复制。
- [x] GREEN接入可见控件、选中新节点及聚焦配置；专项+全门禁，commit `feat(web): unify workflow adding and issue navigation`。

## Task 6: E07 有序条件分支与显式结果

**Files:** 新branchEdits/BranchPanel及`tests/workflow/branch-edits.spec.ts`、`tests/views/workflow-branches.spec.ts`；修改ConditionEdgeDialog/ConditionTreeEditor/Canvas；新`tests/unit/workflow/test_spec04_branch_paths.py`（如现有运行用例不能直接证明排序/无匹配链路）。
**Interfaces:** 产出reorderSourceBranches；消费Task2 revision和03 consumer DTO。所有分支提交为现有Edge.condition，普通无条件fan-out单独表达；无默认出口UI或配置。

- [x] RED `identical_and_similar_branches_keep_declaration_identity`：相同target不同条件、逐字相同边、其他source交错；排序只改所选source槽位，reload/全文/snippet保序，过期弹窗确认不改新边。
- [x] RED `typed_conditions_and_no_match_follow_runtime`：现有所有运算符、左右值及source完成值候选；单比较无AND/OR；互换两条均可命中条件，真实编译图+fake节点选中不同结果；全部不命中为ConditionNotMatchedError。
- [x] RED `missing_authored_result_fails_save`：实际preview/PUT拒绝task缺非空输出/正式提供者，chat缺Answer；不自动创建output、Answer、END连线或恒真边；发布的全成功路径证明仍沿既有门禁。
- [x] GREEN可见分支面板及排序/编辑/删除；展示first-match、未命中错误及发布issue，label不参与执行。专项+全门禁，commit `feat(web): edit ordered workflow branches explicitly`。

## Task 7: E08 Loop容器与明确成员变更

**Files:** 新loopLayout/LoopContainerNode/LoopMembershipDialog及对应测试；修改Canvas/View/LoopNodeForm/v2Graph；扩展真实Flow/Loop/snippet测试。
**Interfaces:** 产出上表Loop纯helper。容器投影由已声明body与已有布局计算，保存绝对布局，不向DSL写VueFlow parentNode等字段；普通移动只改布局。

- [x] RED `container_moves_each_member_once_without_changing_body`：容器+已选成员、多Loop、未知布局字段、缺省坐标、取消/只读/保存锁，内部边和body顺序不变；一个拖动一项history。
- [x] RED `membership_changes_require_explicit_preview`：普通跨位置不自动离组；启用“调整成员”后拖入/移出展示完整body/layout预览，确认一次安装，取消恢复；禁止跨界边、共享成员、同图嵌套、body fan-out/回边，定位具体节点/边。
- [x] 本地检查只作保守交互反馈，不声明取代后端拓扑证明；内部未接完整可保留待修草稿，不生成执行边；正式预检完整展示错误，不通过过滤总报告伪造通过。
- [x] GREEN容器外层handles连接loop身份，成员内部边仍由DSL决定。显示foreach/while/parallel与上限，不把body数组顺序当执行序；删除复用01 keep-members/delete-members，全部入口一致，失效ref保留。
- [x] 专项+全门禁，commit `feat(web): orchestrate explicit loop containers and members`。

## Task 8: E09 运行实例、临时debug与history隔离

**Files:** 修改v2RunOverlay/WorkflowRunOverlay/WorkflowNode/LoopContainerNode/NodeDebugPanel及View；扩展v2-run-overlay、run-tree、task-stream、debug与history视图测试。
**Interfaces:** 沿现有run_id+execution_id/instance_id、node_key、iteration_index、parent_run_id/sub_run_id。只读overlay及临时debug有各自状态；不改SSE/API或编译执行语义。

- [x] RED `iterations_and_child_runs_keep_separate_identity`：同名节点、多次迭代、不同run相同node_key、迟到事件/断线补读去重，移动容器仍定位原实例；每次执行分别显示而非最新值覆盖全部。
- [x] RED `debug_and_overlay_never_commit_document_or_history`：运行开始/完成/失败/历史详情、debug打开与结果、route/reset均不生成编辑项；新文档不安装旧运行结果，已钉版本标签准确。
- [x] GREEN未接历史实例的入口明确命名“临时调试”；已持久化实例入口展示准确run/version，复用当前trace详情与SSE补读。专项+全门禁，commit `fix(web): distinguish run instances from temporary debugging`。

## Task 9: E10 独立复核、七维验收与文档收口

**Files:** 持久证据`docs/changelog/workflow-config-redesign/evidence/spec-04/final/`，更新原Spec04、总设计/README、计划任务框及唯一账本。
**Interfaces:** 将完整变更范围、冻结约束、任务映射、已知裁决与失败/通过输出交给一个fresh-context最终复核者；按executing-plans处理一次集中重要修复，每项真实RED→GREEN，必要限定复核不重新派整段审查。

- [x] 冻结源码/测试/锁文件摘要，完成独立契约符合性与质量复核；Critical/Important未清零不得宣称完成，Minor逐项列出处置及理由。
- [x] 同一最终快照运行完整unit+coverage+durations、make check、compileall、FE全量+新增核心coverage、type-check/build/token、公共签名/依赖/隔离导入检查。原始失败及最终成功都保存，不以旧结果替代新变更检查。
- [x] 一次性自有PG跑相关快照/hash/pin/审计及保存→撤销→重做→再保存回归；执行前核对资源身份，禁止访问部署/未知DB。实际SDK为离线传输、工具与HTTP为fake。
- [x] 真实浏览器按Spec04§8十条全部执行：三入口添加；真鼠标拖动/handle/批量删undo/reload；组合输入和焦点undo；first-match真实分支与无匹配失败/缺结果保存拒绝；Loop拖入移出/整体移动/串并行；output编辑撤销；保存中/失败/JSON恢复/路由dirty；含Loop/ref冲突snippet及原子undo；run/overlay/debug/历史/SSE；长图/多选/菜单边界/console/network。记录原生或合成IME的实际边界。
- [x] 在执行器清理临时workspace前，把所有命令输出、任务/验收映射、裁决、复核结论、源码及证据摘要保存上述持久目录并逐字校验；临时目录不能是唯一证据。持久账本是唯一进度源，执行器workspace只链接该账本。
- [x] 回到rdp-imp，读取其acceptance.md后执行rdp-verification，按E01–E10、S04-01–24和浏览器十场景逐项输出PASS/FAIL/BLOCKED/NOT_RUN/N/A；缺必需PG/browser即不完成。
- [x] 验收通过后同步Spec04、README、总设计、报告与链接，不改历史实验结论；保存当前分支并按任务作conventional commit。此后才进入finishing-a-development-branch交付；无额外授权不push/merge/deploy。最后仅清理可核验归属的本任务测试资源，保留用户数据和持久证据。

## 已批准 CONTRACT-v2 §4.22（2026-10-16）

**Spec 04 编辑状态与编排交互**：DSL文档是唯一可提交真源。所有入口先计算完整next，再原子安装并更新revision；失败保留正式文档和待修输入。画布为受控投影，保留现有baseline/provenance与未知合法字段/声明顺序，不新增持久化图或通用命令总线。新建UUID，显示名非身份；单节点不改key，全文替换不按位置猜身份。

**草稿与请求**：语法原文按node key/字段path/弹窗source归属，活动注册卸载仅解除该注册；用户选择保留的原文及其待修原因独立保留，不能无条件false清别的来源。语义错误允许继续修复。请求按文档上下文、revision、请求序号隔离；迟到结果不得覆盖后来编辑。保存期间遵现有锁；失败不改history/clean baseline，成功安装规范可编辑内容及服务端元信息。preview/catalog不写正文、不改pin。

**history**：只保存当前格式的可编辑内容，workflow_id/kind/version/status单独管理。数量固定最多100个快照（含当前项），无跨页/跨schema持久化；新操作清redo。一个拖拽、批量删除、片段应用或全文替换是一项，嵌套值隔离。保存/发布成功替换当前内容项并清redo，保留较早用户项；clean baseline取同一规范内容。undo/redo不能回退服务器version/status或撤销快照创建；redo恢复保存后的实际pin/派生outputs。输入/代码焦点原生undo优先，弹窗/组合输入/无效语法草稿下不跨越未提交内容。

**添加与分支**：工具栏/右键/节点旁同一描述和原子操作，添加后选中配置。节点旁先预览，已有分支/Loop约束不猜替换。条件按edges声明顺序first-match，重复边保留来源身份；普通无条件fan-out独立表达。没有默认出口，不自动生成恒真兜底、结束节点或隐含连线。task手动配置正式output，chat沿现行Answer出口规则，缺失时由现有保存门禁拒绝。条件全部不命中沿ConditionNotMatchedError；不新增节点、AND/OR或后端路由策略接口。

**Loop与实例**：body由明确成员操作管理，普通位置变化不入/离组；成员变更有预览、确认及取消。容器移动带成员仅改布局，每key一次位移；外层handle连接loop，内部边表达真实执行顺序。跨界/嵌套/共享/body fan-out/回边遵现有限制，不生成隐含边；不完整可保留待修草稿，正式预检不降级。删除复用保留/连同成员删除，失效数据引用保留定位。运行overlay以node_key及准确execution_id/iteration/sub-run展示实例，临时debug准确命名；网络、预检、run、overlay与debug不进编辑history。

**验收**：E01–E10、S04-01–24与Spec04§8十类浏览器场景全部满足；真实Vue Flow鼠标/handle、一次性PG、完整自动门禁、独立整段复核和rdp-verification不可互相替代。冻结DSL、GraphBuilder/NodeDeps/RunResult/RunContext、公共API/DTO/异常族继续以此前条款为准；本节不增加后端公共签名。

## 2026-10-16 S04-03 复验修复补充

用户在独立rdp-verification发现两处Major后授权修复；复用本计划与§4.22，不增加功能或公开接口。E02/E03/E10曾重新打开，修复结果见[补充报告](../../changelog/workflow-config-redesign/evidence/spec-04/conflict-fix/verification-report.md)，唯一进度仍在原账本。

- [x] 新增13项真实helper/coordinator回归，RED 9失败/4通过；定位旧图删边和已替换/删除父对象的嵌套修改丢失。
- [x] 两处私有guard修复，相关80/80与全量前端1589/165、unit4460、静态/类型/构建通过；冻结签名17通过。
- [x] 限定独立复核无遗留，补充七维验收与文档同步；PG402和原浏览器正常路径按未变化范围复用并明确标识，未声明新跑。
