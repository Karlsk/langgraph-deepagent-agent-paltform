# Spec 03：节点专用表单与上下文引用

> 2026-10-16 联合复验补修已完成：纠正S03-18/19报告映射、清理不可达旧编辑链并补充有效覆盖；当前验收见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。

> 状态：已实施、已验收、文档已收口（2026-10-15）。产品尚未上线，无历史版本兼容要求。依赖：[spec 01](spec-01-node-descriptors-consistency.md) 的节点描述、[spec 02](spec-02-output-contract.md) 的统一输出/参数契约；共享规则见 [总设计](00-overall-design.md)。
> 目标：常用节点配置通过业务表单完成；变量候选与当前字段的类型、执行位置、作用域一致。

## 1. 范围

改造已注册LLM、HTTP、Python、ReAct、子工作流、Loop表单，配合output节点和正式类型目录。保留高级JSON导入导出、未知合法字段、草稿保真、UUID身份与显示名。

不增加知识库/tool节点、不扩展AND/OR条件、不修改Loop执行限制、不升级聊天流式范围、不加入通用远程UI脚本或全局状态框架。现行Vue/Element Plus/Vue Flow与request封装继续使用，遵守agent-web/README.md和单向分层。

## 2. 实施前摩擦与基线（历史调查）

- HTTP与Python转给通用ports表单：`panel/HttpNodeForm.vue:10`、`PythonNodeForm.vue:10`。
- 非字符串字段默认textarea+JSON.parse：`panel/NodeValueFieldsV2.vue:75`。
- 子流版本列表仅有摘要，inputs_mapping手填：`panel/SubWorkflowNodeForm.vue:48`。
- picker没有consumer/type/scope参数，无搜索分组：`panel/VariablePickerV2.vue:5`。
- Loop body通过成员列表选择，数字/集合仍为JSON：`panel/LoopNodeForm.vue:26`。
- 显示名已由labels.ts提供，不再把UUID原始路径作为普通用户主标签。

## 3. 表单共同协议

S03-01：表单对外提交节点patch，但内部隐藏inputs/config分区名，按业务标题显示。数据绑定保持“固定值 / 引用变量 / 文本插值”；存储仍分别为字面量、ref对象、模板字符串。布尔、数值、枚举不用JSON textarea；复杂自由对象保留高级编辑。

S03-02：编辑器未提交语法草稿与正式文档分离，按节点key+字段path管理validity。修复后清本字段错误；关闭可选择保留或放弃草稿，不靠挂载无条件false解除全部锁。保存/复制等具体阻断原因可见。

S03-03：每个控件只写自己负责字段，未知合法字段保留。普通模式无法表示的高级值提供明确显示与高级入口，不自动改默认或stringify。表单切换、目录加载、语言输入法组合输入不能丢用户值。

S03-04：输出按描述来源显示：固定只读；Python用户声明可编辑；子流依赖派生只读；HTTP响应schema可声明；LLM模式字段由业务schema生成。不提供“随便改LLM.outputs就会生成”的入口。

S03-05：服务端返回正规化文档与契约后统一安装；预检预览不隐式覆盖草稿，不把自动pin预览当已保存版本。

## 4. 各类表单

| 类型 | 基础区 | 高级区 | 输出契约 |
|---|---|---|---|
| LLM | provider模型、SYSTEM、USER、上下文/消息、text/structured模式（仅task） | 参数覆盖、retry、明确环境配置路径 | 模式派生response或result，model/tokens只读 |
| HTTP | method下拉、URL、Header/Query行、JSON Body | timeout、retry、SSL、mock | 固定status_code/url；response黑盒或显式object声明 |
| Python | 代码编辑、main参数绑定、输出字段表 | 现有沙箱说明与限额反馈 | 用户声明并运行强校验，不猜动态返回 |
| ReAct | 模型、SYSTEM、USER、MCP工具选择、轮数 | 消息/高级工具配置、模型参数 | 保持当前result/messages，不扩展结构化Agent |
| 子流 | task目标、版本、由快照生成参数行 | timeout、升级pin动作 | 所钉子流outputs派生 |
| Loop | foreach/while模式、集合引用或条件、body成员入口 | 并行与限额、首次判断/exit策略 | collected只读；容器画布由04交付 |
| output | 结果名、值来源、说明、required | 复杂字面量/对象绑定 | 02正规化推导，冲突行内定位 |

### 4.1 LLM/消息

S03-06：messages为有序role/content行，可增删排序；启用显式messages时清楚说明其优先于SYSTEM/USER，已填写提示词保留但不暗中生效。不要“添加一条消息”后只显示JSON而继续让用户误以为默认提示词仍参与。

S03-07：chat可通过上下文控件显式绑定sys.history；memory关闭/窗口设置与节点消费分开说明。控制操作生成正式绑定，不让节点隐式读取全局历史；提示与实际发送消息必须一致。

S03-08：描述与绑定消费01，模型模式和参数消费02统一契约；目录失败可刷新，已保存引用未加载时保留并展示不可用原因。text→structured时预览对下游refs/outputs的影响，不能静默删response使用方；返回text同理。

### 4.2 HTTP

S03-09：method仅列已实际实现的方法；当前GET/POST/PUT/DELETE，不凭控件加入PATCH。headers和query为key/value行，value可绑定；body为真实对象/数组值，不生成需要用户手动转义的JSON模板串。

S03-10：response默认json黑盒，声明object后允许目录展开。表单只修改response契约，Node.outputs保留status_code:int、url:str、response三键；高级JSON冲突给字段错误。节点、flow整体映射和子流按02的统一严格类型规则检查；object额外字段失败，原响应不删除/裁剪。开放对象保持json或经Python显式提取，子字段单独映射只检查选中值。mock样本可生成待确认schema，不自动覆盖。验收同时覆盖object额外字段失败、json完整保真和子字段绑定成功。


S03-11：沿用当前私网和SSL默认取舍，不顺带收紧。认证值可选择已有secret引用，禁止把解析出的真实secret回填DSL或UI预览；高级明文输入的现有允许边界另行按现行契约处理，不主动读取或保存凭据样本。

### 4.3 Python

S03-12：按main参数提示生成输入绑定行；不能可靠推断时由用户明确声明。严格对应参数与inputs，服务端AST/安全准入最终校验。代码保存、参数绑定和输出声明都不用编辑完整节点JSON。

S03-13：输出字段表支持现有FieldDef范围和对象最多既有深度，不引入list元素/nullable/union。返回键字面推断只作为待接受建议；动态返回需显式契约。不得通过执行用户代码来做“静态推断”。

### 4.4 ReAct

S03-14：资源控件消费宿主MCP目录与现有resolver能表达的绑定。必须先核对server/tool身份及执行能力：如果当前resolver只支持server绑定，就交付server多选；不得把Go的单tool选择UI接到不能执行的配置上。单tool能力需独立接口与契约，不隐式扩展本spec。

S03-15：tools高级输入仍可表达当前合法形式；切换资源控件不删除未知合法工具值。调试提示真实副作用，测试使用fake工具。轮数是数值控件，max_iterations与MCP配置合并不交叉删除。

### 4.5 子流版本参数

新增认证只读 `GET /workflows/{workflow_id}/versions/{version}/contract`，沿用现有信封、限流和快照访问范围。响应data定义为workflow_id:str、version:int（>0）、schema_version:Literal["2"]、kind:Literal["task","chat"]、status:当前状态枚举、body_hash:str、inputs/outputs:list[FieldDef]、descriptor_revision:str；不返完整secrets/config/prompt正文。该接口已按§4.21实现并完成真实PG只读事务验收。

S03-16：服务端使用现有hash/身份检查加载精确快照，缺失/坏hash fail-fast，不回退当前定义。契约查询不赋予publish或执行权限，遵守当前快照访问范围。认证失败沿现有401；非法version≤0/非整数为422 VALIDATION_FAILED；当前访问规则下不可见或不存在为404 WORKFLOW_VERSION_NOT_FOUND；已存快照hash/身份/schema损坏为500 WORKFLOW_SNAPSHOT_INVALID；数据库暂不可用为503 WORKFLOW_STORE_UNAVAILABLE。错误采用现有信封，具体业务code放其已有扩展位置，响应DTO按本段字段定义，编码前同步权威契约；不能把损坏当404，也不能向用户回传损坏正文或底层异常。逐类handler测试，底层需区分缺失与损坏异常而不是全部捕获ValueError。

S03-17：显式pin的参数行来自相同version与hash。自动pin首次选择不依赖完整映射预检：先用既有versions列表page=1/pageSize=1取得最高版本（读取时已核对快照），再查询该精确version的contract，保持draft里的version=null并显示“暂定参数来自vN”。若最高版不是task或快照坏，直接失败，不跳过猜更旧版。输入绑定齐备后正式预检取得规范化preview.version，若不同重新查询contract并标出映射差异。PUT仍再次选择最新快照；若保存时版本/契约变化导致失败，保留绑定、刷新暂定契约供修正。保存成功则采用返回正文的实际pin并刷新contract。列表、contract和PUT之间的竞态明确可见，不能声称预览锁定版本；用户要求稳定参数时可显式选择vN。必须覆盖“首次选择有required参数、映射为空”的初始化路径。

S03-18：异步请求标识至少包含target/version/请求序号；切换目标或版本后旧结果不可回写。缓存按workflow_id/version/body_hash，缓存命中须通过当前格式和hash校验。

S03-19：required/optional/default/description清楚展示；optional未绑定时省略而非写null。切目标/版本保留同名且类型有效的绑定，受影响项列出并让用户修正，不静默删除已填写值。升级pin是明确动作，已钉App和运行闭包不自动升级。

## 5. 变量选择与接口

扩展现有 `POST /workflows/validate` 的preview/catalog能力，不新增拓扑算法。请求体统一为 `{definition: WorkflowDefinition, consumer?: VariableConsumer, accepted_types?: list[FieldType]}`；前端调用方同阶段更新，不保留旧请求形状适配。VariableConsumer含node_key:str、field_path:list[str]、phase:Literal["input","edge-condition","loop-condition-initial","loop-condition-late"]、binding_mode:Literal["ref","template"]（2026-10-15用户确认新增，必填，区分整值ref与文本插值）；field_path为完整DSL路径，边条件含edges索引；node_key指消费节点或条件source。二者及phase须与消费位置匹配，条件字段沿正式边/Loop作用域规则检查。accepted_types缺省时从节点描述或条件槽推导，不代表无类型约束。

成功data保留definition/catalog/warnings，并在提供consumer时返回candidates：`{revision: str, entries: list[VariableCandidate]}`。VariableCandidate含path:list[str]、label:str、source:Literal["input","node","sys","config","meta","state"]、type:FieldType、available:bool、reason:str|None、declaration_path:list[str]。2026-10-15用户确认补入state，保留既有状态变量选择能力。revision标识正规化文档及描述内容；路径和来源是身份，label仅展示。认证/限流/无保存副作用沿现有preview接口，非法consumer或无法完成预检采用现有422字段报告。F01同步DTO，F03实现；结构无效时前端按S03-21显示暂定候选，不伪装成服务端权威结果。

S03-20：正式候选利用现有确定执行/作用域规则：互斥兄弟、未来节点、Loop body外引用、回边旧轮值不能作为普通合法候选。条件读取source完成值、Loop late条件读取body值等phase应精确区分。

S03-21：草稿结构无效无法取得权威候选时，显示暂定候选和原因；不能把“没有服务端catalog”解释成允许全部ref。当前已绑定失效ref保留可见，不被候选更新清空。

S03-22：整值ref按类型过滤（保留int→float现行放宽）；文本模板按解析器支持范围展示；sys.history只能在合适list槽使用，secrets不出明文样本；config/meta遵循真实声明规则。json不提供假想子字段。

S03-23：显示名分组+搜索；同名节点用类型/短key消歧。选项value为完整path。模板在光标插入，中文输入法组合期间不破坏文本；转义与尾随$遵循现行语法，无法安全插入时给出明确反馈而非自动改语义。

S03-24：目录请求不构造runtime、不读执行样本、不发网络模型调用；过期响应不覆盖新文档。issue仍用稳定path定位，展示名不能成为引用身份。

## 6. 实现触点与任务

触点：panel六类表单、NodeConfigPanel、BoundValueField/StructuredValueEditor、PromptTextarea、VariablePicker、FieldDef/OutputFields编辑器；workflow labels/catalog/param types/model；useProviderModels；api/workflow与types；后端catalog/api/store安全快照入口与ValidationContext。先复用FieldDefEditor与现有资源API，避免重复CRUD或跨模块直接store访问。

- [x] F01：将描述/变量/快照DTO同步权威契约，核对单一当前编辑契约与资源能力。
- [x] F02：RED覆盖共同值控件、字段validity、unknown保真、目录竞态、同名标签。
- [x] F03：实现固定/ref/模板控件和上下文picker；服务端consumer目录。
- [x] F04：RED→GREEN改HTTP/Python表单，声明输出可编辑且与运行一致。
- [x] F05：RED→GREEN改LLM/messages/output表单，模式切换不丢引用。
- [x] F06：RED→GREEN快照contract接口与子流参数表，自动/显式pin/换版竞态。
- [x] F07：RED→GREEN ReAct资源和Loop模式表单，不超出现有执行能力。
- [x] F08：黄金任务/聊天路径、无JSON配置、保存重载/失效引用浏览器验收。
- [x] F09：自动门禁、PG快照契约验证、设计token检查与验收记录。

F01→F02→F03；F04/F05/F06/F07在接口与控件可用后可按文件独立并行，F08/F09依赖全部。循环容器交互由04，不阻塞本阶段成员表单验收。

## 7. 验收

- 一个普通LLM task从开始输入到summary结果全程无需节点JSON；structured result能被output/子流消费。
- HTTP method/headers/query/body/timeout用普通控件，字符串含引号换行、数值0与布尔false类型保真。
- Python代码、参数与输出在一个面板完成；错参数/错输出既能预检定位又能运行失败。
- 子流version=1/2的快照输入不同，切换显示正确字段；A请求后B选择先返回时不会被A覆盖。
- memory开关不会自动修改LLM消费；显式messages优先关系与实际发送一致。
- 变量不能误选未执行兄弟/body外字段；已有失效ref能查找/修改，不消失。
- 表单→高级JSON→表单→保存→重载保留合法未知字段；取消/保留无效草稿与阻断原因一致。
- ReAct资源列表最终生成的配置被现有resolver执行，fake工具调用断言一致。

后端：consumer目录、contract hash/404、pin与类型相关unit和真实PGintegration；前端type-check/test/build与组件/跨路径行为；浏览器必测模型选项、文本光标/输入法、消息排序、切换版本、无效草稿恢复、保存运行与console/network。所有门禁按总设计；无浏览器验证不得标完成。

## 8. 文档收口与实施状态

2026-10-15 F01–F09、S03-01–24及§7八类场景全部完成，已通过独立整段复核、一轮RED→GREEN修复与七维验收。最终后端4452、完整workflow集成402、前端1486通过；后端覆盖94.26%，前端新增核心98.73%。真实PG、实际SDK离线传输、原宿主resolver假工具及本机资源CSP下的新浏览器验收均有持久证据。组合事件为真实浏览器中显式合成CompositionEvent，未声称操作系统原生输入法。详见[最终验收报告](evidence/spec-03/final/verification-report.md)。

沿用单一schema_version="2"，无旧版表单或转换入口；精确version/hash、pin、审计、用户草稿与L2聊天历史保留。Spec04的统一编排/容器/history仍待实施。

## 9. 授权与交付记录（2026-10-15）

用户确认[十任务实施计划](../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-03.md)及CONTRACT-v2§4.21，source包含state、binding_mode必填。本地workflow-reimp当前分支实施，不使用worktree。Task1–9逐项完成并提交，Task10独立复核与最终验收完成；源码/测试截至fc331678，后续仅收口文档和测试资源。准确提交、裁决、原始失败/通过证据见[唯一实施账本](evidence/spec-03/progress.md)。不push/merge/deploy。
