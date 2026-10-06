# P6-02 Task 4 收口（2026-10-06）

TC-P6-02-04 正式 Runnable 的隔离执行已实施及独立复核。范围 `fef80f4..555ea54`：候选 `e56241f` 的独立 SPEC/QUALITY 均发现 I1/I2，修复 `555ea54` 经[限定复验](../reviews/task-4-fix-review.md)逐项关闭，无新增 Critical/Important。仅关闭 TC-04，完整 P6-02 产品仍未交付或验收。

根实际构造所选正式节点并执行 Runnable，前驱、后继、条件、join 和 loop 调度均不运行；合法 body 使用模拟游标。所选 subworkflow 在局部 registry 中执行精确钉选 task 闭包，包含嵌套、两版本、fanout 与串/并行 loop。真实身份、上下文/回调、离线 Langfuse SDK trace/span/token、SSE 隔离与恢复均有实际行为证据。正式输出/沙箱/SSRF/深度/React 调用限制保留。single_node 子运行不建立 legacy collector 或完整 YAML snapshot，过程仅在有界内存 recorder 中收集。

I1 修复在有效根/较短子期限 reset 前观察异常返回是否超期，保留原业务异常；超期为 TIMEOUT，未超期为 EXECUTION_FAILED，无 observer 的正式路径保留原异常对象。I2 抽取并复用正式 HTTP 的纯字段规范化/校验，非法方法、空 URL 和非法 mapping 在准备阶段拒绝，节点/client/DNS/HTTP 调用为零；默认 POST、params/query 优先关系和运行期安全闸门保持。

[实施及修复报告](../task-4/task-4-report.md)、[SPEC 原文](../reviews/task-4-spec-review.md)、[QUALITY 原文](../reviews/task-4-quality-review.md)、[合并原始问题](../reviews/task-4-fix-findings.md)、[原候选 HTTP 窄诊断](../reviews/task-4-spec-probe/raw.log)和限定复验均持久保存。原探针 exit0 证明旧行为，不代表旧候选通过；原始与 relocated command/relocation JSON 保存实际源码字节定位。

原候选最终 271 focused、3505 unit；修复真实 RED 为 I1 两项失败/三项对照通过、I2 六项失败/五项对照通过，GREEN16。初版 HTTP fixture 误用保留 input.query 的失败单列，未修改绑定规则。修复最终同源码门禁为 239 focused、3520 unit（418 deselected，165.27 秒）、lint/typecheck/compile/签名与依赖方向检查全部通过；focused 四条 React 弃用警告、unit 共327警告完整保留，未过滤或宣称全部无害。

[候选核验](task4-candidate-evidence-check.json)分列36完整 manifest 命令与2纯包装记录、30016历史全文来源；[修复核验](task4-fix1-evidence-check.json)验证14完整 manifest 命令、14345历史全文来源。两轮各六组最终门禁均为1025项相同当前来源，原始覆盖率 JSON/SQLite hash 独立核对；控制器和复核者没有重复同源码套件/已回答探针。候选新增语句188/191（98.43%），修复新增36/39（92.31%）；全app unit 13560/15200（89.21%）单独披露，均不是分支、线上或实库路径覆盖率。

工程裁决按时间保存于[账本快照](task4-ledger-snapshot.md)：

1. 提取共同正式构造/身份 helper；错误代价为 helper 和 bootstrap/builder/executor 消费者回退，无数据/公共接口迁移。
2. 私有 Event/ContextVar 只观察实际期限失效；错误代价为局部因果分类、线程传播及 reset 调整。
3. 实际无 sink RED 后为 BaseNode 终态事件构造加 guard，recorder finish 仍执行；错误代价为 guard/事件消费者回退。
4. single_node 明确关闭 legacy logs/YAML snapshot，不增公共字段；错误代价为局部 registry/context/log 消费者调整。
5. 实际子 loop 无 sink RED 后作同样终态事件 guard；错误代价为 loop guard/事件消费者回退。
6. 实际 SDK RED 后把原 React max_iterations*2 放到 invoke config，保留 callback 继承；错误代价为局部 React 调用/fixture 调整，无迁移。弃用风险未消失。
7. recorder start 放入总期限 scope、构造节点前；错误代价为局部初始化顺序/预算起点调整。
8. 修复 I1/I2 的异常事实观察和共享 HTTP 纯校验；错误代价为局部 deadline/context 和 HTTP helper/两个消费者调整。
9. 实际 host `_execute_node_debug` 兼任执行及根结果组合，低层 projection 仍独立；同步计划私有接缝。错误代价为拆分私有 combiner/本地测试和计划，无公共接口迁移。

一次独立限定复核覆盖两份初审的同两项问题及修复新增破坏。既有 Minor 留最终整段复核：Task1 indexed DTO serializer、SQLite ResourceWarnings、React SDK 弃用及 EXP captured SDK warning；不把触发位置当作资源分配归因。

下一卡 TC-05 负责管理员 HTTP 入口、容量/限流/错误信封、DI 事实与实际 Session/事务释放、动态根工具事实及 worker/断线生命周期。TC-06 UI、TC-07 实库与产品链、最终整段复核和七维验收待完成。Task2 局部 reader 关闭仍不等于 caller 事务释放；Task5 在启动 worker 前释放。P6-03 snippet 仍待独立澄清与设计。
