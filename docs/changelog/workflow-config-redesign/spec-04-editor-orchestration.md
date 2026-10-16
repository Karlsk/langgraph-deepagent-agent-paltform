# Spec 04：编辑状态与编排交互

> 2026-10-16 联合复验补修已完成：纠正S03-18/19报告映射、清理不可达旧编辑链并补充有效覆盖；当前验收见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。

> 状态：已实施、已验收、文档已收口（2026-10-16）。产品尚未上线，无历史版本兼容要求。依赖：[spec 01](spec-01-node-descriptors-consistency.md)、[spec 02](spec-02-output-contract.md)、[spec 03](spec-03-node-forms-references.md)。
> 目标：所有编辑入口产生相同文档结果，Loop和分支结构可见，用户能够定位、修正和撤销操作。
> 2026-10-16复验发现的两处S04-03冲突缺陷已修复并补充验收，当前补充结论见[修复报告](evidence/spec-04/conflict-fix/verification-report.md)。

## 1. 范围与现状

保留Vue Flow与DSL真源，收敛主视图中的变更和草稿状态，交付可见添加、分支顺序、Loop容器和撤销重做。不引入Pinia/另一套持久化图、自动布局平台或新调度语义。

现有`v2Graph.ts:153`以文档投影图并保留baseline/provenance，支持保真三方合并；不能简单删掉这些保护，尤其高级JSON与图编辑的未知字段/声明顺序。Spec 01已统一删除操作与草稿错误；本阶段复用该结果，继续收敛全部变更入口、添加后的选中配置和Loop容器关系。原行号属于产品调查基线。

UUID/显示名已经实施；本阶段不恢复key编辑，也不承诺后端跨版本key不可变。

## 2. 编辑状态与原子变更

S04-01：主文档唯一可提交真源，画布/表单/目录是派生视图。一个用户动作先计算完整next文档，再一次安装并更新revision；失败不写入半份结果。01的删除纯函数直接复用。

建议统一操作：addNode、updateNode、removeNodes、connect/disconnect、setEntry、setCondition/reorderBranches、setLoopMembers、moveNodes、applySnippet、replaceDocument、updateFields。名称不要求照抄，但所有入口共用行为；不建立通用插件命令总线。

S04-02：移动仅改ui_layout；Loop成员改变通过明确操作，不能根据画布位置每次隐式重算body。显示名改变只改name；引用与运行身份不变。

S04-03：高级JSON全文替换先做结构与身份/引用校验，保留已编辑草稿；不得按旧位置猜节点身份。替换成功后重建投影baseline，冲突时给出可修复路径，不自动采用某一来源丢另一侧修改。

S04-04：草稿validity按来源节点key/字段path/弹窗登记，聚合具体阻断原因。分清语法未提交、DSL语义未通过、网络请求中、只读运行等状态；不能用一个全局invalid既阻断保存又永久阻断修复。

S04-05：组件卸载解除其注册的草稿阻断，但未提交文本按明确策略保留/放弃；挂载时实际错误优先。加载/预检/保存的过期响应按文档revision隔离；后台响应不能覆盖用户后来编辑。

S04-06：保存完成安装服务端规范化正文，作为新的clean baseline。预检只提供preview/catalog，不成为用户操作history或悄悄改pin。保存期间提交入口和变更行为遵循现有锁定规则，失败仍可重试。

## 3. 添加、选择与错误定位

S04-07：可见工具栏/节点旁添加入口与右键使用同一描述/操作；新增后选中并打开配置。新output是真实节点，其添加/删除语义来自02；开始仍可作为inputs与entry_point的展示，不强行改成可执行start。

S04-08：从节点旁添加可预览自动连线；若source已有条件出口/Loop约束则不猜替换，明确让用户选择分支或仅添加。不得靠便利操作越过拓扑校验。

S04-09：服务端issue按stable path定位节点、边或字段；高亮、滚动和展示名一致。原key在高级信息可复制，普通文案以name为主，同名消歧。失效引用位置可列举并跳转，不自动清数据。

S04-10：“上次运行”与“临时调试”必须使用准确标签；若未接历史实例就命名临时调试，不能把新调试结果暗示成已持久化历史。本阶段复用已有debug/trace，不新增运行重放。

## 4. 分支表现

S04-11：提供可见分支面板/画布控件，表达source条件边的有序first-match。保存仍为正式Edge.condition，label仅展示。普通无条件fan-out和条件分支按现有合法规则区分，不提供默认出口，不生成恒真兜底边。

S04-12：分支条目可排序，修改是原子更新edges声明顺序；重复/相似边保留身份，不用source/target二元组去重。预检、reload、snippet和全文JSON往返顺序一致。

S04-13：左值用03上下文变量/固定值，操作符仅现有eq/ne/contains/比较/一元/in集合，右值按接受类型编辑。单比较不是AND/OR树，不在UI展示尚不能执行的组合按钮。

S04-14：条件全部未匹配时报错，不提供默认出口。用户须手动创建和配置流程结果：task沿用正式output节点，chat沿用现行Answer出口；缺失时保存校验不通过。不能自动补终点或用空condition/恒真条件绕过校验；用户明确编写的合法条件保持原语义。不可证明发布结果清楚展示；分支数量/端口是展示，不新增branch、end或answer节点类型。

## 5. Loop 容器

S04-15：容器展示既有body成员，移动容器带成员位移仅更新布局；输入/输出handle连接Loop外层，body内部边仍按现行DSL表达。拖入/移出是有预览的成员操作，变更body声明及布局，服务端仍验证。

S04-16：已有成员不会因位置变化自动离组；跨边界边、同图Loop嵌套、成员共享、body fan-out/回边按现行限制拒绝，具体原因定位。改变成员后内部拓扑不完整可保留为草稿待修，不生成隐含执行边。

S04-17：串行foreach/while与parallel的互斥选项来自03；容器展示模式和最大次数，不能把body数组顺序画成执行顺序。多个成员执行顺序仍取正式内部边。

S04-18：删Loop使用01的“保留/连同成员删除”选择；键盘/右键/批量入口一致。被其他节点引用的collected和成员输出保留失效定位，不能自动绑另一节点。

S04-19：历史运行overlay按node_key+execution_id定位，容器移动/同名节点不改变审计身份。分层显示body执行实例，不把不同iteration合并成单次最新值来宣称全部完成。

## 6. 撤销重做

S04-20：基于原子文档变更维护有界history，不记录网络加载、预检catalog、run事件、未提交字符草稿。一个拖拽从开始到结束一个history项；一次批量删除/片段粘贴/全文替换一个项。

S04-21：undo/redo恢复节点、边、body成员、输出绑定、布局与字段声明，不复用已被删除节点的身份生成新节点。history文档隔离嵌套对象；新操作清redo，跨workflow切路由清history。恢复内容必须与当前schema一致，只管理当前契约的文档操作，不支持跨schema转换或恢复。

S04-22：保存成功不能undo服务端版本创建。history仅存可编辑内容；workflow_id、kind与服务端version/status作为文档元信息单独管理，undo/redo不覆盖。保存成功用返回的规范可编辑内容替换当前history项并清redo，保留更早用户操作以供undo；clean baseline取同一规范内容。自动pin/派生outputs等规范化不单列可撤销项，redo回到保存后的当前项时恢复实际规范pin，不恢复提交前暂定pin。向更早history撤销可以恢复用户以前的绑定选择并成为dirty草稿，下次仍创建新version。dirty比较全部持久化可编辑字段（含布局），排除服务端元信息、catalog、preview和运行overlay。publish返回状态/版本更新按相同元信息规则安装；所有history项使用当前格式；切换workflow或加载不符合当前格式的文档时清空history，不做跨schema恢复。保存失败不改变history/clean baseline。增加自动pin在保存时改变→undo→redo→再保存的测试。

S04-23：输入框/代码编辑器焦点下系统文本undo优先，画布快捷键仅在适合上下文执行；弹窗/无效语法草稿下不跨过用户尚未提交内容。macOS Command与其他平台Control按平台规范支持。

S04-24：history只在会话内，数量上限固定为100项，不做跨页持久化恢复。本轮不存生产DSL到第三方工具，不引入新的本地存储保密面。

## 7. 实现触点与任务

重点：`WorkflowDesignerView.vue`、`useWorkflowDesignerV2.ts`、`v2Graph.ts`、`v2IoNodes.ts`的当前文档投影、canvas WorkflowCanvas/Node/条件弹窗/ContextMenu、03控件、debug/overlay、snippet应用。history与变更纯函数宜放workflow层，API和业务视图不反向依赖画布实现。

### A：状态收敛

- [x] E01：列全部编辑入口、状态所有者和revision规则，确认保真基线。
- [x] E02：RED覆盖多入口同结果、未知字段、重复边顺序、组合删除/片段/全文替换。
- [x] E03：实现原子文档变更，复用01删除；canvas变为受控投影。
- [x] E04：RED→GREEN草稿登记/关闭恢复/过期响应/保存baseline。
- [x] E05：RED→GREEN有界undo/redo、拖拽合并、保存后的dirty与版本行为。

### B：编排体验

- [x] E06：可见添加、新节点选中配置、节点旁添加预览与错误定位。
- [x] E07：RED→GREEN分支顺序/未匹配错误/显式结果出口/类型控件与reload保真。
- [x] E08：RED→GREEN Loop容器成员操作、边界规则、整体移动和删除选择。
- [x] E09：overlay/临时debug/同名显示，history不受运行事件污染。
- [x] E10：真实浏览器黄金与边界流程、完整自动门禁、最终回归矩阵。

依赖E01→E02→E03；E04/E05依赖E03；E06–E09可按不重叠模块并行但依赖01–03语义；E10依赖全部。A可单独交付；B未完成时不宣称本spec整体完成。

## 8. 验收

自动化：所有删除入口、入口缺失/body依赖、单次拖拽history、copy/paste/undo、显式output及分支顺序、未知字段合并、两份文档冲突阻断、组件挂载invalid、路由切换和过期请求、保存后undo不回退版本、run事件不进history。

浏览器必测：

1. 工具栏/右键/节点旁三种添加，添加后配置。
2. 真鼠标拖拽与handle连线，删节点/批量删/撤销，reload结果一致。
3. 中文输入法、prompt光标引用、文本undo与画布undo不冲突。
4. 条件排序后实际mock分支改变；全部未匹配时报错，不生成默认出口；未手动配置结果出口时保存被拒绝。
5. Loop拖入/移出、容器整体移动、非法跨边界提示，串并行试运行结果保持。
6. 正式output映射、编辑与撤销结果一致，界面不保留旧投影或转换入口。
7. 保存中阻断、失败重试、JSON错稿修复、关闭重开、切路由dirty守卫。
8. snippet带Loop/ref的UUID冲突、应用和undo原子，既有节点不受影响。
9. 开始运行→overlay→临时debug→历史详情，实例身份/SSE补读不退化。
10. 长图缩放/滚动、多选、菜单边界、表单空间，监控console/network；记录具体失败而非静态推测。

执行总设计后端受影响unit/lint/typecheck、前端type-check/test/build和相关PG快照/pin回归。浏览器使用测试资源，不靠脚本直接改组件内部状态代替用户操作。验收记录列版本、场景、实际结果、未验证项；无截图时可用DOM/网络/日志证据，不宣称像素验证。

## 9. 文档收口与实施状态

2026-10-14设计收口时，S04-01..24及E01–E10仍待实施；Spec 01已交付的删除/草稿仅作为复用资产，未提前计入本阶段。仅一套当前编辑器、文档语义和撤销history；运行历史、SSE补读、准确版本pin继续属于产品功能。

2026-10-15实施准备补充：用户明确“没有默认出口”，要求手动配置结束/Answer结果，否则保存校验不通过；S04-11/14及E07、浏览器第4项已据此同步。沿用当前task output/chat Answer契约，不另增节点类型。实施计划待审阅，尚未开始产品编码。

2026-10-16用户批准九任务计划及§4.22，开始本地当前分支实施。E01已冻结所有权/原子安装规则，并取得已安装Vue Flow合成DOM鼠标事件配方；原生浏览器仍待E10验收。

2026-10-16按用户批准的九任务计划与CONTRACT-v2§4.22完成E01–E10、S04-01–24，独立整段复核、集中修复、七维验收和十类真实浏览器场景均通过。最终unit4460、完整workflow PG402、前端1576/164，workflow覆盖94.225%、受影响前端27模块覆盖99.16%行。中文组合事件为真实浏览器中明确合成的CompositionEvent，未声称操作系统输入法候选窗口验收。没有默认出口或历史兼容层。实现/命令/边界见[最终验收报告](evidence/spec-04/final/verification-report.md)与[唯一账本](evidence/spec-04/progress.md)。

同日用户另行调用rdp-verification，补充复验发现旧图删边与父对象整值替换两处并发修改丢失，S04-03/E02/E03/E10重新打开；用户明确要求修复后，新增13项回归取得9失败/4通过的RED，两个私有检查修复后13/13及相关80/80通过。限定独立复核无遗留问题；最新全量unit4460、前端1589/165及静态/类型/构建通过，workflow覆盖94.225%、受影响前端99.19%行。此前PG402及正常浏览器路径仅按未变化范围复用，未声称本次重跑。两项Major关闭，当前补充验收见[修复报告](evidence/spec-04/conflict-fix/verification-report.md)，此前记录保留其执行时点。
