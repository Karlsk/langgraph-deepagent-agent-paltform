# Spec 01 上线前复验与01–04文档收口（2026-10-14）

用户明确产品尚未上线，无兼容性问题，并授权收口01–04文档。验证基准为源码69b9aa3e、两份Spec01文件及AGENTS.md；此后改动仅为文档与原始证据归档，产品源码不变。有效接口集中到CONTRACT-v2§4.19，原提案作为批准记录。

## 当前结论

Spec01功能已实施并复验，当前文档收口完成。Spec02–04设计已收口、待实施；没有把文档更新记为output节点、结构化LLM、专用表单或撤销功能已交付。历史兼容不再是后续验收门禁。快照/hash、准确pin、聊天历史、运行审计和草稿保真继续是产品正确性要求。

| 维度 | 当前结果 | 原始证据 |
|---|---|---|
| 编译 | compileall、Ruff、Pyright通过（0 errors/0 warnings），当前工作区前端force type-check/build通过 | compile.log.gz、check.log.gz、frontend-type.log.gz、frontend-build.log.gz |
| 单元 | 后端4198 passed/470 deselected/329 warnings，204.72s；strict-markers。前端1418 passed/127 files，29.02s | backend.log.gz、frontend-tests.log.gz |
| 功能 | N01基线/批准可追溯；N02/03配置分区、绑定、参数/重试；N04/05删除/草稿；N06/07纯描述/准入/API；N08权威描述消费均有实现和通过的行为用例。N09自动门禁fresh，PG/浏览器复用此前实际证据 | 原执行账本、当前全量日志、源码指纹 |
| 接口 | DTO字段、注册关键字参数、ValidationContext尾部字段/默认值符合当前契约；六类描述稳定hash/深隔离；API认证/限流/无DB、先于动态路由 | contracts.log.gz及对应行为用例 |
| 覆盖 | workflow7093/7508=94.47%≥80%；node_configs/node_descriptors/catalog100%，node_types98.68%、validation96.32%；宿主补充采集llm_store100%、provider_service88.89%；新增FE三个核心模块语句/行100%，分支94% | coverage.json.gz、coverage-host.json.gz、frontend-coverage-summary.json |
| 依赖/回归 | 五个纯模块无宿主/runtime节点依赖；app.main在外部TCP阻断下导入；全量当前回归通过。旧版本兼容不作为独立门禁 | contracts.log.gz、backend.log.gz |
| 性能 | node_types冷导入约137ms；最慢单测call2.37s，无>5s单测 | importtime.log.gz、backend.log.gz durations |

测试使用fake模型，Python额外阻断非回环TCP；没有真实LLM调用或安装依赖。完整日志中的warnings如实保留。最初宿主coverage使用文件路径选择器产生未导入提示，随后按模块名在71项宿主测试与80项Provider API测试独立采集并合并，报告宿主数字只取纠正后的coverage-host。

## 真实环境证据边界

本次未重新启动PostgreSQL或浏览器。此前final/的真实浏览器Golden Paths覆盖连续编辑/保存、模型绑定fake执行、四类删除、Loop三策略、无效JSON与同名变量选择；所有相关前端源码/测试指纹仍一致。此前history-compat-fix/的48项PG包含正式保存/预检/调试/snippet、发布版本/子流pin和零执行写入，补修核心源码指纹仍一致。旧记录保留实际时点，不能称为此次fresh PG/browser。

副本文件已按用户授权清理；此次直接在当前工作区跑前端门禁，不再需要只读导出。旧报告中的副本语法FAIL不代表现在状态。

## 遗留与处置

无新Critical或接口/功能失败。复验发现的文档前提过期、状态过期及提案承担接口来源问题已在本次文档收口处理。

非阻塞补测建议：workflow/store.py71.85%（未覆盖分支包括95–96、169–208、754–767、810–844、999–1021、1039–1066等），sandbox_worker.py40%（170、178–208、210–223、228–254等），完整行号见coverage.json.gz；后续补存储分支并核对沙箱子进程覆盖采集。provider_service.py42–43/99未覆盖，建议用受控本地session补上下文与事务内校验测试，不连接产品数据库。Provider API测试的SQLite连接未释放ResourceWarning及构建大chunk提示保留，不宣称消失。

当前代码保留已有submission/snapshot内部路径；本次只改文档，未移除运行分支。Spec02 O05明确实现单一当前静态/容器检查；该项仍未实施，不能通过改验收文本声称代码已统一。

全量pytest生成的三份旧性能JSON已恢复执行前字节。未修改产品代码、测试、旧证据正文、数据库或快照；没有push/merge/deploy。命令原始结果与无损gzip校验见manifest.json。
