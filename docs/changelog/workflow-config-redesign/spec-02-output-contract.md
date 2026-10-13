# Spec 02：正式输出映射与 LLM 结构化结果

> 状态：设计草案，任务未实施。依赖：[总设计](00-overall-design.md) D01–D04、[spec 01](spec-01-node-descriptors-consistency.md)。
> 本阶段改变执行契约。以下 `schema_version: "3"`、output节点和LLM结构化模式均为建议，未冻结；不能直接覆盖现行V-23。

## 1. 问题与交付

当前画布输出字段引用位于ui_layout，运行只拷贝唯一终端节点的同名顶层键。因此自定义结果名、对象子字段和互斥分支同名结果无法直接表达。LLM自定义outputs也不会改变其固定response/model/tokens返回。

交付两个独立任务组：A真正输出映射；B LLM结构化模式。保留现有调度、变量池、运行身份、版本、审计、SSE和调试。不引入新任务系统，不新增数组索引、任意表达式或输出reducer。

## 2. 版本与兼容边界

### 2.1 推荐策略

- 新task输出映射使用DSL `schema_version: "3"`，按新契约保存/编译/运行。
- v2定义和历史快照按原V-23、原字段类型与Answer语义执行；不得把ui_layout中的ref当成历史运行映射。
- 不原地改写不可变快照、hash、version、App pin或子流pin；显式转换只生成待保存新draft，保存后产生新version。
- 当前chat仍使用v2语义，包括可选显式answer与is_answer；本阶段UI不开放chat output节点，不改其token流资格。业务结构化结果先交付task。
- schema版本与workflow版本分开：前者选择语义，后者标识不可变正文。缓存身份包含快照hash/schema；不能只因workflow_id相同复用错误编译图。
- 同一个workflow ID历史可以有v2与v3task快照；kind仍不可变。子流闭包允许精确选择v2或v3task，边界均以声明输入/输出交换原类型字典。

此策略是有明确长期语义责任的版本支持，不是临时猜测fallback。若决定统一重建而不支持历史v2，须先完成存量/pin盘点并另写方案；没有盘点结果时不授权删除数据。

### 2.2 显式转换

转换器接受v2task完整定义，复用同一静态拓扑与V-23事实，输出v3草稿及转换报告，不保存。

- 对每个实际投影字段按唯一终端提供者生成正式output绑定，保持旧结果名与原类型；不要使用UI草稿中不曾执行的重命名/子路径。
- 将终端结束路由转到新output节点再到END。若终端存在既有出边或复杂循环结束关系，不能靠“补无条件边”改变分支；无法证明等价时报告需人工修正，不产生可应用转换。
- 同一终端合并为一个output节点；新节点生成UUID，原节点key不变。
- 旧outputs.required/default/description保持，不能自动降级required来通过publish。
- ui_layout输出草稿中未投影条目列为人工建议；空行可保留在转换预览UI，不成为正式执行字段。
- 无声明输出的v2task如在现行规则下合法，也不得猜“最后节点”补业务结果；报告需用户声明新输出。
- chat转换不在范围内。整个转换先preview，经用户接受才安装当前草稿；取消无变化。

## 3. v3 task output 节点草案

复用Node基本形状，新增注册type=`output`。示例为目标DSL，UUID仅用于说明：

```yaml
schema_version: "3"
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

S02-04：output执行后将其绑定结果写自身outputs，再由编译包装写工作流output通道；不允许节点直接操作LangGraph channel。v3不再按任意终端同名字段自动投影；v2投影单独保留。没有成功执行映射的字段不能从旧节点值或前次loop残留猜出。

S02-05：output的每个input均为必需解析绑定，缺引用即运行失败；optional结果字段表示不是每条成功路径都提供，不代表解析失败可忽略。绑定名必须出现在正规化节点契约；extra key与字段类型检查保持严格。

## 4. 流级 schema、多出口与发布证明

S02-06：flow.outputs的类型与object子字段从所有output节点契约合并；同名不同型/不同对象结构冲突。required是调用方契约，用户可在结果表单显式选择；新字段默认required=true，改变旧required需显式操作。不能为通过发布自动改false。

S02-07：每个flow输出至少一个合法output提供者；output不可提供未声明的流级结果。保存正规化回传契约和推导来源。类型推导只选来源事实，不决定执行调度。

S02-08：互斥路径output可产同名同型；可能在同一成功run共同执行的output对同名字段写入拒绝。静态分析不能证明互斥时保守拒绝，并提示合并到共同output；不采用last-wins。

S02-09：publish必须证明每条可能成功结束的执行均产出所有required字段。证明单位是output节点和其ref数据可得性，复用拓扑的完成组；不能只比较所有输出节点字段并集或数量。

- 一条条件路径缺summary且summary必填：拒绝publish。
- 两条互斥路径都产summary：允许，实际只返回执行路径值。
- 两并行分支各产summary：拒绝；汇合后统一output允许。
- Loop可能零轮、body输出出作用域：不能当required来源；引用loop.collected可按契约使用。
- 允许不结束的路径不被误算成成功END，但未证明的环不能充当保证。

S02-10：运行结果再次validate_outputs；未选分支字段缺失保留为缺失，不补null/default伪造已产出。并行写冲突有运行兜底，失败在finish_run前结束审计。保留RunResult公开形状，仅output内容体现新契约。

建议新增issue族：OUTPUT_BINDING_INVALID、OUTPUT_BINDING_TYPE_MISMATCH、OUTPUT_WRITER_CONFLICT、OUTPUT_SCHEMA_CONFLICT；复用PUBLISH_OUTPUTS_INCOMPLETE定位不完整路径。具体code/path在权威契约中冻结，不能只写文案断言。

## 5. LLM 结构化模式

S02-11：v3task LLM config新增output_mode=`text|structured`；structured配置包含business_schema（复用现有FieldDef范围）。普通控件声明业务字段，不能把Node.outputs任意修改当生成策略。

- text实际输出仍为response/model/tokens。
- structured实际输出为result（object，子fields=business_schema）、model、tokens；默认契约由描述正规化，不由用户直接修改元信息字段。
- schema至少一字段；required/default沿现行输入输出规则，返回不因default伪造模型产出。
- Node.outputs若显式提供，必须与模式规范契约一致，不能静默替换用户冲突声明。

S02-12：provider支持原生structured-output时使用已验证adapter；不支持时固定JSON指令+严格对象解析+契约校验。描述字段可进入生成指令，按数据处理，不当代码执行。返回围栏/多余文本/错类型不得猜测剥离并宣称成功。

S02-13：首版不自动做“纠正回复”二次模型请求；复用网络429/5xx重试，区分生成格式错误与网络错误。格式不符结束failed，包含字段定位但不泄露凭据；未来纠正策略另立项，避免新增不可见成本。

S02-14：保持回调/trace/token统计。provider wrapper返回结构化parsed与raw消息时，明确从raw读取usage、从parsed读取result；不同adapter差异必须通过fake行为测试。sample执行结果不修改永久schema。

S02-15：chat继续按v2文本Answer；structured模式仅v3task开放。本阶段不扩张Answer token流资格，不把业务result对象stringify成聊天Answer。ReAct结构化终答另立项，当前固定result文本保持。

S02-16：v3 LLM采样参数temperature/max_tokens/top_p缺省表示“不作节点覆盖”，正规化不能回填v2的temperature=0.7；null不作为第二种隐含默认语法，普通控件清除覆盖即省略字段。显式数值（含0）必须保留；参数是否支持及范围由adapter描述检查。优先级为节点显式覆盖→provider资源默认→SDK默认，未覆盖项不传override。环境配置没有provider资源时为节点显式覆盖→SDK默认，界面显示该差异。extra_params仅传显式键，不能重复覆盖已有正规参数；冲突保存报字段错误。v2继续保持既有0.7缺省与配置模型，01的参数bug修复单独记录。03消费此契约，不再另定“跟随默认”的存储形式。

## 6. 跨链路影响与数据策略

必须覆盖：DSL加载/DTO/版本dispatch、store预检正规化、快照hash验证、registry冷/热编译、子流闭包、拓扑/refs、publish证明、result reducer、NodeDeps描述、catalog、debug目标准入、snippet导出/prepare/rewrite、UI输出与导入导出、日志轨迹。

定义config/inputs/outputs既有JSON存储可能可复用，但不能预设零迁移：实施前读取实际DB check、长度、序列化和模型类型，做最小往返实验决定。快照正文不回填；如果确需列/约束迁移，独立记录upgrade/downgrade及测试。

v2解释器与v3解释器共用解析/运行基础，仅在版本入口和明确输出规则处分派；不要把版本判断散入每个表单和节点。v2自定义插件既有支持范围保持；v3未描述类型由01规则处理。

前端v3输出是真实节点，不再使用ui_layout.outputs承载执行值。v2设计器明确显示“旧版同名投影”与转换入口；不得让同一个看似映射的表单分别执行两套隐含语义。

## 7. 任务分组

### A：正式输出

- [ ] O01：确认D01–D03与版本边界，更新新权威契约；盘点当前/历史/pin使用，不改数据。
- [ ] O02：RED：v2结果保真、显式ref重命名、object字段、互斥与并行冲突、缺路径publish。
- [ ] O03：实现v3解析、output描述/节点、绑定校验和结果写入；GREEN。
- [ ] O04：实现流schema合并与发布完成证明；覆盖循环零轮及不同长度join。
- [ ] O05：RED后实现转换preview、取消/接受、复杂图不猜测转换。
- [ ] O06：覆盖存储/历史冷编译/跨schema子流pin、debug、snippet和audit。
- [ ] O07：前端真实output编辑/转换入口、v2旧语义提示、保存运行全链路。

### B：LLM 结构化

- [ ] O08：冻结text/structured字段与供应商adapter策略，补fake返回矩阵。
- [ ] O09：RED：原生/JSON模式、类型失败、extra字段、usage/trace、参数与重试。
- [ ] O10：实现生成/解析/校验/契约正规化；禁止自定义outputs伪装生成能力。
- [ ] O11：实现字段表与result引用目录，LLM→output→子流闭环。
- [ ] O12：全门禁、PostgreSQL集成、浏览器及历史/聊天回归，记录限制。

依赖：O01→O02→O03→O04；O05/O06依赖新解析和输出规则；O08/O09可与A研究并行，O10依赖01描述和v3契约；O12依赖全部。每个实现任务先有RED，不把版本支持测试压到最后。

## 8. 验收用例

1. summary绑定LLM.response；返回summary，不返回未声明元信息。
2. order_id绑定已声明HTTP.response.order_id；缺值、错型分别定位，字符串含引号换行保真。
3. 两互斥LLM→各output.summary：两路均成功，publish可证；一路缺失则publish失败。
4. 并行重复写summary拒绝；并行不同字段合并；共同join→一个output不退化。
5. output不能在Loop body；loop.collected可绑定list并正确保留排序。
6. structured result嵌套字段可下游引用；只有声明schema却输出普通文本时failed。
7. v2历史输出保持同名投影；旧ui_layout中“想要的映射”不影响旧运行。
8. 转换生成新draft，旧published/App pin/子流pin未变；显式再发布才用新版。
9. v3父→v2子、v2父→v3子（通过新draft明确pin）契约正确；坏hash/缺pin fail-fast。
10. debug无DB持久化，output目标审计投影与正式runnable一致；snippet内部ref、外部绑定和UUID冲突完整。
11. chat history/Answer、SSE实例与补读原行为不退化；不宣称structured task具备chat token流。

验证资产：`test_graph_builder.py`、`test_publish_gate.py`、`test_version_pinning.py`、`test_outputs_contract.py`、`test_api_versions.py`、`test_snippet_prepare.py`、`tests/integration/workflow/test_store_roundtrip.py`；前端`v2-outputs.spec.ts`、`workflow-io-nodes.spec.ts`及SSE/debug跨路径测试。新增v3测试独立命名，不删除v2证明。

按总设计执行后端unit/lint/typecheck/coverage、相关真实PG集成、前端type-check/test/build与浏览器。A可独立交付，但spec整体仅在B及兼容矩阵通过后标完成。
