# Task 6 — v2 子流、loop、条件边与并行拓扑

实施 base：`a62763d`；当前 checkout / `workflow-reimp`；未创建 worktree，未派子代理，未推送、合并或部署。独立复核由主代理安排；本报告不是整个 P6-01A 的验收结论。

## 交付

- 子流专用表单使用 P4 `workflow_id/version/inputs_mapping/timeout`。目标仅选择已存在的 task，排除当前 ID；版本选项来自 `/workflows/{id}/versions` 不可变摘要，支持分页并过滤 chat 快照，异步迟到结果不覆盖新目标。不可用的已存目标/pin 保留展示，失败不清空配置。
- version=null 明示自动 pin；设计器将预检规范化子节点版本展示为尚未保存的预览，PUT 仍独立校验。所选节点显示精确 issue code/path/message，覆盖 `MAPPING_MISSING_FIELD` / `MAPPING_EXTRA_KEY`。
- LoopNodeForm 提供全部 §4.8 字段：items、while、body、exit_when、check_before_first、max_iterations、parallel、max_concurrency、raise_on_max。body 勾选显式成员；不能添加同图 loop 或其他 loop 已占成员。字段级 JSON 保留 ref/template/字面量类型；while 与 exit_when 使用结构化条件编辑器。
- 文案明确空 items / 首次检查可零轮、collected=[]、默认先执行后检查、首次检查作用域、并行只支持 foreach 与参数冲突、上限告警/raise 行为。冲突显示 `LOOP_CONFIG_INVALID`，不静默清除 DSL。修复清除 items 时的字段删除，支持切换 while 模式。
- 画布展示 loop 成员/入口/末节点边界清单，节点另标 `body · loop_key`，不按位置推断成员。body fan-out 显示 `LOOP_BODY_FANOUT` 与“不支持、不能发布”；嵌套显示 `LOOP_NESTING_FORBIDDEN`；越界边显示 `LOOP_BODY_INVALID`。fan-out 与汇合候选可见，最终合法性由服务端判定。模拟预检两种禁止拓扑 422，断言零 PUT 且保留原 body。
- ConditionEdgeDialog 改为真实 ConditionTree，覆盖全部 13 个 op、一元 right=null、任意 JSON left/right、target 与 label。重复 source/target 边通过独立 v2-edge-index UI ID 单独编辑，保持兄弟边、声明顺序与 label；取消不提交。编辑条件草稿期间禁止保存旧边并在离开前提示。
- 六类 palette（llm/http/python/react/subworkflow/loop）接入当前 v2 designer；使用 Task 5 config/inputs/outputs defaults 的深副本；节点连接写入完整 v2 文档。未知插件的完整 JSON 后备保留。未实施 Task 7 publish、P7/P8 节点或 01B SSE。

## 测试与 TDD

真实组件 DOM/设计器行为测试，仅边界 API/Element Plus/VueFlow 作替身，零真实网络/LLM。

- `red.log`：16 个失败，分别为缺少结构化条件控件、loop 表单、v2 子流选择与第六种 palette。
- `topology-red.log`：新增两项失败，确认原设计器无法添加节点/连接、画布没有显式 loop 边界诊断。
- `issues-red.log`：节点局部 issue 与 loop 驱动冲突诊断失败后实现。
- `loop-mode-red.log`：清除 items 未真正移除 config.items；修复后 while/exit_when/first-check/raise/max_iterations 行为通过。
- `ownership-red.log`：body 所属 loop 投影缺失后实现。
- `edge-draft-red.log`：条件草稿未阻止旧边保存，修复后通过。
- v1 子流 input_map/inherit_input 与 S7 字符串测试改为 v2 断言；保留只读、失败保稿、配置更新、取消等安全回归。原 palette 五类型断言更新为六类型；未知插件后备断言保留。

最终门禁：

| 命令 | 结果 |
|---|---|
| `cd agent-web && npm test -- --coverage --coverage.reporter=json --coverage.reporter=json-summary --coverage.reporter=text` | 80 files / 819 tests passed |
| `cd agent-web && npm run type-check` | exit 0 |
| `cd agent-web && npm run build` | exit 0 |
| `git diff --check` | exit 0 |

新增可执行行与 V8 statementMap 交集：218 / 218 = 100%；`added-line-coverage.json` 保留按文件计数。所有本轮新组件行覆盖 100%，LoopNodeForm 分支 89.36%、ConditionTreeEditor 分支 92.30%；修改 API 文件的整体行覆盖包含既有未覆盖端点，但新增 versions 函数已覆盖。完整数值见 `coverage-summary.json`。V8/Vue SFC 行覆盖采用工具源映射，不以行数代替行为断言。

本任务仅前端，无后端改动，按 Task 6 指定门禁执行前端完整测试/type-check/build。整体项目 Python / DB 与正式验收由 Task 8 执行。构建保留既有 dependency PURE 注释及大 chunk 提示；Vitest 保留本机 Node `--localstorage-file` 环境 warning。覆盖率生成目录在数值归档后删除。

## 边界与后续复核

- 当前版本接口没有历史完整 inputs 契约详情；UI 明示仅摘要，绝不把 GET 当前定义当所选历史版本的契约。mapping/outputs/依赖合法性由服务端按所选快照预检/保存；outputs 的权威同步仍发生在后端。
- 表单局部值仍采用明确标注的 JSON 值编辑，字符串需双引号。前端诊断是提示，不重写后端完整拓扑分析或静态可见性判定；不显示“可发布”结论。
- 本次是组件 DOM 与 mock API 联测，尚未运行真实浏览器/后端联调；Task 8 需实际画布走查。父级独立复核尚待执行。

## Task 6 独立复核修复（base 0110dc0，2026-09-28）

复核结论 CHANGES_REQUIRED，两项 P2 已按实际失败复现后修复；仅 Task 6，不启动 Task 7，不派子代理。

1. **重叠边缺少实际选择入口。** 原条件边即使 ID 独立，VueFlow 同端点路径仍重叠。设计器现在展示始终可见的按声明顺序边列表，每项以独立 UI ID 为 key，显示序号、source→target、op 和 label；点击列表直接打开对应条件弹窗。新增 mounted DOM 测试分别点击第一/第二项（不使用 vm.$emit），修改并经过 validate 保存路径，断言仅指定边变化、兄弟边/条件/顺序完整保留。
2. **完全重复边删除误报 ambiguous_edge_identity。** 原匹配器只按结构匹配，即使当前数组与 baseline 完全相同，也在多个 exact match 时拒绝。现在仅当当前 edges 整体与投影 snapshot 完全相同时启用 originalIndex 定位；校验整数、未占用与原边内容一致。删除项使用 baseline 的索引定位，保留项使用投影 provenance。发生任何并发边变更时仍走原严格匹配，新增重复项的真正歧义继续抛错，不按猜测的索引覆盖。

回归矩阵包括：普通/条件完全重复边分别删第一/第二；同端点不同条件删任一；全部重复边清空；无关 metadata 编辑保留；并发新增重复边冲突；原有并发 reorder/label 合并与歧义测试；非法/复用 provenance 拒绝。当前文档及输入投影不会被失败路径修改。

RED：`review-fix-red.log`，6 failed / 63 passed（4 个重复边删除失败 + 2 个实际 UI 选择入口缺失）。GREEN：`review-fix-green.log`，69 passed；另补 4 项安全回归纳入全量。

最终门禁：

- 全量 `npm test -- --coverage --coverage.reporter=json --coverage.reporter=json-summary --coverage.reporter=text`：80 files / **832 tests passed**。
- `npm run type-check`、`npm run build`、`git diff --check`：exit 0。
- 新增可执行行 27/27 = **100%**（DesignerView 17/17，v2Graph 10/10）；源映射与计算口径同首轮。证据 `review-fix-added-coverage.json`、`review-fix-coverage-summary.json`。
- 原始日志在同目录 `review-fix-*.log`；coverage 生成物归档数值后删除。

风险边界不变：UI 列表解决路径重叠选择，不修改 VueFlow 曲线路由；并发 DSL 边身份不能唯一判定时仍明确报冲突。未更改任何冻结后端契约，零真实网络/LLM。等待主代理再次独立复核。
