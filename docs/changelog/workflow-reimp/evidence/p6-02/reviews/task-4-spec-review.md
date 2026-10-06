### Spec Compliance

- ❌ Issues found — TC-P6-02-04 尚不能关闭：I1 异常返回超期漏记 TIMEOUT；I2 HTTP 实际字段语义错误通过纯执行准备。计数：Critical 0 / Important 2 / Minor 1（告警追踪）。
- 审查范围：BASE `fef80f4035d7920081523b45604ec2c93458e7c8` → HEAD `e56241f9b661ba9b81ecbf97f50fab8e1b01c465`；唯一任务要求为 `task-4-brief.md`，绑定 `global-context.md`、最高 `CONTRACT-v2.md` 和冻结 `spec-p6-02-single-node-debug.md`。完整阅读 1,943 行 `task-4-code-review.diff` 一次，覆盖全部 11 个产品/测试文件；未重生成 diff、未改产品、index、HEAD 或分支。
- ⚠️ Cannot verify from diff：Task5 的真实 HTTP 状态、只读 caller transaction 释放、动态工具事实 admission、worker 断线生命周期，Task6 UI，Task7 PostgreSQL 无写入验收仍未实现；本报告不拿这些未来任务代替 TC04 的纯准备/执行要求。Task4 已有局部 registry 和内存端口证据不能等同于端到端 SQL 无写入证明。
- ⚠️ 离线 tracing 证明真实 SDK/span/usage 接线，不证明部署 Langfuse 平台可见性；未访问外网、真实 LLM 或 PG。完整证据文件的逐字节来源核验与独立新增行覆盖率统计使用控制器既有核验结果，本座位未重复全部散列运算或同源码测试套件。

### Strengths

- `app/workflow/single_node.py:91`、`:138`：局部 `WorkflowRegistry` 和正式 `_create_runtime_node(...).build_runnable().invoke(...)` 执行所选节点，根没有图调度/Answer/整流输出提取；`app/workflow/graph_builder.py:683` 提取共享构造逻辑保留 HTTP 私网策略与审计 inputs。`tests/unit/workflow/test_single_node_execution.py:69` 的真实 sandbox Python fixture 精确符合 brief；`:142` 的 literal binding 不重解析，实际记录只含目标。
- `app/services/workflow/node_debug.py:494`、`:505`、`:516`：hash 双向复核、既有 bindings/context/default 逻辑、真实生成身份与按需 secret 解析；`:536` 用正式消息构造做实际 messages 预检，未构建模型。`:547` 产生的 RunContext 不含原始全量草稿/secret 快照；`:557` 组合独立有界过程与权威业务结果。
- `app/workflow/single_node.py:108`、`:126`：13 个实际 ContextVar token 通过 ExitStack 成对恢复，显式隔离继承的 SSE sink/answer policy、运行栈/active definition、collector、loop、deadline observer。`tests/unit/workflow/test_single_node_isolation.py:158` 用 Barrier 重叠真实 SDK 根，断言零 SSE、trace/span/token、callback 去重和 metadata/configurable；`:220` 用 Event 证明同步调用真实返回后才结束及下一请求复位（失败原因的错误断言见 I1）。
- `app/workflow/registry.py:293`、`:679`：single_node 模式无 legacy collector、execution_logs 或完整 YAML snapshot；正常模式保留既有路径。`tests/unit/workflow/test_single_node_execution.py:412` 与 `:597` 覆盖实际编译 child loop/parallel/fanout、同子流两版本、根计一层与子数据隔离；`:634` 证明 child 无 root history/index/mock channels。局部 selected-version 作用域不向全局 registry 发布定义。
- `app/workflow/nodes/base.py:162`、`app/workflow/_audit.py:151`：无 sink 时不构造危险终态事件 payload，真实 recorder.finish 仍执行，保留正式输出闸门。`tests/unit/workflow/test_single_node_isolation.py:74` 用实际编译 child loop 验证危险 `__str__` 未触发；`tests/unit/workflow/test_single_node_execution.py:204`、`:251`、`:485`、`:719`、`:731` 分别验证 mismatch 诊断、独立预算、snapshot 故障、非有限/巨大/循环对象不改权威终态。
- `app/workflow/nodes/react_node.py:132`–`:138`：将原 `max_iterations * 2` 上限放到真实 agent.invoke config，修复实际安装 SDK 不接收 constructor kwarg；沿用正式 factory、callback config 与工具接口。`tests/unit/workflow/test_single_node_execution.py:276`、`:507` 使用真实 prebuilt agent + fake BaseChatModel/StructuredTool，证实 1/2/3 上限及 inherited callback。该局部扩展对五正式类型实际可执行是必要的；没有擅自扩展公共口径为精确业务迭代次数。

### Issues

#### Critical (Must Fix)

- 无。

#### Important (Should Fix)

- **I1 — 同步调用异常返回跨过总期限时被归类为 EXECUTION_FAILED。** `app/workflow/single_node.py:128`、`:142`、`:161`；`app/workflow/rules.py:27`–`:42`；`tests/unit/workflow/test_single_node_isolation.py:250`。冻结 spec §5.1（`spec-p6-02-single-node-debug.md:186`）要求“实际返回超期时根 failed/TIMEOUT”，§4 步骤7 要求节点返回后复核 deadline。当前 `_deadline_scope` 只在 yield 正常返回后 `_check_deadline()`；业务异常会直接进入 finally reset，外层 catch 又不检查期限，observer 因而没有事实，最终错误归类。已有同源码用例显式令 2 秒预算从 clock=10 跨到13 后释放 fake model，再令它抛 RuntimeError，且在 `:250` 明确期待 `EXECUTION_FAILED`；这不是缺测试，而是测试固化了契约偏差。原始 `focused-final-3.log:14` 的 271 passed 包含该参数化用例，故未重跑。修复方向：在仍持有有效 root/child deadline 的异常返回边界进行事实检查，将实际超期记录给 observer，再复位上下文；可保留原业务异常的诊断内容，不能靠异常文本猜测。既要覆盖超期后抛错，也要保留未超期业务错误/假 TIMEOUT 文本为 EXECUTION_FAILED；较短 child 异常返回也应使用其实际较短期限，不能在 scope 已 reset 后只看 root。

- **I2 — HTTP 实际解析值只求值、不做纯字段语义预检，已知非法输入被留到 run 启动后。** `app/services/workflow/node_debug.py:528`–`:541`；对应正式规则 `app/workflow/nodes/http_node.py:156`–`:181`。spec §3.3 要求输入问题执行前422，§4 步骤3（`spec-p6-02-single-node-debug.md:171`）要求预解析所有实际取值位置、“任一非法值422，无模型/工具/HTTP调用”；brief 指定该纯准备错误 report 必须在 worker/run 启动前映射422。当前解析 loop 成功就允许 HTTP，只有 LLM/react 再做正式消息语义校验。授权窄诊断给合法 `input.method:str` 绑定字面 `BOGUS`，以及合法 `input.url:str` 绑定空串，两者均目标分析通过、纯准备 `report.ok=True`、返回 NodeDebugExecution；formal `_resolve_request` 却必定分别在 `_check_method` 和 non-empty URL 检查抛 WorkflowValidationError，此时 single executor 已 start_run/start_node。证据：`docs/changelog/workflow-reimp/evidence/p6-02/reviews/task-4-spec-probe/raw.log:4`、`:14`，原始 `command.json` exit0（转存定位见 `command-relocated.json` / `relocation.json`）。诊断仅运行实际纯目标分析/准备，factory spy=0、run_started=False，没有启动节点或构建真实能力；后续 formal 拒绝路径由源码直接证明。两例是字符串声明类型正确但 HTTP 字段语义错误；并不是把运行时动态 DNS/SSRF 或远端可达性要求提前穷举。修复方向：提取/复用正式 HTTP request 字段的纯规范化/校验 helper，在实际值准备阶段返回安全定位 issue；保留运行时正式 request/SSRF 闸门，不实例化 HTTP 节点来做预检，不复制规则或提前发 DNS/HTTP 请求。加入 method/空 URL（以及共享字段 helper 可直接覆盖的 mapping shape）纯准备回归，证明无 run/capability 调用。

#### Minor (Nice to Have)

- **M1 — 门禁通过但输出不清洁，告警需继续显式追踪。** `app/workflow/nodes/react_node.py:132`、`docs/changelog/workflow-reimp/evidence/p6-02/task-4/focused-final-3.log:10` 的四条 `LangGraphDeprecatedSinceV10` 来自本次真实 React 路径；未来升级 LangGraph 2 前需迁移评估/回归，不能把当前改用 invoke config 误称消除了弃用问题。`unit-final-2.log:52` 及尾部 `:2132` 还保留 SQLite connection ResourceWarning 和全量327 warnings，触发位置不能证明资源创建方，本座位不据此归咎新增执行器或笼统认定全部无害。既有 EXP 记录 `p6-02-exploration.md:71` 另明确正常 SDK 根的 captured “No active span” 告警。此类已知输出噪声不等同于当前功能失败，仍应保留到整段复核；不建议通过全局 warning suppression 或本卡大规模 API 迁移掩盖。

### Checks and evidence

- 检查：使用 `subagent-driven-development/task-reviewer-prompt.md` 的双 verdict 方法，完整阅读 brief/global-context/handoff/review-context/implementer report；完整读取 `CONTRACT-v2.md`、冻结 P6-02 spec、EXP CLOSED 记录与代码视图。工程 rulings 按实际代码和上位要求评判，没有将控制器许可当成契约豁免。
- Named risk / 实际额外查源：**异常返回 deadline 因果丢失** → `rules.py` diff + `BaseNode.build_runnable` 85–195 的完整被截断函数 + registry `_run_nested` 405–510；**child pin fallback/上下文与日志重引入** → registry `execute_workflow` 230–405、`_selected_versions/_definition_for/_resolve` 540–668；**callback 身份/继承与 trace 替换** → `_callbacks.py` 与 `app/core/workflow_tracing.py`；**context/default/secret 与 binding 重新求值** → validation `_debug_context_state/_validate_debug_values` 2000–2130；**结果投影无法处理非JSON或危险对象** → `debug_projection.py` 完整私有 helper；**HTTP 实际输入未在 admission 拒绝** → `node_debug.py` 未变 `_node_facts` 275–333 + HTTP `_resolve_request/_check_method/_as_mapping` 156–195。没有整库探索；重复查看变更文件仅为 diff 截断函数的完整风险路径和精确定位。
- 现有证据：读取 `focused-final-3.log` 全文（271 passed /4 warnings）、`unit-final-2.log` 首段、warning 定位与覆盖率/结果尾段（3505 passed /418 deselected /327 warnings），以及 `lint-final.log`、`typecheck-final.log`、空且 exit0 的 `compile-final.log`、`source-audit-final.log`。后者给出 frozen signatures unchanged、engine-host imports=[]、新增188/191=98.4293%（语句，非分支）、全app 89.1911%。控制器 `task4-candidate-evidence-check.json` 已核对六门禁同1025当前来源、36执行记录/30016历史来源，另两source-only包装记录无full app manifest，不能混称38次app运行。本座位不重跑这些已回答套件。
- 新窄检查：`task-4-spec-diagnostic-runner.py` 在执行前读取并逐字节匹配原1025来源和其持久全文快照；另保存本次 probe/runner/wrapper/guard 实际字节，合计1029来源，先落 `command.json` 后运行 `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python .../task-4-spec-diagnostic.py`。完整 argv/cwd/env/source manifest、实际exit0/raw保存在同目录 `task-4-spec-diagnostic-evidence/`；未改产品或反复运行探针。该检查只确认 I2 的当前行为，不是修复验证。控制器已逐字节归档到 `docs/changelog/workflow-reimp/evidence/p6-02/reviews/task-4-spec-probe/`，1029来源核验见 `controller/task4-spec-probe-evidence-check.json`，raw SHA-256 `3702769298356560af868c35085567dc5bd87dc7b3df14ee8c2a536617cdf021`；workspace 原始路径仅保留 provenance。

### Assessment

**Task quality:** Needs fixes.

**Reasoning:** 正式 Runnable、局部 registry、精确 pin、上下文复位和独立有界展示的实现方向与证据较扎实，必要共享 helper/React 兼容改动没有扩大冻结接口。I1 和 I2 仍违反本卡明确的超期与执行前输入语义，现有通过数量和高语句覆盖率不能使其放行；修复后需保留原始反例并完成限定复核。
