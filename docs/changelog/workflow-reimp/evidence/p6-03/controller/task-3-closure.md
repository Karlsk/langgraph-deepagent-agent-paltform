# TC-P6-03-03 收口

**纯准备卡已完成，P6-03 产品整体未交付。** 基线 fd9f1e56，源码提交 6bdc36cf。确定性 key 改名、完整原路径一次改写、显式绑定、真实作用域证明、规范 hash 及 blocker/draft 分类已实现。[初始报告](../task-3/implementation-report.md)和[修复报告](../task-3/fix-round-1/implementation-report.md)保留各自时间边界。

[初审 SPEC](../reviews/task-3-spec-review.md)/[QUALITY](../reviews/task-3-quality-review.md)发现两个 Important：同位置重定向引用碰撞掩盖已填非法目标；复制节点自身非法 Answer 标记被误归为 draft。真实 RED/GREEN 修复后，[限定复审 SPEC](../reviews/task-3-fix1-spec-rereview.md)/[QUALITY](../reviews/task-3-fix1-quality-rereview.md)均全项 ADDRESSED，无新 Critical/Important。测试名称 Minor 已修正，既有四条 React 告警继续保留。

最终同源 unit 3844 passed/442 deselected/4 warnings，lint/typecheck 通过，748 项覆盖率回归通过；本次修复 13/13 可执行变更覆盖，累计 430/448（95.98%）：snippet 182/182、topology 7/7、resolver 21/21、validation 220/238。每个非零变更文件均超过 80%，未覆盖行仍在报告中。全回归会执行假能力路径；snippet 方法本身不执行节点或构造客户端，此卡不宣称整个测试进程从未执行节点。

主控独立核对[初始 24 命令/601 引用](task-3-evidence-integrity.json)与[修复 16 命令/408 引用](task-3-fix1-evidence-integrity.json)、公开 AST、原 rewrite 行为及历史证据。两席复核后再次核对全部 192 候选文件和文件集未变，随后才执行批准的 Step7；[提交记录](../task-3/postcommit-report.md)证明提交及工作区字节一致。两份原始未提交审查包、指纹清单及生成器已[逐字节持久归档](task-3-review-packages/preservation.json)，可在临时 workspace 清理后复核。

初审单点[复现原文](../reviews/task-3-probes/preservation.json)、产品 RED、中间类型失败、旧源码成功记录、归档文件名导致的 lint 失败、并发归档 bootstrap 和过早覆盖率计算诊断均原样保留；不把这些失败当作最终通过。归档脚本仅改扩展名为 .py.txt，内容 hash 不变。

[配置准入分工](config-admission-boundary.md)、[真实片段内部证明边界](snippet-component-proof-boundary.md)及[六项工程裁决及误判成本](controller-rulings.md)仍适用。Task4 必须落实必要节点正式配置模型/静态准入、独立已提交只读事实和 HTTP；Task5 UI、Task6 三条正式产品链/实库/性能/七维验收均未完成。Task0 来源与哨兵限制、Task1 schema 隔离长期回归建议、Task2 adapter 分支补测建议不自动关闭。
