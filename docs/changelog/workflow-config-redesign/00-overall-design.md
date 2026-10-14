# Workflow 配置与编排改造：总设计

> 状态：总体设计；spec 01 已实现并验收（2026-10-14 收口），spec 02–04 未实施、未冻结；创建日期：2026-10-13；基线：`f0ec797b`。
> 本文的目标方案尚未替代 [CONTRACT-v2.md](../workflow-reimp/CONTRACT-v2.md)。导航与授权边界见 [README](README.md)。

## 1. 用户问题与改造范围

用户认可 Go workflow 的节点配置和编排方式，希望 Python 保留丰富功能，同时降低配置成本。产品目标是：简单 LLM、HTTP、Python 和子流流程可以通过普通表单完成，用户不用理解 LangGraph 通道、原始 ref 数组、输入与静态配置的内部划分；复杂循环、并行、版本钉选和调试继续可用。

推荐渐进改造，局部重做节点配置和编辑状态层。保留 LangGraph、VarPool、统一值解析、版本快照、运行闭包冻结、审计、SSE 和正式 runnable 复用。当前问题不构成整体重写调度器的理由。

不纳入本轮：持久化任务恢复、跨机器调度、人工审批续跑、强取消、嵌套 Loop/body fan-out、列表元素 schema/索引引用、AND/OR 条件树、Neo4j/assign/merge、直接知识检索/工具新节点。资源驱动表单可以复用已有 MCP 能力，但不顺带扩展节点集合。

## 2. 最新代码事实与差异

下列路径均相对项目根；行号是本次基线定位，不是永久接口编号。

| 事实 | 证据 | 对方案的影响 |
|---|---|---|
| Node 保留 inputs/config/outputs，节点 type 是开放字符串 | `app/workflow/dsl.py:168` | 不把运行值与静态配置合并成一个字典；专用表单隐藏内部划分 |
| 六种内置类型，插件统一注册 | `app/workflow/nodes/factory.py:65` | 描述注册附着既有工厂，不改成 Go 封闭 type switch |
| 新节点 UUID，旧 slug 继续合法，单节点 key 只读 | `agent-web/src/views/workflow/WorkflowDesignerView.vue:454`、`app/workflow/dsl.py:19` | 不做存量 ID 迁移；显示名编辑与身份分离 |
| 全文替换可替换节点身份；UUID 正则只检查外形 | `agent-web/src/composables/useWorkflowDesignerV2.ts:146` | 不宣称后端跨版本身份不可变；不新增自动 UUID 校正 |
| 显示名翻译已加入 | `agent-web/src/workflow/labels.ts:8` | 继续使用同一展示层；补同名消歧和剩余原 key 表面 |
| 删除已清边、解绑 output source，但未统一所有入口/依赖 | `agent-web/src/views/workflow/WorkflowDesignerView.vue:162`、`:434` | 先统一删除行为；显式处理入口、Loop 成员、数据引用 |
| 空输出草稿行是 warning，完整输出声明仍受后端门禁 | `agent-web/src/workflow/v2Outputs.ts:53` | 区分语法草稿与执行契约，不以空行 warning 保证保存成功 |
| React 配置分区使用联合删除键集 | `agent-web/src/views/workflow/panel/LlmNodeForm.vue:127` | 先修分区数据丢失 |
| 模型参数声明与环境/provider 调用路径不同 | `app/workflow/nodes/llm_node.py:370` | 统一参数装配，UI 不显示无法落实的覆盖 |
| Python outputs 必须声明，但常规面板只读 | `agent-web/src/views/workflow/panel/PythonNodeForm.vue:9`、`NodeConfigPanel.vue:56` | 输出按来源区分，Python 可声明，不统一只读 |
| 子流可选快照，inputs_mapping 仍为 JSON | `agent-web/src/views/workflow/panel/SubWorkflowNodeForm.vue:48` | 获取所钉快照契约后自动生成参数行 |
| output 字段引用在 UI 布局；运行仍为同名终端投影 | `agent-web/src/workflow/v2IoNodes.ts:1`、`app/workflow/graph_builder.py:513` | 新输出引用必须成为正式执行数据 |
| V-23 要求唯一终端提供者 | `app/workflow/validation.py:1029` | 互斥分支同名输出需要新证明规则 |
| LLM 实际固定返回 response/model/tokens | `app/workflow/nodes/llm_node.py:179` | 改 node.outputs 不等于开启结构化生成 |
| 生产核心 compile 未传 checkpointer | `app/workflow/graph_builder.py:239` | SSE 补读不承诺执行恢复，本轮不改变 |

最新提交已解决“单节点改 key 后遗漏输出绑定”的原问题路径：该路径已移除。剩余工作是删除、导入、复制和全文编辑的关联一致性，不恢复 renameNodeKey。

## 3. Go 可借鉴与不可照搬的边界

| 机制 | Go 事实 | Python 目标 |
|---|---|---|
| 专用资源选择 | 模型/MCP/知识库/子流选择和参数行；`web/src/views/workflow/NodeInspector.vue:58`、`:1445` | 在现有节点上采用资源控件，保留宿主服务端解析 |
| 输出映射 | End 按 name/ref 构造 JSON；`internal/workflow/service/executor.go:634` | 按正式 ref 取原类型值，不转字符串池 |
| LLM 字段声明 | 附加 JSON 指令、解析校验；`executor.go:133` | 供应商支持时使用结构化接口，否则明确 JSON 模式与校验 |
| 顺序执行 | 每 run 单路径游走；`service/execute.go:187` | 保留 Python fan-out/join/Loop，不改成 Go 游走 |
| 发布 | 只切状态；`service/service.go:793` | 保留不可变快照与 App pin |
| 变量候选 | 祖先候选与一级下钻 | 复用 Python 确定执行和作用域证明，不仅算普通祖先 |

Go 同样存在改 key 不改模板、部分更新校验不足和类型探针边界等静态问题。表单体验是参照，不把其执行边界或未覆盖情况变成目标契约。

## 4. 共享设计规则

### 4.1 节点身份与文档真源

- 新建节点继续生成 UUID；已有 slug 保留。引用、边、审计和快照使用 key，名称只展示。
- 显示名允许重复；选择列表用类型或短 key 消歧，实际选择仍用完整 key。
- DSL 文档是唯一编辑真源；画布是投影。不要把多个 Vue Flow 副本当独立可提交真源。
- 普通单节点编辑禁止改 key；全文导入按替换文档校验，不声称能辨识“改 key”和“删旧建新”。
- 保留未知字段的现有保真能力；草稿失效时保留用户输入，不自动清空配置。

### 4.2 节点描述

建立共同描述来源，集中已知节点的 config 模型、输入槽、默认值、输出来源、控件提示和能力；让保存、预检、目录、编译和调试复用。配置保持开放承载，已知类型按自身模型严格校验。

输出来源划分：固定（只读）、用户声明（Python/结构化结果）、依赖派生（所钉子流）、响应声明（HTTP）。自动推导不得把执行样本误当成所有路径的永久 schema。

服务端描述提供语义，前端可保留专用控件与布局；不建设表达任意 UI 的远程脚本平台。

### 4.3 值与引用

内部保持 `{ref: [...]}` 原类型引用与 `${...}` 文本模板两种语义。普通表单呈现“固定值 / 引用变量 / 文本插值”，不要求用户填写数组。变量候选带消费位置、类型和作用域；服务端正式校验仍是最终结论。

缺失引用不能静默变 null。无候选显示原因；json 黑盒不伪造子字段，列表索引不在本轮加入。

### 4.4 输出

推荐引入真实 task `output` 节点：输入字典为结果字段绑定，outputs 为推导后的字段契约。节点解析绑定并产出结果，随后汇入工作流结果；UI 位置只在 ui_layout。

多条互斥成功路径允许各自提供同名同类型字段；可能共同执行的输出节点不能重复写同一字段。并行同名写需要用户增加明确汇总，本轮不新增 reducer 配置。必填证明复用拓扑事实，不按画布输出数量推断。

### 4.5 模型

普通路径选择 provider 模型引用，高级路径明确选择环境配置。显示的选择必须对应实际存储路径；单次节点覆盖按供应商能力装配，未覆盖值跟随资源默认，零值保真。

LLM 的结构化结果必须由生成、解析、校验共同实现，不能仅修改 outputs 声明。文本 Answer 与业务结构化结果分开。

## 5. 待冻结决策及推荐默认

这些是设计决策，不是当前实现事实；实施依赖其书面确认及权威契约同步。

| 编号 | 决策 | 推荐默认 | 影响 |
|---|---|---|---|
| D01 | 输出执行形态 | 真正 task output 节点，使用 Node.inputs/outputs | DSL、编译、发布证明、目录、调试、snippet |
| D02 | DSL 兼容策略 | 新映射 task 用 schema_version="3"；v2 历史按原语义执行，显式转换生成新 draft | 不可变快照、pin、导入、运行缓存 |
| D03 | 多出口冲突 | 互斥同名同型可用；可能共执行同名拒绝 | 拓扑证明和运行兜底 |
| D04 | LLM 结构化结果 | 新 task 模式使用 result 对象，模型/token 元信息保留；标记 chat Answer 的节点保持文本 | 节点契约与表单 |
| D05 | 描述对外提供 | 认证只读节点描述接口，稳定 revision；专用表单消费语义描述 | API/前端 DTO |
| D06 | 子流参数来源 | 认证只读所钉版本契约，不用当前定义代替历史 | 快照安全加载/参数控件 |
| D07 | 删除依赖 | 删除边和布局；数据引用保留为可定位错误；不自动删使用方、不猜新入口；含 body 的 Loop 单独说明 | 原子编辑与用户确认 |
| D08 | 规模边界 | 四份实施 spec，复杂类型/调度/新业务节点另立项 | 防止把交互改造变成引擎重写 |

若不接受 D02 的历史执行保留，必须先确认实际存量及 pin 使用情况，再制定统一重建方案；不能从 2026-09 的“无线上数据”推断现在仍无数据。未做数据盘点前不得清历史快照或改写版本正文。

## 6. 分阶段任务与规模

| 阶段 | 交付 | 相对规模 | 主要成本 |
|---|---|---|---|
| 01 | 配置一致性 + 描述语义闭环 | 中 | 工厂/验证解耦，默认契约单源，模型装配和删除测试 |
| 02 | 显式输出 + 结构化 LLM | 大 | 路径证明、v2/v3边界、pin和历史语义、结果审计 |
| 03 | 类型与资源驱动表单 | 中到大 | 六类表单、草稿/请求竞态、变量目录、浏览器链路 |
| 04 | 统一变更与编排体验 | 大 | 多入口一致、Loop作用域、history、真实Vue Flow事件 |

不使用净新增行数估工期：替换现有表单可能删代码，但验证成本仍大。实现前逐阶段列实际受影响文件、可复用函数与新增契约；禁止依据上述等级编造工时承诺。

## 7. 总体验收矩阵

| 场景 | 最终标准 |
|---|---|
| 简单 LLM task | 输入声明→选模型→提示词→summary映射→保存→运行，无节点JSON |
| HTTP→LLM | Header/Query/Body普通控件可用；已声明对象子字段可引用 |
| 互斥分支统一结果 | 两路径均可产出同名结果；缺失路径publish失败 |
| 并行/不同长度汇合 | 既有调度不退化；共同输出同名被明确拒绝 |
| Python加工 | 参数绑定、输出声明可表单完成；动态代码仍受沙箱与运行校验 |
| 固定版本子流 | 表单参数来自同一pin；子流新draft不影响已钉运行 |
| foreach/while/parallel Loop | 现有限制与结果顺序保留，容器操作正确修改成员 |
| Chat历史/Answer/App pin | v2既有行为保留；结构化节点不冒充文本Answer |
| 删除/撤销/复制/导入 | key、边、成员、引用、布局和错误定位一致 |
| 历史运行/SSE/临时debug | 实例身份、补读、失败审计和无持久化debug边界不退化 |

## 8. 实施验证规则

每阶段严格先写行为测试并确认 RED，再实现 GREEN，最后必要重构。不得删除旧断言、降低覆盖率或把类型错误改成静默 fallback。

后端：受影响 unit 测试、`uv run pytest -m unit`、`make lint`、`make typecheck`；workflow 覆盖率依现行契约 ≥80%，同时确保核心新分支有直接行为测试。快照/pin/事务语义使用一次性 PostgreSQL 做相关 integration；没有数据库时报告未验证，collect-only 不是通过。

前端：在 agent-web 执行 `npm run type-check`、`npm run test`、`npm run build`；按 agent-web/README.md 的设计 token 门禁检查。真实 dev server/browser 验证黄金路径、边界和console/network，不能只给happy-dom测试通过。

测试数据使用stub/provider fake、临时DB和测试账号；真实LLM是可选独立冒烟，不进入确定性自动门禁。工具/HTTP调试可能产生真实副作用，浏览器验收使用测试资源。


## 9. 当前交付状态（2026-10-14）

spec 01 的 N01–N09 完成：配置分区/模型绑定/参数装配、原子删除与草稿错误所有权、纯节点描述与准入、前端权威描述消费。独立终审两项 Important 已修复；后端4163、前端1418、一次性 PostgreSQL45、真实浏览器与七维验收通过，workflow覆盖94.47%。详见 [spec 01](spec-01-node-descriptors-consistency.md) 和 [验收报告](evidence/spec-01/final/verification-report.md)。

spec 02 输出契约、spec 03 专用表单与引用、spec 04 编排和撤销继续为未实施/未冻结。没有 schema3、真实 output 节点、数据库迁移或部署。上方现状调查条目保留2026-10-13源码基准时点，不能据其旧缺口推断 spec 01 尚未交付。


2026-10-14 后续补修：spec01历史Provider额外参数的装配拒绝遗漏已按S01-11/13修复，见[补修验收](evidence/spec-01/history-compat-fix/verification-report.md)。后端4198、PG48、已跟踪前端1418/类型/构建通过；当前工作区因用户未跟踪副本错误仍无法通过前端类型检查，未把这个范围外问题隐藏成通过。spec02–04状态不变。
