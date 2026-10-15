# Workflow 配置改造 Spec 03 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> 状态：2026-10-15用户批准后已完成十任务实现、独立复核和七维验收；全部验收证据已提交，测试资源清理完成。沿用当前会话实施及最后一次独立整段复核。

**Goal:** 完成F01–F09/S03-01–24，使普通LLM、HTTP、Python、ReAct、子流、Loop及output配置通过保真表单完成，候选按真实消费位置/类型/阶段判断。

**Architecture:** 保留DSL、解析器、拓扑证明、版本快照及现有执行路径；新增纯编辑契约/候选投影，宿主提供只读快照契约。页面内字段草稿与正式文档分离，专用表单复用值控件、描述与资源API，保存统一安装服务端正规化结果。

**Tech Stack:** Python 3.13、Pydantic 2、FastAPI、SQLModel/PostgreSQL、Vue 3/TypeScript、Element Plus、Vue Flow、pytest/Vitest；不增加框架或解析器依赖。

**Spec:** [Spec03](../../changelog/workflow-config-redesign/spec-03-node-forms-references.md)、[总设计](../../changelog/workflow-config-redesign/00-overall-design.md)、[CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md) §4.19–20；本计划末尾为已批准§4.21增补，Task1同步权威正文。

## Global Constraints

- 用户选择本地`workflow-reimp`，基准`acd5a24405e19a5623f258004adf6bf953b8d6f2`，不创建worktree。产品未上线，仅当前schema_version="2"；无历史转换、双解释器或兼容验收。
- 已确认Spec01/02设计与实现作为前置；2026-10-15当前复验4381 unit/400 PG/1386 FE全绿，详见[基线](../../changelog/workflow-config-redesign/evidence/spec-03/preflight/baseline.json)，不是Spec03验收。
- 用户2026-10-15确认候选source加入`state`，保留既有能力，并确认consumer新增必填`binding_mode:ref/template`。随后用户另行回复“确认”，批准整份计划及§4.21。
- 不扩展节点集合、AND/OR、Loop嵌套/body fan-out、list元素schema/索引、nullable/union、chat结构化或token资格；Spec04的画布容器/history不在范围。
- Node.inputs/config/outputs、UUID、未知字段与无效原文保真。描述标注输出来源，HTTP只编辑response；Python声明可编辑；LLM/子流输出派生。参数消费Spec02省略/null/0规则，不重设0.7。
- 候选复用validation的引用位置/类型检查及TopologyAnalysis，禁止第二份执行/拓扑算法。纯模块不导入宿主；HTTP、DB事实及DTO在组合根/宿主。既有GraphBuilder/NodeDeps/RunResult/RunContext/异常族签名不变。
- 所有新路由认证/限流/现有信封；只读查询不写DB/mirror/registry，不构造runtime或调用模型/工具。快照hash/身份不变、坏hash fail-fast；查询不授予发布/执行权。
- 以当前runtime为界：HTTP仅GET/POST/PUT/DELETE，verify_ssl=False默认不变；Python的sandboxed默认与服务端安全规则不变；Loop现有限制不变。
- ReAct现有resolver已接受`inputs.tools`规范名称和`config.mcp_servers`。MCP工具名使用现有目录的`{server}__{tool}`，builtin裸名；不新增单tool协议/工具CRUD，未知合法绑定保留。
- 使用agent-web既有request、notify、设计token与页面级Vue状态，不引入Pinia/SSR。secrets通用候选排除明文与样本；HTTP可显式选择已声明SecretRef键，不读环境值。
- 每任务行为RED→GREEN、全量`uv run pytest -m unit`、`make lint`、`make typecheck`与相关前端门禁，conventional commit。覆盖workflow≥80%；零真实LLM、工具副作用与外部网络；最终真实PG/browser必需。

## Review Focus

1. 同一字符串槽的整值ref与模板允许类型不同，不能靠当前值猜用户意图；Task2/3覆盖binding_mode、数字/对象模板、list槽禁模板、int→float及不能由accepted_types放宽槽约束。
2. 未提交的`-`、半段JSON、中文组合输入和数组重排时草稿归属不能漂移；Task3/6覆盖多个节点/字段、消息排序、关闭保留/放弃及迟到响应。
3. 自动pin首次映射为空且子流有required字段，不能等完整预检才展示参数；Task7覆盖v1→v2竞态、坏最高版、不跳旧版、保存后实际pin。
4. 损坏快照不能被归为404，缓存不能绕过当前hash校验；Task7覆盖每类错误、只读零写与篡改缓存，响应不含prompt/config/secrets。
5. HTTP对象response额外键、未知高级值、ReAct工具名称以及消息优先级必须与真实runnable一致；Task4/6/8和Task10浏览器/fake SDK逐条比对，不以UI外观代替运行证明。

## 文件职责与接口边界

| 单元 | 路径 | 责任 |
|---|---|---|
| 纯编辑DTO | 新`app/workflow/editor_contracts.py` | VariableConsumer/Candidate/Candidates；仅依赖DSL/第三方/stdlib |
| 纯候选投影 | 新`app/workflow/variable_candidates.py`；必要修改validation/catalog | 位置与phase匹配、调用既有ref判定、类型交集及安全投影；不访问DB |
| HTTP与快照服务 | 新`app/schemas/workflow_editor.py`、`app/services/workflow/version_contract.py`；修改api/store/config | 新信封DTO、精确只读读取、缺失/损坏细分及限流 |
| 前端协议/API | 新`agent-web/src/workflow/variableCandidates.ts`；修改api/workflow | wrapper请求、候选/版本契约DTO、请求身份与展示标签 |
| 字段草稿和值控件 | 新`useWorkflowFieldDrafts.ts`、`fieldDrafts.ts`、`BoundValueField.vue`、`StructuredValueEditor.vue` | 页面作用域草稿、原类型值与模式、对象/数组编辑；不成为全局文档/history框架 |
| 候选/快照请求 | 新`useVariableCandidates.ts`、`useSubworkflowContract.ts` | doc/consumer/request序号；target/version/hash身份；迟到/失败保真 |
| 节点表单 | 现有panel/*.vue、WorkflowDesignerView、useWorkflowDesignerV2 | 组合业务控件、仅写拥有字段；preview和保存安装边界 |

公共新接口只由§4.21增补定义；其他helper属于模块私有实现，可在不更改边界时按实际复杂度拆小。复用FieldDefEditor、NodeValueFieldsV2、PromptTextarea、ConditionTreeEditor、useProviderModels及MCP API，不重写资源CRUD。

## Task 1: F01 契约同步与技术前置

**Files:** 修改CONTRACT-v2§4.6/4.16并新增§4.21、Spec03；新增editor_contracts.py、workflow_editor.py、`tests/unit/workflow/test_spec03_experiments.py`和`test_editor_contracts.py`；前置记录放evidence/spec-03/preflight。
**Interfaces:** 产出下文三个纯DTO及HTTP请求/响应DTO，后续任务按同一名称与字段消费；不提前替换路由。

- [x] RED `test_consumer_contract_is_closed_and_mode_is_explicit`：非法phase/空路径/未知FieldType/多余字段失败，state在source枚举，ref/template明确；版本DTO不携带正文。
- [x] 离线探索既有`_RefSite/_RefScope/_check_ref_site`对source后边条件、Loop initial/late、回边旧轮值、子流输入类型的实际行为；只观察纯检查，不执行用户代码。标明既有保守限制，不据此扩展运行语义。
- [x] Run `uv run pytest tests/unit/workflow/test_spec03_experiments.py tests/unit/workflow/test_editor_contracts.py -v`，确认新行为RED；最小DTO实现后GREEN。精确身份/hash、参数默认与消息优先规则复用当前测试。
- [x] 同步已批准§4.21，记录前置CLOSED及F01接口/类型映射，执行全量unit/lint/typecheck；commit `feat(workflow): define spec 03 editor contracts`。

## Task 2: F03 服务端consumer目录与上下文picker

**Files:** 新variable_candidates.py、`useVariableCandidates.ts`、`variableCandidates.ts`、`tests/unit/workflow/test_variable_candidates.py`、`test_editor_preview_api.py`；修改validation/catalog/api、api/workflow、VariablePickerV2、labels、useWorkflowDesignerV2、全部preview调用及相关测试。
**Interfaces:** 产出`build_variable_candidates(defn, consumer, *, ctx, accepted_types=None)`及wrapper预检API；前端`validateWorkflow(request: WorkflowPreviewRequestDTO): Promise<WorkflowValidationPreview>`。`useVariableCandidates`消费definition/node/field_path/phase/binding_mode/accepted_types并返回loading/error/revision/entries/authoritative/refresh；内部请求序号不入DSL。

- [x] RED矩阵：future/互斥兄弟/body外/cycle旧轮不可用，边条件可读source完成值，Loop phase必须与真实字段/配置匹配；非法consumer定位`consumer/…`，不存在的可编辑输入叶可申请候选，但静态代码/config、不存在节点及ref对象内部的path段不能伪装为消费位置。
- [x] RED类型/模式：int→float允许、bool→int拒绝；str槽整值ref过滤，模板可字符串化其它类型，list槽不能冒充模板；accepted_types只收窄；json不展开，state保留，secrets无条目；同名节点显示类型/短key，路径仍是身份。
- [x] Run上述两个新unit文件及`npm --prefix agent-web run test -- tests/components/variable-picker-v2.spec.ts tests/workflow/variable-candidates.spec.ts`，确认FAIL。
- [x] GREEN：一次预检使用同一只读事实快照准备definition/ctx；候选调用既有纯ref判定，增加必要的消费位置适配而不复制拓扑。更新所有POST调用为`{definition,…}`，不保留旧wire适配。
- [x] GREEN：picker按source分组搜索；不可用条目有原因，当前失效绑定保留。doc/descriptor/consumer变化立即失效；迟到响应不覆盖新文档。无法预检时标暂定：仅提供可由本地声明确认的input/config/state/合适sys读取，node输出等未获证明条目不可冒充可用；高级已有ref保留待服务端校验。
- [x] 全量unit/lint/typecheck、前端type-check/test/build/token通过；commit `feat(workflow): provide consumer-aware variable candidates`。

## Task 3: F02 共同值控件与字段草稿

**Files:** 新fieldDrafts.ts、useWorkflowFieldDrafts.ts、BoundValueField.vue、StructuredValueEditor.vue；修改NodeValueFieldsV2、PromptTextarea、NodePortsFormV2、NodeConfigPanel、WorkflowDesignerView、ConditionTreeEditor；新增字段/控件/视图专项。
**Interfaces:** `DraftOwner={nodeKey:string,fieldPath:string[]}`；页面草稿controller以owner唯一归属，提供read/write/clear/discard节点或字段、blockingReasons。BoundValueField消费unknown原值、FieldDef/accepted_types、consumer、readonly，提交unknown新值和本字段草稿状态；不改变DSL。

- [x] RED `test_two_fields_and_nodes_keep_independent_invalid_drafts`：修复A不清B，卸载不无条件false，关闭保留后重开原文一致；放弃只清指定owner，保存/复制显示实际阻断path。
- [x] RED固定bool/数值/enum无JSONtextarea，0/false/空数组/未设置可区分；清覆盖删除键不写null。复杂合法值进入高级显示，切模式不自动default/stringify；对象/数组行提交真实值。
- [x] RED中文composition中目录刷新/外部patch不覆盖输入；模板按selectionStart/End插入，保留光标、引号/换行，尾随$和`$${`不能悄改语义；行重排迁移草稿归属或明确阻止无效行移动。
- [x] Run `npm --prefix agent-web run test -- tests/workflow/field-drafts.spec.ts tests/components/bound-value-field.spec.ts tests/components/prompt-textarea.spec.ts tests/views/workflow-field-drafts.spec.ts`确认FAIL，再最小实现GREEN；数据更新只合并所拥有字段。
- [x] 保留现有JSON/节点/元信息草稿入口及debug/snippet范围规则，不引入Spec04撤销栈；全量门禁，commit `feat(web): edit typed bindings with field-owned drafts`。

## Task 4: F04 HTTP普通表单与response声明

**Files:** 修改HttpNodeForm、NodeConfigPanel；新`HttpResponseFields.vue`（必要时拆组件）及HTTP组件/跨链路测试，补HTTP runnable契约测试。
**Interfaces:** 消费Task2/3；只写inputs请求字段、config传输字段及Node.outputs的response声明，status_code:int/url:str固定。

- [x] RED GET/POST/PUT/DELETE，Header/Query行的固定/ref/template，body对象/数组行保留引号换行/0/false；params与query不静默混合，原高级值保留并解释当前优先级。
- [x] RED切response json/object及显式FieldDef冲突；mock建议需用户确认才写入；secret只保存`{ref:['secrets',key]}`，不读或展示解析值。非字符串Header高级值不偷偷stringify。
- [x] Run `npm --prefix agent-web run test -- tests/components/http-node-form.spec.ts tests/views/workflow-http-form.spec.ts`及相关HTTP单元，确认FAIL。
- [x] GREEN：普通控件完成请求/timeout/retry/SSL/mock；仅编辑response，固定键不删除。按现行运行规则覆盖object额外键failed、json完整保真、子字段单独绑定成功，不裁剪响应或新增PATCH。
- [x] 全量门禁，commit `feat(web): configure http requests and response fields`。

## Task 5: F04 Python代码、参数与输出

**Files:** 修改PythonNodeForm、NodeConfigPanel、FieldDefEditor；新`pythonParameterHints.ts`和Python组件/视图测试；补既有AST/运行契约回归。
**Interfaces:** 输入提示`pythonParameterHints(code: string): string[] | null`仅保守识别简单顶层`def main(a,b):`的标识符参数，返回建议而非执行权威；复杂签名/无法确认时手动添加普通参数行。输出复用FieldDefEditor，不执行代码推断。

- [x] RED main参数提示需确认，未知合法输入保留；有注释/字符串/复杂签名/重定义时不猜。参数错位由现有AST预检定位；代码、参数和输出不需完整Node JSON。
- [x] RED对象输出最多当前深度，list无元素schema；动态返回必须显式声明，输出键建议不自动覆盖声明。沙箱说明及sandboxed原取舍不变。
- [x] Run `npm --prefix agent-web run test -- tests/workflow/python-parameter-hints.spec.ts tests/components/python-node-form.spec.ts tests/views/workflow-python-form.spec.ts`确认FAIL，GREEN；实际fake执行错输出仍failed。
- [x] 全量门禁，commit `feat(web): edit python arguments and declared results`。

## Task 6: F05 LLM消息、上下文及output

**Files:** 新`MessageRowsEditor.vue`；修改LlmNodeForm、PromptTextarea、OutputNodeForm、NodeConfigPanel与相关专项；真实SDK离线消息断言。
**Interfaces:** messages仍是有序role/content数组或合法整体ref，role仅system/user/ai/assistant；SYSTEM/USER保留，messages显式优先；正式output与结构化schema消费Spec02接口，不新增运行组合器。

- [x] RED消息增删排序、content绑定/光标、非法草稿行的owner跟随；显式messages时提示SYSTEM/USER不发送，实际SDK捕获顺序一致；关闭显式messages由用户明确清除，不丢已填提示词。
- [x] RED chat的sys.history整体ref与sys.history_text插值；memory开关/窗口不自动改节点绑定。整体messages=sys.history只发送该列表，不暗加query/SYSTEM/USER；包含当前问题可显式用history_text+input.query文本或消息行，提示与调用一致。
- [x] RED模型目录失败刷新/已存ref保留，采样省略与0不变；text↔structured展示受影响下游refs/outputs，保留失效引用与未启用schema；结果名/来源/required普通控件配置。
- [x] Run `npm --prefix agent-web run test -- tests/components/message-rows-editor.spec.ts tests/components/llm-structured-form.spec.ts tests/views/workflow-model-messages.spec.ts tests/views/workflow-formal-output.spec.ts`及SDK消息单元，确认FAIL→GREEN。
- [x] 全量门禁，commit `feat(web): configure explicit llm messages and context`。

## Task 7: F06 精确快照contract与子流参数表

**Files:** 新version_contract.py、useSubworkflowContract.ts、`tests/unit/workflow/test_version_contract_api.py`、`tests/integration/workflow/test_version_contract.py`；修改store/api/config、SubWorkflowNodeForm、api/workflow、NodeConfigPanel及相关测试。
**Interfaces:** GET契约与WorkflowVersionContract按§4.21；前端`getWorkflowVersionContract(id: string, version: number): Promise<WorkflowVersionContractDTO>`。缓存按id/version/body_hash，读取后检查请求身份/schema/hash格式及descriptor_revision，不以缓存绕过服务端hash校验。

- [x] RED 401、非法版本422、不可见/缺失404、坏hash/身份/schema500、SQL暂不可用503，各business_code在既有data.metadata.code，日志/响应无正文/凭据。新路由沿现有临时入口的bearer准入做缺凭据401，不依赖HTTPBearer缺省403；私有缺失/损坏异常细分，公共引擎异常族不增改。
- [x] RED查询不创建runtime或写DB/mirror/registry；直接读精确快照，不回退current；status/inputs/outputs来自同一正文；已删除current但仍可访问快照时沿当前访问范围，不增权限策略。
- [x] RED required子流首次自动选择且mapping={}：先versions page=1/pageSize=1，再contract(vN)，draft.version仍null。最高坏/非task失败不跳旧版，A后B先返不被A覆盖。
- [x] RED显式v1/v2字段不同，保留同名可用绑定，变型/多余/缺失行列出供用户修正，optional未绑定省略；preview与保存时新版本出现的竞态可见，PUT失败保留绑定，成功安装实际pin并刷新contract；显式升级独立动作。
- [x] Run新backend/API/FE专项确认FAIL；GREEN使用只读repeatable-read事实与现有安全loader，必要私有ValueError子类只区分缺失/损坏。普通参数行消费Task3，不提前用完整映射预检初始化。预检只是展示，原始draft/pin不隐式覆盖。
- [x] 运行真实PG专项（独立身份/label/端口）及全量门禁；commit `feat(workflow): expose pinned contracts and bind child inputs`。

## Task 8: F07 ReAct资源与普通控件

**Files:** 修改ReactNodeForm/LlmNodeForm，必要新useWorkflowTools.ts；复用api/mcp的listMcpServers/listToolCatalog；新增工具配置组件/调用链测试。
**Interfaces:** `inputs.tools`存现有目录规范名称，`config.mcp_servers`存server名，max_iterations数值；不改ToolResolver/NodeDeps或MCP资源协议。

- [x] RED server/工具目录失败、禁用/失踪选项保留原值；选择仅更改所属tools/mcp_servers，未知合法高级值不删，max_iterations与采样/工具互不覆盖。
- [x] RED同名裸工具在不同server以规范名消歧；builtin与MCP按现有resolver解析，传入fake resolver的两个参数及最终fake工具执行一致；资源行不把env/header/url凭据带入DSL或预览。
- [x] Run `npm --prefix agent-web run test -- tests/components/react-node-form.spec.ts tests/views/workflow-react-tools.spec.ts`及既有ReAct/resolver专项，确认FAIL→GREEN。工具目录发现不执行call-tool，浏览器用离线目录/工具。
- [x] 全量门禁，commit `feat(web): select executable react tool resources`。

## Task 9: F07 Loop模式与条件消费位置

**Files:** 修改LoopNodeForm、ConditionTreeEditor、NodeConfigPanel；新增Loop模式/条件picker测试。
**Interfaces:** 消费Task2/3；items/while二选一、body UUID成员、parallel/exit_when/check_before_first/max_iterations/max_concurrency/raise_on_max沿LoopConfig，不新增条件算子。

- [x] RED foreach集合引用/固定列表、while条件、成员选择、数值/布尔普通控件；更换模式明确提示受影响值，不能静默删除高级值或偷偷改变并行策略。
- [x] RED initial/late及edge-condition路径/phase生成与服务端匹配；check_before_first的额外限制、body外不可见、并行禁止while/exit/首次检查、while显式上限保持。collected只读；无Spec04容器画布改造。
- [x] Run `npm --prefix agent-web run test -- tests/components/loop-node-form.spec.ts tests/views/workflow-loop-consumers.spec.ts`确认FAIL→GREEN，复跑后端Loop/phase单元及全量门禁；commit `feat(web): configure loop modes with scoped bindings`。

## Task 10: F08/F09 唯一整段复核、fresh验收与文档收口

**Files:** 本spec/README/总设计/CONTRACT状态、evidence/spec-03；仅修复本阶段实际发现的契约缺陷，不纳入Spec04或两个既有基线Minor。

- [x] 一次fresh-context独立整段代码复核覆盖基准至最终实现和跨任务接口（执行技能按可用最强模型选择）；不得为每卡重复整段复核。集中修复Important/Critical需真实RED→GREEN与受影响复核，declined-to-judge逐条裁决，不以复核代替验收。
- [x] 同一冻结源码全量unit+coverage+durations、compileall、make lint/typecheck；FE type-check/test/build/token及核心新增模块覆盖≥80%；逐字签名/DTO、依赖方向、隔离app.main导入。基线SQLite警告如实分类，不伪称coverage收集。
- [x] fresh专用PG：快照v1/v2、404/500/503、hash/身份、只读有效事务/DML-DDL零写、preview/provider facts、pin选择/保存竞态、mirror/hash/rollback；不借部署库，不把SQLite或历史PG结果当fresh。
- [x] fresh浏览器覆盖§7八条全部，并实际操作模型选项、typed HTTP、Python参数、消息排序/优先、文本光标/中文composition、变量搜索/同名/不可用原因、自动/显式子流换版竞态、无效草稿关闭保留/放弃、保存重载、运行及console/network。实际SDK+MockTransport/fake HTTP/MCP；chat后台memory_add隔离，L2历史保留，禁止真实HTTP及本机代理绕过，不重演前轮事件。
- [x] 命令/失败/退出码/源码及锁文件摘要/任务映射/裁决/复核/浏览器截图先保存项目evidence并核对可读；再按rdp-verification七维、F01–09/S03-01–24/八场景验收。全部必需PASS或有依据N/A才标完成。
- [x] 同步原spec任务框/实施状态、README/总设计/权威契约；Spec04仍待实施，链接/字节核验，commit `docs(workflow): close spec 03 with verified acceptance`。
- [x] 证据已持久提交后清理本任务PG/server/tab/临时scratch，记录完整Rulings/Minor，再finishing-a-development-branch沿用当前本地分支交付；不push/merge/deploy。

## 覆盖映射与恢复

| 原条目 | 任务 | 核心验收 |
|---|---|---|
| F01；S03-16/18/24接口 | 1、2、7 | 纯DTO、wire、只读快照、执行边界 |
| F02/F03；S03-01/02/03/20/21/22/23/24 | 2、3 | 模式/类型/作用域、草稿、IME、竞态 |
| S03-04/05 | 3、4、5、6、7、9 | 输出来源、正规化安装与预览保真 |
| F04；S03-09/10/11 | 4 | HTTP原类型、response、secret与mock |
| F04；S03-12/13 | 5 | Python参数、声明、AST/运行强校验 |
| F05；S03-06/07/08、output共同协议 | 6 | messages/上下文/模式与正式output闭环 |
| F06；S03-16/17/18/19 | 7 | 精确版本/初始化/缓存/竞态/保存 |
| F07；S03-14/15 | 8 | 规范资源绑定与实际resolver/fake调用 |
| F07；Loop表单/S03-20 | 9 | 模式/成员/限制与阶段一致 |
| F08/F09；§7八场景 | 10 | 复核、全部门禁、PG/browser、报告/交付 |

唯一进度源：[Spec03账本](../../changelog/workflow-config-redesign/evidence/spec-03/progress.md)。批准后按Task1–10连续实施，不在卡间重复询问；同一当前会话执行选择保留。

## 已批准契约增补：CONTRACT-v2 §4.21

以下精确接口与语义已获用户2026-10-15批准；Task1同步正文，Task2同期替换旧preview请求说明，不新增第二份实施spec。

**纯DTO（app/workflow/editor_contracts.py，均extra="forbid"）**：

```python
class VariableConsumer(BaseModel):
    node_key: str
    field_path: list[str]  # DSL相对完整位置；非空字符串段，不含外层definition
    phase: Literal["input", "edge-condition", "loop-condition-initial", "loop-condition-late"]
    binding_mode: Literal["ref", "template"]  # 用户2026-10-15已确认该字段

class VariableCandidate(BaseModel):
    path: list[str]
    label: str
    source: Literal["input", "node", "sys", "config", "meta", "state"]
    type: FieldType
    available: bool
    reason: str | None
    declaration_path: list[str]

class VariableCandidates(BaseModel):
    revision: str
    entries: list[VariableCandidate]

def build_variable_candidates(
    defn: WorkflowDefinition,
    consumer: VariableConsumer,
    *,
    ctx: ValidationContext,
    accepted_types: list[FieldType] | None = None,
) -> tuple[VariableCandidates | None, ValidationReport]: ...
```

函数位于variable_candidates.py，DTO不反向导入ValidationContext。输入为宿主在同一只读事实快照准备的隔离definition与ctx，不重读DB或修改事实。非法consumer返回None及定位报告；合法则entries含不可用条目的原因，沿既有REF族判定。`available`只证明声明/类型/作用域，不保证动态值存在或内容符合服务端业务。

consumer.node_key必须对应field_path消费节点或edge.source，phase与真正输入/边/Loop位置匹配；允许指向已存在容器中尚未填写的可编辑值叶，不能指向code、endpoint静态配置等不执行统一值语法的位置。初始/late遵现有Loop检查，不能以伪造phase绕开首次求值约束。

整值ref的accepted_types以描述input_slots、子流所选输入FieldDef、output声明或条件槽为基础，客户端列表只能收窄，int→float沿现行规则。template仅在真正接受字符串且支持模板的值位置生效，候选可使用现行解析器可字符串化的类型；json仍黑盒。开放参数的正式契约允许全部FieldType时按该显式范围处理，不把缺描述当成可绕过预检。

revision由正规化文档、描述集合内容、consumer及有效类型范围的稳定内容摘要生成。无secrets项/值样本；config只顶层、meta仅现行finished_at；state由已声明state派生。declaration_path指正规化DSL中声明位置，生成sys无可编辑声明用[]，meta指所属nodes/index；展示label不参与身份。

**HTTP DTO（app/schemas/workflow_editor.py）**：`WorkflowPreviewRequest`为`definition: WorkflowDefinition`、`consumer: VariableConsumer | None = None`、`accepted_types: list[FieldType] | None = None`；extra禁止。`WorkflowValidationPreview`为definition、VariableCatalog、现有warnings列表及`candidates: VariableCandidates | None = None`。无consumer响应仅定向省略candidates，不对整份文档使用exclude_none而丢失显式null或字段缺省事实；复用既有wire序列化约定，缺省/null/0/false须往返保真。只有accepted_types而无consumer为422字段报告；空accepted_types产生无可用类型，不扩大范围。

`POST /workflows/validate`仅接受wrapper，不保留旧body；全部调用同期更新。完整definition解析/准入沿现有安全路径，definition错误继续返回DSL相对定位；consumer/accepted_types错误定位对应请求字段，新issue为`VARIABLE_CONSUMER_INVALID`，其他既有code不改。认证/限流/只读/503及metadata.issues沿现有端点；结构或语义无法完成预检时422，不附伪权威候选。前端只把当前revision匹配的成功结果标为权威。

**版本契约**：`WorkflowVersionContract`字段workflow_id:str、version:int>0、schema_version:Literal["2"]、kind:Literal["task","chat"]、status:Literal["draft","published"]、body_hash:str、inputs/outputs:list[FieldDef]、descriptor_revision:str；仅此投影，不返回完整正文。status及I/O取该精确快照，descriptor_revision取当前描述集合。公共辅助函数：

```python
# app/services/workflow/version_contract.py
def read_version_contract(
    session: Session,
    workflow_id: str,
    version: int,
) -> WorkflowVersionContract: ...
```

`GET /workflows/{workflow_id}/versions/{version}/contract`沿当前认证快照访问范围，只读repeatable-read/no-autoflush，按精确行校验hash/身份/schema；不回退current、不写入、不执行、不查询模型或凭据。version路径须正十进制整数，`0/-1/1.0/abc`为422。401沿现有认证；404 WORKFLOW_VERSION_NOT_FOUND；500 WORKFLOW_SNAPSHOT_INVALID；503 WORKFLOW_STORE_UNAVAILABLE；422 VALIDATION_FAILED。外层code始终数值HTTP状态，业务码存`data.metadata.code`，不把字符串放入外层code。新限流键workflows_version_contract缺省20/minute；日志脱敏。缺失/损坏用私有ValueError子类区分，不新增公共引擎异常族或改现有loader签名。

自动pin先列表最高一项再精确contract，保留draft.version=null；不跳坏最高版、不跳非task。preview/PUT仍各自重新选择最新快照，参数表显示差异；缓存不能绕过服务端校验，A→B切换后A结果不可回写。成功保存才统一安装实际pin与正规化正文，预览不改原稿；App/运行闭包不自动升级。
