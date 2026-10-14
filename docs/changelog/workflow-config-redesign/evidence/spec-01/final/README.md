# Spec 01 最终持久证据

2026-10-13 完成验证，2026-10-14 收口；源码 [source-fingerprints.json](source-fingerprints.json)，产品基线 f0ec797b，最终产品修复提交20e89af8。[七维报告](verification-report.md)、[独立终审](independent-review.md)、[命令/原始证据 manifest](manifest.json)。

- backend-final.log：4163 unit / strict-markers / workflow94.47% / 最慢2.43s，exit0。
- frontend-final.log.gz：1418 tests / 127 files / 三个新增核心模块语句100%，exit0；frontend-coverage/coverage-final.json 保留具体范围。
- postgresql-acceptance-final.log：45 项实际PG，含旧快照/pin/冷热调用及 API save/preview/debug/snippet、零写入，exit0。
- review-red.log.gz：五新回归真实失败（exit1）；review-green.log：86专项通过；独立终审原结论与一次修复见报告，无未关闭重要问题。
- check-closeout-green.log / compileall-closeout.log / contracts.log.gz / frontend-typecheck.log.gz / frontend-build.log.gz：最终门禁，均exit0。
- browser_harness.py 是仅本次本地验收的 fake 外部端口与临时DB夹具，产品前端/路由/参数装配/runnable 都实际执行。browser-before/after-reload/providers/variable-selection/delete/loop JSON、console/network/fake-calls 与截图保留。
- coverage-final.json.gz 为完整后端最终coverage JSON，coverage-summary.json为逐模块摘要；coverage.json.gz是修复前时点。compressed-manifest.json可验证解压字节与SHA256。
- performance-*.json 是本次既有性能测试生成值；原P6历史证据已恢复，避免改写旧验收事实。
- source-changes.diff.gz 保存已验收源码与基线差异，scratch删除后仍可复核。

原始失败日志保留，报告说明夹具/脚本错误与产品修复，不能将失败时点冒充通过。manifest为直接观察结果，未把pytest deselected、警告或未运行全量integration改称通过。只清理本任务拥有的服务器、一次性PG及scratch；用户web-ui-redesign内容不检查、不修改、不提交。
