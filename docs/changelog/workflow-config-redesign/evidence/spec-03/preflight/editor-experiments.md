# Spec03 F01 离线技术门禁

2026-10-15，用户确认十任务计划及§4.21后执行。仅纯数据、拓扑与引用检查，不调用模型、工具、DB或用户代码。

| 实验 | 观察 | 结论 |
|---|---|---|
| source输入/边条件 | before_node拒绝自己未完成输出；after_node可读取source | CLOSED，消费位置必须匹配phase |
| Loop初始/late | 无首次检查可读已完成body；check_before_first使同一条件保持body外限制 | CLOSED，不能用late标签绕开已有保守规则 |
| dispatch回边 | first读取last为REF_DOWNSTREAM，不读旧轮 | CLOSED，跨轮通过state |
| 精确子流输入 | 同时提供known_workflows和workflow_versions才获得所选FieldDef；int→float允许，bool拒绝 | CLOSED，宿主必须提供同一事实快照 |
| DTO/wire | 显式mode、state、闭合枚举；FieldDef未声明default/显式null/0/false保真；无consumer只省略candidates | CLOSED |
| 既有warning | pin warning为code/workflow_id/node_key/referenced_id/version/field，不能替换成ValidationIssue | CLOSED，保持现行投影 |

测试位置：tests/unit/workflow/test_spec03_experiments.py、test_editor_contracts.py（11个用例）。首次运行暴露模块尚未实现；另有实验夹具遗漏known_workflows及空nodes，按实际契约修正夹具，未修改运行规则。新增pin-warning回归实际RED（错误要求message），将DTO warnings改回现有列表后GREEN。

新增Schema回归曾实际RED：序列化Schema丢失properties，带after-model校验器的请求仍丢失；按已有纯snippet Schema清理方式遍历包装链后GREEN。

Task2可开始依赖本门禁；这不是F02–F09或整体Spec03验收。
