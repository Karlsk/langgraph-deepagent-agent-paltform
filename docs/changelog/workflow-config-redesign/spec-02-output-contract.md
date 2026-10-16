# Spec 02：正式输出映射与 LLM 结构化结果

> 2026-10-16 联合复验补修已完成：纠正S03-18/19报告映射、清理不可达旧编辑链并补充有效覆盖；当前验收见[联合补修报告](evidence/spec-04/joint-closeout/verification-report.md)。

> 状态：已实施、独立复核、验收并完成文档收口（2026-10-14）；O01–O12完成。产品尚未上线，无历史版本兼容要求。依赖：[总设计](00-overall-design.md) D01–D04、[spec 01](spec-01-node-descriptors-consistency.md)。
> 本阶段直接统一当前task执行契约，继续使用schema_version="2"格式标识。output节点、输出检查和结构化LLM按本文实施；权威契约§4.20已同步受影响接口与V-23规则，不保留旧投影解释器。

## 1. 问题与交付

改造前画布输出字段引用位于ui_layout，运行只拷贝唯一终端节点的同名顶层键。因此自定义结果名、对象子字段和互斥分支同名结果无法直接表达。LLM自定义outputs也不会改变其固定response/model/tokens返回。

交付两个独立任务组：A真正输出映射；B LLM结构化模式。保留现有调度、变量池、运行身份、版本、审计、SSE和调试。不引入新任务系统，不新增数组索引、任意表达式或输出reducer。

## 2. 单一当前契约与版本功能

- 当前DSL格式标识继续使用 `schema_version="2"`；正式output映射直接替代task终端同名投影，不新增schema3、版本dispatch或旧版编辑器。
- 所有task定义、发布快照、所钉子流、debug、snippet和导入导出使用相同输出与参数规则，不维护按来源或创建时间分叉的类型检查。
- chat按kind使用文本Answer与消息历史，本阶段不开放chat output节点或structured LLM。task与chat是业务能力区别，不是新旧版本区别。
- 工作流version标识不可变正文；保存创建新快照，pin精确选同一正文与hash。版本身份、闭包冻结和缓存隔离继续有效，描述revision不代替快照身份。
- 开发样例/夹具直接按当前契约重建，不开发转换器、等价转换报告、存量/pin迁移盘点或兼容入口。本次文档编辑不授权删除数据库内容；开发环境重置是独立操作。

## 3. task output 节点契约

复用Node基本形状，新增注册type=`output`。以下为当前DSL示例，UUID仅用于说明：

```yaml
schema_version: "2"
workflow_id: order_summary
kind: task
entry_point: aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa
inputs:
  - {key: query, type: str, required: true}
outputs:
  - {key: summary, type: str, required: true}
nodes:
  - key: aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa
    type: llm
    name: 生成摘要
    inputs:
      user_prompt: "${input.query}"
    config:
      provider_ref: example_provider/example_model
      output_mode: text
  - key: bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb
    type: output
    name: 结果
    inputs:
      summary: {ref: [nodes, aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa, outputs, response]}
    config: {}
    outputs:
      - {key: summary, type: str, required: true}
edges:
  - {source: aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa, target: bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb}
  - {source: bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb, target: END}
```

S02-01：output.inputs键是用户结果名；值复用统一解析器，支持ref、模板、字面量与递归对象/数组。引用可重命名并读取已声明object子字段。未知json子路径/list索引仍拒绝。

S02-02：output.config为空；outputs为正规化的绑定字段契约。直接ref推导类型，模板为str，字面量按现有FieldType推导；无法静态确定的字段必须显式声明，不默认为str伪装成功。推导与显式声明不一致时报字段错误。

S02-03：output节点只用于task外层，不能进入Loop body或普通回边，不允许业务后继，仅可到END；按正式节点产出node-run和node事件。并行汇合后可连接output。节点可单节点debug，使用既有请求内recorder与绑定准备；是否允许副作用仍由被执行目标决定。

S02-04：output执行后将其绑定结果写自身outputs，再由编译包装写工作流output通道；不允许节点直接操作LangGraph channel。task只从正式output写入结果，不再自动投影任意终端同名字段。没有成功执行绑定的字段不能从其他节点值或前次Loop残留猜出。

S02-05：output的每个input均为必需解析绑定，缺引用即运行失败；optional结果字段表示不是每条成功路径都提供，不代表解析失败可忽略。绑定名必须出现在正规化节点契约；extra key与字段类型检查保持严格。

## 4. 流级 schema、多出口与发布证明

S02-06：flow.outputs的类型与object子字段从所有output节点契约合并；同名不同型/不同对象结构冲突。required是调用方契约，用户可在结果表单显式选择；新字段默认required=true，改变已有required需显式操作。不能为通过发布自动改false。

S02-07：每个flow输出至少一个合法output提供者；output不可提供未声明的流级结果。保存正规化回传契约和推导来源。类型推导只选来源事实，不决定执行调度。

S02-08：互斥路径output可产同名同型；可能在同一成功run共同执行的output对同名字段写入拒绝。静态分析不能证明互斥时保守拒绝，并提示合并到共同output；不采用last-wins。

S02-09：publish必须证明每条可能成功结束的执行均产出所有required字段。证明单位是output节点和其ref数据可得性，复用拓扑的完成组；不能只比较所有输出节点字段并集或数量。

- 一条条件路径缺summary且summary必填：拒绝publish。
- 两条互斥路径都产summary：允许，实际只返回执行路径值。
- 两并行分支各产summary：拒绝；汇合后统一output允许。
- Loop可能零轮、body输出出作用域：不能当required来源；引用loop.collected可按契约使用。
- 允许不结束的路径不被误算成成功END，但未证明的环不能充当保证。

S02-10：运行结果再次validate_outputs；未选分支字段缺失保留为缺失，不补null/default伪造已产出。并行写冲突有运行兜底，失败在finish_run前结束审计。保留RunResult公开形状，仅output内容体现新契约。

新增issue族：OUTPUT_BINDING_INVALID、OUTPUT_BINDING_TYPE_MISMATCH、OUTPUT_WRITER_CONFLICT、OUTPUT_SCHEMA_CONFLICT；复用PUBLISH_OUTPUTS_INCOMPLETE定位不完整路径。绑定问题定位nodes/{index}/inputs/{key}，节点契约问题定位nodes/{index}/outputs，流契约/必填证明定位outputs/{index}，共同写冲突同时定位相关output节点；code/path已同步权威契约，并通过结构断言验收。

## 5. LLM 结构化模式

S02-11：task LLM config新增output_mode=`text|structured`，缺省为text；structured配置包含business_schema（复用现有FieldDef范围）。普通控件声明业务字段，不能把Node.outputs任意修改当生成策略。

- text实际输出仍为response/model/tokens。
- structured实际输出为result（object，子fields=business_schema）、model、tokens；默认契约由描述正规化，不由用户直接修改元信息字段。
- schema至少一字段；required/default沿现行输入输出规则，返回不因default伪造模型产出。
- Node.outputs若显式提供，必须与模式规范契约一致，不能静默替换用户冲突声明。

S02-12：provider支持原生structured-output时使用已验证adapter；不支持时固定JSON指令+严格对象解析+契约校验。描述字段可进入生成指令，按数据处理，不当代码执行。返回围栏/多余文本/错类型不得猜测剥离并宣称成功。

S02-13：首版不自动做“纠正回复”二次模型请求；复用网络429/5xx重试，区分生成格式错误与网络错误。格式不符结束failed，包含字段定位但不泄露凭据；未来纠正策略另立项，避免新增不可见成本。

S02-14：保持回调/trace/token统计。provider wrapper返回结构化parsed与raw消息时，明确从raw读取usage、从parsed读取result；不同adapter差异必须通过fake行为测试。sample执行结果不修改永久schema。

S02-15：chat保持文本Answer，structured模式仅task开放。本阶段不扩张Answer token流资格，不把业务result对象stringify成聊天Answer。ReAct结构化终答另立项，当前固定result文本保持。

S02-16：LLM/ReAct模型采样参数temperature/max_tokens/top_p缺省表示“不作节点覆盖”，正规化不回填固定temperature=0.7；null不作为第二种隐含默认语法，普通控件清除覆盖即省略字段。显式数值（含0）必须保留；参数是否支持及范围由adapter描述检查。优先级为节点显式覆盖→provider资源默认→SDK默认，未覆盖项不传override。环境配置没有provider资源时为节点显式覆盖→SDK默认，界面显示该差异。extra_params仅传显式键，不能重复覆盖已有正规参数；冲突保存报字段错误。本阶段直接替换01的固定0.7缺省规则，开发夹具同步更新。03消费相同契约，不增加旧默认或其他存储形式。

## 6. 跨链路影响与数据策略

必须覆盖：DSL加载/DTO/统一准入、store预检正规化、快照hash验证、registry冷/热编译、子流闭包、拓扑/refs、publish证明、result reducer、NodeDeps描述、catalog、debug目标准入、snippet导出/prepare/rewrite、UI输出与导入导出、日志轨迹。

复用config/inputs/outputs既有JSON存储，实施时核对DB约束与序列化并执行当前格式往返测试。开发schema按目标模型调整，不建设历史业务数据迁移器；不可变快照按正常保存创建，不在执行时回填。

解析、校验、编译和运行只有一套当前规则，按task/chat和节点能力分派。统一节点/流输出list/object检查：沿用FieldDef、required和额外键规则，声明object不裁剪额外字段，json保持黑盒。插件按当前描述/注册契约校验，不提供旧注册语义适配要求。

前端输出是真实节点，执行绑定位于Node.inputs，ui_layout仅承载布局。删除旧伪输出执行配置入口，编辑器只展示当前正式映射。

## 7. 任务分组

### A：正式输出

- [x] O01：同步D01–D03的单一当前输出/类型/参数契约与V-23替代规则，核对目标DB模型和开发夹具。
- [x] O02：RED：正式绑定、ref重命名、object字段、互斥与并行冲突、缺路径publish。
- [x] O03：实现当前DSL的output描述/节点、绑定校验和结果写入；GREEN。
- [x] O04：实现流schema合并与发布完成证明；覆盖循环零轮及不同长度join。
- [x] O05：RED后统一submission/build/快照的当前静态规则及节点/流容器检查，移除仅为历史兼容存在的分支；局部debug/snippet范围和安全准入有效。
- [x] O06：覆盖当前契约存储、热/冷编译、精确子流pin、debug、snippet和audit。
- [x] O07：前端正式output编辑替代伪输出执行绑定，保存/运行使用同一契约。

### B：LLM 结构化

- [x] O08：冻结text/structured字段与供应商adapter策略，补fake返回矩阵。
- [x] O09：RED：原生/JSON模式、类型失败、extra字段、usage/trace、参数与重试。
- [x] O10：实现生成/解析/校验/契约正规化；禁止自定义outputs伪装生成能力。
- [x] O11：实现字段表与result引用目录，LLM→output→子流闭环。
- [x] O12：全门禁、PostgreSQL集成、浏览器及当前聊天/运行回归，记录限制。

依赖：O01→O02→O03→O04；O05/O06依赖当前解析和输出规则；O08/O09可与A研究并行，O10依赖01描述和本阶段参数/输出契约；O12依赖全部。每个实现任务先有RED，不把跨链路契约测试压到最后。

## 8. 验收用例

1. summary绑定LLM.response；返回summary，不返回未声明元信息。
2. order_id绑定已声明HTTP.response.order_id；缺值、错型分别定位，字符串含引号换行保真。
3. 两互斥LLM→各output.summary：两路均成功，publish可证；一路缺失则publish失败。
4. 并行重复写summary拒绝；并行不同字段合并；共同join→一个output不退化。
5. output不能在Loop body；loop.collected可绑定list并正确保留排序。
6. structured result嵌套字段可下游引用；只有声明schema却输出普通文本时failed。
7. 执行只取正式output绑定；ui_layout中的样式或草稿不影响结果，不保留终端同名投影路径。
8. 保存创建准确的不可变正文，发布/App pin/子流pin选同一version与hash；编辑当前草稿不改已钉正文。
9. 父/子流均按当前输入输出契约交换原类型值，热/冷编译一致；坏hash/缺pin fail-fast。
10. debug无DB持久化，output目标审计投影与正式runnable一致；snippet内部ref、外部绑定和UUID冲突完整。
11. chat history/Answer、SSE实例与补读原行为不退化；不宣称structured task具备chat token流。

验证资产：`test_graph_builder.py`、`test_publish_gate.py`、`test_version_pinning.py`、`test_outputs_contract.py`、`test_api_versions.py`、`test_snippet_prepare.py`、`tests/integration/workflow/test_store_roundtrip.py`；前端`v2-outputs.spec.ts`、`workflow-io-nodes.spec.ts`及SSE/debug跨路径测试。相关测试直接锁定当前输出契约，过时投影断言随契约调整；安全、调度、pin和审计回归继续保留。

按总设计执行后端unit/lint/typecheck/coverage、相关真实PG集成、前端type-check/test/build与浏览器。A可独立交付，但spec整体仅在B及当前跨链路矩阵通过后标完成。

## 9. 文档收口与实施状态

2026-10-14，D01–D04、S02-01..16及O01–O12全部实施与验收完成：正式output、流级类型/required证明、结构化生成、参数装配、统一当前准入及前端链路已闭环。唯一整段独立复核的3项Important已修复；浏览器补齐字段locator和完整output HTTP调试。

最终后端unit4381、真实PG400、前端1386/131文件全部通过；workflow覆盖94.37%（合并host LLM为94.13%）、前端核心5文件99.81%。make check、compileall、前端type-check/build及冻结签名通过。详见[最终验收报告](evidence/spec-02/final/verification-report.md)、[独立复核](evidence/spec-02/final/review.md)和[实施账本](evidence/spec-02/progress.md)。报告保留首轮后台记忆外部请求事件、纠正后的网络隔离与fresh聊天证据；实际vendor在线冒烟不作已验证声明。

Spec03/04仍待实施；本阶段没有新增旧版兼容、历史数据迁移或部署操作。

## 10. 实施批准与前置记录（2026-10-14）

用户调用rdp-imp实施本spec；沿用本地workflow-reimp、不使用worktree、当前会话实施及最终独立复核。已形成[实施计划](../../superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md)和CONTRACT-v2§4.20可审阅增补，用户已“确认”计划与增补，Task1同步现行契约并执行离线门控；产品任务按计划依次实施。

当前SDK预探针证明原生raw/parsed/error/usage包装与参数省略，不证明实际vendor能力；当前OpenAI SDK profile为空，采用明确模型资源structured_output_method能力声明，未知能力严格JSON。完整前置与唯一状态见[实施账本](evidence/spec-02/progress.md)和[预检查](evidence/spec-02/preflight/README.md)。不会另开第二份spec或重新询问上线前提/worktree选择。
