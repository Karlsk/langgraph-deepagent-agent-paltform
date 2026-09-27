# P5 实施进度与裁决

> 目标：[Spec-P5](spec-p5-chat-memory-endpoints-publish.md)。最高约束：[CONTRACT-v2](CONTRACT-v2.md)。本文件只记录进度和裁决，不替代冻结契约。

## 基准与执行方式

- 基准：`workflow-reimp` 分支，`7cc9d63`；启动预检时工作区干净。
- 书面设计与候选契约提交：`e3bf3a0`；用户随后确认完整书面稿，v2.6.0 状态回写与实施计划在本次文档提交。
- 前置：P1/P2、P3、P4 已完成；P4 验收见 [p4-acceptance.md](p4-acceptance.md)。
- 沿用会话已确认方式：直接在当前分支；计划获批后由子代理逐任务实施、独立复核。
- 当前阶段：[实施计划](../../superpowers/plans/2026-09-27-workflow-p5-chat-memory-publish.md)已实施；Tasks 1–9 均完成并通过独立契约与质量复核。整体验码审查发现的两项 Important 及第一轮限定复核发现的两项 Important，已在 `6aba94a`、`94e28f4` 修复；第二轮独立限定复核无阻断问题。[原始实施与复核证据](evidence/p5-implementation/README.md)已归档。代码/测试[独立技术验收](evidence/p5-acceptance/verification-report.md)通过；文档状态收口及[最终一致性复核](evidence/p5-acceptance/verification-final.md)完成，见[验收与交接](p5-acceptance.md)。

## 全局约束

- 上位契约优先；`app/workflow/` 不依赖 `app.core.*`；冻结公开签名不能静默修改。
- P5 只覆盖 TC-P5-01..07；P6 流式、节点级 memory 和前端改造不在本轮。
- 单元测试不访问真实网络/LLM；按 TDD 实施，新增代码覆盖率至少 80%，最终运行 lint/typecheck 和规定回归。
- P4 钉选的 `(workflow_id, version)` 是不可变快照，旧 run 的选版不能被新 PUT/publish 改写。

基线静态检查（`7cc9d63`，2026-09-27）：`UV_CACHE_DIR=/private/tmp/p5-uv-cache UV_NO_SYNC=1 make lint` 通过；同样环境下 `make typecheck` 为 0 errors / 0 warnings。直接使用默认 uv 缓存被本机沙箱拒绝，因此后续检查沿用可写缓存目录；这不是源码失败。P5 代码尚未开始，功能测试将在计划任务和最终验收中执行。

基线定向单元测试首次收集在 `app/utils/graph.py` 的 tiktoken 编码加载处失败：默认缓存未找到 `cl100k_base` 数据，沙箱网络无法访问编码源，测试未进入执行阶段。随后找到本机现有的离线 tiktoken 缓存，使用 `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1`、可写 `UV_CACHE_DIR` 和该 `TIKTOKEN_CACHE_DIR` 重跑相关 workflow API/store、AgentApp 与 bridge 单元测试：**244 passed（23.40 秒）**。环境问题已消除，不属于源码回归。

同一离线环境运行全量 `uv run pytest -m unit -q`：**2850 passed、379 deselected（84.26 秒）**。这是实施前基线，不代表 P5 功能已验收。

## 已裁决语义

1. **保存与发布版本——已裁决 A**：每次 PUT 新建不可变 draft 快照；publish 校验后另建 published 快照，版本号继续单调递增。严格幂等口径见第 6 项。
2. **chat Answer 契约——已裁决 A**：chat 可选声明必填 `outputs.answer: str`，此字段优先；未声明时由最后完成的 `is_answer` LLM/react 节点返回文本。保存期检查类型和至少一种出口。
3. **chat 当前 query 通道——设计已确认**：chat 不声明 inputs，本轮非空文本作为运行时保留 `input.query`；历史单独置于显式只读 `sys.history*`，当前 query 不计入历史。
4. **AgentApp 与已发布工作流版本的关系——已裁决 A**：用户确认 AgentApp 发布时钉选当时最新的已发布工作流快照，之后每轮均执行该版本；后续草稿编辑或工作流再次发布均不自动升级该 App，只有再次发布 AgentApp 才改钉选。`/tasks` 沿用现有契约执行当前定义，供草稿调试。实现需为 App 保存稳定版本事实并确保运行期从快照读取。
5. **发布输出门禁——已裁决 A**：用户确认 publish 时必须证明每条可能成功到达 END 的路径都能提供 task 必填 outputs 或 chat answer 出口；无法静态证明则以具体 issue 阻止发布。运行期仍检查实际产出。静态分析需正确处理条件分支、并行汇合及 loop 零轮路径。
6. **publish 幂等——已裁决 A**：用户确认只有当前版本已是 published、期间没有 PUT 时，重复 publish 才返回当前版本及 `no_change=true`。任何 PUT（即使正文相同）都创建新的 draft 快照；后续 publish 创建新的 published 快照。当前定义的 status/version 始终对应同一快照。

设计审阅：第 1 部分（快照与 App pin）、第 2 部分（chat query/memory/Answer）和第 3 部分（API、门禁、验收）已获用户逐部分确认；完整[书面设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)及配套 CONTRACT/Spec-P5 修订随后获书面稿确认。实施计划随后另获批准，按当前分支、子代理逐任务实施及独立复核执行。

书面稿已做独立只读复核；发现的 chat 额外必填输出门禁、App pin 缓存身份与并发线性化、私有 chat 载荷形状、空白文本边界以及每卡全量检查要求均已回写获批文档。

## TC / 证据映射

| 原任务 | 目标位置 | 验收项 | 状态 | 证据 |
| --- | --- | --- | --- | --- |
| TC-P5-01 | `outputs_contract.py`、registry、`api.py`、task 测试 | 入参/出参、422、409、失败审计 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-02 | `api.py`、execute 分流测试 | 弃用头、task 转发、chat 409 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-03 | `chatflow_graph.py`、state/VarPool、memory 测试 | 关闭/窗口/full、显式引用、快照配置 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-04 | `outputs_contract.py`、chatflow、校验链、answer 测试 | 两种出口与保存期门禁 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-05 | store、validation、`api.py`、publish 测试 | 状态机、幂等、门禁、旧 run、App pin | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-06 | task 集成测试 | 连续执行无跨 run 状态 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |
| TC-P5-07 | `api.py`、versions 测试 | 倒序、分页、字段 | PASS | [独立技术验收](evidence/p5-acceptance/verification-report.md) |

## 下一步

获批 P5 范围已验收。技术验收原件在文档收口前把最后一条 DoD 判为 FAIL；[最终独立验证](evidence/p5-acceptance/verification-final.md)在文档收口后复核该项。P6、P7、P8 及真实平台联调继续按各自范围执行。


## Task 9 跨路径回归与实施证据（2026-09-27）

本任务仅新增/迁移测试与进度证据，没有生产代码变更。Tasks 1–8 的实现提交依次覆盖：
`9876ff2` / `56e4551`（字段契约）、`127c6c2` / `b2eb048`（task/execute）、
`8514c5a` / `9088cae`（query/history）、`a55826d` / `f3b0d41`（Answer）、
`ed6adb7` / `f78481f`（publish 路径保证）、`220e957` / `e1a8986`（原子发布与版本列表）、
`758559b`（App pin）、`a98a148`（固定版本 chat/memory）。这些实施事实不替代正式验收。

- `tests/integration/workflow/test_task_no_memory.py`：同一 registry 连续两次 task，真实 Python 节点边界逐次检查 VarPool 无先前节点/流输出，相同输入与确定性输出一致，run ID 独立；成功与错误类型/空值失败均核对持久化审计及准确版本。
- `test_version_pinning.py`：真实 PostgreSQL 记录旧 run，随后 PUT + publish，再从审计快照重建冷 registry 重放；旧/新/重放的输出与审计版本分别保持原版/新版/原版，旧快照不变。
- `tests/integration/agents/test_chat_flow.py`：旧 App、独立新 App、重发 App 的版本分别核对；旧闭包仍保留原 memory，新版关闭 memory，全会话仍留档。成功与空白/错误类型 Answer 失败均核对审计的 chat kind、status、version。
- 首次定向执行在 PostgreSQL 连接处遇沙箱限制，没有行为 RED；获准访问专用本地数据库后 **25 passed**。新增测试直接在完成的 Tasks 1–8 上通过，明确记为回归覆盖，没有伪造 RED。
- 首次全量集成 **338 passed / 15 failed / 16 errors**。原因均为旧测试契约：reset 夹具停在 v8、无 pin/full-messages chat、旧 execute 包装体/响应、HTTP Answer 标记及缺失 Answer 出口。报告后获准只迁移六个既有测试文件；保留数据保护、lineage/trace/token、同步及历史版本断言，不删测试或放宽错误匹配。
- reset 使用模块本地、受 endpoint/live identity 双重守卫的 v8↔w9 夹具，恢复进入时 revision；Task 7 的 pin 迁移夹具和共享历史迁移夹具保持不变。测试只连接专用 `127.0.0.1:15449/workflow_fix01_test`，凭证不进入文档。
- 迁移首次定向为 **117 passed / 3 failed**：两条 backfill YAML 仍缺合法 Answer；另一条测试应用未安装生产已有的弃用中间件。补齐这些测试装配后对受影响四文件复验 **30 passed**；history_reset 与 sync 的原定向检查已通过。
- 覆盖运行：`uv run pytest -m unit --cov=app/workflow --cov=app/services/agents --cov-report=json:... --cov-report=term`，**3008 passed**。以 `7cc9d63` 为基准，将新增的服务/引擎源码行与 coverage 可执行行求交，**528/535 = 98.69%**；Task 9 无新增生产行。该覆盖运行有 SQLite ResourceWarnings（分配所有者未确定），一次额外模型 source 参数未命中；该模型不纳入本次 535 行分母，模型/迁移验证保留 Task 7 独立证据。普通全量运行未复现这些警告。

验证环境为 `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1`、可写 uv 缓存与预存 tiktoken 缓存；Python 假节点/假模型、离线 SDK exporter，不调用真实外部网络或真实 LLM。真实 Langfuse 平台可见性不在本次离线证明范围。此段仍为 Task 9 的历史实施证据；正式结果见[验收与交接](p5-acceptance.md)。


最终实施门禁（Task 9 测试与夹具迁移后）：

| 命令 | 实际结果 |
| --- | --- |
| `uv run pytest -m unit` | **3008 passed、396 deselected**，60.49 秒，无 warning summary |
| `uv run pytest -m integration tests/integration/workflow tests/integration/agents` | **369 passed**，95.51 秒，无 warning summary |
| `make lint` | **All checks passed** |
| `make typecheck` | **0 errors / 0 warnings / 0 informations** |
| `git diff --check` | 无错误 |
| 集成后只读 DB 身份/revision 核验 | 专用数据库与用户匹配，**v8d4b0f5c3e2 已恢复** |

以上是 Task 9 实施阶段证据；随后整体验码复核和两轮修复的独立报告已归档于[实施证据目录](evidence/p5-implementation/README.md)。修复后全量为 **3014 单元 / 371 隔离集成通过**，静态检查通过，见[第二轮修复报告](evidence/p5-implementation/whole-fix2-report.md)。正式验收重跑与文档状态复核见[验收与交接](p5-acceptance.md)。
