# P4 正式验收证据

[原失败报告](verification-report.md) 记录 `cf6032d` 的 `ports.py` 依赖红线问题；[最终技术报告](verification-final.md) 验证方案 B 修复提交 `2dc51bc`。两份报告的源码边界与结论分别保留。

[修复证据与独立限定复核](model-fix/README.md) 和 [最终验证新增证据](model-final-verification/manifest.json) 可逐项核查。原首次验证的大文件按 [无损归档映射](archive-packaging.json) 压缩；早期 `integrity-manifest.json`/`redaction-manifest.json` 为压缩前快照，最终归档以控制器的最终清单核对。失败测量日志仍保留。

`signatures.json` 已从原命令输出中剥离前置环境提示，成为有效 JSON；原始完整字节保留为 `signatures.raw.txt`。字段内容未更改。

三份命令日志为通过仓库行尾检查仅去除尾随空格，原始完整字节另以 `.raw.gz` 保存；[归档映射](log-normalization.json) 同时记录归一化和原始 SHA-256，失败事实未改。
