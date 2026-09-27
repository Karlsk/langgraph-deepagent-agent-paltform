# P5 实施进度与裁决

> 目标：[Spec-P5](spec-p5-chat-memory-endpoints-publish.md)。最高约束：[CONTRACT-v2](CONTRACT-v2.md)。本文件只记录进度和裁决，不替代冻结契约。

## 基准与执行方式

- 基准：`workflow-reimp` 分支，`7cc9d63`；启动预检时工作区干净。
- 书面设计与候选契约提交：`e3bf3a0`；用户随后确认完整书面稿，v2.6.0 状态回写与实施计划在本次文档提交。
- 前置：P1/P2、P3、P4 已完成；P4 验收见 [p4-acceptance.md](p4-acceptance.md)。
- 沿用会话已确认方式：直接在当前分支；计划获批后由子代理逐任务实施、独立复核。
- 当前阶段：五项语义、三部分口头设计及完整书面设计/CONTRACT v2.6.0/Spec-P5 已获用户确认；[实施计划](../../superpowers/plans/2026-09-27-workflow-p5-chat-memory-publish.md)待审。未开始 P5 编码和验收。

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

设计审阅：第 1 部分（快照与 App pin）、第 2 部分（chat query/memory/Answer）和第 3 部分（API、门禁、验收）已获用户逐部分确认；完整[书面设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)及配套 CONTRACT/Spec-P5 修订随后获书面稿确认。实施计划仍须单独审阅，不等于已获编码批准。

书面稿已做独立只读复核；发现的 chat 额外必填输出门禁、App pin 缓存身份与并发线性化、私有 chat 载荷形状、空白文本边界以及每卡全量检查要求均已回写获批文档。

## TC / 证据映射

| 原任务 | 目标位置 | 验收项 | 状态 | 证据 |
| --- | --- | --- | --- | --- |
| TC-P5-01 | `outputs_contract.py`、registry、`api.py`、task 测试 | 入参/出参、422、409、失败审计 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-02 | `api.py`、execute 分流测试 | 弃用头、task 转发、chat 409 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-03 | `chatflow_graph.py`、state/VarPool、memory 测试 | 关闭/窗口/full、显式引用、快照配置 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-04 | `outputs_contract.py`、chatflow、校验链、answer 测试 | 两种出口与保存期门禁 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-05 | store、validation、`api.py`、publish 测试 | 状态机、幂等、门禁、旧 run、App pin | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-06 | task 集成测试 | 连续执行无跨 run 状态 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |
| TC-P5-07 | `api.py`、versions 测试 | 倒序、分页、字段 | 计划待批 | [Spec-P5 §5](spec-p5-chat-memory-endpoints-publish.md) |

## 下一步

请用户审阅[实施计划](../../superpowers/plans/2026-09-27-workflow-p5-chat-memory-publish.md)；获批后按已选子代理逐任务实施与独立复核，最后正式验收和文档收口。
