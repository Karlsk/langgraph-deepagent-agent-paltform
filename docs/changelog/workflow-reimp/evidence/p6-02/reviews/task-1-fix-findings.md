# Task 1 fix round 1 — exact independent findings

Fix base: a50e5f646b5a966864b5f108b1f02bc602cce6f2.

## SPEC I1–I4 (verbatim)

1. **I1 — Missing：默认值存在性不能跨完整草稿 JSON 往返保持。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1644` 仅从 `FieldDef.model_fields_set` 推断 `has_default`。最小探针中，`FieldDef(key="payload", type="json")` 首次分析 `has_default=false`，但 `WorkflowDefinition.model_validate(definition.model_dump(mode="json"))` 后变成 `true/default=null`；而未声明 default 与显式 `default=None` 两份定义的正常 JSON dump 完全相同。spec §3.2 明确要求 `has_default` 区分无默认值和 JSON null，§3.1/§3.3 又要求规范化完整草稿及往返；当前测试只测手工构造的显式 null，无法保证实际 prepare/execute/UI 数据。必须在冻结接口允许的序列化/输入边界保留声明存在性并补真实 DTO/definition roundtrip 回归，不能把丢失后的 None 一律声称为显式默认值。若认为冻结 DSL/已有快照无法满足，需控制器明确裁决契约/兼容边界，不能默默放宽此要求。

2. **I2 — Misunderstood：`output.<key>` 来源发现依赖未同步的客户端 outputs。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1745` 先用原草稿的 `effective_outputs(item)` 决定 `needed`，之后才选择性 `_prepare_subworkflows`。当 terminal 子流的草稿 outputs 为空，但已 pin 快照实际声明 `value`，所选 Python 合法引用 `output.value` 被报 `OUTPUT_KEY_UNPROJECTED`；仅把这个来源节点的 outputs 手工同步成快照声明，同一图同一 pin 就通过。探针图 `source -> emit`、`source -> END`，emit 输出为 result，child 输出 value，存在唯一合法上游投影。违反 spec §4 的有效来源契约同步及 §3.3 原合法路径可绑定；来源发现应基于相关原始 terminal/pin 事实，不能依赖可能过时的待同步 outputs。修复同时需要覆盖遗漏来源导致漏判多提供者歧义的情况，且不能因此要求执行来源节点或加载全部无关子流。

3. **I3 — Extra / Misunderstood：整个无向连通分量被当成必要作用域，仍会阻断无关后继草稿结构。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1591`、`:1762` 将全部相连边闭包交给 topology，并将所有 facts.issues 直接作为目标错误。已确认：`before -> emit -> after` 中 emit 仅引用 `nodes.before.outputs.value` 时通过；只增加 `after -> missing` 后拒绝，定位 `definition/edges/2/target`。该边在所选节点之后，不改变 before 必定已产生、body 归属或环入口，不能据此认定当前引用无法证明。spec §4 要求必要原拓扑骨架；结构非法只有确实影响相关合法性证明时才阻断。需要让共享纯拓扑适配能够证明此类相关事实并忽略无关缺陷，同时保留所有影响分支/保证产生/环/body 的原事实；不能用删边补链或整流校验后筛错修复。

4. **I4 — Missing：所选节点 key 的冻结结构规则未复用。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1721` 找到节点后只检查 type，后续也不调用相关 `_check_node_keys`。DSL 的 Node.key 是普通 str，模型解析只检查节点唯一性，因此经过完整 `WorkflowDefinition.model_validate` 的所选 `key="Bad-Key"` 仍可返回 report.ok=true。CONTRACT §4.1 明定 key 必须符合 `NODE_KEY_RE`，§4.5/spec §4 要共享所选结构规则，原实现已有 `NODE_KEY_INVALID`（同文件 `:572`）。请复用对应必要结构检查并保留原始 `definition/nodes/<index>/key` 定位；不应留给宿主另写一套规则或运行期处理。


## QUALITY I5 (verbatim)

5. **I5（本席新增）：已被 DTO 接受的深层有限 JSON 默认值让纯目标分析直接崩溃。** `app/workflow/validation.py:1750` → `:343`，并参见 `app/schemas/workflow_debug.py:63` 和 `tests/unit/workflow/test_node_debug_validation.py:448`。唯一新探针构造 600 层 JSON list 作为 optional json workflow input 的 default；与 JSON 解码后同形的请求字典经真实 `DebugPrepareRequest.model_validate` 成功，`_is_finite_json(default)=true`，但 `_analyze_debug_target` 在全草稿 `model_copy(deep=True)` 边界抛出 **RecursionError**，没有返回 `ValidationReport`。默认值由 FieldDef 的 Any 承载，因此 binding DTO 的 JsonValue 递归限制并不保护这一通路。草稿只含一个正常 Python identity 节点，数据本身有限、无循环、无网络；不能将它归为执行器/投影的未来问题。现有名为 deep_values_do_not_crash 的测试实际上仅提交循环 list，未覆盖有限的深层默认值。

   应使目标适配在所有副本/默认/VarPool 边界对已接受的 JSON 有明确、可定位的处理：优先使用栈安全的隔离操作；若按实际序列化能力拒绝过深数据，需在定义/默认及请求边界一致返回结构化执行前问题，不能让 RecursionError 泄漏成协议 500，也不能只增加 binding 的检查。补 DTO→target 的有限深层 default 回归；必要时明确宿主 hash/DTO roundtrip 的交接边界。这不是 Critical：已证明的是管理员输入导致一次准备失败，没有证据表明越权、执行节点或进程数据损坏。

