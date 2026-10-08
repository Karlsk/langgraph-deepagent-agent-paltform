# P6-03 Task 0 技术门禁收口记录

当前状态：**CLOSED（2026-10-08），仅技术可行性门禁**。本记录不关闭 TC-P6-03-01..06 产品卡或七维验收。

用户分别批准书面稿 `ed8c65a1` 与实际实施计划 `effdf1b7`；本轮沿用当前分支和逐任务子代理实施、两席独立复核。Task 0 基准 `f7765fdc3596b72d45d38ce7370f485efa5b5628`，初次候选 `7a09a63ac3f684fd5cfec9cf699c190fe613b688`。候选没有产品代码或依赖改动。

[实施报告](../exp/implementation-report.md)、[独立 SPEC](../reviews/task-0-spec-review.md)、[独立 QUALITY](../reviews/task-0-quality-review.md)保留原始结论。两个审查席位均判 Needs fixes：组合 Python 参数绕过预加载；Node shell/启动器/环境允许条件不精确；Python DNS/UDP 入口遗漏及 Node Resolver 静态覆盖缺口。无网络反例的源码、命令和输出见审查报告；二级哨兵在 DNS/UDP 实际 I/O 前截停，不代表发生过外网访问。

主控只作 metadata integrity 核验：[28 次运行中 217 个 snapshot 引用](task-0-evidence-integrity.json)均与存档 SHA256 相符，产品/依赖路径 diff 为空；这不能替代代码审查或证明旧守卫封闭。公共签名与静态字段基线保存于[基线快照](baseline-public-signatures.json)，供后续冻结契约检查。

首次 smoke 当次源码未完整保存，历史无法完整重现；不将事后模板或快照冒充当时源码。前端测试模块被覆盖率 provider 排除，本卡无新增产品可执行行，不能据此声称前端覆盖率满足产品门槛。已有测试/构建告警保留在原报告，后续产品卡仍须独立满足 changed-line/per-file ≥80%。

修复轮次 1 已由原实施者提交 `a610992c519c5ee84c8a5f0d04034c0cdf6cabf8`，范围仅验证守卫、探针与 EXP 记录；产品与两个配方探针未改。受影响的后端 3621/前端 971 项、16/3 专项、两项拒绝 smoke、lint/typecheck/强制 type/build 均 exit 0。主控[新 20 次命令的 200 个 source 引用核对](task-0-fix1-evidence-integrity.json)全部匹配；两席限定复审均确认原 Important 全部 ADDRESSED，无新增 Critical/Important：[SPEC 复审](../reviews/task-0-fix1-spec-rereview.md)、[QUALITY 复审](../reviews/task-0-fix1-quality-rereview.md)。主控核对其完整报告、最终十源与真实结果后关闭 EXP。QUALITY 新增非阻塞 M3：Python smoke 后置哨兵的事件集取自被测守卫，当前实际集合完整且主守卫拒绝已证明，未来回归防护独立性建议保留至最终代码复核。原 provenance/warnings/前端测试源码覆盖率限制继续保留。主控据两席闭环定向同步 EXP CLOSED；下一卡为 Task 1 共享模型，六张产品卡与整体验收未关闭。
