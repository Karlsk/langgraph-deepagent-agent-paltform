# Spec-P6-03 · snippet 复制与粘贴

> 状态：**书面稿/设计/增补 `ed8c65a1` 与独立计划 `effdf1b7` 已分别获批，EXP CLOSED；TC-01..06 获批范围已实现、独立复核并完成七维验收与文档收口（2026-10-10，最终修复 `2334c51b`），8项非阻塞Minor保留**。
> 用户已逐项确认九项产品决策、架构 A 与五部分设计，并批准本稿、设计和定向增补；实际实施计划 `effdf1b7` 已另获批准。
> 当前最高权威：[CONTRACT-v2](CONTRACT-v2.md) v2.6.3。本稿涉及的新增接口、局部校验与片段改写语义已据[获批增补](p6-03-contract-amendment.md)定向同步；计划批准、EXP 关闭后方可编码。
> 配套：[设计](../../superpowers/specs/2026-10-08-workflow-p6-03-snippet-design.md)、[决策与进度](p6-progress.md)、[原 P6 候选清单](spec-p6-streaming-debug-snippet.md)。[独立实施计划](../../superpowers/plans/2026-10-08-workflow-p6-03-snippet-copy-paste.md)已按实际提交 `effdf1b7` 获批。
> 基准：workflow-reimp@a33f2daade46a2eb35092959066cf189f2d1b0b0；沿用当前分支、逐任务子代理实施及独立复核。P6-01A/01B/02 的获批范围已分别交付，P6-02 六项非阻塞 Minor 不由本稿自动关闭。

## 1. 目标、已确认决策与范围

用户在 DSL v2 画布中选择一组节点，将眼前的未保存草稿复制为 JSON 片段，在同一或另一个工作流中粘贴。片段内的节点是独立副本；修改任一副本不改变另一工作流。外部数据引用由用户在目标工作流中显式绑定。

| 决策 | 已确认行为 | 对应细则 |
| --- | --- | --- |
| 1 · 来源 A | 当前画布草稿，包含未保存修改；不自动保存或生成工作流版本 | §3.1、§4.1 |
| 2 · loop 容器 A | 选择容器自动包含全部 body 节点及内部连线 | §4.1 |
| 3 · body 选区 A | 只选部分 body 节点也自动扩展为所属完整 loop | §4.1 |
| 4 · 外部依赖 A | 应用前显式绑定；同名仅候选，不自动复制前驱 | §3.3、§4.3 |
| 5 · 携带范围 A | 节点定义、内部连线、选区布局与依赖描述；全局声明和取值由目标提供 | §3.2 |
| 6 · 接入 A | 不携带外部边或 END 边，不修改入口；粘贴后手动连线 | §4.1、§5 |
| 7 · 源校验 A | 选区与必要依赖必须合法；无关语义错误不阻断 | §4.2 |
| 8 · 子流 A | 保留子流 ID/pin；缺 pin 按正式规则在导出副本中固定 | §4.4 |
| 9 · 草稿 A | 可先加入未接线草稿；正式保存、发布和执行仍独立校验 | §4.5 |
| 架构 A | 后端导出和只读导入准备，前端一次性应用草稿 | §2、§3、§5 |

支持现有 llm/http/python/react/subworkflow/loop 节点，以及结构合法的未知插件节点的无损复制。不增加 P7/P8 节点能力、不放开同图 loop 嵌套或 body fan-out，不建立片段库、共享片段依赖或子工作流克隆系统。

复制 subworkflow 调用节点继续引用原来的不可变子 task 快照；这不把普通片段节点变成共享定义。片段不携带源工作流全局 inputs/outputs/config/state/secrets、features、入口、状态、工作流版本、运行记录或已解析宿主数据。节点自身的 inputs/config/outputs/is_answer 保留，除正式子流 pin/输出同步及明确的 key、引用和布局转换。

## 2. 权威、组件与副作用边界

### 2.1 获批并生效的契约增补

增补与最高契约的逐条落点见[获批增补](p6-03-contract-amendment.md)。新语义限定于 P6-03：

- 允许共享的片段数据模型、纯转换模块，以及 validation 内唯一的片段作用域适配。
- 复用正式 DSL 组件、引用提取/路径解析、结构、类型、loop 与嵌套规则；API 不自拼规则。
- 保存/发布的 validate_definition、既有 Phase、冻结公共签名和异常族保持原样。
- 旧 rewrite_ref_paths 保留原签名和已有行为；片段使用同模块中的私有、完整路径改写适配。它保留转义、限定值位置和命名空间，不调用运行时解析，不执行插值。
- 增加 §3 的两个登录用户接口及 §6 的限额、诊断；没有 DB 迁移、新执行路径或事件类型。

### 2.2 数据模型和依赖方向

片段纯数据模型单点定义于拟新增的 app/workflow/snippet_models.py，仅依赖 DSL、Pydantic 与标准库；Node、Edge、FieldType 等直接引用现有 DSL 模型。HTTP 外层请求/响应模型在 app/schemas/workflow_snippet.py 引用这些类，不能复制其定义。

app/workflow/snippet.py 负责选区、隔离副本、确定性改名及转换编排；validation.py 承担作用域/类型校验，value_resolver.py 承担正式路径提取、解析和片段私有改写。引擎不 import 宿主 schema/service/core，不实例化节点、编译器或 registry。

宿主 app/services/workflow/snippet.py 负责读取已提交的定义/不可变版本等必要事实并装配 ValidationContext；组合根 app/workflow/api.py 负责 async HTTP、鉴权、限流、实际字节限制和信封。既有同步 Session 读取通过现有线程适配运行，不在事件循环中阻塞；不改变 store 的冻结 Session 接口。

### 2.3 只读保证

两个请求均不保存定义、分配工作流版本、更新引用表、写审计/镜像/checkpoint/聊天或 Valkey，不修改全局 registry、调用者草稿、传入事实或另一请求的数据。不创建执行 ID 或 trace/span，不探测远端能力、不调用模型/工具、不解析环境密钥值。

必要事实按一次请求的一致只读视图装配；宿主不 flush/commit，也不把 caller-local 的 new/dirty ORM 行当作已提交事实。已存在的 caller 事务及待提交对象仍归调用者，不能为读取而提交、清空或回滚它们。没有必要事实时无需读库；所需数据库事实不可用时返回 503，不能从镜像回退。

根工作流 ID 只用于草稿身份，不要求已保存的根定义或根 version 快照存在；这与 P6-02“先创建一次”的执行规则不同。已保存工作流仍复制提交的草稿，不从 DB 替换根正文。子流和引用到的宿主资产则按正式已提交事实核验。

## 3. HTTP 和片段数据契约

前缀仍为 /api/v1，响应沿用 {code,message,data}。新外层模型 extra=forbid；整数版本/限额和引用段严格校验，不接受 bool 冒充整数。DSL 组件沿用现有约束，不另行收紧 Node.config。

### 3.1 导出请求与响应

POST /workflows/{workflow_id}/snippet

请求字段：

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| definition | 完整草稿 JSON 对象 | 通过现有 DSL 组件及源草稿结构解析；保留原始声明存在性，不直接作为已保存定义 |
| node_keys | list[str] | 非空、唯一、严格字符串；每项指向唯一实际节点，不能选择 END；顺序不决定导出顺序 |

definition.workflow_id 必须是正式合法 ID，并与路径一致；新建草稿也需先填写合法 ID。definition.version/status 仅属于输入草稿，不赋予保存或发布语义。源基本 DSL 解析错误仍拒绝，不因局部复制容忍重复 key 等结构歧义。

成功 data：

| 字段 | 内容 |
| --- | --- |
| snippet | §3.2 的完整版本化片段 |
| selected_node_keys | 按源节点顺序排列的原选区 |
| expanded_node_keys | 按源节点顺序排列的最终选区，包括自动扩选的 loop/body |
| omitted_edges | 未携带边界边的描述：source、target、label、has_condition；不携带条件表达式或外部节点定义 |
| warnings | 既有 {code,field,message} 提示，例如自动 pin |
| limits | 本次实际 §6 限额 |

expanded_node_keys 包含原选区；空选择、未知 key、重复选择或 END 用 SNIPPET_SELECTION_INVALID 定位。被省略的边只作预览说明，不自动转成目标连接或待绑定变量。

### 3.2 可复制的 SnippetDocument

| 字段 | 类型/规则 |
| --- | --- |
| format | 固定字符串 workflow-snippet |
| snippet_version | 严格整数 1；它是片段格式版本，不是工作流版本 |
| schema_version | 固定字符串 "2" |
| source | {workflow_id: str, kind: task/chat}，仅来源说明，不是权限或实时依赖 |
| nodes | list[Node]，非空、唯一 key，按源顺序；只含扩选节点 |
| edges | list[Edge]，按源顺序；两端都属于 nodes，不含 END |
| layout | dict[str, JSON对象]，只含片段节点 key 对应的布局记录；x/y 若存在须为有限数，保留该节点的附加布局字段 |
| dependencies | §3.3 的外部依赖描述，按正式运行值位置首次出现顺序去重 |

节点声明按原始语义保真：FieldDef.default 未声明与显式 null 不合并；嵌套 fields、静态代码、未知配置和节点附加合法数据不丢失。Node/Edge 的非法组件键仍按 DSL 拒绝；片段节点 key 超过现有存储上限 128 字符时以 NODE_KEY_INVALID 拒绝，不静默截断原 key。序列化采用片段声明保真的完整投影，不依赖 P6-02 的任意 include/exclude 索引过滤，也不修改普通 DSL model_dump 行为。

layout 不复制工作流级的无关布局元数据；未提供节点位置时使用现有画布投影默认位置。非有限坐标不能进入 JSON。片段定义不做审计脱敏或长度截断来冒充可执行副本；遵守正式 R5 与结构规则，越限拒绝。

dependencies 每项：path: list[str]、type: FieldType|null、fields: list[SnippetFieldShape]|null、uses: list[list[str]]。SnippetFieldShape 只包含 key/type/required/fields/description 等类型描述，**没有 default 或取值**，不直接导入为目标声明。type=null 表示正式契约未声明具体类型，不能根据样例推断。

uses 是相对于片段的 DSL 位置，如 nodes/1/inputs/prompt 或 edges/0/condition/left。模板多次读取同一路径只产生一个依赖，但保留全部不同使用位置。内部节点引用和合法的 sys.trace_id/run_id/started_at、完整 loop 产生的迭代游标不列为待绑定外部依赖。

### 3.3 导入准备请求与响应

POST /workflows/{workflow_id}/snippet/prepare

| 请求字段 | 类型/规则 |
| --- | --- |
| definition | 完整目标草稿 JSON 对象，路径 ID 与草稿 ID 一致 |
| snippet | §3.2 的片段，导出过不构成免校验凭据 |
| bindings | 默认 []；每项仅 {source: list[str], target: list[str]}，不携带运行值 |

只允许绑定实际存在的完整外部路径；source 唯一，不接受额外、重复或对原生成字段的重绑。target 必须来自目标工作流在该使用位置正式可引用的路径。合法读取目标 sys 字段可以作为路径目标，但不能提供值或覆盖系统生成数据；loop 游标目标仍受本次复制 loop 的实际 body/求值阶段约束。父路径和子路径若分别出现在原表达式中，分别显式绑定；不会推断前缀替换，也不会制造 P6-02 的变量替身数据。

目标可以 nodes=[]、entry_point=""，但 ID 与其他已提供 DSL 组件必须合法；空目标仅是准备入口允许的编辑状态。先做 JSON/组件结构检查，组装隔离候选后复用正式 DSL 模型；不伪造节点或自动设置入口，不改变 WorkflowDefinition 的普通非空约束。目标已有语义问题按 §4.5 分类。

成功 data：

| 字段 | 内容 |
| --- | --- |
| ready_to_apply | 全部外部依赖已合法绑定且片段无阻断问题时 true；不表示整图可保存/发布/执行 |
| prepared | true 时为 {nodes,edges,layout} 的隔离补丁；false 时 null，不包含目标全局字段 |
| key_mapping | 片段每个原 key 到最终 key 的映射，包含未改名项 |
| requirements | 后端重建的外部依赖清单及其使用位置；源 type/fields 仅说明，不提升合法性 |
| variables | 目标变量描述列表，统一列一次，不按每项依赖重复整份目录；只含路径、类型/结构、作用域等元数据，没有值/默认值/密钥内容 |
| remaining_dependencies | 尚未显式绑定的完整路径数组 |
| blocking_issues | 此成功响应中仅未绑定导致的 SNIPPET_BINDING_MISSING；与 draft_issues 分开 |
| draft_issues | 允许留在草稿的正式定位问题，字段位置基于组装后的目标候选 |
| warnings | 非阻断提示 |
| target_hash、snippet_hash | 对本次输入原 JSON 分别计算的规范化 SHA-256，仅用于辨认预览输入 |
| limits | 本次实际 §6 限额 |

变量候选复用正式目录的字段展开/黑盒/深度规则。专用绑定列表可描述目标声明的 secrets 路径，但不改变冻结 VariableCatalog 五段结构、不暴露环境/provider 名称或解析值。sys 候选只授予正式可见的读取，不授予覆盖值；chat 的 sys.history/history_text 仅在合法 chat 上下文中作为候选，迭代游标按复制后的所属 loop/body 标明可用范围。节点候选可能需要后续接线，展示不能声称其已保证为前驱；不提供跨 loop body 边界的非法候选。

缺少绑定可用 200 返回准备未完成状态；已提交的非法绑定、格式、片段内部错误或依赖成环用 422 拒绝，不返回可应用补丁。ready_to_apply 不采用整图 ValidationReport.ok 冒充判据。

hash 规则：UTF-8 JSON、mapping 键排序、紧凑分隔符、ensure_ascii=false、拒绝非有限数，保留数组顺序及字段是否声明。hash 不包含运行身份、宿主解析数据，不是签名、权限或免重新校验凭证。前端用本地请求代次与原输入快照阻止过期应用，不依赖跨语言浮点 JSON 格式恰好一致。服务端不保存预览 token/session，任意有效请求都须独立校验。

### 3.4 权限、限流与错误

两个接口复用 get_current_user；未登录 401、限流 429。独立限流键 workflows_snippet_export、workflows_snippet_prepare，默认各 20 per minute，沿用部署配置覆盖机制。

| 场景 | HTTP/处理 |
| --- | --- |
| 成功导出或合法的准备状态 | 200 信封；准备状态按 ready_to_apply 区分 |
| 非法 JSON/DSL、未知格式版本、选区或已提交绑定错误、pin/依赖错误 | 422，现有定位字段列表；不回显原值 |
| 实际入站/出站字节或结构容量超限 | 413，SNIPPET_LIMIT_EXCEEDED，指出限额类别；不返回截断片段 |
| 必要已提交事实读取不可用 | 503；不使用 YAML 或伪造默认事实 |
| 非预期宿主故障 | 500，structlog exception 保留内部 traceback；响应不包含原草稿/密钥 |

不新增引擎异常类。新的 ISSUE_CODES 增补如下，其他错误优先复用现有码：

| 诊断码 | 使用 |
| --- | --- |
| SNIPPET_FORMAT_UNSUPPORTED | format/snippet_version/schema_version 不支持 |
| SNIPPET_SELECTION_INVALID | 空/重复/不存在选区或 END |
| SNIPPET_BINDING_MISSING | 尚未填写的实际外部依赖，准备 200/ready=false |
| SNIPPET_BINDING_INVALID | 多余、重复、非法 source/target 或试图覆盖生成字段；不存在字段/类型/作用域优先现有码 |
| SNIPPET_DEFINITION_MISMATCH | 路径与草稿 ID 不同 |
| SNIPPET_LIMIT_EXCEEDED | 字节、节点、边或 JSON 深度容量限制 |

REF_INVALID/REF_NOT_FOUND/REF_TYPE_INCOMPATIBLE/JSON_BLACKBOX_PATH、loop 码、子流/嵌套码和 DSL_SHAPE_INVALID 按正式含义复用。前端“预览失效”是本地状态，不新增服务器异常或伪造 HTTP 409。

## 4. 转换与校验细则

### 4.1 选区闭包与边界

从所选 key 集合开始：加入所选 loop 的完整 body；任何所选 body 成员唯一属于 loop 时，再加入所属 loop 及其完整 body，直到闭包稳定。loop 归属来自显式 config.body，不由画布坐标判断。缺成员、重复归属、同图嵌套或相关配置不可靠时使用正式诊断拒绝；不静默删成员修成合法 loop。

导出节点按源 nodes 顺序；边按源 edges 顺序。只保留最终选区中两端均为真实节点的边，包括条件与 label 的原始值。与外部节点、END 相连的边列入 omitted_edges；它们的条件不进入片段依赖提取，不复制外部节点或根 entry_point。

普通片段允许多个连接分量，但每个已复制 loop 内部必须完整合法。截断分支/汇合或调度回边会在边界预览提示；它们不是可运行整流的承诺，用户在目标重新接线后走正式校验。

### 4.2 源与片段校验

源必须通过基本 DSL 组件解析和相关结构证明。局部语义范围为扩选节点、保留边的运行值、其声明/引用提供者所需契约、原拓扑和完整相关 loop、选中子流的必要钉选闭包。源引用合法性在原草稿证明，不以删掉边的片段假图证明前驱已产生。

无关节点的坏配置、未连接、不可用子流、根最终 output/Answer 未完成不阻断；用于证明选区原作用域的歧义结构仍阻断。只读取本次需要的宿主配置事实，不为无关节点解析密钥或创建能力客户端。

片段来自不可信的粘贴文本。后端从 nodes/edges 的正式运行值位置重建内部/外部引用和使用位置，并核对 dependency 路径集合；不能靠删除依赖描述、伪造 type/uses/source.kind 绕过绑定或约束。源类型描述作提示；权威类型检查以目标字段契约、使用位置及正式类型规则为准。正式规则未声明类型或把 json 视为黑盒时，明确返回未知类型/黑盒边界，不根据宿主值推断，也不宣称静态证明了实际运行数据。

内部节点引用、body 与边端点、组件/配置契约、同图 loop 规则以及子流闭包是片段应用阻断项。未注册插件只校验可证明的结构、声明与 inputs，不实例化未知类型；不猜测未知 config 中哪些字符串会被运行时解析。它们保持原样，正式节点实现将来负责其专用语义。

### 4.3 key 与引用改写

先保留全部目标 key 和所有片段原 key，再依片段节点顺序分配冲突名称：原key_copy、原key_copy_2、原key_copy_3……，跳过已占用/保留名称。无冲突 key 保持不变；新 key 满足正式 NODE_KEY_RE 和存储长度约束，必要时截短基干以容纳后缀并保证唯一。uuid 形态的原 key 无法承载后缀（v2.7.0 起 NODE_KEY_RE 双形态），冲突时直接分配全新 uuid4。重复粘贴独立分配名称，不能复用上一副本的身份。

同时改写 key、内部边端点、loop.config.body 和 layout key。边的 label 是显示/路由标签，保持原值，不按字符串替换猜测其含义。被声明为运行值的位置仅为 node.inputs、subworkflow.config.inputs_mapping、loop.config.items/while/exit_when、保留边条件 left/right；递归采用正式值语法。

对原始路径只做一次转换：内部 nodes 路径按 key_mapping 改名；实际外部路径按完整 bindings 替换；生成字段保留。绑定指向目标已有节点的路径不能被后续内部改名再次改写。对象叶仍为 {ref: [段...]}，模板叶仍为 ${...}，不把 ref 转成字符串，不做运行时求值。

例如片段内部 fetch 改为 fetch_copy，内部 nodes.fetch.outputs.response 随之改写；外部 input.fetch 保持其命名空间，须由对应 binding 决定；外部绑定到目标 nodes.fetch.outputs.response 时，该目标 fetch 不被改成片段副本。

转义 $${nodes.fetch.outputs.response} 字节不变，不去掉美元符号；Python 代码、节点类型/名称、静态 model/provider 配置、声明默认值及普通字面数据不因包含类似路径的文本被改写。模板字符串中的真实占位路径才转换。同一输入多次出现或对象/list 嵌套都覆盖，不能循环套用单 key 改名导致级联替换。

引用提取/非法路径诊断复用 extract_ref_paths 和 parse_ref_string。片段私有改写适配集中于 value_resolver，不新增另一套运行取值规则。既有 rewrite_ref_paths 的泛命名空间映射与转义行为保留，其旧调用/测试不被本次静默改约。

### 4.4 子流与其他宿主能力

导出时，显式 version 原样保留；缺失 version 按 P4 正式规则解析最新已提交版本，并仅在片段副本中固定。节点 outputs 按所钉快照同步，提示自动 pin 的节点位置和最终版本。输入映射、允许嵌套方向、深度与完整可达钉选闭包按正式规则校验。

准备时每个 subworkflow 必须已有固定正整数 version；缺 pin 不自动重新挑“最新”。重读其必要事实，校验该 pin 可用及加到目标 ID 后不会产生环/越深/禁嵌 chat。不得静默升级、克隆子流、展开成普通节点或保留不真实的输出契约。新建目标也用其合法 ID 做嵌套证明。

保存时会再次读取事实，prepare 成功不保证此后删除、权限或依赖变化仍可保存。运行仍只由正式入口执行；复制/准备不验证平台真实连通性。静态 provider/工具引用按已有可查询配置事实处理，不启动客户端、不读取 secret 值，不为可移植片段导出宿主配置。

### 4.5 导入阻断与草稿诊断

准备先在隔离副本中进行片段本身、binding 目标声明/类型/跨 body 边界和子流依赖证明；有具体阻断错误则 422。未填 binding 不使用原路径、同名目标或空值代替；返回 200/ready=false。

全部绑定合法后组装仅供检查的目标候选，保留目标全局字段/现有节点和边，增加片段补丁。根入口/终端输出未完成、新增分量未接线及其导致的前驱保证/可见性问题作为 draft_issues；用户接线后必须由正式完整校验重新证明。目标原有的无关语义错误也单列。片段内非法 ref、结构或跨 loop 边界不能因处于草稿而转成“可应用”。

不得按错误码一刀切降级：同一个 GRAPH_TOPOLOGY_INVALID 若表示非法端点是阻断，若仅来自尚未接入目标入口的新增分量才是草稿诊断。不能调用完整校验后丢掉错误来冒充源选区合法性，也不能删边补链伪造引用可见。局部适配共享 validation/topology 的正式规则和事实，只改变本次检查范围与结果分类。

ready_to_apply 的正式后续门禁是已有预检/PUT/publish/tasks/chat 入口。补丁没有“已验证可执行”标记；不自动保存、发布、执行或修改目标 entry_point/status/version/features/全局契约。

## 5. 前端流程与并发隔离

画布保留现有单节点配置焦点，同时增加独立多选集合（多选点击/框选，具体 VueFlow 接线经 EXP 确认）。仅选择真实节点；点击 END 不使其成为可复制节点。选择变化不是 DSL 修改，不触发保存或丢失节点表单草稿。

复制：捕获当前已同步到规范草稿的输入及所选 key → 导出预览 → 展示最终扩选/外部依赖/省略边 → 用户复制 JSON。未提交的非法表单/JSON、key 重命名草稿或图文冲突先提示完成编辑，不能悄悄复制旧模型。已有不相关的后端语义 issue 不等于前端输入尚未同步，不能据其禁掉合法选区复制。

粘贴：输入 JSON → 准备获取候选/依赖 → 用户逐项选择目标路径 → 准备得到改名表、pin、补丁与草稿诊断 → 明确应用。没有依赖时可直接取得准备结果。已选择同名候选仍需本次用户确认；不得只凭同名自动完成。非法 JSON 或接口失败留在当前面板，不应用半个片段。

应用在本地一次操作内完成：核对请求代次和捕获输入仍匹配，构建 next definition 及完整画布投影，成功后替换；失败保持原 definition/nodes/edges/baseline。新增节点整体平移到当前视口，内部相对坐标与 layout 附加字段保留；现有节点、边与全局字段不变。缺位置使用现有默认投影。标 isDirty，用户手动接线/设置空图入口，随后显式预检和保存。

目标草稿任意语义/布局修改、片段编辑、binding 修改、关闭/unmount、工作流切换或编辑权限变化立即使旧预览及其 success/error 回调失效；源复制请求还跟踪源选区变化。按本地代次与捕获快照检查，不能仅比较工作流 ID 或使用服务器 hash 作权限。准备过程本身不覆盖画布；重复点击应用不能重复添加同一补丁，重复粘贴需重新准备。

所有请求走 api/workflow.ts 与统一 request.ts；沿用现有无副作用查询的认证策略，不引入执行重试。所有已登录用户均可编辑，与后端一致，当前保存/未完成输入/冲突期间禁用应用；不修改正式 task/SSE 运行实例或单节点调试状态来伪造片段运行结果。

系统剪贴板由明确“复制”动作写入；失败不显示复制成功，提供可选中 JSON 手动复制。粘贴通过文本输入，不要求自动读取系统剪贴板；不增加全局快捷键劫持或文件库。面板状态只存在组件内存，不存 localStorage/sessionStorage/URL/服务端；关闭清空。用户主动写入的系统剪贴板按系统生命周期保留。

## 6. 容量与诊断投影

本稿的默认值是已获书面批准的工程参数，已在产品设置中实现并完成容量边界验证。限额由宿主配置传入纯引擎，不在引擎读取 settings。

| 设置 | 默认 | 适用 |
| --- | --- | --- |
| WORKFLOW_SNIPPET_MAX_REQUEST_BYTES | 4,194,304（4 MiB） | 每个接口完整实际入站 JSON，解码前流式早止，不信任 Content-Length |
| WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES | 4,194,304（4 MiB） | 完整信封 UTF-8 JSON，包括目录、诊断及预览；超限不交付部分片段 |
| WORKFLOW_SNIPPET_MAX_NODES | 512 | 扩选后的片段节点数；准备亦独立复核 |
| WORKFLOW_SNIPPET_MAX_GRAPH_NODES | 2,048 | 源草稿、目标草稿及组装候选各自的节点数 |
| WORKFLOW_SNIPPET_MAX_GRAPH_EDGES | 8,192 | 源、目标、片段及组装候选各自的边数 |
| WORKFLOW_SNIPPET_MAX_JSON_DEPTH | 64 | JSON 容器结构深度（根深度 1）；与正式 fields 最大深度 3 分开 |

所有配置为正整数，错误部署值启动时报错。先检查字节和有界 JSON 结构，再进行递归/图分析；非有限数、非法 Unicode/JSON、重复 JSON mapping key 明确拒绝，不接受解析器覆盖后失去原义的内容。节点/边/层级限额在昂贵分析之前检查，loop 扩选及时检查节点上限。

必要子流闭包沿用正式最大嵌套深度；本次所读闭包的节点/边累计也受 graph_nodes/graph_edges 上限约束，超限拒绝，不无界遍历后再裁掉输出。引用使用位置和变量目录采用一次有界收集，不为每个需求重复整个图。响应编码前对整体投影计字节，过大用小型 413 信封替代；错误响应也不能复制巨量原值或错误列表。

这些约束限制可接纳输入和交付，不能声称是 Python 对象 RSS 硬上限、全部图算法线性、生产吞吐 SLO 或跨进程总内存保证。性能验收报告实际样例、并发、时间/资源观测及拒绝边界。

## 7. EXP、任务卡与文件边界

书面稿及契约增补批准 → 回写最高契约 → 单独生成并批准实施计划 → EXP-P6-03 → 按依赖实施。只复用已经关闭的既有 EXP 配方，不更改引擎运行算法。

EXP-P6-03 使用当前已安装的真实 VueFlow/DSL/Pydantic 依赖做最小离线探针，不改产品：

1. 证明多选/框选事件、单节点焦点和拖动数据可以分离，真实事件接线不回写 selected 等临时状态到 DSL。
2. 证明缺失/显式 null/default/嵌套 fields/未知 config 的完整 wire 往返，以及空目标组件解析后再组装；不复用任意 selector serializer。
3. 证明节点命名空间、转义、内部改名与外部 target 的一次改写边界；保留旧 helper 行为对照，不把已知旧行为说成合格片段改写。

在 docs/workflow-reimpl-plan/spec/api-exploration-1x.md 登记结果；本轮拟写 p6-03-exploration.md 和 evidence/p6-03/exp。EXP 关闭仅证明配方可行，不代替产品验收。Task 0 当前已执行并关闭，见[技术门禁收口](evidence/p6-03/controller/task-0-closure.md)；TC-01..06 已实现并独立复核，七维技术验证通过；文档/归档清理完成，当前结论见头部及验收报告。

| 原任务/子卡 | 交付范围 | RED/验收重点 | 当前状态 |
| --- | --- | --- | --- |
| TC-P6-03-01 | 共用模型、严格片段/HTTP结构、声明保真与容量输入 | 格式版本/错误定位/默认存在性/深度与空目标 | 已完成（6025ac9c，两席批准） |
| TC-P6-03-02 | 选区 loop 闭包、源局部校验、导出片段/依赖/pin | 原作用域、无关错误、边界提示、完整 loop、子 pin | 已完成（4273fff5 + fa447a08，两席修复复审通过） |
| TC-P6-03-03 | 确定性改名、完整路径绑定、私有引用改写和准备结果 | 同名命名空间/转义/级联/黑盒/非法绑定/草稿分类 | 已完成（6bdc36cf，两席修复复审通过） |
| TC-P6-03-04 | 宿主只读事实、两个 async 登录用户接口/限流/限额 | 已提交事实/事务所有权/无写入/实际字节/503 | 已完成（2f369cf7，两席修复复审通过；实库验收留TC06） |
| TC-P6-03-05 | 前端多选/复制/绑定/预览/一次应用及失效 | 实际 API DTO、取消/失败/迟到响应、焦点与布局 | 已完成（863529ed，两席修复复审通过；完整产品链/实库留TC06） |
| TC-P6-03-06 | 整体产品链、隔离实库、性能/覆盖率、最终复核与收口 | 三条完整复制链、后续正式执行、七维验收 | 技术验收/最终复核通过；文档与归档已收口，见[报告](evidence/p6-03/verification-report.md) |

拟定文件范围：上述引擎 snippet_models.py/snippet.py，validation.py/value_resolver.py/topology.py/catalog.py/dsl.py 仅按需共享纯逻辑；宿主 schema/service、组合根 API/config；前端 api/workflow.ts、workflow/v2Snippet.ts、片段面板/composable、WorkflowCanvas/Designer 和现有 v2 projection；AD-08 后端测试、agent-web/tests 与固定 JSON 样例。

不修改节点业务、registry/GraphBuilder/ports 冻结签名、数据库模型或迁移。共享提取必须证明原 API/校验行为不变；新同名数据类型不重复定义，schema 不能反向被纯引擎引用。

## 8. 验收矩阵与 DoD

| 维度 | 本次强制证据 |
| --- | --- |
| 编译/静态 | make lint、make typecheck、Python 编译；前端强制 type rebuild/build；依赖方向与冻结签名差异检查 |
| 单元 | 每卡 uv run pytest -m unit、lint/typecheck；片段行为 RED→GREEN→REFACTOR，最终后端和前端全量 |
| 功能 | 普通、完整 loop、钉选子流三条端到端链；选择→导出→绑定→改写→原子应用→手动接线→正式校验→假能力执行 |
| 接口兼容 | 401/403/429/422/413/503、信封与实际后端 golden 驱动前端联测；错误和非完成准备不能生成可应用补丁 |
| 覆盖率 | 本次新增/改动可执行行总体及每个有非零变更的文件 ≥80%；前后端分开报告分母与未覆盖分支 |
| 向后兼容 | 原 helper 行为、字段/Phase/类型模型、PUT/publish/tasks/chat/SSE/debug/catalog 与原画布编辑/运行进度回归；不将现存警告改写为本次已关闭 |
| 性能 | 固定普通/loop/多依赖规模和限额边界，单请求与并发准备、重复粘贴；实际耗时/资源/拒绝行为，不作生产 SLO 推断 |

最小反例集必须包含：

- 同名 input/config/state/secrets 与节点 key；连续 key 冲突、片段原 key 与候选后缀冲突、过长 key、外部绑定到目标同名节点不被内部改名影响。
- 对象/list 嵌套 ref/模板、多个占位、转义原文、普通代码/字面路径不动、FieldDef default 未声明/null/嵌套保真；非法 ref、类型、黑盒、父子完整路径独立绑定。
- 容器选区/body 子集/多个 loop、缺成员/归属歧义/同图嵌套/body fan-out、外部前驱与 body 跨界、条件分支/并行片段的边界截断说明。
- 源无关坏节点不阻断、源相关拓扑不可靠阻断、空目标、目标无关问题与待连线问题分类；片段元数据删除/伪造不能绕过校验，未知插件无损但不授予运行能力。
- 缺 pin 导出固定、不改源草稿；准备不升级已有 pin，子版本不可用、单向嵌套/成环/超深、并发事实变化与正式保存重验。
- 实际 ASGI 字节限额（含无/错 Content-Length）、结构/响应边界、非有限数/重复 key/过深 JSON；超限无部分应用。
- 原始 DTO 经 Axios/组件至规范草稿，布局相对位置、单节点焦点和多选隔离、剪贴板失败手动复制；草稿/绑定/片段/选择/权限变化、关闭、切换、unmount、重复应用与晚到 success/error。

隔离 PostgreSQL 证据核对 workflows/workflow_nodes/workflow_edges/workflow_version/workflow_reference/workflow_runs/workflow_node_runs 和涉及宿主资产的前后内容/计数，配合写端口/SQL 观察；覆盖成功、未完成、拒绝、异常和并发，以及有 new/dirty caller ORM 的只读入口。只在本次拥有的专用 schema/测试身份运行，不触碰保留数据或业务环境。

产品链的最后执行才产生测试 schema 内的正常审计，必须与先前 export/prepare 的无写入证据分段。假模型/HTTP/工具、真实已安装 SDK 和离线 exporter 验证复制后正式执行及 tracing；单元和产品测试均隔离真实网络/LLM。不能用 mocked Session 或 HTTP 200 数量代替实库无写入证明。

- [x] 实际书面 spec/设计/增补获批准，最高契约已定向同步；独立实施计划另获批准。
- [x] EXP-P6-03 已关闭，原始失败/命令/源码与当前结论持久归档。
- [x] TC-P6-03-01..06 完成，逐项独立契约和质量复核闭环；完整最终代码复核及必要限定复核完成。
- [x] 三条产品链及上述反例集有效通过；数据库只读/事务所有权与并发隔离有真实证据。
- [x] 同一最终快照完成静态、全量回归、实库、兼容、覆盖率与性能等七维验收；遗留/环境限制逐条记录。
- [x] 原 spec/契约状态/导航/唯一进度/验收报告一致，持久证据链接有效后才清理本轮临时记录。

## 9. 批准与交付状态

2026-10-08：用户批准提交 `ed8c65a1` 的本稿、配套设计和契约增补；最高契约已定向升为 v2.6.3。独立实施计划已生成、自查并按实际提交 `effdf1b7` 另获批准；EXP OPEN，尚未编码、运行探索或产品测试，不声明实现完成。

计划批准后由主代理依次派发实施者与独立复核者；实施者不能自行缩范围或派发最终复核。沿用既有执行器轮次规则，修复/复核/裁决原文在 evidence/p6-03 持久保留，再按 rdp-verification 完成七维验收与文档收口。当前不创建 PR、不 push/merge/deploy，不 reset 历史或业务数据。

2026-10-08 Task 0 当前交接：EXP 经守卫修复 a610992c 与两席独立限定复审已 CLOSED；历史失败/来源缺口、告警、空前端测试 coverage 分母及哨兵独立性 Minor 均保留。下一卡 Task 1，六张产品卡与七维验收尚未完成。上段“尚未运行探索”仅记录计划批准时历史状态。

2026-10-08 TC-P6-03-01 收口：共享模型/DTO/六码已实现，79专项/3700unit及lint/typecheck通过，新增168/168语句覆盖；两席独立复核批准。见[Task1收口](evidence/p6-03/controller/task-1-closure.md)。两项Minor保留，Task2–6与组合DoD继续待完成。

2026-10-09 TC-P6-03-02 收口：原作用域/选区闭包/导出已实现；两席初审发现实际画布布局层错配 I1，经 fa447a08 的真实 RED/GREEN 修复及两席限定复审关闭。最终 65 专项/3765 unit、lint/typecheck 通过，累计变更可执行行 277/292（94.86%）；旧证据保持原字节。见[Task2 收口](evidence/p6-03/controller/task-2-closure.md)。既有 React 告警及两个 source-adapter 分支补测建议保留；Task4 正式配置准入义务、Task3–6 和整体七维验收均未据此完成。

2026-10-09 TC-P6-03-03 收口：纯准备源码 6bdc36cf，经两席独立初审、两个 Important 的真实 RED/GREEN 修复及两席限定复审闭环；3844 unit、lint/typecheck、748 覆盖率回归同源通过，累计 430/448（95.98%）。见[Task3 收口](evidence/p6-03/controller/task-3-closure.md)。配置准入、HTTP/已提交事实、UI、正式产品链及整体七维验收继续待完成，进入 Task4。

2026-10-09 TC-P6-03-04 收口：宿主接口源码 `2f369cf7`；独立初审的 HTTP mock 字符串归一化 I1 经实际 RED/GREEN 修复，两席限定复审全项 ADDRESSED，无新增 Critical/Important；输入不变性断言一并补强。最终 106 专项、3950 unit（442 deselected、4 条既有 React 告警）、lint/typecheck 同源通过，产品变更行419/444（94.37%）；297 个审查文件与提交字节一致。见[Task4 收口](evidence/p6-03/controller/task-4-closure.md)。只读 SQLite seam/HTTP 边界已验证；真实 PostgreSQL、前端、完整产品链/性能与整体七维验收继续待完成，进入Task5。

2026-10-09 TC-P6-03-05 收口：前端源码 `863529ed`；两席初审发现解析异常丢失请求上下文的 I1，经真实 RED（16FAIL/67PASS）修复和两席限定复审关闭，无新增 Critical/Important。最终 137 专项、1108 前端全量、3950 后端 unit（442 deselected、4 条既有告警）、强制前端类型/构建和后端 lint/typecheck 同源通过，修复产品行6/6、累计321/323（99.38%）；1421个提交文件与复核字节一致。见[Task5收口](evidence/p6-03/controller/task-5-closure.md)。原 Minor 证据缺口和浏览器数值限制保留到最终复核；额外全原始证据空白检查 FAIL 与当前14源码检查 PASS 分开记录。真实PG、后端生成golden、完整产品链/性能和整体七维验收继续待完成，进入Task6。

2026-10-10 TC-P6-03-06 技术收口：产品链/观察器测试提交 `dd88d088`，最终作用域修复 `2334c51b`；原 Task6 产品 RED NOT_OBTAINED、推测产品修复 N/A，观察器与最终 I1 有各自真实 RED/GREEN，未制造失败。一次整段最终审查与唯一限定复核闭环，I1 ADDRESSED、SPEC PASS/QUALITY APPROVED，8项非阻塞Minor保留。final-source-2九门禁同源通过：3986后端unit、1124前端、16native；变更产品执行行BE1317/1367（96.34%）、FE358/359（99.72%），19文件各自≥80%。1515冻结候选及1525修复提交blob字节经主控独立核对；613输入冻结快照身份不变。详见[七维报告](evidence/p6-03/verification-report.md)和[交接](p6-03-acceptance.md)。文档候选8份/265本地链接及21冻结Python块核对通过；5462份本轮workspace文件已逐字节持久归档并仅清理本计划目录；P6-02既有Minor及P7/P8保持独立边界。
