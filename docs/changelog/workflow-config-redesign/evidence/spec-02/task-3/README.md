# Task 3 — formal output execution

范围：O03/O05 runnable、统一字段运行检查、task result reducer、正式节点审计/events、chat Answer回归。

- 新OutputNode只解析绑定并返回自身outputs；编译包装从DSL output类型发布task结果。
- 统一node/flow字段检查：list/object严格容器，声明object拒绝额外键，json黑盒；不填output default。
- task只合并不相交键，重复写即使同值也失败；chat保留原owned-key replacement和Answer收集。
- 当前DSL开发样例/测试显式声明output，节点数、审计/events和实际调度预算按新增真实节点更新；无运行转换器。
- 初始化RED、全量旧夹具失败及后续纠正日志均保留，不把中间失败作为最终门禁。
- `default-edge-red/green.log`：有效fallback业务后继漏洞RED→GREEN。
- `label-red/green.log`：runtime误标output不得获得流级发布权限，RED→GREEN。
- `frontend-tests.log.gz`：1418 PASS；`frontend-build.log`：type/build PASS（既有chunk提示）。
- `core-coverage.log`：新增核心79项PASS，86.02%，高于80%门槛。
- `check-final.log`：lint/typecheck PASS，0 errors/0 warnings。
- `unit-final.log.gz`：4276 PASS / 470 deselected / 5既有ReAct弃用提示，237.18s；外部网络guard开启。所有必需本任务门禁通过。

工程裁决见上级progress.md。下一任务接入共同writer互斥和required发布证明；完整当前准入与保存/debug/snippet正规化仍待Task 5。

大日志以`.log.gz`保存完整原始输出；中间诊断失败均可追溯。
