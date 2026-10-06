### Finding Verdicts

- **原 SPEC I1 — 同步调用异常返回跨过总期限时被归类为 EXECUTION_FAILED** — **ADDRESSED**。`app/workflow/rules.py:35` 在 `_deadline_scope` 的有效 deadline 尚未 reset 时处理异常：仅在存在调试 observer 时调用既有 `_check_deadline`，捕获其期限异常以保留事实，然后 bare raise 原异常，最后配对 reset。较短 child 的期限在其自身 scope 内被观察，不再等到恢复较长 root deadline 后判断。`tests/unit/workflow/test_single_node_isolation.py:221`、`:253` 把原错误断言改为到期 TIMEOUT，保留 Event 控制同步调用真实返回、未到期 EXECUTION_FAILED、原业务诊断和下一请求/context 恢复；`:282`、`:302` 覆盖实际编译短 child 的早/晚异常且后续节点零调用。因此满足冻结 spec §5.1 `spec-p6-02-single-node-debug.md:186`，没有用错误文本分类或改变异常族。
- **原 SPEC I2 — HTTP 实际解析值只求值、不做纯字段语义预检** — **ADDRESSED**。`app/workflow/nodes/http_node.py:105` 提取正式 `_normalize_request`，共享 `:88` method allowlist 与 `:95` mapping 规范化；正式 `:192` `_resolve_request` 和宿主 `app/services/workflow/node_debug.py:534` 均调用同一纯 helper。后者在 run/NodeDebugExecution 建立前返回安全的 `DEBUG_INPUT_INVALID` report，原 method=BOGUS/空 URL 不再通过。`tests/unit/workflow/test_single_node_execution.py:778` 六个非法值覆盖 method/URL/headers/params/query/null params fallback，断言 execution=None、固定安全定位、不回显值、factory/HTTPNode constructor/start_run/DNS/httpx 零调用；`:813` 五个有效对照与正式 `_resolve_request` 比较默认/别名。满足 spec §4 步骤3 `spec-p6-02-single-node-debug.md:171`；没有把 DNS/SSRF 或远端可达性迁入准备阶段。
- **原 QUALITY I1 — 同步调用超期后抛业务异常会漏掉 TIMEOUT；测试固化了错误行为** — **ADDRESSED**。与 SPEC I1 是同一缺陷，以上根及短 child 证据同时覆盖 QUALITY 原文；额外对应其兼容要求，`tests/unit/workflow/test_single_node_isolation.py:312` 证明 observer=None 的正常正式路径在已过期异常退出时仍抛同一个原异常对象，`:253`/`:302` 保留原业务错误诊断。`rules.py:35` 的 observer 条件使新增观察不会改写无 observer 的旧异常语义；finally token reset 仍在原位置。
- **原 QUALITY I2 — HTTP 已解析字段没有经过正式纯语义校验，确定的输入错误被延后到 run 启动** — **ADDRESSED**。与 SPEC I2 共用上述实际准备回归；`http_node.py:188`、`:202` 保留原 `_check_method`/`_as_mapping` 签名并转发，`:105`–`:124` 保持 POST 缺省、params 缺省/None 才用 query、显式空 params 优先于 query、空 mapping 归 None、body 原值和原 WorkflowValidationError 文案。共享的是纯规则，未复制 allowlist，未构造节点或触发能力。

### New Breakage in the Fix Diff

- **None**。修复只涉及三个产品文件和两个已有测试文件。`rules.py:35` 消费的仅是附加事实检查所抛的 NestedWorkflowError，原异常继续传播；提前已到期的入口检查、正常返回检查和 no-observer 分支不被吞掉。异常事实观察在 child deadline reset 前发生，符合 root/child 期限因果关系。
- 检查：HTTP 提取前后 diff 显示字段条件、取值优先级、mapping 转换和错误类型/文案等价，`http_node.py:192` 仍先使用统一 resolver；正式 execute 的 SSRF/mock/transport/retry 路径未被修复改动。宿主捕获 WorkflowValidationError 后使用固定 inputs 定位，不暴露异常原文。未发现新增 Critical/Important/Minor。

### Out-of-Scope Observations

- 既有 M1 告警保持开放追踪，不计为本次修复新问题：`docs/changelog/workflow-reimp/evidence/p6-02/task-4/fix-round-1/focused-final.log:10` 保留四条真实 React deprecated warning；`unit-final.log` 保留 SQLite ResourceWarning 和最终327 warnings。原报告中的 SDK captured warning/真实平台边界仍成立。没有隐藏警告，也没有借本轮扩展 SDK 迁移。
- Task5 HTTP/只读事务释放/worker 生命周期、Task6 UI、Task7 真实 PG 无持久化验收仍由后续卡负责；本轮只关闭本卡执行准备及期限语义缺陷，不据此宣称完整产品验收。

### Checks and Evidence

- 检查范围：FIX_BASE `e56241f9b661ba9b81ecbf97f50fab8e1b01c465` → HEAD `555ea541a254bbbe6fcc6804734eebc7f48517c3`；按 `subagent-driven-development/re-review-prompt.md` 限定复核原 SPEC/QUALITY 两份 Important section。完整读取 `task-4-fix-code-review.diff` 一次和 `task-4-fix-findings.md`、`task-4-report.md` fix1追加段；未重新生成 git diff，未完整重审未改代码，未派子代理、修改产品/index/HEAD/分支或运行测试。
- 实际读取的失败与修复证据：`task-4/fix-round-1/red-i1.log` 尾段明确根 late exception 和 compiled short-child late exception 两项 failed，3 controls passed；`red-i2-corrected-fixture.log` 尾段明确六项非法字段均因仍返回 execution 而失败、五项有效对照通过；`green-i1-i2.log` 全文为16 passed/48 deselected。初版 HTTP fixture 误用保留 input.query 的历史失败由作者单独说明，未将其当作所需 RED 的替代证据。
- 实际读取最终原始日志：`focused-final.log` 全文239 passed/4 warnings；`unit-final.log` 结果尾段3520 passed/418 deselected/327 warnings；`lint-final.log` all checks passed；`typecheck-final.log` 0 errors/warnings/informations；`compile-final.log` 为空（exit0由命令核验记录确认）；`source-audit-final.log` frozen signatures unchanged、engine-host imports=[]。本座位未重跑已经回答的同源码套件或旧探针。
- 来源和覆盖率：读取 `controller/task4-fix1-evidence-check.json`，其独立核验14份full-manifest命令/14345历史全文来源、六最终门禁同1025当前来源且无来源变化；新增语句36/39=92.3077%（rules7/7、HTTP23/26、host6/6），并非分支覆盖率。已知未覆盖的新 HTTP non-string method 分支与保留 wrapper 不构成本轮原反例仍开放的证据。JSON SHA `7d998e3a11b2e2bc51bf7e173dacea47f6e119a7999a2d8c22e4278e586fdb60`、SQLite SHA `ba9e8829f7907fae9a47929e0d5f326e2339881775ba60708ce679087b295d12` 与报告一致；这里引用控制器已完成的字节核验，没有声称本座位重复计算所有来源。

### Verdict

**Fix round:** **All findings addressed, no new Critical/Important breakage**。原两座位各 I1/I2 已逐项关闭（两项独立缺陷，不重复计四项）；本轮 open Critical/Important findings = **0**。既有 M1 和后续任务边界继续由控制器跟踪。
