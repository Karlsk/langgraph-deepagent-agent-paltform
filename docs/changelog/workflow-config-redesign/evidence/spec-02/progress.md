# SDD ledger — plan: docs/superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md

# Spec 02 实施账本

- 日期：2026-10-14；目标spec-02-output-contract.md；总体设计D01–D04、CONTRACT-v2及AGENTS.md为基准。
- 产品未上线，无历史兼容；当前schema_version="2"，保留快照/pin/审计，task正式output与chat文本Answer按kind区分。
- 工作区：本地workflow-reimp，基准3ccf1f4a，初始干净；用户此前明确不使用worktree。
- 执行：沿用当前会话实施；最终一次独立代码复核；验收由rdp-verification完成，PG/browser必需fresh，证据持久后才清理/交付。
- 计划：docs/superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md；2026-10-14用户明确“确认”，计划与CONTRACT§4.20获批；当前会话实施，Task1–9全部完成，最终验收与文档收口通过。
- 基线：复用刚完成且源码/锁一致的Spec01复验4198unit/1418FE、94.47%及编译/lint/type/build，见preflight/baseline-reference.json；不是Spec02验收。
- 前置：既有G/C/L/X、Loop/Send/Callback/P6门控CLOSED；新SDK/reducer门控CLOSED：真实SDK与StateGraph离线8项通过；Task1全量unit/check及文档提交已完成。

| 原任务 | 实现/测试位置（计划） | 验收 | 状态 | 证据 |
|---|---|---|---|---|
| O01 | CONTRACT§4.20、test_spec02_experiments.py | 单一当前契约/门控 | PASS（Task1及Task9） | preflight/ |
| O02/O03 | output_bindings/node_output_contracts/OutputNode | S02-01..05，ref/原类型/runnable | Task2/3完成 | task-2/、task-3/ |
| O04 | output_bindings/validation/topology | S02-06..10，共同写/required | Task4完成 | task-4/ |
| O05 | checker/context/base/flow | 统一当前规则，无历史mode | Task3/5完成 | task-3/、task-5/ |
| O06 | store/api/registry/debug/snippet | 精确pin/正文/事务/局部范围 | PASS（Task5及Task9 fresh验收） | task-5/ |
| O07 | taskOutputs/OutputNodeForm/canvas | 正式output保存运行 | PASS（Task6及Task9复核） | task-6/ |
| O08/O09/O10 | llm_structured/LLMNode/Provider facade | S02-11..16，格式/能力/usage/retry | PASS（Task7及Task9复核） | task-1/、task-7/ |
| O11 | LlmNodeForm/FieldDefEditor/catalog | LLM→output→子流 | PASS（Task8及Task9复核） | task-8/ |
| O12 | 全门禁/PG/browser/review/报告 | 11场景与七维全部PASS | PASS | final/verification-report.md |

2026-10-14实施准备：已确定实际触点、任务边界与精确接口，写出计划和待审增补；产品源码未变。用户已确认，执行Task1，不重复确认worktree、产品阶段或执行器。

## Approval and pre-flight

用户2026-10-14“确认”：批准0151be36所呈现计划与§4.20；保留当前分支、不使用worktree，按任务执行和本地提交。

| Tasks | Producer / consumer | Finding |
|---|---|---|
| 2→3/4/5/6/7/8 | effective contracts, detached normalization, OutputStaticIssue | 一致；子流pin先准备；pure modules不反向import validation |
| 3→4/7 | validate_field_values, output node contribution | 一致；不补default；task独立冲突reducer，chat保留更新reducer |
| 4→5 | output writer / required proofs | 一致；共用拓扑有效边和guaranteed_completion_groups |
| 5→6/8 | normalized DTO and one current checker | 一致；snapshot/hash不可变，局部debug/snippet范围保留 |
| 6→8 | setOutputBinding/removeOutputBinding | 一致；正式Node，ui_layout只存展示 |
| 2→7 | split LLM/React config and omitted sampling | 一致；共同client helpers接受LLMConfig|ReactConfig |
| 7→8/9 | resource capability, structured result/raw usage | 一致；资源技术元数据不发送给SDK；格式校验在重试之外 |
| 1–8→9 | final evidence / independent review | 一致；先持久证据再清理资源，fresh PG/browser验收 |

Task 1: offline experiments 8/8 PASS；make check 0 errors/0 warnings PASS。首轮lint仅缺4个测试docstring，纠正后通过，原始输出保留。基线production sources/lockfiles再次核对无变；全量unit进行中。

Task 1: pre-commit全量unit 4206 passed / 470 deselected / 5 warnings（164.21s），make check PASS，diff与全部相关文档链接PASS。性能测试产生的三个旧证据已备份到preflight后恢复原字节，未混入本任务提交。
Task 1: complete (commits 0151be3..c95dd76, tests: uv run --no-sync pytest tests/unit/workflow/test_spec02_experiments.py -v → ============================== 8 passed in 0.31s ===============================)

Task 2: Ruling: 提前修复Provider facade的空override分派及宿主LLM/ReAct共享准入的类型判断 — 本阶段省略采样会把workflow override变为{}，原truthiness误走普通SDK重试路径；拆配置后React不再是LLMConfig子类，原isinstance让MCP/provider安全检查提前返回 — 若错误会改变普通调用SDK重试或漏掉资源准入，保留None普通路径并以真实调用/权限专项覆盖。Task5/7不得重复这两处修复。
Task 2: 首轮全量unit 97 FAIL/4158 PASS；失败原始输出保留。原因分类：空workflow overrides误走普通SDK；React宿主类型判断绕过资源准入；过时LLM自定义字段/固定0.7与4096/旧top_p范围夹具；descriptor fixture/schema未同步。逐类纠正，不跳过安全回归。

Task 2: 4256 unit PASS（159.19s），frontend1418/type/build PASS，make check PASS，新核心82%覆盖。三类行为RED→GREEN与全量失败纠正原始结果保存task-2/；本地提交后task-done复跑专项。下一步Task3正式output runnable与统一运行检查。
Task 2: complete (commits c95dd76..325844f, tests: uv run --no-sync pytest tests/unit/workflow/test_output_bindings.py tests/unit/workflow/test_node_output_modes.py -v → ============================== 50 passed in 0.10s ==============================)

Task 3: Ruling: 在正式output编译任务先接入Task2纯正规化，保存/局部入口和当前准入仍由Task5接线 — 编译器需要真实绑定的推导契约，不能沿用旧task终端投影或空契约绕过类型 — 若错误会使未接线开发定义无法编译，按当前契约更新开发夹具；不提供旧运行兼容路径。
Task 3: 保留当前不透明插件的空输出契约（无描述类型信息）；正式output构造器始终要求声明与绑定键完全匹配，不能利用空契约豁免绕过检查。
Task 3: 新runnable/编译/reducer/类型/audit专项28项GREEN，原始RED保存task-3；全量回归与开发夹具同步进行中。

Task 3: Ruling: eager registry编译也先取_execution_view的精确子流契约 — GraphBuilder绑定推导不能先消费过时Node.outputs，批准接口要求pin事实在正规化之前 — 若错误会影响原子注册缓存；复用既有私有隔离视图，不改保存正文/版本/hash，并用eager/cold pin回归覆盖。
Task 3: fullunit初跑282 FAIL/121 ERROR/3871 PASS，原始输出保存；过时运行样例、静态投影和节点数夹具正在直接按正式DSL重建，不加入运行转换器或兼容解释器。

Task 3: Ruling: 提前在宿主debug纯配置表注册OutputConfig — 精确子流闭包在本任务就含正式output，旧白名单会把合法新节点拒绝 — 若错误会扩大局部能力准入；空config不创建客户或副作用，以原权限回归验证。有效fallback边也纳入output后继限制，专项RED→GREEN。

Task 3: 第一次最后全量4261 PASS/14 FAIL（167.84s），遗留failure定位为桥接/SDK探索旧task定义、catalog数量和过时投影断言；已直接补正式绑定。frontend1418/type/build、make check PASS；新增core coverage86.02%。原始失败与成功专项证据保存，不提供兼容转换。最后fresh全量进行中。

Task 3: fresh fullunit4276 PASS（237.18s），frontend1418/type/build、lint/typecheck、核心覆盖86.02%、diff check PASS；正式节点、fallback限制、DSL类型发布与SDK/版本pin/审计回归已验证。性能生成3JSON保存Task3后恢复原字节，未改旧证据。Task3准备本地提交。
Task 3: complete (commits 325844f..cbf1775, tests: uv run --no-sync pytest tests/unit/workflow/nodes/test_output_node.py tests/unit/workflow/test_output_runtime.py tests/unit/workflow/test_outputs_contract.py -v → ============================== 30 passed in 0.14s ==============================)

Task 4: 开始（BASE cbf1775d）；首轮10FAIL/35PASS已复现旧唯一终端证明和缺失writer准入，原始RED保存task-4。Ruling: 此任务在check_contracts接入正式绑定/writer并替换task V-23投影，Task5仍负责统一跨入口准备 — 同名互斥正式出口不能同时受旧唯一终端规则阻断 — 若错误会提前使旧静态夹具失效，直接按当前DSL更新并全量门禁；chat保留其业务投影。

Task 4: 新绑定/writer/publish专项46PASS。首轮workflow scoped261FAIL/2859PASS，原因主要为保存/AST/子流夹具仍无真实output；公共夹具重建后后续514项仅8FAIL，逐个纠正节点/边数断言及正式绑定。工作区gitignored用户YAML不可改写；样例当前合约全绿门禁改为版本库内5例+SDN模板，保留用户草稿文件和独立ref形状只读检查。该取舍作为下一验收裁决确认于最终报告。

Task 4: Ruling: 当前样例合约验收只覆盖仓库内示例与SDN模板，不把gitignored本机用户草稿当单元fixture — 用户草稿须保留且不属历史兼容验收，单测不能依赖本机存量内容 — 若错误会少覆盖某个本机草稿，其编辑/保存受当前统一准入；独立canonical ref只读检查保留，未改用户文件。

Task 4: fresh fullunit4293 PASS（157.12s），lint/typecheck0错误/0警告、核心87.38%、样例71项与diff check PASS；实际拓扑/required证明、快照/局部准入/审计回归通过。准备本地提交，下一步Task5统一当前规则与跨入口正规化。
Task 4: complete (commits cbf1775..f8f18bd, tests: uv run --no-sync pytest tests/unit/workflow/test_output_publish.py tests/unit/workflow/test_publish_gate.py -v → ============================== 46 passed in 0.25s ==============================)

Task 5: BASE f8f18bd8；当前准入/正规化/preview零写/镜像hash/debug/snippet首轮7FAIL，资源参数首轮7FAIL，局部位置与多provider引用时序5FAIL，direct model helper1FAIL，全部已各自GREEN（22项）。本任务独立PG容器pml-spec02-task5-pg-f8f18bd8，id=cde44eed05d0，labels task=workflow-config-redesign-spec02/purpose=task5-verification，127.0.0.1:15449，DB/user=workflow_fix01_test/workflow_test；迁移head w9e5c1a7f3d4完成，未触及deploy15432或其他容器。
Task 5: Ruling: SDN模板保留未实现assign依赖，并按当前准入明确NODE_TYPE_UNKNOWN，不再借snapshot mode宣称完整可运行 — 模板自身原说明已声明P8运行未实现，Spec02不得新增assign或改变巡检业务逻辑 — 若错误会使这份开发模板暂不能保存/执行，需要未来实现其插件；正式output与其余已实现样例照常验收，用户草稿不改写。
Task 5: 当前workflow专项首次20FAIL/3118PASS，主要为旧snapshot参数/未知类型豁免及相应夹具；移除历史兼容验收，改为当前参数拒绝/不可变事实验证，保留真实SDK/资源/权限回归。核心实现与更广回归/PG往返仍进行中，不标Task5完成。

Task 5: raw精确子流正规化、whole-node-output ref推导、snippet UUID导入/手写省略契约、多provider output引用时序及build字段depth/json形状门禁已有RED→GREEN与回归。源码初次JSON字段测试被DSL模型自身拒绝，已修正为programmatic model_construct fault-injection；depth案例是新增compiler gate的有效RED。深copy预检回归发现原正规化过早复制600层child default，现返回原事实让既有选择范围preflight报DEBUG_INPUT_INVALID，source-only不展开其内部。191专项PASS；PG当前正式保存/快照/mirror/task/node-audit与精确父子pin往返2PASS（2.04s）；初次PG断言把execution_id误作列，已按现有meta字典修正，无DB结构修改。

Task 5: 新追加不抹除子流显式binding冲突，conflicting-pin-red→green（74专项PASS）；初轮完整unit4322PASS/472 deselected/5既有warnings（157.86s）在此修复之前，现已按最终源码重新跑全量+workflow coverage。PG当前往返2PASS（2.04s）与节点meta.execution_id核对成功，Body/hash事实保持不变。本地4个gitignored YAML只读hash基线保存task-5，不读其凭据或改写。

Task 5: coverage run4323PASS/94.40%，但启动后曾修改pin-conflict源码；该输出标before-final-freeze作为诊断，不当最终源码证据。所有源码现冻结，再运行最终全量门禁。

Task 5: final冻结源码fullunit4323PASS/472 deselected/330 coverage运行warnings（200.96s），workflow覆盖94.40%；make check0错误/0警告、diffcheck通过；PG2PASS；证据已保存task-5，准备提交。
Task 5: complete (commits f8f18bd..3d3f76a, tests: uv run --no-sync pytest tests/unit/workflow/test_output_admission_paths.py -v → ============================== 30 passed in 1.51s ==============================)

Task 6: BASE3d3f76a4；正式palette/绑定首轮RED2FAIL+缺helper，GREEN7项；保留输入/便签/chat现有测试，删除已退役task伪投影的实现与验收夹具，直接换成正式绑定测试，无格式转换。新增草稿聚合、无边END目标、画布改名、Loop成员禁选依次RED→GREEN；Task6源码门禁进行中。

Task 6: 当前前端首次全量8FAIL/1349PASS，涉及退役伪投影夹具、合法重复条件边、输入位置异常默认和草稿聚合；逐项纠正。冻结helper签名在权威§4.20为(node,field,value)，新断言RED3项后对齐；追加count正规化夹具1FAIL已纠正。全量1362PASS与96.89%UI核心覆盖曾通过，之后增加sys/meta/原类型矩阵14项，sys首轮RED已修复，最终全量重新验收。

Task 6: frozen源码frontend1372PASS（27.02s）/强制类型和构建PASS；后端4323PASS（191.21s）/makecheck0错误0警告/diffcheck PASS；核心4模块V8语句100%/分支91.58%，范围如README。Task5容器经id/label确认已单独清理，其他容器未触及。准备本地提交，继续Task7。
Task 6: complete (commits 3d3f76a..880075e, tests: npm --prefix agent-web run test -- tests/workflow/task-outputs.spec.ts tests/views/workflow-formal-output.spec.ts →    Duration  1.71s (transform 831ms, setup 116ms, collect 938ms, tests 186ms, environment 199ms, prepare 116ms))

Task 7: BASE880075ef；首轮新增module缺失RED2收集错误，测试涵盖严格JSON/native raw+parsed/usage/format不重试/并发及资源声明。Ruling: shared FieldDef深度3计入生成result包装 — 最終输出契约/引用须满足既有MAX_FIELDS_DEPTH=3，否则配置可准入却不能编译；business_schema按最终树检查，不剪枝或转换 — 若判断错误会使业务字段最多两层，需要另行明确扩大字段/引用深度契约。本次不改冻结公共签名。

Task 7: 初步策略/解析28PASS；补充resource override、Anthropic显式/环境自定义endpoint和旧depth基线实际RED4项（9PASS）。旧depth基线测试完后恢复含result的最终限制，保留RED原始证据。Ruling: 环境Anthropic也使用声明的base_url，并按SDK实际endpoint限制继承profile — 旧构造漏传显式endpoint会调用错误服务且不能验证网关能力；遵循既有resolve_base_url优先级，不改公共签名或provider资源统一OpenAI类 — 若错误会改变这类环境节点路由，官方/自定义SDK离线回归验证。

Task 7: native400 payload摘要首轮RED后80专项GREEN，后续追加console断言已PASS（该追加断言不伪称RED）。格式失败的generated business内容通过Rich locals泄露已单节点RED；registry完整failed Task新测试首轮误用了RunResult.logs属性，改execution_logs后取得真实泄露RED。Ruling: 新增私有安全异常日志helper并用于LLM/registry失败，复用既有审计异常的安全做法 — raw/parsed必须保留用于验证/trace，但console只留异常类型/帧位置/身份，不能展示locals中的生成内容或SDK凭据；公开字段/审计/trace不改 — 若错误会减少console现场值诊断，原trace/span和字段错误仍可用。

Task 7: RealSDK OpenAI/Anthropic runtime8项+先前EXP/结构化/能力合计50PASS；实际callbacks/raw usage与格式失败单请求已验证。参数能力2RED后增加当前Anthropic协议temperature≤1与明确False profile拒绝显式覆盖（含0），provider_ref遵循实际资源OpenAI适配，范围事实来自已安装anthropic/types/message_create_params.py的SDK文档。未启用text schema按自身FieldDef三层保留，激活structured才计入result包装；parsed源/不可序列化opaque字段及text草稿3RED后修复，不改变权威深度上限。

Task 7: 初次fullunit8FAIL/4362PASS/94.35%覆盖（196.26s）。3项旧调试断言要求原SDK失败文本，与当前脱敏摘要冲突，改为验证RuntimeError摘要同时保留worker恢复/超时检查。5项审计capture失败根因为新helper提前绑定_audit.logger，structlog缓存阻断后续capture；helper改用调用模块logger，不改变审计日志。原始full failure保存，不宣称最终门禁通过。

Task 7: 修复全量发现后LLM/registry审计/worker隔离/EXP专项77PASS（56.99s）及make check0错误0警告。最终全量+覆盖正在同一冻结源码上运行；所有失败输出已持久保存，暂不标Task7完成。

Task 7: final冻结源码4370PASS/472 deselected/324 coverage运行warnings（195.49s），workflow94.35%；makecheck0错误0警告/diffcheck PASS，SDK/LLM/ReAct/provider与privacy/worker回归完成；三份性能生成证据已保存并恢复原字节。准备本地提交，继续Task8 UI字段表。
Task 7: complete (commits 880075e..3b9db17, tests: uv run --no-sync pytest tests/unit/workflow/test_llm_structured.py tests/unit/llm/test_workflow_model_capabilities.py -v → ============================== 47 passed in 0.48s ==============================)

Task 8: BASE3b9db179，模式/业务字段/采样省略/下游引用新测试首轮8FAIL，记录task-8/red.log；只使用当前DSL DTO，字段模型保留合法optional omission语义，不增加旧格式转换。模式/字段表是用户显式操作；仅此前与生成模式契约一致的Node.outputs（或隐式空声明）同步更新，用户手写冲突保留供服务端定位。

Task8 wrapper首轮复制脚本误改旧performance backup路径，在pytest启动前FileNotFoundError；仅修正wrapper目标路径，不视作产品或测试结果。后端源码仍为Task7冻结提交，按本任务门禁重新执行全量。

Task8: frontend1383PASS/强制类型构建design-tokens PASS，核心范围99.75%语句/92.08%分支/81.81%函数；backend descriptor16项与makecheck0错误0警告 PASS，fixture当前一致无需重写。后端源码未变，完整unit门禁进行中。

Task8: final fullunit4370PASS（155.97s）/5既有warnings；其余前端/构建/类型/描述漂移/check门禁全部PASS；source冻结，准备本地提交后开始唯一独立最终review与fresh验收。
Task 8: complete (commits 3b9db17..d87ebd4, tests: npm --prefix agent-web run test -- tests/components/llm-structured-form.spec.ts tests/views/workflow-structured-output-flow.spec.ts →    Duration  1.89s (transform 723ms, setup 141ms, collect 1.85s, tests 240ms, environment 556ms, prepare 124ms))

Task9: 唯一独立整段审查 With fixes（3 Important/P2，0 Critical）；三项已核对并 RED→GREEN，facade45项、SDK/LLM156项、UI14项专项通过。完整报告及 declined-to-judge 裁决保存 final/review.md。fresh PG为 pml-spec02-final-pg-d87ebd4f，身份/label核验、alembic head w9e5c1a7f3d4 已通过；只使用15449独立测试库。PG fixture直接改为当前任务 owner guard，过时历史准入夹具按单一当前规则更新。Task9验收尚未完成。

Task9: 限定复核#1/#3闭环；#2实际SDK Responses序列化仍丢temperature，集中修复在提交前扩展为属性+本地请求字典验证（3 RED→GREEN；173专项PASS）。浏览器发现正式output字段路径被通用脱敏变为*，按已批准§4.20纠正，仅开放合法正式结果名；116专项含安全回归PASS。PG全量399PASS（145.71s）；实际ASGI snippet golden补完整当前Node DTO，FE1385PASS。最终unit4379PASS/327 cov warnings（229.65s）。FEtype/build发现新增测试description缺失和get().exists类型错误，已修正，重跑门禁。

Task9环境事件：第一次浏览器chat启动后台mem0，旧TCP guard允许loopback代理，发生一次真实api.minimaxi.com请求（仅本任务生成的first offline chat/离线回答，无用户业务内容）。已立即停止该专用后端；此chat轮次不作离线验收证据。mem0 PG配置指向已拥有的15449测试库，不能宣称未尝试外部I/O。新final guard禁止真实HTTP/asyncHTTP及非15449 TCP（含本机代理），harness明确禁用记忆/上下文后台回调；需重跑聊天与相关final门禁并保存失效/纠正边界。未修改部署服务/数据库或删除用户数据。

Task9: 实际浏览器output debug发现前端NodeDebugPanel和宿主准备早返回白名单都遗漏output；此前Task5只测纯runnable并未覆盖完整HTTP准备，原声明范围不完整。两层补output，新增普通来源/精确子流来源真实HTTP RED→GREEN（202专项PASS），FE18专项PASS；首轮错误fixture别名不是行为RED，已保存并恢复实现后重新确认2真实路由FAIL再GREEN。PG新增真实output HTTP debug，DML/DDL尝试零、快照/镜像/registry/audit无写断言。最终全量/PG/FE与浏览器需在此修复后刷新。
Task 9: complete (commits d87ebd4..cf7f0c0, tests: uv run --no-sync pytest tests/unit/llm/test_workflow_current_parameters.py tests/unit/workflow/test_output_admission_paths.py tests/unit/workflow/test_api_node_debug.py -q --strict-markers → 139 passed, 3 warnings in 5.98s)


Task9最终收口：最终unit4381/PG400/FE1386、make check0错误0警告、compileall、type/build、冻结签名、dependency/app import和性能冒烟均PASS；workflow94.37%、合并host LLM94.13%、前端核心5文件99.81%。最终源码cf7f0c05，随后8测试仅格式化AST相同；source-fingerprint/diff记录实际字节。唯一review三Important修复闭环，无deferred Minor；完整O/S/场景映射见final/verification-report.md。

Task9环境事件纠正边界：最终harness仅禁memory_add，真实L2 context_record保持并验证新chat两轮/刷新历史；上面早期“记忆/上下文都禁用”的初步记录不作为最终事实。最终guard为lazy HTTP block和owned15449 TCP-only，真实vendor请求的旧chat证据排除。原始失败与修复输出均保留。

Task9交付：代码修复cf7f0c05、验收证据与状态8e6878dd已提交；doc gzip链接再次全量校验。专用PG容器/8009后端/5179 Vite/自建tab/本计划scratch在证据提交后清理，身份及复制字节核验见final/cleanup.json。finishing-a-development-branch沿用当前分支本地交付，未push/merge/deploy，无未完成Spec02任务。
