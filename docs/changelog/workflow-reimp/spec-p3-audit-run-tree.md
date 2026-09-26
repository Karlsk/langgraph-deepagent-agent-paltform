# Spec-P3 · 审计 v2：run 树 + RunRecorder 端口 + Langfuse 贯通

> 阶段：P3
> 前置依赖：spec-p1+P2 合并里程碑合入后实施（CONTRACT v2 AD-V2-13；原「不依赖 P2、可在 P1 后先行」的排序弹性随合并取消）
> 上游文档：[analysis-05 §1.f](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 历史修订：v2.1.0 增 dispatch 回边环审计断言；本轮以 v2.4.0 裁决明确 P3/P8 验收边界。
> 状态：**获批 P3 范围已实现并验收（2026-09-25）**；最终源码 `963faa4`，CONTRACT v2.4.0。8 项实施任务、独立复核及正式验证已闭环，证据见 [P3 验收与交接](p3-acceptance.md)。
> 本次裁决：节点 meta 增量迁移、RunContext 输入、会话权限、离线 Langfuse 验收、running 中间态及可选固定 Sunset 日期；
> dispatch 精确轮次与 max_cycles 业务告警留 P8 联合验收。

实施入口：[8 项实施计划](../../superpowers/plans/2026-09-25-workflow-p3-audit-run-tree.md) ·
[七项裁决与基线](p3-preflight.md) · [EXP-CALLBACK 证据](p3-callback-exploration.md)。

## 1. 阶段目标

1. run 树审计表 `workflow_runs`：**已随 P1 五表重构建齐全部列**（root_run_id /
   parent_run_id / parent_node_key / session_id / trace_id / workflow_version /
   mode / trigger / definition_snapshot，Alembic revision
   `r5a8c2e9d4f1_workflow_five_table_redesign.py`）；P3 负责写入/读取，
   不重建审计表。v2.4.0 仅允许下述节点 meta 列的保留数据增量迁移。
2. `workflow_node_runs` 表（节点级一行：attempt / iteration_index / sub_run_id）：
   **原列集已由 P1 revision `r5a8c2e9d4f1` 建齐**，P3 增 `meta` JSON 列并写/读。
3. 审计生命周期由引擎驱动：接通 `ports.py` 已有 RunRecorder 端口，宿主注入 DB 实现，
   覆盖三条路径（API execute / subworkflow 嵌套 / chatflow 包装），子流独立落库，
   保持 P1/P2 已实现的子流日志不带前缀拍平语义。
4. LLMNode 调用带上 callbacks/config，接入 Langfuse（修复 AGENTS.md 红线违规，
   开工时 LLMNode 裸 invoke 的问题已修复）。
5. runs API 支持按 root_run_id / session_id 查询 run 树；旧端点保留一个迁移周期。
6. 验证并保持 P1/P2 已实现的执行并发隔离与注册表更新安全（analysis-05 §4.2）。

## 2. 范围外

- draft/published 发布门禁（P5）
- SSE 流式（P6）
- 前端 Trace 抽屉改造（下阶段，本阶段只保证 API 形态可用）
- dispatch 精确轮次标注及 max_cycles 业务计数/告警（P8 联合验收）
- 真实 Langfuse 平台可见性（单列环境联调，本轮自动验收不连接真实服务）

## 3. 冻结契约

以下端口以 CONTRACT §4.11/§4.12 为单一权威；RunContext 默认值沿用上位契约。

```python
# app/workflow/ports.py（扩展）
from dataclasses import dataclass, field
from typing import Any, Protocol

class RunRecorder(Protocol):
    """引擎层审计端口。宿主注入 DB 实现；引擎不得 import app.core/app.models。"""

    def start_run(self, ctx: RunContext) -> None: ...
    def finish_run(self, run_id: str, result: RunResult) -> None: ...
    # RunResult 字段/签名冻结于 CONTRACT v2 §4.11；P4 方案 B 后唯一类定义在 models.py，registry 保留同一类的公开导出
    def start_node(self, run_id: str, node_key: str, node_type: str,
                   inputs: dict) -> None: ...
    def finish_node(self, run_id: str, node_key: str, outputs: dict | None,
                    error: str | None, meta: NodeMeta) -> None: ...

@dataclass
class RunContext:
    run_id: str
    workflow_id: str
    workflow_version: int = 1
    kind: str = "task"            # chat | task
    mode: str = "release"         # debug | release | single_node
    trigger: str = "api"          # api | chat | subworkflow
    root_run_id: str = ""         # 自身为根时 = run_id
    parent_run_id: str | None = None
    parent_node_key: str | None = None
    session_id: str | None = None
    trace_id: str = ""
    definition_snapshot: str = "" # 本次运行的完整 YAML
    created_by: str | None = None
    input_data: dict[str, Any] = field(default_factory=dict)
    # 本次实际输入的隔离副本；子流只记录自己的映射入参，宿主落库时脱敏/截断。

@dataclass
class NodeMeta:
    attempt: int = 1
    iteration_index: int | None = None
    sub_run_id: str | None = None # subworkflow 节点 -> 子 run
    span_id: str | None = None
    tokens: dict[str, int] | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    # {"warnings": ["loop_max_iterations_hit"]}；与业务 outputs 分离。
```

## 4. 数据模型（P1 基础表 + P3 节点 meta 增量迁移）

> 裁决回写（2026-09-21）：审计两表 **`workflow_runs`（复数）与 `workflow_node_runs`
> 已随 P1 五表 redesign 由 Alembic revision `r5a8c2e9d4f1_workflow_five_table_redesign.py`
> 建齐当时的 P3 列集**。原「workflow_run 扩列 / 新表 workflow_node_run / 存量回填
> （root_run_id = run_id）」的建表类任务视为 **P1 已交付**。
> **2026-09-25 修订**：仅新增 `workflow_node_runs.meta` JSON 列，既有行默认 `{}`，
> 使用保留数据的增量迁移；不重建或清空两表，也不新增 run 级 meta。
> 原 DSL 迁移器删除与 root_run_id 历史回填作废结论不变。

```
workflow_runs（已存在，列集齐备）：
  status           VARCHAR NOT NULL（running | success | failed）
  root_run_id       VARCHAR NULL   索引
  parent_run_id     VARCHAR NULL
  parent_node_key   VARCHAR(128) NULL
  session_id        VARCHAR NULL   索引
  trace_id          VARCHAR NULL
  workflow_version  INT NOT NULL DEFAULT 1
  kind              VARCHAR(8) NOT NULL DEFAULT 'task'
  mode              VARCHAR(16) NOT NULL DEFAULT 'release'
  trigger           VARCHAR(16) NOT NULL DEFAULT 'api'
  definition_snapshot TEXT NULL

workflow_node_runs（已存在，列集齐备）：
  id            PK autoincrement
  run_id        VARCHAR NOT NULL  索引, FK workflow_runs CASCADE
  node_key      VARCHAR(128)
  node_type     VARCHAR(64)
  attempt       INT NOT NULL DEFAULT 1
  iteration_index INT NULL
  sub_run_id    VARCHAR NULL      索引（下钻子 run）
  status        VARCHAR(16)（running | success | failed）
  inputs        JSON  （脱敏 + 截断 500 字符/键，沿用现状规则）
  outputs       JSON  （截断 10000）
  error         TEXT NULL
  span_id       VARCHAR NULL
  started_at / finished_at TIMESTAMPTZ, duration_ms FLOAT
  tokens        JSON NULL
  meta          JSON NOT NULL DEFAULT '{}'（节点审计元数据，含 warnings）
```

## 5. 任务卡（TC）

### TC-P3-01 RunRecorder DB 实现
- RED：`tests/integration/workflow/test_run_recorder.py`
  - start_run + finish_run 落一行 workflow_runs（全部列断言）
  - start_node/finish_node 落 workflow_node_runs；error 非空时 status=failed
  - inputs 脱敏（Authorization/password 头打码）与截断
  - RunContext.input_data 正确写入 run 入参；NodeMeta.meta 写入节点 meta，均脱敏
  - meta 增量迁移保留既有 run/node 行，既有节点 meta 默认为空对象
  - start_run/start_node 即持久化 running；完成更新为 success/failed；
    未收到 finish 的运行保留 running，不因已有部分记录而报告成功
- GREEN：`app/services/workflow/db_run_recorder.py`（宿主侧实现，实现端口协议）

### TC-P3-02 registry 执行层接入
- RED：`tests/unit/workflow/test_registry_recorder.py`（注入 fake recorder）
  - API 路径：execute_workflow 产生 start/finish_run + 每节点 start/finish_node
  - subworkflow 路径：_run_nested 为子流生成独立 run_id，
    parent_run_id=外层 run、parent_node_key=节点 key、root_run_id 透传；
    子流节点行落子 run_id 下
  - 失败 run：finish_run 记录 error，已执行节点的部分轨迹保留
  - 日志前缀改写逻辑（`_merge_inner_logs`）删除后，execution_logs 仍保留
    但节点名不再带 `sub_x/` 前缀
- GREEN：registry 构造函数注入 recorder（None 时为 no-op，CLI 路径不受影响）

### TC-P3-03 chatflow 路径落库
- RED：`tests/unit/agents/test_workflow_runtime.py` +
  `tests/integration/workflow/test_p3_chat_audit.py`
  - WorkflowAppRuntime 走 workflow 引擎的每一轮对话产生 workflow_runs 行：
    trigger=chat、session_id=会话 id、mode=release
- GREEN：chatflow_graph 通过 workflow_bridge 传入 recorder + session 上下文

### TC-P3-04 trace_id 生成与传播
- RED：根 run 生成 trace_id 注入 sys.*；子流 run 的 trace_id 与根一致；
  VarPool `sys.trace_id` 可被节点读取
- GREEN：RunContext 组装逻辑 + registry 透传

### TC-P3-05 Langfuse 接入 LLMNode
- RED：`tests/unit/workflow/nodes/test_llm_node_callbacks.py`
  - llm.invoke 调用参数含 `config={"callbacks": [...]}`；callbacks 来自
    NodeDeps 注入（CONTRACT v2 §4.12，组合根组装 Langfuse CallbackHandler），
    引擎不 import langfuse
  - 节点 span_id 与 usage（token_in/out）写入 NodeMeta
- GREEN：llm_node.py 改造 + api.py 组合根注入 Langfuse CallbackHandler

### TC-P3-06 runs API v2
- RED：`tests/unit/workflow/test_api.py` 增 runs 用例（AD-08）
  - `GET /workflows/{id}/runs?root_run_id=` 返回 run 树（父 + 嵌套子 run 列表，
    每个子 run 带 parent_node_key）
  - `GET /runs?session_id=` 跨 workflow 查会话数据流
  - `GET /workflows/{id}/runs/{run_id}` 详情含 nodes 数组（含 sub_run_id 引用）
  - 旧 `GET /workflows/{id}/runs` 扁平列表端点保留一个版本周期，响应加新字段，
    始终提供弃用提示；仅部署配置固定下线日期时发送 `Sunset`（HTTP-date），
    未配置则省略，不生成滚动日期。配置值必须合法。
  - 会话记录：管理员可查全部，普通用户仅可查自己会话及子流；列表、root_run_id
    树、run_id 详情统一校验，不能换查询入口绕过。非会话记录沿用现有权限。
- GREEN：路由实现；响应 schema 含 `nodes[].sub_run_id` 供前端树化

### TC-P3-07 串行锁改按 run
- RED：`tests/unit/workflow/test_registry_concurrency.py`
  - 同一 workflow 两个并发 run 不互相阻塞（旧 RLock 行为的回归测试改期望）
  - 注册表热更新（save 后 rebuild）仍线程安全（锁只保护 registry dict）
- GREEN：registry 锁粒度收窄到注册表操作；执行不再持 workflow 级锁

### TC-P3-08 loop / 并发实例的审计标注（依赖 spec-p2 §5/§6）
- RED：`tests/integration/workflow/test_loop_audit.py`
  - loop（串行）N 轮：body 每个节点落 N 行 workflow_node_runs，
    `iteration_index=0..N-1` 连续无缺
  - loop（parallel，Send）：同一 node_key 多实例的行按 iteration_index 唯一，
    `started_at/finished_at` 可体现并发重叠；失败实例单独成行 status=failed
  - fan-out 分支：并发分支各自的行齐全，join 节点行在两侧完成后写入
  - max_iterations 命中：loop 节点行 meta 记 `loop_max_iterations_hit`
  - 已有 dispatch 回边的实际执行：同 node_key 每次激活独立成行，按 started_at
    可辨执行顺序；离环后的下游节点记录在实际前序完成后。P3 不新增业务轮次计数。
  - **P8 联合验收项**：按 CONTRACT V-21 标注 dispatch iteration_index，并验证
    max_cycles 精确计数、失败语义与 `dispatch_max_cycles_hit`；不计入 P3 完成门禁。
    原「轮次不单独标注」不能覆盖 V-21；本轮延期不取消 P8 契约。
- GREEN：cursor / Send 分发器把迭代上下文传给 recorder（NodeMeta.iteration_index）

### TC-P3-09 保留策略
- RED：debug 模式 run 可配置保留期（`WORKFLOW_DEBUG_RUN_TTL`，默认 7 天），
  清理任务只删 mode=debug
- GREEN：宿主侧定时任务（复用现有 scheduler 机制，若有；否则文档注明手动 SQL）

## 6. DoD

- [x] 三条路径（API/subworkflow/chatflow）各有一条 integration 测试证明
      workflow_runs 落库且 root_run_id 串联正确
- [x] 一次含子流的执行：`?root_run_id=` 查询返回完整树；子流节点行 sub_run_id
      指向子 run
- [x] definition_snapshot 存本次执行所用完整 YAML（改定义后再跑不影响旧 run）
- [x] 真实 Langfuse SDK + 离线 exporter + 假 LLM 验证 LLM span、token usage
      与 workflow_runs.trace_id 一致；真实平台可见性在独立联调项记录，不宣称已验证
- [x] `make lint && make typecheck`；新增代码覆盖率 ≥ 80%
- [x] 仅新增 workflow_node_runs.meta 的保留数据增量迁移，验证既有审计行保留；
      不重建/清空审计表，无 root_run_id 历史回填或 run 级 meta 扩展
- [x] 会话审计权限在列表、运行树和详情一致，普通用户不能读取他人会话及子流
- [x] loop 串行/并行与 fan-out 分支的 node_run 行齐全、iteration_index 正确（TC-P3-08）

## 7. 验收命令

```bash
uv run pytest -m unit tests/unit/workflow -k "api or runs"
uv run pytest -m integration tests/integration/workflow
make lint && make typecheck
# 仅对已核验身份的一次性隔离 PostgreSQL 执行迁移与数据保留测试；
# 不将未指定目标的 make migrate 当成当前开发/生产库执行授权。
```

真实 Langfuse 服务的 trace/span 可见性另行记录测试环境、trace_id 与人工观察证据；
本轮自动验收不调用真实 LLM、不向真实 Langfuse 发请求。

## 8. 前端对接契约预告

- runs 列表/详情响应新增：root_run_id/parent_run_id/parent_node_key/session_id/
  trace_id/workflow_version/mode/trigger + `nodes[]`（含 sub_run_id）
- Trace 抽屉升级：扁平时间线 → run 树（子流节点点击下钻 sub_run_id）
- 旧端点可用一个版本周期，前端切换后再删

### 8.1 TC-P3-06 HTTP 读取形态与弃用配置

本节记录已验收的 Task 6 接口实现形态。所有端点继续使用
宿主 `{code, message, data}` 信封和 `workflows_detail` 限流规则：

- 未传 `root_run_id` 的 `GET /workflows/{id}/runs` 保留原分页：
  `data.items / total / page / pageSize`（及原有 `metadata`）。默认每页 20，最多 100，
  按 `created_at DESC, id DESC` 排序；`total` 与分页均在权限筛选后计算。
- 传 `root_run_id` 时，`data` 是完整的父运行与后代摘要数组，按
  `created_at ASC, id ASC` 排序，不受旧列表的分页截断。路径 `{id}` 必须匹配
  可见根运行的 workflow；后代可来自其他 workflow。数组通过
  `root_run_id / parent_run_id / parent_node_key` 重建树。
- `GET /runs?session_id=` 的 `data` 是该会话跨 workflow 的完整摘要数组，按
  `created_at ASC, id ASC` 排序；多个根通过 `root_run_id` 聚合。无可见记录返回 `[]`。
- 摘要保留原字段，增加 `root_run_id / parent_run_id / parent_node_key / session_id /
  trace_id / workflow_version / kind / mode / trigger`。
- 详情保留 `input_data / output_data / execution_logs`，增加 `definition_snapshot`
  与 `nodes` 数组。节点按 `started_at ASC NULLS LAST, id ASC` 排序，字段为
  `id / run_id / node_key / node_type / attempt / iteration_index / sub_run_id / status /
  inputs / outputs / error / span_id / started_at / finished_at / duration_ms / tokens / meta`。
- 权限统一来自 `Session.user_id == User.id`，`created_by` 仅展示。
  实际 NULL session 的旧运行对已登录用户继续可见；session 行丢失或删除后，普通用户
  不可见该运行，管理员仍可查。根不存在或不可见时，即使存在后代也返回 404；
  拥有的孤立子记录仍可经会话查询或详情读取。每个后代亦独立套用同一权限谓词。
  未知与未授权详情/根查询返回相同 `404 / run not found / data=null`。

旧扁平列表保留一个版本周期，始终返回 `Deprecation: true`。可选环境变量
`WORKFLOW_RUNS_SUNSET_AT` 接受固定 **IMF-fixdate / GMT** 日期，例如
`Wed, 30 Sep 2026 00:00:00 GMT`；这是格式示例，不是生产下线承诺。
设置后原值作为 `Sunset` 头返回；未设置或空值则省略此头，不生成滚动日期。
不合法日期、非 GMT 时区或星期与日期不一致会在配置加载时抛出 `ValueError`。
部署方应在一个版本迁移周期内完成客户端切换后，再确定固定下线日期；本次不移除旧端点。

## 9. 风险

- recorder 写库失败的容错：审计写失败不应中断业务 run（结构化日志告警 +
  best-effort），测试需覆盖"DB 不可用时 run 仍完成"
- execution_logs（JSON 列）与 workflow_node_runs 并存一个周期：迁移期前端旧
  渲染继续用 execution_logs，新前端用 node_run 行；P6 后清理旧列

## 10. 验收收口（2026-09-25）

源码范围 `12744a8..963faa4`，TC-P3-01..09 和本篇全部 8 条 DoD 均通过。最终检查：2,716 项单元测试、269 项工作流集成测试、283 项 API/runs 选择测试；新增可执行代码行覆盖 653/696（93.82%），lint/typecheck 与 26 项公共签名检查通过。集成测试仅使用身份核验的一次性 PostgreSQL，真实 SDK 使用离线 exporter 与假 LLM。

[正式验收矩阵和命令证据](evidence/p3-acceptance/verification-report.md) · [完整审查与修复过程](p3-final-review.md) · [交接边界及工程裁决](p3-acceptance.md)。此前未通过的 `176a48d` 验收报告保留；其公共注册参数偏差已按契约修复并复核。

本次不宣称真实 Langfuse 平台已联调，不提前验收 P8 精确回边计数。直接 recorder 调用传入无效 Python 源码的脱敏限制、单元覆盖率运行中的 SQLite 资源警告见验收报告；不以历史失败记录或测试数量替代当前契约验收。
