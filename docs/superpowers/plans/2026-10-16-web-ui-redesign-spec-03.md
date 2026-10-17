# Web UI Spec03 公共表单与浮层外观 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> 状态：用户于2026-10-17确认实施，四任务已完成并通过范围内验收，见Spec03验证报告。沿用当前会话实施、最后一次整段独立复核，不逐任务派发代理。

**Goal:** 完成 UI03-A–D/T03-01–05，统一共享表单容器，交付 Agent 长表单与权限组短表单样板，保持值、校验、回填及提交契约。

**Architecture:** 在现有 WebAgentFormDialog 中约束 header/body/footer 的 flex 空间，正文独立滚动；表单顶部标签及控件外观只在共享表单或显式 opt-in 的 `.app-form` 内生效。新增纯展示 WebAgentFormSection；Agent/权限组采用该分区，表单模型仍由现有 reactive 对象与业务调用方管理。技能正文的迟到读取仅增加上下文/字段编辑保护，不改生成流程。

**Tech Stack:** 现有 Vue3/TypeScript、Element Plus、Vitest/happy-dom、Vite；不增加依赖或 store。

**Spec:** [Spec03](../../changelog/web-ui-redesign/spec-03-form-surfaces.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[前端规范](../../../agent-web/README.md)。唯一[本地账本](../../changelog/web-ui-redesign/evidence/spec-03/progress.md)及 raw evidence 不随 Git 分发。

## Global Constraints

- 工作区为本地 `workflow-reimp` / `8c8061f2e6c1419d2f5d5e74b85b4b30e33b9da4`，准备前干净；不使用 worktree、不 push/merge/deploy。
- 产品未上线，采用一个当前契约；无历史兼容层。保留版本、pin、审计、会话与用户草稿能力。
- 生产修改仅 agent-web；不改后端/DB/API/DTO/payload、认证、依赖版本、DSL、node patch/validity/ref/template 或运行/发布状态机。
- `open/close/setSubmitting/getForm`、`submit`、v-model 与 default slot `{form,mode}` 不变；保持同一个 reactive form 引用，关闭依旧恢复初始快照，取消/遮罩/Escape沿现有约束。
- 仍由业务调用方管理 HTTP submitting；不把异步校验状态写入该标志，不因容器切换重挂表单或清空隐藏字段。
- 短表单样板固定为 PermissionGroupList；其余资源只自动继承共享外观，分区留后续资源 specs。SkillList 只修 T03-04 的自动正文读取竞态；生成/发现模型/同步等流程不改。
- 正文14px、辅助12–13px；普通控件目标高36px。文字/placeholder/状态≥4.5:1，操作边界与焦点≥3:1；只使用正式语义 token，不重写主题体系。
- 单元测试阻断真实 TCP/fetch/LLM；浏览器仅专属 loopback fake。`**/evidence/`只保留本地，不 force-add、不删除，不复制整个源码或递归产物。

## 前置与最新基线

workflow-config-redesign01–04和 Web Spec01/02均已验收，来源见共享 README 及 Spec02 验收报告。28份Spec02前端指纹匹配；同 HEAD 最近全量1537/168、type-check/build通过，可引用本地 Spec02/reverification-2026-10-16 输出并注明非新跑。本次新跑表单基线108/9文件、type-check exit0，build exit0（Vite实际耗时见本地build.log）；生成技能用例实际在 skill-list.spec 内，没有独立 skill-generate-dialog.spec 文件。

探索确认：共享弹窗当前 `label-width=auto` 且未限制正文高度；Agent连续排列长字段；权限组三字段适合短样板。SkillList异步正文成功/失败均直接写当前 getForm().body，可能覆盖手输或新一轮打开；选项加载仅更新数组，应保持不写 form。

## Review Focus

1. A打开→关闭→B打开、异步校验或技能正文迟到（成功/失败）：不得提交B的错误上下文、覆盖B或用户新正文；同一 form 引用不能作为请求身份。Task1/3锁定。
2. 切 deepagents/workflow 再切回、编辑已发布应用、异步选项成功/失败/无匹配值：隐藏字段保留，payload仍走原分支，0/false/null/数组/长文本不因外观转换。Task2锁定。
3. getForm调用方（技能生成、MCP transport watch、模型/工作流创建）及关闭/重开：引用稳定、既有显式回填与loading保留；不因分区/滚动卸载字段。Task1/3锁定。
4. 长提示词/无空格串/多选长标签/多行错误，390px或矮视口：无横向溢出、正文可滚动、footer始终在视口内，字段及确认按钮可通过键盘到达。Task1/2/4锁定。
5. 真实 Teleport 下拉、表单错误、readonly/禁用、嵌套现有高级弹窗的 Escape：使用正确主题及焦点边界，不跨过已有业务关闭/无效草稿处理。Task1/4锁定。

## 内部接口与样式决定

现有四个公开方法保持：`open(data?: Record<string, unknown>): void`、`close(): void`、`setSubmitting(value: boolean): void`、`getForm(): Record<string, unknown>`；不添加 schema/远程脚本/通用业务校验器。

新增 `components/WebAgentFormSection.vue`，仅 props `{title: string; description?: string}` + default slot；内部 useId 为标题建立 aria-labelledby，h3标题，不持有 form/业务状态，不派发业务事件。公共 `.app-form`、`.app-form-section`、`.app-form-help` 只定义展示，可由原生控件显式 opt-in；不迁移工作流节点表单。

共享弹窗根类 `.web-agent-form-dialog`：保留 width prop，增加 `max-width:calc(100vw - 32px)`、`max-height:calc(100dvh - 32px)`、16px顶部/底部安全边距；纵向 flex，header/footer不收缩，body `min-height:0; overflow:auto`。内边距桌面20px、≤768px为16px；footer flex换行/gap8px。共享 el-form 改为 label-position=top；容器局部 `--el-component-size:36px`，不污染画布紧凑控件。长标签/说明/错误允许换行，select及其tags可收缩。

Task1增加私有打开/关闭 generation 来丢弃旧异步 validate 结果；不让旧校验把新表单提交。不改变外部方法、取消/Escape语义或 HTTP loading；快照仍在原关闭事件恢复。

Task2分区：基础信息（名称、引擎、workflow绑定）；模型与提示词（仅 deepagents，模型/系统提示）；资源（仅 deepagents，工具/MCP/技能/子代理）；权限（仅 deepagents，预设/组/审批工具）。保持原字段 prop、验证规则、条件与 buildPayload；workflow create只发name/engine/workflow_id，patch只改workflow_id；deepagents各null/[]及权限优先级语义不变。权限组分基础信息（名称/描述）与审批规则（工具），不改其payload。

Task3技能读取采用本页私有 request generation + body编辑revision（flush:sync）；在 edit/create/close/unmount失效。只在同一打开上下文、仍可见且正文revision未变时自动回填/清空失败占位；getForm稳定引用不用于区分上下文。原 generateSkill 调用与 generated回调仍按显式现有流程回填，不新增请求。

## Task 1：共享表单容器与展示原语（UI03-A/B；T03-01/02/05）

**Files:** 修改 `agent-web/src/components/WebAgentFormDialog.vue`、`src/styles/index.css`；新 `src/components/WebAgentFormSection.vue`、`tests/components/web-agent-form-section.spec.ts`；扩展 `tests/components/web-agent-form-dialog.spec.ts`、`tests/theme-consumer-contrast.spec.ts`、`tests/design-tokens.spec.ts`。

**Interfaces:** 保持上节四方法/slot；产出上述纯Section与局部样式。标签/滚动不触碰数据转换。私有validate generation无公开接口。

- [x] 写行为回归：`keeps the same getForm and slot form through open/edit/cancel/reopen`、`restores nested snapshots without mutating caller`、`retains zero false null arrays and JSON values on submit`、`ignores validation resolved after close/reopen`，锁定当前create/edit/invalid/loading业务行为；Section语义标题/default slot不重挂。保真用例原本通过不伪造RED。
- [x] 运行 `npm --prefix agent-web run test -- tests/components/web-agent-form-dialog.spec.ts tests/components/web-agent-form-section.spec.ts tests/design-tokens.spec.ts tests/theme-consumer-contrast.spec.ts --maxWorkers=2`；Expected：新增行为缺失产生有效RED，缺模块的collection错误单列，不作为行为RED。
- [x] 实现共享顶部标签、样式原语、受控容器和私有校验上下文失效；编译真实vendor+项目CSS检查文字/placeholder/readonly/禁用/边界/焦点，CSS几何留Task4实测。
- [x] 同专项GREEN，且全量test/type-check/build exit0；提交 `feat(web): unify shared form surfaces and dialog viewport`。

## Task 2：Agent长表单与权限组短样板（UI03-C；T03-03/04）

**Files:** 修改 `src/views/agent/AgentList.vue`、`src/views/settings/PermissionGroupList.vue`、`tests/components/agent-list.spec.ts`、`tests/components/permission-group-list.spec.ts`；新 `tests/views/form-surfaces-cross-path.spec.ts`；更新 `agent-web/README.md`迁移规范。

**Interfaces:** 消费Task1 Section/样式，原getForm/slot模型不变；不改buildPayload/API。Section仅包裹原字段，无表单实例/数据副本，不引入tabs或收起导致状态丢失。

- [x] RED锁定四个Agent语义分区、已发布编辑提示与两段权限组样板；保真覆盖引擎来回切换不清隐藏值、编辑name/engine锁定、workflow/deepagents exact payload/null/[]/审批组数值ID、无额外请求。
- [x] deferred选项回填不改用户提示词/选择，失败及未命中选项保留已有合法引用；保留required错误与禁用/loading的原业务断言，不把EP stub当真实浏览器几何证明。
- [x] 实现四/两分区及相邻说明、可收缩长文/标签；规范登记仅样板迁移，其余资源随各spec迁移，现有独立高级modal保留。普通表单不重复内部inputs/config解释。
- [x] `npm --prefix agent-web run test -- tests/components/agent-list.spec.ts tests/components/permission-group-list.spec.ts tests/views/form-surfaces-cross-path.spec.ts tests/components/workflow-create-dialog.spec.ts --maxWorkers=2` GREEN，全量test/type-check/build exit0；提交 `feat(web): section agent and permission group forms`。

## Task 3：异步正文与既有调用方保真（UI03-A/C；T03-02/04）

**Files:** 修改 `src/views/skill/SkillList.vue`及`tests/components/skill-list.spec.ts`；必要扩展 `tests/components/mcp-list.spec.ts`、`provider-model-dialog.spec.ts`、`workflow-create-dialog.spec.ts`，不修改这些调用方生产逻辑。

**Interfaces:** 继续四个原方法；仅SkillList自动getSkillContent回填新增私有generation/revision保护，不更改生成API、generated事件、提交payload或业务loading。

- [x] RED：正文读取开始后用户手输，迟到success/error都不覆盖；A→关闭→B、edit→create、卸载后的迟到响应不写新表单；连续输入又回到原占位文字仍算已编辑。正常未编辑仍回填，失败仍按旧逻辑清占位。
- [x] 实现上节保护；既有“自动生成→getForm回填→手动修改→创建/patch”、setSubmitting、MCP transport watch及模型/工作流默认值回填全部保真。新控制仅丢弃过期自动读取，不接管生成流程或引入其他资源重排。
- [x] `npm --prefix agent-web run test -- tests/components/skill-list.spec.ts tests/components/mcp-list.spec.ts tests/components/provider-list.spec.ts tests/components/provider-model-dialog.spec.ts tests/components/subagent-list.spec.ts tests/components/workflow-create-dialog.spec.ts tests/components/web-agent-form-dialog.spec.ts --maxWorkers=2` GREEN，全量test/type-check/build exit0；提交 `fix(web): preserve form drafts during late skill content reads`。

## Task 4：整段复核、七维验收与文档（UI03-D；T03-01–05）

**Files:** 原Spec03、共享README、前端README、新 `docs/changelog/web-ui-redesign/spec-03-verification.md`；raw输出/唯一账本只在本地 `evidence/spec-03/`。

**Interfaces:** 无新生产接口；继承inline + 最后一次fresh-context整段review，任务间连续推进，不重复询问执行方式。

- [x] 最终一次全量同时采集受影响覆盖率，核心≥80%；type-check/build exit0。核对生产diff仅前端、接口/依赖/DSL无改动、evidence跟踪数0；所有命令保留真实退出码。
- [x] 新建本轮专属loopback fake与浏览器页；1440×900/1280×800/1920×1080、768×900、390×844双主题，Agent/权限组新建与编辑、长提示词/说明/标签/错误、readonly/禁用/必填、真实Teleport下拉。测量dialog/client/scroll/footer/控件36px、横向边界，Tab到操作区、下拉Escape先关闭自身、表单Escape按原规则恢复快照。
- [x] 另检390×600 footer边界；异步正文用本地deferred且保留用户文字；技能显式生成回填/loading仅模拟API，不调用真实模型。上下文切换、原生数值/布尔/JSON不转换由集成回归证明；未实际验证原生IME时明确限制。其余独立详情/生成/发现弹窗不作为已迁移样板。
- [x] 单次fresh-context整段独立复核，交付本计划、Spec、五类Review Focus、所有裁决与raw证据；按影响重新分级，重要问题集中一次RED→GREEN修复、全量门禁重跑，不另开同范围review。保留未处理minor及所有裁决。
- [x] **先持久保存并核对**日志、基准/最终简短指纹、任务映射、裁决、复核及浏览器证据；临时scratch不能是唯一证据。交回rdp-verification完成七维适用验收、原spec状态/DoD/共享导航/简洁报告一致，不改契约迎合实现；本任务完成记录落盘后才删除本任务scratch。
- [x] 最后进入finishing-a-development-branch，沿用保留本地当前分支；不push/merge。关闭专属页/reset视口/停止专属服务，保留本地evidence。全部必需检查PASS后提交 `docs(web): close shared form surfaces verification`；其余资源与画布spec仍未实施。

## 自检与交接

UI03-A→Task1/3；B→Task1；C→Task2/3；D→Task4。T03-01/02→Task1/2/4，03→Task2/4，04→Task1/2/3/4，05→Task1/2/4。公共四方法与Section接口在各任务一致；五类Review Focus均有测试或真实浏览器归属。用户已确认实施；四任务沿用上述执行方式完成。

## Task 5：复验问题补修（2026-10-17用户“修复”）

**授权与范围：** 用户在七维复验后直接要求修复两项既有Major及一项文档Minor；原先保留提交风险的范围裁决在这三项上已被本次指令取代。沿用本地当前分支、inline执行及一次针对新增补修的独立复核，不重做已完成Task1–4。基线9ae8f5fd，复验1571项/类型/构建通过。公共四方法/slot/稳定form引用和API payload不变，无兼容层或后端改动。

**Files/Interfaces：** 新增局部Vue composable `useFormSubmission`，通过每次open/begin、关闭/卸载及可选宿主上下文建立独立身份；返回open及begin，begin产生isCurrent/finish，仅当前请求可结束loading及执行关闭/成功事件。接入全部九处共享表单异步提交调用方，保留各自业务payload和校验。SkillList自动读正文时model.body为空，独立bodyLoading提示不进入payload；手输实际正文可提交，空正文仍由原required/guard拦截。修正Spec §7历史时态，同步报告/导航的风险状态。

- [x] RED：真实共享表单+现有调用方，A提交→取消→B打开并提交→A完成，不得清掉B loading、关闭B或发出旧created事件；B完成按原流程收口。覆盖九个接入点，另覆盖close/unmount/同一可见上下文重开及宿主provider变化的身份失效。
- [x] RED：技能读取未完成立即保存不发PATCH，真实正文或用户手输后仍按原payload保存；迟到成功/失败不覆盖用户内容。加载状态不作为正文，关闭/重开不保留旧加载态。按最小实现GREEN，原生成流程不改。
- [x] 专项GREEN后全量test+coverage（受影响核心行≥80）、type-check/build；单元阻断真实网络/LLM。一次fresh-context独立复核仅补修范围；重要问题单次集中RED→GREEN修复并重跑必需门禁，不重审原四任务。
- [x] rdp-verification七维适用验收；保存本地ignored证据后清理仅本任务scratch，更新Spec/报告/导航/前端规范和本次修复记录；提交至本地当前分支，不push/merge。

补修完成：`c63488e1`及`58714833`；单次定向复核后执行者将模型列表刷新竞态按影响升为Important，两种响应顺序RED→GREEN，集中一次修复后全量1592/171、type-check/build与11模块行覆盖95.83%通过。九处提交集成回归及Agent提交/Skill正文新浏览器用例通过，原48组合视觉证据明确为引用。七维适用验收与当前状态见Spec03报告；请求层/服务端生命周期保留，一项补测建议暂缓，原生IME未手测。
