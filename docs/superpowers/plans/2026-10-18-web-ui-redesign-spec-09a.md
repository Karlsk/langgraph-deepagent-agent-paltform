# Web UI Spec09A 运行控制器实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. 继承当前会话实施方式，阶段结束一次独立整段复核；修复后只针对修复复核。

**Goal:** 将已保存Task的控制与展示分开，使设计器隐藏视图继续接收，列表弹窗仍在关闭时清理。

**Architecture:** 提取唯一`useWorkflowTaskRun`，原`createContiguousTaskCursor`、SSE、updates、授权恢复和实例投影不重写。纯TaskRunView消费控制器；列表wrapper拥有自己的控制器，设计器页面持有并传给现有dialog。09A仍使用原输入/结果呈现，不提前新增09结果tabs或实例联动。

**Tech Stack:** 现有Vue3/TypeScript/Element Plus/Vitest，无新增依赖。

**Spec:** [09A](../../changelog/web-ui-redesign/spec-09a-run-controller.md)、[共享规则](../../changelog/web-ui-redesign/README.md)、[08](../../changelog/web-ui-redesign/spec-08-inspector-dock.md)；后续[09计划](2026-10-18-web-ui-redesign-spec-09.md)。

## 全局约束与基线

- 本地`workflow-reimp/7913c3f8`，初始工作区干净，不用worktree。只本地commit，不push/merge/deploy；evidence本地保留并Git忽略。
- 前置workflow-config01–04、Web03/07/08已验收；402份源码/测试/配置/依赖指纹一致。刚完成Spec08复验1875/200、type/build PASS；本阶段新跑运行相关79项/8文件PASS（命令4.80s），无产品代码变更。
- 当前schema_version="2"，DSL继续由设计器协调器唯一持有；UI输入、开关、运行选择不写DSL/dirty/history，不自动PUT，不执行未保存整图。
- backend、HTTP路径/body、认证与路由不变。允许在实际调用的workflow GET包装上增加可选AbortSignal并透传现有request层，用于清理及旧错误隔离；不改变全局request/SSE认证策略。
- 保留Task输入既有解析：str原文，其余JSON；optional空白省略，0/false/[]不丢。读取已保存定义作为输入来源，实际版本来自task_init/result/授权audit；无expected_version/hash，不保证锁定读取版本。
- sessionStorage键`workflow-task:${workflowId}`及字段`taskId/workflowId/runId/workflowVersion/ownerId`不扩大；不持久化输入、样例、DSL、审计或cursor。恢复经授权updates从0重建连续游标，不重执行任务。
- 接收中隐藏不stop、不reset。明确停止接收保留输入/已有结果及准确未确认状态；不称服务端取消。离页/换workflow/销毁使旧请求及timer失效；列表dialog关闭沿原结束接收行为。
- 所有单测使用Node TCP/fetch guard，零真实网络/LLM/DB；浏览器只用自建loopback fake。两个阶段顺序：09A独立复核、七维验收及文档闭环后才允许09产品编码。

## Review Focus

1. A→B→A、关闭再开、卸载期间旧GET/stream/poll/audit的success/error/finally不可写入新上下文，旧401不重放已abort请求（Task1/2）。
2. seq10→12缺11、重复done/task_result、不同task_id插入：连续cursor不跳号，实例和业务结果只安装一次，只有一个补读timer（Task1）。
3. stopped/recovery与业务结果已收到但done失败同时存在：隐藏不能抹结果，显式停止不伪造success，不自动执行/重试（Task1/2）。
4. 已读vN后服务器变vN+1，或恢复旧任务而当前输入契约已变：输入来源不被实际版本覆盖，保留原文，差异/校验拒绝准确（Task2）。
5. 列表和设计器同时存在不同所有者；恢复跨用户/过期buffer/授权拒绝不得显示本地缓存身份，组件隐藏不触发重复恢复（Task1/3）。

## Task 1：控制器、纯视图与列表wrapper（UI09R-A/B；R09-01/03）

**Files:** 新`agent-web/src/composables/useWorkflowTaskRun.ts`、`agent-web/src/views/workflow/panel/TaskRunView.vue`及`agent-web/tests/composables/use-workflow-task-run.spec.ts`；改`WorkflowExecuteDialog.vue`、`agent-web/src/api/workflow.ts`；补`workflow-execute-v2.spec.ts`、`workflow/v2-task-stream.spec.ts`、`views/workflow-p6-sse-cross-path.spec.ts`、API测试。以下省略目录的组件均在`agent-web/src/views/workflow/`，测试在`agent-web/tests/`。

**Interfaces:** `useWorkflowTaskRun(options: { workflowId: () => string; blocked?: () => boolean; onExecuted?: (result: WorkflowTaskResult) => void; onLive?: (state: LiveTaskState) => void })`；导出`LiveTaskState`沿现有`instances/runId/workflowVersion/active`形状，`WorkflowTaskRunController = ReturnType<typeof useWorkflowTaskRun>`。返回响应式`definition/values/result/issues/error/definitionLoading/loading/tree/treeLoading/deliveryStatus/recovery/instances/rootRunId/workflowVersion`和`open():Promise<void>`、`execute():Promise<void>`、`resume():Promise<void>`、`openTree():Promise<void>`、`stopDelivery():void`。definition是独立只读输入来源快照，不安装到编辑器。scope dispose及workflowId变化清理当前generation。

`open()`同workflow已初始化时复用，正在初始化时复用同一pending promise，不重复GET或恢复；首次GET后按原授权恢复。`execute()`再次检查blocked/loading，只启动显式一次执行。内部资源清理与公开stop分开：stop使generation失效/abort/timer清理但保留已显示业务状态；resume只调用updates/审计能力，保留输入并重新建立投影，不调用POST。`TaskRunView`仅接`controller`和可选`blocked`，原生输入更新values，按钮调用控制器；不持有SSE、storage或自己的任务副本。

`WorkflowExecuteDialog`原`modelValue/workflowId`和`executed/live/closed`接口保留，增加可选`controller?: WorkflowTaskRunController`。未提供时wrapper创建并拥有控制器，关闭/换ID/销毁清理；提供时仅控制展示，不清外部控制器。只有控制器创建者注册onExecuted/onLive回调，外部wrapper不重复转发同一结果。GET包装只给本任务实际使用的getWorkflow/updates/runTree添加可选signal，wire不变。

- [x] RED：新controller无组件挂载也可运行；open两次只GET/restore一次；隐藏/纯视图卸载保留请求；stop与scope dispose拒绝迟到success/error/finally。列表关闭仍abort，原props/events及恢复测试保留。
- [x] RED：Review Focus1/2/3/5，fake timers验证连续缺口/重复/非法task身份、单timer/pollInFlight、交付失败但结果保留、其他owner拒绝、buffer过期授权audit恢复；真正停止后旧timer不可重启。
- [x] 提取原控制逻辑，不新写SSE状态机；导出纯视图并精简wrapper。保留错误、input解析、运行树、父子实例和既有审计日志；API可选signal仅本地上下文。
- [x] GREEN：运行controller、execute-v2、v2-task-stream、p6-sse-cross-path、API相关测试及`npm --prefix agent-web run type-check`；记录有效RED与退出码。本地commit `refactor(web): extract task run controller from execute dialog`。

## Task 2：设计器所有权与版本差异（UI09R-C；R09-02/04）

**Files:** 改`WorkflowDesignerView.vue`、`WorkflowActionsV2.vue`、`WorkflowExecuteDialog.vue`、`panel/TaskRunView.vue`及controller；新`tests/views/workflow-task-controller-cross-path.spec.ts`，补workspace-actions/publish/execute/inspector回归。

**Interfaces:** Actions增加可选`taskController?: WorkflowTaskRunController`，默认仍拥有原弹窗入口；`openExecute():void`与Task按钮统一调用同一blocked/publishing/kind守卫。设计器页面创建控制器，onExecuted/onLive沿现有文档run展示入口，传给Actions/dialog；关闭外部dialog只隐藏，不emit停止清空运行，页面销毁/换ID才清理。独立停止接收按钮准确命名，重新显示不重请求。controller源版本是`definition.version`，实际`workflowVersion`由同一根run的task_init/run_started/result及有权audit更新，其他run响应不能冒充根版本，差异为只读computed，不覆盖原values。

- [x] RED：执行→隐藏dialog→编辑设置→重开仍同task、原输入/结果，监听/补读timer数量不增；stop/离页/换ID清理且标签不称取消；Actions两种入口都检查dirty/invalid，不PUT/POST。
- [x] RED：Review Focus1/3/4：GETv7后外部保存v8，实际task_init/result/auditv8显示差异且输入仍源v7；422保留原文；晚到旧版本/错误/加载不可覆盖新ID；恢复旧v7而GETv8不伪造一致。业务结果与done交付终态分别显示。
- [x] 页面接外部controller并保持原普通dialog展示，无结果tabs/实例画布选择。有效输入/隐藏不改DSL、history、存储字段或现有Chat App pin语义；审计读取不自动成为重执行。
- [x] GREEN：task-controller-cross-path、workspace-actions、publish、execute、inspector、原Task输入/恢复回归及type-check；本地commit `feat(web): own task delivery at the designer page`。

## Task 3：09A独立验收与前置门禁（UI09R-D；验收1–5）

**Files:** 更新09A spec、导航、agent-web README及本计划；新`docs/changelog/web-ui-redesign/spec-09a-verification.md`。原始证据/唯一账本`docs/changelog/web-ui-redesign/evidence/spec-09a/`，09阶段引用同一账本，不另建矛盾进度源。

- [x] 新fake仅合成任务：双主题×1440/1280/1920/768输入可读，主动断流/乱序缺口/结果后交付失败、隐藏接收/明确停止/离页、恢复授权与外部保存版本差异、列表关闭恢复、dirty不POST/PUT；console/network及timer/请求次数有证据，停服务仅清拥有的PID/端口/标签页。
- [x] 最终一次全量`npm --prefix agent-web run test -- --coverage --coverage.provider=v8 --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json --reporter=default --reporter=json --maxWorkers=2`，reportsDirectory/outputFile写本地evidence；顺序type-check/build。每个触及生产模块行≥80%，记录函数/分支及>5s慢项；无Python改动/历史兼容/真实DB为有依据N/A。
- [x] 一次fresh-context独立复核本阶段完整范围与五项Review Focus，集中TDD修复重要问题并重跑受影响检查，后续只修复范围复核。保存所有裁决/Declined原因与代价，阻断未清不能开09。
- [x] 删除自己的临时记录前先归档命令、映射、评审与指纹；按rdp-imp验收交接规则执行rdp-verification，逐项R09-01..04、UI09R-A..D及验收1..5全部PASS或有依据N/A，更新spec/报告/导航/计划并本地commit。
- [x] 仅门禁关闭后启动[09计划](2026-10-18-web-ui-redesign-spec-09.md)，继续同分支；不push/merge/deploy，不删除evidence或用户数据。

## 自检与审阅状态

UI09R-A→1/2，B→1，C→2，D→3；R09-01/03→1，02/04→2；验收1→1/2/3，2→1/3，3→2/3，4→1/2/3，5→2/3。五项Review Focus均有所属任务测试，返回字段/方法与下游09消费一致。本计划已获用户确认，实施及验收均已完成。

用户已确认实施两份具体计划；按09A验收门禁后进入09，不再请求重复批准。

最终09A验收通过：源码b7081440，1901/202、type/build及双主题fake浏览器PASS，8项复核发现集中修复，无延期Minor；详见Spec09A验证报告。后续09按已确认计划继续。
