# Spec Compliance

- ✅ **Task 5 Spec compliant（本席可验证范围）**。BASE `1c030357231ad08b49d0ce0dfe342e6e6b9fbe52` → HEAD `2c12a69e344b14df06d67deefea0847dbc2d57b3`，未发现 TC-P6-02-05 的缺失、额外产品功能或错误实现。Critical 0 / Important 0 / Minor 3；Task quality: **Approved**。此结论不关闭 Task 6、Task 7 或完整 P6-02 验收。
- 核对权威：`CONTRACT-v2.md` §1（70–78）、§2/3（156–195）、§4.5（570）、§4.11（912）、§4.12（932–963、1032）、§4.16（1114、1222–1245）、§5（1529）；目标 spec §3–5、§7 TC-05 和 §8，以及 Task 5 brief/global-context/review-context/handoff。工程裁决仅作为意图，不作为正确性证据。

## 逐条核对

| 绑定要求 | 源码与测试证据 | 判断 |
| --- | --- | --- |
| 两管理员 async 路由、独立默认 20/min | `app/workflow/api.py:1681`、`:1694` 使用既有 `require_workflow_admin` 和不同 limiter keys；`app/core/config.py:348` 新增两键；`tests/unit/workflow/test_api_node_debug.py:162`、`:177` 分别覆盖双入口 401/403、各自第 21 次 429 及另一入口不受限 | ✅ |
| 实际 bytes、decode 前上限、不信 Content-Length | `app/workflow/api.py:1497` 在 extend 前累计已收长度加当前 chunk；`:1623` 之后才调用 DTO JSON codec。`test_api_node_debug.py:246`、`:258`、`:272`、`:349` 覆盖两块实际 129 bytes/假短头、无头与 UTF-8 127/128/129、HTTP 413 且无 SQL/节点/recorder | ✅ |
| 五项正整数与默认值 | `app/core/config.py:216` 附近解析五项并拒绝非正/非整数字符串；`app/workflow/api.py:1507` 全部传入 DebugLimits；`test_api_node_debug.py:133`、`:294` 覆盖默认及每项 0/-1/bad。预算 min 继续交由现有准备服务 | ✅ 本卡传递；完整期限机制依赖 Task 4 |
| DTO 单点、结构/hash/身份/pin/缺值/安全错误在执行前拒绝 | `app/workflow/api.py:1624` 使用已有 DebugPrepareRequest/DebugExecuteRequest；`:1567` execute 禁止自动 pin；`:1574` 消费纯执行准备；`:1655` report 不通过则不 submit。`test_api_node_debug.py:193` 覆盖 hash/id/version/unknown/missing/policy/provider/unpin | ✅ |
| 404/503 零执行，hash 相同也重新读事实 | `app/workflow/api.py:1639` 每次进入装配、`:1648`/`:1650` 分别映射固定 404/503；`test_api_node_debug.py:227`、`:357`、`:369` 覆盖不存在节点、故障工厂、根删除和 provider 禁用 | ✅ |
| owning Session/事务在运行前真正释放；阻塞事实适配在 worker | `app/api/v1/agent_assets_common.py:38` 返回现有 engine 上的新 Session factory；`app/workflow/api.py:1561` 的 with 包含装配、纯准备、literal 工具事实/URL 策略，`:1639` await threadpool 返回后才到 `:1661` submit。`test_api_node_debug.py:88` 检查实际 checked-out=0 与所有 owning Session 无事务；`:522` 检查 SELECT 异常亦释放连接 | ✅ SQLite 实际连接/事务；PG 特定事实一致性见 CannotVerify |
| 能力 DI 仅复用注入能力、不初始化全局、不继承持久化/SSE | `app/workflow/api.py:1471` 新建 NodeDeps、复制 callbacks、复用 factory/resolver，recorder/event_sink/workflow_runner 明确设 None；`agent_assets_common.py:38` 不构造 engine。`test_api_node_debug.py:434`、`:449`、`:498` 验证 clone/新句柄/冷 debug service 导入不初始化 DB/模型/工具或 app.main | ✅ |
| Root React tools 字面值、HTTP 正式安全策略 | `app/workflow/api.py:1576` 将 `_debug_resolved_inputs.tools` 原值传给 `_resolved_tool_facts`，没有第二次 resolver；`:1587` 非 mock 对 literal URL 调正式 validate_http_url。`test_api_node_debug.py:409`、`:472`、`:559` 覆盖表达式样式工具名拒绝、file/private/缺 host/表达式样式 URL 零 recorder，以及正式 mock 跳过策略 | ✅ |
| prepare 不执行；无审计/全局 registry/历史写入旁路 | `app/workflow/api.py:1571` prepare 返回事实结果，worker submit 仅位于 execute 分支；NodeDeps 显式清理。`test_api_node_debug.py:133` 检查 prepare 无节点/recorder且事实 SELECT-only；`:537` 的真实执行不触碰 inherited audit/event ports 或 global registry 三个映射。新增 worker 只存 live tasks，无查询/补读/缓存 API | ✅ 本卡新增路径；实库所有表证明见 CannotVerify |
| 一次 JSON、业务 failed/TIMEOUT 仍 200、协议错误安全 500 | `app/workflow/api.py:1662` 调现有 authoritative executor；`:1675` 完整 DTO model_dump；`:1676` 捕获序列化/协议异常固定安全消息。`test_api_node_debug.py:302` 覆盖 failed/timeout/omitted/non_json 且 DTO 可校验；`:332` 模拟 serializer 故障后仅一次调用、无秘密反射、active 清零 | ✅ |
| 422 安全定位不反射任意 key/value | `app/workflow/api.py:1517` DSL 复用安全 locator；DTO 固定字段且数字仅在 bindings/history 后允许；所有消息固定为 code。`test_api_node_debug.py:193`、`:462` 验证秘密及数字未知 key 不回显 | ✅ |
| 断线/取消不取消已启动线程，无自动重跑，实际结束释放 | `app/services/workflow/node_debug.py:621` submit 创建 to_thread task、set 强引用、done callback 清理及消费异常；`:641` shield waiter。`test_node_debug_lifecycle.py:26` 覆盖 waiter 取消后真实线程仍 blocked/active；`:66` 使用真实 ASGI receive/send，关闭 send 产生 OSError，以及 request task cancel 两路径，各自成功/失败均一次 start/finish、终结后集合为空 | ✅ |
| 既有接口/正常入口和任务范围不改 | diff 六文件仅新增两 route/私有接缝/config/worker及测试，没有修改公开引擎数据类、正式执行映射或 schema；`agent_assets_common.py:43` 既有 get_db_session 不变。controller source certificate 验证 11 frozen files 与既有签名。Task 6/7 无越界实现 | ✅ |

## CannotVerify

- ⚠️ **Task 7 PostgreSQL 事务/全表无写入验收仍待完成。** 新测试使用 SQLite；diff 可以证明拥有 Session 的退出先于 submit，不能单凭此证明 PostgreSQL REPEATABLE READ READ ONLY 的实际启动、并发 pin 快照及定义/版本/引用/审计/聊天/checkpoint 全表差分。对应 spec §3.1、§8，`test_api_node_debug.py:52` 和 `app/workflow/api.py:1562`。应由 Task 7 在已批准隔离 PG 范围证明，不重跑 broad suite 或使用清空既有数据 fixture。
- ⚠️ **Task 6 浏览器行为未交付。** budget+15 秒、禁止 auth replay、迟到 success/error 失效、组件临时状态不持久化，属于 spec §6 和 CONTRACT:1233，当前 diff 没有前端文件；不能用后端 shield 或 ASGI 测试替代。
- ⚠️ **Task 1–4 的全量目标范围/嵌套/deadline/collector/tracing 正确性不是本卡重新裁决范围。** 本卡真实调用现有准备/执行接缝，并有 HTTP 结果/超期集成测试；未把先前批准当证明，也未重新读取整份实现或扩展成全分支复核。真实 Langfuse 平台可见性、外部服务可达性和进程退出恢复均未验证；契约本来也不提供进程恢复承诺。
- ⚠️ **全产品七维/最终整体覆盖率验收** 属 Task 7。这里采用的是 controller 验证同源码的本卡新增语句覆盖 139/142=97.8873%，full unit app 13694/15336=89.2932%；不能替代 UI 或真实 PG 产品链验收。

# Strengths

- `app/workflow/api.py:1551` 把 owning fact Session、纯执行准备和实际 root 能力准入放进同一个明确事务生命周期；`test_api_node_debug.py:88`/`:522` 用连接 checkout 计数检验真实释放，强于仅检查内部 reader.close。
- `app/services/workflow/node_debug.py:628` 的 live ownership 与 `:641` shield 分离简洁；`test_node_debug_lifecycle.py:66` 验证实际线程仍在运行时取消 HTTP waiter，不把“响应已取消”误当“底层工作结束”。异常结果也覆盖。
- `app/workflow/api.py:1580`/`:1592` 保留已解析样例的字面语义，并在 recorder 创建前完成准入；`test_api_node_debug.py:409`/`:472` 的反例专门防止第二次表达式解析和安全问题落到运行 failed。
- `app/workflow/api.py:1675` 使用完整 DTO codec，避免自行展开 definition 破坏 default 缺省/null 语义；`:1678` 固定 500 响应与 `test_api_node_debug.py:332` 将交付失败与业务执行分离。
- 原始 RED、harness 失败、过渡 green 与最终 same-source gates 都保存，报告未把错误 fixture 或前一快照 passing 结果替代最终证据。最终 focused 日志确认为 819 passed/4 warnings，full unit 为 3588 passed/418 deselected/329 warnings。

# Issues

## Critical (Must Fix)

- 无。

## Important (Should Fix)

- 无。

## Minor (Nice to Have)

1. **未闭合的 SQLite 资源警告归属。** `docs/changelog/workflow-reimp/evidence/p6-02/task-5/unit-final-2.log:53` 起有 325 条 unclosed sqlite connection ResourceWarning；首例捕获在既有 `test_mcp_stdio_registry.py` 的执行中，后续散布多处。捕获位置不是分配/泄漏根因，不能把它们一律归为 SQLAlchemy 或宣称 harmless；亦没有证据将它们归咎本卡新 Session 工厂。影响：测试资源生命周期仍有未解决噪声，可能掩盖新增泄漏。改法：在最终验收跟踪为测试 fixture/engine 生命周期债务，对具体分配点使用受控 tracemalloc 或隔离定位后补 dispose/close，不全局 suppress。本卡新 fixture 的 `test_api_node_debug.py:113` dispose 和连接断言是正面证据，但不关闭这 325 条的整体归属。
2. **正式 React 适配仍依赖已弃用入口。** `docs/changelog/workflow-reimp/evidence/p6-02/task-5/focused-final-4.log:18`（full unit `:1973`）定位到既有 `app/workflow/nodes/react_node.py:132`，四个正式 React 测试触发 `create_react_agent` 的 LangGraph v1 弃用告警。影响：未来升到移除版本有兼容风险，测试输出不纯净。归属现有正式 React/依赖升级工作，并非 Task 5 新接口回归；本卡不应擅改冻结节点。改法：最终跟踪并在获批依赖迁移范围内换正式适配及验证行为，当前保留警告，不宣称未来版本兼容。
3. **局部 zero-node 断言是常量断言。** `tests/unit/workflow/test_api_node_debug.py:260` 的 `node_calls = 0` 从未接入任何调用，`:266` 对它断言无法发现误执行。影响：这一行不能作为“零节点执行”的证据。该测试仍真实断言了 reader 413，且 `:349` 的 HTTP 测试已用连接到真实 fake 节点/recorder 的计数覆盖关键行为，因此不是无断言测试或本卡证据缺口，不阻塞。改法：移除这个冗余常量，或接入真实 trap，并让报告将零执行证据指向 `:349`。brief 提供了同样的常量示例，但这不赋予该断言验证能力。

# Assessment

**Task quality: Approved（3 个非阻塞 Minor；0 Critical / 0 Important）。** Task 5 的新 HTTP 入口遵循先受限解析、只读准备与准入、释放 owning Session、再独立执行及交付的顺序。测试对真实 ASGI/SQL/Runnable 边界有实质断言，未发现应阻塞本卡的契约偏差；跨任务验收及警告归属不得随本次通过而自动关闭。

## Review evidence / scope discipline

- 阅读 controller 提供的六文件完整 `task-5-code-review.diff`；首次工具输出截断处通过按 diff 区间读取补齐。未单独重读任一 changed source file，未重新计算 git diff，未修改 product/test/index/HEAD，未派子代理。
- 唯一 unchanged-code focused check：**风险：新 HTTP 准入是否漏掉正式 host allowlist/private policy，或只检查 URL 外形。** 检查 `app/workflow/security.py:32–86`；确认正式 validator 包含 scheme/hostname、按 feature 的 DNS/IP 私网规则和宿主 allowed_hosts。没有复制策略、没有重新执行网络或测试；未借该检查审查旧安全模块的全部实现。
- 阅读 `task-5-report.md` 作为待核实声明，读最终原始 focused/full-unit 日志并统计 warning 类别；读取 controller `task5-candidate-evidence-check.json` 获取其已核验的 source/evidence/coverage 证书。源码行为结论来自 diff，不来自实现者或 controller 的批准。
- 本席没有运行 test suite、focused probe、真实网络/LLM/PG；没有发现需要额外离线探针才能判断的具名疑点。最终检查结果引用已保存的同源码执行：full unit 3588 passed、focused 819 passed、lint/typecheck/compile exit 0；typecheck 0 errors/0 warnings。历史失败与原始日志字节没有改写。
