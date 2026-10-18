# Web UI Spec07 工作流画布工作台实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans；继承用户已确认的当前会话逐任务实施，末尾一次 fresh-context 整段独立复核，之后仅针对补修复核。所有步骤使用复选框追踪。

**Goal:** 收敛工作流设计器的工具栏、画布和面板宿主，交付横向节点卡片，保留现有编排、草稿与运行身份。

**Architecture:** DSL 仍由 useWorkflowDesignerV2 唯一持有；新增私有 Workspace 只管理布局尺寸和显示状态。右侧承载现有结构/问题，底部承载现有运行实例，全文 JSON 改为高级弹窗；业务表单、临时调试与 Task 执行仍走原 modal。节点摘要与实例聚合是纯展示投影，不取运行值推导节点声明。

**Tech Stack:** Vue 3、TypeScript、Element Plus、已安装 Vue Flow、Vitest/happy-dom、V8；不增加依赖。

**Spec:** [Spec07](../../changelog/web-ui-redesign/spec-07-workspace-canvas.md)，上位 [共享规则](../../changelog/web-ui-redesign/README.md)、workflow-config-redesign 总设计及 CONTRACT-v2 §4.19–4.22。

**状态:** 2026-10-18 最新代码探索及计划自检完成；用户已确认宿主过渡内容，**计划已获用户确认，四任务实施及范围内七维验收完成，见[验证报告](../../changelog/web-ui-redesign/spec-07-verification.md)**。基准 `workflow-reimp/4784adc7`，工作区原干净；当前本地分支、无 worktree。

## Global Constraints

- UI07-A–D、T07-01–06及六项验收全部覆盖；范围仅前端、测试及交付文档。不改后端、HTTP/API/DTO、认证、调度、依赖、Pinia、全局窗口系统或持久化字段。
- 产品未上线，只有当前 `schema_version="2"` 契约；Spec07 T07-05的旧版伪输出措辞不授权恢复已删除旧链。仅区分当前开始展示、真实 output/Answer 和 END 终止展示，不加兼容层、转换或历史位置迁移。
- 文档、边声明顺序/condition/重复边身份、Loop body、pin、未知字段、字段草稿、原子 history 和快捷键继续复用前置实现。仅真实编辑写文档；主题、面板开合/尺寸、实例选择不写 DSL/dirty/history/storage。
- 用户于2026-10-18明确选择“采用现有内容填充宿主”：右侧为现有边顺序、分支/Loop结构与问题；底部仅有运行身份时提供现有实例清单，默认收起。节点配置/属性/IO/Secrets/临时调试/试运行保留原弹窗；无空设置/变量/运行结果按钮，不提前交付08–10。
- 顶部保留手动保存、预检、Task测试或原Chat入口、发布、版本；属性/Secrets/导入导出/高级JSON进明确菜单。所有原 disabled/loading/dirty/草稿/只读守卫保持；保存状态可见未保存、保存中、已保存、失败，不宣称自动保存。
- 右宿主 border-box 默认380px，320–480px。默认200px侧栏、380px右宿主、底部收起时，1440×900画布宽≥760px/高≥600px，1280×800宽≥600px；分隔条/边框计入。resize上限=min(480,实际剩余空间−画布最小宽度)，不足320时覆盖；768px右覆盖、既有侧栏收起。底部展开后画布高≥240px，狭小视口互斥覆盖，面板独立滚动。
- 普通卡片 border-box 220px（允许200–240），Loop保留成员包围容器、仅标题区域按卡片层级收敛；Note保留既有用户尺寸。左右handle保留既有无id端口和source/target payload，不改边路由语义。旧坐标/zoom原值保留，新添加继续原anchor/预览路径，不重排图。
- 网络/LLM/DB在单元测试中隔离；浏览器仅自建loopback fake与合成数据。所有原始 evidence 仅本地 Git 忽略，保留失败/成功时间边界。
- 每任务定向 RED→GREEN、type-check和本地 conventional commit；最后全量带覆盖率/耗时一次，所有触及生产模块逐模块行≥80%。不以未测浏览器或历史测试冒充本次通过。

## 前置门槛、当前事实与证据

- workflow-config01：源码 `69b9aa3e` 上线前收口；02：补修 `cf7f0c05`；03：`fc331678`；04：首次 `f75a3dfa`、并发补修 `ec6a42a4`，再经联合收口。四份验收及其最新补充见该目录 README 的当前入口；CONTRACT §4.19描述、§4.20真实output、§4.21含state/binding_mode的consumer候选、§4.22原子编排已交付。
- Web02 `4024acb3`、Web03当前补修 `58714833`已验收；平台header56px、侧栏border-box200px/1280以下覆盖，设计器在剩余flex区工作。现有 NodeConfig/Meta/IO/Secrets 与 WorkflowExecuteDialog 是真实可用入口。
- 最新Spec06全量1789项/191文件、type8.08s/build10.96s证据可复用为未改代码基线：388份source/test/config/dependency SHA256匹配，Node v25.6.1/npm11.9.0；不是本轮重新跑全量。另新跑相关124项/12文件 PASS8.31s，见本地 `evidence/spec-07/baseline-focused.log`；既有Node localStorage参数警告保留。
- 当前主视图常驻420px JSON和多排操作，Canvas上方常驻拓扑块；节点上下端口且卡内列出完整实例。`WorkflowRunOverlay`已有完整实例身份和读取完成态入口，`WorkflowActionsV2`唯一生产消费者是设计器；其props/emits/openExecute沿用，不抽运行控制器。
- 唯一账本 `docs/changelog/web-ui-redesign/evidence/spec-07/progress.md`。本计划的批准、实现、复核、裁决及验收均追加该处，避免多份进度真源。

## Review Focus

1. 实际父区比window窄、resize到临界宽/矮视口：宿主应按实际剩余空间切覆盖，关闭/改尺寸不重挂画布或fit视野；Task1+4测量。
2. JSON迁入Teleport后原capture失效、错稿关闭再开：原文/阻断/离页提示及debug/snippet失效必须保留，不能静默清invalid；Task2真实DOM回归。
3. 同节点多轮失败后成功、子流与实时接收期间折叠：卡片不能宣称全部成功，完整实例不丢，隐藏不卸载或调用停止接收；Task3聚合及Task4事件回归。
4. URL包含userinfo/query/fragment、模板或非法协议、未知节点高级配置：可见摘要和title都不能泄漏凭据或伪造模型/输出声明；Task3安全摘要测试。
5. 同名节点/重复边、Loop成员位移与条件顺序：左右连接改变外观但payload/来源身份/一次undo行为不变，输入/IME仍优先原生操作；Task2/3+4联调。

## Task 1：布局宿主及有界尺寸（UI07-A/B；T07-02/03）

**Files:** 新 `agent-web/src/views/workflow/WorkflowWorkspace.vue`、`agent-web/src/workflow/workspaceLayout.ts`、`agent-web/tests/components/workflow-workspace.spec.ts`、`agent-web/tests/workflow/workspace-layout.spec.ts`；改 `WorkflowDesignerView.vue` 并接现有Canvas/JSON区域。

**Interfaces:** Workspace props `{rightOpen:boolean;bottomOpen:boolean;bottomAvailable:boolean}`，emits `update:rightOpen/update:bottomOpen(boolean)`；slots `canvas/right/bottom`。它不接DSL/运行控制对象。私有尺寸rightWidth=380、bottomHeight=240，仅ref；`workspaceLayout({width,height,viewportWidth,rightOpen,bottomOpen,rightWidth,bottomHeight})`返回实际rightWidth/bottomHeight及rightOverlay/bottomOverlay，所有字段有TS类型。width/height是组件可用区实测值，不从window减猜侧栏；height排除宿主开关条。

- [x] RED：`workspace-layout.spec.ts`锁定默认380、边界320/480、实际width1240与1080的可用画布、resize上限、viewport768强制覆盖、width不足min+320覆盖；bottom展开高度≤height−240，高度不足480覆盖。画布min-width按viewport≥1440取760，否则600，覆盖时不挤压画布。
- [x] RED：`workflow-workspace.spec.ts`模拟ResizeObserver和pointer/键盘分隔条，断言实际约束、单一互斥覆盖/关闭入口、焦点恢复及监听卸载。反复开合保持slot组件同一实例，不发文档/保存/执行事件；隐藏区不可聚焦。窄高互斥取最近显式打开的一侧。
- [x] 运行新增两文件，确认失败为缺少布局行为而非测试搭建错误。
- [x] 实现flex/min-width/min-height:0及有界border-box宿主；分隔条计入宿主尺寸，右/底slot只隐藏不销毁，ResizeObserver/pointer监听完整清理。覆盖区域有准确aria标识、Escape/关闭及焦点恢复，前景EP弹窗优先；不伪称全屏modal、不拦原文本/IME。模板内先接现有内容，Task2完成正式分区。
- [x] GREEN：上述两文件及`tests/views/workflow-layout-cross-path.spec.ts`；`npm --prefix agent-web run type-check` exit0。任务提交 `feat(web): add bounded workflow workspace hosts`。

## Task 2：工具栏、高级JSON与结构问题区（UI07-A/B；T07-01/02/03）

**Files:** 改 `WorkflowDesignerView.vue`、`WorkflowActionsV2.vue`、`canvas/WorkflowCanvas.vue`；新 `WorkflowAdvancedJsonDialog.vue`、`tests/views/workflow-workspace-actions.spec.ts`；补现有 `tests/views/workflow-designer-view.spec.ts`、`workflow-layout-cross-path.spec.ts`、`tests/workflow-publish-v2.spec.ts`和必要dialog测试stub。

**Interfaces:** 复用Task1 slots/v-model。Actions原props `{definition,canEdit,blocked}`、emits executed/live/taskClosed/published/busy/issue及公开`openExecute():void`不变。高级JSON wrapper props `{open:boolean;text:string;readonly:boolean;invalid:boolean}`，emits `request-close`、`restore-focus`（EP closed 后恢复可见触发器）、`input(Event)`、`draft-input(Event)`、`draft-change(Event)`；父页面仍持有jsonText/jsonInvalid和onDocumentInput，不产生第二份文档。preview/warnings原内容放父方slot。

- [x] RED：新工作台动作测试覆盖保存/预检/发布/测试/版本与高级菜单：dirty、各草稿invalid、保存/发布中、publicationRefreshRequired、只读及新建模式禁用规则；通过真实菜单命令证明隐藏按钮不能绕守卫。保留原属性/IO/Secrets/目录/预览导出/导入/复制粘贴/右键入口。
- [x] RED：真实Teleport路径输入错JSON→关闭→打开原文仍在，保存/拓扑/离页继续阻断；修正后恢复原保真全文替换和一次history。capture先于input使debug/snippet失效；中文composition、文本undo不转成图undo。问题折叠仅隐藏列表，严重计数/状态仍可见；点击stable issue展开正确区域并聚焦可见字段，不focus隐藏JSON。
- [x] RED：save返回false显示“保存失败”并保留原草稿/错误，下一次成功才显示已保存，换workflow清本地失败标记。不要把发布或初次读取标为保存中。菜单/结构/主题开合前后definition/ui_layout/dirty/history完全一致且无新增请求；底部隐藏前后Overlay和Actions实例相同。
- [x] 运行新工作台动作测试及被补测试，记录有效行为RED。
- [x] 顶部合并原手动保存/预检及Actions操作；发布备注、版本内容、Chat App选择和详细反馈使用有界浮层，仍由同一个Actions实例持有原请求状态，不把ExecuteDialog装入可销毁popover。发布主动作和原comment/payload不变，当前错误/成功可见，问题点击仍走原issue事件。新增高级菜单只路由到原handler并复用同一disabled表达式。
- [x] 移除常驻全文JSON占宽，高级入口打开私有EP dialog；关闭只隐藏并恢复触发器，原文和invalid仍由父保留，不自动放弃。wrapper显式转发input/change capture，避免Teleport丢草稿源协议。原节点/IO/属性/Secrets/调试modal维持原所有权。右slot接原边声明选择、BranchPanel、Loop/fan-out/join结构和可定位问题，空图显示真实空态，不放后续空按钮；Canvas不再常驻顶上拓扑块。原拓扑slots/事件消费者如有则迁移且同步测试，不修改DSL规则。
- [x] 有run身份时底slot挂同一个WorkflowRunOverlay，默认收起；折叠使用隐藏并持续接收原live props，不自动请求audit或停止接收。右宿主默认打开，底部开关只在存在既有实例内容时显示。布局切换从不调用fitView；显式“适应画布”沿现有Controls触发，原明确添加/issue定位保留。
- [x] GREEN：`tests/views/workflow-workspace-actions.spec.ts tests/views/workflow-designer-view.spec.ts tests/views/workflow-layout-cross-path.spec.ts tests/workflow-publish-v2.spec.ts tests/views/workflow-designer-context-menu.spec.ts`及type-check exit0；提交 `feat(web): organize workflow workspace actions and panels`。

## Task 3：安全节点摘要、实例聚合和左右端口（UI07-A/C；T07-04/05/06）

**Files:** 新 `agent-web/src/workflow/nodePresentation.ts`、`agent-web/tests/workflow/node-presentation.spec.ts`、`agent-web/tests/components/workflow-node-presentation.spec.ts`；改 `canvas/WorkflowNode.vue`、`LoopContainerNode.vue`、`PseudoIoNode.vue`、`EndNode.vue`、`WorkflowCanvas.vue`，必要局部Note样式；补 `tests/components/workflow-canvas.spec.ts`、`workflow-instance-labels.spec.ts`、`workflow-topology-v2.spec.ts`；节点展示由新增测试文件覆盖。

**Interfaces:** 纯函数 `nodeSummary(node:NodeV2DTO):string`；`executionSummary(instances:readonly CanvasExecution[]):{total:number;failed:number;running:number;success:number;other:number}`。只消费已有字段，不请求provider或子流详情、不解析运行样本；Canvas现有nodes/edges/executions和connect payload保持，展示字段不进入applyV2Graph文档。聚合不改projectLiveInstance/projectAuditInstances身份或保存数据。

- [x] RED：摘要按实际文档：LLM/react优先config.provider_ref，其次显式model_name，否则未配置；HTTP从inputs.method/url读取，静态http(s)仅显示方法与origin/省略路径，剥userinfo、全部query/hash，模板/ref/非法URL给不含原值的动态/不可用标签。Python只显示代码节点及行数、不显示代码；子流仅config.workflow_id/version，缺pin标未钉选；Loop模式/body成员数/最大次数、output结果键。未知类型不序列化inputs/config，名称/摘要title均不带被隐藏原始值。
- [x] RED：同一canvas_key多个run/execution/iteration/sub_run混合，聚合保留失败、运行中和其他状态计数，最后成功不清失败；空实例不称执行成功。卡片不渲染完整实例列表，原完整记录由Overlay呈现且身份/轮次/父子流全部保留。调整`workflow-instance-labels`从卡内完整清单契约改为“卡片聚合+Overlay完整身份”联合断言，不删除身份覆盖。
- [x] RED：普通、Loop外层、开始和END handle位置左右；保持既有无handle-id及同一source/target connect payload。输出仍是真实output节点，开始只input/entry展示、END只终止展示；不生成伪执行节点。旧图nodes位置/zoom/重复edges/未知字段投影和保存不变，readonly不发编辑。
- [x] 运行新增纯函数及节点测试，确认失败对应展示/端口/实例要求。
- [x] 最小实现220px中性底色卡片、类型图标/一行摘要/长名称ellipsis与完整名称title；类型色用于图标/小标记、选择/失败/运行边框明确。Loop保留实测成员包围区域及原成员调整按钮，不把容器强制220px；头部精简，完整实例列表移出。Note保留尺寸/文本/缩放resize行为。连接线、点阵、Controls/MiniMap用既有token，局部定位避免重叠，不改全局主题语义。
- [x] GREEN：`tests/workflow/node-presentation.spec.ts tests/components/workflow-node-presentation.spec.ts tests/components/workflow-canvas.spec.ts tests/components/workflow-instance-labels.spec.ts tests/components/workflow-topology-v2.spec.ts tests/components/workflow-run-overlay.spec.ts tests/views/workflow-loop-containers.spec.ts`及type-check exit0；提交 `feat(web): refine workflow node cards and horizontal ports`。

## Task 4：联调、实际浏览器、整段复核与验收收口（UI07-D；T07-01–06）

**Files:** 新 `agent-web/tests/views/workflow-workspace-cross-path.spec.ts`；补现有 `tests/components/workflow-canvas-real-flow.spec.ts`、`tests/views/workflow-designer-real-flow.spec.ts`、`workflow-editor-history.spec.ts`、`workflow-p6-sse-cross-path.spec.ts`及相关测试；更新本Spec/README/agent-web README/本计划，新增 `docs/changelog/web-ui-redesign/spec-07-verification.md`。唯一账本与原始证据在ignored `evidence/spec-07/`。

**Interfaces:** 接Task1–3的宿主slots/展示投影与原事件；不扩展共享请求/API/auth/composable签名。原动作结果、保存规范化/刷新、Task live/executed/audit及片段history继续原路径。

- [x] RED→GREEN：真实主视图+VueFlow模拟服务验证加载旧坐标→开合/resize/主题→DSL/ui_layout/dirty/history不变；真实连线payload、条件重复边重排/保存reload顺序、Loop容器带成员一次位移/undo、片段应用一次undo。运行中折叠再开不卸载、不增加任务请求/监听，不丢多轮/子流实例；跨workflow清旧状态，迟到数据不回写新宿主。
- [x] 定向门禁：`npm --prefix agent-web run test -- tests/views/workflow-workspace-cross-path.spec.ts tests/components/workflow-canvas-real-flow.spec.ts tests/views/workflow-designer-real-flow.spec.ts tests/views/workflow-editor-history.spec.ts tests/views/workflow-p6-sse-cross-path.spec.ts tests/views/workflow-snippet-real-flow.spec.ts --maxWorkers=2`及type-check；提交 `test(web): verify workflow workspace orchestration`。
- [x] 最终全量 `npm --prefix agent-web run test -- --coverage --coverage.provider=v8 --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json --reporter=default --reporter=json --maxWorkers=2`，reportsDirectory/outputFile指向本地Spec07 evidence。逐模块行≥80%，JSON记录慢项；`npm --prefix agent-web run type-check`后顺序`run build`，保存退出码。Node网络guard沿用；Vue/TS范围不机械运行Python编译/后端DB门禁，报告N/A依据；若实际越界则先停受影响范围。
- [x] 真实浏览器仅owned loopback fake：两主题×1440×900/1280×800/1920×1080/768×900，共8组布局，另两主题390×844检查既有入口/关闭与无全页溢出（不要求手机编排）。默认侧栏200/右380/底收起，测实际`.vue-flow` CSS宽高，1440≥760×600、1280宽≥600；1440/1280测resize上下限及父区临界尺寸，768测侧栏收起/右覆盖可关闭。两主题底部展开/resize后画布高≥240，矮视口互斥覆盖、独立scroll、Controls/MiniMap不重叠。
- [x] 两主题1440及768实际鼠标/handle验证拖拽、缩放/平移、左右连线、Ctrl/Command多选、Loop整体移动/成员预览取消和确认、撤销重做一次原子、条件分支顺序、添加预览与片段往返；开合右面板/主题/底部时viewport transform保持（用户明确fit或原显式定位除外）。保留旧布局，保存reload不重排节点。
- [x] 浏览器高级菜单→JSON错稿→关闭重开/继续修复→保存；属性/IO/Secrets/节点配置及debug真实浮层可达，Tab/Enter/Escape/焦点恢复、文本undo优先和中文composition不触发画布快捷键。实际输入法无法自动化的部分明确区分真实手测与composition事件模拟，不据模拟冒称OS IME通过。长名称/安全URL摘要/未知节点/多轮失败+成功与子流实例、dirty试运行被阻断、保存失败重试均有证据。console/network无新增异常，预期合成错误单列。
- [x] 一次fresh-context整段独立代码复核覆盖完整变更/跨Task接口及五项Review Focus。真实分级Critical/Important集中TDD修复并重跑受影响门禁；后续只针对修复复核，不重复同范围整段review。保留所有Declined理由/成本及延期Minor，阻断未清不能宣布通过。
- [x] **清执行器临时workspace前**，将命令/退出码、任务映射、裁决/复核、代码/测试/依赖/环境指纹和浏览器截图复制到项目evidence并核对可读；随后回rdp-imp，按acceptance.md交接rdp-verification七维验收。全部必需PASS或有依据N/A后同步Spec任务框/当前状态、导航、报告、计划和前端规范，提交 `docs(web): verify workflow workspace delivery`。
- [x] 最后才按finishing流程执行既定“保留当前本地分支”，不push/merge；只关闭owned测试页、恢复原主题/视口、停止并核实owned服务与清自己的scratch。evidence不删除、不force-add，用户文档/凭据/数据不清理。

## 自检与交付批准

覆盖：UI07-A→1/2/3，B→1/2，C→3，D→4；T07-01→2/4、02→1/2/4、03→1/4、04→3/4、05→3/4、06→2/3/4；六项验收均由定向行为+真实浏览器/全量门禁承担。Task1只交布局；Task2决定内容路由并保留所有业务owner；Task3只改节点展示；Task4联合验收与收口。接口前后一致，不引入新业务状态机或后续设置/运行结果/变量功能。

宿主过渡方案已获用户确认；此确认仅针对该选择，**具体书面计划已于2026-10-18获用户明确“确认开始实施”批准**。批准后采用已保留执行方式和工作区，不再重问同一选择。


## 交付记录（2026-10-18）

实现提交cc46d41f、9a7384e3、21051ea5、2440acdf，整段复核两项Important集中修复2d7a434c。最终1835/197、type5.32s/build7.22s通过，11触及生产模块行100%，原始V8函数/分支数据与浏览器限制如实保留。一次fresh-context整段复核后未再重复整段评审；12组实际EP焦点/背景Delete/关闭恢复及4组历史鼠标关闭通过。其余双主题布局/实际编排矩阵、全部裁决与七维证据见验证报告。保持当前本地分支、无worktree、无push/merge；evidence本地保留并忽略。


## 后续复验补修（2026-10-18，用户授权“修复”）

- [x] 保留`95349077`后的复验FAIL：缩放进入右/底覆盖会抢走弹窗焦点并允许背景Delete，1项Major/P2。原始诊断/截图继续保存在ignored evidence。
- [x] 当前会话TDD补修：7项有效RED；共享可见弹窗判定、异步focus前后守卫、Delete/Backspace与IME守卫，原composable签名不变。新增inactive弹窗回归，定向46项通过，原两项失败诊断通过。源码提交`7ea2912c`。
- [x] 全量1847/197、type8.56s/build9.26s通过，13生产模块行100%；两主题×右/底切换×三种弹窗12组实际浏览器通过，原正常画布删除仍可用并取消验证。
- [x] 一次修复范围独立复核无遗留问题，不重做原整段评审；当前397份源码/测试/依赖/配置指纹保存于`focus-fix/snapshot.json`，最新七维与历史FAIL边界同步验证报告、Spec及导航。
- [x] 自建服务按身份确认后停止/端口关闭，自建标签页关闭，原主题/视口恢复；evidence本地保留并忽略。继续当前本地分支，无worktree、push/merge/deploy。
