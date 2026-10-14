# Workflow 配置改造 Spec 01 Implementation Plan

> 2026-10-14：本计划Tasks 1–7已完成，现作为执行记录。产品尚未上线，无历史兼容要求；文中当时的兼容任务不约束未来设计。当前状态见正式Spec 01、CONTRACT-v2§4.19及01–04导航；02–04设计已收口、待实施。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans（推荐：当前会话实施，最终独立复核）或用户选择的 superpowers:subagent-driven-development。Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完成 spec 01 的配置一致性、原子删除/草稿保真及六类节点描述共享，保留历史 v2 执行。

**Architecture:** 抽取纯配置/描述和统一注册项，运行节点保留原公开模型导出，validation/catalog 不依赖节点行为。新提交与旧快照明确区分准入；前端从认证描述接口获取默认语义，删除通过纯文档转换一次安装。

**Tech Stack:** Python/Pydantic v2/FastAPI/LangGraph/tenacity/structlog、Vue 3/TypeScript/VueFlow/Element Plus/Vitest。

**Spec:** [spec 01](../../changelog/workflow-config-redesign/spec-01-node-descriptors-consistency.md)、[总设计](../../changelog/workflow-config-redesign/00-overall-design.md)、[已批准契约修订](../../changelog/workflow-config-redesign/spec-01-contract-proposal.md)。现行权威为 [CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md)。

## Global Constraints

- 产品基准 `f0ec797ba273b46a08a74dee81dbecbf29de13ce`；检查期间新增纯文档提交 `3c284448`，原设计文件现已提交，产品源码未变。本地 `workflow-reimp`，用户明确不使用 worktree；保留用户其他修改。2026-10-13 用户确认两份文档并要求开始实施；采用当前会话实施＋独立终审。
- Node.type/config 开放承载、已注册插件、UUID/旧 slug 双合法、显示名编辑与 schema_version="2" 保留；不新增节点，不改 V-23、调度器、数据表或历史正文。
- v2 缺省 temperature=0.7；list/无 fields object 节点输出原宽松行为保留；json 黑盒。
- 引擎不导入宿主 core/store/service（组合根例外按现行契约）；provider 经 NodeDeps 工厂及宿主 service facade，全部值解析复用正式 resolver。
- TDD RED→GREEN→REFACTOR，不删除旧断言制造失败；真实被替代行为的断言须注明获批新契约并补历史模式断言。测试零真实网络/LLM。
- 全量 backend unit、lint/typecheck，workflow 覆盖率 ≥80%，新增模块 ≥80%；前端 type-check/test/build、设计 token 检查、真实浏览器验收；受影响快照/pin PG 集成必须真实运行。
- 不推送、合并、部署；提交按项目要求 conventional commits，只 stage 本任务所有文件，保留用户其他改动。
- 证据先持久落盘并核对可读，再做 rdp-verification 验收及文档收口，最后进入 finishing-a-development-branch；不能先清理证据、合并或推送。

## Review Focus

1. 环境模型名恰等于两个 provider 的 model_id：仍明确显示环境状态；目录晚响应不改变已存 ref（Task 2）。
2. 确认删除时文档已换页或改变：取消旧操作，不覆盖新草稿；键盘焦点在 JSON 输入中不删节点（Task 3）。
3. 父草稿引用旧 published 子流，子流配置不满足新增规则：新根检查不得追溯拒绝子 pin；冷编译仍可执行（Task 4/6）。
4. 描述请求失败或返回未识别 revision/坏形状：已有文档仍能编辑，新增默认不可冒充权威；重试可恢复（Task 5）。
5. 插件重注册、并发请求或调用者修改嵌套 defaults：类/描述同次替换，隔离不串请求，不构造 client（Task 4）。

## 执行/进度账本（唯一进度源）

| 原任务编号 | 实现/测试位置 | 验收项 | 状态 | 证据 |
|---|---|---|---|---|
| N01 | 现有 UUID/slug/删除/空行测试；契约提案 | 基线、冻结条款裁决 | 已完成 | [baseline](../../changelog/workflow-config-redesign/evidence/spec-01/baseline/README.md) |
| N02/N03 | LlmNodeForm、useProviderModels、llm_node、宿主模型工厂 | S01-01..04 | 已完成 | evidence/spec-01/task-2 |
| N04/N05 | 删除纯函数、Designer/Canvas/Panel、草稿所有权 | S01-05..08 | 已完成 | evidence/spec-01/task-3 |
| N06/N07 | 纯描述/配置/注册、validation/catalog/build/API/debug/snippet | S01-09..13 | 已完成 | evidence/spec-01/task-4 |
| N08 | 前端描述 DTO/API/composable/catalog/专用面板 | S01-10、描述消费 | 已完成 | evidence/spec-01/task-5 |
| N09 | 全量门禁、PG、浏览器、独立复核、七维验收与收口 | spec §7 全部 | 已完成 | evidence/spec-01/final |

所有 evidence 路径位于 `docs/changelog/workflow-config-redesign/`。记录每项执行命令、exit code、源码指纹、RED原因、GREEN结果及复核发现，不以临时目录为唯一来源。确认记录需写入本账本，不能假定当前未批准选项有效。

### Task 1: 冻结条款与 N01

**Files:** 契约提案、CONTRACT-v2 §2/3/4.5/4.8/4.16/13、原 spec/README 和本账本。

**Interfaces:** 消费现行冻结签名；批准后产出提案定义的 NodeDescriptor/注册扩展/准入策略；现有公共函数签名不变。

- [x] 读取 spec/总设计/适用 AGENTS/CONTRACT、已有实现与测试；核对历史 EXP-L/G/C/X、Fix-01、P6-02/03 CLOSED，本次不改 native 调度配方。
- [x] 运行无产品修改的基线：backend unit/check、frontend test/type-check/build，命令与真实结果持久记录。
- [x] 用户确认书面契约提案、本计划与执行方式；工作区选择已确认，不能再询问 worktree。
- [x] 定向同步权威契约与已确认决定；N01 关闭。契约冲突暂停依赖任务，非依赖探索可继续。
- [x] `git diff --check`，相对链接、冻结旧接口核对；conventional commit 仅提交获批文档。

### Task 2: N02→N03 配置与模型装配

**Modify:** `agent-web/src/views/workflow/panel/LlmNodeForm.vue`、`agent-web/src/composables/useProviderModels.ts`、`app/workflow/nodes/llm_node.py`、`react_node.py`、`app/services/llm/provider_service.py`、`llm_store.py`。
**Test:** `agent-web/tests/components/llm-node-form.spec.ts`、`workflow-node-forms-v2.spec.ts`、`agent-web/tests/composables/use-provider-models.spec.ts`、`tests/unit/workflow/nodes/test_llm_node.py`、`test_react_node.py`、`tests/unit/llm/test_llm_store.py`、`test_provider_service.py`。

**Interfaces:** 保留 `build_chat_client(cfg, *, key, deps, label="LLMNode")`、ChatModelFactory 两参数和 `useProviderModels().load(force=false)`；各分区 merge 显式消费自身 keys。宿主工厂覆盖字典消费 temperature/max_tokens/top_p/额外生成项和 SDK 重试覆盖，其他宿主调用者默认行为保留。

- [x] RED：`react_sections_preserve_each_other` 双向编辑后 agent/advanced/提示词与未知字段保留，清字段仅清所属键；`environment_model_is_not_provider_binding` 同名 provider 不反查假绑定；`provider_reload_recovers_and_stale_response_is_ignored` 失败后重试/晚响应无覆盖。
- [x] RED：参数化 env OpenAI/Anthropic/provider fake 装配，temperature=0、top_p=0、max_tokens 显式 0 不变为默认；extra_params 完整传递。原0.7/Anthropic4096默认保留；供应商/SDK拒绝项定位、重复参数不吞错。
- [x] RED：LLM retries 是 429/5xx 且至多 max_retries+1 次、SDK=0；React 模型失败仅重试模型调用，工具不重放；两个并发 provider ref 实际 model 输出/审计不串线。
- [x] 分别运行 frontend 指定测试和 backend 指定测试，确认失败由上述行为引起而非环境/import，保存完整 RED。
- [x] GREEN：独立分区合并；provider_ref 直接绑定，环境状态独立展示；目录仅缓存成功、有失败重试和代次守卫；统一参数装配，实际身份经调用局部值投影。React 只在模型调用边界 tenacity 重试，保留 bind_tools/callback/stream 适配，禁止 agent.invoke 整体重试。
- [x] GREEN 后运行上述专项、`uv run pytest -m unit`、`make lint`、`make typecheck` 及 frontend type-check/test，记录逐参数历史行为变化和任务自查；提交 `fix(workflow): preserve node configuration and apply model parameters`。

### Task 3: N04→N05 删除与草稿

**Create:** `agent-web/src/workflow/v2Deletion.ts`、`agent-web/tests/workflow/v2-deletion.spec.ts`。
**Modify:** `WorkflowDesignerView.vue`、`canvas/WorkflowCanvas.vue`、`panel/NodeConfigPanel.vue`、`useWorkflowDesignerV2.ts`、`v2IoNodes.ts`、`labels.ts`；必要的草稿容器保留原文本。
**Test:** 现有 `workflow-designer-v2.spec.ts`、`workflow-designer-real-flow.spec.ts`、`workflow-io-nodes.spec.ts`、`workflow-node-forms-v2.spec.ts`、`use-workflow-designer-v2.spec.ts`。

**Interfaces:** `planNodeDeletion(definition: WorkflowDefinitionV2DTO, keys: readonly string[], loopPolicy: 'keep-members' | 'delete-members'): NodeDeletionPlan`，返回 nextDefinition/deletedKeys/受影响 DSL 或输出草稿路径。只计算，无副作用。页面请求删除后调用已有 useConfirm，最终 `replaceDefinition` 安装一次；提交投影前允许语义不完整/空节点草稿。

- [x] RED：删除入口置空、删除最后节点保留可编辑空草稿、删 body 成员同步声明、删 Loop 两策略及取消不变、边/布局/source 同次变化；ref/模板/output draft/workflow.outputs 保留原字节/值，报告失效路径。
- [x] RED：四入口得到相同 DSL；依赖影响仅一次确认；确认前后改文档/路由使旧操作无效；输入框 Delete 不删图。首次子组件 invalid 不被 mounted false 覆盖，关闭重开不残留销毁锁，真实无效文本可修复或显式放弃。
- [x] 运行新纯函数/相关 view/component 测试保存 RED；不删除既有删除/空行断言。
- [x] GREEN：所有删除请求走同一纯转换与安装；VueFlow 自行 remove 不得先发布节点/边中间态。Loop 策略在最终确认前明确选择；用范围/代次绑定草稿状态，合法 JSON 缺入口只显示语义诊断。
- [x] 运行专项及前端 type-check/test/build、backend unit/lint/typecheck，检查无硬编码颜色；记录任务自查并提交 `fix(workflow): unify atomic deletion and preserve invalid drafts`。

### Task 4: N06→N07 纯描述与准入

**Create:** `app/workflow/node_descriptors.py`、`node_configs.py`、`node_types.py`；`tests/unit/workflow/test_node_descriptors.py`、`test_node_admission.py`。
**Modify:** 六类节点模型/default 导出、factory、validation/catalog/graph_builder/api、`app/services/workflow/node_debug.py`/`snippet.py` 的既有范围接线。LoopConfig/rules 中子流配置保留单点。
**Test:** `test_validation.py` 实际同族、`test_validation_refs.py`、`test_catalog.py`、`nodes/test_factory.py`、`test_outputs_contract.py`、P6 debug/snippet 单测及 API/preview 测试。

**Interfaces:** 提案的 NodeDescriptor、NodeStaticIssue、扩展注册；`check_node_static(node: Node, *, mode: Literal['submission', 'snapshot']) -> list[NodeStaticIssue]`；`ValidationContext.node_admission` 尾部默认值。旧公开 config 类型名/字段/default、factory ctor、validate_definition 等保留。revision 不参与历史快照执行身份。

- [x] RED：六类型描述/构造身份、schema/default/正式输出/input_slots 一致；修改返回嵌套 defaults/output 不污染任何节点或下一请求；注册类型与描述同步替换；旧二参插件、显式插件及错 type 拒绝，注册禁网络/client/工具/DB。
- [x] RED：未注册提交返回 NODE_TYPE_UNKNOWN；原配置模型非法字段准确定位；共享 issue 同步 PUT/preview/相关 debug/snippet；无关错误不扩大局部范围。HTTP/Python 原安全门禁、provider/子流依赖门禁不能绕过。
- [x] RED：历史 v2 root/子 pin、旧插件热/冷编译不套用新增规则；明确断言节点 list/无fields object 原宽松与 workflow 严格差异、json 黑盒。历史 hash 不变。
- [x] RED：描述 API 401/200/限流、动态 ID 不捕获、无凭据/环境值/用户配置、不查询 DB、稳定 revision/深隔离。
- [x] 运行上述专项记录 RED；GREEN 抽取原模型与纯注册项，默认/input 单源，适配共享 checker 及范围/策略边界；不把 validation 导向 runtime factory，不把纯描述当资源解析服务。
- [x] 运行专项、backend unit/lint/typecheck、workflow coverage≥80%，旧冻结签名和依赖红线核对；任务自查后提交 `feat(workflow): share node descriptors and static admission`。

### Task 5: N08 前端描述消费

**Create:** `agent-web/src/workflow/nodeDescriptors.ts`、`agent-web/src/composables/useNodeDescriptors.ts`、相应 Vitest。
**Modify:** `agent-web/src/api/workflow.ts`、`views/workflow/canvas/nodeCatalog.ts`、`workflow/v2Catalog.ts`、`panel/NodeConfigPanel.vue`、`WorkflowDesignerView.vue`、对应新增/输出测试。

**Interfaces:** `listNodeDescriptors(): Promise<NodeDescriptorCollectionDTO>` 经 request.ts；`useNodeDescriptors()` 暴露 descriptors/revision/loading/error/load，成功快照深隔离且失败可重试。`createNodeDefaults(type: string, descriptor: NodeDescriptorDTO)` 返回 config/inputs/outputs；required 字段编辑占位与真正 defaults 区分。前端不保留长期独立默认语义表。

- [x] RED：默认从服务端语义生成，专用六类表单仍映射；固定/声明/依赖/响应来源显示正确，Python 声明/子流 pin 不被默认覆盖；两个新节点的嵌套 config 不共享。
- [x] RED：目录失败/坏响应/晚响应不覆盖已有文档、不冒充最新描述；新节点提示先加载成功并可重试。重开旧文档与同名显示名选项带类型/短 key 消歧，存储仍完整 key。
- [x] 运行描述/catalog/panel 专项保存 RED；GREEN 移除手工维护 backend 默认的前端常量，描述注入纯 frontend catalog；不执行 editor_hints 中脚本，不在正常流程展示内部技术细节。
- [x] frontend type-check/test/build、token 门禁、backend unit/lint/typecheck，任务自查与接口对齐后提交 `feat(workflow-web): consume authoritative node descriptors`。

### Task 6: N09 独立复核、验收与文档交接

**Create:** `tests/integration/workflow/test_node_descriptors_history.py`；持久 `evidence/spec-01/final/`、`verification-report.md`（在该 evidence 目录）。
**Modify:** 原 spec DoD/任务状态、本目录 README、总体设计阶段状态及权威契约状态（只记录事实，不降低要求）。

**Interfaces:** 最终源码指纹、N01–N09映射、S01-01..13证据、逐参数兼容变化、独立复核报告、七维验收报告。

- [x] 用新回归 RED→GREEN 验证一次性 PostgreSQL 的旧 published、父流旧子 pin、冷缓存/重启及事务不产生额外写入；复用受影响 save/preview/debug/snippet 产品链。只连接 fixture 限定的一次性 test DB，无可用 DB 则明确未完成。
- [x] 真 dev server/browser：Agent参数→高级→提示词→保存重载；两个同模型名 provider/环境路径→fake实际调用；右键/键盘/批量/面板删除与 Loop选择/依赖提示；无效JSON关闭/重开/修复；同名显示名消歧。保存截图、console/network、文档前后及fake调用证据，不执行真实工具/LLM。
- [x] 主代理派独立复核者（实施者不再派发）：完整范围契约与质量复核；重要问题修复后限定复核；不能只采纳完成口头结论。若用户选择 SDD，任务复核后仍需最终跨任务复核，已有合格同范围复核不重复。
- [x] 读取 rdp-imp/references/acceptance.md，交同一源码与证据给 rdp-verification：compileall、backend unit/lint/typecheck、frontend type-check/test/build、workflow覆盖率、依赖/公共签名、历史兼容、导入/测试耗时；覆盖核心新分支，记录真实浏览器/PG结论。
- [x] 在最终快照运行要求的门禁并保存 exit code；已有同源有效证据可复用，不为得到更漂亮数字重复全部流程。
- [x] 对照 N01–N09/S01-01..13、原spec §7逐项核对；遗漏强制验收或重要问题不能宣布通过。报告与spec/README状态一致，相对链接可读。其他三份spec继续未实施。
- [x] conventional commit 验收/收口文档；全部证据持久核对后再使用 finishing-a-development-branch，遵循本地分支已有选择，未经授权不push/merge。

### Task 7: S01-11/S01-13 历史 Provider 装配兼容补修

2026-10-14 用户要求“修复后commit”，基准 a72e9699；复用本地当前分支与已批准契约。只修新验收揭示的历史兼容遗漏，公开签名、提交准入与安全边界不变。

**Files:** llm_store.py；新增正式 runnable/Provider facade 回归；扩展 test_node_descriptors_history.py；evidence/spec-01/history-compat-fix；spec/总设计/README 与验收报告状态。

**Interfaces:** 保留 ChatModelFactory/resolve_chat_model 两参数和 build_chat_model 关键字扩展。历史额外保留键不参与装配；模型/端点/凭据仍来自 Provider，SDK重试固定0；新提交保持字段级拒绝。原 max_tokens 映射具有优先权，零值保真，不在历史装配新增参数冲突门禁。

- [x] RED：历史保留键在实际 facade→store→runnable 路径不拒绝/不覆盖；原文/模型行不变；新提交仍拒绝。额外 token 两种表示不会引入新的历史拒绝。
- [x] RED→GREEN：旧 published root/子 pin 的 warm/cold 执行及 SQL零写；一次性 PostgreSQL，覆盖所有本次边界。
- [x] GREEN：最小参数过滤和确定性映射；不改 DSL、准入策略、factory签名或SDK族。
- [x] 相关专项、全量unit+coverage+durations、lint/typecheck/compileall、公共接口复验；未改FE证据明确复用。
- [x] 独立仅补丁复核；持久记录 RED/结果/裁决；七维验收与原状态同步；conventional commit 当前分支。持久证据核对后清理本任务测试资源，不push/merge。

## 待确认与恢复点

2026-10-13 用户明确确认两份文档并要求开始实施。当前会话逐任务实施、最终独立复核。若用户选择逐任务子代理则切换执行器并沿相同任务边界执行；不重新探索或重复基线。

2026-10-14 恢复点：Tasks 1–7 已实现；Task7关闭后续验证揭示的历史装配遗漏，独立限定复核/后端和已跟踪前端门禁通过，当前工作区未跟踪副本的前端检查FAIL仍明确保留。证据已持久记录。spec 02–04 未实施。任务输出先持久交接，再验收，再保留当前本地分支交付。

## 执行记录入口

持久[执行账本](../../changelog/workflow-config-redesign/evidence/spec-01/progress.md)记录 task-start/task-done、源码基准、裁决与复核；本计划任务表用于原编号映射，进度以该账本为准。
