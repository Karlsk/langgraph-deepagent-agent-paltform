# Workflow P6-02 Single-node Debug Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **状态（2026-10-06）：计划已获用户批准，Task 0 EXP 及 Task 1–6 独立复核闭环；Task 7 待实施，完整产品未交付/验收。** 用户已批准 `51257b8` 的书面 spec/设计及其 §2 契约增补；最高契约已回写 v2.6.2。继承用户选择：当前 `workflow-reimp` 分支，逐任务新子代理实施和独立复核；不重新询问执行方式/worktree。用户另行确认本计划后开始实施；EXP 关闭前不写依赖它的执行器。

**Goal:** 在现有 v2 节点面板临时执行所选节点，以合法变量样例保留原表达式，并一次返回脱敏结果和请求内存子流过程，无定义/审计/会话持久化。

**Architecture:** 宿主只读装配临时根和钉选子流，私有目标校验复用原 validation/ref/拓扑规则。新建正式节点走 BaseNode Runnable，子 task 走请求专属 registry，统一注入有界内存 RunRecorder；宿主管理独立 worker 与 JSON 投影，前端只保留本次面板状态。

**Tech Stack:** Python ≥3.13、Pydantic v2、LangGraph/LangChain 1.x、FastAPI、SQLModel/PostgreSQL、Langfuse SDK 离线 exporter、Vue 3/TypeScript、Vitest。复用 uv.lock 与已安装依赖，不安装新框架或替换 Valkey。

**Spec:** [获批 P6-02 spec](../../changelog/workflow-reimp/spec-p6-02-single-node-debug.md) · [获批设计](../specs/2026-10-02-workflow-p6-02-single-node-debug-design.md) · [CONTRACT-v2 v2.6.2](../../changelog/workflow-reimp/CONTRACT-v2.md)。精确 HTTP 字段/枚举单点见 spec §3，计划不得自行增删。

## Global Constraints

- 仅 TC-P6-02-01..07 与 EXP-P6-02；五类可执行节点 llm/http/python/react/subworkflow、合法 loop body；loop 容器拒绝。根前驱/后继/条件/join/loop 调度零执行，P6-03/P7/P8 不提前实现。
- 已创建根允许未保存草稿；原表达式、正式解析/输出/安全/tracing/深度/次数规则保持。根只检查实际相关输入；子 task 完整引导及校验。无法证明相关原作用域时拒绝，不能改图或全量校验后筛错。
- 根/子流 `mode=single_node` 请求内存记录；不写定义三表、版本、引用、审计两表、镜像、Valkey、聊天或持久化 checkpoint，不提供查询/补读，不保存浏览器历史。真实模型/HTTP/工具行为及部署 tracing 仍生效。
- 预算 `min(WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS, definition.features.timeout)`，部署默认 600 秒；更短节点/子流期限有效。soft deadline 不强杀同步调用，超期返回 failed/TIMEOUT；断线不取消已启动工作、不自动重跑。
- 两入口实际入站上限默认 2,097,152 字节；过程默认 1,000 次 activation 及 2,097,152 字节；最终结果另 2,097,152 字节。收集时限额，标记/配对状态同样有界，展示超限不改业务终态。inputs/meta 文本 500、outputs/error 10,000 字符。
- 管理员 prepare/debug，各独立 `20 per minute` 默认限流；执行前 4xx/503 无执行，已启动业务失败 200/data.status=failed；宿主协议故障仍可 500。DTO extra=forbid，definition 复用现有容差。
- 公共 registry/GraphBuilder/BaseNode/RunRecorder/NodeDeps/RunContext/RunResult/resolver 签名及数据类不变；引擎仅自身/第三方，宿主 DTO/数据库/投影不反向导入引擎。所有新 imports 在文件顶部，structlog/tenacity/限流遵循 AGENTS.md。
- 每任务 RED→GREEN→REFACTOR、完整 unit/lint/typecheck；相关前端 Vitest/type-check/build。新增可执行代码覆盖率 ≥80%，最终同快照七维验收；零真实外网/LLM。
- 当前分支顺序实施。任务实施者不再委派；主代理依次派新的独立契约复核者、质量复核者，重要问题关闭后进入下一卡，最后一次整段复核及必要限定修复复核。不 push/merge/deploy/reset。
- 每次提交前检查 status/staged diff，只暂存本任务实际文件，不使用整个 app/tests 的无差别 git add。持久保存原始失败、命令/exit/source hash、复核及裁决代价，再清理本次临时 workspace；不能删除前阶段保留的测试资源。

## Review Focus

1. **迟到响应的错误旁路**：草稿修改后旧 422/401 仍可能通过全局拦截器弹错或改状态；Task 6 测 request generation/abort、旧 success/error 与认证不重发，当前面板和交互提示都不得被旧请求污染。
2. **“只读”装配的隐含写入**：现有 `_refresh_current_definition` 会更新全局 registry，既有 pg_engine fixture 会清表；Task 2/7 显式证明调试装配不调用这类路径，验收 fixture 只能建/清本次隔离样例，不能清已有数据。
3. **结果是有限 JSON 的前提失败**：Python/工具可产生 NaN、循环对象、巨大多层容器或危险 __str__；Task 3/5 在有界投影时显式省略，不调用任意对象 repr、不丢失真实终态，字节数包括多字节中文。
4. **外部 pin 变动与混用**：prepare 后新 PUT、同子流两版本、旧根、已删除当前根、无关损坏子流；Task 2/4 测精确版本隔离和相关范围，不因 hash 一样跳过事实复核或回退最新。
5. **身份只在 VarPool 看起来正确**：body 样例能读 index，但 NodeMeta 未标轮次，或子 deadline/collector 回到下一请求；Task 0/4 用真实 Runnable、子 registry 与重叠线程证明身份/父链/trace/期限及 finally reset。

## 文件与接口边界

| 文件 | 责任/任务 |
| --- | --- |
| `app/workflow/validation.py`、按需 `topology.py` | TC-01 私有目标分析、共享规则、绑定校验与引用描述；现有完整入口行为不变 |
| `app/schemas/workflow_debug.py` | TC-01 全部 HTTP DTO；spec §3 单点模型，不复制 DSL/RunResult |
| `app/services/workflow/node_debug.py` | TC-02 只读装配/hash/准备；TC-04/05 依赖组合、执行计划与 worker 生命周期 |
| `app/services/workflow/memory_run_recorder.py`、`debug_projection.py` | TC-03 请求内 RunRecorder 与字节预算/脱敏投影 |
| `app/workflow/single_node.py` | TC-04 私有隔离执行入口与纯内部 outcome；只依赖本包/第三方 |
| `app/workflow/graph_builder.py/registry.py/_audit.py/rules.py` | 仅必要共享私有引导/上下文/timeout 原因观察提取，不改公共接口或业务节点 |
| `app/workflow/api.py`、`app/core/config.py` | TC-05 两路由、DI、入站容量、部署项/限流 |
| `agent-web/src/api/workflow.ts`、`src/workflow/v2NodeDebug.ts` | TC-06 类型化 HTTP 调试客户端与返回 DTO |
| `agent-web/src/composables/useNodeDebug.ts`、`src/views/workflow/panel/NodeDebugPanel.vue` | TC-06 临时状态机、输入表单、结果与树 |
| `agent-web/src/views/workflow/{WorkflowDesignerView.vue,panel/NodeConfigPanel.vue}`、`src/utils/request.ts` | TC-06 画布/当前草稿接线及单次请求禁自动重发/失效处理；保持默认业务请求策略 |
| `tests/unit/workflow/p6_debug_fixtures.py` | TC-01 可重复纯 DSL 样例；合法引用、无关坏配置、body/子流，用现有 fake 能力配方 |
| `tests/integration/workflow/p6_debug_pg_fixtures.py` | TC-07 明确身份、隔离样例/事务与无持久化证明；不依赖清表 pg_engine |

宿主复用 DB recorder 的 `_sanitize` 及安全定位/节点 policy 的纯规则；仅必要时抽取宿主共享 helper，保留旧导出兼容。不得为了复用 import app.main、触发 lifespan 或复制 provider/tool/tracing 实现。私有 dataclass/方法是计划内部接缝，若调整名称须同步全部消费者和测试；不得借私有调整改变上述公共冻结。

## 验证环境与命令约定

从[已保留的完整环境/guard](../../changelog/workflow-reimp/evidence/p6-01b/verification-report.md)恢复本轮临时 wrapper `/private/tmp/p6-02-env.sh`，原始可读副本为 evidence/p6-01b/task-8 下 `p6-task8-env.sh.txt` 和 `network-guard.py.txt`；恢复后修正其所引用路径为本轮 workspace，先做负向 guard smoke。持久保存本轮 wrapper/guard 源码为文本及 hash；不能只设 UV_OFFLINE。若模板或缓存路径缺失，先恢复并验证，不尝试在线下载，不默默使用系统默认环境。

完整环境含 `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache`，已记录真实 tokenizer 缓存目录见[宿主环境交接](../../changelog/workflow-reimp/evidence/p6-01b/controller/backend-offline-env.md)。在 app 导入前确认真实 cl100k_base 可用，guard 覆盖 DNS/socket/SDK、psycopg/native pool/子进程；普通测试 `P6_ALLOW_PG=0`。离线 Langfuse 实验只在 mock transport/exporter 已安装的隔离作用域开启 SDK。

PG 只允许既有 `127.0.0.1:15449/workflow_fix01_test`、用户 `workflow_test`、容器 `codex-workflow-p6-db`、task label `workflow-p6-editor`、live Alembic `w9e5c1a7f3d4`，执行前只读核验；私有配置 `/private/tmp/p6-01a-test-env.sh` 不打印。`P6_ALLOW_PG=1` 仍禁止其余网络。不得先调用会清表的旧 fixture 再验证。新验收用独立样例事务/唯一测试 schema，SQL 与审计比较范围明确；迁移/清理等旧用例如需 broad 回归，应先证明 fixture 只作用本轮隔离 schema，不授权 public/已有业务数据清空。无法安全运行则保留 NOT_RUN 与影响面，不标全量通过。

以下命令约定在计划获批、环境 smoke 通过之后执行；每次真实 argv/环境与 exit 写入 `evidence/p6-02/commands.md`，不将模板当已运行证据。

```bash
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck
P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app
```

每任务另跑下方 focused pytest（同 wrapper、`P6_ALLOW_PG=0`；只有实库命令取 1）。frontend 在 agent-web 工作目录运行 `npm test -- <指定测试> --maxWorkers=2`，最终 `npm test -- --maxWorkers=2`、`npm run type-check`、`npm run build`；heavy backend/frontend 顺序执行。全量失败、warnings 与网络隔离准备失败原样保留，不冒充预期 RED。

## Task 0: 关闭 EXP-P6-02（先于依赖执行器）

**Files:** Create `tests/unit/workflow/test_p6_debug_exploration.py`、`docs/changelog/workflow-reimp/p6-02-exploration.md`；更新既有 api-exploration-1x 索引与 CONTRACT §7 状态。只测试/文档，不改产品。

**Interfaces:** 消费实际 BaseNode.build_runnable、registry._selected_versions、运行 ContextVar、_workflow_trace 与 fake 模型/离线 SDK。产出 EXP 的命令、依赖版本、断言、观察与适配配方；没有新产品函数或公开端口。

- [x] **Step 1: 编写表征探针。** 真实 Python/LLM Runnable 在 threadpool 调用，设置并复位 run/stack/active definition；body 私有 cursor 保存 index+1，NodeMeta 对外为 0；真实 subworkflow→pinned task→loop/并行完整执行，根/子身份和 parent_node_key 正确。两个重叠根分别追踪 callback/span/token，失败/soft timeout 后所有 token 回到原值。测试不以手工回调代替真实 SDK 链。

  `test_real_runnable_body_identity` 的记录器捕获真实 finish_node 参数，断言：
  ```python
  assert recorded_meta.iteration_index == 0
  assert recorded_meta.execution_id is not None
  assert recorded_ctx.mode == "single_node"
  assert _RUN_CONTEXT.get() is original_context
  assert _RUN_STACK.get() == original_stack
  ```
- [x] **Step 2: 运行探针并记录观察。** `uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -q`；期望全部表征成立。不存在的新实现不是 EXP RED，不为制造失败删除旧代码。观察偏差时只补探针/说明，不绕过节点模板。
- [x] **Step 3: 形成配方与门禁记录。** 记录已安装 API/版本、模拟游标的真实 channel、callbacks 合并、根栈/active-definition/deadline/reset 顺序和边界；如反例要求变更冻结行为，报告并等待裁决。EXP 只证明可行性。
- [x] **Step 4: 验证与独立复核。** 完整 unit/lint/typecheck，复核离线 guard、根/子链及失败清理；原始证据可读后才将索引和 CONTRACT 的 EXP 状态改 CLOSED。
- [x] **Step 5: 提交本任务明确文件。** conventional commit `test(workflow): close single-node debug exploration`；不得提交执行器产品代码或提前关闭 TC-04。

## Task 1: DTO、目标分析与字面绑定（TC-P6-02-01）

**Files:** Create `app/schemas/workflow_debug.py`、`tests/unit/workflow/{p6_debug_fixtures.py,test_node_debug_models.py,test_node_debug_validation.py}`；Modify `app/workflow/validation.py`，按需 `topology.py`。

**Interfaces:**

- HTTP DTO：`DebugPrepareRequest/DebugExecuteRequest/DebugBinding/DebugContext/DebugLimits/DebugRequirement/DebugWarning/DebugPrepareResponse/DebugRunView/DebugNodeView/DebugProjectionIssue/DebugResult/DebugProcessSnapshot`。公开请求/响应字段依 spec §3；`DebugProcessSnapshot` 是宿主内部 runs/nodes/process_incomplete/process_reasons/projection_issues 投影聚合，不新增 HTTP 顶层字段。
- 引擎私有 `_analyze_debug_target(definition: WorkflowDefinition, *, node_key: str, ctx: ValidationContext, allow_pin: bool) -> tuple[_DebugTarget | None, ValidationReport]`。`_DebugTarget` 持 `definition: WorkflowDefinition`、`node: Node`、`requirements: tuple[_DebugRequirement, ...]`、`loop_context: _DebugLoopContext | None`；后两纯描述 dataclass 字段对应 spec，不引用宿主 DTO。
- `_validate_debug_values(target: _DebugTarget, bindings: Sequence[tuple[RefPath, Any]], context: Mapping[str, Any]) -> tuple[dict[str, Any], ValidationReport]` 产出隔离业务 channel 样例/default/模拟历史视图；不包含宿主 secret 或伪造运行 ID，不执行节点。引用规则重用原 _RefSite/_RefScope 及字段检查。

- [x] **Step 1: 编写 RED。** `test_target_ignores_unrelated_bad_config` 断言所选合法 Python 与坏前驱执行配置、无关未 pin 子流共存时 report.ok；`test_target_rejects_ambiguous_related_scope` 和兄弟/下游/body 外/自引用负例断言现有精确码；`test_bindings_are_literal` 断言 `${x}`/{ref} 样例不二次求值，输入对象被节点读改后原 binding 不变；重复/父子路径、未用路径、bool-as-int、NaN、缺必填含默认、合法 null/缺失区分。对象只引用子字段与 whole-object 契约分别断言，prepare 的 binding_path 无歧义。

  `test_binding_missing_is_not_null`：
  ```python
  with pytest.raises(ValidationError):
      DebugBinding.model_validate({"path": ["input", "payload"]})
  binding = DebugBinding.model_validate({"path": ["input", "payload"], "value": None})
  assert binding.value is None  # DTO 能表达 null，声明类型是否合法另由目标校验决定
  ```
- [x] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_node_debug_models.py tests/unit/workflow/test_node_debug_validation.py -q`；新模型/行为缺失导致失败，不能把真实联网/依赖收集错误当 RED。
- [x] **Step 3: GREEN。** 实现 DTO 与上述纯适配、登记五诊断码。共享/ref helper 接收目标值位置/原拓扑相关事实，保留完整 validator 的默认调用与全部规则；不构造补边临时图，不全量预检再丢错误。body only index 默认 0/需 item、chat history/context 拒绝多余；source=config/host/generated 不允许 binding。
- [x] **Step 4: focused/回归并 refactor。** 新用例，加现有 `test_validation_refs.py/test_subworkflow_validation.py/test_var_pool.py/test_topology.py/test_chat_state.py`，完整 unit/lint/typecheck。复核 shared rules、相关/无关范围、literal/默认和模型容差。
- [x] **Step 5: 提交实际任务文件。** `feat(workflow): validate isolated node debug inputs`；产出接口/复核记录供 Task 2/3/4。

## Task 2: 只读事实、pin 与准备响应（TC-P6-02-02）

**Files:** Create `app/services/workflow/node_debug.py`、`tests/unit/workflow/test_node_debug_preparation.py`；仅必要时提取 API/store 中既有纯 policy/安全定位/provider 事实 helper，旧入口行为回归。

**Interfaces:**

- `PreparedNodeDebug`（宿主 frozen dataclass）含 `target: _DebugTarget`、`selected: dict[tuple[str,int],WorkflowDefinition]`、`definition_hash: str`、`limits: DebugLimits`。
- `_assemble_node_debug(session: Session, definition: WorkflowDefinition, *, workflow_id: str, node_key: str, allow_pin: bool, limits: DebugLimits, max_nesting_depth: int) -> tuple[PreparedNodeDebug | None, ValidationReport]`；readonly/no_autoflush、一致事实。prepare allow_pin=True，execute False。
- `_debug_definition_hash(definition: WorkflowDefinition) -> str` 按 spec UTF-8/sorted mapping/compact/finite JSON；`_debug_prepare_response(prepared: PreparedNodeDebug, report: ValidationReport) -> DebugPrepareResponse` 映射 Task 1 描述，不返回 secret 值。

- [x] **Step 1: RED。** 根不存在/key不存在、ID/version身份非法、old base 合法；未 pin prepare 选最高已提交并同步有效 outputs，execute 未 pin 422。同 ID 两版本、prepare 后 PUT、相关 child 损坏与无关 child 损坏区别，canonical hash 键序不敏感/数组序敏感/不含替身。spy 断言 zero create_node/model/tool、零 commit/flush/DB审计/镜像/cache、全局 registry 不变；保留原输入对象未改。

  `test_hash_canonicalizes_mapping_not_arrays` 复用现有 `p4_fixtures.leaf`：
  ```python
  left, right = leaf("debug"), leaf("debug")
  left.config, right.config = {"b": 2, "a": 1}, {"a": 1, "b": 2}
  assert _debug_definition_hash(left) == _debug_definition_hash(right)
  left.config, right.config = {"items": [1, 2]}, {"items": [2, 1]}
  assert _debug_definition_hash(left) != _debug_definition_hash(right)
  ```
- [x] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_node_debug_preparation.py -q`；装配/投影缺失失败。
- [x] **Step 3: GREEN。** 读取当前 root 存在性、依据快照、必要 source 契约和实际 child 完整闭包；只对本次执行节点装配能力事实/安全。source 节点只作契约/作用域证据，不执行或实例化；execute 不自动 pin。复用原快照读取/节点 policy/provider 校验规则，不调用 _refresh_current_definition/_preview_definition 整流路径。读事务不跨 Task 4 执行。
- [x] **Step 4: focused/回归并 refactor。** preparation 与现有 API validation/publish/version/policy 用例，完整 unit/lint/typecheck；复核无隐藏写入与敏感定位，错 pin 不回退最新。实库证明留 Task 7。
- [x] **Step 5: 提交实际任务文件。** `feat(workflow): prepare read-only node debug snapshots`。

## Task 3: 有界内存 RunRecorder 与投影（TC-P6-02-03）

**Files:** Create `app/services/workflow/{memory_run_recorder.py,debug_projection.py}`、`tests/unit/workflow/{test_memory_run_recorder.py,test_debug_projection.py}`；Modify DB recorder/宿主共享脱敏 helper 仅必要提取，保留原 `_sanitize` 路径与语义。

**Interfaces:**

- `MemoryRunRecorder(*, limits: DebugLimits)` 实现冻结四方法；`snapshot() -> DebugProcessSnapshot` 为有限脱敏副本。节点身份读 _NODE_META/_LOOP_ACTIVATION，只在请求内配对；所有共享 recorder 修改加锁，容量之外不记录无限跳过 ID 集合。
- `_project_debug_payload(value: Any, *, max_text: int, max_bytes: int) -> tuple[JsonValue | None, list[DebugProjectionIssue], bool]`：bool 表示整体省略，issue 也计字节；采用有界遍历/编码，不先全量 sanitize 巨物再测长度，不调用任意 repr/str。
- Task 4 在 `node_debug.py` 的 `_execute_node_debug(execution: NodeDebugExecution, *, deps: NodeDeps, max_nesting_depth: int) -> DebugResult` 中组合 `_SingleNodeOutcome` 与 `MemoryRunRecorder.snapshot()`；实际实现不另增私有 `_project_debug_result` 包装。`debug_projection.py` 只消费纯 payload/共享 DTO，不 import `node_debug.py`、PreparedNodeDebug 或执行器，避免服务与投影循环导入。Task 3 不预先声明或 import 尚不存在的 outcome，不复制 outcome。

- [x] **Step 1: RED。** 两线程同 key/不同 execution_id、同 run 多轮、不同 run/loop activation、child父链配对；1000 与 1001 activation、UTF-8 字节阈值±1、start/finish更新超限、已拒身份无新增旁路。输入/meta 500、输出/error 10000截断/secret文本与键脱敏，记录不可影响原对象。NaN/循环容器/抛错 __str__/深list/巨大object 明确省略；缺 finish 保留 running，collector异常标 incomplete且有根终态，根 failed partial 只作诊断。

  `test_result_budget_uses_utf8_bytes`：
  ```python
  projected, issues, omitted = _project_debug_payload(["界"] * 1_000, max_text=10_000, max_bytes=128)
  assert omitted is True
  assert projected is None
  assert any(issue.kind == "payload_omitted" for issue in issues)
  ```
- [x] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_memory_run_recorder.py tests/unit/workflow/test_debug_projection.py -q`。
- [x] **Step 3: GREEN。** 增量字节计账与有界配对；容量满停止接纳，已接纳更新预算不足省略payload保留可容纳身份/真实状态。root outcome 独立有界兜底，process_reasons 去重；outputs/diagnostic 共用独立 result_bytes，超限 null/result_omitted/issue；禁无界错误、meta/tokens/log副本和路径列表。
- [x] **Step 4: focused/回归并 refactor。** 新测试、既有 db recorder/SSE 脱敏用例，完整 unit/lint/typecheck。复核不写库、实际byte预算、非JSON安全性、线程配对与collector容错；不得改正式审计截断来迎合新测试。
- [x] **Step 5: 提交实际任务文件。** `feat(workflow): collect bounded in-memory debug records`。

**TC-03 收口边界：** 本节 Step 3 的 root outcome 与 outputs/diagnostic 组合已由 Task 4 按上述实际宿主接缝完成；勾选确认本卡 recorder/纯投影部分。独立 SPEC/QUALITY 的 I1 经 `42be9b6` 修复及限定复验关闭，见 [Task 3 收口](../../changelog/workflow-reimp/evidence/p6-02/controller/task-3-closure.md)。

## Task 4: 正式 Runnable 的隔离执行（TC-P6-02-04）

**Files:** Create `app/workflow/single_node.py`、`tests/unit/workflow/{test_single_node_execution.py,test_single_node_isolation.py}`；Modify host `node_debug.py/debug_projection.py`，按必要提取 graph_builder/registry/rules 的私有 helper；EXP 必须已 CLOSED。

**Interfaces:**

- `_SingleNodeOutcome`（引擎 frozen dataclass）含 `result: RunResult`、`failure_reason: Literal['EXECUTION_FAILED','TIMEOUT'] | None`、`diagnostic_outputs: dict[str,Any] | None`；不改 RunResult。`_execute_single_node(target: _DebugTarget, state: dict[str,Any], *, deps: NodeDeps, selected: Mapping[tuple[str,int],WorkflowDefinition], run_ctx: RunContext, timeout_seconds: int, max_nesting_depth: int) -> _SingleNodeOutcome`。
- 宿主 `_prepare_node_debug_execution(prepared: PreparedNodeDebug, request: DebugExecuteRequest, *, secrets_env: Mapping[str,str], created_by: str) -> tuple[NodeDebugExecution | None, ValidationReport]`；重新校验 bindings/context/hash/实际表达式，错误 report 在 worker/run 启动前映射422。`NodeDebugExecution`（宿主 frozen dataclass）含 `prepared: PreparedNodeDebug`、`state: dict[str,Any]`、`run_ctx: RunContext`。`_execute_node_debug(execution: NodeDebugExecution, *, deps: NodeDeps, max_nesting_depth: int) -> DebugResult` 只消费已通过的隔离执行计划，不持 DB session。
- 生成根身份/trace与 bootstrap 同源；pure预检允许预分配本次身份但不开始run/审计，真实执行使用同一身份。Task 1 业务channel加所需正式静态规则，复用 _normalize_chat_payload/_render_history_text/_state_var_default/_resolved_secrets 的纯逻辑，不能补无关必填 input。只解析实际所需宿主 secret；内存结果不包含解析 secret/原全量草稿。

- [x] **Step 1: RED。** 五正式类型在假能力下实际 Runnable 执行；根前后继spy=0。selected body index=0/用户index、foreach需item/while无item，NodeMeta同值；literal binding进实际node。subworkflow真实compiled task→task/body/fanout/parallel含两版本，深度根计1、chat/环/缺pin拒绝、子不继承root mocks/history/index。

  `test_real_python_single_node` 的 `prepared_python_execution: NodeDebugExecution` fixture 使用 leaf("debug")，经目标分析和纯执行准备、安全配置强制sandboxed后创建；断言实际 Runnable 的响应：
  ```python
  result = _execute_node_debug(prepared_python_execution, deps=NodeDeps(), max_nesting_depth=3)
  assert result.status == "success"
  assert result.outputs == {"value": "v1"}
  assert result.run_id == prepared_python_execution.run_ctx.run_id
  assert result.node_key == "emit"
  assert len(result.nodes) == 1
  ```
- [x] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_single_node_execution.py tests/unit/workflow/test_single_node_isolation.py -q`；执行器缺失失败。
- [x] **Step 3: GREEN。** 复用 EXP 配方新建正式节点；HTTP 私网开关同正式构造路径。局部 registry 明确内存 recorder、无 DB fallback/event sink，使用私有 selected-version 作用域；root不调整图 execute，不提取Answer/整流outputs。显式把本次 `_EVENT_SINK` 和 `_ANSWER_STREAM_POLICY` 置为 None，不能仅依靠 deps.event_sink=None，防止继承调用线程的 SSE ContextVar；finally 恢复进入前原值。成对reset stack/active/context/collector/loop/deadline/callbackpolicy等实际设置token。保留正式输出闸门；deadline事实用私有观察关联（不靠error文本猜TIMEOUT、不新增异常族），短child超期能正确分类。
- [x] **Step 4: 验证实际边界。** Event/Barrier控制两个重叠root及成功/异常后nextrequest，真实callback/离线trace/span/token；进入前已有 SSE sink/answer policy 时断言本次零事件且退出后原值恢复。单调假钟证明总600与草稿更短取min、child更短、已开始同步call返回后failed且后续节点零调用。collector投影失败不改业务；沙箱/SSRF/React限制/output mismatch真负例。focused加现有registry/nesting/deadline/loop/callback，完整unit/lint/typecheck。
- [x] **Step 5: 提交实际任务文件。** `feat(workflow): execute isolated single-node debug runs`；复核根/子身份、并发/期限reset、deps无隐含DB，复用模板而非execute(pool)。

**TC-04 收口：** 候选 `e56241f` 的 I1/I2 经 `555ea54` 修复及独立限定复核关闭。本卡收口时 Task5 的 HTTP、事务释放和 worker 尚待实施；现已按TC-05独立闭环，见 [Task 4 收口](../../changelog/workflow-reimp/evidence/p6-02/controller/task-4-closure.md)。

## Task 5: API 入站、DI 与断线生命周期（TC-P6-02-05）

**Files:** Modify `app/api/v1/agent_assets_common.py`（现有宿主DB DI私有factory裁决，接口不变）、`app/workflow/api.py`、`app/core/config.py`、`app/services/workflow/node_debug.py`；Create `tests/unit/workflow/{test_api_node_debug.py,test_node_debug_lifecycle.py}`。

**Interfaces:** 两新 async 路由消费 Task 1 DTO 与 Task 2/4 服务，路径/信封依 spec。`_read_debug_body(request: Request, *, max_bytes: int) -> bytes` 在JSON解码前累计真实bytes，超过即413；不能先由FastAPI完整解析请求体再查限额。host `NodeDebugWorkers.submit(action: Callable[[],DebugResult]) -> asyncio.Task[DebugResult]` 持活跃task至真实结束；`async wait(task: asyncio.Task[DebugResult]) -> DebugResult` shield客户端取消；仅生命周期集合，无查历史方法/缓存。execute 先消费 _prepare_node_debug_execution 的 report，ok 后才 submit；prepare 不提交任何执行任务。

- [x] **Step 1: RED。** prepare/debug 401/403/429/404/413/422/503均zero node/recorder；每个独立rate key、默认20/min。schema未知键、身份/hash/unpin/缺值、安全/provider问题定位无敏感回显。实际流式请求无Content-Length、虚假短头及UTF-8阈值±1；decode前413。runtime成功/failed/timeout/省略JSON含spec全部字段，200不把failed当success。

  `test_body_limit_before_json_decode` fixture `oversized_request: Request` 的 receive 分两块返回实际129字节、伪Content-Length=1，断言：
  ```python
  with pytest.raises(HTTPException) as rejected:
      await _read_debug_body(oversized_request, max_bytes=128)
  assert rejected.value.status_code == 413
  assert node_calls == 0
  ```
- [x] **Step 2: 验证 RED。** `uv run pytest -m unit tests/unit/workflow/test_api_node_debug.py tests/unit/workflow/test_node_debug_lifecycle.py -q`。
- [x] **Step 3: GREEN。** 新配置五个正整数量及两限流键；管理员DI、读事务worker，节点执行不持DB session。能力deps从宿主现有注入factories/resolver只读获取，clone新NodeDeps并明确替换recorder/event sink；tracing仍走正式宿主adapter，不import app.main/初始化全局。worker先启动并受跟踪再等待JSON；成功/异常finally删除引用，响应断线不取消底层调用。
- [x] **Step 4: transport/回归验证。** 实际ASGI receive/send断线而非仅mock AbortController：开始一次→断开→worker真正完成/失败→集合归零；late无自动重跑。终态交付serializer故障安全500；readonly事实异常503发生启动前。新测试及旧tasks/chat/SSE/auth/validation/publish，完整unit/lint/typecheck。复核无Valkey/DBrecorder/checkpointer旁路、fake能力只调用一次。
- [x] **Step 5: 提交实际任务文件。** `feat(api): expose temporary node debug endpoints`。

**TC-05 收口：** `2c12a69` 独立 SPEC/QUALITY均批准；同源码门禁、裁决及三个待最终处理Minor见 [Task 5 收口](../../changelog/workflow-reimp/evidence/p6-02/controller/task-5-closure.md)。只关闭本卡，Task6/7仍待完成。

## Task 6: 临时调试面板与请求失效（TC-P6-02-06）

**Files:** Create `agent-web/src/workflow/v2NodeDebug.ts`、`src/composables/useNodeDebug.ts`、`src/views/workflow/panel/NodeDebugPanel.vue`、`tests/composables/use-node-debug.spec.ts`、`tests/components/node-debug-panel.spec.ts`；Modify `src/api/workflow.ts`、`src/utils/request.ts`、Designer/NodeConfigPanel；extend `tests/request.spec.ts/tests/api/workflow.spec.ts/tests/views/workflow-designer-v2.spec.ts`。

**Interfaces:** `prepareNodeDebug(id: string, key: string, definition: WorkflowDefinitionV2DTO, signal?: AbortSignal): Promise<DebugPrepareResponse>`；`executeNodeDebug(id: string, key: string, request: DebugExecuteRequest, timeoutSeconds: number, signal?: AbortSignal): Promise<DebugResult>`；两者均通过统一request，execute timeout=(timeoutSeconds+15)*1000、单次config `allowAuthReplay=false`。
`useNodeDebug()` 返回 `phase: Ref<'idle'|'preparing'|'ready'|'running'|'finished'|'not_received'>`、prepared/result/fieldIssues的Ref、`prepare(definition: WorkflowDefinitionV2DTO, key: string): Promise<void>`、`execute(bindings: DebugBinding[], context: DebugContext): Promise<void>`、`invalidate(): void`。NodeDebugPanel 接 `definition/nodeKey/canEdit/draftInvalid`，草稿snapshot不回写Designer；仅选中未提交的坏文本阻止prepare，不把无关节点业务配置/完整publish门禁作为开关。

- [x] **Step 1: RED。** mounted输入准备→引用使用位置/类型/default/null→bindings/context→execute→duration/tree，prepare pin不触发PUT、不覆盖画布，重复点击一次调用。loop提示fulltask，未知禁调试，新建未保存先create；非管理员禁操作。binding_path父子共用、JSON校验与backend422定位，failed partial标诊断、截断/omit/incomplete/未收到区分。

  `executeNodeDebug uses explicit timeout and no auth replay` 复用现有 richWorkflow 与 requestMock：
  ```typescript
  const request = { definition: richWorkflow, definition_hash: '0'.repeat(64), bindings: [], context: {} }
  await executeNodeDebug('demo', 'emit', request, 600)
  expect(requestMock.post).toHaveBeenCalledTimes(1)
  expect(requestMock.post).toHaveBeenCalledWith('/workflows/demo/nodes/emit/debug', request,
    expect.objectContaining({ timeout: 615000, allowAuthReplay: false }))
  ```
- [x] **Step 2: 验证 RED。** 在agent-web运行 `npm test -- tests/composables/use-node-debug.spec.ts tests/components/node-debug-panel.spec.ts tests/request.spec.ts --maxWorkers=2`。
- [x] **Step 3: GREEN。** 实现单点TS DTO与typed API、generation+AbortController的本次snapshot状态；execute auth自动重发关闭，仅该请求选择。逐输入手工填写，不改原表达式。以普通文本/JSON展示输出，应用现有tokens/buttons/错误定位/notify约定，不注入HTML或新状态管理。
- [x] **Step 4: 时序/兼容验证。** 每种草稿修改（包括尚未提交的无效form/JSON编辑）、换node/workflow、close/unmount都同步invalidate；旧prepare/execute success/error和拦截器提示不得写新UI，abort不说已取消server。401无refresh+resend，别的请求原策略保留；network/timeout/500不重试。storage spies zero、audit/SSE/overlay查询zero。执行focused、前端全量/type-check/build及项目unit/lint/typecheck。
- [x] **Step 5: 提交实际任务文件。** `feat(web): add temporary node debug panel`；复核能调未保存草稿/无关坏配置、请求代次全覆盖与 no storage。

## Task 7: 实库/前后端产品链、最终复核与七维收口（TC-P6-02-07）

**Files:** Create `tests/integration/workflow/{p6_debug_pg_fixtures.py,test_p6_node_debug_product_chain.py}`、`agent-web/tests/fixtures/workflow-node-debug.json`、`agent-web/tests/views/workflow-p6-node-debug-cross-path.spec.ts`、`docs/changelog/workflow-reimp/evidence/p6-02/verification-report.md`；更新spec/设计/本计划/进度/候选清单/README/CONTRACT状态，仅按实际证据关闭。

**Interfaces:** 后端真实路由响应生成固定JSON fixture，不由frontend手写未来response；mounted前端使用同一fixture。每TC映射实际实现/测试/复核/command/hash，源码基准为本轮产品commit。实库spy/SQLproof与全局registry前后快照证明调试无写入；正式task/chat仍照常落审计。

- [ ] **Step 1: 建立非破坏性实库样例。** 先核验DB/容器/live revision，测试专属schema或事务内唯一ID样例；不得请求旧pg_engine清表fixture。记录基线定义/version/reference/audit/chat/checkpoint及SQL DML捕获，debug阶段用只读连接并监视绕路DbRunRecorder/缓存/镜像调用。覆盖prepare成功/失败、execute成功/失败/timeout/断线、pin新PUT对照和root拒绝；只清本轮样例，保留既有数据。

  `test_debug_route_writes_no_workflow_tables` 以隔离样例 client 调实际路由；捕获器只保存SQL动词/表名，禁止保存参数或原SQL含值：
  ```python
  assert response.status_code == 200
  assert response.json()["data"]["status"] == "success"
  assert workflow_table_digests_after == workflow_table_digests_before
  assert captured_workflow_dml == []
  assert formal_registry_snapshot_after == formal_registry_snapshot_before
  ```
- [ ] **Step 2: 产品链发现缺口则TDD修复。** `P6_ALLOW_PG=1 bash /private/tmp/p6-02-env.sh uv run pytest -m integration tests/integration/workflow/test_p6_node_debug_product_chain.py -q`；实际正式node/child graph+fake模型/tools/离线SDK、两重叠根、serial/parallel childloop/fanout/body、capacity/SSRF/sandbox；新增缺口先RED，再限定修复。实库不仅查询零row，还证明无写端口/SQL旁路。
- [ ] **Step 3: 前后端契约联测及同快照回归。** 从后端fixture生成测试写出当前成功/失败/incomplete结果，经mounted node panel执行同原草稿；运行cross-path及前端全量/type/build。后端完整unit/compile/lint/typecheck、冻结公共接口/依赖AST门禁及workflow相关integration。共享validation/topology/registry改动要求完整相应旧回归；实库broad运行前确认所有fixture不会清public，否则先隔离。未能安全运行的必需检查为NOT_RUN，不能凭新用例数量关闭。
- [ ] **Step 4: 覆盖率与性能证据。** backend：`P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit --cov=app --cov-report=json:/private/tmp/p6-02-unit-coverage.json -q`；PG追加使用独立coverage文件不覆盖unit。frontend：`npm test -- --maxWorkers=2 --coverage --coverage.reporter=json --coverage.reporter=text`。按diff新增可执行行报告≥80%、文件/未覆盖行/分母/源码hash，同时报告整体，禁止用全repo平均掩盖新代码。fake相同输入规模/并发、接纳节点与投影bytes对照，collector停止后计账不增长、worker结束释放；不声称生产model/SLO或硬内存上限。
- [ ] **Step 5: 整段独立复核与正式验收。** reviewer覆盖完整diff/原spec/五项Review Focus/冻结签名，重要问题按SDD限定修复和复核；保留每任务及整段review/rulings原文。**在清理执行器临时workspace前**持久保存raw命令/exit/EXP/source hashes/任务映射/裁决代价，主代理核对可读性，再将同一快照交rdp-verification七维验收。缺强制证据、重要缺陷或环境阻断不判PASS。
- [ ] **Step 6: 文档收口及提交。** 七维通过后同步spec实际DoD/进度/navigation/CONTRACT§13与报告，保留历史失败和环境限制，EXP仍仅可行性；P6-03/P7/P8不提前关闭。提交具体交付文件 `docs(workflow): close P6-02 debug acceptance`，然后才进入finishing-a-development-branch；继承不push/merge/deploy，保留当前分支交付。

## 任务映射、批准与自查

| 原任务 | 本计划 | 核心验收 | 当前状态 |
| --- | --- | --- | --- |
| EXP-P6-02 | Task 0 | 真实Runnable/SDK/thread/body/child/deadline/reset配方 | CLOSED，独立复核闭环 |
| TC-P6-02-01 | Task 1 | DTO/合法作用域/绑定/literal/默认与类型 | 已实施/独立复核，见 Task 1 收口记录 |
| TC-P6-02-02 | Task 2 | readonly装配/pin/hash/base/零隐藏写入 | 已实施/独立复核，见 Task 2 收口记录 |
| TC-P6-02-03 | Task 3 | 有界recorder/投影/真实身份/非JSON/容错 | 已实施/独立复核，见 Task 3 收口记录 |
| TC-P6-02-04 | Task 4 | 五节点/body/完整子task/安全/tracing/并发/期限 | 已实施/独立复核，见 Task 4 收口记录 |
| TC-P6-02-05 | Task 5 | 管理员API/bytes/状态/断线worker/释放 | 已实施/独立复核，见 Task 5 收口记录 |
| TC-P6-02-06 | Task 6 | 临时面板/代次/认证不重发/零storage | 已实施/独立复核，见 Task 6 收口记录 |
| TC-P6-02-07 | Task 7 | 实库与mounted联测/强制门禁/coverage/独立复核/七维/收口 | 未实施 |

立项时主代理inline自查（历史记录）：spec各节映射到表中任务；内部类型生产/消费名称一致、HTTP细则仍单点引用；五项Review Focus均有归属测试，任务按依赖顺序且有独立拒绝/批准边界。scope与旧pg_engine清表、401重发、nonJSON/UTF-8、body身份、短child deadline风险已明确落实为验收，不靠“自行处理边界”推进。当时没有运行上述产品命令或关闭任何EXP/TC；当前完成状态以本表及后续Execution Gate为准。

**Execution Gate:** 用户于 2026-10-02 确认本计划，执行授权已生效；当前 Task 0 EXP 已关闭，Task 1–6 已完成实施及独立复核；[Task 6 收口](../../changelog/workflow-reimp/evidence/p6-02/controller/task-6-closure.md)记录源码、门禁及待最终复核的非阻塞 Minor，后续最终复核仍须处理。已选择的执行方法与当前分支继续有效，不重问偏好。计划批准后先Task 0门禁，再逐卡实施；遇到需改变冻结契约的实际反例，报告冲突并仅暂停受影响工作，不以工程自主判断替代用户批准。
