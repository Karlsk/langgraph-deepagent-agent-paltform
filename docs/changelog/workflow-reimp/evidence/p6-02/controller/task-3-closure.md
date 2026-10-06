# P6-02 Task 3 收口（2026-10-06）

TC-P6-02-03 有界内存 RunRecorder 与纯展示投影已实施及独立复核。任务范围 `f0ab3da..42be9b6`：候选 `1c7e7be` 的独立 SPEC/QUALITY 均发现同一 Important I1，修复 `42be9b6` 经[限定复验](../reviews/task-3-fix-review.md)关闭；无新增 Critical/Important。当前结论只覆盖 TC-03，完整 P6-02 产品仍未交付或验收。

修复在展示容量不足时优先保留已接纳记录的真实身份、终态与 attempt，按实际编码收益省略可空展示字段；大诊断足够腾出空间时保留轮次、子流关联和耗时。节点 start 为完成后的必需增长预留有界空间，所有接纳/issue 写入都计入该预留，成功存入终态后才释放配对与预留。`_used` 是实际三个紧凑 UTF-8 数组的字节数，`_reserved` 是待完成节点的容量，不新增公开字段或配置下限。

原 run 204 字节边界仍可接纳并保留成功/失败。示例 node 需要 235 实际字节 + 19 预留，或初始轮次 0 的 232 实际字节 + 22 预留；更小预算在 start 前拒绝展示记录。回归覆盖其他记录占满余量、最大有界 attempt、迟到元数据、释放后再接纳及缺 finish；缺失 finish 仍为 running/incomplete。非法展示元数据保留既有 collector-error 策略，不宣称能完整展示任意对象。

[实施与修复报告](../task-3/task-3-report.md)、[SPEC 原文](../reviews/task-3-spec-review.md)、[QUALITY 可读稿](../reviews/task-3-quality-review-readable.md)、[QUALITY 精确原文](../reviews/task-3-quality-review.md)、[合并原始问题](../reviews/task-3-fix-findings.md)和限定复验持久保留。relocation JSON 对照原始路径与归档字节；原始反例证明候选缺陷，exit 0 不表示旧候选验收通过。

实际 RED 为 13、1、2 项失败，分别 GREEN 为 61、62、64 项通过。最终同源码门禁：88 focused、3455 unit（418 deselected，126.24 秒）、lint/typecheck/compile/cold-import 全通过；此轮日志无 warning summary，既有 SQLite 警告未被修复或过滤。[控制器核验](task3-fix1-evidence-check.json)确认 16 命令、5454 份完整历史源码字节、六组最终门禁的 340 项共同当前源码、原始日志和覆盖率 hash；不重复执行已回答的测试。修复新增可执行行 36/36，recorder 全文件 178/187；旧 DB recorder 133/247、四模块合计 393/519 单独披露，均非全后端/前端覆盖率。独立字节核算探针覆盖 245 个预算样本、220 个已接纳真实完成。

工程裁决按发生顺序保留于[账本快照](task3-ledger-snapshot.md)：

1. 仅提取原审计的四个纯脱敏符号，旧 DB 模块重导出原名称，原 sanitizer/方法不变。必要性是避免重复规则与冷导入能力构造；判断错误需回退 helper/导入及两个消费者。
2. 展示投影采用私有深度 64、有限原文扫描及 exact-builtin/整数/身份边界；超出时明确省略，不改变实际执行数据或 DSL。判断错误需局部遍历/表示及展示消费者调整。
3. 配置过程预算 1–5 时不保留任何可选记录/issue/配对；三个必需空数组有 6 字节协议底座，不能声称整份 HTTP 响应小于这些预算。判断错误需局部计账/空表示及展示调整。
4. 两次新 QUALITY 创建失败后，复用已完成的 Task2 独立复核者；它不是 Task3 作者或 SPEC 复核者，但没有新的空白上下文。此限制已披露；判断错误的代价是容量恢复后再做必要的独立质量复核。Task4 新实施子代理要求未被静默取消。
5. 为已接纳待完成节点预留 actual attempt 最大编码增长，真实终态优先于可空诊断。极小预算可能提前拒绝 start；判断错误需局部接纳/计账/展示调整，无公共契约或数据迁移。
6. 补充初始轮次 0 到真实省略 null 的 3 字节增长预留，不替换成过时轮次。判断错误同样只需局部计账/接纳调整；原 RED 和首轮 GREEN 均保留。

仅一次独立限定复验检查两份初审的共享 I1 及修复新增破坏，符合 SDD 修复循环，不重复启动整卡 QUALITY 审查。两项既有 Minor 留最终整段复核：Task1 indexed DTO serializer、Task2 旧 SQLite fixture 资源警告。

下一卡 TC-04 实施正式 Runnable 的隔离执行、独立根终态与最终结果预算。TC-05 HTTP 生命周期、TC-06 前端、TC-07 实库/产品链/整段复核/七维验收均待完成。Task2 局部只读 reader 关闭不代表调用者事务释放；Task5 必须在执行前释放。P6-03 snippet 仍待独立澄清与设计。
