# Spec 09：试运行与结果追踪停靠

> 状态：已实施并通过[七维验收](spec-09-verification.md)；预算：3 人天。前置：[共同门槛](README.md#2-强制前置门槛)、[spec 09A](spec-09a-run-controller.md)。

## 1. 交付

Task试运行输入/结果移到右侧，提供结果、详情、追踪三视图；复用SSE/补读、任务恢复和审计，联动画布节点。chat仍经已发布AgentApp pin会话入口，不在设计器创建新的聊天执行路径。

## 2. 执行与数据

T09-01：顶部测试入口守卫与已保存task一致。dirty/无效草稿时提示先手动保存，不自动PUT；输入契约标明读取版本/schema/kind，实际运行版本以09A控制器task_init/result/audit为准，不保证GET与执行间锁定。版本不同显示差异并保留输入供修正。数值0、false、空数组、optional省略按前置输入控件规则；当前草稿单节点debug仍是独立临时模式。

T09-02：直接消费09A已验收的页面级控制器，列表dialog wrapper继续使用；布局组件只消费状态，不复制SSE循环或恢复存储。

T09-03：×、Escape、覆盖层关闭与切到设置均沿09A隐藏规则继续接收；独立“停止接收”操作与离页沿既有清理行为，不宣传服务端取消。展示原任务恢复入口和准确未确认状态，view卸载不代替业务停止。

T09-04：结果展示业务outputs、耗时、所选run/version；详情展示inputs/outputs、时间和可得tokens，追踪展示逐节点实例/子流树。区分业务结果已收到和过程/交付完整性；0 tokens与未记录不同，缺字段显示未记录，不从字符串估算token或货币费用。

T09-05：节点联动按run_id+execution_id/audit_id及iteration/attempt/sub_run选择。点击失败节点展开对应实例，循环多轮有明确实例选择，不能用node_key最后值覆盖前轮。可复用WorkflowRunTracePanel的呈现，异步detail/tree按workflow ID/run ID/generation隔离；不沿用缺少竞态保护的通用useRequest直接安装旧结果。

T09-06：如果run定义版本与当前编辑文档不同，明确提示差异；只有能够核对快照中的同一节点身份时才映射当前画布，没有匹配则仅展示审计，不按名称/位置猜。审核输出只展示已有数据，不解析或回填secret样本，不把审计定义安装到编辑器。

## 3. 触点

`WorkflowActionsV2.vue`、`WorkflowExecuteDialog.vue`、`WorkflowRunOverlay.vue`、`WorkflowRunTracePanel.vue`、设计器选择状态及已有SSE/游标工具。可新增TaskRunPanel和控制composable；复用原api/workflow调用，不改变任务路由或请求body。

## 4. 任务

- [x] UI09-A：RED覆盖控制器接入、输入来源/实际版本显示与结果/详情/追踪切换。
- [x] UI09-B：设计器接右侧输入/结果/详情/追踪，复用09A控制及列表dialog入口。
- [x] UI09-C：接run/instance选择和画布高亮，隔离延迟审计与版本不匹配。
- [x] UI09-D：全门禁和fake任务浏览器断线/失败/多轮/离页验收。

## 5. 验收

1. dirty测试不发PUT或执行请求；无外部保存时输入/结果版本一致，GET后外部保存导致版本变化时准确提示差异，optional缺省不变null。
2. SSE乱序/重复/缺口按原游标处理，收到业务结果但交付失败保持两种状态，不能显示完整成功。
3. 隐藏结果→编辑设置→返回仍是同一任务与输入，监听/轮询数量不增长；显式停止接收/离页清理但不声称任务取消。
4. 选择A再B且A审计迟到仍展示B；连续两轮Loop及子流能分别查看，node_key相同不混值。
5. 当前图编辑到不同版本时显示差异；未核对身份的历史实例不误高亮同名节点。
6. 列表原试运行wrapper仍可运行/恢复，chat会话入口保留App pin语义；双主题380px面板长JSON可读。

## 6. 范围外

临时整图执行、自动保存后运行、服务端停止/恢复、chat调试新端点、运行审计扩字段和费用统计。


## 7. 实施准备（2026-10-18）

以下为实施前记录。与09A一并探索，按09A→独立验收门禁→09顺序推进。[四任务实施计划](../../superpowers/plans/2026-10-18-web-ui-redesign-spec-09.md)已形成，待用户审阅确认；09A尚未实施，09产品编码不得提前开始。当前基线为本地`workflow-reimp/7913c3f8`，09实际实施基线在09A完成后登记。

事实：WorkflowRunTracePanel当前使用无目标/请求generation保护的useRequest，需先建立局部审计读取源；审计definition_snapshot由后端返回YAML。计划不新增YAML解析或把审计装入编辑器，优先采用与实际根运行版本一致的已读输入定义核对节点内容；缺证据或不匹配只展示审计。输入来源、实际运行和当前文档版本分别展示，不承诺锁定GET版本。

用户已通过异步答复确认节点交互：主体点击仍配置，运行状态标记查看实例；多轮/重试明确选择，不能按node_key取最后值。此交互决定已关闭，具体实施计划仍待确认。继续当前会话实施、本地无worktree、证据仅本地忽略；不提前交付10/11。

## 8. 完成记录（2026-10-19）

09A于6567cbf3验收后，09源码`6567cbf3..35b5712a`完成。最终1927项/205文件、type-check/build、13模块行100%、双主题380px及真实fake任务/多轮/子流/列表/pin入口通过；一次独立整段复核6项Important均集中修复，无延期Minor。实现边界、裁决及工具/人工验证限制见[验收报告](spec-09-verification.md)。10/11尚未实施。
