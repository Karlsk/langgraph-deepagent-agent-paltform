# Task 5 — one current admission contract

范围：O05/O06；删除来源/时间相关的静态mode，统一参数及正式输出准备。

- `check_node_static(node)`；ValidationContext不再提供node_admission；save/build/selected snapshot都执行当前注册/config/input/parameter规则。
- 公共验证与host preview/save共用“精确pin→正规化→当前检查”的隔离视图；preview无DB/mirror写，实际存储的nodes/outputs/body/hash一致。
- 精确子流先推导当前出口；运行检查用推导视图，审计快照保留选中原文。正规化有问题时保留原声明报告错误，不把显式错误改造成合法推导。
- output debug/snippet只推导所需契约，保留无关草稿、原拓扑/Loop/UUID范围；kind/body/cycle/业务后继仍限制所选output。多provider全局output ref仍检查引用时序。
- 当前字段形状统一到build；whole declared node outputs ref按object推导；catalog展示相同推导端口。
- 模型资源非法端点/凭据/retry/profile等声明与同层预算别名冲突明确失败，不再静默过滤；不同层预算执行显式节点覆盖优先。技术structured_output_method不发给SDK，其生成实现待Task7。
- SDK/资源当前参数回归176 PASS，`llm-current-final.log`；深copy与范围回归191 PASS，`preflight-regressions.log`；追加冲突pin回归74 PASS，`conflicting-pin-green.log`。
- 真实PG往返2 PASS（2.04s），`pg-roundtrip-final.log`：保存/preview零写、三表/mirror/snapshot/hash、正式node audit、warm/cold精确父子pin；无实际LLM/Tracing网络。
- `pg-migration.log`：本任务独立容器已升至w9e5c1a7f3d4。容器pml-spec02-task5-pg-f8f18bd8 / cde44eed05d0；label codex.task=workflow-config-redesign-spec02、purpose=task5-verification；仅127.0.0.1:15449，DB/user=workflow_fix01_test/workflow_test。未使用deploy15432。后续清理只针对本容器。
- 初轮fullunit4322 PASS，157.86s；最终源码冻结后fullunit4323 PASS /472 deselected，200.96s；workflow总覆盖94.40%，make check 0错误/0警告。Coverage运行330条warning为原始输出的观察结果，普通unit初轮5条既有warning分开保存。
- 各RED、纠正与成功原始日志保存；SDK/资源historical兼容测试已改为当前参数拒绝，不保留历史acceptance gate。JSON-fields故障注入修正、PG meta.execution_id断言修正等记录见progress.md。

SDN模板仍缺未来assign插件，按原文既有P8范围限制和当前准入报告NODE_TYPE_UNKNOWN；不扩大Spec02节点类型。其余仓库样例按正式output执行。工程裁决、后续Task6–9与Spec总体状态见progress.md，未标整个Spec完成。
