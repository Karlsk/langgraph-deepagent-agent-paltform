### Spec Compliance

- ❌ **Issues found**：TC-P6-02-04 尚需修复 I1、I2。独立质量座位结论为 **Critical 0 / Important 2 / Minor 1**；与先行 SPEC 座位的两项 Important 同根因，不应合并计数为四项。
- 审查范围：BASE `fef80f4035d7920081523b45604ec2c93458e7c8` → HEAD `e56241f9b661ba9b81ecbf97f50fab8e1b01c465`。首先读取 task-4-brief.md，结合 global-context/handoff/review-context/report、最高 CONTRACT-v2 和冻结 P6-02 spec；完整顺序阅读 1,943 行 task-4-code-review.diff 一次，覆盖 11 个产品/测试文件。没有重生成 diff、调用 git、修改产品/index/HEAD/分支或派子代理；仅写本审查报告。
- ⚠️ **Cannot verify from diff**：Task5 的 caller Session/事务实际释放、动态 React 工具事实查询与 HTTP/worker/断线生命周期；Task6 UI；Task7 PostgreSQL 无持久化和最终七维验收。`node_debug.py:545` 保存的 literal tools 只是供 Task5 使用的私有接缝，当前不能当成完整 admission。当前已能独立评判的纯准备 I2 也不能转移为 Task5 才修。
- ⚠️ **Cannot verify from diff**：真实部署 Langfuse 平台可见性、真实模型/HTTP 服务表现、生产负载/SLO；`test_single_node_isolation.py:158` 的真实离线 SDK 证据只证明本地 callback/span/token 接线。

### Strengths

- `app/workflow/single_node.py:91`、`:128`、`:138`：每次创建局部 registry、新节点并运行正式 Runnable；不编译根图或手写第二份 execute。`graph_builder.py:683` 的共同工厂保留 HTTP 私网开关和 audit inputs，`:691` 统一实际 UUID/时间身份。工程扩展有明确复用价值、没有修改公共接口；根执行器新增 162 行，状态/上下文/结果职责仍可直接理解。
- `app/workflow/single_node.py:74`、`:108`：token 设置后立即登记 ExitStack reset，明确清空继承的 SSE sink、Answer policy、loop/collector/deadline 等十三个上下文；`registry.py:556` 的 selected scope 另成对 reset。root stack 从一层开始，`registry.py:585` 的 scoped definition lookup 不回退 global/latest。`test_single_node_isolation.py:158` 实际重叠两个根、确认零事件并恢复进入前对象身份，足以支持请求隔离设计。
- `app/services/workflow/node_debug.py:494`、`:505`、`:516`、`:547`：既有 bindings/context 与实际 hash 再核对、正式 state 默认与按需 secrets、真实预分配身份、session-free RunContext；`validation.py:2021` 的上下文规则不会给客户端覆盖 run/trace。`test_single_node_execution.py:142` 实际 literal ref/template 进入 Python 后仍是字面量，`:634` 的真实 child bootstrap 无根 history/index/mock 继承。
- `app/workflow/registry.py:293`、`:383`、`:679`：只在 single_node 模式关闭 legacy logs/full YAML snapshot，正常模式保留既有路径；`test_single_node_execution.py:412` 实际串/并行 child loop、两版本、第三层调用与日志/YAML spy，`:597` 实际 fanout/join 及双 pin，验证强于仅 mock registry 返回值。
- `app/workflow/nodes/base.py:162` 与 `app/workflow/_audit.py:151`：无 sink 时跳过终态事件的任意对象 stringification，recorder.finish 仍无条件走真实模板。它们是同一风险在普通节点/loop 的两个必要边界，未构成业务逻辑复制；`test_single_node_isolation.py:74` 的实际 child loop 和危险 `__str__` 验证了必要性。
- `app/services/workflow/node_debug.py:578`、`:588`：执行结果与过程 snapshot 分开处理，snapshot 故障不替换权威终态；输出和诊断共同占一份结果预算，独立于过程预算。`debug_projection.py:57` 只遍历精确 JSON builtin，预算/循环/非有限对象检查不调用任意 repr；`test_single_node_execution.py:204`、`:251`、`:485`、`:719`、`:731` 覆盖输出违约、预算不足、snapshot 故障、巨大/NaN/循环原始输出。
- `app/workflow/nodes/react_node.py:132`–`:138`：移除实际 SDK 不支持的构造 kwarg，将原 `max_iterations * 2` 放进实际 invoke config，是必要的兼容修复；没有更改公式、公共签名或冒称精确工具业务轮数。`_callbacks.py:8` 复制父 manager 并按身份合并注入 callback，保留 metadata/configurable；`test_single_node_execution.py:276`、`:507` 使用实际 prebuilt agent、BaseChatModel 和 StructuredTool，而非只改 fake 预期。弃用警告另列 M1。

### Issues

#### Critical (Must Fix)

- 无。

#### Important (Should Fix)

- **I1 — 同步调用超期后抛业务异常会漏掉 TIMEOUT；测试固化了错误行为。** `app/workflow/single_node.py:128`、`:142`、`:161`；`app/workflow/rules.py:27`–`:42`；`tests/unit/workflow/test_single_node_isolation.py:250`。`_deadline_scope` 的退出检查位于 yield 的正常返回路径，异常离开仅 reset；单节点 catch 不在期限有效时补事实检查，Event 因而未设置。已有 Event 测试把时钟 10 推到 13、预算设 2，再释放同步模型并令其异常；fail=True 分支却断言 EXECUTION_FAILED。冻结 spec §5.1（`spec-p6-02-single-node-debug.md:186`）明确实际返回超期应 failed/TIMEOUT，所以这不是覆盖建议，也不因本卡约定 soft deadline 而降为 Minor。较短 child 也存在同源缺口：`registry.py:497` 在 failed result 后抛 NestedWorkflowError，跳过 child scope 的退出检查，再只看较长 root 已无法还原较短期限事实。应在仍持有对应有效 deadline 的异常边界记录实际过期事实，再恢复 token；保留原业务诊断与未超期异常语义，不使用错误文本推断。把该现有断言改为契约预期，并覆盖较短 child 的异常返回；已有成功迟到/未超期“TIMEOUT”字符串测试应继续通过。

- **I2 — HTTP 已解析字段没有经过正式纯语义校验，确定的输入错误被延后到 run 启动。** `app/services/workflow/node_debug.py:528`–`:541`；正式消费者 `app/workflow/nodes/http_node.py:156`–`:192`。纯准备只对所有字段 resolve_value，再对 llm/react build_chat_messages；HTTP 没有对应正式 request 校验。合法声明 str 的 method=`BOGUS` 或 url=`""` 均通过目标/绑定类型检查与 pure preparation，但实际 `_resolve_request` 必定在 method allowlist/nonempty URL 处拒绝。现有持久窄诊断 `docs/changelog/workflow-reimp/evidence/p6-02/reviews/task-4-spec-probe/raw.log:4`、`:14` 已证明两个实际准备结果 execution_created=True/report.ok=True，factory_calls=0/run_started=False；结合正式消费者直接得出启动后的拒绝路径，无需再跑同一探针。spec §4 步骤3（同 spec `:171`）要求实际非法输入执行前422，本卡接口也明确在 worker/run 前返回 ValidationReport。应从正式 HTTP request 解析中提取纯字段规范化/校验 helper 供两边调用，定位失败且不回显提交值；运行期保留 SSRF/真实传输检查。不要复制 allowlist/字段规则、实例化 HTTP 节点预检或提前发 DNS/HTTP；动态远端失败仍是执行失败，与本项不同。增加 method/空 URL/mapping shape 的纯准备行为回归并断言零 run/能力调用。

#### Minor (Nice to Have)

- **M1 — 通过的门禁仍有明确告警噪声，须保留后续追踪。** `app/workflow/nodes/react_node.py:132` 与 `docs/changelog/workflow-reimp/evidence/p6-02/task-4/focused-final-3.log:10`：新增真实 React 覆盖触发四条 LangGraphDeprecatedSinceV10，当前兼容修复没有消除未来 V2 移除风险。`unit-final-2.log:52` 及 `:2132` 保留 SQLite ResourceWarning 和总计327 warnings；GC 触发处不是资源创建证据，不能把这些全部归咎此执行器或全部宣称无害。`docs/changelog/workflow-reimp/p6-02-exploration.md:71` 另记录正常 SDK 根仍有 captured “No active span” warning。本卡不宜通过全局 suppression 或无关 SDK 迁移消除表面噪声；合并既有告警台账，后续按实际分配来源处理。Task1 indexed serializer Minor、Task2 旧 SQLite fixture 问题仍是先前任务跟踪项，不重复计为本卡新缺陷。

### Checks and evidence

- **Named risk：deadline 因异常丢失、节点状态与 root 权威终态分离。** 从一次完整 diff 判定新 scope/observer/catch；补读 diff 截断的 `BaseNode.build_runnable` 前半完整路径 `base.py:93`–`:161`，以及 registry execute/child deadline `registry.py:255`–`:405`、`:430`–`:510`。I1 来源为代码和已通过参数化用例，未新增探针。
- **Named risk：共享 registry 消费者可能恢复最新版本、重引入日志或污染上下文。** 补读 diff 截断的 execute_workflow 生命周期、`registry.py:556`–`:652` 的 selected/definition/resolve。selected 以 registry 身份和精确版本定位；局部缓存只存在请求对象，child 自己运行完整 task，未发现新的 Task4 质量缺陷。
- **Named risk：React invoke 改动丢失 callback 父链或 host 重写预分配 trace。** 一次聚焦读取未变 `_callbacks.py` 与 `app/core/workflow_tracing.py`。继承 manager 的复制与 identity 去重、已有 trace_id 优先以及 SDK enter/exit best-effort 保留；与真实 SDK 重叠测试一致。
- **Named risk：pure prepare 的 HTTP 输入未复用正式字段校验。** 一次读取未变 `http_node.py:151`–`:199`、`node_debug.py:274`–`:334` 的现有 facts；后者仅配置/static URL facts，不能补足替身实际 method/空 URL。读取已持久 probe raw 与 controller/task4-spec-probe-evidence-check.json（1029来源，exit0），没有重复实验。
- **Named risk：生成身份/默认值/secret 与 literal binding 隔离、任意执行输出投影。** 聚焦读取未变 `validation.py:2000`–`:2110`、`outputs_contract.py:142`–`:149`、`debug_projection.py`。context 只输出允许的 history/iteration；默认 helper 是 deepcopy/初始化而非另行整流输入校验；精确 JSON 投影限额不穿透任意对象。未发现额外 Task4 问题。
- **已有门禁**：读取 focused-final-3.log 全文：271 passed /4 warnings；unit-final-2.log 首段/告警及末尾：3505 passed /418 deselected /327 warnings；lint-final、typecheck-final、compile-final、source-audit-final 原始输出。空 compile 日志结合控制器原始 exit0，不把“无输出”单独当通过证据。新增语句覆盖188/191=98.4293%，全app 89.1911%，不是分支覆盖率。
- **证据来源边界**：读取 controller/task4-candidate-evidence-check.json，控制器已验证36个含完整manifest执行记录、30016历史来源、六门禁同1025当前来源、原始JSON/SQLite及新增行口径；另两份source-only包装记录没有full-app manifest，明确分列。本座位没有再次逐字节散列全部23MB包或重跑同源码suite，亦不将控制器核验冒称本座位新实验。报告内源代码结论均通过完整代码视图或上述命名查源独立判断，不以前序 ruling 作为豁免。
- **本座位命令**：只读 cat/sed/rg/wc 和写入本报告；没有运行 app、suite、LLM、外网或PG。没有发现必须追加离线 probe 才能判定的未回答风险。

### Assessment

**Task quality:** Needs fixes.

**Reasoning:** 隔离执行、共享正式构造/守卫、有界展示、真实子图和 SDK 测试总体扎实；工程 rulings 对应的有限改动可接受。但 I1 错误期限分类与其反向测试、I2 确定非法输入跨越纯准备边界，均直接影响本卡明确行为，应修复并限定复核后再关闭 TC04。
