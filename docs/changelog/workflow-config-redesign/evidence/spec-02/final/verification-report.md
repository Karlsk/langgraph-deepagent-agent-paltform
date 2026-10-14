# Spec 02 验收报告

**结论：PASS。** O01–O12、S02-01–16及11项产品场景全部闭环，无未解决的必需验收项。Spec 03/04及实际供应商在线冒烟不属于本次交付。

验证日期：2026-10-14（Asia/Shanghai）。基准：[Spec 02](../../../spec-02-output-contract.md)、[总体设计](../../../00-overall-design.md)、CONTRACT-v2 §4.20及AGENTS.md。用户已确认实施计划，继续本地 `workflow-reimp`，未使用worktree，未推送、合并或部署。

实施基准 `3ccf1f4a52e75748001cb909e144a8944e744b62`；任务1–8至 `d87ebd4f25f997647b1f5a091343f5755ced7539`；最终修复 `cf7f0c05`。最后门禁执行于最终修复源码，提交后仅8份测试的格式整理，AST完全相同，见[等价检查](format-ast-equivalence.json)。实际文件SHA、锁文件及整段diff保存于[源码指纹](source-fingerprint.json.gz)和[实现diff](implementation-snapshot.diff.gz)，不以HEAD代替脏工作区标识。

## 七维结果

| 维度 | 结果 | 当前证据与边界 |
|---|---|---|
| 编译、静态检查 | PASS | compileall退出0；make check：ruff通过、pyright 0错误/0警告；前端vue-tsc与Vite build通过 |
| 单元测试 | PASS | 4381 passed，467 deselected，327 warnings，275.39s；strict-markers；最终HTTP/TCP隔离生效 |
| 功能 | PASS | O01–12及11场景；真实PG400 passed/2 warnings/163.99s；前端1386 passed/131文件/52.96s；实际浏览器闭环 |
| 当前接口契约 | PASS | §4.20十一函数签名、OutputStaticIssue、StructuredResult、OutputNode、facade及ValidationContext逐项比对；既有冻结签名6项通过 |
| 覆盖率 | PASS | workflow 7649/8105=94.37%；host LLM 237/273=86.81%；合计7886/8378=94.13%，门槛80%；前端核心5文件99.81%行/语句 |
| 依赖、现有产品回归 | PASS；历史兼容N/A | kernel依赖方向通过，仅既有api/security composition roots使用app.core；隔离app.main导入通过；保留快照/pin/history/audit/SSE回归。产品未上线，不执行历史DSL转换/兼容门禁 |
| 性能冒烟 | PASS | 单元最慢3.97s（冷导入隔离），无>5s；纯模块导入无DB/网络副作用；snippet三规模并发/重复粘贴性能测试通过，无生产SLO声明 |

原始输出：[unit](unit-final.log.gz)、[PG](pg-accepted-current.log)、[前端与覆盖](frontend-accepted-current.log.gz)、[make check](check-accepted.log)、[type-check](frontend-type-accepted.log.gz)、[build](frontend-build-accepted.log.gz)、[compileall](compileall.log)、[新签名](signatures.json)、[既有签名](established-signatures.log)、[依赖](dependencies.json)、[app import](app-import.log.gz)、[importtime](import-time.log.gz)。所有最终门禁退出0；旧失败日志仅作诊断。

覆盖率逐模块和缺失行见[完整JSON](coverage.json.gz)及[摘要](coverage-summary.json)。低于80%的单模块：既有host service 73.91%、sandbox_worker 40%、store 71.85%；主要是子进程及真实PG路径未计入unit覆盖。本阶段门槛是workflow整体80%，新model_parameters 100%、outputs_contract 100%、output_bindings 90%、OutputNode 96%、LLMNode 97%。建议后续用子进程覆盖汇集/PG coverage补齐这些既有路径；不将unit数字冒充其覆盖。前端核心范围为taskOutputs、nodeDescriptors、v2Catalog、OutputNodeForm、LlmNodeForm；分支90.83%、函数83.33%，不是整个前端覆盖率。

## 原任务映射

| 原条目 | 实现与行为测试 | 证据 | 状态/下一步 |
|---|---|---|---|
| O01 | §4.20、node_configs/node_types、test_spec02_experiments；当前DB JSON列无需新迁移 | preflight、task-1、signatures、PG往返 | PASS，无 |
| O02 | test_output_bindings、test_output_publish、test_outputs_contract、test_output_runtime的行为RED | task-2/3/4原始RED与GREEN | PASS，无 |
| O03 | output_bindings、node_output_contracts、OutputNode、compiler/reducer | task-2/3；final unit | PASS，无 |
| O04 | writer互斥证明、required完成组与ref可得性 | task-4；publish/topology回归；浏览器互斥/并行/Loop | PASS，无 |
| O05 | 单一check_node_static、容器校验、所选范围准入、参数省略/零值 | task-5；test_output_admission_paths；final unit | PASS，无 |
| O06 | store/registry/exact pin/debug/snippet；不可变正文与hash | task-5；PG400；test_output_contract_roundtrip | PASS，无 |
| O07 | taskOutputs、OutputNodeForm、真实Node画布、结果声明入口 | task-6；前端1386；浏览器清绑定/孤立声明修复 | PASS，无 |
| O08 | text/structured业务schema、资源能力声明、验证SDK adapter | task-1/7；真实SDK+MockTransport矩阵 | PASS；真实vendor冒烟N/A |
| O09 | test_llm_structured、能力/采样/usage/callback/格式与重试矩阵 | task-7原始RED/GREEN；final unit | PASS，无 |
| O10 | llm_structured/LLMNode/provider facade/model_parameters | task-7；review序列化修复；final unit | PASS，无 |
| O11 | LlmNodeForm字段表、result目录、mode草稿、采样清除 | task-8；浏览器structured→output→精确子流 | PASS，无 |
| O12 | 独立整段review、集中修复、七维/PG/browser/文档 | 本报告、review.md、progress.md | PASS，无 |

Task 1–8各自测试、全量门禁与提交保留在[账本](../progress.md)和对应task目录。格式整理后Ruff移动pytest fixture的noqa注释，收口lint曾报12个F811；仅修正测试注释后make check重新通过，AST再次一致，见check-format-failure.log和check-closeout.log。

Task9结束专项139 passed/3 warnings/5.98s，在最终全量之后只确认当前接口链路，没有冒充新的全量运行。

## S02语义映射

| 原语义 | 已验证要求与位置 | 状态 |
|---|---|---|
| S02-01 | output ref改名、声明object子字段、模板/原类型/递归值；拒绝未知json路径及list索引；test_output_bindings | PASS |
| S02-02 | 空config、真实推导/显式冲突/未知类型不得伪装；node_output_contracts、output_bindings | PASS |
| S02-03 | task外层/END、禁止body/回边/业务后继；真实HTTP单节点debug及事件；output admission/topology | PASS |
| S02-04 | 编译包装写通道、仅正式output贡献流结果；test_output_runtime、browser-layout-ignored | PASS |
| S02-05 | 每个绑定必须解析、extra/type严格；output node与容器错误回归 | PASS |
| S02-06 | 合并类型/object结构；用户required/default/description保留；output bindings/publish/UI | PASS |
| S02-07 | 每个声明必须有提供者；不自动删孤立声明；test_output_admission_paths、browser-orphan-repaired | PASS |
| S02-08 | 共同写静态拒绝，互斥同型可用；运行reducer重复写兜底（即使同值）；output runtime/publish | PASS |
| S02-09 | 每成功完成组required及ref可得性证明；零轮Loop/非重复gate/环/不同长度join | PASS |
| S02-10 | 统一validate_field_values，缺失保留缺失、不补default/null、审计failed终态 | PASS |
| S02-11 | task模式规范response或result/model/tokens；不以Node.outputs假装生成；LLMConfig及UI | PASS |
| S02-12 | 已验证SDK原生adapter或严格JSON；重复键/非有限数/围栏/尾文/错型/extra失败 | PASS |
| S02-13 | 429/5xx tenacity重试；格式失败一次请求、不纠正/猜测降级、错误脱敏 | PASS |
| S02-14 | parsed/raw来源及usage/callback/trace保留；actual SDK离线exporter和审计回归 | PASS |
| S02-15 | chat文本Answer/history资格不变；structured仅task，不stringify业务对象充当Answer | PASS |
| S02-16 | 节点→资源→SDK优先级；缺省省略/null拒绝/零值保留、extra冲突；SDK实际payload验证 | PASS |

## 十一项产品验收场景

浏览器使用真实app.main路由、认证账号、保存/发布/运行/审计及一次性PostgreSQL；模型是实际ChatOpenAI SDK+显式MockTransport，HTTP是声明mock_enabled。浏览器checkpointer为MemorySaver；真实PG checkpoint/重放另由PG400覆盖。harness替换生产lifespan启动，关闭Langfuse外部发送、自动会话命名和后台memory_add，保留本任务DATA_ROOT的真实L2上下文历史。不能据此声称生产startup或实际供应商可用。

| §8场景 | 浏览器观察及额外行为证明 | 证据 | 结果 |
|---|---|---|---|
| 1 | LLM.response→summary，保存v2，结果只含summary，保留引号/换行 | browser-text.dom.txt / png | PASS |
| 2 | HTTP声明object.order_id原类型；缺值/错型失败；恢复合法HTTP v4 | browser_http、browser-http-missing、browser-http-wrong_type | PASS |
| 3 | 条件true/false分别返回left/right，发布v2；缺路径拒绝并定位outputs/0 | browser-exclusive-*、browser-missing-publish | PASS |
| 4 | join→summary=LR；并行重复summary同时定位两个nodes/i/inputs/summary；不同字段合并见runtime单测 | browser_parallel、browser-parallel-conflict-final.dom.txt、unit | PASS |
| 5 | loop.collected排序one/two；output进入body拒绝；零轮必填见publish单测 | browser_loop、browser-loop-output-body.dom.txt、unit | PASS |
| 6 | structured summary/count0，经正式output与子流引用；普通文本返回failed且单次SDK请求 | browser_structured、browser-structured-format-failure、browser-sdk-requests | PASS |
| 7 | ui_layout.draft写WRONG/count99并保存v2，实际仍输出结构化摘要/count0 | browser-layout-ignored.dom.txt / png | PASS |
| 8 | 子流当前v3显式删除summary，父流仍pin子流v1并成功；所有20份浏览器快照hash校验通过；发布/App精确pin由PG回归补齐 | browser-parent-after-child-save、browser-pg-observations、PG400 | PASS |
| 9 | 父/子交换report字符串/count int0，重启后冷/热相同；坏hash/缺pin fail-fast | browser_parent、browser-layout-ignored；PG与pin单测 | PASS |
| 10 | output HTTP调试report/count成功，PG断言零DML/DDL/审计写；片段导出、显式外部绑定、粘贴新UUID，内部引用与冲突由真实ASGI goldens补齐 | browser-output-debug、browser-output-snippet*；output-debug-pg.log、PG400 | PASS |
| 11 | 新离线chat连续两轮真实SDK token/SSE、刷新保留双方history，Answer panel；运行实例/重放/游标/断线由PG与unit回归 | browser-chat-offline-history、browser-chat-answer-panel、browser-chat-accepted-history.jsonl；PG400 | PASS |

每个`browser-…`名称对应本目录同名前缀DOM或PNG；[浏览器任务结果](browser-task-results.json)、[只读PG观察](browser-pg-observations.json.gz)、[harness边界](browser-harness.json)补充数值。无效schema草稿原文保留、mode锁定（未声称无效期间名称已成功提交）；切换模式保留下游refs并显示REF_NOT_FOUND；清除binding不删声明，工具栏结果表单可由用户显式删孤立summary并保存，count保持。见browser-invalid-schema、browser-mode-ref-error、browser-orphan-repaired。

## 复核与原始失败

[唯一整段独立复核](review.md)提出3项Important/P2、0 Critical：跨层预算覆盖、SDK静默丢temperature、孤立结果声明编辑入口。一次集中修复后同一reviewer限定复核，前两项属性检查中的Responses序列化缺口已继续补齐；最终真实payload测试通过。浏览器另发现字段locator与完整output HTTP白名单遗漏，已真实RED→GREEN。无未关闭Important/Critical，无本次deferred Minor。

保留PG初轮81失败/16错误（过时夹具和driver假设）、后续24/2失败直到400通过；FE incomplete Node DTO三失败和新增测试类型错误已修复；guard预加载httpx破坏冷纯导入，改为lazy import hook后全量通过。output debug首轮fixture别名错误不作为行为RED，恢复实现后取得两项真实HTTP失败再GREEN。`review-*`、`output-debug-*`、`pg-first/repair-*`、`unit-guard-preload-failure`等原输出仍在本目录，压缩清单见[清单](compressed-evidence.json)。所有开发夹具直接采用当前契约，未提供运行转换器。

## 验证环境事件与限制

第一次浏览器chat中，后台`_fire_memory_add`启动mem0；旧TCP guard允许loopback，因此外部请求经本机代理到`api.minimaxi.com`，观察到一次真实请求。内容只有任务生成的“first offline chat”和离线回答，无用户业务内容。该chat session及旧backend-current日志被排除，立即停止专用后端。mem0 PG配置指向本任务15449测试库；不宣称该失败轮次没有外部I/O，也不宣称它未初始化记忆存储。

纠正后的[guard源码](network-guard.py.txt)只允许15449 owned PG TCP及Unix IPC，禁用真实HTTP/asyncHTTP（包括本机代理），只放行显式MockTransport；[探针](network-guard-probe.log)证明在transport前阻断HTTP和proxy TCP。最终unit4381、PG400及新chat session `45e625a4-3979-4e4d-b967-45747e7118e5`采用此guard。harness仅禁用memory_add，保留L2历史，旧账本关于上下文一起禁用的初步说法以此最终事实纠正。此事件为已纠正的测试隔离问题，不采用失败轮次作离线合格证据；外部真实vendor冒烟仍N/A。

浏览器无JS error，有一条既有Element Plus width0警告，见browser-console.json。backend重启使旧InMemory task id补读404，发生在新的POST /tasks/stream之前，持久审计回退200；新运行成功，PG/live重放测试通过。327 unit warnings包括覆盖收集与既有ReAct弃用及三项测试有意传递use_responses_api的SDK提示；PG两条ReAct弃用；构建有既有Rollup注释/chunk提示。保留范围界限：实际供应商原生能力、生产Langfuse平台与生产lifespan未在线验证；SDK callbacks/raw usage/离线trace已覆盖。

PG只使用带task/purpose标签的容器`pml-spec02-final-pg-d87ebd4f`（id `0e974c221394f516d59fb0438c72eba62463011bf13acf1a33f4fb341fb71469`），127.0.0.1:15449，workflow_fix01_test/workflow_test，migration head `w9e5c1a7f3d4`；身份/label见pg-identity.json和pg-labels.json，迁移输出见pg-migration.log。部署15432/8000及其他容器未使用。仅在证据持久化提交后清理本次容器、8009后端、5179 Vite及自建浏览器tab。清理已完成，见[清理记录](cleanup.json)；容器身份和两个进程命令再次核验后移除，当前分支及其他资源保留。

SDN开发模板的assign仍为P8未实现依赖，按当前准入报NODE_TYPE_UNKNOWN；不是Spec02待修漏洞。用户草稿不改写或删除；版本、审计、聊天历史作为当前产品功能保留，历史DSL兼容N/A。

## 复现与证据保存

Python依赖与前端锁文件SHA在源码指纹中。全量unit命令见[runner](unit-runner.py.txt)：`uv run --no-sync pytest -m unit -q --strict-markers --durations=10 --cov=app.workflow --cov=app.services.llm --cov-report=term-missing --cov-report=json:… --cov-fail-under=80`。PG在确认owned容器身份及`P6_ALLOW_PG=1`后运行`tests/integration/workflow/` integration标记；测试guard通过WORKFLOW_TEST_CONTAINER_NAME/ID与数据库URL校验，密码不作为报告内容。前端日志首部保存完整Vitest coverage include参数；另运行npm type-check/build、make check、compileall及隔离app.main导入。实际SDK探针不发送请求。

大日志/JSON gzip无损压缩；[清单](compressed-evidence.json)记录原字节SHA。任务临时brief、任务门禁log及整段review diff已复制execution-scratch，持久化后才删除对应临时workspace。证据保存不是重新执行；报告只引用注明时点的真实结果。
