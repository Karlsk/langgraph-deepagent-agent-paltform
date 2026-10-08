# P6-03 · CONTRACT v2.6.3 定向增补记录

> 状态：**已批准并定向同步（2026-10-08，书面稿 `ed8c65a1`）**。
> 当前最高契约为 [CONTRACT-v2.md](CONTRACT-v2.md) v2.6.3；独立实施计划待单独批准，EXP OPEN，本记录不替代编码门禁。
> 用户确认的九项决策、架构 A 与五部分设计见[P6进度](p6-progress.md)；实际字段和验收规范见[独立 spec](spec-p6-03-snippet-copy-paste.md)，架构解释见[设计](../../superpowers/specs/2026-10-08-workflow-p6-03-snippet-design.md)。

## 1. 生效条件与范围

用户已批准提交 `ed8c65a1` 的实际 spec/设计/本增补；最高契约已定向回写为 v2.6.3。独立实施计划另行审阅，批准并关闭 EXP-P6-03 后才能编码。以下表格/关键文本保留获批提案落点，实际生效条款以最高契约为准。

这次只增加片段复制/准备的纯转换、局部校验、HTTP 数据契约和工程限额。保留原 DSL 组件、Phase、异常族、目录结构、store/registry/GraphBuilder/RunRecorder 等冻结签名和正常 task/chat/SSE/debug/save/publish 行为；不增加节点、数据库列、迁移、运行事件或执行路径。

## 2. 回写落点

| 当前条款 | 拟增加或补充的内容 | 受保护的原约束 |
| --- | --- | --- |
| §2.1 白名单 | snippet_models.py/snippet.py 的纯模型/转换；validation/value_resolver/topology/catalog/dsl 的必要共享私有逻辑；宿主 workflow_snippet schema/snippet 服务、API/config 和现有 v2 前端 | 不逐节点重写业务，不扩展 P7/P8，不新增迁移或其他执行器 |
| §3 依赖 | 片段公共纯模型单点位于 snippet_models，HTTP 外层引用它；引擎消费宿主注入的已提交事实 | 引擎不能 import 宿主 schema/service/core；DSL 不依赖行为；不重复 Node/Edge/FieldDef/RunResult |
| §4.3 引用 | 增加片段私有完整路径改写的边界：运行值位置、内部 nodes key 与显式外部 bindings 一次转换，保留转义/静态字面量 | rewrite_ref_paths 原签名和已测试泛命名空间行为保持；resolve_value/render_template/extract_ref_paths/parse_ref_string 签名与运行语义不变 |
| §4.5 校验与 ISSUE_CODES | 唯一私有片段适配，复用正式结构/ref/类型/作用域/loop/子流规则；增加六个 SNIPPET 定位码 | validate_definition 及所有冻结检查器签名、Phase 不变；不允许 API 自拼规则或完整校验后丢错冒充局部校验 |
| §4.16 HTTP | 两个管理员/限流只读接口，根提交当前草稿，支持合法 ID 的未保存新草稿；§3 的信封、准备状态与限额错误 | 正式运行仍 DB 真源；不从 YAML 替代必要事实，不自动保存/执行，不重绑已有子 pin |
| 新 §4.18 片段契约 | 将独立 spec §3–6 的字段/转换/工程参数定向冻结，说明新格式版本和 ready_to_apply 边界 | 不改变旧公共数据类，片段准备不授予运行合法性 |
| §5 HTTP 映射 | 成功准备含 ready=false 为 200，非法已提交数据 422，容量 413，必要事实不可用 503 | 异常族不新增；其他入口原映射不变 |
| §6.2 行为 | 增加片段独立复制、完整 loop 闭包、显式依赖绑定、pin、无写入、草稿允许待接线语义 | loop/body/正式前驱保证与输出/发布门禁不放宽 |
| §7 R-EXP | 新 EXP-P6-03：真实本地多选事件、声明保真/空目标、一次路径改写离线探针；产品编码前关闭 | 旧 EXP 仍仅证明其原范围，不能替代这次 EXP 或验收 |
| §8 R12 | 保存/发布仍唯一完整管线；P6-02 与 P6-03 适配分别只选目标范围，共享同一规则 | 不新增 Phase，不复制引用规则，不删边补链伪造可见性 |
| §13 状态与导航 | 写入实际书面批准来源、计划/EXP/实现分别所处阶段 | 批准不等于产品完成，P6-02 Minor 和后续阶段不提前关闭 |

## 3. 拟回写的关键规范文本

### 3.1 模型与纯转换

P6-03 允许新增 app/workflow/snippet_models.py 和私有转换 app/workflow/snippet.py。Node/Edge/FieldType 等复用 dsl，同一片段数据结构只定义一次；宿主 app/schemas/workflow_snippet.py 定义 HTTP 外层并引用引擎纯模型。引擎不得引用宿主模型或访问数据库。

片段为 format=workflow-snippet、snippet_version=1、schema_version="2" 的 JSON。源 ID/kind 仅作来源说明，不是实时链接或权限。只携带扩选节点、内部连线、节点布局和没有取值/default 的外部依赖类型描述；全局声明由目标提供。节点声明保留字段 default 缺失/null 的区别，静态/未知配置无损。

### 3.2 值位置与改写

rewrite_ref_paths(value: Any, mapping: dict[str,str]) -> Any 原接口与现有泛命名空间映射及转义行为不变。snippet 不直接把节点 key 映射传给它处理整个 JSON；在 value_resolver 内新增私有、无求值的片段路径改写适配，复用 extract_ref_paths/parse_ref_string 与统一模板识别。

片段值位置仅为 node.inputs、subworkflow inputs_mapping、loop items/while/exit_when、复制边条件 left/right。内部 nodes.<key> 随节点改名；外部实际完整路径按显式 binding 替换；生成字段保留。转换对原路径一次完成，目标已有节点路径不再被片段 key 映射处理。转义 $${...}、Python 代码、静态配置、声明 default 与字面路径保持原义，不运行 resolve_value 或插值。

### 3.3 校验范围与草稿语义

validation 的唯一纯片段适配选取本次实际范围，共享正式结构、契约、ref/作用域、loop 与嵌套规则。源校验必须在原拓扑证明选区及必要依赖；无关配置/未连接/最终输出未完成不阻断，相关作用域不可靠则拒绝。不能用删边后的片段证明原前驱可见。

导入不信任 metadata/type/uses，重建实际路径和使用位置。片段内部/组件/跨 body/非法 binding 或子依赖错误是阻断项；合法绑定全部完成后，目标待接线及其前驱保证问题、目标无关语义问题可作为草稿诊断展示。分类依据具体原因，不能按同一诊断码一律降级。

ready_to_apply 仅指有可一次加入画布的隔离补丁，不承诺整图可保存/发布/运行。后续正式预检/PUT/publish/tasks/chat 仍完整证明类型、作用域和产出。空目标允许在准备入口做组件解析后组装，不伪造节点/入口，不改变 WorkflowDefinition 普通非空约束。

### 3.4 接口与副作用

POST /workflows/{workflow_id}/snippet 与 POST /workflows/{workflow_id}/snippet/prepare 复用 require_workflow_admin，分别限流 workflows_snippet_export、workflows_snippet_prepare（默认 20 per minute）。输入 ID 须与路径一致；根不要求已保存或存在对应版本快照。

导出缺省子 pin 按正式规则仅在副本中固定并同步子输出契约；prepare 必须使用已有 pin，复核完整相关闭包，不选“最新”或克隆子流。宿主仅读取必要已提交事实，隔离 caller-local pending 对象并保持调用者事务所有权；不 flush/commit、解密、实例化能力或探测网络。

两接口不写定义/版本/依赖/审计、镜像/checkpoint/聊天/Valkey，不修改全局 registry，也不创建 run 或执行节点。成功准备缺 binding 返回 200/ready=false；非法输入/绑定/结构/依赖 422；实际字节、图规模或结构深度超限 413；必要事实不可读 503。

新 ISSUE_CODES：SNIPPET_FORMAT_UNSUPPORTED、SNIPPET_SELECTION_INVALID、SNIPPET_BINDING_MISSING、SNIPPET_BINDING_INVALID、SNIPPET_DEFINITION_MISMATCH、SNIPPET_LIMIT_EXCEEDED。其定位和已有具体 ref/loop/子流码的优先使用见独立 spec §3.4；不新增异常类或 Phase。

### 3.5 容量、前端和门禁

冻结独立 spec §6 的六个宿主参数：入站/完整信封默认各 4 MiB、片段节点 512、单图及必要闭包累计节点 2,048/边 8,192、JSON 容器深度 64。正式 fields 最大深度仍为 3。超限明确拒绝，不截断定义或返回部分补丁；所有配置为正整数。

前端加入多选、JSON 复制/手动粘贴、显式绑定/预览与一次原子应用。目标草稿/片段/bindings/权限变化或关闭/切换后旧预览与响应不能回写；复制还跟踪源选区。布局整体平移、全局字段和旧节点不变，标未保存；入口与外部连线由用户手动设置。系统剪贴板仅由用户复制动作写入；面板不存服务端或浏览器历史。

产品代码前关闭 EXP-P6-03，并在现有 api-exploration-1x 索引登记原始证据；EXP 与六张 TC 卡、独立复核、七维验收分别闭环。新增/改动可执行行前后端分别总体及每个有非零变更文件 ≥80%。

## 4. 批准记录

2026-10-08，用户“确认”批准 `ed8c65a1` 的三份实际书面稿及其中接口/诊断/默认限额，最高契约已按 §2 定向同步为 v2.6.3。独立[实施计划](../../superpowers/plans/2026-10-08-workflow-p6-03-snippet-copy-paste.md)待另行批准；EXP/TC/七维验收未完成，未编码。当前分支、逐任务子代理与独立复核偏好继续有效。
