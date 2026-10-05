Needs fixes — Critical 0 / Important 4 / Minor 0

Task1 SPEC 独立复核；BASE `af28a4b3dbd8d74ef82dd93b9df494ee89802611` → HEAD `a50e5f646b5a966864b5f108b1f02bc602cce6f2`。质量复核另席进行；本报告不关闭 Task2–7 或产品 DoD。

已满足的主要项：

- `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/schemas/workflow_debug.py:10`：13 个指定 DTO 齐备，组件 extra=forbid，binding value 必须存在；显式 null、严格标量及 context presence 有相应边界，definition 复用原 DSL。
- `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1069`、`:1780`、`:1900`：目标适配共享原 `_node_ref_sites` / `_check_ref_site`、字段检查及 VarPool；literal 值不重新送入 resolver，最短实际 binding 路径、冲突与 host/config/generated/context 来源隔离符合任务方向。
- `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:342`、`:1801`：显式节点来源的子流只同步声明，所选子流沿既有嵌套校验完整检查实际闭包；纯适配没有实例化能力或执行节点。
- `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/graph_builder.py:52`、`/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/outputs_contract.py:135`：批准的三个 helper 提取经独立 AST 比对完全相同，旧 builder 导出仍保留。14 个既有模块级公开函数参数与返回注解未改；公共端口/模型不在修改范围。

Important findings：

1. **I1 — Missing：默认值存在性不能跨完整草稿 JSON 往返保持。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1644` 仅从 `FieldDef.model_fields_set` 推断 `has_default`。最小探针中，`FieldDef(key="payload", type="json")` 首次分析 `has_default=false`，但 `WorkflowDefinition.model_validate(definition.model_dump(mode="json"))` 后变成 `true/default=null`；而未声明 default 与显式 `default=None` 两份定义的正常 JSON dump 完全相同。spec §3.2 明确要求 `has_default` 区分无默认值和 JSON null，§3.1/§3.3 又要求规范化完整草稿及往返；当前测试只测手工构造的显式 null，无法保证实际 prepare/execute/UI 数据。必须在冻结接口允许的序列化/输入边界保留声明存在性并补真实 DTO/definition roundtrip 回归，不能把丢失后的 None 一律声称为显式默认值。若认为冻结 DSL/已有快照无法满足，需控制器明确裁决契约/兼容边界，不能默默放宽此要求。

2. **I2 — Misunderstood：`output.<key>` 来源发现依赖未同步的客户端 outputs。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1745` 先用原草稿的 `effective_outputs(item)` 决定 `needed`，之后才选择性 `_prepare_subworkflows`。当 terminal 子流的草稿 outputs 为空，但已 pin 快照实际声明 `value`，所选 Python 合法引用 `output.value` 被报 `OUTPUT_KEY_UNPROJECTED`；仅把这个来源节点的 outputs 手工同步成快照声明，同一图同一 pin 就通过。探针图 `source -> emit`、`source -> END`，emit 输出为 result，child 输出 value，存在唯一合法上游投影。违反 spec §4 的有效来源契约同步及 §3.3 原合法路径可绑定；来源发现应基于相关原始 terminal/pin 事实，不能依赖可能过时的待同步 outputs。修复同时需要覆盖遗漏来源导致漏判多提供者歧义的情况，且不能因此要求执行来源节点或加载全部无关子流。

3. **I3 — Extra / Misunderstood：整个无向连通分量被当成必要作用域，仍会阻断无关后继草稿结构。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1591`、`:1762` 将全部相连边闭包交给 topology，并将所有 facts.issues 直接作为目标错误。已确认：`before -> emit -> after` 中 emit 仅引用 `nodes.before.outputs.value` 时通过；只增加 `after -> missing` 后拒绝，定位 `definition/edges/2/target`。该边在所选节点之后，不改变 before 必定已产生、body 归属或环入口，不能据此认定当前引用无法证明。spec §4 要求必要原拓扑骨架；结构非法只有确实影响相关合法性证明时才阻断。需要让共享纯拓扑适配能够证明此类相关事实并忽略无关缺陷，同时保留所有影响分支/保证产生/环/body 的原事实；不能用删边补链或整流校验后筛错修复。

4. **I4 — Missing：所选节点 key 的冻结结构规则未复用。** `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/app/workflow/validation.py:1721` 找到节点后只检查 type，后续也不调用相关 `_check_node_keys`。DSL 的 Node.key 是普通 str，模型解析只检查节点唯一性，因此经过完整 `WorkflowDefinition.model_validate` 的所选 `key="Bad-Key"` 仍可返回 report.ok=true。CONTRACT §4.1 明定 key 必须符合 `NODE_KEY_RE`，§4.5/spec §4 要共享所选结构规则，原实现已有 `NODE_KEY_INVALID`（同文件 `:572`）。请复用对应必要结构检查并保留原始 `definition/nodes/<index>/key` 定位；不应留给宿主另写一套规则或运行期处理。

检查与证据：

- 阅读提供的 review package，分实质八个产品/测试文件、runner/报告/清单两遍处理；大量重复历史源只按 manifest 与实际 bytes/SHA 验证，不作为新实现重复审查。未重新导出 git range，未修改产品代码/index/HEAD。
- 独立验证 19 份命令记录全部已存 source bytes/SHA；green-05 与 final unit/lint/type/compile 五份各 112 项源码均与当前候选一致。读取原始 RED 五轮失败、最终日志；focused 436、unit 3256 passed / 418 deselected，lint/type/compile exit 0，最终无 warnings。历史 RED/GREEN/lint 失败和 warning 保留且已说明，未将历史日志改为通过。
- 独立使用提供 diff 与 coverage JSON 复算新增可执行行 `489/507 = 96.45%`，逐文件分母/分子与报告一致；原 helper AST/14 个公开函数签名比对通过。记录：`/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-1-spec-review-check-static.command.json`，其中保留 exec_command 原样结果与 argv；脚本同名前缀 `.py`。
- 仅一次具名疑点探针，真实 argv 为 `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python /Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-1-spec-review-check.py`，exit 0，四项结果见原始合并 stdout/stderr `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-1-spec-review-check.log`。`.command.json` 保存脚本/guard/wrapper SHA、完整源 manifest 和实际命令；runner 为 `task-1-spec-review-check-runner.py`，由 `.venv/bin/python` 执行，exit 0。没有重跑任何测试套件、app.main、DB、外网、LLM 或下载。
- diff 外具名检查：I1 查看 `dsl.FieldDef` 的默认值及模型字段/序列化规则；I2 查看原 `_terminal_nodes/_check_typed_root` 的投影和可见性关系；I3 查看 topology 剩余函数体的原 entry/guaranteed_before 推导；I4 查看 DSL 节点唯一性解析与既有 `_check_node_keys`；实际子闭包完整性查看原 `check_nesting`，默认/whole-object 一致性查看原 `_check_value/_check_fields`。这些为限定风险检查，没有泛查仓库。

⚠ 跨任务/不由本 diff 单独验收：

- Task2 的 ID/base_version/hash、正式配置模型/安全/provider/tool 事实装配和安全定位；Task4 的实际原表达式预解析、真实生成身份/secret 注入及 Runnable 执行；Task3/5/6/7 的记录容量、API 生命周期/UI/实库无写入仍待实施，不计为 Task1 缺失。I1 的完整 HTTP/快照往返、I2 的只读事实装配必须由控制器明确交接后续消费者。
- unchanged 原 ref checker 对 meta 的开放读取及 output 投影语义按现有规则复用，本席没有扩大为全分支规范审计；全链路 public/dataclass/依赖与旧入口兼容仍须 Task7 完整验收。

Task1 SPEC verdict：Needs fixes。四项均为具体规格行为缺口，已有高覆盖率与通过日志不覆盖上述反例。
