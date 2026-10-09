# TC-P6-03-02 收口

**完成纯导出卡，P6-03 产品整体未交付。** 基线 be15c24c，导出源码 4273fff5，布局修复 fa447a08。[实施与修复报告](../task-2/implementation-report.md)、[初审 SPEC](../reviews/task-2-spec-review.md)/[QUALITY](../reviews/task-2-quality-review.md)、[修复复审 SPEC](../reviews/task-2-fix1-spec-rereview.md)/[QUALITY](../reviews/task-2-fix1-quality-rereview.md)均已完整核对，I1 ADDRESSED，无开放 Critical/Important。

初审发现真实画布 `ui_layout.nodes` 与扁平 fixture 错配；[唯一离线复现](../reviews/task-2-spec-layout-probe.md)证明成功导出丢失布局。修复覆盖普通/完整 loop/key=nodes、相对坐标和附加字段、源隔离与无布局，并将非法节点布局容器转为定位诊断。真实布局 RED、容器 RED、中间类型失败与最终 GREEN 均保留，不重写历史。

最终同源 65 专项、3765 unit（442 deselected、4 条既有 React 告警）、lint/typecheck、648 项覆盖率回归通过。本轮 5/5 可执行变更覆盖，累计 snippet 144/149、validation 133/143，总 277/292=94.86%。[初始 441 引用核对](task-2-evidence-integrity.json)、[修复 286 引用及 85 份旧证据字节核对](task-2-fix1-evidence-integrity.json)无不一致，旧 validation 内容/公开 AST 保持不变。初次最终门禁后 runner 仅增加自审脚本归档项，旧 runner 原字节保留；此为明确的后续来源变更，不是测试期间变更。

非阻塞 Minor 保留：既有 React 弃用告警；新增 source-adapter 的 output-provider/selected-Python 分支直接补测建议。Task0 provenance/guard 哨兵边界及 Task1 schema 隔离长期回归建议不自动关闭。原始日志空白保持 byte-exact；两次提交命令/结果分别保留在候选及修复目录。

[配置准入分工](config-admission-boundary.md)仍强制适用：Task4 必须复用正式 LLM/HTTP/React 配置模型和静态准入，证明相关坏配置拒绝及无关错误隔离。本卡不证明完整产品准入、HTTP、已提交只读 DB/事务隔离、UI 或三条正式执行链。进入 Task3，Task3–6 和整体七维验收继续待完成。
