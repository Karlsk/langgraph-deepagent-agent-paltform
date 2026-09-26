# Task 4 独立审查

审查基线：`3031ad6d4c9b36ab171e102968437616b5be96fe` → `2e847813ce9c26b85eac3ce3e4a568bc7489a864`。完整读取指定 12 文件 diff（1487 行），核对 Task 4 brief、global constraints、implementation report、review focus、CONTRACT-v2 v2.5.0 相关冻结接口及 spec-p4。未修改生产代码、测试或 git；仅新增本报告。未派子代理，未重跑全套或连接数据库。

## Verdict

- **Spec compliance: CHANGES REQUESTED** — 大部分 TC-P4-03/04 要求实现并有对应证据；下面 I1 使默认分支配置下的旧版冷编译和 active-run 隔离不完整。
- **Code quality: CHANGES REQUESTED** — I1 为缓存身份及不可变执行事实边界缺口，应修复后复核。其余检查未发现阻断问题。
- **Critical: 0；Important: 1；Minor: 0。**

## Important I1 / P2 — 默认分支选项没有随版本和运行冻结，旧 pin 可执行新路线

**位置：** `app/workflow/registry.py:550`（缓存复用只比较定义和子 outputs）、`:552`（冷编译读取 ID 级可变 `_default_edges`）；相关写入 `:187–193`，运行选择 `:263–269` / `:479–496`。

**触发：** 公开支持的 `WorkflowRegistry(no_match_policy="default")` + `register_workflow(..., default_edges=...)`。`_registered_versions` 与 `_selected_versions` 仅保存 DSL 定义，编译缓存同样不记录 default_edges 身份。此参数决定真实图路由，却既不是逐版本事实，也不是本次运行的隔离事实。

**已复现的影响（纯 Python 节点、无 DB/网络/LLM）：**

1. child@1 配置默认 `a → b`，实际首次路线 `[a, b, finish]`。选择旧 child@1 后注册 child@2，默认改为 `a → c`，清理 child@1 编译缓存模拟冷缓存；再次执行所选 child@1 成功，但路线变成 `[a, c, finish]`，`workflow_version` 仍为 1。
2. 更直接的 active-run 情况，不使用任何私有缓存删除：先注册 child@1/default `a → b` 和 parent@1/pin 1；在 parent 的 recorder.start_run（执行已开始且 facts 已选定）中调用公开 `register_workflow(child@1 同正文, default_edges={"a": "c"})`。随后该父运行的子仍报告版本 1，却成功执行 `[a, c, finish]`。此时 `_resolve` 接受了后来写入的编译结果，因为正文和 outputs 都相同。

因此该问题不只是新增冷缓存能力的边缘行为，也突破了 Task 4 对“活动运行不受同版本可逆刷新影响”的明确保证。旧版数据本身保持不变不足以保证旧版实际行为；版本和 YAML 审计断言不会捕获这类路由替换。

**修复建议：** 私有保存逐 `(id, version)` 的有效编译选项，并在运行选择时一并深拷贝/冻结；缓存有效性纳入该选项身份，冷编译从本次选中事实获取选项。保持冻结公开签名、`_selected_versions(definitions, *, root)` 和后续新运行可逆刷新语义，不把选项写入业务 payload 或改写持久快照。补上述冷缓存及已开始父运行两个行为回归，断言实际节点路线，而不只断言版本号。实现细节可由实施者选择，但必须同时处理缓存命中与重编译路径。

### 最小离线探针

探针只在审查会话内通过现有 `.venv/bin/python` stdin 执行，未创建脚本文件。以下为第二个、无私有缓存操作的成功复现；第一种在同样 child 上改为注册 version=2 并清旧版本缓存后执行 selected v1 即可复现。

```python
import logging
import structlog
from rich import print
from app.workflow.dsl import Edge, ConditionTree
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import leaf, caller
from tests.unit.workflow.test_registry_nesting import _RecordingRecorder

structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))
child = leaf(value="start")
a = child.nodes[0]
a.key = "a"
b = leaf(value="old").nodes[0]
b.key = "b"
c = leaf(value="new").nodes[0]
c.key = "c"
finish_node = leaf(value="done").nodes[0]
finish_node.key = "finish"
child.nodes = [a, b, c, finish_node]
child.entry_point = "a"
child.edges = [
    Edge(source="a", target="b", condition=ConditionTree(op="eq", left=1, right=2)),
    Edge(source="b", target="finish"),
    Edge(source="c", target="finish"),
    Edge(source="finish", target="END"),
]
recorder = _RecordingRecorder()
registry = WorkflowRegistry(no_match_policy="default", recorder=recorder)
registry.register_workflow(child, default_edges={"a": "b"})
registry.register_workflow(caller())
original_start = recorder.start_run
original_finish = recorder.finish_run
results = []

def start(ctx):
    original_start(ctx)
    if ctx.workflow_id == "parent":
        registry.register_workflow(child, default_edges={"a": "c"})

def finish(run_id, result):
    results.append((result.workflow_id, result.workflow_version, result.status,
                    [log.node_name for log in result.execution_logs]))
    original_finish(run_id, result)

recorder.start_run = start
recorder.finish_run = finish
registry.execute_workflow("parent", {})
print(results)
```

实际输出：

```text
[('child', 1, 'success', ['a', 'c', 'finish']),
 ('parent', 1, 'success', ['call_child'])]
```

期望已开始父运行的 child 路线为 `a,b,finish`，下次新运行才可使用刷新后的 `a,c,finish`。最初一次探针使用多个独立 terminal，导致 output 投影缺失；该不合适夹具已废弃，不作为 I1 证据。上面的共同 finish 夹具和冷缓存修正版均完整成功运行，依据为实际执行日志。

## 已核对的实现与交接

- 显式 `(id, version)` 事实与成功编译缓存分开；从未加载的版本不能仅由 cache 满足。相同 ID 多版本不会互相覆盖；CLI 跨两目录合并、冲突同键正文拒绝、两阶段注册并按 tuple 排序；直接 registry 同版替换仍保留失败原子性。
- selection 做 identity 核对、深副本、registry 身份隔离、嵌套/异常 finally reset。`_ACTIVE_DEFINITION` 在序列化之后、paired try/finally 之前安装；不会因快照序列化异常留下当前父定义。并行 worker 取得 ContextVar 事实而不借用共享实例变量。I1 是未包含编译选项的例外。
- pin 从实际父快照的 caller node 读取，显式私有 version 冲突拒绝；缺 pin、缺目标和 chat child 在子 execute/start_run 前拒绝。路径规则复用 cycle/depth，根计层数；既有父子 loop/VarPool/游标和预算隔离不变。
- `_execution_view` 深拷贝整个定义，再复制所选子完整 `FieldDef`（包括嵌套 fields、required、default、description）。中央 BaseNode 校验保留；只返回声明字段。审计 `_build_run_context` 使用原 definition 而非 view，不回写历史。cache 对 effective child outputs 作比较，能处理旧声明与所选子契约不同的情况。
- 宿主当前根来自三表并保留每日入口已删除 ID 拒绝；后代仅经 `_load_version_definition` 哈希/正文 identity 验证和显式 pin 展开，缺失/损坏不回退 current/cache/YAML。历史子当前删除/重建不改变保留快照。没有把 Session 或 DB 回调注入 LangGraph；根 definition advisory lock 在业务执行前已退出。Task 3 启动 `_rebuild_existing_references` 保留。
- tracked YAML 全集扫描只找到 Fix-01 父 loop 示例里的 subworkflow，已有 `version: 1` 和显式 mapping。P3 夹具增 pin，原 loop 和审计断言保留；Fix-01 原“最新子”断言改为 immutable pin 符合 Task 4。
- 冻结 WorkflowRunner 三位置参数和 registry/NodeDeps/RunRecorder 公开签名未修改。没有新增业务节点类型、DB 反向依赖或输出闸门分叉。
- Task 5 需在 `_run_nested` 确认父 cfg 后、`_definition_for` / `execute_workflow`（后者进入 `_resolve` 编译）之前建立 deadline；不要只包 invoke。现有 finally 结构适合作为独立 deadline token 的安装/复位位置。本次未验收尚未实施的超时逻辑。

## 已核对证据

证据目录：`docs/changelog/workflow-reimp/evidence/p4-implementation/task-4/`。

| 证据 | 核对结果 |
| --- | --- |
| `task-4-red.log` | 8 个预期失败名称与 brief 对应；没有把环境错误算作行为 RED |
| `task-4-host-red-baseline.log` | 旧 pin 执行 new、坏 hash 未抛错两条真实失败；报告明确其在核心编辑后受控 baseline 探测，不能标成全程严格先 RED |
| `task-4-context-red.log` / `task-4-context-green.log` | missing active parent / serialization leak 2 RED，修复后相关 28 passed |
| `task-4-unit-final.log` | 2806 passed、356 deselected、342 warnings，97.58s |
| `task-4-integration.log` | 297 passed，109.52s；发生于两处最终 ContextVar 修正之前 |
| `task-4-pg-final-targeted.log` | 最终相关 PG 27 passed，4.30s，不冒充最终整套 PG 结果 |
| `task-4-warning-focused.log` | 69 passed，8.18s；报告记录 ResourceWarning / PytestUnraisableExceptionWarning 严格模式 |
| `task-4-lint-final.log` / `task-4-typecheck-final.log` | lint passed；pyright 0 errors / 0 warnings |
| `task-4-changed-coverage.json` | 116/118 = 98.31%；模块覆盖数字与报告一致 |
| 当前文件 SHA-256 | registry / CLI / subworkflow node / bridge 四文件与 coverage manifest 全部一致 |
| `task-4-commit.log` + 当前 HEAD | head 为 2e847813；12 文件、586 insertions / 120 deletions 一致 |

## ⚠️ 无法仅 diff 验证的项目与边界

- 多连接 PostgreSQL 实际行为及完整回归依赖归档日志；本审查没有重跑数据库测试。日志与最终 hash 对上，但最终完整 PG 297 未重跑是既有证据边界，最终 PG 是相关 27。
- ContextVar 并发传播有 serial/parallel、不同 registry、不同 run、异常和 publication 测试支撑；行覆盖不证明所有交错。I1 正是原测试没有覆盖的编译选项更新。
- 广域 SQLite ResourceWarnings 仍存在；focused 严格检查通过。未把所有历史警告逐条归因，也没有据此新增阻断。
- 宿主在 `_load_pinned_versions` 后仍保留 Session。相较旧路径每次 `_refresh_current_definition` 的 `_workflow_lock` finally 都释放读取连接，新实现对含子流的根在 lock 之外查询快照，触发新的 AUTOBEGIN；`execute_host_workflow` 的 Session 要等业务执行返回才关闭，因此新增整段业务期间的只读事务/连接占用。DbRunRecorder 同时需要另借连接，有限池容量下会增加竞争；这是可由调用路径确定的资源占用回归，但本次没有测量耗尽、阻塞或用户故障。它不等同于 Session 跨线程或继续持 workflow advisory lock，也未发现调用方写事务被丢弃。作为非阻断资源观察记录，不列 I1 fix wave 的附带改造；未来若优化应只释放适配器自己拥有的读取边界，不能贸然 rollback 外部 Session。
- 源码证明 selection / facts 边界无 DB 或 YAML fallback；生产部署中的进程重启、连接池配置和长期运行压力未在本次只读审查重新验证。

结论：先修 I1 并针对两条复现回归，然后重做该变更点的独立复核；本报告不关闭整个 P4，也不要求重做已经验证的无关模块。
