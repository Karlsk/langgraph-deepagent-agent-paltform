# Spec Compliance

- ✅ **Task 5 spec compliant；Task quality: Approved（非阻塞 Minor 保留）**。独立范围为 TC-P6-02-05，BASE `1c030357231ad08b49d0ce0dfe342e6e6b9fbe52` → HEAD `2c12a69e344b14df06d67deefea0847dbc2d57b3`；不是整分支终审。Critical 0 / Important 0 / Minor 3。
- 本席依据原 task-5-brief、global-context、handoff，以及 spec-p6-02 §3–5/TC-05、CONTRACT-v2 §1 P6-02、§2–3、§4.16/§5 定向增补判断；工程裁决和实施报告仅提供背景，不作为正确性证据。
- `app/workflow/api.py:1683`、`:1696` 分别新增 async prepare/execute，复用管理员依赖，独立 limiter 键；`app/core/config.py:215` 和 `:336` 附近新增正整数限额与默认限流，不修改旧入口签名。`tests/unit/workflow/test_api_node_debug.py:162`、`:177` 覆盖两入口 401/403、独立 20 次计数及第 21 次 429，观察 node/recorder/SQL 零调用。
- `app/workflow/api.py:1497` 累积实际 bytes，在 JSON codec 前拒绝越界；`:1607` 使用单点 DTO。`tests/unit/workflow/test_api_node_debug.py:246`、`:272`、`:349` 分别证明双分块 129/128、UTF-8 127/128/129、无/伪 Content-Length 与实际路由 decode 前 413。DTO strictness、身份/hash/pin/缺值/安全/provider 前置拒绝由 `:193` 及相关既有 focused tests 覆盖；错误投影 `api.py:1517` 不采用原异常内容。
- `app/api/v1/agent_assets_common.py:38` 仅返回绑定现有 engine、autoflush=False 的 Session factory；未创建 engine 或修改原 get_db_session。`app/workflow/api.py:1551` 在单次 threadpool 调用中持有 owning Session，组装、纯 prepare、root literal tool facts 和 root URL policy 都在该 with 内；`:1661` 位于 with 返回且 report.ok 之后才 submit。`test_api_node_debug.py:90` 在真实 sandbox 调用前观察 checked_out=0；`:522` 观察 SELECT 异常后连接归还。此结论来自具体所有权与观察点，不来自“批准了 DI 方案”。
- `app/workflow/api.py:1471` clone NodeDeps，显式清除 recorder/event_sink/workflow_runner，复制 callback list 并保留宿主 factory/resolver；`:1579` 直接使用 execution 的已解析 literal tools，`:1591` 直接将 literal URL 交给正式安全函数，未二次 resolver。`test_api_node_debug.py:409`、`:434`、`:472`、`:537`、`:559` 覆盖 expression-looking 工具/URL、依赖隔离、私网/协议拒绝、继承持久化端口 trap、mock 正式豁免。
- `app/services/workflow/node_debug.py:621` 仅持 live Task set，submit→to_thread 一次，wait→shield；done callback 才丢弃引用并取走未观察异常。`tests/unit/workflow/test_node_debug_lifecycle.py:26`、`:66` 等待真实同步 action 开始，分别使 waiter/request task 取消或 ASGI send 抛 OSError，再释放同步线程并观察结束/集合归零。不是仅观察 waiter 完成。直接取消执行 Task/进程关闭不由本入口触发，进程退出也不是冻结契约的恢复承诺。
- `app/workflow/api.py:1675` 完整 DTO codec 生成统一信封；`test_api_node_debug.py:302` 实际运行 failed、soft timeout、超限和 NaN 省略，200 保留 data.status；`:332` 强制 model_dump 失败，固定安全 500 且 node 只运行一次。没有新增历史、SSE、Valkey、DB recorder 或 checkpoint 路径。
- 文件逐项核对：brief 所列 api/config/node_debug 与两个新测试均存在对应 diff；额外 common-DI 文件只增加 factory accessor，属最小宿主接缝，无扩展业务能力、公开冻结口或数据表变更。新 API 约 245 行分为 DI、限额/读取、错误投影、fact assembly、请求编排与两个薄路由；worker 约 25 行、测试 573/141 行，未形成需要阻塞的职责混杂或重复执行实现。

# CannotVerify

- ⚠️ `app/workflow/api.py:1561` 的真实 PostgreSQL REPEATABLE READ/READ ONLY SQL、并发事实一致性，以及所有定义/版本/引用/审计/chat/checkpoint 表前后无写入，不能由本卡 SQLite API harness 证明；Task 7 应提供隔离 PG 证据。不是 Task 5 Missing。
- ⚠️ `app/workflow/api.py:1675` 返回预算/DTO 的前端消费、预算加 15 秒、关闭 401 自动重放、迟到错误/成功失效、组件内存状态属于 Task 6/7，当前 diff 无 UI，不能宣布产品链完成。
- ⚠️ 本卡 DI 复制 callbacks 且调用既有 executor；真实 Langfuse 平台展示、外部模型/HTTP 可达性、生产 SLO 未验证，也未访问这些服务。冻结配置与离线兼容验证不能替代线上可见性证明。
- ⚠️ 11 个冻结文件字节一致与门禁同源采用 controller 的独立证书 `docs/changelog/workflow-reimp/evidence/p6-02/controller/task5-candidate-evidence-check.json`；本席未重算 Git 或重跑门禁。Task 1–4 内部全面正确性、最终七维/全产品验收不由本席重新授予。

# Strengths

- `app/workflow/api.py:1561`/`:1661` 将事实事务的真实退出置于业务执行之前，且 API harness 同时观察 Session.in_transaction 和池 checkout，强于仅 mock close 或声称局部 reader 已关闭。
- `app/services/workflow/node_debug.py:630`/`:643` 的生命周期机制小而完整；`test_node_debug_lifecycle.py:117` 起实际 ASGI 请求，取消与 send failure 两条传输路径均测成功/业务异常，真实线程放行前 active set 仍为 1，结束后为 0。
- `test_api_node_debug.py:357`/`:369` 在 prepare 后删除当前 root/禁用 provider，确保同 hash 不绕过事实刷新；宿主假 factory 也观察只调用一次。
- `app/workflow/api.py:1517` 固定错误消息、受约束 locator 与 `:1675` 的完整 DTO codec，避免回显 raw exception/value 和破坏 FieldDef absence/null；serializer fault test 验证业务完成后不重试。
- `test_api_node_debug.py:498` 冷导入断言与 `:537` 持久化/event/global-registry trap 能发现实际装配旁路；没有为了通过新功能而删掉旧 API layering guard。
- 同源原始证据保留真实 RED、harness 失败和最终有效门禁。最终 `focused-final-4.log:22` 为 819 passed/4 warnings，`unit-final-2.log:1981` 为 3588 passed/418 deselected/329 warnings；Ruff 全通过，Pyright 0 errors/0 warnings，compile exit 0。独立 controller 证书确认新增语句 139/142=97.8873%，不是把函数/旧源码覆盖率混用为本次覆盖率。

# Issues

## Critical (Must Fix)

无。

## Important (Should Fix)

无。

## Minor (Nice to Have)

1. **全量 SQLite ResourceWarning 仍需归因，不能把当前告警触发位置当作分配来源。** `docs/changelog/workflow-reimp/evidence/p6-02/task-5/unit-final-2.log:53` 至 `:1964` 有 325 条 `ResourceWarning: unclosed database`；其中大量报在 AST/typing/SQLAlchemy 等 GC 触发位置。影响是全量输出噪声和未闭合的测试资源所有权疑点，后续连接泄漏可能被淹没。现有 `test_api_node_debug.py:113` 明确 dispose engine、`:90`/`:522` 证明本卡连接归还；focused-final-4 无这类告警，故没有证据将 325 条归因于本卡或升级为 Task 5 阻塞。建议在后续获授权的告警归因工作中以 allocation traceback 定位具体 fixture，补足 close/dispose；保留原始日志，不全局过滤。不能称所有告警均已确认“历史无害”。
2. **正式 React 构造器弃用告警需进入依赖升级跟踪。** `docs/changelog/workflow-reimp/evidence/p6-02/task-5/focused-final-4.log:18` 和 `unit-final-2.log:1973` 明确指向未变更的 `app/workflow/nodes/react_node.py:132`：create_react_agent 在未来 V2 移除。本卡四次真实 React 离线测试触发同一告警；影响为后续升级兼容风险，目前安装版本仍工作，不构成本卡新实现失败。建议独立升级任务按正式输出/tracing/tool 语义迁移并保留回归，不能在本卡无依据地顺便替换节点实现或屏蔽告警。
3. **容量 helper 测试的零调用断言是常量自证。** `tests/unit/workflow/test_api_node_debug.py:260` 定义 `node_calls=0`，`:266` 再断言 0，没有接上任何调用点。该 snippet 来自原 brief，但不能算作 node 零执行的有效证据。影响限于单条断言证据质量：同一测试确实断言真实 413，且 `:349` 实际路由用 calls/recorders/sql 覆盖了所需零执行，因此不是“整个测试什么都没断言”，也不是遗漏契约。建议移除无效计数并明确零执行由路由测试负责，或连接真实 spy；不必新增重复套件。

# Assessment

**Task quality: Approved。SpecCompliance: ✅，附上述 CannotVerify。** 当前 diff 在 admission、事务所有权、literal 能力校验、执行生命周期和响应故障方面满足 Task 5；没有发现必须修复后才能信任本卡的缺陷。三项 Minor 不取消 Task 6/7 与整段验收的后续门禁，也不将 warnings 归零。

# Actual checks / probes

- 按指定 reviewer prompt 工作；只读产品/测试/index/HEAD，未派子代理、未读取另一席报告、未改 closing docs。唯一写入为本报告。
- 读取指定六文件 diff 一次；工具首次大输出截断了 API/test 中段，随后只补读该 diff 的缺失区段和少量断言上下文。未重新读取任何 changed source 文件、未重新生成 Git diff；为行号引用用 stdlib 解析同一 diff 的 hunk 新行号，没有导入应用。
- 具名风险 **新 root HTTP admission 可能绕过正式 host allowlist/私网策略**：一次聚焦读取未变更 `app/workflow/security.py:32` 的 validate_http_url；确认 scheme/hostname、按 feature 的 DNS/IP 检查以及 `:82` host allowlist 均由同一正式函数执行。新调用未另传或替换 host policy；未访问网络。最初定位包含一个不存在的 http_security.py，随后明确使用实际 security.py；未泛搜业务代码。
- 具名风险 **新 async 管理员 DI 可能新增请求存活 Session 跨越节点执行**：一次聚焦读取 `app/workflow/auth.py:16` 与 `app/api/v1/auth.py:101` 的现有依赖链；新入口复用现有认证函数，没有新增 yield Session 到 worker。get_current_user 内部数据库服务所有权不是该 diff 新增内容，未扩大搜查或将此聚焦阅读等同实库证明。
- 读取 controller 已核验的 candidate certificate 及最终 raw logs；对 unit-final-2.log 用纯文本统计，确认 325 条 SQLite ResourceWarning + 4 条 LangGraph 弃用告警=329。没有新 pytest/探针、无环境重建、无真实网络/LLM/PG，因此无需新增 argv/env/guard/source 探针包。先前全部失败/harness 历史保留为历史，最终结论只采用 final-4/final-2 同源码门禁，不用早期通过覆盖后续变动。
