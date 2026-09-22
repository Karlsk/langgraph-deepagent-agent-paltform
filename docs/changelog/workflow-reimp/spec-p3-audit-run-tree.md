# Spec-P3 · 审计 v2：run 树 + RunRecorder 端口 + Langfuse 贯通

> 阶段：P3
> 前置依赖：spec-p1+P2 合并里程碑合入后实施（CONTRACT v2 AD-V2-13；原「不依赖 P2、可在 P1 后先行」的排序弹性随合并取消）
> 上游文档：[analysis-05 §1.f](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 修订记录：v2.1.0（随契约第二轮评审）——TC-P3-08 增 dispatch 回边环
> （V-21，spec-p8）的审计断言；其余内容零变更
> 状态：已冻结（随 CONTRACT v2.1.0，2026-09-21）

## 1. 阶段目标

1. run 树审计表 `workflow_runs`：**已随 P1 五表重构建齐全部列**（root_run_id /
   parent_run_id / parent_node_key / session_id / trace_id / workflow_version /
   mode / trigger / definition_snapshot，Alembic revision
   `r5a8c2e9d4f1_workflow_five_table_redesign.py`）；P3 只负责写入/读取，
   不再做任何 schema 迁移。
2. `workflow_node_runs` 表（节点级一行：attempt / iteration_index / sub_run_id）：
   **同样已由 P1 revision `r5a8c2e9d4f1` 建齐全部列**，P3 只写/读。
3. 持久化**下沉到引擎层**：`ports.py` 新增 RunRecorder 端口，宿主注入 DB 实现，
   覆盖三条路径（API execute / subworkflow 嵌套 / chatflow 包装），子流独立落库，
   废弃"日志字符串前缀拍平"（registry.py:324-335）。
4. LLMNode 调用带上 callbacks/config，接入 Langfuse（修复 AGENTS.md 红线违规，
   llm_node.py:184 现状裸 invoke）。
5. runs API 支持按 root_run_id / session_id 查询 run 树；旧端点保留一个迁移周期。
6. 顺带修正：per-workflow 串行锁改为按 run 隔离（analysis-05 §4.2）。

## 2. 范围外

- draft/published 发布门禁（P5）
- SSE 流式（P6）
- 前端 Trace 抽屉改造（下阶段，本阶段只保证 API 形态可用）

## 3. 冻结契约

```python
# app/workflow/ports.py（扩展）

class RunRecorder(Protocol):
    """引擎层审计端口。宿主注入 DB 实现；引擎不得 import app.core/app.models。"""

    def start_run(self, ctx: RunContext) -> None: ...
    def finish_run(self, run_id: str, result: RunResult) -> None: ...
    # RunResult 定义冻结于 CONTRACT v2 §4.11（v1 形态 + workflow_version/root_run_id 两列）
    def start_node(self, run_id: str, node_key: str, node_type: str,
                   inputs: dict) -> None: ...
    def finish_node(self, run_id: str, node_key: str, outputs: dict | None,
                    error: str | None, meta: NodeMeta) -> None: ...

@dataclass
class RunContext:
    run_id: str
    workflow_id: str
    workflow_version: int
    kind: str                     # chat | task
    mode: str                     # debug | release | single_node
    trigger: str                  # api | chat | subworkflow
    root_run_id: str              # 自身为根时 = run_id
    parent_run_id: str | None
    parent_node_key: str | None
    session_id: str | None
    trace_id: str
    definition_snapshot: str      # 本次运行的完整 YAML
    created_by: str | None

@dataclass
class NodeMeta:
    attempt: int = 1
    iteration_index: int | None = None
    sub_run_id: str | None = None # subworkflow 节点 -> 子 run
    span_id: str | None = None
    tokens: dict[str, int] | None = None
```

## 4. 数据模型（已由 P1 交付，本阶段无 Alembic migration）

> 裁决回写（2026-09-21）：审计两表 **`workflow_runs`（复数）与 `workflow_node_runs`
> 已随 P1 五表 redesign 由 Alembic revision `r5a8c2e9d4f1_workflow_five_table_redesign.py`
> 建齐全部 P3 列集**。原「workflow_run 扩列 / 新表 workflow_node_run / 存量回填
> （root_run_id = run_id）」的建表类任务视为 **P1 已交付**，P3 不再有 schema 迁移；
> 迁移器已删除、无生产存量数据，回填项一并作废。P3 只写/读这两张表。

```
workflow_runs（已存在，列集齐备）：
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
  status        VARCHAR(16)
  inputs        JSON  （脱敏 + 截断 500 字符/键，沿用现状规则）
  outputs       JSON  （截断 10000）
  error         TEXT NULL
  span_id       VARCHAR NULL
  started_at / finished_at TIMESTAMPTZ, duration_ms FLOAT
  tokens        JSON NULL
```

## 5. 任务卡（TC）

### TC-P3-01 RunRecorder DB 实现
- RED：`tests/integration/workflow/test_run_recorder.py`
  - start_run + finish_run 落一行 workflow_runs（全部列断言）
  - start_node/finish_node 落 workflow_node_runs；error 非空时 status=failed
  - inputs 脱敏（Authorization/password 头打码）与截断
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
- RED：`tests/unit/services/agents/test_chatflow_recorder.py`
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
  - 旧 `GET /workflows/{id}/runs` 扁平列表端点保留，响应加新字段（deprecation
    header：`Sunset` 一个版本周期）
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
  - dispatch 回边环（v2.1.0，V-21，spec-p8）：环跑 K 轮 → 每个环成员落
    K 行（同 node_key 多行，轮次不单独标注、按 started_at 升序可辨）；exit
    节点离环后，环外下游节点行在所有环行之后；max_cycles 命中时 run 级
    meta 记 `dispatch_max_cycles_hit` warning
- GREEN：cursor / Send 分发器把迭代上下文传给 recorder（NodeMeta.iteration_index）

### TC-P3-09 保留策略
- RED：debug 模式 run 可配置保留期（`WORKFLOW_DEBUG_RUN_TTL`，默认 7 天），
  清理任务只删 mode=debug
- GREEN：宿主侧定时任务（复用现有 scheduler 机制，若有；否则文档注明手动 SQL）

## 6. DoD

- [ ] 三条路径（API/subworkflow/chatflow）各有一条 integration 测试证明
      workflow_runs 落库且 root_run_id 串联正确
- [ ] 一次含子流的执行：`?root_run_id=` 查询返回完整树；子流节点行 sub_run_id
      指向子 run
- [ ] definition_snapshot 存本次执行所用完整 YAML（改定义后再跑不影响旧 run）
- [ ] Langfuse 中能看到 LLM 节点 span 且 trace_id 与 workflow_runs.trace_id 一致
- [ ] `make lint && make typecheck`；新增代码覆盖率 ≥ 80%
- [ ] 无新增 Alembic migration：审计两表已由 P1 revision `r5a8c2e9d4f1` 建齐
      （迁移器已删除，无存量数据回填项）
- [ ] loop 串行/并行与 fan-out 分支的 node_run 行齐全、iteration_index 正确（TC-P3-08）

## 7. 验收命令

```bash
uv run pytest -m unit tests/unit/workflow -k "api or runs"
uv run pytest -m integration tests/integration/workflow
make lint && make typecheck
make migrate
```

## 8. 前端对接契约预告

- runs 列表/详情响应新增：root_run_id/parent_run_id/parent_node_key/session_id/
  trace_id/workflow_version/mode/trigger + `nodes[]`（含 sub_run_id）
- Trace 抽屉升级：扁平时间线 → run 树（子流节点点击下钻 sub_run_id）
- 旧端点可用一个版本周期，前端切换后再删

## 9. 风险

- recorder 写库失败的容错：审计写失败不应中断业务 run（结构化日志告警 +
  best-effort），测试需覆盖"DB 不可用时 run 仍完成"
- execution_logs（JSON 列）与 workflow_node_runs 并存一个周期：迁移期前端旧
  渲染继续用 execution_logs，新前端用 node_run 行；P6 后清理旧列
