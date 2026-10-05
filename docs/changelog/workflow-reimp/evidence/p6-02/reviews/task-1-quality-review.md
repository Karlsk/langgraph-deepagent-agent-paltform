## Spec Compliance

- ❌ **Needs fixes：Critical 0 / Important 5 / Minor 0**。Task1 独立 QUALITY 席；BASE `af28a4b3dbd8d74ef82dd93b9df494ee89802611` → HEAD `a50e5f646b5a966864b5f108b1f02bc602cce6f2`。四项已有 SPEC findings 保留 OPEN，新增一项质量问题 I5；不将重复确认的同一问题计为两个 finding。
- `.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-1-spec-review.md:14`：本席核对 I1–I4 的代码后果和该席留存的精确探针结果，同意它们是当前 Task1 的具体缺口；没有重复执行其四项探针。DTO/纯目标适配/五定位码/三内部 dataclass 均在指定文件实现；批准的 builder → outputs_contract 三 helper 提取没有额外业务行为，不构成范围违规或规格豁免。
- ⚠️ Task2 的只读 ID/version/pin/provider/security 事实、Task4 真执行及身份/secret/期限、Task3/5/6/7 的投影/路由/UI/实库无写入不由本 diff 验收，也不计为 Task1 缺失。完整响应的 finite JSON、字节预算和脱敏仍需后续消费者保证；当前 DTO 不是这些保障的实现。

## Strengths

- `app/workflow/validation.py:1075`、`:1780`、`:1930`：完整与目标入口共享 `_node_ref_sites`、原 `_check_ref_site` 和 `_check_value`，保持 ref 类型/作用域及 object 字段校验的单点规则；没有用完整 validator 再筛错。`app/workflow/validation.py:1524` 的三个 dataclass 不依赖宿主 DTO，依赖方向清楚。
- `app/workflow/graph_builder.py:52`、`app/workflow/outputs_contract.py:135`：三引导 helper 原样迁移，builder 导入保留旧名称；提供 diff 与 `interface-audit.json`/SPEC 席 AST 检查一致，14 个原公开函数签名没有改变。该提取避免 validation↔builder 循环，不复制历史/默认值规则。
- `app/workflow/validation.py:1548`、`:1573`、`:1854`：有限 JSON 检查迭代遍历、拒绝循环/非有限数/非 JSON 对象，不调用任意 repr；新 binding/context 错误不回显样例或 exception 文本，写入业务 channel 时隔离副本。`tests/unit/workflow/test_node_debug_validation.py:88`、`:160`、`:231` 使用真实 resolver/VarPool 验证 literal、副本、最短实际路径及 history 文本，未用 mock 断言代替行为。
- `app/workflow/validation.py:1641`、`:1663`、`:1865`、`:1909` 将字段/默认描述、需求归并、context 和 binding 分开，新增约 480 净行虽然较多，但新增职责有可辨认边界；未发现需要阻断的机械重复或为本卡提前搭建执行架构。
- `docs/changelog/workflow-reimp/evidence/p6-02/task-1/runner.py.txt:14`：命令先保存完整内容寻址源字节，再留存真实 argv/exit 和原始合并输出；本席独立核验 19 份命令记录所指 bytes/SHA，green-05 与 final unit/lint/type/compile 各 112 项与候选源码匹配。五轮 RED、历史 warning/lint 失败保留，最终原始日志无 warning；focused 436、unit 3256 passed / 418 deselected，lint/type/compile exit 0。新增行覆盖记录 489/507=96.45%，逐文件≥93.10%，与提供 diff/原 coverage 和 SPEC 席复算记录一致；没有重跑门禁。

## Issues

### Critical (Must Fix)

- 无。

### Important (Should Fix)

1. **I1（继承 SPEC，仍 OPEN）：默认存在性依赖会丢失的 model_fields_set。** `app/workflow/validation.py:1644`：完整草稿普通 JSON dump 往返把未声明 default 与显式 null 合并，下一次分析会将前者标为 `has_default=true/default=null`。这会使 prepare/UI/execute 对同一草稿的描述不同，并影响定义 hash/往返契约。需在冻结接口允许的输入/序列化边界保留声明存在性，补真实 DTO/definition 往返测试；若历史快照已丢信息，须控制器明确兼容裁决，不能默默猜测。

2. **I2（继承 SPEC，仍 OPEN）：output 来源发现早于 pin 契约同步。** `app/workflow/validation.py:1745`、`:1750`：先用客户端 `effective_outputs` 决定加载哪些来源，导致 pinned terminal 子流 outputs 为空/过时的合法 `output.value` 被拒，也可能遗漏第二提供者而漏判歧义。来源识别必须基于相关原 terminal/pin 事实，并同步后再做唯一提供者判断；不得靠前端预先同步，也不能扩张成检查所有无关子流。

3. **I3（继承 SPEC，仍 OPEN）：连通分量范围将无关后继缺陷升级为目标错误。** `app/workflow/validation.py:1591`、`:1762`、`:1764`：即使所选 emit 仅引用确定上游 before，后继 after→missing 也通过整分量 facts.issues 阻断当前合法替身。这使逐节点测试仍依赖无关后续草稿完成。需共享必要原拓扑证明并按事实相关性诊断，保留影响分支/保证产生/环/body 的原骨架；不能删边补链或完整预检后筛错。

4. **I4（继承 SPEC，仍 OPEN）：所选 node key 没有复用结构规则。** `app/workflow/validation.py:1721`、`:1798`：`Node.key` 普通 str 可经完整 DSL 解析接受 `Bad-Key`，目标适配未调用现有 NODE_KEY_RE 检查而放行，随后 HTTP/VarPool/执行身份消费者收到违反冻结规则的 key。复用共享选定结构检查，保留 `NODE_KEY_INVALID` 及 `definition/nodes/<index>/key` 定位，不留给后续宿主复制规则。

5. **I5（本席新增）：已被 DTO 接受的深层有限 JSON 默认值让纯目标分析直接崩溃。** `app/workflow/validation.py:1750` → `:343`，并参见 `app/schemas/workflow_debug.py:63` 和 `tests/unit/workflow/test_node_debug_validation.py:448`。唯一新探针构造 600 层 JSON list 作为 optional json workflow input 的 default；与 JSON 解码后同形的请求字典经真实 `DebugPrepareRequest.model_validate` 成功，`_is_finite_json(default)=true`，但 `_analyze_debug_target` 在全草稿 `model_copy(deep=True)` 边界抛出 **RecursionError**，没有返回 `ValidationReport`。默认值由 FieldDef 的 Any 承载，因此 binding DTO 的 JsonValue 递归限制并不保护这一通路。草稿只含一个正常 Python identity 节点，数据本身有限、无循环、无网络；不能将它归为执行器/投影的未来问题。现有名为 deep_values_do_not_crash 的测试实际上仅提交循环 list，未覆盖有限的深层默认值。

   应使目标适配在所有副本/默认/VarPool 边界对已接受的 JSON 有明确、可定位的处理：优先使用栈安全的隔离操作；若按实际序列化能力拒绝过深数据，需在定义/默认及请求边界一致返回结构化执行前问题，不能让 RecursionError 泄漏成协议 500，也不能只增加 binding 的检查。补 DTO→target 的有限深层 default 回归；必要时明确宿主 hash/DTO roundtrip 的交接边界。这不是 Critical：已证明的是管理员输入导致一次准备失败，没有证据表明越权、执行节点或进程数据损坏。

### Minor (Nice to Have)

- 无。覆盖数字较高和现有模块较大本身不构成 finding；I1–I5 的行为反例才是阻断理由。

## Checks and Evidence

- 提供的 review package 分两遍处理：八个实质产品/测试变更；runner、命令/coverage/报告及存档清单。大量重复源码按 manifest 与真实 bytes/SHA 验证，未作为新实现重复审查；未重新导出 git range，也未改变 source/index/HEAD 或运行 full suite。
- diff 外具名检查仅三类：深默认值风险查看 DSL `FieldDef.default: Any`（`app/workflow/dsl.py:41`）和原 `_check_value/_check_fields` 的 copy 行为（`app/workflow/outputs_contract.py:25`）；所选结构遗漏查看既有 `_check_node_keys`（`app/workflow/validation.py:572`）；topology hunk 在函数内截断，因此补读 `app/workflow/topology.py:488` 起的 `_analyze_topology` 剩余 body，核对原 entry/guaranteed_before 事实未被补图。没有广泛扫描消费者或其他任务实现。
- 一次新离线纯探针：`env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python /Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-1-quality-review-check.py`，exit 0；结果为 request_dto_accepted=true、finite_default=true、returned_report=false、exception_type=RecursionError。未导入 app.main、执行节点、访问 DB/外网/LLM 或下载依赖。
- 精确脚本、runner、argv/环境/源码 manifest/wrapper/guard hash、19 份存档检查和原始合并 stdout/stderr 分别保存于同 workspace 的 `task-1-quality-review-check.py`、`task-1-quality-review-check-runner.py`、`task-1-quality-review-check.command.json`、`task-1-quality-review-check.log`；外层 `.venv/bin/python ...task-1-quality-review-check-runner.py` 的实际 tool argv/exit/output 保存于 `task-1-quality-review-check-runner.command.json`。未将摘要伪造为 full raw stdout，也未覆盖此前证据。

## Assessment

**Task quality：Needs fixes。** 共享规则、依赖分离和 literal/copy 的主体方向良好，既有验证证据可靠；四项规格行为缺口及一次可复现的未处理深 JSON 异常仍会破坏准备/执行前校验。先修复 I1–I5 并限定复核，再进入 Task2；本席不关闭产品 DoD。
