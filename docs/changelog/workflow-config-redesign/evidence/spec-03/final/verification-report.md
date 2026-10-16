# Spec 03 最终验收报告

验证日期：2026-10-15。结论：**PASS**。F01–F09、S03-01–24及§7八类场景均已完成；无未解决 Critical / Important，无本次 deferred Minor。Spec 04 仍待实施。

> 2026-10-16仅纠正下表S03-18/19的编号映射，执行结果仍属于2026-10-15；原hash与纠正记录见evidence-manifest.json的documentation_corrections。当前联合补修见[补充报告](../../spec-04/joint-closeout/verification-report.md)。

基准：[Spec03](../../../spec-03-node-forms-references.md)、[总设计](../../../00-overall-design.md)、[权威契约§4.21](../../../../workflow-reimp/CONTRACT-v2.md)、项目 AGENTS.md 与已批准[计划](../../../../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-03.md)。本地 `workflow-reimp`，未使用 worktree。实现范围 `4ce948e7..fc331678e1ff28b2d2788bcc3127742866ac270c`；各任务提交与原始 RED/GREEN 见[唯一账本](../progress.md)。当前产品未上线，采用单一 schema_version="2"；未添加历史解释器、转换器或历史数据迁移。

## 七维结果

| 验证项 | 状态 | 当前证据与边界 |
|---|---|---|
| 编译 | PASS | compileall、make check（ruff + pyright 0 errors / warnings）、vue-tsc 与 Vite build 全部 exit 0 |
| 单元 | PASS | 4452 passed /469 deselected，strict markers；312.15s；网络阻断器覆盖真实 HTTP transport / TCP，模型与工具均为替身 |
| 功能 | PASS | F01–F09、24条语义和八类真实浏览器场景逐项见下表；完整 workflow 集成402 passed /111.86s；前端1486 passed /147文件 /41.37s |
| 公共接口 | PASS | DTO字段顺序、extra=forbid、冻结函数参数与 keyword-only位置核对；既有 GraphBuilder / NodeDeps / RunResult / RunContext / 引擎异常族未扩展；超长consumer索引返回422 |
| 覆盖 | PASS | workflow +新增宿主投影合计 **94.26%**；前端13个新增核心模块 **98.73%行、89.11%分支、90.21%函数**，达到≥80%行覆盖门槛 |
| 既有产品与依赖 | PASS；历史兼容 N/A | 全量回归、精确快照/哈希/pin/审计/聊天历史/SSE保留；变更的纯模块没有新增宿主依赖。既有 security.py 是 HTTP 节点注明的 SSRF 宿主适配器，与基准逐字相同，沿用 Spec02 已记录边界 |
| 性能冒烟 | PASS | 最慢单元 call 3.50s，最慢集成 call 3.30s；隔离 app.main 冷导入4.635s，无外部连接。实际延迟/吞吐未设生产SLA，本项仅报告契约规模与无模块级外部I/O冒烟 |

精确命令、退出码、耗时与日志索引见 [commands.json](commands.json)。[后端最终全量](logs/final-unit-coverage-release.log.gz)、[完整集成](logs/final-workflow-integration-accepted.log.gz)、[前端最终全量](logs/final-frontend-accepted.log.gz)、[前端覆盖](logs/final-web-coverage-fixed.log.gz)、[静态检查](logs/final-check-accepted.log.gz)、[编译](logs/final-compile-accepted.log.gz)、[构建](logs/final-build-fixed.log.gz)、[接口/依赖](logs/final-interface-accepted.log.gz)、[隔离导入](logs/final-cold-import-accepted.log.gz)。未把旧失败或SQLite检查写成真实PG通过。

覆盖详情：[后端逐模块与缺行](backend-coverage.json)、[前端逐模块](frontend-coverage-summary.json)。新增 editor_contracts / workflow_editor 为100%，variable_candidates为86.91%，version_contract为94.44%，registry为99.37%。全局统计内既有 store 为72.13%、sandbox_worker为40%；其缺行逐字列在JSON对应 `missing_lines`（store分散于97–1095、worker170–255）。PG存储分支与沙箱子进程另由集成套件验证，未伪称已计入父进程unit覆盖；若未来要求逐模块80%，应合并PG/子进程覆盖后再补未覆盖分支。当前门槛为workflow整体≥80%。

## F01–F09

| 原条目 | 实现/测试位置 | 证据 | 状态 / 下一步 |
|---|---|---|---|
| F01 | editor_contracts.py、workflow_editor.py；test_editor_contracts / test_spec03_experiments | ../task1、接口检查 | PASS，无未决接口 |
| F02 | fieldDrafts、BoundValueField、StructuredValueEditor；field-drafts / bound-value-field / workflow-field-drafts | ../task3、容器初始化 RED/GREEN | PASS |
| F03 | variable_candidates.py、useVariableCandidates、VariablePickerV2；test_variable_candidates / test_editor_preview_api | ../task2、最终API回归 | PASS |
| F04 | HttpNodeForm / HttpResponseFields / PythonNodeForm / pythonParameterHints；HTTP/Python组件、视图与运行测试 | ../task4、../task5、browser/offline-http-* / offline-python-* | PASS |
| F05 | LlmNodeForm、MessageRowsEditor、generationOutputImpact、OutputNodeForm | ../task6、真实SDK消息测试、offline-llm-messages / offline-structured-child | PASS |
| F06 | version_contract.py、useSubworkflowContract、SubWorkflowNodeForm；API/PG及换版视图测试 | ../task7、test_version_contract、offline-subflow-* | PASS |
| F07 | ReactNodeForm / useWorkflowTools / LoopNodeForm；ReAct真实图假工具与Loop阶段测试 | ../task8、../task9、offline-react-* / offline-loop-scope | PASS |
| F08 | 本机真实Vue/Element Plus/Vue Flow +真实API/PG；八场景见下表 | browser/browser-checks.json、offline-* DOM/JPEG | PASS |
| F09 | 静态/覆盖/完整单元/完整集成/设计token/隔离导入/独立复核 | commands.json、review.md、全部最终日志 | PASS；资源清理由 cleanup.json 记录 |

## S03-01–24 映射

| 原条目 | 要求与实现/测试 | 证据 | 状态 |
|---|---|---|---|
| S03-01 | 业务标题和真实固定/ref/template值；BoundValueField / 各节点表单 | task3、typed controls、offline-http-types | PASS |
| S03-02 | 节点key+字段path草稿；多节点、修复、保留/放弃、保存/复制阻断 | workflow-field-drafts；offline-http-draft-* | PASS |
| S03-03 | 只写拥有字段；高级值、0/false/省略与未知合法业务键保真 | 各表单组件/视图；offline-advanced-saved-reloaded | PASS |
| S03-04 | 输出来源按描述显示，Python/HTTP可声明，其余派生或固定 | node-config-panel、http/python/LLM/subflow测试 | PASS |
| S03-05 | preview不安装正文；成功保存统一安装实际pin/输出 | workflow-subworkflow-pin-race；offline-subflow-pinned-result | PASS |
| S03-06 | role/content增删排序；messages优先且保留SYSTEM/USER | message-rows-editor、实际SDK；offline-caret-messages | PASS |
| S03-07 | memory与消费分开；sys.history仅显式绑定 | SDK三种消息组合；offline-memory-independent、chat-history | PASS |
| S03-08 | provider目录失败可恢复，参数与模式影响只读提示 | provider/LLM组件、generationOutputImpact；task6 | PASS |
| S03-09 | 四种HTTP方法、headers/params/query/body真实类型 | http-node-form、HTTP runtime矩阵；offline-http-types | PASS |
| S03-10 | response json/object、严格额外键与选中子字段、mock建议确认 | HTTP runtime三类回归、HttpResponseFields组件 | PASS |
| S03-11 | 仅SecretRef名称选择，不读/回填环境值；原SSL/私网规则保留 | HTTP secret测试、作用域投影无样本、未改transport策略 | PASS |
| S03-12 | main形参提示只生成未设置行，AST最终校验 | pythonParameterHints27例；offline-python-param-error | PASS |
| S03-13 | 显式FieldDef、三层深度、不执行代码猜返回 | Python AST/runtime34例、FieldDef tests；offline-python-output-failure | PASS |
| S03-14 | 现有规范工具名/服务名到实际resolver | real-graph fake tools、offline-react-selection/execution、browser-resolver | PASS |
| S03-15 | 高级工具值保留，轮数/MCP/采样各自修改 | react-node-form失败/禁用/高级值用例；task8 | PASS |
| S03-16 | 精确快照hash/身份/schema；401/404/422/500/503分类 | API17 +版本既有6、真实只读PG、full integration | PASS |
| S03-17 | 自动先最高列表再精确contract，首次参数独立于完整预检 | use-subworkflow-contract、form tests、offline-subflow-auto | PASS |
| S03-18 | id/version/hash/revision缓存身份、迟到响应丢弃 | reader缓存篡改/竞态测试、offline-subflow-race-settled | PASS |
| S03-19 | 必填/可选/默认与省略、不注null；映射保留、显式升级pin | 子流字段/缺省保真/保存竞态与PG | PASS |
| S03-20 | input/edge/Loop initial/late复用正式作用域证明 | candidate/Loop119专项、workflow-loop-consumers、offline-loop-scope | PASS |
| S03-21 | 结构坏时暂定候选与原因，已有失效ref保留 | picker/candidate tests；offline-invalid-ref-retained | PASS |
| S03-22 | ref类型过滤、template字符串化、int→float、json黑盒 | variable_candidates、BoundValueField及DTO/API | PASS |
| S03-23 | 分组搜索、同名短key、完整path身份、caret/组合/转义 | Prompt/picker组件；offline-caret-messages / same-name / composition-final | PASS |
| S03-24 | 无runtime/样本/外部调用的目录，revision请求身份与稳定issue path | API零写测试、只读PG、reader竞态、超长索引422回归 | PASS |

## §7 八类真实浏览器验收

最终使用全新标签页，真实前端、实际路由、专用PG私有schema，SDK为真实 ChatOpenAI + httpx.MockTransport，HTTP显式mock，MCP目录为本地假资源但使用**原宿主 resolver**；没有替代DSL解释器或业务执行器。[逐项断言](browser/browser-checks.json)、[UI检查](browser/offline-checks.json)、[本机资源CSP](browser/offline-browser-policy.json)、[只读PG回读](browser/browser-pg-observations.json)可复核。

| §7顺序 | 要求 | 结果/证据 | 状态 |
|---|---|---|---|
| 1 | 普通LLM输入到summary无需节点JSON；structured被output/子流消费 | offline-llm-messages、offline-structured-child；结果分别summary与report/count=0 | PASS |
| 2 | HTTP普通控件，字符串引号换行及0/false原类型 | offline-http-types、advanced-saved-reloaded；实际响应order_id保留引号/换行 | PASS |
| 3 | Python代码/参数/输出同面板，参数预检和动态输出运行失败 | offline-python-param-error、output-failure、repaired-success；修复后count=0/flag=false | PASS |
| 4 | 子流v1/v2参数不同，先发A后选B不被覆盖 | offline-subflow-v1、race-settled、auto、pinned-result；保存前null/后pin2，返回summary="0" | PASS |
| 5 | memory不隐式消费，messages提示与实际发送一致 | offline-memory-independent、chat-history；browser-sdk-requests确实仅发送显式两行 | PASS |
| 6 | 禁选未来/Loop body外；失效ref可见可改 | offline-loop-scope、invalid-ref-retained、same-name-candidates；disabled原因及完整path身份 | PASS |
| 7 | 表单/高级JSON/保存/重载保真，草稿保留/放弃和阻断一致 | offline-advanced-saved-reloaded、http-draft-blocked/reopened；unknown业务键在开放params对象内，非法HTTP顶层extra不会被当成合法输入 | PASS |
| 8 | ReAct真实resolver执行 | names=[builtin,alpha__echo]、servers=[beta]，实际解析/假调用为三工具各一次；初轮与CSP轮合计各两次 | PASS |

模型资源实际展开并点击；中文文本在caret=1处插入`${input.query}`后caret=15；消息实际排序；失效ref保留原路径；同名节点显示`返回结果 · http · cc599810`和`返回结果 · output · 73612edf`；Loop body项明确disabled。组合输入使用生产PromptTextarea在真实浏览器显式合成CompositionEvent：during=0、外部补丁不覆盖组合原文、结束后emitted只有一次“中文组合”。**未声称操作系统原生输入法验证。**

chat两轮发送、重载仍可见，原App继续pin v2，修改/保存当前chat不升级App。L2落盘保留；后台`AgentAppRuntime._fire_memory_add`在夹具中显式no-op，启动warmup和真实HTTP/TCP均阻断；不接真实记忆/模型/工具服务。

### 浏览器隔离与夹具失败的边界

初轮发现原产品index声明Google Fonts，未强制浏览器资产断网；因此**初轮不作为“零外网”证据**，是否由浏览器缓存命中或发生字体请求未测量。模型、HTTP节点、工具始终使用离线替身且后端guard持续有效。随后仅修改验收壳：删除外部字体声明，加`default-src 'self'`及本机connect/font限制CSP；核验实际响应头和HTML，并在新标签页重跑以上全部八类场景。未修改产品index或放宽安全策略。

CSP阶段独立组合事件页最初混用了缓存的两份Vue运行时，导致renderSlot异常；夹具改为从实际编译模块取得相同Vue依赖URL后，新标签页通过，最终[组合页控制台](browser/offline-composition-final-console.json)及[应用控制台](browser/offline-console.json)均为空。该失败与初轮Element Plus卸载宽度警告保留在历史记录，不混入最终通过结果。

## 独立复核与修复

一次fresh-context最强可用模型整段只读[复核](review.md)，范围4ce948e7..ed32fe3e：Critical0、Important2、Minor0、Declined0。唯一集中修复：object/list初始化父草稿锁死、超长数字consumer索引异常；作者freshPG另发现审计快照default存在性丢失，一并真实RED→GREEN修复。用户原值保留至显式初始化点击，非法consumer稳定422，审计使用同一声明保真投影。全量回归通过后未再派复核代理。

最终402集成发现并修正旧测试对无条件default:null的预期；普通/Loop/子流开发golden由真实ASGI重新生成，确认变化为当前声明存在性及其摘要。没有改写已存快照/哈希，没有删类型/值/往返断言。所有初次失败、重跑和最终原始输出均在logs保存。

覆盖运行的315条告警为既有SQLite连接回收ResourceWarning与SDK弃用等诊断；独立完整集成为2条SDK弃用。未屏蔽这些输出，也未把它们包装成零告警。

所有工程裁决及代价见[账本Ruling](../progress.md)，无未关闭裁决或本次Minor。批准的state source、必填binding_mode、无历史兼容、本地当前branch均贯彻。Spec04的统一变更、容器画布/history仍未交付。

## 交付与资源

源码/锁文件摘要见 [source-manifest.json](source-manifest.json)；证据字节摘要见 [evidence-manifest.json](evidence-manifest.json)。原始输出/复核/浏览器证据先持久提交，再按精确container ID、进程PID、标签和本任务目录清理；清理结果见 [cleanup.json](cleanup.json)。不push、merge或deploy，不触碰其他任务资源、用户业务数据、历史快照或草稿。
