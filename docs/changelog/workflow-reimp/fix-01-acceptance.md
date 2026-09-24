# Fix-01 实测验收与后续交接

日期：2026-09-25（Asia/Shanghai；日志时间为 UTC）。分支：`workflow-reimp`。
审查基线 `1725133`；Task 12 当时检查的 HEAD 为 `6bf0d77`，包含的工作区改动随后提交为 `f3704b4`。
§1–§7 保留 Task 12 实施时的历史证据，不能当作本次最终波次的新结果。
整分支首轮终审在 `f3704b4` 提出 I1–I5；本次合并修正及最新验证见 §8。
**最终独立审查已闭环（2026-09-25）**：首轮整分支审查后，唯一一次 scoped 复核确认 I1–I5 全部 ADDRESSED，
Spec PASS / Quality APPROVED / Ready to merge；M1/M2 为非阻塞维护项。完整原文见 [最终评审归档](fix-01-final-review.md)。
未 merge/push/deploy，未对用户开发或生产数据库执行 reset。

## 1. 实施提交与环境

| 范围 | 已有提交 |
| --- | --- |
| 契约 / 原生 EXP | `5f8f920` / `b9367fa` |
| DB 真源 / sync / 懒编译 | `b4ef840` / `f188f27` / `9838ce4` |
| 隔离 / 拓扑（含复审修正） | `0636784` / `c1febe0`、`ac7e631` |
| fan-out / loop / 引用与 Python | `4aedc65` / `2c48d7e` / `254e42c` |
| 时间戳与维护工具（含目标绑定修正） | `f7c21d6`、`6bf0d77` |

本次只将私有保存/删除适配器改名为 `_save_definition_committed` / `_delete_definition_committed`，
清除 `_result\b` 字面门禁命中；公开签名、事务及 DB 成功边界不变。补充 tracked YAML/执行测试、
真实锁等待观察、SSRF 测试 Engine.dispose 和旧沙箱集成夹具的隔离 DB 绑定。

环境为 macOS、Python 3.13.11、LangGraph 1.2.11、langgraph-checkpoint 4.2.0、
langchain-core 1.5.4、Pydantic 2.11.1。使用现有锁定运行环境，不做依赖升级。
所有测试使用本机已校验的 tokenizer 缓存，无付费 LLM eval 或真实外部 HTTP/LLM。
PostgreSQL 验收仅使用临时容器 `codex-workflow-fix01-db`：`127.0.0.1:15439/workflow_fix01_test`，
用户 `workflow_test`；tmpfs、无宿主数据挂载。API 集成覆盖 `get_db_session`，并发 worker 各自持 Session。
镜像均位于 pytest 临时目录。reset/migration 夹具还验证精确 endpoint/user 与实际 current_database；
真实 CLI 的五个 POSTGRES_* 值从已验证 Engine 派生，复制到临时 app 根运行，清空 PYTHONPATH，
冲突的宿主环境不能重定向 reset 或 CLI。所有数据库测试通过正式 sandbox escalation 运行。

复现前缀（仅用于上述临时测试数据库；临时测试凭据）：

```bash
export UV_CACHE_DIR=/private/tmp/codex-uv-review-cache
export UV_NO_SYNC=1
export TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
export APP_ENV=test
export POSTGRES_HOST=127.0.0.1
export POSTGRES_PORT=15439
export POSTGRES_DB=workflow_fix01_test
export POSTGRES_USER=workflow_test
export POSTGRES_PASSWORD=workflow_test_local
export WORKFLOW_TEST_DATABASE_URL=postgresql+psycopg2://workflow_test:workflow_test_local@127.0.0.1:15439/workflow_fix01_test
```

前三项用于全部 Python 检查；APP_ENV/POSTGRES/WORKFLOW_TEST_DATABASE_URL 显式用于 PostgreSQL 集成命令。
UV_NO_SYNC 仅固定已有环境，不屏蔽警告。独立 coverage 文件避免并行进程覆盖证据。

## 2. Task 12 历史检查实测

以下均在最后一次源码/测试修改与格式化后执行；退出码均为 0。没有失败或 skipped 测试。
176 deselected 是全项目 `-m unit` 对非单测标记的正常筛选，不是 skip；非 workflow 的真实服务集成不在本次范围。

| 标识 | 实际命令（使用以上前缀） | 实际结果 | 完整日志 |
| --- | --- | --- | --- |
| W | `uv run pytest -m unit tests/unit/workflow` | **1575 passed**，12.95s，0 warnings | `/private/tmp/task12-workflow-unit-final.log` |
| U | `COVERAGE_FILE=/private/tmp/task12-fullunit.coverage uv run pytest -m unit --cov=app --cov=scripts --cov=alembic --cov-branch --cov-report=json:/private/tmp/task12-fullunit-coverage.json` | **2515 passed, 176 deselected, 373 warnings**，65.11s | `/private/tmp/task12-fullunit-final.log` |
| I | `COVERAGE_FILE=/private/tmp/task12-integration.coverage uv run pytest -m integration tests/integration/workflow --cov=app --cov=scripts --cov=alembic --cov-branch --cov-report=json:/private/tmp/task12-integration-coverage.json` | **117 passed**，18.50s，0 warnings | `/private/tmp/task12-integration-final.log` |
| C | `COVERAGE_FILE=/private/tmp/task12-workflow.coverage uv run pytest -m unit tests/unit/workflow --cov=app/workflow --cov-branch --cov-report=term-missing --cov-report=json:/tmp/workflow-fix01-coverage.json` | **1575 passed**，20.91s，0 warnings | `/private/tmp/task12-workflow-coverage-final.log` |
| L/T | `make check`（依次执行 `make lint` / `make typecheck` 的相同 ruff/pyright 命令） | All checks passed；**0 errors, 0 warnings, 0 informations** | `/private/tmp/task12-check-final.log` |
| D | `git diff --check` | 无输出，exit 0 | 本次工作区检查 |

目录式 coverage selector 按执行约束使用，避免 host import 副作用导致 dotted-module 统计失真。
临时日志只是附加来源，本文件保留命令、实测结果、测试名与范围，不依赖临时日志长期存在。

### 覆盖率

合并三个本次 coverage 文件：

```bash
COVERAGE_FILE=/private/tmp/task12-combined.coverage uv run coverage combine --keep /private/tmp/task12-fullunit.coverage /private/tmp/task12-integration.coverage /private/tmp/task12-workflow.coverage
COVERAGE_FILE=/private/tmp/task12-combined.coverage uv run coverage json -o /private/tmp/task12-combined-coverage.json
```

新增/修改行统计方法：解析 `git diff --unified=0 1725133 -- app scripts alembic` 的新增行号，
与 coverage JSON 的 executed_lines / missing_lines 取交集；不把注释、YAML、测试行算进分母，
不排除未执行的新增生产行。Task 12 单独以 `6bf0d77` 为基线，同法统计。

- **Fix-01 新增可执行行：1317/1368 = 96.27%**，超过 80%；起点在新增行内的分支弧 **447/478 = 93.51%**。
- **Task 12 新增可执行行：5/5 = 100%**（api 1/1、store 4/4，均为私有重命名）；无新增条件分支。
- 单独 W/C 工作流总覆盖：语句 **3787/4055 = 93.39%**，分支 **1109/1220 = 90.90%**；coverage 综合显示 **93%**（92.82%）。
- 合并 app/scripts/alembic 总覆盖：语句 **10632/12085 = 87.98%**，分支 **2404/2970 = 80.94%**；综合 **86.59%**。这是宽目录总量，不冒充新增代码指标。

| 修改生产文件 | 新增行已覆盖/总数 |
| --- | --- |
| `alembic/env.py` | 0/2 |
| `alembic/versions/s6b9d3f0a5c2_workflow_timestamp_alignment.py` | 13/13 |
| `app/main.py` | 6/6 |
| `app/models/workflow_definition.py` / `workflow_run.py` | 7/7；5/5 |
| `app/services/agents/chatflow_graph.py` / `workflow_bridge.py` | 2/2；59/60 |
| `app/workflow/api.py` / `store.py` | 91/98；241/254 |
| `catalog.py` / `graph_builder.py` / `logging_conf.py` | 3/3；192/196；1/1 |
| `nodes/base.py` / `nodes/loop_node.py` / `registry.py` / `state.py` | 6/6；52/53；25/25；4/4 |
| `topology.py` / `validation.py` / `var_pool.py` | 306/306；137/142；8/8 |
| `scripts/reset_workflow_history.py` | 159/177 |

Alembic env 的两个新增导入在真实 migration 子进程运行，未被本进程 coverage 计入，仍保守记作 0/2。
CLI bootstrap 等子进程代码同样不冒计覆盖。明细来源 `/private/tmp/task12-changed-coverage.json`。

## 3. 十五项裁决的实际验收映射

每行结果均为 **2026-09-25 W/U/I 对应检查 PASS**；正例与反例由下列已存在的测试实际执行。
省略目录的单测文件均在 `tests/unit/workflow/`，数据库测试在 `tests/integration/workflow/`。

| 决策 | 生产落点 | 正反测试与可观察结果 | 命令 |
| --- | --- | --- | --- |
| 1 DB 真源/尽力镜像/手动 sync | `store.py`、`api.py` | `test_fix01_persistence.py::test_commit_failure_preserves_database_registry_and_mirror`、`test_mirror_failure_does_not_fail_committed_save`；`test_sync_api.py::test_same_hash_does_not_replace`、`test_api_report_zero_db_writes_registry_calls_and_worker_io`、`test_api_database_outage_is_sanitized_503`；DB 失败不发布、镜像失败不回滚、dry-run 零写 | I |
| 2 仅定义启动/成功懒编译缓存 | `workflow_bridge.py`、`registry.py`、`api.py` | `test_server_bootstrap.py::test_bootstrap_uses_only_db_and_never_compiles_unknown_plugin`、`test_bootstrap_isolates_corrupt_rows_without_mirror_fallback`；`test_registry.py::test_failed_compile_can_retry_and_concurrent_first_use_shares_complete_graph`、`test_eager_failed_replacement_keeps_previous_definition_and_graph`；未知草稿可读、错误不缓存、active graph 隔离 | W/U |
| 3 输入可变对象隔离 | `var_pool.py`、`graph_builder.py` | `test_var_pool.py::test_nested_values_are_detached_at_every_boundary`、`test_read_mutation_never_writes_state`、`test_setters_capture_nested_values`；`test_graph_builder.py::test_initial_states_isolate_nested_run_boundaries`；真实 get/set/drain/派生池、payload/config/default 不串写，写守卫保留 | W/U |
| 4 推导结构化 fan-out 屏障 | `topology.py`、`graph_builder.py` | `test_fanout.py::test_unequal_fanout_with_inner_condition_joins_once`、`test_nested_completion_tokens_reset_each_ordinary_round`、`test_loop_branch_completes_only_after_cursor_exit`；`test_topology.py::test_crossing_join_is_rejected`；并行确实重叠，非法交叉拒绝 | W/U |
| 5 禁同图嵌套/task 独立边界 | `topology.py`、既有 runner port | `test_topology.py::test_all_direct_loop_nesting_is_forbidden` 四组合；`test_samples.py::test_tracked_task_child_loop_composes_independent_graphs` 四组合；`test_registry_nesting.py::test_loop_task_boundary_has_independent_cursor_outputs_and_budget`；合法 task child 独立池/预算，完整 P4 未交付 | W/U |
| 6 并行 N 上限/预分发/排序 | `nodes/loop_node.py` | `test_loop_parallel.py::test_parallel_limit_preflight`、`test_reverse_conditional_completion_is_index_sorted`、`test_parallel_cap_covers_whole_child_without_throttling_outer_branch`；N+1 raise 零 body、truncate 仅 N，N 不误报、乱序仍有序 | W/U |
| 7 非法 ref 结构化 REF_INVALID | `validation.py` | `test_validation_refs.py::test_fix01_invalid_ref_reports_exact_value_site`、`test_fix01_valid_value_site_counterparts`；`test_api.py::test_fix01_invalid_ref_positions_real_put`、`test_fix01_valid_ref_positions_real_put`；递归位置、模板转义与脱敏 422 | W/U |
| 8 显式条件 body DAG | `topology.py`、`graph_builder.py`、`loop_node.py` | `test_topology.py::test_body_order_is_edges_not_member_or_node_order`、`test_multimember_body_requires_explicit_edges`、`test_plain_body_fanout_has_specific_code`；`test_examples.py::test_fix01_examples_execute_selected_paths_and_join_once` 两种 YAML × 串并；两条选择路径、唯一末节点、无隐式补链 | W/I |
| 9 删除保留历史/重建 max+1 | `store.py`、`api.py` | `test_fix01_persistence.py::test_delete_keeps_history_and_recreate_continues_versions`、`test_server_assigns_version_before_render`、`test_concurrent_first_saves_allocate_unique_versions`、`test_delete_commit_failure_keeps_current_state`；版本正文一致、独立 Session 分配唯一 | I |
| 10 inputs 禁自身/完成后条件可读 | `validation.py`、`topology.py` | `test_validation_refs.py::test_fix01_self_reference_depends_on_evaluation_phase`、`test_fix01_exclusive_merge_rejects_optional_predecessor_output`、`test_fix01_body_cannot_read_owning_loop_completed_output`；当前求值时刻保证已产生才可读 | W/U |
| 11 Python 同步顶层 main / 参数 | `validation.py` | `test_validation.py::test_fix01_main_binding_must_match_callable_entry`、`test_fix01_main_module_rebinding_rejected`、`test_fix01_executed_class_globals_follow_module_binding_scope`；`test_api.py::test_fix01_python_entry_rejected_before_save_policy`；keyword-only 可用、positional-only/*args/**kwargs/显式覆盖拒绝，运行期输出门仍保留 | W/U |
| 12 普通环唯一入口 | `topology.py`、`graph_builder.py` | `test_topology.py::test_cycle_entry_is_semantic_and_stable`、`test_cycle_multiple_external_entries_are_rejected`、`test_completed_join_does_not_make_later_exclusive_returns_coactive`；`test_validation_refs.py::test_fix01_cycle_refs_follow_entry_point_not_node_order`；重排 nodes 不改变语义，多入口拒绝 | W/U |
| 13 条件时机/零轮 | `validation.py`、`loop_node.py` | `test_loop_node.py::test_loop_business_conditions_run_once_at_the_correct_boundary`、`test_empty_loop_calls_its_successor_once`；`test_validation_refs.py::test_fix01_loop_boundary_only_reads_guaranteed_current_products`；首轮前只读外部、正常边界读当前轮、empty/precheck collected=[] | W/U |
| 14 显式历史 reset/版本1基线 | 增量 revision、ORM、`reset_workflow_history.py` | `test_history_reset.py::test_dry_run_changes_no_rows_or_files`、`test_apply_preserves_business_and_other_modules`、`test_preflight_blocks_without_deleting`、`test_failure_after_deletes_rolls_back_entire_transaction`、`test_cli_subprocess_uses_temporary_mirror_root`、`test_reset_fixture_replaces_conflicting_ambient_before_connection`；`test_workflow_timestamp_migration.py::test_incremental_migration_preserves_rows_and_utc_instants`；真实 PG、旧 pin 阻断、UTC instants/表 OID 保留 | I |
| 15 完整覆盖/实际 collected/多终端合并 | `base.py`、`state.py`、`loop_node.py`、`graph_builder.py` | `nodes/test_base.py::test_empty_outputs_replace_previous_optional_value`；`test_loop_node.py::test_alternating_body_paths_do_not_leak_previous_outputs`、`test_successful_empty_body_output_is_collected`、`test_failed_round_does_not_append_success_and_cleanup_is_checkpointed`；`test_fanout.py::test_parallel_terminal_fields_merge_and_duplicate_providers_reject` | W/U |

### 八个新增 422 code 与组合审查重点

`test_api.py::test_fix01_all_new_codes_real_put_422_and_valid_counterpart` 覆盖每个新码的真实 PUT 失败及修正成功：
`REF_INVALID`、`GRAPH_TOPOLOGY_INVALID`、`GRAPH_JOIN_AMBIGUOUS`、`LOOP_NESTING_FORBIDDEN`、
`LOOP_BODY_INVALID`、`LOOP_CONFIG_INVALID`、`CYCLE_ENTRY_AMBIGUOUS`、`REF_NOT_GUARANTEED`。
422 前不持久化，既有更具体错误码不叠加通用 issue。

五项 Review Focus 均有生产回归：迟到发布不复活（`test_delayed_publication_cannot_resurrect_deleted_definition`）、
不等长内部条件 join（`test_unequal_fanout_with_inner_condition_joins_once`）、隔轮未选分支清理
（`test_alternating_body_paths_do_not_leak_previous_outputs`）、深对象 get→set→drain 隔离
（`test_nested_values_are_detached_at_every_boundary`）、main 绑定（`test_fix01_main_binding_must_match_callable_entry`）。
以上为当时的测试证据；后续整分支审查及修正复核已完成，实际范围与结论见 [最终评审归档](fix-01-final-review.md)。

DB/registry/mirror 注入测试还包括 `test_registry_publication_failure_does_not_fail_commit`、
`test_postcommit_reload_failure_keeps_success_and_attempts_mirror`、`test_postcommit_sync_outage_keeps_baseline`、
`test_commit_failure_rolls_back_history_and_baselines`；提交失败与提交后失败保持不同结果。
三类 sync 竞态现在先从独立 PG observer 观察 `pg_locks` 同一 advisory key 的 ungranted 等待，
并用 `pg_blocking_pids` 确认阻塞者为已知 holder，再允许保存/删除/原子替换继续。
不再用“worker 发出 Event”冒充实际锁等待；holder PID 取自实际持锁连接，避免 Session rollback/rebind 换连接误判。
等待有 8 秒上限，paused writer 有 finally release；首次创建、重建和读取仍各用独立 Session。

### 原生实验与生产编译器分开记账

`test_fix01_experiments.py` 的 **39 项 native 实验**随 W/U/C 再次通过，原生门控 CLOSED。
它们不替代真实 GraphBuilder 回归：`test_compiler_long_chain_has_finite_measured_budget`、
`test_compiler_ordinary_cycle_cost_counts_each_round`、`test_actual_serial_conditional_budget`、
`test_actual_parallel_parent_and_child_budgets`、`test_longer_conditional_child_path_uses_longest_budget`。
真实步数要求 `limit=S` 失败、`S+1` 成功；冻结 W+1 与子图 B+1 保留，合成 completion/join/cursor 入账。
`test_resolved_build_keeps_default_created_cycle_budget_after_replacement` 覆盖持有旧图的独立账本。
`test_conditional_child_checkpoint_resume` 使用真实 MemorySaver/interrupt：只收集完成实例，
但中断前副作用可能重放，不能宣称恰好一次或 P3 审计已经接线。

## 4. 样例与 Task 12 RED/GREEN

- `app/workflow/config/examples/conditional_loop.yaml`：重排 body 成员，edges 决定 choose→left/right→finish，
  暴露 collected；两轮选择不同分支。`unequal_fanout.yaml`：短普通分支与含条件 body 的 loop 分支汇合。
  两份都没有外部调用；原有三个 LLM/HTTP 例子仍只编译，不执行远程请求。
- `tests/fixtures/workflow/fix01/`：conditional、unequal fan-out、task parent/child，以及 malformed body/ref/topology、
  same-graph nested loop 负例。全为 tracked 文件；ignored user YAML 不承担必需回归证明。
- 旧 nesting 和 counter 测试已在 Tasks 7/9 改为明确拒绝或当前 index，Task 12 保留并在 W/U/C 重跑；
  没有通过删除旧测试、沿用上一轮自身 outputs 或跳过用例来取得通过。
- 样例交付 RED：先扩展样例/负例清单，样例缺失导致 **14 failed, 43 passed**；补齐 YAML 后
  store/API/SSRF/样例定向 **303 passed**。这是 artifact 缺失证据，不冒充新生产行为缺陷。
- 私有命名 gate：修改前 `_result\b` **6 hits**，修改后 **0 hits**；行为由保存/sync 回归验证。
- SSRF fixture 的原始单变量离线 GC 探针 **1 warning → dispose 0**；本次仅修改 fixture finally 后
  同一探针 **1 passed、1 Engine、0 captured warnings**。它只证明一个来源，不能归因所有警告。
- 追加的旧沙箱夹具隔离 RED：将宿主 engine 设为不可用后 `test_guarded_pipeline_does_not_use_ambient_host_engine`
  **1 failed, 5 deselected**（readback 未绑定），未连接其他目标。绑定 API/readback 到 guarded pg_engine 后
  全模块 **6 passed**，仍执行真实限制子进程。该模块今后必须显式配置 WORKFLOW_TEST_DATABASE_URL。
- 修改后的保存/sync 定向 **41 passed**；样例/task-child/端到端定向 **77 passed**。
  最后源码完成后才运行 §2 的完整验收，不复用上述定向计数作为最终结果。

## 5. CONTRACT §10 机器门禁

实际运行 CONTRACT §10 全部 15 条 rg 命令（包含 V2 的第二段过滤，R5 使用原 `-nUP` 跨行 regex），
每条最终 **exit 1 / 0 matches**，exit 1 按 rg 的“无匹配”解释，执行错误并非成功。
覆盖：退役迁移名、单数表名、V2 命名、schema 1、越界 app.core import、yaml.load、明文 YAML 凭据、
inherit_input、ConstSpec/TemplateSpec、resolve_dot_path、旧 placeholder、全局 messages、dual_write/state_keys、
`_result\b`、节点 str.format。没有修改 regex 或新增豁免。

继承门禁 `clear_execution_history` 在 registry 为 0、非 cli.py 的 `print(` 为 0。
整个 CLI 的字面 print 仍为 **3**，均为既有 G8 JSON envelope 输出例外（cli.py:103/150/164）。
旧领域字段扫描 `circle_|planner_|worker_|reflector_|current_node` 有 **1**：
ports.py:87 `Neo4jQueryPort.current_node` 是最高契约 §4.12 的公开签名，不是业务字段特判。
这些例外如实保留；不能将所有历史宽泛扫描写成零匹配。命令/逐项输出保留于
`/private/tmp/task12-machine-gates.json` 与 `.log`，正文 regex 单一来源仍是 CONTRACT §10。

## 6. 运维交接

日常 POST `/api/v1/workflows/sync` 用管理员身份调用，例如：

```json
{"workflow_ids": ["demo"], "dry_run": true}
```

响应 data 示例（缺失镜像的 dry-run；示意 hash，实际返回 SHA-256）：

```json
{"dry_run":true,"ok":true,"summary":{"unchanged":0,"created":0,"updated":0,"would_create":1,"would_update":0,"orphan":0,"failed":0},"items":[{"workflow_id":"demo","version":3,"status":"would_create","db_hash":"<sha256>","disk_hash":null,"error":null}]}
```

| 状态 | 含义 |
| --- | --- |
| unchanged | 当前三表规范 hash 与磁盘一致，不替换 |
| created / updated | 非 dry-run 已创建缺失镜像 / 原子替换不同镜像 |
| would_create / would_update | 只比较，零 DB/registry/文件/版本写入 |
| orphan | 文件存在而 DB 当前定义不存在；保留文件，不导入/删除；version/db_hash=null |
| failed | 单项失败，HTTP 200 且 ok=false；error 为稳定脱敏码 |

非法或空 ID 列表返回 422；省略/null 扫描 DB 与受管理镜像并集；DB 整体不可用 503。
单项失败不终止其他项，summary 总含七个计数器。接口不接受任意路径，不隐含后台任务或重试。
正常删除只删当前定义并清当前缓存；历史快照/run 保留。同 ID 重建从历史 max+1 开始，
如保留最大版本 3，重建为 4。sync 不创建新版本。PUT 镜像失败仍返回已提交 DSL，附
`metadata.warnings=[{code:"WORKFLOW_MIRROR_SYNC_FAILED",workflow_id,version}]`，服务端不回退 YAML。

一次性历史 reset 的操作顺序（这些是维护指引，**不是已对真实目标执行的动作**）：

1. 维护窗口停掉所有工作流写入者/执行器，备份需要保留的历史，核对所选环境/host/port/database。
2. 先运行增量 schema migration；它只转换工作流时间列，不删表/历史。旧 naive 时间按 UTC 解释。
3. `uv run python scripts/reset_workflow_history.py --env <目标环境> --dry-run`；检查重建错误、旧显式 pin、
   当前定义/历史计数、受影响 AgentApp 发布指纹。默认就是 dry-run；所有显式 pin（包括1）阻断 apply。
4. 经目标环境单独授权后执行同命令 `--apply`；只清 workflow_node_runs/workflow_runs/workflow_version，
   保留当前业务字段，事务中重建每流 version=1 的 body/hash/唯一基线。失败整体 rollback。
5. 提交后镜像用相同 sync 服务重建；文件失败不回滚 DB，显式重试 POST sync。
6. **重启全部工作流服务进程**以清旧缓存并从 DB 重载，再确认 sync/report、恢复流量。
   单独 CLI 无法替其他进程清 registry；不允许旧缓存与新 version=1 共存继续运行。
7. 按报告核对关联 AgentApp，另行重新发布/刷新发布指纹。工具不自动修改发布状态或其他模块数据。

再次 apply 会销毁此后新历史，不能当作幂等日常任务。reset 不接入启动/sync/普通 migration。
实际验收只在隔离 PostgreSQL 和临时镜像执行了 dry-run/apply/失败注入；开发/生产目标从未清理。

## 7. 后续边界与剩余事项

- **P3**：真实 recorder DB 写入、节点 attempt/iteration/sub_run 审计、API/child/chat 三路径接线、
  Langfuse/callback、checkpoint 宿主配置仍由 P3 交付。当前存在端口/表/测试不等于完整审计交付。
- **P4**：子流映射完整校验、版本固化/pin、kind/depth/cycle、workflow_reference、被引用删除阻断、
  timeout 完整契约仍属 P4。当前 runner 组合测试仅证明显式传值和父子 loop 隔离兼容。
- **P5–P8**：不宣称发布/记忆/tasks/chat 分流、SSE/debug/snippet、Neo4j 实现、assign/merge 与
  max_cycles 精确业务轮数已交付；有限 recursion_limit 是执行安全预算，不冒充 P8 业务计数器。
- **警告债务**：U 在 coverage 下有 **373 条 SQLite ResourceWarning**。已单变量证明的来源只有部分
  旧 MCP fixture 以及本次修复的 SSRF fixture；不能把全部373条都归因为已证明的旧代码或无关模块。
  静态“未 dispose”候选清单不是来源证明。W/C/I 本次零 warnings 不代表所有夹具已修复，未压制任何警告。
- **依赖维护 M1**：已有锁定 `multidict==6.3.0` 在 Task 11 正常 resolver 输出被标为 yanked，理由是
  `Memory Leak: https://github.com/aio-libs/multidict/issues/1117`。
  [维护者 issue #1117](https://github.com/aio-libs/multidict/issues/1117) 报告6.3.0/6.3.1，
  场景为 aiohttp3.9.5/yarl1.18.3，后经1121关闭。这只佐证 resolver 原因，不证明本项目已复现泄漏，
  不作安全漏洞或具体修复版本断言。本次未做无关升级；保留依赖维护后续项。
- Task 11 Rich 引发的 standalone structlog UserWarning 已通过显式 plain_traceback 修复并保留脱敏，
  U 本次不含该警告。不据此声明宿主其他日志 formatter 全部验证。
- **最终流程已闭环**：十二项任务独立评审、整分支首轮终审、I1–I5 修正与唯一一次 scoped 复核均已完成；
  原始评审发现及最终处置见 [最终评审归档](fix-01-final-review.md)，修正波次实测见 §8。


## 8. I1–I5 合并终审修正波次（最新证据，scoped 复核已通过）

生产/测试修正提交：`14a857d`（`fix(workflow): close final fix-01 composition gaps`）。
本波次源码范围：`f3704b4..14a857d`；文档证据提交 `843aa78` 一并纳入唯一一次 scoped 复核，
实际复核范围为 `f3704b4..843aa78`，五项均获 ADDRESSED。
源码/测试稳定于 **2026-09-25 07:05:20 Asia/Shanghai（2026-09-24 23:05:20 UTC）**。
以下所有最终 suite 均在该稳定点之后执行，源码 SHA-256 manifest 复核一致；没有用 precheck 替代最终结果。

| Finding | 最终修正与真实回归 |
| --- | --- |
| I1 | `output.<key>` 保留 schema/depth/type 检查，再以唯一 V-23 provider 应用相同求值时机规则。self/future/sibling/可跳过路径/cycle 五类均由真实 PUT 在持久化前 422 拒绝；已投影下游读取和源节点出边条件的正例实际编译执行成功。见 `test_final_fix01.py::test_output_alias_has_provider_timing`、`test_projected_alias_available_to_downstream_and_source_condition` 与 `test_api.py::test_output_alias_rejected_before_persistence`。 |
| I2 | 纯 `loop_config.py` 共享冻结模型，原 `nodes.loop_node.LoopConfig` 导出同一类；state/body 分区/initial state/precheck 与预算/runtime 同用非 strict Boolean 解析。32 个 parallel 与 32 个 precheck 变体完成校验及实际执行，10 个非法形态保留精确 issue；无 StrictBool 或 DSL 收紧。 |
| I3 | 私有 JSON-native `[owned_keys, present_values]` 更新由 output reducer 消费；同一 provider 清除缺失 optional 键，保留其他 provider，公开 output 始终 dict。四个循环/空输出/并行终端 checkpoint 回归，以及真实 MemorySaver pending-clear 序列化、失败 peer、resume 且已完成 producer 不重跑的测试通过。没有 None 替代、LastValue 整体覆盖或新图节点，W+1/B+1 未改。 |
| I4 | host 捕获已刷新 current definition tree，私有 registry-specific ContextVar 将根及中间节点执行绑定到该选择，含缺失 None；不把旧选择重新发布到当前缓存。六个 root/intermediate × stale/absent/deleted cache 的确定性交错回归，以及 scope identity/nested/finally、双 run 真正重叠、parallel Send→child 传播通过；真实 PG 更新/删除/active-run 测试仍通过。 |
| I5 | DB parent/node list/dict 列原样交 DSL 校验，删除 falsey 默认化；reset 复用同一加载检查。50 个真实 PG 错型 falsey JSON case 经 load/bootstrap/GET/sync 均隔离坏行、保留健康 peer/镜像；有效空形态通过；dummy marker 不出现在异常 `.errors()`、格式化 traceback/host log、GET 或 sync 响应。 |

I4 边界经生产调用链复核：API/AgentApp 的 current host 路径不接收 version；SubWorkflowNode
只调用冻结三参 runner，不转发 DSL `config.version`。显式旧版本 registry API 的既有行为保留，
P4 的 DSL version 转发/历史 DB 加载/永久 pin 仍未交付。Ruling 36 提出的按需历史后代 resolver
已按新证据撤销（Ruling 37），相关临时扩展和不可触发的测试均未提交；不拿模拟转发证明产品能力。
无全局数据库快照、无 DB import 进入 registry、无跨 invoke 持锁。

### 本波次最终检查

复现采用 §1 的同一完整 disposable DB/tokenizer 环境，唯 `UV_CACHE_DIR=/private/tmp/codex-uv-cache`。
所有 DB 操作使用既有目标 guard 和正式 escalation；无真实开发/生产 reset、真实 LLM/外部 HTTP 或依赖升级。

| Gate | 实际命令 | 最终结果 | 日志 |
| --- | --- | --- | --- |
| W | `COVERAGE_FILE=/private/tmp/final-fix-final-workflow.coverage uv run pytest -m unit tests/unit/workflow --cov=app/workflow --cov-branch --cov-report=json:/private/tmp/final-fix-final-workflow-coverage.json` | **1666 passed，22.44s，0 warnings** | `/private/tmp/final-fix-final-workflow.log` |
| U | `COVERAGE_FILE=/private/tmp/final-fix-final-fullunit.coverage uv run pytest -m unit --cov=app --cov=scripts --cov=alembic --cov-branch --cov-report=json:/private/tmp/final-fix-final-fullunit-coverage.json` | **2615 passed，228 deselected，356 warnings，67.10s** | `/private/tmp/final-fix-final-fullunit.log` |
| I | `COVERAGE_FILE=/private/tmp/final-fix-final-integration.coverage uv run pytest -m integration tests/integration/workflow --cov=app --cov=scripts --cov=alembic --cov-branch --cov-report=json:/private/tmp/final-fix-final-integration-coverage.json` | **169 passed，26.29s，0 warnings** | `/private/tmp/final-fix-final-integration.log` |
| L/T | `make check`（make lint + make typecheck） | **通过；0 errors / 0 warnings / 0 informations** | `/private/tmp/final-fix-final-check.log` |
| M | CONTRACT §10 literal scans、既有 public AST 签名对比、`git diff --check` | **通过**；保留既有 CLI JSON print / Neo4j current_node 例外 | `/private/tmp/final-fix-final-machine-gates.json`、`/private/tmp/final-fix-final-signatures.log` |

没有失败或 skip。228 deselected 为 unit marker 筛选。之前 precheck 的 1666/2615/169 与
346 warnings 只作历史观察；上表 **356** 才是最后稳定源码上的实际 warning 数。

合并三个最终 coverage 文件并将 `git diff --unified=0 f3704b4..14a857d -- app scripts alembic`
新增行与 executed/missing lines 交集：**89/89 = 100% 新增可执行行**，新增行起点分支弧
**23/24 = 95.83%**。新纯模块中的移动代码仍计入新增分母，无排除未执行生产行。
八个新增语句文件分项：host bridge 5/5、graph_builder 5/5、loop_config 35/35、loop_node 2/2、
registry 17/17、state 11/11、store 7/7、validation 7/7。reset 此波次只有删除重复检查及注释，无新增语句。
工作流目录总语句 **3826/4094 = 93.45%**，分支 **1116/1228 = 90.88%**，综合 92.86%。
证据：`/private/tmp/final-fix-final-combined-coverage.json`、`/private/tmp/final-fix-final-changed-coverage.json`；
该方法与 §2 一致，达到 ≥80% 门槛，不把旧 Task 12 覆盖率当成本波次新增覆盖率。

### 剩余维护与审批状态

- **M1**：最终 U 日志逐条计数 **356 条 SQLite ResourceWarning**，没有其他 warning 类型；
  GC 观察位置不等于连接来源证明。仍需归因和关闭所属 fixture，未压制警告、未做无关清理。
- **M2**：既有 `multidict==6.3.0` yanked / Memory Leak 维护项保留；本波次未改锁或升级依赖，
  不声称本地泄漏已复现、属于安全漏洞、或某版本已验证修复。
- **唯一一次 scoped 独立复核已通过**：I1–I5 全部 ADDRESSED，新增问题 0 Critical / 0 Important / 0 Minor；
  Spec PASS / Quality APPROVED / Ready to merge，M1/M2 非阻塞。此结论不表示已合并或部署。

## 9. 最终独立评审闭环

| 评审 | 实际范围 | 结论与处置 |
| --- | --- | --- |
| 首轮整分支独立终审 | `1725133..f3704b4` | 0 Critical / 5 Important / 2 Minor；当时要求 With fixes，原始发现完整保留 |
| 唯一一次修正 scoped 复核 | `f3704b4..843aa78`（源码修正 `14a857d`，文档 `843aa78`） | I1–I5 全部 ADDRESSED；0 新问题；Spec PASS / Quality APPROVED / Ready to merge |

两份真实评审全文见 [持久归档](fix-01-final-review.md)，后一次结论关闭前一次的五项阻塞发现。
复核遵循 Ruling 37：撤回 Ruling 36 的额外 resolver 要求；宿主不转发子流程 `config.version`，
该 P4 能力及其余 P3–P8 完整交付仍不属于本次完成声明。M1/M2 按 §8 保留。
本次最终文档整理仅做链接、状态和差异静态检查，没有重跑行为 suite，也未改动源码或测试。
专用 `15439` 临时 PostgreSQL 容器已由控制器清理；没有对开发/生产目标执行 reset，未 push/merge/deploy。
