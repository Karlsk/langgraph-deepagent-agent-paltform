# Spec 04A：公共分页与表格兼容

> 状态：已实施并验收（2026-10-17）；预算：2–3 人天。前置：[共同门槛](README.md#2-强制前置门槛)、[spec 03](spec-03-form-surfaces.md)。交付后才能实施应用卡片04。

## 1. 交付

从WebAgentTable中提取小型分页数据逻辑，供表格与卡片使用；保持现有表格props、具名slot及refresh入口。单独验收公共消费者，避免分页状态修改隐藏在卡片视觉改造中。

## 2. 契约

P04-01：保留PageResult、api(query)、query、pageSize、immediate、pagination=false规则。初始page=1，query实际变更及pageSize变化重置到1；refresh保持当前页，仅成功响应证明页码超过最后有效页时归一。请求参数仍按各API既有投影，不能追加后台未支持字段。

P04-02：generation同时覆盖页码、pageSize、query及refresh，每次请求捕获参数；迟到成功/失败不覆盖新结果、loading或error。卸载后不安装结果。保留最近成功数据但清楚标识正在加载/错误，不能把旧筛选结果当新结果；无数据、无匹配和请求失败由调用方准确表达。

P04-03：成功返回total且当前page超界时，归一到max(1,ceil(total/pageSize))并只补一次该页请求。若补读仍超界则保留错误/刷新提示，不无限重试；total=0归一page1为空。列表删除后显式refresh触发相同规则，不造额外删除API。

P04-04：refresh()仍可由现有调用方不await使用，可返回Promise<void>供新调用方等待；完成指原请求及最多一次归一请求结束，API错误由既有request层提示且不重复弹消息。它不自动重置筛选或返回假成功。已有WebAgentTable rows/slot/columns/pagination布局接口保持，卡片只消费共享状态。

## 3. 触点与任务

`components/WebAgentTable.vue`、轻量分页composable及组件测试；核对Agent/MCP等服务端分页、ProviderTrash等本地分页、AgentApp pagination=false、Chat及权限页面消费者。不建设通用列表配置引擎。

- [x] UI04P-A：RED冻结props/slot/immediate/refresh和三类消费者契约。
- [x] UI04P-B：提取分页，覆盖竞态、失败状态和一次末页归一。
- [x] UI04P-C：适配WebAgentTable并验证旧调用方无需payload变化。
- [x] UI04P-D：全门禁和真实分页/快速筛选/错误重试浏览器验收。

## 4. 验收

1. A query慢响应不覆盖B，快速page/pageSize切换不回退结果或提前清loading。
2. 删除末页最后一项归一一次，连续数据变化不无限补读；空total正确。
3. 服务端与本地分页正确，pagination=false保留调用方全量/单页语义，immediate=false不自动请求。
4. 原具名slot/列/expose可用，Chat/权限/回收站列表不退化，refresh返回与错误提示不重复。
5. 请求失败与空数据区分，不发新后端参数；双主题分页和键盘可用。

## 5. 范围外

业务筛选扩展、后端分页、排序、无限加载、列表实体缓存和卡片渲染。

## 6. 实施准备（2026-10-17）

当前本地`workflow-reimp`/`96b7c22f`，干净基线；前置workflow-config01–04和Web01–03已验收，Spec03补修结论见[报告](spec-03-verification.md)。359份源/测试/配置/依赖指纹匹配已验收快照；同代码最近全量1592/171为引用证据。本次新跑消费者172项/13文件、type-check/build通过，原始输出仅本地`evidence/spec-04a/`。

[三任务实施计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-04a.md)包含共享分页、现有表格/三类消费者及单独验收；拟提取usePagination并保留原props/slot/API投影，增加请求身份和最多一次末页补读。失败保留最近成功数据并明确错误，不另弹toast；refresh可不await，完成表示处理结束，业务成功由error/结果状态判断。产品未上线，不添加历史兼容层；现有调用方行为保真仍要验证。

沿用当前会话实施及阶段末尾一次独立整段复核、本地当前分支、不使用worktree。该段为确认前准备记录；用户随后确认并已实施，当前状态见§7。04A必须先完整验收，再启动[Spec04](spec-04-application-cards.md)卡片产品编码。

## 7. 实施与验收（2026-10-17）

用户已确认计划，UI04P-A–D完成。实现快照`3bc769d9`；最终1626项/173文件、type-check/build通过，三个受影响模块行覆盖100%。一次独立复核发现的总览统计旁路竞态已两项RED→GREEN集中修复；双主题五视口分页与真实删除末页/延迟筛选/错误重试/键盘/全量消费者验证通过。详见[验收报告](spec-04a-verification.md)的逐项证据、六项范围裁决与未测边界。证据继续本地保留、Git忽略。04A编码门禁关闭，可继续已批准的Spec04。
