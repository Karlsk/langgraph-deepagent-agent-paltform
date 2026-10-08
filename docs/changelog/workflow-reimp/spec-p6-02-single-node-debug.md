# Spec-P6-02 · 临时单节点调试

> 状态：**获批P6-02范围已实施、独立复核并完成七维验收（2026-10-08）；六项非阻塞Minor保留**，见[报告](evidence/p6-02/verification-report.md)。
> 十三项行为、架构A、五部分设计与书面批准见[P6决策记录](p6-progress.md)。Task0 EXP CLOSED，TC-01..07全部完成；M7任意索引过滤仍未完全修复，当前HTTP完整响应契约通过。
> 上位权威：[CONTRACT-v2](CONTRACT-v2.md) v2.6.2 > 本独立 spec > 实施计划。本文 §2 的获批增补已同步回写最高契约。
> 配套：[书面设计](../../superpowers/specs/2026-10-02-workflow-p6-02-single-node-debug-design.md)；[获批计划](../../superpowers/plans/2026-10-02-workflow-p6-02-single-node-debug.md)；[原 P6 清单](spec-p6-streaming-debug-snippet.md)。
> 基准：当前分支 `workflow-reimp`，01B 收口提交 `5a3d2ad`；P1–P5、P6-01A/01B 的获批范围已交付。P6-03 仍独立推进。继续当前分支、逐任务子代理实施及独立复核；未授权 push/merge/deploy 或任何业务库 reset。

## 1. 目标、范围与边界

在已创建工作流的 v2 画布中，直接测试一个节点的当前草稿配置和原输入表达式，以手工样例代替未运行的上游数据。调试不自动保存草稿、不分配定义版本、不污染正式运行或聊天状态。

| 选中对象 | 本次实际执行 |
| --- | --- |
| llm / http / python | 仅该节点；复用正式配置、安全、取值和输出契约 |
| react | 该画布节点，包含正式内部模型、工具调用和迭代 |
| subworkflow | 该画布节点及其钉选子 task、子 task 的实际嵌套执行 |
| loop body 内上述节点 | 仅所选节点，使用模拟游标，不执行 loop 容器或其他 body 成员 |
| loop 容器 | 拒绝单节点执行，提示使用完整 task 试运行 |
| 未注册节点 | 返回可定位的“不支持当前调试”问题，不执行；不实现 P7/P8 新节点 |

不运行根画布所选节点的前驱、后继、出边条件、join 或 loop 游标调度；不计算整个根工作流最终 outputs/Answer。返回的是所选节点输出，不冒充 `/tasks` 的整流输出。

根与实际子流采用 `mode=single_node` 的请求内存过程记录，随一次 JSON 响应返回。请求执行结束后服务端不保留；不写 `workflow_runs`、`workflow_node_runs`、定义三表、版本、引用表、镜像、Valkey、聊天消息或持久化 checkpoint。不提供调试 ID 的查询/补读入口。原 P6 候选“落库 + 短 TTL”已被用户第 4 项裁决替换，不修改 P3 正式审计 retention。

“不落库”约束调试基础设施的持久化；provider/工具/定义事实仍可只读查询。节点实际模型、HTTP 和工具行为不被替身替代，工具自身业务副作用不因临时调试而自动撤销。已有 Langfuse tracing 要求保留；真实调用的部署观测行为不属于“所有信息只存在本机内存”的承诺。自动测试仅用假模型/工具和离线 exporter。

## 2. 已批准的 CONTRACT 增补及影响面

用户于 2026-10-02 确认提交 `51257b8` 的两份书面稿及本节增补，现已回写 CONTRACT-v2 v2.6.2；独立实施计划已获批准，适用 EXP 已于 2026-10-03 关闭，截至批准时TC-01..07仍需实施；当前已逐卡实施及独立复核，见§9。本节不修改既有公共方法、数据类字段、异常族或正常入口行为。

| 上位条款 | 本次增补提案 | 保留的约束 |
| --- | --- | --- |
| §2/§3 引擎文件和依赖 | 允许 P6-02 私有 `single_node.py` 与调试校验适配；宿主 schema/服务承载 HTTP 和内存记录投影 | 引擎不依赖宿主；`ports/models/dsl` 依赖方向不反转，不复制 RunResult 或 DSL 模型 |
| §4.5、V-03、R12 校验唯一管线 | 保存/发布仍由 `validate_definition` 完整校验；调试另有唯一的纯目标校验适配，复用该模块的结构、契约、引用/作用域及嵌套规则，只选本次相关范围 | API 不自拼校验；不复制 ref 规则，不改变 `Phase` 或冻结校验器签名；替身不授予非法引用权限 |
| §4.9/§4.11 引导及执行链 | 根调试使用隔离目标引导，允许无关 workflow 必填输入未提供；正式子流仍用完整 `build_initial_state` 和 registry 执行 | 正常 task/chat 引导、公共 registry/GraphBuilder 签名及有限预算不变 |
| §4.12 RunRecorder | 明确调试可注入请求内存实现，根与子流不注入 DbRunRecorder；所有字段/方法不变 | 正式 API、聊天及子流 DB recorder 行为不变；V-18 容错不变 |
| §4.16 DB 真源与端点 | 新增本文 §3 两个管理员、限流、无持久化入口；根可使用提交的临时草稿，子流仍取 DB 不可变 pin 快照 | `/tasks`、SSE、会话、PUT、publish、sync 仍按 DB 真源，不从 YAML 回退，不写全局 registry |
| §5 HTTP 异常映射 | **仅调试入口**：执行前 4xx/503；已启动业务异常仍使用原异常族，但响应为 200、`data.status=failed` | 其他执行入口的 500/failed 审计语义不变，200 不代表节点业务成功 |
| §13 状态/变更记录 | 记录本次批准、门禁和实施状态 | 书面批准不等于代码或验收完成；P6-03/P7/P8 不提前关闭 |

已将以下调试诊断码冻结至 §4.5 `ISSUE_CODES`，产品实现已随TC-01及最终修复交付；仅作为定位码，不新增异常类：

| 码 | 定位与使用 |
| --- | --- |
| `DEBUG_NODE_UNSUPPORTED` | `definition/nodes/<index>/type`，loop 或未注册类型 |
| `DEBUG_INPUT_MISSING` | `bindings` 或缺失引用对应的表达式位置 |
| `DEBUG_INPUT_INVALID` | `bindings/<index>/value`，不是合法有限 JSON、声明类型不符或非法上下文 |
| `DEBUG_BINDING_CONFLICT` | 重复路径、父子路径同时绑定、与服务端来源冲突 |
| `DEBUG_DEFINITION_MISMATCH` | 请求/path 身份不一致、准备 hash 不匹配或依据版本非法 |

DSL、引用、作用域、子流、provider 和安全错误优先复用现有码，不用调试通用码覆盖具体问题。缺少子 pin 复用 `SUBWORKFLOW_CONFIG_INVALID`，版本/子定义不可用复用 `SUBWORKFLOW_NOT_FOUND`。运行结果的稳定原因 `EXECUTION_FAILED`、`TIMEOUT` 是响应枚举，不属于 ValidationIssue 或新异常类。

## 3. HTTP 契约与模型

API 前缀仍为 `/api/v1`，统一 `{code,message,data}` 信封；所有 HTTP DTO 单点定义于宿主 `app/schemas/workflow_debug.py`，组件模型 `extra=forbid`，definition 字段直接复用 `WorkflowDefinition` 及其现有解析容差。不在 API/前端复制引擎数据类。下列字段表为获批书面契约，当前实现与验收见§9。

### 3.1 权限、只读事实与草稿身份

两个入口使用现有 `require_workflow_admin` 和独立限流键 `workflows_node_debug_prepare`、`workflows_node_debug`，默认各 `20 per minute`，可按现有配置覆盖。未登录 401、非编辑管理员 403、限流 429，均不执行节点。ID/hash 不是授权凭据。

根 workflow_id 必须仍存在，不能只凭历史快照调试已删 ID；全新工作流先创建一次。路径 ID 必须匹配草稿 ID，所选 key 必须唯一存在。`definition.version` 只是本次草稿依据的保存版本：宿主核验该 ID/version 的快照确实存在，不要求等于当前最新版。允许基于旧保存版本继续测试自己的草稿；不会静默替换成最新根定义。当前 root 删除在装配后不撤销已启动执行，不以 root 删除为由重绑任何 pin。

prepare 与 execute 各自读取一致的只读数据库事实并在 worker 中完成阻塞适配；事务不跨越模型/工具执行。请求持有隔离草稿与所需版本快照副本，后续 PUT/publish 不影响本次执行。只加载本次校验确实需要的定义/版本/provider/工具事实，不实例化或解析无关节点能力。

`definition_hash` = 规范化草稿 `model_dump(mode="json")` 的 SHA-256：UTF-8、JSON mapping 键排序、紧凑分隔符、`ensure_ascii=false`、拒绝非有限数；数组顺序保留。包含 DSL 已解析字段和本次归一化 pin；不包含运行 ID、时间、解析后的密钥或替身。它不是 DB `body_hash`、授权签名、版本号或“免重新校验”凭证。

### 3.2 准备输入

`POST /workflows/{workflow_id}/nodes/{node_key}/debug/prepare`

请求：`{definition: WorkflowDefinition}`。成功 `data`：

| 字段 | 类型/意义 |
| --- | --- |
| `definition` | 隔离的本次规范化草稿，仅固化相关子 pin/同步所需输出契约及强制 Python 安全配置；不保存、不覆盖画布 |
| `definition_hash` | 上述草稿 hash |
| `base_version` | 经核验的草稿依据版本，等于返回 definition.version |
| `node_key`, `node_type` | 当前所选节点身份 |
| `requirements` | 按原表达式首次出现顺序去重的 `DebugRequirement[]` |
| `loop_context` | body 节点时 `{loop_key, mode: "foreach"\|"while", index_default: 0, item_required: bool}`，否则 null |
| `warnings` | 现有 `{code,field,message}` 形态的脱敏提示，如自动 pin |
| `limits` | `{timeout_seconds, request_bytes, process_nodes, process_bytes, result_bytes}`；均为本次实际正数上限，单位见 §5，用于面板提示及请求超时配置 |

`DebugRequirement`：`path: list[str]`、`binding_path: list[str] | null`、`type: str`、`fields: list[FieldDef] | null`、`required: bool`、`source: "binding"|"definition"|"host"|"generated"|"context"`、`uses: list[list[str]]`、`has_default: bool`、`default: JsonValue | null`。`has_default` 区分无默认值和 JSON null；秘密/宿主数据不返回实际值或默认值，`has_default=false`。type 未有明确字段契约时为 `json`，不得从样例自动推断。

路径为段数组；不引入新的点分取值语法。`uses` 是原草稿中的定位，包含 inputs 或 subworkflow inputs_mapping。相同路径只列一次；`source=binding` 的 `binding_path` 为实际需要提交的路径，其他来源为 null。父对象和其子字段均被引用时，各项指向共同的最短实际引用路径：用户只提交该路径的完整值，解析器从同一对象读取子字段，不同时提交两份矛盾数据。不能凭空提升为未引用的祖先或绕过 json 黑盒规则。

prepare 不执行任何节点、模型/工具调用、loop 调度或能力探测网络请求；不生成 run/节点记录。依赖检查只能查询配置事实。prepare 成功不等于保存/发布通过，也不保证之后的 execute 仍可用。

### 3.3 执行请求与绑定

`POST /workflows/{workflow_id}/nodes/{node_key}/debug`

| 请求字段 | 类型/规则 |
| --- | --- |
| `definition` | prepare 返回的完整规范化草稿；调用者也可自行提供等价已 pin 草稿，但 execute 不依赖曾调用 prepare |
| `definition_hash` | 必填，必须与服务端重新归一化/计算一致；不在执行入口重新自动选“最新”子版本 |
| `bindings` | 默认 `[]`，每项严格为 `{path: list[str], value: JsonValue}`；value 必须存在，允许合法 null，不把省略和 null 混为一谈 |
| `context` | 默认空对象；仅允许 `iteration_index: int`、`iteration_item: JsonValue`、`history: list[{role,content}]`。不接受用户 run/trace/time/session 身份 |

未指定子 pin 的原稿必须先 prepare；execute 422，不以新版本替代。所有客户端直接调用同样执行身份、配置、引用、值、安全和闭包校验，hash 相同也不能跳过。

允许 binding 仅是所选节点实际需要、按原作用域合法且 `source=binding` 的路径/最短祖先引用；禁止多余绑定、自输出、下游/兄弟/跨 loop body、未声明路径、json 黑盒子路径、output 的歧义来源。config/secrets/generated/context 路径不能通过 bindings 覆盖。重复及任何父子绑定同时出现均 422，不能“最后写入获胜”。路径不存在不能靠用户填值变成合法。

输入缺失/类型错误执行前 422。标量按正式规则：bool 不是 int/float，int 可满足 float；object 按 fields 校验，json 黑盒，list 必须是 JSON list。null 仍须符合其声明类型，不把“JSON 可以表示 null”误作所有类型都可空。`required=true` 不因声明 default 而免填；缺失的可选 workflow input/default/state 初始化复用正式规范，只有相关字段参与根调试必填检查。只引用一个合法子字段时不要求填写未引用兄弟；若引用整个 object，则其完整 fields 契约适用。前端显示可用默认值，不在后端以空串或 None 兜底被引用但无值的路径。

binding.value 是纯样例数据：包含 `${...}` 或 `{ref: [...]}` 的字符串/对象也不再次求值。只有原 DSL 表达式通过 `resolve_value/render_template` 求值，仍保留 `${}`、`$${}`、ref 类型保真和深副本语义。

### 3.4 上下文来源

| 来源 | 根调试行为 |
| --- | --- |
| input / nodes.outputs / nodes.meta / output / state | 仅实际合法引用可填替身；state 的声明默认值可用，仍不授予普通节点写 state 权限；meta 不自动扩展 catalog 的公开字段 |
| config | 本次草稿隔离副本，保留原统一取值规则，不从客户端 binding 覆盖 |
| secrets / provider / 环境变量 | 宿主按正式规则解析所需能力与已声明引用，不返回解析值，不接受明文注入替身 |
| sys.run_id / trace_id / started_at | 服务端按本次执行生成，与内存记录身份一致 |
| sys.iteration_* | 仅属于合法 loop body 的调试上下文；index 默认 0，非 bool 的非负整数。foreach body 仅实际读取 iteration_item 时需填模拟 item；while body 禁止 item，不残留上一请求数据 |
| sys.history / history_text | 仅 chat 且实际引用时使用本次提交的 history；role/content 规则、memory 关闭/window/full、确定性 history_text 复用 P5；history_text 不允许独立覆盖，不含当前 query，不读取真实会话 |

body 外传 iteration 上下文、无需 item 的 body 传 item、task 传 history、无对应引用的多余 history 均 422；不静默丢弃。合法 body 可显式提供 index 用于执行身份，即使表达式未读取它。子 task 不继承父 loop 游标、节点替身或 chat 历史，只接收 inputs_mapping 的解析结果，并独立引导自己的变量池。所有取值和输出更新使用隔离副本。

### 3.5 结果与内存树

执行成功或业务失败均 HTTP 200，统一信封 `code=200` 只表示调试请求已处理；必须读取 `data.status`。结果不复制/改造冻结 RunResult；新 DTO 投影已结束的内存过程：

| 字段 | 类型/意义 |
| --- | --- |
| `run_id`, `workflow_id`, `node_key`, `node_type` | 本次临时根与所选节点身份；run_id 不是历史查询凭证 |
| `mode`, `definition_source` | 固定 `single_node`、`temporary_draft` |
| `base_version`, `definition_hash` | 明确基于某保存版本的本次草稿；不提供伪造 workflow_version 新版本号 |
| `status` | `success` 或 `failed`，节点真实业务终态；超期不能 success |
| `failure_reason` | null、`EXECUTION_FAILED` 或 `TIMEOUT` |
| `outputs` | 成功所选节点的脱敏输出 dict；失败或整体展示省略时 null，不把部分输出当成功 |
| `diagnostic_outputs` | 失败节点的脱敏部分返回值，若有则仅诊断；null 表示无值/省略 |
| `error`, `duration_ms` | 脱敏错误或 null、实际已等待执行耗时 |
| `runs`, `nodes` | 内存 run/节点过程列表，带父链和执行身份，允许明确不完整 |
| `process_incomplete`, `process_reasons` | bool 和去重枚举列表：`record_limit`、`byte_limit`、`recorder_error` |
| `result_omitted`, `projection_issues` | 最终输出整体省略 bool；投影问题列表 `{kind,path}`，kind 为 `text_truncated`、`payload_omitted` 或 `non_json_value`，不包含被省略原文 |

`runs[]` 必含 `run_id/workflow_id/root_run_id/parent_run_id/parent_node_key/kind/mode/base_version/status/duration_ms/error`；根 base_version 为依据版本，子流为实际 pin。`nodes[]` 必含 `run_id/execution_id/node_key/node_type/status/attempt/iteration_index/sub_run_id/inputs/outputs/error/duration_ms/tokens/meta`；未获得 finish 的真实 started 记录保留 running，不伪造 failed/success。允许 null 的字段显式 null，不将 process_incomplete=false 和未记录完成混为一谈。

运行树用实际关联形成，普通节点 start/finish 以执行身份配对，loop activation/Send/同 key 重复执行不覆盖；记录完成次序与节点声明顺序分离。若收集故障/容量造成缺失，保留根终态并标不完整，子 run 可无节点列表，不拼造不存在的父节点。execution_id/attempt/iteration_index 含义沿用 P3/01B；不把 React 内部工具调用伪造为 workflow 节点，React 内部结果仍以正式 result/messages 和 tracing 体现。

### 3.6 错误状态

| HTTP | 场景 |
| --- | --- |
| 401/403/429 | 认证、编辑授权、各端点限流 |
| 404 | 当前根 ID/所选节点不存在；不返回其他用户或真实会话信息 |
| 413 | 请求 UTF-8 字节超过限额，发生在解码/节点执行前；不信任 Content-Length，覆盖无头或不实头 |
| 422 | 结构、身份/hash、目标规则、引用、bindings/context、pin、字段和安全问题 |
| 503 | 只读 DB/能力装配整体不可用；无节点执行 |
| 200 + failed | 开始执行后模型/HTTP/代码/工具/子流异常、输出违约或超期；保留诊断，不重新执行 |
| 500 | 宿主自身无法生成符合协议的响应等非业务故障，脱敏；不把它自动重试或伪装成完整调试结果 |

422 沿用 `data.metadata.issues=[{field,message,code}]`。DSL 定位统一 `definition/...` 前缀，bindings 为 `bindings/<index>/...`，上下文为 `context/...`，缺失路径可定位原表达式；数组下标为字符串。错误消息不回显提交值、密钥、原异常对象或服务器路径。使用现有安全定位策略，不能借新增动态定位泄露任意键值。

## 4. 校验范围与执行顺序

基本 DSL 模型解析作用于完整草稿：组件类型、重复/歧义选中 key、必要的声明结构错误不能靠“局部调试”绕过。未知顶层字段按既有容差处理。不运行 PUT/publish 整流门禁，也不能调用完整预检后仅过滤错误列表冒充目标校验。

目标校验复用统一规则实现，范围包括：所选节点配置/inputs/outputs、原表达式引用的声明与求值时机、必要的路径和拓扑作用域骨架、所选 body 的 loop 归属，以及实际子流的完整 pin 闭包。作为引用来源的节点只检查其声明/作用域，不因其执行配置不完整而运行或实例化它；subworkflow 来源若需确定有效 outputs，取其已钉快照契约，相关未钉版可在 prepare 中归一化，不猜类型。

无关节点的业务配置、未连接、其他子流缺失、根最终 outputs/Answer 不完整不得阻断。若不合法结构确实使所选引用的合法性、body 归属或环入口无法可靠判定，则以现有具体诊断拒绝，不能删除边、按节点顺序补链或放宽保证已产出规则。

执行固定顺序：

1. 入站容量、认证/授权/限流、路径身份与完整模型解析。
2. 只读事实装配；校验依据版本、本次相关的已指定 pin；execute 不自动再选版本；对实际子 task 完整复核 P4 规则和安全策略，不检查无关子流的可用性。
3. 目标配置/契约/引用校验；bindings/context 校验；正式默认值规则；构造隔离样例变量视图并预解析所有实际取值位置，任一非法值 422，无模型/工具/HTTP 调用。生成值可先预分配本次身份供纯校验，不建立 run/节点记录。
4. 再计算 hash；匹配后释放读取事务。使用同一本次身份，创建 deadline、请求内记录器与局部节点/子流注册表。
5. 启动内存 root 记录；设置 root/active definition/运行栈/collector 等上下文，根计嵌套深度 1；调用新建节点的 `build_runnable`，保留其 inputs 审计、NodeMeta、输出闸门和完整 channel 覆盖。
6. 子流调用从本次 active definition 取得 pin 和 timeout，经请求局部 registry 运行；无 DB/YAML 最新版回退，不把根替身继承进子图。
7. 节点返回后复核 deadline；以原始值完成正式节点输出契约，失败保留真实诊断、不得发布成功。根不执行整流 outputs/Answer 提取。
8. finally 成对 reset 每个设置的 token，释放局部执行环境；用有界脱敏投影生成 JSON，完成后不保留请求状态。

不直接绕开 BaseNode 调 `execute(pool)`，不手写第二份业务节点执行。校验期不能为检查配置实例化 LLM/工具客户端；运行装配只能使用正式工厂和宿主注入能力，不复制 provider/tool/security 实现。依赖模型/工具的“不存在或配置不合法”是执行前定位问题；外部服务在真实调用中失败是运行 failed，不能声称预检保证可达。

## 5. 超时、断线与容量

### 5.1 预算与断线

本次预算为 `min(WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS, definition.features.timeout)`；部署默认 600 秒，必须为正整数。采用单调时钟，子节点/子流更短的已有期限不延长祖先期限，平行兄弟及其他请求互不共享可变期限。

节点启动/返回、子流进入/返回、loop/后续业务边界复用正式 deadline 检查；React 内部迭代仍由其 max_iterations 及模型/工具自身限制约束。到点不能强杀已开始的同步调用；实际返回超期时根 failed/TIMEOUT，不启动后续允许检查边界处的工作，不把完整结果发布为成功。已真实完成的子节点保留其状态；不伪造所有内部调用到点已停止。

前端专用请求超时 = 返回 limits 中本次预算加 15 秒交付余量，仍走 `request.ts`；这是客户端等待窗口，不是硬中断承诺。代理断线/客户端等待到期则“结果未收到”，不推断业务已超期失败。

传输生命周期和执行生命周期独立：开始后关闭面板、abort 浏览器请求或断线不取消后台执行。宿主跟踪正在执行的 worker 直至真实结束并释放其内存；执行对象不成为可查询的长期任务仓库。无 SSE、Valkey 依赖、结果补读、服务端自动重跑或浏览器自动重试。进程退出不提供恢复承诺。

### 5.2 展示容量

| 设置 | 默认 | 约束 |
| --- | --- | --- |
| `WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES` | 2,097,152（2 MiB） | 两个入口的实际入站 JSON 字节；流式读取早止，解码前 413，不含 HTTP headers |
| `WORKFLOW_NODE_DEBUG_MAX_PROCESS_NODES` | 1,000 | 本次所有 run 的节点 activation 总数，loop 合成业务节点计一次 activation；重复 key 不合并 |
| `WORKFLOW_NODE_DEBUG_MAX_PROCESS_BYTES` | 2,097,152 | 脱敏后可展示 runs/nodes 的紧凑 UTF-8 JSON 数据总预算，非 Python 对象大小估算 |
| `WORKFLOW_NODE_DEBUG_MAX_RESULT_BYTES` | 2,097,152 | outputs/diagnostic_outputs 的合计紧凑 UTF-8 JSON 展示预算，与过程预算独立 |

设置均需正整数，宿主传入，引擎不读取 settings。预算控制不能等待结束后保存无限过程再裁切：收集时限额，保留有界身份/配对状态及根终态。容量满时停止接纳更多展示记录，已接纳记录的更新也受字节预算限制，必要时省略大 payload 而保留其身份/状态；响应必须给出不完整原因。run 记录、meta、tokens、错误和日志不可作为绕过总预算的旁路；不额外复制全量 execution_logs 或完整草稿到过程响应。

根终态、身份、错误摘要和省略标记另行有界保留，不受“根记录恰好在过程尾部”影响；根错误摘要也遵守单文本上限。根结果超过结果预算整体置 outputs/diagnostic_outputs=null、result_omitted=true，并给 payload_omitted；不返回假空成功输出。projection_issues 的定位和标记也计入对应投影字节预算，超限合并为总省略提示，不保留无限路径列表或被拒绝 execution_id 集合。两个预算不保证每个大对象都能显示，也不保证全部过程树存在。

脱敏复用现有审计规则：inputs/元数据文本 500、outputs/error 单文本 10,000 字符并含既有截断标记；projection_issues 显式定位文本截断。不得截断原执行数据、修改子流实际 inputs 或弱化输出闸门。投影把不可 JSON 化/非有限结果变为明确省略标记，标 non_json_value，不能因此无终态或将诊断显示成未经处理原对象。

这些限额不限制模型/HTTP 返回原始对象、节点内部临时内存、LangGraph 实际子图和第三方 SDK 自身资源；Python 沙箱 rlimits 等正式安全策略继续有效，不宣称进程硬内存上限。

## 6. 前端交互

节点配置面板增加“临时调试”；编辑授权与后端一致。loop 容器显示范围说明和完整 task 试运行引导；未知类型保留编辑能力但不假装可执行。调试支持已创建工作流的未保存草稿，不能自动触发 PUT。

流程：准备 → 显示实际所需引用及其使用位置 → 按类型填写样例/模拟上下文 → 执行 → 展示终态、输出、耗时和可展开子流过程。prepare 返回的规范化 definition/pin 仅存在面板本次快照，不覆盖画布或标记“已保存”；执行使用该快照和 hash。required/default/null 可区分，结构化值通过 JSON 输入，明显类型错误在前端提示但后端仍独立校验。

禁止误点击重复提交。同一面板在执行期间禁重复按钮；用户明确再次运行产生新 ID，不复用旧运行结果。执行请求显式关闭 request.ts 现有的 401 refresh 后自动重发原请求行为，认证过期后提示重新登录/重新准备，由用户重新发起；不改变其他业务请求的默认认证策略。草稿修改、切换节点、切换工作流、关闭面板、unmount 均同步使本地请求代次失效；旧 prepare/execute 响应和错误不能回写新面板。浏览器 abort 仅关闭接收，不呈现“服务端已取消”。

本次记录只保存在组件内存，不进 localStorage/sessionStorage/URL 参数，不显示长期审计链接，不自动查询 `/runs`。失败与结果未收到采用不同状态；超限/截断/过程缺失明确提示。失败节点的部分输出标“诊断”，已完成子节点可查看，不标为全次调试成功。不得把调试结果加入正式 task SSE 画布运行实例或聊天历史。

## 7. 前置门禁、文件范围与任务卡

既有 VARCHAN/LOOPCYCLE/SEND/CALLBACK/01B EXP 已关闭，只能复用已证实的正式配方，不将历史实验等同于本次调试实现验收。本次增加 **EXP-P6-02**：先用当前真实依赖和已有节点模板做离线只读/测试探针，证明直调 Runnable 的 callback/tracing/线程上下文、模拟 body metadata 和 active-definition → pinned child registry 的上下文传播，以及 soft deadline/finally reset；不访问真实模型或外网，不修改产品实现。结论与原始命令持久记录，并在既有 api-exploration-1x 索引登记；关闭后才编码依赖的调试执行器。失败不能改用直接 execute 或跳过 tracing。

拟定文件范围（计划可在此范围内细化私有 helper，不改变公开冻结接口）：

- 引擎 `app/workflow/single_node.py`；`validation.py/topology.py/graph_builder.py/registry.py/_audit.py/rules.py` 仅按需要提取共享私有逻辑；节点模板、factory、resolver、ports 冻结接口不变，不逐节点重写业务。
- 宿主 `app/schemas/workflow_debug.py`、`app/services/workflow/node_debug.py`、请求内 recorder/投影；`app/workflow/api.py` 为组合根，`app/core/config.py` 增部署项和限流。若抽取既有脱敏 helper，应处于可复用宿主纯工具层，DB recorder 与 SSE 原语义保持，不让引擎 import 宿主。
- 前端 `agent-web/src/api/workflow.ts`、独立调试 composable/面板、当前 Designer/NodeConfigPanel 的接线；`utils/request.ts` 仅按需要添加单次请求禁止自动重发选项，复用统一请求层、错误定位和设计令牌，不引入状态管理框架。
- 测试仍在 `tests/unit/workflow/`、`tests/integration/workflow/`，宿主相关测试按既有布局；前端在 `agent-web/tests/`。不新增迁移、不修改 audit/定义 schema 或 cleanup。

| 任务卡 | 行为 RED、实施及验收边界 | 依赖 |
| --- | --- | --- |
| **TC-P6-02-01 契约模型与目标校验** | 独立 DTO；范围/作用域与类型正确，重复/祖先冲突及非法值定位；literal/escaped/ref/deep object；无关配置失败不阻断但歧义有关作用域拒绝；默认 required/null 守卫；不复制完整校验器 | 书面契约已批准并回写 |
| **TC-P6-02-02 输入准备与快照装配** | 管理员 prepare、真实只读事实、hash/base_version/ID、自动 pin 与有效子 outputs；无执行/无写入；旧根版本和并发新版本不重绑；execute 未 pin/hash 不符拒绝 | 01 |
| **TC-P6-02-03 内存记录与投影** | 请求专属 RunRecorder 完整 start/finish、同 key/loop/Send/并发关联；脱敏/单文本及总容量，partial/error/缺 finish 不伪造；collector 故障标不完整、根终态保留；有界收集而非事后截断 | 01 |
| **TC-P6-02-04 隔离执行与子流** | 正式 BaseNode 模板跑五种节点；loop body 游标/mock literal；实际 pin task 闭包及深度/环/输出守卫；trace/span/token 离线链；两个重叠根及失败后 contexts 复位；deadline 与取消不伪造 | 02、03、EXP-P6-02 CLOSED |
| **TC-P6-02-05 HTTP 生命周期** | execute 独立限流/授权/容量前置、4xx/503 无执行、200 failed/tree；真实 transport/worker 断线与清理、不自动重跑；无 Valkey/DB audit/检查点写入；前端15秒默认不误用 | 04 |
| **TC-P6-02-06 前端临时调试** | 准备/类型表单/原表达式/规范化 pin 快照/结果树；loop 与未知类型提示；未保存草稿不 PUT；代次失效和迟到 success/error；失败/未收到/截断/省略；不持久存储，不混正式 overlay | 02、05 |
| **TC-P6-02-07 产品链与收口** | 后端生成固定响应样例驱动前端 mounted 联测；真实 PostgreSQL 只读装配 + 假模型/工具，前后 audit/定义/版本/引用/聊天/checkpoint 无新增写入；完整门禁、覆盖率、整段独立复核、七维验收、状态/导航/报告收口 | 01–06 |

每卡 RED → 实际失败原因确认 → GREEN → REFACTOR，保留原始日志、命令、源快照和独立复核结论。子代理只负责派发卡，不自行再委派；逐卡实施与契约/质量复核，最后整段复核和限定修复，主代理核查证据。EXP 测试和产品验收分开，不用玩具探针替代最终真实入口。

## 8. 验收矩阵与执行要求

| 验收项 | 必须证明的行为 | 任务卡 |
| --- | --- | --- |
| 范围 | 五类节点实际执行，根前后继零调用；loop 容器拒绝，body 单节点；无关坏配置、未知插件不实例化 | 01/04/06 |
| 引用与数据 | 嵌套 ref/template/escaped literal、类型保真/副本、合法上游/loop collected、兄弟/下游/body 外/自引用负例、json 黑盒/深度；required/null/default，父子/重复冲突；history_text一致且无真实会话访问 | 01/02/04 |
| 契约与能力 | Python main/AST/沙箱，不受 sandboxed=false 绕过；HTTP literal/动态 URL SSRF；LLM/react provider 与 tracing、React 次数/工具；输出违约 failed，展示截断不改变闸门 | 01/04/05 |
| 子流 | 准备 pin/同流不同版/冷 registry/完整可达 pin；父选中节点→task→task，环/超深/chat 子流拒绝；并发 PUT不换快照、子输入独立 | 02/04/07 |
| 并发与上下文 | 重叠调试、同 key 轮次/Send、成功与异常/timeout/collector故障后下一请求，记录/游标/active definition/trace 不串 | 03/04 |
| 无持久化 | prepare 成败与 execute 成败/断线/超时均不写定义、快照、引用、审计、镜像、Valkey、真实 chat/checkpoint；全局 registry 定义/编译缓存不变。仅“审计查询为空”不够，需 SQL/端口调用证据 | 02/05/07 |
| 容量与故障 | 输入阈值±1、无/伪 Content-Length、bindings 深值；节点条数/字节边界、长 list/object、单文本截断、collector 故障/非JSON；真实根终态和遗漏标记，内存收集 bounded | 03/05/07 |
| 交付与UI | 真实响应 fixture、组件交互；输入4xx不run、运行failed与未收到区分、断线worker一次执行到结束、无自动重试、专用timeout、迟到响应不回写、不进浏览器存储 | 05/06/07 |
| 兼容/性能 | public 方法和共享模型完全比对；无 engine→host，安全 import、无多余编译/无关装配；现有 PUT/publish/tasks/chat/SSE/审计回归；有界收集的规模对照，明确不作生产LLM/SLO结论 | 07 |

逐卡执行项目强制 `uv run pytest -m unit`、`make lint`、`make typecheck`；相关前端卡运行 Vitest、类型和构建。最终在同一产品快照执行必需全量单元及 workflow 相关 integration、前端全量回归、编译和契约/依赖门禁。命令模板由后续实施计划明确路径/环境；命令缺失、无效或失败不能填 PASS。

所有 app 测试/探针使用完整离线环境与应用 DNS/socket/SDK guard，预备真实 tokenizer 本地缓存；不能仅靠 UV_OFFLINE 声称隔离。真实 PostgreSQL 只使用经身份核验的既有专用验收库，具备精确 host/port/db/user/container-task-label/live-revision 检查；凭据不打印到日志，允许测试 fixture 的独立事务建样例，不授权开发/生产 reset 或全库清理。heavy backend/frontend 顺序执行，保留真实失败与替代证据适用性，不修订历史为成功。

覆盖率：本次新增可执行代码至少 80%，提供文件/未覆盖行/分母/源码 hash；同时报告后端/前端整体覆盖率，不混淆行与函数指标或旧源码结果。七维报告覆盖编译、单元、功能、接口、覆盖率、兼容、性能；性能采用离线 fake 调用、输入/收集规模与隔离并发证据，不访问真实 LLM。

证据持久目录约定为 `docs/changelog/workflow-reimp/evidence/p6-02/`（实施时创建）；保存原始 RED/GREEN/门禁、EXP、任务与整段复核、工程裁决及代价、source/command/hash、七维报告。持久化并核对可读性后才清理本次临时 workspace。报告不得依赖压缩会话或临时目录。

## 9. DoD 与当前状态

- [x] 本文及书面设计获人工审阅；§2 已获批准并回写最高契约，现有签名/正常入口规则不变（2026-10-02，原稿 `51257b8`）。
- [x] 独立实施计划已生成、审阅批准，沿用当前分支及子代理逐任务方法（2026-10-02，计划提交 f35d569）。
- [x] EXP-P6-02 关闭，原始探针与索引可读；所有 TC-P6-02-01..07 有实现、测试及独立复核。
- [x] 所有必需命令有效通过，实际产品链覆盖 §8；无真实外网/LLM，隔离 DB 范围有证据。
- [x] 新增覆盖率达标、冻结公共接口与依赖比对通过；既有 P1–P5/01A/01B 不回退。
- [x] 整段代码复核的重要问题关闭，rdp-verification 七维结论有效通过；限制与失败历史如实记录。
- [x] 本文 DoD、P6 进度、候选清单、README/CONTRACT 当前状态与持久报告一致；P6-03 等后续范围仍明确。

截至 2026-10-03：书面稿/契约增补与独立计划均获批准；[EXP-P6-02](p6-02-exploration.md) 完成离线探针及独立复核，门禁 CLOSED。TC-01..07 仍未交付，从 Task 1 开始实施。组合 DoD 第一项保持未勾选，不能以 EXP 代替全部产品任务；尚未创建调试产品代码、迁移或端点。

2026-10-05 更新：TC-P6-02-01 DTO/纯目标校验/字面绑定经 `ca162cb` 修复与限定复验关闭 I1–I5；[Task 1 收口](evidence/p6-02/controller/task-1-closure.md)保留门禁、原始复核及非阻塞 Minor。TC-02..07、整段复核和七维验收仍待完成；本文组合 DoD 不提前勾选。

2026-10-06 更新：TC-P6-02-02 只读装配/pin/hash/准备响应已实施及独立复核，`303c5f2` 限定复验关闭 I1 混合静态工具遗漏和 I2 caller identity-map 事实污染；[Task 2 收口](evidence/p6-02/controller/task-2-closure.md)保存真实 RED/GREEN、603 focused/3391 unit、同源码门禁及 97.06% 修复新增行覆盖率。TC-03..07、整段复核和七维验收仍待完成，两个非阻塞 Minor 留最终处理；本次未交付调试 HTTP 入口或实库验证，组合 DoD 保持未勾选。

2026-10-06 Task 3 更新：TC-P6-02-03 有界内存记录/纯投影已实施及独立复核；`42be9b6` 限定复验关闭 I1 已接纳记录的终态丢失。[Task 3 收口](evidence/p6-02/controller/task-3-closure.md)保留原始反例/RED、88 focused/3455 unit、同源码门禁与修复新增行 36/36。TC-04..07、整段复核和七维产品验收仍待完成；独立根终态/最终结果组合属于 Task 4，HTTP/实库验收未交付，组合 DoD 保持未勾选。

2026-10-06 Task 4 更新：TC-P6-02-04 正式隔离执行及根结果组合已实施、独立复核。`555ea54` 限定复验关闭 I1 超期异常分类和 I2 HTTP 实际字段预检；[Task 4 收口](evidence/p6-02/controller/task-4-closure.md)保留239 focused/3520 unit、原始失败/警告、同源码门禁和36/39修复语句覆盖率。TC-05..07、整段复核和七维验收仍待完成，HTTP/实库验收未交付，组合 DoD 未勾选。

2026-10-06 Task 5 更新：TC-P6-02-05 HTTP/DI/入站容量/worker生命周期已实施及两席独立复核，源码`2c12a69`。 [Task 5 收口](evidence/p6-02/controller/task-5-closure.md)保留819 focused/3588 unit、真实ASGI/Session释放、同源码门禁与139/142新增语句覆盖率；所有业务failed/交付故障/准入零执行边界按本卡验收。三项非阻塞Minor留最终复核；TC-06..07、整段复核及七维产品验收仍待完成，真实PG与浏览器链未交付，组合DoD继续未勾选。

2026-10-06 Task 6 更新：TC-P6-02-06临时调试客户端/内存面板/画布接线已实施，最终源码`dfe5c11`。两席独立复核发现非草稿capture与key恢复锁定，原作者修复后经独立限定复核关闭；[Task 6 收口](evidence/p6-02/controller/task-6-closure.md)保存122 focused/965 frontend、强制类型重建/构建、适用后端3588 unit/lint/typecheck、最终新增执行行307/307，以及历史失败/保密例外和警告。TC-07实际PG/golden产品链/整段复核/七维验收仍未完成，组合DoD保持未勾选；P6-03仍待独立澄清。

2026-10-08：TC-P6-02-01..07 已实施、独立复核并完成获批范围七维验收。最终源码7c8620dd，证据76e23c79；整段复核C0/I0/M8，唯一限定复核关闭M1/M8，M2–M7六项非阻塞Minor保留，M7越界索引过滤真实失败不影响当前完整HTTP响应。详见[验收报告](evidence/p6-02/verification-report.md)。P6-03仍待独立澄清、书面spec/设计与计划批准；未push/merge/deploy/reset。
