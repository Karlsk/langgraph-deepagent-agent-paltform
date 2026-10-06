# P6-02 Task 6 收口（2026-10-06）

TC-P6-02-06 已实施并完成独立契约、质量复核及一次限定修复复核。最终产品/测试 `dfe5c11ae44126b4b15103c4ff662d42c84468fc`，原 Task 基准 `b818c42cda9cabfe6c5b592835de1515134e2b95`，初次候选 `7536374d2a64cf2093cd5755f66dd1612b6fd351`。当前完成 TC-01..06；TC-07、实际 PostgreSQL 零写入、后端生成响应联测、整段复核和七维产品验收仍未完成。

本卡交付 typed prepare/execute API、内存状态机、变量替身与上下文表单、结果/过程树及 Designer 接线。prepare 的归一化和 pin 保留在隔离副本，execute 使用该副本和 hash；不 PUT、不回写画布、不存浏览器历史，不查询正式审计或混入 SSE overlay。实际 Axios 拦截器及 mounted 面板/画布测试覆盖迟到 success/error、认证不重发、错误定位、失效和未收到结果。替身仍是字面输入，后端保持权威校验。

## 实施与复核

[原始要求](task-6-brief.md)、[接口交接](task-6-handoff.md)、[复核约束与工程裁决](task-6-review-context.md)和[实施报告](../task-6/task-6-report.md)均持久保留。两位 fresh 独立审查者的[契约原文](../reviews/task-6-spec-review.md)与[质量原文](../reviews/task-6-quality-review.md)发现两个不同的重要问题：

- I1：整个 Designer 捕获 input/change，发布备注也清空调试。原作者用 ready/running/finished 三个 mounted RED 证明，改为显式草稿区域，保留调试子树例外。
- I2：key 输入改动后恢复原值，依赖原生 change 清理而持续锁定。原作者用原生 focus/input/恢复/blur、无 change 和无 Vue flush 的两个 RED 证明，改为输入恢复时同步清空 marker；保存沿用原 dirty 规则。

修复只改 Designer 和对应测试。[两席原始问题](task-6-fix-findings.md)的三个段落经[独立限定复核](../reviews/task-6-fix-review.md)逐项 ADDRESSED；0 Critical/Important，修复未发现新问题。没有重复整轮质量审查或由实施者自审代替独立复核。

## 命令与来源

最终修复证据见 [fix-round-1](../task-6/fix-round-1/evidence-integrity.json)：122 focused、92 文件/965 前端测试、强制 type rebuild 与 build 均成功。[最终全量原文](../task-6/fix-round-1/frontend-full-final.log)、[强制类型原文](../task-6/fix-round-1/typecheck-final.log)、[构建原文](../task-6/fix-round-1/build-final.log)及每条 command.json 保留实际 argv/cwd/env/时间/exit/完整 BEFORE 受控来源。后端未修改；原 [3588 unit/418 deselected/324 warnings](../task-6/unit-final.log)、[lint](../task-6/lint-final.log)、[pyright](../task-6/backend-typecheck-final.log)经来源/依赖/环境范围核对仍适用，未机械重跑。

主代理只读核验 [初次候选证书](task6-candidate-evidence-check.json)、[修复证书](task6-fix1-evidence-check.json)、[最终全 Task 6 来源与覆盖率证书](task6-final-source-coverage-check.json)。合计44条历史/本轮命令，729491条完整受控来源引用，另228条明确的保密省略；修复三门禁17888个当前输入一致，所有14个Task6产品/测试文件对应最终源码，修复无 evidence source 漂移。主代理及复核者没有重复 suite/probe。

新增可执行行以 git BASE 差异与实际 V8/Istanbul statementMap start.line 交集计数，每条源码行取实际映射计数；这不是分支覆盖率。修复新增8/8，最终全Task6新增307/307（100%），每个可执行文件≥80%；类型声明分母0，后端本卡新增0/N/A，不合并两端平均。[最终 coverage](../task-6/fix-round-1/coverage-final/coverage-final.json) SHA-256 `0f62a3c0bbbdb22fa99888b302c0e843601f3fec99e88e54bf9f69b4e347fbff`。

历史的未消费 deferred/mockOnce 错误、被 OS 拒绝的 provider-list 网络尝试、Vite 静态 localhost guard 准备失败，以及真正强制重建 TS2589 失败均保留并明确分类；不将 harness 错误算产品 RED，也不将修复前通过当最终证据。最终 Node guard 仅离线返回 localhost 解析值，所有实际连接/外部DNS/http/fetch被阻止；后端完整guard、PG0及假能力保持。

## 保密例外和遗留边界

初期 collector 误收入12个 ignored 运行态 YAML 的副本，仅删除本卡自有快照副本；原运行文件保持原 hash，无受控源共享 digest。[privacy-omissions.json](../task-6/privacy-omissions.json)逐条声明228个历史引用，原命令/日志未改。这些缺失原文不被声称仍可读取；其余受控来源完整。修复 collector 从开始排除此类 runtime；生成缓存排除及活跃依赖原文范围见实施报告。未访问PG、真实LLM、生产Valkey或部署平台。

两席相同的 Minor 是 Node localstorage/Vue stub、SQLite 资源及大 chunk 警告，继续交最终复核，不压制、不宣称无害或 warning-free。先前Task1 serializer、SQLite归属、React SDK、EXP span、Task5常量断言等也未随本卡自动关闭。实际PG、后端golden、性能/整段兼容和七维报告属于TC-07；组合DoD保持未勾选。

## Rulings I made

1. 共享 FieldDefDTO.default 改为可选，直接表达实际 wire 的 absence/null；不复制 DSL 或注入 null。错判代价：本地TS类型/消费者/测试修正，无数据库或冻结引擎迁移。
2. 共享 node-debug 测试 fixture 用于 DTO/deferred 配方复用，不代替后端生成 golden。错判代价：本地测试 fixture/消费者调整。
3. 草稿捕获必须排除调试替身与非草稿控件，仍覆盖未提交/无效原文；I1修复落实此原约束。错判代价：本地 DOM 标记/事件接线及测试调整，无持久数据/API变更。
4. 两个全新调试客户端均单次 opt out auth replay，避免现有 refresh helper 在 await 内写认证/存储；其他调用默认策略不变，两席已独立检验契约适配。错判代价：本地prepare config/认证提示及测试调整，无后端公开端口迁移。
5. Provider列表使用具名fake，保留实际debug Axios链；新增证据层Node preload guard及负向smoke。只允许固定离线localhost lookup供Vite启动，不委托真实DNS；guard变动后重取最终适用证据。错判代价：本地fixture/guard/env修复及对应检查重跑，无产品范围变化。
6. 运行态 YAML 采用声明的保密省略，只删本卡快照、保留原文件/原日志/实际manifest，证书分别说明受控来源与例外。错判代价：证据分类与来源重核，无原数据/API变化。

本轮仅当前分支本地提交；未 push/merge/deploy/reset。继续 Task7，P6-03 snippet 随后独立澄清/冻结/计划，不提前实施。
