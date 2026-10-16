# Spec01 最终证据

入口：[七维验收](verification-report.md)、[独立整段复核](independent-review.md)、[原spec](../../../spec-01-theme.md)、[唯一账本](../progress.md)。最终生产补修提交48afa9d9，文档提交不改变验收源码。

- commands.json：真实命令、退出码和执行边界；原始输出在executor/（gzip），RED/失败不是丢弃或改写后的日志。
- sources.json：本阶段所有变更前端源码/测试/配置/规范的最终SHA256；scope-check.json为基准及未改动后端/依赖/API路径检查。
- coverage-final.json.gz / coverage-summary.json.gz：最终1492全量V8原始结果；coverage.md为逐模块摘要。CSS另由消费者级联/对比/浏览器证明。
- browser-checks.json / browser-contrast.json：实际DOM尺寸/颜色/焦点/选区/实例/请求及12组对比；同目录PNG为真实浏览器截图，sse-*.txt为补读前后DOM。
- console-*.json：原始warning/error，保留认证表单卸载警告。drawer文件含该探查tab此前的storage-denied日志；不是独立新增3条。
- executor/：原执行器简报、实际命令、guard、fake/harness、资源身份、请求路径流水、review diff等逐字gzip归档。历史生成脚本只作证据，不替代最终源文件；build-task*生成产物不留作源码。
- resource-cleanup.json：owned exec session退出、端口拒绝连接、标签/偏好/视口清理；validation.json和manifest.json为可读性、源码、链接及完整性核对。

使用Python gzip模块可读取.gz；正文中明确区分单元模拟、测试head模拟、组件harness与实际产品页面。未修改/访问真实后端、DB或LLM。原生OS IME、负载/帧率基准未执行。390固定宽度表单与窄画布工具栏布局分别归Spec03/07，不冒充本spec交付。
