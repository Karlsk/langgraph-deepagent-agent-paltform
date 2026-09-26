# Task 5 独立审查

审查范围：`e6b33d0b35e682491755be8e0985ed6d040f870b..882882587a0b9a4c9391ad1822b5d7bf7e59eb35`，7 个代码/测试文件。审查时间：2026-09-26。未修改生产或测试源文件，未运行真实网络/LLM、PG 写操作或重复全套测试。

## 结论

- **Spec compliance：需修复后复审。** 发现 1 个 Important：子流返回 envelope 的深复制位于本次 deadline scope 外，复制期间到期仍可能成功发布给父节点。
- **Code quality：需修复后复审。** 其余改动简洁、局限于获批范围，未发现额外 Critical / Important / Minor 问题；同一个返回边界遗漏阻止本轮通过。
- **Critical：0；Important：1；Minor：0。** 不能以已有全部测试通过代替该遗漏边界的行为验证。

## Important — I1：子流封装输出时过早撤销本次 deadline

**位置：`app/workflow/registry.py:446`（scope 于第 449 行调用后退出），受影响的返回封装在 `app/workflow/registry.py:461` / `:463`。**

`_run_nested` 的 `_deadline_scope(cfg.timeout)` 只覆盖选定定义解析及 `execute_workflow`。随后退出 scope，重置为祖先期限（根调用场景为 None），然后才逐字段 `deepcopy(result.output[field.key])` 并返回三键 envelope。深复制本身可能处理较大的嵌套业务输出，仍属于本次子流 runner 返回阶段。若这一步跨过本次期限，父 BaseNode 的后置检查只能看到已经恢复的祖先期限，因此该子流自己的到期不再可见，父节点和父 run 可以成功并发布超期结果。

这违反 CONTRACT-v2 v2.5.0 §4.11 与 spec-p4 §4.4 的“子流进入/返回边界检查”“超期结果不作为成功输出发布”。不是要求硬中断，也不是要求每条指令后检查：这里存在一个明确、有实际数据复制成本的返回边界，位于本次 scope 之外。

**独立离线探针（当前 HEAD，exit 0；只 patch 期限时钟和 registry 的 envelope 深复制）：**

```bash
source .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh
.venv/bin/python - <<'PY'
from unittest.mock import patch
from rich.console import Console
from app.workflow import rules
from app.workflow import registry as module
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_registry_recorder import Recorder

now = [10.0]
recorder = Recorder()
registry = WorkflowRegistry(recorder=recorder)
for definition in (leaf(), caller(timeout=5)):
    registry.register_uncompiled(definition)
original = module.deepcopy
seen = []

def slow_envelope(value):
    result = original(value)
    if value == 'v1':
        seen.append({'deadline_during_envelope_copy': rules._DEADLINE.get()})
        now[0] = 15.0
    return result

with patch.object(rules, '_monotonic', lambda: now[0]), patch.object(module, 'deepcopy', slow_envelope):
    result = registry.execute_workflow('parent', {})
Console().print({
    'result': {'status': result.status, 'output': result.output},
    'clock': now[0],
    'envelope_copies': seen,
    'runs': [(r.workflow_id, r.status) for r in recorder.finished],
    'caller_errors': [(r[1], r[3]) for r in recorder.ends if r[1] == 'call_child'],
})
PY
```

实际输出的相关字段：

```text
result = {'status': 'success', 'output': {'value': 'v1'}}
clock = 15.0
envelope_copies = [{'deadline_during_envelope_copy': None}]
runs = [('child', 'success'), ('parent', 'success')]
caller_errors = [('call_child', None)]
```

**建议修复边界：** 保持本次有效 deadline 至完整 envelope 准备完成，并在发布/return 前检查；例如把完整 envelope 构造保留在同一 scope 内，利用正常退出检查。新增针对 envelope deepcopy 阶段推进假时钟的 RED → GREEN 回归，断言父调用节点及父 run 为 failed、父输出为空、后继业务不执行、token 复位。当前探针中子图及其 run 已在期限内真实完成；应保留这些已完成的成功审计，不能为父调用返回阶段超期事后伪改子节点或子 run。不要新增 tracker、公开签名、预算/游标状态或把期限塞入业务数据。

## 已核查通过的方面

1. **期限计算与隔离：** `rules.py` 使用模块私有 `_monotonic`、绝对期限及 `min`；相等即到期；`finally` 精确 reset token。无 deadline 时不启用根 `features.timeout`。真实祖孙图、不同根并行、长短兄弟子流的测试覆盖传播与隔离。
2. **进入边界：** scope 在子定义解析及冷编译前建立；测试分别在 resolve / compile / start 注入期限推进。未改变 Task 4 的父定义选版、不可变选定事实、default_edges 的锁内原子选择及编译缓存身份。
3. **业务模板：** BaseNode 在 start audit 后业务前、execute 真实返回后、输出更新返回前检查。到期沿既有异常/finally 审计失败，未把失败输出作为成功图更新发布。保留失败诊断 outputs 与 error 配对的既有记录方式。
4. **loop：** compiler 的 cursor / Send wrapper / finalize 及 route 计算前后检查均存在；未改步数账本、父子游标、状态通道或额外编译节点。获批 `_audited_step` 三行扩展把检测放到逻辑成功审计前；RED 的 serial / parallel 聚合两例确实出现原逻辑审计 error=None，PG RED 同样显示错误的 success 行，最终聚焦/PG 日志均已转绿。无 recorder 时由外层 compiler guards 承担检查。
5. **真实并行完成：** 新 unit 与 PG 源码通过 Events 明确等待已启动兄弟、检查 peer 已失败且 blocked 仍 running / finished_at=None、根与子 run 未完成；释放后才允许 finish_run，且先前 start 节点保持成功。已安装 LangGraph `BackgroundExecutor.__exit__` 的实际 wait/shutdown 路径与这些行为证据相符，无理由要求重复的私有 completion tracker。串/并 loop 的 max_concurrency=1 测试证明后续业务 item 没执行。
6. **公开接口/依赖：** 独立 AST 比较确认这 5 个生产模块现有 public function/method 签名均与 base 一致。Task 5 未改 NodeDeps / WorkflowRunner / RunRecorder；新增控制 helper 仅 stdlib 与既有异常族。新增 imports 在模块顶部，没有引擎反向依赖宿主、DB 查询或控制信息写入业务 payload。

## 证据与核验边界

- 阅读了 task brief、global constraints、controller decisions、implementation report、review focus、完整任务 diff 与全部新增测试；核对了 CONTRACT-v2 v2.5.0 的相关接口/期限条款及 spec-p4 §4.4 / TC-P4-03。
- `git rev-parse HEAD` 为 `882882587a0b9a4c9391ad1822b5d7bf7e59eb35`；独立检查 7 文件 SHA256 全部匹配 `task-5-source-sha256.json`。`git diff e6b33d0..8828825 --check` 通过。审查时 status 只有控制器新增的 `docs/changelog/workflow-reimp/evidence/p4-implementation/task-5/` 未跟踪归档。
- 独立比对归档与任务目录中 report / source hashes / unit-final / focused-final / pg-final / gates-final 六个关键文件，均字节一致。辅助 evidence 脚本已阅读；没有执行会重写日志或读取凭据的部分，也没有读取或打印 DB env / 原始连接参数。
- 已核对实际日志：初始 unit RED 为 16 failed / 1 passed / 2 skipped；授权 PG RED 为 2 failed；有效 loop 聚合 unit RED 为 2 failed / 21 deselected，PG RED 为 2 failed / 2 deselected。最终 focused 为 37 passed（两类资源 warning 升格错误）、PG 为 29 passed、全 unit 为 2833 passed / 360 deselected / 372 warnings、lint 全绿、typecheck 0 errors / 0 warnings / 0 informations。
- `task-5-gates-final.log` / coverage JSON 记录 51/51 新增可执行语句覆盖；各修改生产模块覆盖率均超过 80%。这是语句覆盖证据，未涵盖 I1 的缺失返回边界断言。
- **⚠️ 无法由 diff 独立核验：** 全套测试/PG 是实施者历史运行证据，本审查验证日志、对应源码和哈希，没有重新执行整套；日志中的初始 RED 行为及测试环境清理历史不能仅凭 git diff 证明。当前 I1 已由本审查在最终源码上独立复现。
- **⚠️ warning 界限：** 372 条 broad-suite warnings 未逐条归因；只接受报告的限定陈述，不宣称它们全部由旧代码造成，也不把 focused 无资源 warning 扩大为整个项目无资源问题。

结论交控制器：先修 I1，再对修复后的返回边界、真实审计及所需回归进行复审。本报告未做提交、推送或合并。
