# Spec09A 运行控制器验证报告

最新状态：2026-10-19与09联合复验后的集成缺口已通过[补修验收](#2026-10-19-联合复验补修)；下方为原09A阶段记录。

2026-10-18，**PASS：范围内必需项通过**。受验源码 `7913c3f8..b7081440`，本地workflow-reimp、无worktree。[原spec](spec-09a-run-controller.md)、[三任务计划](../../superpowers/plans/2026-10-18-web-ui-redesign-spec-09a.md)、共同规则及AGENTS.md为基准。用户确认两份计划，09仅在本门禁闭环后开始。

## 七维结果

| 维度 | 状态 | 证据及边界 |
|---|---|---|
| 编译 | PASS | 修复后type-check exit0/10.86s、build exit0/8.73s。无前端lint脚本；无Python源码变更，compileall/ruff/pyright为N/A。保留既有分包警告。 |
| 单元及组件集成 | PASS | 最终1901项/202文件，零失败，命令72.65s。Node TCP/fetch guard隔离真实网络、LLM与DB；原协调器/Flow回归同时执行。 |
| 功能 | PASS | UI09R-A–D、R09-01–04和验收1–5逐项映射如下。 |
| 接口 | PASS | 原wrapper props/events保持，新增可选controller/blocked；唯一controller导出类型及方法与计划一致。三个GET仅增加可选AbortSignal；wire、request/auth/router及storage tuple不变。 |
| 覆盖率 | PASS | 总行95.14%、函数85.78%、分支89.81%；每个触及生产模块行≥80%，下表为同次V8。Vue行映射不代表全部函数/分支覆盖。 |
| 当前契约回归/依赖 | PASS | 全量包含原输入/恢复、cursor、debug、发布、Chat pin、草稿及history。controller不依赖组件；无后端/依赖/旧DSL解释器改变。产品未上线，历史迁移及旧版兼容N/A。 |
| 性能冒烟 | PASS | 最慢单项1.186s，无>5s；单timer及pollInFlight回归通过。浏览器尺寸/收包冒烟通过，不声明生产SLO。 |

## 原条目验收映射

| 原条目 | 实现和测试/检查位置 | 证据 | 状态与下一步 |
|---|---|---|---|
| UI09R-A/B、R09-01/03、验收1/2/4 | useWorkflowTaskRun、ExecuteDialog、TaskRunView复用原cursor/SSE/授权updates；列表独立拥有，页面外部拥有。 | use-workflow-task-run、v2-task-stream、execute-v2、p6-sse全量；list-owner浏览器 | PASS；sessionStorage仅既有tuple，显式resume优先自己内存任务，冷启动才读shared key。 |
| UI09R-C、R09-02、验收1/2/5 | Designer持有唯一controller，隐藏不停止；stop/离页/换ID使旧请求失效。已有任务dirty时仍可看/停止，新执行继续blocked。 | task-controller-cross-path、Actions；hidden-task/stop-resume/leave-active/repair-dirty浏览器 | PASS；无自动PUT/POST，不宣称服务端取消。 |
| UI09R-C、R09-04、验收3 | 输入来自独立GET快照，task_init/result/root audit给实际版本；显式reload保留原输入与输出。 | controller版本/拒绝/补读测试；gap-incomplete-version、reload-and-failed-final | PASS；不锁版本，缺实际证据显示未知，缓存版本不冒充审计。 |
| UI09R-D、验收1–5 | 全量/类型/构建、一次独立整段review、集中TDD修复、浏览器及文档闭环。 | repair-full/types/build、final-review、final-snapshot、execution-archive | PASS；09可以开始，结果tabs/实例联动仍属09。 |

## 浏览器与证据

自建loopback fake与production preview，仅合成数据。双主题×1440×900、1280×800、1920×1080、768×900共8组，dialog720px、无全页横向溢出；768×550深色Escape隐藏与恢复/失败提示滚动可达。隐藏重开同task/input，stop/resume不重执行，缺口补齐与业务输出到而done失败分别显示。外部v7→v8显示差异，reload保留原文。列表close/reopen从授权updates恢复，active离页与dirty阻断新运行有记录；修复后dirty已有任务可返回，执行按钮仍disabled。14个显式合成任务、0 PUT，两个POST validate仅预检，不是执行。

浏览器console初验及修复后均[]。首轮对role dialog测量拿到全屏overlay，诊断矩阵保留，采纳inner.el-dialog尺寸；一次disabled textarea Escape及change-only字段fill未触发change属工具操作边界，改用Close按钮Escape/原生逐字符后验证。没有把早期incomplete的pending快照冒充failed终态，另有等待终态证据。OS输入法候选窗、辅助阅读器人工验证未执行；组合事件由已有自动回归覆盖，不声称人工PASS。

原主题light和默认视口已恢复，仅关闭自建tab74/75；仅通过自身PTY停止fake/preview（端口63013/5379），保留evidence和用户数据。新克隆无本地evidence，报告保留验收结论和裁决。

## 逐模块覆盖

| 模块 | 行 | 函数 | 分支 |
|---|---|---|---|
| api/workflow.ts | 100% | 100% | 91.66% |
| composables/useWorkflowTaskRun.ts | 98.01% | 100% | 86.19% |
| views/workflow/WorkflowActionsV2.vue | 100% | 73.68% | 92.47% |
| views/workflow/WorkflowDesignerView.vue | 100% | 89.58% | 87.45% |
| views/workflow/WorkflowExecuteDialog.vue | 100% | 80% | 100% |
| views/workflow/panel/TaskRunView.vue | 100% | 60% | 100% |

## 复核与集中修复

独立fresh-context复核7913c3f8..0ba3678c，5 Important、3 Minor、0 Critical。独立66项/6文件及29项/2文件通过，8诊断复现；审计版本、列表生命周期说明、成功重试残留错误按用户实际影响提升为Important，一次集中修复全部8项。新增9项回归先有效RED（9失败/17通过），修复后76项/7文件GREEN，再跑最终全量。依inline规则不重复整段或修复复核；覆盖测试与完整绿套件验证修复，无延期Minor。

修复：resume保留自己任务tuple；dirty允许看已有任务；本地解析先于释放旧资源；终态拒绝迟到poll降级；foreign帧所有副作用经cursor身份/seq检查；audit实际版本取授权root；列表说明符合close行为；重开清旧加载错误。第一次全量1891通过/1失败是旧测试未包含新增可选signal参数，保留原task/cursor/callcount断言并补signal后1892通过；该结果已被修复后的1901替代。

## 裁决及代价（完整）

- 增加内部reset供拥有型列表关闭清理，公开stop保留状态；代价多一个本地生命周期方法。
- 增加显式reloadInputs保留key原文/结果；代价输入声明变化需用户主动校正，无自动猜契约。
- 已有页面任务的入口允许dirty查看，实际execute仍blocked；代价当前草稿和已保存运行可同时显示，必须明确来源。
- 审计版本/生命周期文案/重试错误按真实误导风险提升Important并修复；代价多9项回归，无延期缺陷。
- 09结果tabs/实例映射等待本门禁后实施；代价本阶段不提供这些后续入口。
- 服务端取消/版本锁定/自动重执行不扩范围；代价停止仅本地、读版本不锁执行版本。
- 历史DSL/迁移无需求；代价开发fixture使用当前schema2。
- 全局SSE401策略保留，仅新增GET signal隔离已测；代价原auth边界不在本轮重设计。
- stable外部controller没有动态替换调用；代价未来替换对象需单独生命周期支持。
- 同一不可变业务结果跨seq互相矛盾无现有server路径；代价不新建冲突仲裁协议。
- 真实DB/Redis/模型/授权后端/负载不调用，fake仅证明前端；代价部署集成另验。
- 浏览器由主会话实际操作，reviewer未独立操作；OS IME/辅助阅读器人工未测，代价平台人工验证边界。
- 文档/覆盖率在最终修复后核对，不以中间状态判缺失；代价09等待闭环。
- 后端、依赖及schema迁移未改变，无新增判断对象；未来改变需独立门禁。

所有原始命令/失败/评审/裁决/指纹（406份文件，v25.6.1、npm11.9.0）及scratch归档位于本地ignored evidence/spec-09a。只本地提交，未push/merge/deploy。

## 2026-10-19 联合复验补修

PASS，R09-04在09停靠容器的集成缺口已关闭：恢复updates经授权但没有task_init时，实际版本先保持未知；显式读取授权root审计后，TaskRunPanel核对root run与workflow身份，将实际版本作为TaskRunView只读展示参数。输入来源和原文、交付终态及单一controller所有权不变；child审计或外来身份不提供root版本，列表wrapper未传该参数时沿用controller原值。

正式回归先RED再GREEN，相关57项/5文件通过；同次全量1932项/205文件、type-check/build通过。TaskRunView行100%、函数60%、分支100%；controller源码没有改变，完整原恢复用例仍在全量内。两主题380px浏览器实际操作验证授权空补读→root审计v8的差异提示和输入保留，未自动保存/重执行或补认交付成功。一位fresh-context reviewer仅复核本次修复范围，无遗留问题。完整命令、覆盖率、边界及裁决见[09补修验收](spec-09-verification.md#2026-10-19-联合复验补修)，证据本地ignored，后续10/11未实施。
