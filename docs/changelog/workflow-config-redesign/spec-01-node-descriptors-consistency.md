# Spec 01：节点描述统一与配置一致性

> 状态：已跟踪源码已实现并验收；2026-10-14 S01-11/13 历史参数补修完成。当前工作区前端仍受用户未跟踪副本语法错误阻断，详见补修记录。基线：`f0ec797b`；依赖：[总设计](00-overall-design.md)。
> 目标：用户已填写的配置不因其他区域编辑丢失；已知节点在预检、保存、编译、目录和调试中具有一致的静态语义。

> **2026-10-13 实施准备**：用户已授权按本 spec 实施，并明确使用本地 `workflow-reimp` 分支、不使用 worktree。[基线](evidence/spec-01/baseline/README.md)通过；[契约定向修订提案](spec-01-contract-proposal.md)与[实施计划](../../superpowers/plans/2026-10-13-workflow-config-redesign-spec-01.md)已获用户确认，权威契约已定向同步。N01–N09 已实现、独立终审并完成七维验收；见[执行账本](evidence/spec-01/progress.md)与[验收报告](evidence/spec-01/final/verification-report.md)。spec 02–04 继续未实施、未冻结。

## 1. 范围与前提

先修确定的数据一致性问题，再集中节点描述。保留开放 Node.type/config、插件工厂、UUID/旧 slug 双合法、显示名编辑和现行 v2 运行。

本 spec 不引入真实 output 节点、不改工作流结果投影、不重做全部表单、不新增节点类型、不恢复节点改 key。针对删除只实现统一的必要操作和反馈；完整命令历史与撤销重做由 spec 04 接管，不另建重复框架。

## 2. 代码事实

- React 的 advanced/agent 分区共同调用 mergeConfig，删除范围是两分区联合键集：`agent-web/src/views/workflow/panel/LlmNodeForm.vue:127`。
- 模型选择 getter 可显示反查目录项，但不写 provider_ref：同文件 `:80`。
- max_tokens/top_p/extra_params 在客户端不同装配路径落实不一致：`app/workflow/nodes/llm_node.py:370`。
- 默认输出分别存在于节点类、validation 与前端：`app/workflow/validation.py:935`、`:961`、`agent-web/src/views/workflow/canvas/nodeCatalog.ts`。
- 保存形状/安全准入主要显式处理 HTTP/Python，工厂构造不等价于保存验证：`app/workflow/api.py:290`、`app/workflow/graph_builder.py:280`。
- 节点输出 list/无fields object检查与工作流检查不一致：`app/workflow/nodes/base.py:197`、`app/workflow/outputs_contract.py:26`。
- 最新删除修复已清边与output source，但入口、Loop和引用需要处理；画布删除未统一调用相同路径：`WorkflowDesignerView.vue:162`、`:434`。

## 3. 行为要求

### 3.1 配置编辑

S01-01：每个分区仅替换自己拥有的字段，保留其他分区和未知合法字段；清除字段只清当前字段。连续编辑 Agent 参数、端点、提示词，配置无交叉丢失。

S01-02：普通模型选择必须显示真实 provider_ref；环境路径作为明确独立状态展示，不能仅根据同名model反查造成已绑定错觉。加载失败可重试，过期加载结果不覆盖新选择。

S01-03：节点参数采用显式覆盖值；0不得当未设置。第一步保证现有v2有效值传到正确client，spec 02/03再定义新模式的“跟随模型默认”表示。不能在无版本语义下改变旧LLM的0.7默认行为。

S01-04：所有公开参数具有装配测试：temperature、max_tokens、top_p、extra_params、retry。冲突参数和供应商不支持项应给出明确字段错误；不静默丢弃、不重复配置SDK与节点重试。model输出和审计反映实际解析模型身份。

### 3.2 删除与草稿

S01-05：右键、面板、键盘、批量删除使用同一删除操作；节点、相关控制边、节点位置和output source原子更新。先计算完整新文档，再安装，禁止分两步形成可观察中间态。

S01-06：删除当前入口时entry_point清空并定位“请选择入口”，不猜另一个节点。删除body成员时从对应body声明移除，剩余拓扑若不合法应定位。删除有body的Loop时须明确选择“保留成员”或“同时删除成员”，取消无变化；保留成员后不能暗中创建跨边界边。

S01-07：下游ref、模板和输出草稿引用不静默删除或改写为null。保留原值，以失效引用定位让用户修正；workflow.outputs声明不自动抹掉。删除前显示受影响的使用位置，确认使用项目既有useConfirm。对普通无依赖节点无需额外多轮确认。

S01-08：字段的语法草稿错误与DSL语义错误分开：语法草稿必须保留，可修复或显式放弃；合法JSON但缺引用/入口的文档允许继续编辑，由预检/保存阻断。组件重挂不能覆盖真实子表单错误，关闭重开不能残留已销毁区域的锁。

### 3.3 节点描述

建议描述结构（接口名称在实施前冻结）：

| 项 | 内容 |
|---|---|
| type / revision | 注册身份与描述版本；不含凭据 |
| config_schema / defaults | 由节点Pydantic模型生成约束和默认；静态代码schema是描述数据 |
| input_slots | 参数名、接受类型、必填/互斥规则、是否支持ref/模板 |
| output_mode | fixed / declared / dependency / response-schema |
| default_outputs | 固定默认契约的隔离副本 |
| capabilities | 临时debug支持、特殊拓扑、副作用提示；不夸大token流资格 |
| editor_hints | 基础控件种类/分区；专用复杂表单仍由前端实现 |
| static_check | 纯函数，不构造网络client、不调用工具、不写数据库 |

S01-09：内置六类均有描述，注册描述和构造类的type一致。factory保持统一lookup；不能让注册自动加载网络资源或增加宿主core依赖。插件需提供最小语义描述，复杂UI可仍用高级JSON；未注册类型在保存/预检时明确拒绝，不能保存成功后才报unknown type。此项改变现行未知类型准入，须同步权威契约。

S01-10：默认输出和输入接受类型单源，节点、目录、静态校验共用；前端消费服务端描述并保留专用表单映射。不依赖两套常量长期人工同步。

S01-11：纯静态检查供PUT/preview/build/debug/snippet共用，但检查策略必须区分新提交准入与已提交快照执行；统一ValidationIssue(code/path/phase)。新提交的已知节点配置严格检查，历史v2冷编译及其子流闭包不得重新套用会改变原合法范围的新增规则。历史保留原配置模型/动态门禁；新增安全准入按权威契约单独界定，不以“描述统一”自动追溯改变。静态检查不能替代provider/子流服务解析，也不能绕过HTTP/Python安全准入。

S01-12：对v2容器输出收紧采用显式兼容策略：先补list/object检查差异测试，确认现行CONTRACT修改；若会改变历史合法快照的实际语义，则仅在spec 02的新schema生效。json仍是黑盒，不把它误改为object。

S01-13：默认字段单源必须保留版本语义：v2固定输出、配置默认与插件构造约定可由描述引用，但不能随最新描述revision重解释历史正文。修正明确未应用的模型参数属于有意bug修复，须逐参数记录历史行为变化和回归；任何字段收紧、默认改变或容器检查变化均不得混入同一“整理常量”动作。01完成前就验证旧published快照、旧子流pin与插件的热/冷编译，02再验证跨schema兼容。

## 4. API 草案

建议新增认证只读 `GET /workflows/node-types`，沿用现有宿主API信封、登录依赖和限流，返回描述集合与revision；路由必须在动态 `{workflow_id}` 捕获之前或采用不会歧义的路径。

- 仅暴露schema/defaults/能力，不包含provider凭据、环境值或实际用户配置。
- 注册中心初始化后的描述不可随单个请求原地改变；返回隔离值。
- 不做DB迁移；目录加载失败可以保留现有文档，但不伪装成最新权威描述。
- 六类普通编辑器初始配置逐步从描述产生；前端不必在本阶段替换全部控件。

## 5. 实现触点

后端：`app/workflow/nodes/factory.py`、六类节点config/defaults、`validation.py`、`catalog.py`、`nodes/base.py`、`outputs_contract.py`、`graph_builder.py`、`api.py`；调试/snippet通过既有校验入口接入。优先新增最小描述模块，避免继续扩大api.py/validation.py。

前端：`LlmNodeForm.vue`、`NodeConfigPanel.vue`、`WorkflowDesignerView.vue`、`useWorkflowDesignerV2.ts`、`nodeCatalog.ts`、`labels.ts`、`useProviderModels.ts`及API/types。删除纯函数在01建立，04复用。

宿主模型工厂须按现有service facade使用；禁止workflow引擎直接import provider store或自行开session。

## 6. 任务与依赖

- [x] N01：以当前UUID/slug/删除/空行行为建回归基线；确认需要修改的冻结条款。
- [x] N02：RED覆盖React交叉编辑、模型显示路径、参数传递和加载重试。
- [x] N03：修分区合并、模型选项状态与client参数装配，GREEN。
- [x] N04：RED覆盖四个删除入口、入口/Loop/输出/下游引用与挂载错误状态。
- [x] N05：实现最小原子删除与草稿错误所有权，GREEN。
- [x] N06：RED覆盖注册描述、默认契约隔离、未知类型、静态准入与目录一致。
- [x] N07：实现共同描述、纯静态校验及只读接口；接入既有路径。
- [x] N08：前端消费描述生成默认值，固定/声明/依赖输出来源可识别。
- [x] N09：门禁、真实浏览器和受影响集成验证；更新验收事实。

N02→N03、N04→N05、N06→N07严格RED/GREEN；N03与N05可并行；N08依赖N07。不得用通过旧测试代替新反例失败记录。

## 7. 验收

自动化用例至少包括：React两分区双向编辑后保留、未识别合法字段保留、两provider同模型名、环境模式、temperature=0、每项参数、未知节点预检失败、描述与正式输出一致、各删除入口结果相同、Loop两种删除选择、失效ref仍可定位、组件首次invalid不被mounted false覆盖。

复用资产：`tests/unit/workflow/nodes/`、`test_dsl.py`、`test_validation.py`、`test_api.py`（若实际文件族不同按现有定位）、`agent-web/tests/components/workflow-node-forms-v2.spec.ts`、`tests/views/workflow-io-nodes.spec.ts`、`tests/views/workflow-designer-v2.spec.ts`。

后端unit/lint/typecheck、前端type-check/test/build均通过，覆盖率按总设计执行。浏览器必须验证编辑Agent参数→高级配置→保存重载、模型选择→实际mock调用、键盘/右键/批量删除、无效JSON关闭与修复、同名显示名选择。若浏览器受环境限制，验收标“未完成”，不得以静态推断替代。

完成结果：现行v2行为保留；01引入的准入变化已有权威契约更新；本阶段无数据库数据迁移，产品简单表单仍由03交付。


## 8. 2026-10-14 验收收口

- [x] N01–N09、S01-01..13 的任务门禁与新行为 RED→GREEN 已完成。
- [x] 独立终审 Important 2 经一次修复闭环；无遗留 Critical/Important/Minor。
- [x] 后端 4163 unit、前端 1418 tests、一次性 PostgreSQL 45 integration；lint/typecheck/compileall/type-check/build 通过。
- [x] workflow 覆盖率94.47%（≥80%）；三个新增前端核心模块语句/行100%，实际范围见报告。
- [x] 真实浏览器完成连续编辑/保存重载、环境与同名 Provider 实际 fake 调用、四类删除、Loop 三策略、无效 JSON 保留/修复、同名变量选择。
- [x] 历史 published/root/子 pin 的冷热执行与正文/hash/事务零改写；公共签名、依赖方向与目录无凭据检查通过。

[七维验收](evidence/spec-01/final/verification-report.md)、[独立终审](evidence/spec-01/final/independent-review.md)、[持久证据入口](evidence/spec-01/final/README.md)。工作保留在本地 workflow-reimp，未 push/merge/deploy；没有产品数据库迁移。原代码事实和前期审批记录保留调查时点边界。


## 9. S01-11/S01-13 后续验证与补修（2026-10-14）

只读再验证发现旧 Provider extra_params 的保留键及 token 双表示在实际装配时被新增门禁拒绝，推翻原历史兼容验收的覆盖完整性。用户随后要求“修复后commit”。新增35回归先RED，扩展PG3场景先RED，再最小修复装配：旧保留键不参与client配置，Provider资源权威、SDK retry0，新提交继续字段级拒绝；token预算按原max_tokens映射优先，0保真；不改正文/hash/公开签名。

修复后独立限定复核C0/I0/M0通过，87专项/4198全量unit/PG48通过；已跟踪前端只读导出1418 tests、typecheck/build通过。当前工作区未跟踪的v2IoNodes 2.ts存在语法错误，force typecheck仍FAIL，未修改或提交；不将已跟踪源的通过结果称为当前工作区整体通过。完整证据见 [补修验收](evidence/spec-01/history-compat-fix/verification-report.md)；原第8节数字保留之前时点。
