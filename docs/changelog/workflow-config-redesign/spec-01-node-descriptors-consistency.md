# Spec 01：节点描述统一与配置一致性

> 2026-10-16 联合复验补修已完成：纠正S03-18/19报告映射、清理不可达旧编辑链并补充有效覆盖；当前验收见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。

> 状态：已实施、已验收、文档已收口（2026-10-14）。产品尚未上线，无历史版本兼容要求；依赖：[总设计](00-overall-design.md)。
> 当前接口定义以[权威契约§4.19](../workflow-reimp/CONTRACT-v2.md)为准。[已批准修订记录](spec-01-contract-proposal.md)已归档，不是第二份实施spec。
> 目标：用户已填写的配置不因其他区域编辑丢失；已知节点在预检、保存、编译、目录和调试中具有一致的静态语义。

> **2026-10-13 实施准备**：用户已授权按本 spec 实施，并明确使用本地 `workflow-reimp` 分支、不使用 worktree。[基线](evidence/spec-01/baseline/README.md)通过；[契约定向修订提案](spec-01-contract-proposal.md)与[实施计划](../../superpowers/plans/2026-10-13-workflow-config-redesign-spec-01.md)已获用户确认，权威契约已定向同步。N01–N09 已实现、独立终审并完成七维验收；见[执行账本](evidence/spec-01/progress.md)与[验收报告](evidence/spec-01/final/verification-report.md)。Spec 02–04设计已收口、待实施。

## 1. 范围与前提

先修数据一致性，再集中节点描述。保留开放Node.type/config、插件注册、slug/UUID当前值域、显示名编辑与节点运行。后续按一套当前契约演进，不设历史版本兼容门禁。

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

S01-03：节点参数采用显式覆盖值，0不得当未设置。本阶段已实现参数正确装配，当前LLM配置默认temperature=0.7。Spec 02统一为“省略表示跟随资源默认”，Spec 03消费该表示；直接调整当前契约，不增加旧默认兼容分支。

S01-04：所有公开参数具有装配测试：temperature、max_tokens、top_p、extra_params、retry。冲突参数和供应商不支持项应给出明确字段错误；不静默丢弃、不重复配置SDK与节点重试。model输出和审计反映实际解析模型身份。

### 3.2 删除与草稿

S01-05：右键、面板、键盘、批量删除使用同一删除操作；节点、相关控制边、节点位置和output source原子更新。先计算完整新文档，再安装，禁止分两步形成可观察中间态。

S01-06：删除当前入口时entry_point清空并定位“请选择入口”，不猜另一个节点。删除body成员时从对应body声明移除，剩余拓扑若不合法应定位。删除有body的Loop时须明确选择“保留成员”或“同时删除成员”，取消无变化；保留成员后不能暗中创建跨边界边。

S01-07：下游ref、模板和输出草稿引用不静默删除或改写为null。保留原值，以失效引用定位让用户修正；workflow.outputs声明不自动抹掉。删除前显示受影响的使用位置，确认使用项目既有useConfirm。对普通无依赖节点无需额外多轮确认。

S01-08：字段的语法草稿错误与DSL语义错误分开：语法草稿必须保留，可修复或显式放弃；合法JSON但缺引用/入口的文档允许继续编辑，由预检/保存阻断。组件重挂不能覆盖真实子表单错误，关闭重开不能残留已销毁区域的锁。

### 3.3 节点描述

已实现描述结构（精确DTO定义集中于权威契约§4.19）：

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

S01-11：纯静态检查供PUT/preview/build/debug/snippet共用，统一ValidationIssue(code/path/phase)。已知节点配置按节点模型检查，debug/snippet只检查实际相关范围。provider/子流服务解析及HTTP/Python安全准入仍执行。当前代码的submission/snapshot入口区分见权威契约；历史兼容不再是后续验收目标，Spec 02统一当前静态规则。

S01-12：本阶段已建立节点与工作流容器检查差异的回归。Spec 02统一list/object输出检查，不增加新schema或旧规则分支；json保持黑盒，不推测对象子字段。

S01-13：默认字段、配置模型与运行契约保持单源，发布正文/hash和子流pin保持准确；描述revision标识内容，不替代版本身份。模型参数装配、注册隔离、热/冷编译和实际runnable已有回归。后续只验当前契约与产品功能，不要求跨schema或旧版本兼容。

## 4. 已实现 API

已实现认证只读 `GET /workflows/node-types`，沿用宿主信封、登录依赖和限流，返回描述集合与revision；路由注册在动态 `{workflow_id}` 之前。

- 仅暴露schema/defaults/能力，不包含provider凭据、环境值或实际用户配置。
- 注册中心初始化后的描述不可随单个请求原地改变；返回隔离值。
- 不做DB迁移；目录加载失败可以保留现有文档，但不伪装成最新权威描述。
- 六类普通编辑器初始配置逐步从描述产生；前端不必在本阶段替换全部控件。

## 5. 实现触点

后端：`app/workflow/nodes/factory.py`、六类节点config/defaults、`validation.py`、`catalog.py`、`nodes/base.py`、`outputs_contract.py`、`graph_builder.py`、`api.py`；调试/snippet通过既有校验入口接入。优先新增最小描述模块，避免继续扩大api.py/validation.py。

前端：`LlmNodeForm.vue`、`NodeConfigPanel.vue`、`WorkflowDesignerView.vue`、`useWorkflowDesignerV2.ts`、`nodeCatalog.ts`、`labels.ts`、`useProviderModels.ts`及API/types。删除纯函数在01建立，04复用。

宿主模型工厂须按现有service facade使用；禁止workflow引擎直接import provider store或自行开session。

## 6. 任务与依赖

- [x] N01：以当前身份/删除/空行行为建回归基线；确认需调整的契约。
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

完成结果：配置一致性、节点描述和准入变化已实现并同步权威契约；产品简单表单由03交付。本次文档收口不修改代码或数据库。


## 8. 当前验收与文档收口（2026-10-14）

- [x] N01–N09已实现，核心行为RED→GREEN、独立终审及参数补修闭环。
- [x] 最新全量复验：后端4198 unit、前端1418 tests/127 files；compileall、lint/typecheck、前端type-check/build通过。
- [x] workflow覆盖94.47%，llm_store100%，provider_service88.89%；前端新增核心模块语句/行100%，分支94%。
- [x] 此前真实浏览器覆盖连续编辑/保存、模型fake调用、四类删除、Loop三策略、JSON草稿和同名选择；此次核对相关前端源码指纹一致，没有重新跑浏览器。
- [x] 此前PG48项实际验证保存/版本/pin/事务与runnable；此次核对补修源码指纹一致，没有重新跑PG。
- [x] 用户明确产品尚未上线；01–04和总设计取消历史兼容要求。有效DTO/接口集中到权威契约，提案归档。
- [x] 10份未跟踪副本已清理，当前工作区前端类型检查通过；旧报告中的失败说明仅保留执行时点。

[当前收口报告](evidence/spec-01/prelaunch-closeout/verification-report.md)、[原终审](evidence/spec-01/final/independent-review.md)、[参数补修](evidence/spec-01/history-compat-fix/verification-report.md)、[执行账本](evidence/spec-01/progress.md)。旧实验与验收记录不改写；Spec 02–04仅设计收口，尚未实施。
