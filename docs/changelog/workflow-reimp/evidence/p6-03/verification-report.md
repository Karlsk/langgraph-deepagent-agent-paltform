# P6-03 七维验收报告

**总体结论：PASS，获批 P6-03 范围已完成实现、独立复核、七维验收及文档收口。** I1 已关闭，无未解决 Critical/Important；8项非阻塞Minor保留。修复提交及1525 blob/1515候选字节核对通过，持久证据归档、21冻结Python块/本地链接核对和本计划workspace清理完成。文档提交的最终receipt单列，不声称push/merge/deploy。

**对象**：[Spec-P6-03](../../spec-p6-03-snippet-copy-paste.md)、[CONTRACT-v2](../../CONTRACT-v2.md) v2.6.3、获批计划及 AGENTS.md。**验收日期**：2026-10-10；历史实施与本轮跨日执行的原始日期/时间边界保留。**范围基线**：`f7765fdc3596b72d45d38ce7370f485efa5b5628`。**最终修复提交**：`2334c51b1f1e40379e670e61268a381f0cc668d9`（parent `dd88d088db79b435a0a602b5bc59fc6f0c630ae9`）；六项修复由[候选](controller/final-fix-review-candidate.json)逐文件定位；[主控提交核对](controller/final-fix-committed-integrity.json)检查1525实际提交blob及1515冻结候选，字节一致。

本报告采纳 final-source-2 的九条同源结果：613项输入，identity `5f1033d683617cf352cfcd85d8800d8c35f25b4bb3695d98573bad19ec5f73a3`。控制器核对全部1515候选文件、九条源码/归档/raw映射及4346项受保护历史文件。旧607项快照的成功门禁和后续测试EOF空白检查失败均保留，不能把旧快照结果改写成当前结果。W/日志里一次“3x607”笔误已更正为实际3x613（工具结果1839），不修改旧记录。

| 原条目 | 要求 | 实现/检查 | 证据 | 状态与边界 |
|---|---|---|---|---|
| §8 编译 | lint/typecheck/Python编译、FE强制type/build | ruff、pyright、compileall -q app、vue-tsc -b --force、Vite构建 | [九门禁](task-6/final-fix-wave/final-source-2/final-same-source-gates.json) | PASS，全部exit0；没有FE lint script，不冒充运行 |
| §8 单元 | 每卡与最终全量、严格markers、隔离真实外网/LLM | BE3986PASS/458deselected，FE99文件1124PASS；现有pyproject与本次命令strict-markers | 九门禁中的unit/FE raw及各卡closure | PASS；BE311条警告如实保留 |
| §8 功能 | 普通/完整loop/钉选子流三条链与反例 | 原三链、12实际ASGI作用域场景、mounted候选、实库只读/并发/正常执行 | [修复报告](task-6/final-fix-wave/implementation-report.md)、[16PG/product raw](task-6/final-fix-wave/final-source-2/final-pg-product-coverage.log) | 实测PASS；I1经独立限定复核ADDRESSED，无新增Critical/Important |
| §8 接口 | 权限/限流/限额/信封/实际DTO，拒绝无补丁 | 401/403/429/422/413/503/500、缺绑定200、实际字节与后端生成golden | Task4/5closure、当前unit/product/FE raw | PASS；非法已提供Bearer沿用422；极小payload限额的小型控制413信封边界披露 |
| §8 覆盖率 | 全基线产品变更执行行总体及每个非零文件≥80% | BE1317/1367=96.34%，FE358/359=99.72%，19文件全部达标 | [独立核算](controller/final-fix-source2-product-coverage-audit.json)、[Python](task-6/final-fix-wave/final-source-2/backend-final-coverage.json)、[V8](task-6/final-fix-wave/final-source-2/frontend-final-coverage.json) | PASS；执行行计数，不声称分支完整 |
| §8 向后兼容 | public/models/Phase/helper/异常/依赖、正式入口和画布回归 | 95既有成员、当前15兼容/依赖检查与全量 | [root public](controller/final-fix-public-contract-audit.json)、[当前完整性](controller/final-fix-integrity.json)、当前AST与全量 | 代码PASS；不触发有宿主初始化副作用的app.main/lifespan，不声称真实部署联通 |
| §8 性能 | 固定规模单次/并发/重复、限额边界 | ordinary/loop/128paths、4workers；目录每请求一次；真实tracemalloc/耗时 | [普通](task-6/final-fix-wave/final-source-2/observations/performance-ordinary.json)、[loop](task-6/final-fix-wave/final-source-2/observations/performance-loop.json)、[多依赖](task-6/final-fix-wave/final-source-2/observations/performance-many_paths.json) | PASS，固定批次观测；多路径聚合9.2715/12.4134秒，不是单请求分位数、生产SLO或RSS硬上限 |
| TC06 最终代码复核 | 一次整段+必要限定复核，所有历史问题有处置 | 完整报告C0/I1/M8；单次修复后SPEC PASS/QUALITY APPROVED | [整段报告](reviews/final-code-review.md)、[处置](controller/final-review-disposition.md)、[限定复核](reviews/final-fix-scoped-review.md) | PASS；I1关闭，8项Minor明确保留 |
| TC06 文档/导航/清理 | 状态/DoD/21Python块/链接/证据所有权一致 | 控制器收口核对 | [候选文档检查](controller/final-document-candidate-audit.json)、[全workspace归档](controller/workspace-handoff.json)、[实际清理](controller/workspace-cleanup.json) | PASS，最终状态修改再做本地链接/冻结块核对 |

## 原任务映射

| 原条目 | 实现与测试 | 独立复核/证据 | 当前状态 |
|---|---|---|---|
| TC-P6-03-01 | snippet_models、HTTP DTO；models测试 | [Task1](controller/task-1-closure.md)，79专项/3700unit及两席批准 | PASS |
| TC-P6-03-02 | 选区/loop闭包、原作用域/pin导出 | [Task2](controller/task-2-closure.md)，layout反例真实修复及两席限定复核 | PASS |
| TC-P6-03-03 | key分配、原路径一次绑定、原因分类 | [Task3](controller/task-3-closure.md)，两个Important修复闭环；本轮I1候选追加修复 | PASS；原卡及本轮I1限定复核闭环 |
| TC-P6-03-04 | 已提交事实、两管理员HTTP、限流/容量 | [Task4](controller/task-4-closure.md)，配置反例闭环；本轮native补齐 | PASS |
| TC-P6-03-05 | 原始Axios DTO/多选/copy/paste/原子应用/输入及会话失效 | [Task5](controller/task-5-closure.md)，真实Axios解析上下文修复；本轮候选picker | PASS；原卡及本轮I1限定复核闭环 |
| TC-P6-03-06 | PG/产品链/performance/覆盖率/cross-path/最终复核 | [原报告](task-6/implementation-report.md)、[观察器修复](task-6/fix-round-1/implementation-report.md)、[SPEC](reviews/task-6-fix1-spec-review.md)、[QUALITY](reviews/task-6-fix1-quality-review.md)、当前最终wave | PASS，文档/归档/本计划清理完成 |

## 当前实库证据

专属守卫只允许已核验的保留container身份和精确本地测试DB；只创建/删除本次p6_snippet_uuid schema。原offline wrapper仍禁PG；假模型/HTTP/工具、真实安装SDK和离线exporter用于正式链，绝无真实模型/远端tracing调用。私有DSN只保留hash，不归档原值。

27阶段=25正常PASS+2预期观察器反例FAIL（对应测试PASS）；52请求=32fact（含两反例）+20明确无facts。12新增作用域场景无SQL/native样本。SELECT索引集合与实际native样本逐请求匹配；额外SET样本同样按连接关联检查，不能错误要求全部样本都来自SELECT。正常facts隔离级别RR/readonly on；失败连接和no-facts阶段为空。observer_digest与service_reader角色分开；snapshot-first包含明确标识的第二连接writer对照，before/after可因该对照不同，不冒充零写入；下一请求看见新提交，已有pin不升级。正式产品链的正常审计写入另行分段。

[控制器完整性核对](controller/final-fix-integrity.json)独立比较16份public实际内容和关系/列/default/type/约束/index结构对象，测试前、清理前、清理后相等。所需workflow七表和宿主资产无export/prepare写入；不以mock Session或HTTP200计数代替此证明。M8的fingerprint失败路径cleanup仍未验证/未修复。Native成功export与prepare各功能已有证据；并未单独实测每个export不良结果，不声称所有端点×结果的笛卡尔积都测过。

## 作用域修复与证据来源

旧候选问题由[原纯探针](reviews/final-probes/catalog-probe.command.json)复现，其exit0是BUG证明，不是验收PASS或RED。本轮旧产品下desired-behavior RED：11BE失败、实际ASGI1失败、mounted11失败/3通过；Docker socket拒绝仅为搭建ERROR。最小修复使用正式_RefSite/_RefScope及原sys阶段规则；所有使用位置都需合法，外来body隐藏，合法global待接线和复制loop游标保留。前端按实际节点/边和重建uses/key_mapping筛选并合并重复路径选项。DTO/路径/Phase/异常无变更。

专项GREEN与最后九条门禁来源分开，最终实际后端generation先写current golden，最终native只比较、不再生成。测试新增EOF空行检查FAIL保留，修正后final-source-2取代旧快照的当前身份；不是产品RED。冻结reporter一度携带旧319摘要，新sealing工具仅纠正生成报告/警告metadata，原始unit/raw/九条gate源码未改，源码在执行前另行归档。完整命令/源码/hash/失败链见[实施报告](task-6/final-fix-wave/implementation-report.md)。

## 产品变更执行行

| 文件 | 命中/分母 | 未命中行 |
|---|---:|---|
| `app/core/config.py` | 15/15 | 无 |
| `app/schemas/workflow_snippet.py` | 36/36 | 无 |
| `app/services/workflow/node_admission.py` | 101/107 | 225, 280, 281, 323, 324, 341 |
| `app/services/workflow/snippet.py` | 164/173 | 114, 139, 155, 157, 205, 236, 262, 275, 281 |
| `app/workflow/api.py` | 142/149 | 1734, 1783, 1828, 1831, 1858, 1889, 1890 |
| `app/workflow/snippet.py` | 324/329 | 139, 219, 265, 266, 267 |
| `app/workflow/snippet_models.py` | 132/132 | 无 |
| `app/workflow/topology.py` | 7/7 | 无 |
| `app/workflow/validation.py` | 375/398 | 1394, 1432, 2273, 2274, 2289, 2292, 2319, 2328, 2333, 2334, 2350, 2400, 2410, 2411, 2416, 2419, 2566, 2669, 2670, 2714, 2724, 2725, 2732 |
| `app/workflow/value_resolver.py` | 21/21 | 无 |
| `agent-web/src/api/workflow.ts` | 18/18 | 无 |
| `agent-web/src/composables/useWorkflowDesignerV2.ts` | 42/42 | 无 |
| `agent-web/src/composables/useWorkflowSnippet.ts` | 93/94 | 92 |
| `agent-web/src/utils/request.ts` | 5/5 | 无 |
| `agent-web/src/views/workflow/WorkflowDesignerView.vue` | 48/48 | 无 |
| `agent-web/src/views/workflow/WorkflowSnippetDialog.vue` | 96/96 | 无 |
| `agent-web/src/views/workflow/canvas/WorkflowCanvas.vue` | 12/12 | 无 |
| `agent-web/src/workflow/v2Graph.ts` | 2/2 | 无 |
| `agent-web/src/workflow/v2Snippet.ts` | 42/42 | 无 |

统计是实际Git基线至当前U0新增行与Python executed/missing、V8 statement-start hit计数的交集。原unit可执行集合与追加native集合一致；没有遗漏变更文件、空分母或用全文件覆盖率替代变更行。

## 最后九条同源命令

| 记录 | cwd | exit | 完整argv/源码/输出 |
|---|---|---:|---|
| final-be-lint | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-be-lint.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-be-lint.log) |
| final-be-type | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-be-type.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-be-type.log) |
| final-be-unit-coverage | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-be-unit-coverage.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-be-unit-coverage.log) |
| final-be-compile | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-be-compile.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-be-compile.log) |
| final-fe-full-coverage | agent-web | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-fe-full-coverage.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-fe-full-coverage.log) |
| final-fe-type | agent-web | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-fe-type.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-fe-type.log) |
| final-fe-build | agent-web | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-fe-build.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-fe-build.log) |
| final-pg-product-coverage | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-pg-product-coverage.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-pg-product-coverage.log) |
| final-coverage-compatibility-ast | 项目根 | 0 | [argv/源码](task-6/final-fix-wave/final-source-2/final-coverage-compatibility-ast.command.json)、[raw](task-6/final-fix-wave/final-source-2/final-coverage-compatibility-ast.log) |

[613输入和hash索引](task-6/final-fix-wave/final-source-2/final-same-source-gates.json)含每条完整原argv、工作目录、实际elapsed/exit、raw及源码hash。Python3.13.11及已安装依赖/不变lock身份见[current environment](controller/current-environment.json)和各command记录；不冒称重新安装、真实网络联调或全应用启动。

## 限制、警告与遗留

- 当前BE311=307 literal SQLite ResourceWarning+4 React测试告警，PG1 React。FE15localStorage/23pagination/4router/5VueFlow/0el-dialog；构建2PURE/2mixed-import/1large-chunk。发出位置不等于资源分配来源；旧319和2831 el-dialog等保留历史状态。
- 当前raw pytest483.80秒与runner monotonic406.13952974999995秒同时保留，不归因、不归一化；这不是生产性能保证。
- 整段最终review的M1–M8明确非阻塞保留：独立guard inventory、长期schema/order隔离测试、source分支测试、Shiftbox/export断言、native-close/apply失败断言、revision/第二projection精确断言、golden精确bindings断言、fingerprint失败cleanup。未声称修复。P6-02六项Minor不自动关闭。
- Ruling19：原Task6产品RED未获得，不能把搭建/守卫/loader失败称为RED；既有Task1–5和本轮I1的真实RED分别归档。观察器真实RED/修复/限定复核保留，不使用已否定的原PG观察器报告冒充证明。
- 额外all-cached whitespace失败保留；当前source分别通过。Task0初始smoke源码缺口、早归档/后归档来源时间边界、空test-only FE分母保留。
- 原Docker-start负面探针自动审查拒绝且未执行，安全替代只用不能启动进程的audit事件；无伪造exit/平台联通结论。一次受检合成own-schema setup traceback按Ruling18保留，非普遍row-free/secret-scan认证。
- 浏览器JSON reader保守拒绝unsafe整数/非有限/重复键等，不支持每个后端有限数字；共享JWT非法已提供token状态、小型控制错误信封、host cold-import登记生命周期、nullable React span与debug/run生命周期边界均保留。
- Root首次3.9静态AST核对不适配、guard阻止readonly Git子进程的尝试均原状态保留；项目解释器静态核对PASS不冒充runtime guard执行。当前源码可按hash复用该声明证据。

全部19项自主裁决及错误成本见[前18](controller/controller-rulings-task6-harness.md)、[第19](controller/final-review-rulings.md)，§4.16引用勘误保留。以上裁决不豁免真实契约缺陷、必要检查或重要问题。限定复核、修复提交/身份核对、文档/链接/21冻结块与证据归档清理均已闭环，DoD按实际证据勾选。

当前门禁中的CONTRACT/spec仍按冻结归档字节验证；门禁完成后只修改其状态、任务/DoD与交接说明，源代码/测试/依赖未改。最终文档核对单列，不把状态文件当前hash称为门禁运行时的hash；不因此重复已有效的产品门禁。

归档共5462文件/232214037字节，以[workspace映射](controller/workspace-handoff.json)复用已有相同内容并保存37份新唯一字节副本，逐项核对后实际删除仅本计划目录；兄弟目录未变。首次静态提交审计路径形式假设失败、首次文档审计自引用输出尚未生成失败均保留于[命令历史](controller/closure-command-history.json)，后续更正只涉及root审计工具/文档，非产品RED。最终状态文档检查与本地提交receipt位于controller独立记录；没有额外产品代码或测试修改、重新全量测试、第二波修复或重复终审。
