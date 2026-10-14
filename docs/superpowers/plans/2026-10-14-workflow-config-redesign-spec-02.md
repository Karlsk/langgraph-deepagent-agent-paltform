# Workflow 配置改造 Spec 02 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 在单一当前DSL中交付task正式output绑定、发布证明、统一输出检查与LLM结构化生成，完成O01–O12。

**Architecture:** output沿用BaseNode/runnable，编译包装负责写流结果；纯正规化和拓扑事实共用于保存、发布、编译、目录、debug和snippet。LLM结构化能力封装在模型调用边界，复用现有service facade、callbacks和tenacity，不改调度、run身份或数据库真源。

**Tech Stack:** Python 3.13/Pydantic 2、LangGraph/LangChain、SQLModel/PostgreSQL、Vue 3/TypeScript/Vue Flow、pytest/Vitest。

**Spec:** [Spec 02](../../changelog/workflow-config-redesign/spec-02-output-contract.md)、[总设计](../../changelog/workflow-config-redesign/00-overall-design.md)、[权威契约§4.20（已批准并实现）](../../changelog/workflow-reimp/CONTRACT-v2.md)。

## Global Constraints

- 用户明确产品尚未上线，无历史兼容要求；schema_version="2"，没有schema3、双解释器、旧版UI、转换器或历史迁移器。
- 本地workflow-reimp，基准3ccf1f4a；不创建worktree；执行方式沿用当前会话实施，最后一次独立代码复核。用户已确认本计划，Task1–9实施验收完成，见账本。
- 范围是O01–O12/S02-01..16；不实施Spec03上下文候选API/完整专用表单或Spec04编排/history。
- output仅task外层，只到END，不进入Loop body/普通回边；绑定值必须解析，optional是流级路径可缺，不是吞解析错误。
- task移除终端同名投影；chat保留当前显式answer/标记文本Answer与stream资格，按kind区分，不是旧版本支持。
- 继续使用FieldDef，fields深度≤3、json黑盒、无list元素schema/索引、无nullable/union；仅int→float类型放宽。
- 快照/hash不可变、精确pin、闭包冻结、权限/SSRF/Python安全、SSE与审计有效；不操作现有部署DB或清理数据。
- 原GraphBuilder/NodeDeps/ChatModelFactory/RunResult和异常族签名保持；模型公共helper的cfg注解扩为LLMConfig|ReactConfig（见§4.20）；ValidationContext.node_admission及checker的mode参数按§4.20删除，不留旧语义适配。
- 仅显式采样值进入override，0保真，显式null拒绝；provider资源默认→SDK默认，SDK retry=0；React不重放工具。
- 测试零真实网络/LLM。后端每实现任务专项+全量unit、make lint/typecheck；前端变更另跑type-check/test/build。workflow≥80%，新增核心分支有直接行为测试。
- 每任务保存RED/GREEN/源码与复核记录，conventional commit；验收/证据/文档收口完成后再做分支交付，未经授权不push/merge/deploy。

## Review Focus

1. 条件分支在并行共享join之后：两个output互斥仍应允许；不能把同一join后的选择错误算成两次独立决策（Task4）。
2. 条件静态false、重复边、不同长度分支或普通回边：不得靠字段并集/祖先集合证明required或误判共同写入（Task4）。
3. 用户直接build/debug/snippet或子流冷编译：当前规则一致，局部入口仍不能被无关坏节点扩大阻断（Task5）。
4. 结构化JSON含重复键、围栏、尾随内容、bool冒充int、optional/default：严格拒绝格式/类型错误，不补值；已经消耗的usage/trace仍保留（Task7）。
5. OpenAI-compatible网关使用熟悉model_id、SDK profile缺失或原生请求被拒：不得猜支持、偷偷降级再发请求或泄露raw错误；能力未知只走明确JSON路径（Task7）。

## 实际触点与共享接口

| 文件 | 责任 |
|---|---|
| 新app/workflow/node_output_contracts.py | LLM模式契约与节点有效输出单源，不导入registry/宿主 |
| 新app/workflow/output_bindings.py | task绑定推导/流schema正规化/定位问题与共同写分析；只读DSL和拓扑 |
| 新app/workflow/nodes/output_node.py | 正式解析所有inputs并返回字典，沿用BaseNode模板 |
| app/workflow/outputs_contract.py、nodes/base.py | 同一list/object/scalar检查，输出不填default、不裁剪 |
| app/workflow/validation.py、node_types.py、catalog.py | 统一准入/有效契约、required证明与局部适配 |
| app/workflow/graph_builder.py、state.py | task仅包装output节点，冲突合并失败；chat保留自身Answer路径 |
| 新app/workflow/llm_structured.py | schema构造、原生/JSON调用准备、严格解析，复用单次模型调用 |
| node_configs.py、nodes/llm_node.py、react_node.py | 模式/省略参数/生成与raw usage统一，无节点跨run状态 |
| app/services/llm/llm_store.py、provider_service.py | 当前模型资源参数及能力声明经现有facade注入 |
| store.py、api.py、registry.py、debug/snippet相关入口 | 共用正规化，准确持久化/冷编译，签名不变 |
| agent-web/src/workflow/taskOutputs.ts（新）、v2IoNodes/v2Outputs/v2Graph/v2Deletion | 正式节点的绑定/投影，删除task伪输出执行配置，不做转换 |
| canvas/WorkflowNode/NodePickerDialog/WorkflowCanvas、panel/OutputNodeForm.vue（新） | 添加/配置/选择/连线真实output |
| panel/LlmNodeForm/NodeConfigPanel、FieldDefEditor/IoSchemaDialog、api/types | 模式字段表、采样覆盖清除、正规化响应与错误路径 |

新增纯接口在§4.20定义，名称在全计划统一：

- `llm_output_contract(config: LLMConfig) -> list[FieldDef]`；`effective_node_outputs(node: Node, *, defaults: list[FieldDef]) -> list[FieldDef]`。
- `normalize_output_definition(defn: WorkflowDefinition) -> tuple[WorkflowDefinition, list[OutputStaticIssue]]`，返回隔离副本；调用前先按当前事务事实解析子流pin。
- `check_output_writers(defn: WorkflowDefinition, facts: TopologyAnalysis) -> list[OutputStaticIssue]`，不枚举所有执行路径；无法证明互斥时拒绝。
- `validate_field_values(fields: list[FieldDef], values: dict[str, Any], *, prefix: str = "") -> list[FieldError]`，无default填充、无输入修改。
- `prepare_structured_invocation(model: Any, fields: list[FieldDef]) -> tuple[Any, bool]`（runnable, native）；`decode_structured_result(response: Any, fields: list[FieldDef], *, native: bool) -> StructuredResult`；StructuredResult含result:dict[str,Any]与raw:Any。
- 前端`setOutputBinding(node: NodeV2DTO, field: FieldDefDTO, value: unknown): NodeV2DTO`、`removeOutputBinding(node: NodeV2DTO, key: string): NodeV2DTO`，只返回新节点，不写ui_layout执行值。

## Task 1: O01/O08 契约同步、基线与SDK门控

**Files:** Modify CONTRACT-v2.md§4.5/4.7/4.8/4.10/4.19/4.20、V-23，api-exploration-1x.md；Create tests/unit/workflow/test_spec02_experiments.py、evidence/spec-02/progress.md与preflight。
**Interfaces:** 消费Spec02及§4.20；产出批准后的唯一规则和离线SDK/StateGraph证据，不编写业务功能。

- [x] 用户审阅本计划与§4.20后，将待审增补转现行；定向替换task投影、容器宽松检查、固定0.7及历史mode条款；当前chat功能保持。全文读取契约/AGENTS与相关EXP记录。
- [x] 核对并引用Spec01当前复验4198/1418、coverage94.47%，记录源码/锁文件/依赖版本一致；改变环境或发现来源变化时重新跑基线。
- [x] 新离线EXP测试原生raw/parsed/error、callbacks/usage、Anthropic方法/default、JSON策略；assert每次生成只一请求；用真实StateGraph验证输出reducer冲突、并行不同字段与序列化。
- [x] Run `uv run pytest tests/unit/workflow/test_spec02_experiments.py -v`；全部PASS后关闭本阶段SDK/reducer门控，保存原始失败及纠正记录；无网络或真实provider能力宣称。
- [x] Run `git diff --check`及文档链接/编号检查；commit `docs(workflow): freeze spec 02 implementation contract`。

## Task 2: O02/O03/O08 数据契约、模式与绑定正规化

**Files:** Create node_output_contracts.py、output_bindings.py；Modify node_configs.py、node_types.py、validation.py、catalog.py；Create tests/unit/workflow/test_output_bindings.py、test_node_output_modes.py。
**Interfaces:** 产出llm_output_contract/effective_node_outputs/normalize_output_definition及OutputStaticIssue；消费当前FieldDef、get_node_descriptor、正式ref路径解析。

- [x] RED：`test_ref_rename_and_object_child_keep_original_type`、`test_literal_false_zero_empty_list_types`、`test_unknown_ref_type_needs_explicit_declaration`、`test_normalization_is_idempotent_and_detached`；assert summary绑定response，False=bool、0=int、[] =list，未知不回落str。
- [x] RED：text/structured精确输出、business_schema至少1字段、冲突Node.outputs拒绝；缺省采样不出defaults/override，显式null/bool/nonfinite拒绝，数值0保留；React无structured字段。
- [x] Run `uv run pytest tests/unit/workflow/test_output_bindings.py tests/unit/workflow/test_node_output_modes.py -v`，确认真实行为FAIL。
- [x] GREEN：纯契约/正规化实现；先准备子流契约，再推导绑定和合并流类型；保留已有流required/default/description，新字段required=true；已有声明无提供者报错，不自动删除。LLM/ReAct共用私有模型调用配置基类，LLM独有mode/schema；内部缺省None不作为持久化null。build_chat_client/resolve_api_key/resolve_base_url的cfg类型扩为LLMConfig|ReactConfig，其他参数/返回不变，避免拆配置后React不再是LLMConfig子类导致类型错误。
- [x] Run上述专项+全量unit/lint/typecheck，PASS；commit `feat(workflow): normalize formal output contracts`。

## Task 3: O03/O05 正式output runnable与统一运行类型检查

**Files:** Create nodes/output_node.py；Modify outputs_contract.py、nodes/base.py、nodes/factory.py、node_types.py、graph_builder.py、state.py；Create tests/unit/workflow/nodes/test_output_node.py、test_output_runtime.py；Modify test_outputs_contract.py。
**Interfaces:** OutputNode统一构造器`__init__(key, config, inputs=None, outputs=None, deps=None)`；消费Task2契约、resolve_value；产出validate_field_values和task流写入包装。

- [x] RED：真实runnable ref/模板/递归对象数组，缺ref失败；object错型/extra键失败、list错型失败、json原值保真；optional绑定缺值仍失败，default不补输出。
- [x] RED：`test_only_output_nodes_write_task_result`，assert只返回summary、不泄露response/model/tokens；output写node-run/events；body/回边/chat output/业务后继拒绝；显式chat answer与文本stream不退化。
- [x] Run `uv run pytest tests/unit/workflow/nodes/test_output_node.py tests/unit/workflow/test_output_runtime.py tests/unit/workflow/test_outputs_contract.py -v`，保存FAIL。
- [x] GREEN：output.config严格为空，所有inputs必需解析；BaseNode/flow统一validate_field_values，异常沿ContractMismatchError/InvalidRefError。task包装只接受正式output贡献，初态{}，task私有reducer拒绝已有同名写（即使同值），不引入额外业务字段；create_state按kind选择reducer，chat投影及其更新机制保留。
- [x] Run专项+全量unit/lint/typecheck，PASS；commit `feat(workflow): execute formal output bindings`。

## Task 4: O04/O05 多出口共同写与required发布证明

**Files:** Modify output_bindings.py、validation.py、topology.py（仅纯事实适配）；Create tests/unit/workflow/test_output_publish.py；Modify test_publish_gate.py、test_graph_builder.py。
**Interfaces:** 消费TopologyAnalysis、guaranteed_completion_groups和Task2正规化；产出check_output_writers；不更改GraphBuilder/public拓扑签名或运行调度。

- [x] RED：互斥同名同型允许，某路径缺required拒绝；并行同名拒绝、并行不同字段和共享join后单output成功；同名object结构不同拒绝。
- [x] RED覆盖ReviewFocus1/2：fan-out→共享join→互斥output允许；静态false不算有效producer；不同长度join、Loop零轮、循环出口、默认路由、不可证明互斥均有精确issue。
- [x] Run `uv run pytest tests/unit/workflow/test_output_publish.py tests/unit/workflow/test_publish_gate.py -v`，确认FAIL。
- [x] GREEN：利用同轮有效边/guaranteed_before和条件门证明互斥，只有支配两个writer且分属不重叠合法分支的证明可放行；重汇合/回边无充分证据时保守拒绝，不用祖先集合或字段并集代替证明。每个required字段以正式output producer组交给guaranteed_completion_groups；引用作用域与绑定必需解析共同保证数据可得，零轮body不作来源。
- [x] Run专项+全量unit/lint/typecheck，PASS；commit `feat(workflow): prove output writers and publication coverage`。

## Task 5: O05/O06 当前准入与跨链路正规化

**Files:** Modify validation.py、node_types.py、store.py、api.py、registry.py及debug/snippet校验适配；Create tests/unit/workflow/test_output_admission_paths.py、tests/integration/workflow/test_output_contract_roundtrip.py；更新原task投影/历史mode开发夹具。
**Interfaces:** remove ValidationContext.node_admission；checker变为`check_node_static(node: Node) -> list[NodeStaticIssue]`；现有validate_definition/store/GraphBuilder/NodeDeps/ChatModelFactory公共签名保持。

- [x] RED：PUT与preview正规化结果/问题相同，preview零写；版本正文/hash/node mirror一致；父/子准确pin、warm/cold执行同一契约；build绕过保存仍拒绝保留键/坏输出。
- [x] RED覆盖ReviewFocus3：output debug使用原runnable和请求内审计，snippet内部ref/外部绑定/UUID/Loop范围正确，无关坏节点不扩张局部阻断。
- [x] Run `uv run pytest tests/unit/workflow/test_output_admission_paths.py -v`，保存FAIL；PG仅用任务创建并验证身份的隔离DB。
- [x] GREEN：共用纯准备逻辑（子流pin→输出正规化→统一检查）；移除历史mode参数/绕过和别名冲突静默兼容，不修改已存正文。snapshot loader只校验身份/hash并按当前规则执行；声明非法资源参数明确失败。
- [x] Run专项、真实PG往返、全量unit/lint/typecheck，PASS；commit `refactor(workflow): use one current output admission contract`。

## Task 6: O07 前端正式output节点

**Files:** Create src/workflow/taskOutputs.ts、panel/OutputNodeForm.vue、tests/workflow/task-outputs.spec.ts、tests/views/workflow-formal-output.spec.ts；Modify v2IoNodes/v2Outputs/v2Graph/v2Deletion/v2Model、WorkflowDesignerView、canvas WorkflowNode/NodePickerDialog/WorkflowCanvas、panel NodeConfigPanel、IoSchemaDialog、api/workflow。
**Interfaces:** 产出setOutputBinding/removeOutputBinding；消费正规化Node.inputs/outputs与流required/description，不添加DTO旧格式适配。

- [x] RED：新增真实output进入definition.nodes，绑定summary→LLM.response；布局只保存位置；取消/语法草稿保真；添加/删除/批量/复制/连线入口一致，output仅接END。
- [x] RED：清除绑定不默默清下游ref或流声明；服务端节点/流错误路径可定位；preview不悄悄覆盖草稿，保存回传正规化后重载一致。
- [x] Run `npm --prefix agent-web run test -- tests/workflow/task-outputs.spec.ts tests/views/workflow-formal-output.spec.ts`，确认FAIL。
- [x] GREEN：复用已有值/字段控件，实现result名/来源/required/说明；删除task伪输出执行绑定与自动END投影，不实现转换。input伪节点/注释仍是布局功能；复用01删除/草稿/描述机制，不做03全量表单或04history。
- [x] Run frontend type-check/test/build与design-tokens，PASS；commit `feat(web): edit executable task output nodes`。

## Task 7: O08/O09/O10 结构化模型调用

**Files:** Create llm_structured.py、tests/unit/workflow/test_llm_structured.py、tests/unit/llm/test_workflow_model_capabilities.py；Modify nodes/llm_node.py、react_node.py、node_configs.py、llm_store.py、provider_service.py、_callbacks/_audit仅必要适配。
**Interfaces:** 消费Task2模式/省略参数与Task3校验；产出prepare_structured_invocation/decode_structured_result/StructuredResult；service facade及ChatModelFactory签名不变。

- [x] RED：原生raw+parsed、JSON严格对象、native解析失败、extra/缺required/类型失败、optional缺失不填default；usage含details时只取in/out/total，失败也保留已消耗token/trace。
- [x] RED覆盖ReviewFocus4/5：重复键、围栏/尾随、bool→int拒绝；熟悉model_id但网关能力未知只JSON；原生拒绝不额外发JSON请求；并发调用schema/model身份不串，格式错误不重试，429/5xx仍单模型tenacity。
- [x] Run `uv run pytest tests/unit/workflow/test_llm_structured.py tests/unit/llm/test_workflow_model_capabilities.py -v`，确认FAIL。
- [x] GREEN：模型资源extra_params新增技术元数据structured_output_method=`json_schema|json`，缺省json；宿主先取出该元数据，不发送为生成参数，用model.profile声明能力。节点extra禁止覆盖资源能力；env只有已验证官方endpoint的SDK profile支持且adapter能表达schema才原生，未知/自定义endpoint只JSON；此判断不发探测请求。原生OpenAI用method=json_schema/include_raw=True/strict=False，Anthropic用method=json_schema/include_raw=True；不自动更换宿主provider client类。严格解析实际生成内容并复核parsed，不依赖SDK宽松markdown parser。
- [x] GREEN：JSON模式追加固定schema指令，json.loads严格对象/重复键检查，再复用validate_field_values；一次生成，不修复回复。_invoke_with_retry在raw上记usage，格式校验在重试之外；保留callbacks/span。资源值优先级和参数能力验证不读网络，错误仅摘要/路径。
- [x] Run相关LLM/ReAct/Provider专项+全量unit/lint/typecheck，PASS；commit `feat(workflow): generate and validate structured llm results`。

## Task 8: O11 LLM字段表与下游闭环

**Files:** Modify panel/LlmNodeForm/NodeConfigPanel/FieldDefEditor、nodeDescriptors/v2Catalog/v2Model/api types；Create tests/components/llm-structured-form.spec.ts、tests/views/workflow-structured-output-flow.spec.ts；同步后端描述fixture。
**Interfaces:** 消费output_mode/business_schema、正规化result/model/tokens及taskOutputs接口；无03 consumer目录或新的资源CRUD。

- [x] RED：task选择structured并编辑business_schema，result对象子字段可被output/子流引用；text无result；chat/ReAct不显示structured入口，清采样覆盖删除字段、不写null，显式0保存。
- [x] RED：模式切换保留下游失效ref并定位，元信息字段不可任意改；只改本区，JSON往返/保存重载不丢schema和兄弟字段。
- [x] Run `npm --prefix agent-web run test -- tests/components/llm-structured-form.spec.ts tests/views/workflow-structured-output-flow.spec.ts`，确认FAIL。
- [x] GREEN：复用FieldDefEditor和值控件，服务端契约是最终来源；本阶段仅交付模式/字段表/正式output所需UI，不重做全部专用表单。
- [x] Run frontend type-check/test/build、后端descriptor drift专项，PASS；commit `feat(web): configure structured llm business results`。

## Task 9: O12 独立复核、fresh验收与文档交付

**Files:** evidence/spec-02/final/、progress.md；spec02/README/总设计/CONTRACT状态；应用测试与示例仅当前契约相关变化。
**Interfaces:** 消费前八任务最终源码；产出O01–O12、S02-01..16与11验收场景逐项PASS/FAIL/NOT_RUN，未完成不能标整个spec通过。

- [x] 一次独立最终代码复核覆盖完整变更与跨任务接口，携带ReviewFocus；重要缺陷用行为RED→GREEN修复，保留限定修复复核，禁止反复重派同范围整段复审。
- [x] Fresh全量unit+workflow/宿主覆盖+durations，compileall、make lint/typecheck；frontend type-check/test/build/token和核心模块覆盖；精确契约签名、依赖方向、app.main隔离导入，零真实LLM。
- [x] Fresh一次性PG真实保存/preview/publish/version/pin/子流/rollback/事务无写debug+snippet；不借部署DB，记录URL身份/fixture/容器label、仅清理自己资源。
- [x] Fresh真实浏览器：LLM→summary正式绑定保存运行；HTTP object子字段；两互斥output/缺路发布失败；并行冲突/join；Loop.collected；structured→output→子流；chat Answer/SSE；无效schema/模式切换保真与console/network。不得以组件测试或旧Spec01截图替代。
- [x] 所有命令/失败/源码指纹/审查/裁决先持久到evidence，核对可读，再调用rdp-verification按11场景/七维验收；失败项如实保留，真实provider冒烟只作可选独立项。
- [x] 原spec逐任务完成状态/README/总设计/CONTRACT一致，Spec03/04仍待实施；链接和diff检查，commit `docs(workflow): close spec 02 with verified acceptance`。
- [x] 证据持久核对后清理任务PG/browser/server/scratch，再用finishing-a-development-branch沿用本地交付；不push/merge/deploy。

## O/S映射与恢复点

| 原任务 | 执行任务 | 行为/验收 |
|---|---|---|
| O01 | 1 | 单一当前契约与前置门控 |
| O02/O03 | 2–3 | S02-01..05；场景1/2/5/7 |
| O04 | 4 | S02-06..10；场景3/4/5 |
| O05 | 3–5 | 统一节点/流检查、无历史mode |
| O06 | 5、9 | 场景8–11、准确pin/审计/局部入口 |
| O07 | 6 | 正式output编辑与保存运行 |
| O08/O09/O10 | 1、2、7 | S02-11..16；场景6、参数/重试/usage |
| O11 | 8 | LLM→output→子流与模式字段表 |
| O12 | 9 | 全部自动/PG/真实浏览器/七维与文档 |

2026-10-14已恢复本地分支、确认无已存Spec02计划或实施记录，生成本计划与§4.20待审增补。SDK预探针通过但不等于Task1全部EXP关闭；2026-10-14用户确认本计划与§4.20，Task1开始同步契约和关闭离线门控；其余任务依次执行。进度唯一来源：[Spec02账本](../../changelog/workflow-config-redesign/evidence/spec-02/progress.md)。

2026-10-14最终验收已完成，证据和状态见[验收报告](../../changelog/workflow-config-redesign/evidence/spec-02/final/verification-report.md)。零真实LLM要求仅采纳纠正网络隔离后的最终轮次；首轮后台记忆事件及排除边界完整保留。资源已在证据提交8e6878dd后清理，见cleanup.json；当前分支保留。
