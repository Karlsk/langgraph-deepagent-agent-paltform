# 本任务资源清理

2026-10-14：docker inspect确认容器codex-workflow-spec01-fix-pg标签codex.task=workflow-config-spec01-fix，端口仅127.0.0.1:15449；唯一数据卷为本容器匿名卷56a35900cf48daf399d98c2268eca47b531515262aaa2a23af44ba7b2c91476c（无产品卷）。docker stop及docker rm -v均exit0，容器和专用匿名卷已清理。未操作其他数据库或容器。

Task7的brief、87通过的task-done测试原始输出和完成ledger已持久保存；源码提交a654d291。只读前端导出、Task7 scratch及本任务network guard在持久证据提交后删除；删除目录不跟随其中指向项目node_modules或持久ledger的符号链接。
