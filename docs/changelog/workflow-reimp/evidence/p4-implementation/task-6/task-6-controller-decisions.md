# Task 6 连接占用缺陷的工程裁决

Ruling: materialize the current root and its pinned snapshot closure within the existing same-root _workflow_lock ownership boundary, then exit before registry business execution — bounded-pool PG evidence proves the extra implicit snapshot read otherwise starves DbRunRecorder; reuse existing caller-write/explicit/external transaction guards rather than ad hoc rollback — cost if wrong: snapshot reads hold the root lock slightly longer and incorrect scope could serialize business or discard caller state; require bounded-pool audit, transaction preservation and pre-business release regressions.

Task4 原实施者负责生产修复；Task6 测试开发暂停，避免并行修改。冻结公开接口及事务语义不变。

Ruling: test successful empty runtime outputs using a valid optional output field, with a prior value followed by {} and no stale channel/audit value; do not create a task with an empty declared output contract — CONTRACT §4.7 Fix-01 decision15 explicitly freezes optional-value→{} replacement, while the existing task save gate requires nonempty declared outputs; reviewer I1 wording must not create an invalid fixture — cost if wrong: this does not claim support for saving empty task contracts, which remains rejected; preserve that boundary and review the actual overwrite assertions.
