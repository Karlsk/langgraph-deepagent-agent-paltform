# Web UI Spec02 平台导航与工作流应用壳 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> 状态：四任务已实施并验收，2026-10-16完成，结论见[验收报告](../../changelog/web-ui-redesign/spec-02-verification.md)。继承上一阶段的当前会话实施、最后一次fresh-context整段独立复核安排；不逐任务派发实施者。

**Goal:** 完成UI02-A–D/T02-01–06：平台共用顶部导航，工作流四页及新建共用一份应用侧栏，保留认证、草稿、运行与路由身份。

**Architecture:** 保留平铺路由与原守卫。App持有公共PlatformHeader及工作流布局分支，WorkflowAppShell在该分支统一承载一个未加key的RouterView；侧栏开闭只改导航展示。App作用域的轻量只读identity上下文接收设计器/API已有数据，日志/监测缺少身份时共享现有summary读取；不持有或回写可编辑DSL。

**Tech Stack:** 现有Vue3、TypeScript、Vue Router、Element Plus、Vue Flow、Vitest；不新增依赖或store。

**Spec:** [Spec02](../../changelog/web-ui-redesign/spec-02-navigation-shell.md)、[共享设计](../../changelog/web-ui-redesign/README.md)、[前端规范](../../../agent-web/README.md)。唯一进度：[本地账本](../../changelog/web-ui-redesign/evidence/spec-02/progress.md)；该链接是本地产物，不随Git分发。

## Global Constraints

- 本地`workflow-reimp`，基准`14b4e255308dafa1cee9b3a03f364d0f10e27525`，准备前工作区干净；不使用worktree、不push/merge/deploy。
- 产品未上线，仅当前契约；无旧版本兼容层。保留快照、pin、审计、补读、草稿、unknown字段与权限边界。
- 生产改动仅agent-web；不改后端/DB/API路径与payload、依赖、认证行为、DSL或运行/发布状态机。不提前做Spec03表单、07内部工具栏/画布、08面板停靠或09运行控制器。
- 路由name/path/query/redirect不变；hideShell仍仅login/register，布局meta不参与授权。主题/全屏/用户/注销仅一份，主题行为沿用Spec01。
- 新建即使填写workflow_id，也不能进入API/日志/监测；只在原有成功创建后router.replace进入已有设计路由时开放。不得为导航额外保存。
- 设计器身份来自当前definition及canonical保存结果；只读信息不写回definition/history/dirty。失效响应须按ID和generation丢弃，同ID旧summary不能覆盖较新的文档/保存身份。
- 双主题消费Spec01 token；文字≥4.5、功能边界/焦点≥3。所有导航收起/响应式状态仅在内存，不增加localStorage键。
- 行为变化先RED→GREEN；既有正确行为保留回归，不伪造RED。单元阻断真实网络/LLM，浏览器仅本任务拥有的loopback fake。
- `**/evidence/`全部Git忽略，不能force-add。仅保留命令输出、简短环境/结果元信息、必要截图与复核记录；不递归收集evidence/、复制全源码快照或把每条命令绑定巨型文件清单。可共享结论另写已跟踪的spec-02-verification.md。

## Review Focus

1. 新建填写ID/创建失败/保存中仍不能生成可用辅助链接；成功canonical版本与当前名称立即显示，不能被旧summary恢复。Task2真实App集成覆盖。
2. A→B→A、旧请求成功或失败、同ID summary晚于detail/保存、卸载/注销后的延迟结果：身份和API正文只能接受当前generation；旧source清理不得清掉新source。Task2覆盖。
3. 经顶部、侧栏、浏览器后退或切ID离开dirty/无效草稿，取消保留route/fullPath/原文/节点；导航开闭不增加设计器/运行控制mount。Task2/3覆盖。
4. 1279↔1280及768覆盖导航的Tab/Escape、遮罩关闭与焦点恢复；隐藏内容不可Tab进入，恢复时不聚焦已经隐藏的触发器。Task3覆盖。
5. 元信息失败/缺失/无name不虚构task/draft/v1、不阻断正文、不缓存失败；11个旧入口与认证redirect完整，切子页不重复整图取标题。Task1/2覆盖。

## 最新探索与前置

- workflow-config-redesign01–04已验收；入口与契约仍为schema_version="2"、WorkflowDefinitionV2DTO、NodeDescriptorCollectionDTO，consumer保留state及binding_mode。前置来源见[四阶段导航](../../changelog/workflow-config-redesign/README.md)及本地各最终报告，不重开后端实现。
- Spec01已验收：三次实现331fd07c/e12a8457/8be2540c，消费者补修48afa9d9，文档7bca4e13；最新32份前端验收指纹匹配。14b4e255只取消evidence跟踪并记入项目规则。
- 本次新跑基线：1492 tests/164文件，45.29s；type-check exit0；build exit0、7.15s。已有chunk>500KB及Node localStorage提示保留，原始输出只在本地evidence/spec-02/baseline/。
- 现状：App有232px全局侧栏；WorkflowAppShell在API/日志/监测内各挂载并各调listWorkflows；设计器另有身份/三链接；旧Shell无请求generation。API的useRequest只首次挂载读取，ID复用会残留旧定义，须在本spec身份接入时局部修正。
- 编辑真源仍为useWorkflowDesignerV2/editorDocument/editorHistory；字段草稿useWorkflowFieldDrafts；离页/切ID由Designer现有confirmDiscard守卫；Task交付仍为WorkflowExecuteDialog，debug仍useNodeDebug。

## 导航与内部接口决定

公共顶部56px：品牌、对话、应用与工作流、资源、系统设置；右侧独立保留全屏/主题/用户菜单。宽度≥1024显示分组入口，<1024收进一个“平台导航”菜单，保留所有目的地且不挤掉用户操作。

| 分组 | 必须保留的目的地（名称与地址） |
|---|---|
| 对话 | 对话 /chat；会话详情/chat/:sessionId保持直接URL与回退 |
| 应用与工作流 | AgentApp总览 /agentapp；工作流管理 /workflow；Agent管理 /agent |
| 资源 | 子代理管理 /subagent；技能管理 /skill；MCP管理 /mcp；活跃提供商 /llm；提供商回收站 /llm/trash |
| 系统设置 | 权限组管理 /settings/permission-groups；配置迁移 /bundle |

19个named routes和根redirect全部保持；工作流5条设计/辅助记录加`meta.layout='workflow'`与`meta.workflowSection='design'|'api'|'logs'|'monitoring'`，已有designer元信息保留。/workflow列表继续平台布局。

新增`src/components/layout/PlatformHeader.vue`（公共导航与现有用户操作）、`src/components/layout/platformNavigation.ts`（上述纯导航配置及类型）。Header提供`navigation-toggle`插槽，供Task3放置工作流窄屏触发器；不重复主题状态或认证单例。

新增`src/composables/useWorkflowAppIdentity.ts`，内部类型/函数固定为：

```ts
export type WorkflowAppSection = 'design' | 'api' | 'logs' | 'monitoring'
export interface WorkflowAppIdentity {
  workflowId: string | null
  name: string | null
  kind: 'task' | 'chat' | null
  status: 'draft' | 'published' | null
  version: number | null
}
export function provideWorkflowAppIdentity(route: RouteLocationNormalizedLoaded): {
  identity: Readonly<Ref<WorkflowAppIdentity>>
}
export function useWorkflowIdentitySource(source: Readonly<Ref<WorkflowAppIdentity | null>>): void
```

上下文只在App实例中provide，不建模块级业务缓存或store。设计器/API注册只读投影，hook在独立视图测试未提供上下文时允许无操作；旧注册清理只清理自身。scope包含route身份及generation，进入新scope先清旧字段；发布文档身份使待决summary失效。日志/监测仅在本ID尚无有效身份时共享一次listWorkflows；跨同ID子页复用成功信息，换ID/离开/注销失效，失败不缓存。只有API自己的curl/输入契约需要getWorkflow，设计器仍走原load/save；不为侧栏获取新整图。未知字段用“状态未知/版本未知”，新建显示“尚未创建”。

WorkflowAppShell改为纯布局，props为`identity: WorkflowAppIdentity`、`active: WorkflowAppSection`、`isNew: boolean`；Task3增加`navigationOpen?: boolean`及`update:navigationOpen`、`restore-navigation-focus`事件。App拥有开闭ref与触发器DOM ref；Shell拥有匹配媒体与焦点管理，不访问编辑器状态。设计器保留工具栏中的`designer-save-state`单一保存提示，移除旧name/kind/version/返回及导航容器，身份统一到侧栏。

## Task 1：公共顶部导航与路由布局标记（UI02-A/B；T02-01/03）

**Files:** 新components/layout/PlatformHeader.vue、platformNavigation.ts、tests/components/platform-header.spec.ts；修改App.vue、router/index.ts、tests/app-shell.spec.ts、tests/router.spec.ts、tests/design-tokens.spec.ts。

**Interfaces:** Header消费已有useAuth/useTheme及纯导航配置，保留现有logout/fullscreen行为，提供navigation-toggle插槽；router提供上节meta，供Task2选择工作流布局。此任务不声称已统一应用侧栏。

- [x] RED：`platform navigation keeps eleven destinations and all nineteen named routes`；对每个真实href/active项及窄屏菜单配置断言；未登录设计/API/日志/监测含query直达均回login并保留完整redirect；hideShell只两认证页。用户下拉/主题/全屏仅一次，注销调用与跳转不变。
- [x] 运行`npm --prefix agent-web run test -- tests/components/platform-header.spec.ts tests/app-shell.spec.ts tests/router.spec.ts tests/design-tokens.spec.ts --maxWorkers=2`确认有效行为RED（缺模块收集失败单列，必要时最小接口骨架后再看断言失败）。
- [x] 提取Header与配置，App移除旧全局aside/footer，普通页保留页面标题/面包屑；给工作流路由加meta，不改守卫、地址或redirect。token门禁按新组件责任更新，保留语义色/动效/焦点保护，删除的是旧布局形状断言而非有效业务断言。
- [x] 上述专项GREEN，再运行全量test、type-check、build，均exit0；账本记录并提交`feat(web): unify platform navigation in a shared header`。

## Task 2：统一工作流应用壳与只读身份（UI02-A/B/C；T02-02–05）

**Files:** 新useWorkflowAppIdentity.ts、tests/composables/use-workflow-app-identity.spec.ts、tests/views/workflow-layout-cross-path.spec.ts；修改App.vue、WorkflowAppShell.vue、WorkflowDesignerView.vue、WorkflowApiView.vue、WorkflowLogsView.vue、WorkflowMonitoringView.vue及其现有view/shell/route-reuse/theme-cross-path测试。

**Interfaces:** 实现上节identity类型/两个hook；Shell纯props，无API请求。Designer投影现有definition；API的`loadDefinition(id: string): Promise<void>`局部watch ID+请求generation，在ID变化前清旧data、卸载失效，重复读取latest-wins，不改共享useRequest/API函数签名。日志/监测业务请求与运行控制不改。

- [x] RED：真实App+memory router下仅一份应用侧栏/用户菜单，无全局侧栏/工作流crumb；new填写ID后辅助入口仍disabled、有“请先创建”说明、无无效href，保存失败不开放、成功原router.replace后显示canonical版本。所有平台目的地与侧栏返回使用原守卫。
- [x] RED：deferred A/B/再次A、失败A晚到、同ID旧summary晚于保存v8、旧publisher卸载、退出后的晚响应均不覆盖当前身份；API的样例/正文随当前ID，旧success/error/finally不覆盖新请求。summary缺失降级仍渲染正文，同ID子页不重复标题请求，设计器/API无新增getWorkflow。
- [x] 保真回归：dirty/无效草稿经顶部、应用链接、切ID、浏览器回退取消后route/fullPath/文本/选中不变；readonly元信息绝不写definition/history。旧页面标题/导航断言移动到真实App集成层，curl、发布状态、草稿/undo等有效断言全部保留；不为测试留重复Shell。
- [x] 实现App工作流分支持有单一Shell+未keyed RouterView；四子页移除自带壳/重复身份与菜单，保留保存状态和业务内容/控制生命周期。落实source优先级/清理和generation，不加KeepAlive，不把summary当可编辑真源。
- [x] 专项：`npm --prefix agent-web run test -- tests/composables/use-workflow-app-identity.spec.ts tests/views/workflow-app-shell.spec.ts tests/views/workflow-layout-cross-path.spec.ts tests/views/workflow-api-view.spec.ts tests/views/workflow-logs-view.spec.ts tests/views/workflow-monitoring-view.spec.ts tests/views/workflow-designer-route-reuse.spec.ts tests/views/theme-cross-path.spec.ts --maxWorkers=2` GREEN；全量test/type-check/build exit0；提交`feat(web): share workflow layout and current application identity`。

## Task 3：高度、滚动与覆盖导航可访问性（UI02-C/D；T02-05/06）

**Files:** 修改App.vue、PlatformHeader.vue（slot消费）、WorkflowAppShell.vue、WorkflowDesignerView.vue根部样式；必要的全局根高度约束放styles/index.css；新tests/components/workflow-navigation.spec.ts，扩展workflow-layout-cross-path与design-tokens。更新agent-web/README.md布局规范。

**Interfaces:** 消费Task2身份props，增加Shell导航open/update/restore事件；App触发器进入Header插槽。完整侧栏border-box200px，≥1280常驻；<1280默认关闭、按按钮显示覆盖侧栏（含768），不占正文宽度。平台菜单收纳阈值独立为1024，Header始终56px；导航状态不持久化。

- [x] RED：desktop一个200px sidebar，narrow hidden nav不可Tab进入；打开后焦点进入、Tab/Shift+Tab限制在覆盖层、Escape/遮罩/关闭按钮恢复触发器焦点；导航取消保留草稿。1279↔1280时正确释放modal/inert，不聚焦隐藏按钮，媒体监听卸载清理。
- [x] 保真/RED按实际行为区分：切导航/媒体宽度不增加Designer/WorkflowActionsV2/WorkflowExecuteDialog挂载、stream/getWorkflow次数，不清无效文本、选中节点、undo或SSE游标。只更新必要导航元素，内容slot不随open重新包裹或v-if卸载。
- [x] 实现受控flex：App body/Shell/content/Designer根都有min-width/min-height:0，扣Header后工作流无面包屑/外边距；API/日志/监测内容容器各自滚动，designer外层不滚动，保留内部JSON面板已有滚动。不改内部工具栏排布或缩减画布功能来通过高度检查。
- [x] `npm --prefix agent-web run test -- tests/components/workflow-navigation.spec.ts tests/views/workflow-layout-cross-path.spec.ts tests/design-tokens.spec.ts tests/views/workflow-designer-real-flow.spec.ts tests/views/workflow-p6-sse-cross-path.spec.ts --maxWorkers=2` GREEN，再全量test/type-check/build；提交`feat(web): constrain workflow viewport and accessible navigation overlay`。

## Task 4：独立复核、验收与文档收口（UI02-D；T02-01–06）

**Files:** 本spec、目录README、agent-web/README、已跟踪的spec-02-verification.md；唯一账本及原始证据仍只在本地evidence/spec-02/。

**Interfaces:** 无新生产接口。继承当前会话实施+最后一次fresh-context整段review；不为本任务再问执行方式或在任务间要求“继续”。

- [x] 最终全量test/type-check/build；一次全量同时采集新Header/identity/Shell/受影响视图覆盖，新增行为核心≥80%，CSS由实际浏览器几何/级联证明。核对diff仅前端/文档、19路由与API/依赖契约保留；git ls-files中evidence为0。
- [x] 真实浏览器加载当前前端+专属loopback fake，1440×900/1280×800/1920×1080、768与390双主题。逐个到达11旧入口，直达工作流/回退/认证redirect，四页同身份，新建禁用→实际保存→canonical路由；宽度、scrollHeight/clientHeight、canvas边界、导航focus/Tab/Escape/resize及用户菜单同时取截图/数值。
- [x] 浏览器deferred A/B结果与dirty取消、长标题/失败身份/接口错误；SSE接收时改变视口或导航，实例/游标继续；统计页导航开闭不追加请求或chart初始化。原生IME若只合成则明确标注；不操作真实模型/DB/有副作用工具。
- [x] 全段独立复核一次，输入四任务、五类Review Focus、裁决与原始证据；重要问题集中一次RED→GREEN修复及受影响门禁复跑，不无理由重启同范围review。随后按rdp-verification七维适用验收，区分旧证据/N/A/未验证，不以截图或测试数量替代逐项DoD。
- [x] 先将必要raw输出、实际退出码、review、截图与清理记录持久保存本地并核对，再删除本任务scratch/停专属服务/关闭页与reset视口。只保存简短源码/环境指纹，不复制整仓源码或递归产物。
- [x] 原spec任务、导航状态、前端规范与简洁spec-02-verification.md同步；evidence不stage/force-add。全部必需项PASS后本地常规提交，保留workflow-reimp，不push/merge/deploy；其余11份spec仍待实施。

## 自检与交接

UI02-A→Task1/2；B→Task1/2；C→Task2/3；D→Task3/4。T02-01/03→Task1/4，02/04→Task2/4，05→Task2/3/4，06→Task3/4。五类Review Focus均有明确拥有者及自动/浏览器检查。Task1路由meta→Task2布局与identity→Task3纯导航开闭接口一致，无未定产品语义或后端契约。用户已批准并完成四任务；最终实现4024acb3，1537项回归及七维验收已收口。
