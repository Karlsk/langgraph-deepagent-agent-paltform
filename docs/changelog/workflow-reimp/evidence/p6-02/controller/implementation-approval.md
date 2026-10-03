# P6-02 implementation approval

User approved plan commit f35d569 on 2026-10-02; approval recorded at 00b142c. Spec/CONTRACT-v2 v2.6.2 are binding. Current branch workflow-reimp, sequential fresh subagents and independent spec/quality review. No push/merge/deploy/reset. Task 0 EXP remains OPEN until reviewed.

# SDD ledger — plan: docs/superpowers/plans/2026-10-02-workflow-p6-02-single-node-debug.md

Baseline: f35d569. User approved plan on 2026-10-02. Current branch workflow-reimp; no worktree/push/merge/deploy/reset. No tasks previously completed.

## Preflight

| Tasks | Shared file/interface or internal check | Finding |
| --- | --- | --- |
| Task 0 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 1 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 2 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 3 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 4 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 5 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 6 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 7 | 自身文件/测试/接口与任务目标 | 一致；EXP 仅表征，不制造 RED；产品任务按依赖 GREEN |
| Task 0 → 4 | 真实 Runnable/SDK/body/pin/deadline EXP 配方及门禁 | 生产/消费一致；依赖顺序正确 |
| Task 0 → 7 | 真实 Runnable/SDK/body/pin/deadline EXP 配方及门禁 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 2 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 3 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 4 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 5 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 6 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 1 → 7 | DTO、_DebugTarget、绑定/原作用域校验 | 生产/消费一致；依赖顺序正确 |
| Task 2 → 4 | PreparedNodeDebug、readonly facts/pin/hash、node_debug.py | 生产/消费一致；依赖顺序正确 |
| Task 2 → 5 | PreparedNodeDebug、readonly facts/pin/hash、node_debug.py | 生产/消费一致；依赖顺序正确 |
| Task 2 → 7 | PreparedNodeDebug、readonly facts/pin/hash、node_debug.py | 生产/消费一致；依赖顺序正确 |
| Task 3 → 4 | MemoryRunRecorder、纯 payload 投影、过程 DTO | 生产/消费一致；依赖顺序正确 |
| Task 3 → 7 | MemoryRunRecorder、纯 payload 投影、过程 DTO | 生产/消费一致；依赖顺序正确 |
| Task 4 → 5 | NodeDebugExecution、_execute_node_debug、node_debug.py | 生产/消费一致；依赖顺序正确 |
| Task 4 → 7 | NodeDebugExecution、_execute_node_debug、node_debug.py | 生产/消费一致；依赖顺序正确 |
| Task 5 → 6 | prepare/execute HTTP、worker、request limits | 生产/消费一致；依赖顺序正确 |
| Task 5 → 7 | prepare/execute HTTP、worker、request limits | 生产/消费一致；依赖顺序正确 |
| Task 6 → 7 | typed HTTP/mounted panel/失效状态机 | 生产/消费一致；依赖顺序正确 |

Task 0: Ruling: EXP probes/evidence are committed with gate OPEN before independent spec/quality review; close gate in a subsequent documentation commit only after both verdicts approve — avoids declaring CLOSED before review — costs one extra docs commit if wrong, no behavior change.

## Tasks

- Task 0: implementing; BASE 00b142c; agent /root/p602_t0
- Task 1: pending
- Task 2: pending
- Task 3: pending
- Task 4: pending
- Task 5: pending
- Task 6: pending
- Task 7: pending
