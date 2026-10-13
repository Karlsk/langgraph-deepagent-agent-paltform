# Task 4：N06/N07

源码基准 `ffaa055`；当前本地 `workflow-reimp`，无 worktree。15 项描述/准入行为 RED 见 red.log；额外 5 项原构造静态要求 RED 见 constructor-red.log。GREEN 覆盖六类模型/默认/输出、纯冷导入、原子插件替换、目录隔离、PUT/preview 字段定位、局部 debug/snippet 范围、历史 root/子 pin 和 v2 容器差异。

最终 backend unit＋workflow coverage：4157 passed / 463 deselected，196.68s；workflow 94.48%。make check：lint 与 pyright 0 errors / 0 warnings。API 支持认证 401/200、限流 429；无 registry/DB 依赖及环境值泄漏。完整日志/coverage 压缩为 gzip，raw-manifest.json 记录原始 SHA-256；旁边 .log 保留尾部摘要。初次全量暴露的未知测试插件现按具体 fixture 显式注册；历史模板/卸载插件使用 snapshot/已提交事实。保留旧参考/安全/运行断言，原 Loop/SubWorkflow 特定错误码并存共享形状诊断。

pure configs 保留原字段/default/coercion；节点模块重导出同一类。原工厂二参注册及 uniform ctor 保留。新输入/参数规则仅 submission，root build 与已钉选子流 snapshot；原 host HTTP/Python/provider/tool 服务门禁继续执行。v2 list/json/无 fields object 节点输出仍原宽松，workflow 输出原严格。新增参数装配历史变化仍见批准提案 §4。

历史 P6 性能 JSON 的本次观察另存本目录，不覆写旧档。Task 3 提交后前端全量 task-done 日志也已持久于 task-3/task-done-test.log.gz。
