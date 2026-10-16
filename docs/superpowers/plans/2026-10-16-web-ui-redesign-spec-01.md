# Web UI Spec01 深浅主题 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.
> 状态：用户2026-10-16确认，四任务已完成并验收；详见唯一账本及最终报告。继承当前会话逐项实施、最后一次 fresh-context 独立整段复核，不逐任务分派实施者。

**Goal:** 完成 UI01-A–D / T01-01–05，提供完整 light/dark 主题，保留所有页面、草稿、运行及认证状态。

**Architecture:** 一个轻量主题 composable 持有主题与本页偏好策略，启动层在 mount 前安装到根 data-theme；只有主题枚举进入 localStorage。CSS 是颜色的唯一来源，Element Plus / Vue Flow 通过变量及定向样式消费；ECharts 在现有实例上更新 option。

**Tech Stack:** 现有 Vue 3、TypeScript、Element Plus、Vue Flow、ECharts、Vitest；不新增依赖或框架。

**Spec:** [Spec01](../../changelog/web-ui-redesign/spec-01-theme.md)、[共同规则](../../changelog/web-ui-redesign/README.md)、[前端规范](../../../agent-web/README.md)。唯一进度见[账本](../../changelog/web-ui-redesign/evidence/spec-01/progress.md)。

## Global Constraints

- 本地 `workflow-reimp`，基准 `4db17c0029e348f8547f5b59106906db083ebf82`；初始干净；不创建 worktree，不 push/merge/deploy，不删除业务数据。
- 产品未上线，单一当前契约。保留发布快照、pin、运行审计、聊天、任务补读和用户草稿；不添加旧格式兼容或迁移。
- 仅 `agent-web` 生产代码、相关测试及设计/交付文档；不改 `app/`、数据库、API 路径/payload、权限、执行与发布语义。布局、表单分区、卡片化和停靠属于后续 specs。
- 主题只有 `light|dark`；根属性 `data-theme`；仅新增 localStorage 键 `agent-web.theme`。不写主题到 DSL、dirty、undo、审计或任务恢复存储。
- 无偏好时跟随系统，用户切换后固定；存储异常不阻断启动/切换；合法跨标签页事件同步，删除偏好恢复系统策略。
- 文字对比度至少 4.5:1；非文本控件边界/焦点至少 3:1。弱装饰分隔边框与可操作控件边界分开，不用低对比装饰色充当输入框/handle 边界。
- 原生输入、Teleport 浮层、Vue Flow、ECharts 双主题完整；不使用全页反色，不通过重挂页面/图表或重发业务请求切主题。
- 行为变化先真实 RED→GREEN；既有正确行为采用保留的回归，不伪造 RED。单元测试阻断真实网络/LLM/工具；浏览器仅本地 fake 资源。
- 每任务前端专项及全量 test/type-check/build 通过后作常规本地提交；最后独立整段复核、七维适用验收、原 spec/导航/设计规范收口。

## Review Focus

1. localStorage getter/read/write 分别抛错时，启动和本页手动偏好仍有效；Task1 分别覆盖，不能只测 setItem 失败。
2. 同名 sessionStorage 事件、非法值、其他键不得改主题；合法 localStorage remove/clear 要回系统；Task1 覆盖全部分支。
3. 登录/注册首次 mount 和重复安装/清理不能延后主题、重复监听或泄漏；Task1 用启动层测试及安装/清理测试证明。
4. 原生输入焦点/selection、无效 JSON 草稿、选中节点与 undo 在主题变化时保持；Task3 跨路径测试和 Task4 浏览器证明，鼠标主题按钮避免抢走正在编辑字段的焦点。
5. SSE 乱序/补读期间切换及四图反复切换，不新增请求、初始化、resize 监听或清除实例；Task3 直接观察真实控制入口/图表生命周期，Task4 浏览器核对请求和游标。

## 已核实基线与范围

workflow-config-redesign 四阶段已验收：

- [Spec01 收口](../../changelog/workflow-config-redesign/evidence/spec-01/prelaunch-closeout/verification-report.md)。
- [Spec02 最终验收](../../changelog/workflow-config-redesign/evidence/spec-02/final/verification-report.md)。
- [Spec03 最终验收](../../changelog/workflow-config-redesign/evidence/spec-03/final/verification-report.md)。
- [Spec04 最终验收](../../changelog/workflow-config-redesign/evidence/spec-04/final/verification-report.md)、[并发补修](../../changelog/workflow-config-redesign/evidence/spec-04/conflict-fix/verification-report.md)、[联合补修](../../changelog/workflow-config-redesign/evidence/spec-04/joint-closeout/verification-report.md)。

当前是 `schema_version="2"` / `WorkflowDefinitionV2DTO`，描述为 `NodeDescriptorCollectionDTO`，引用为含 `state` 和必填 `binding_mode` 的 consumer/candidates。可编辑内容由 `useWorkflowDesignerV2` / editorDocument/editorHistory 管理；字段草稿由 useWorkflowFieldDrafts 管理。Task SSE/恢复仍在 WorkflowExecuteDialog，单节点 debug 仍经 useNodeDebug。主题不接管上述状态。

本次重新执行前端基线：1453 tests / 158 files，42.17s；type-check、build 均 exit 0，build 5.55s，存在原有 >500KB chunk 提示。见[基线证据](../../changelog/web-ui-redesign/evidence/spec-01/baseline/README.md)。763 份上一轮验收源码摘要匹配；这不是本阶段主题验收。

## 主题内部接口与颜色方案

新增 `agent-web/src/composables/useTheme.ts`：

```ts
export type ThemeMode = 'light' | 'dark'
export function installTheme(): () => void
export function useTheme(): {
  theme: Readonly<Ref<ThemeMode>>
  isDark: ComputedRef<boolean>
  toggleTheme: () => void
}
```

模块导入不读 DOM/存储；installTheme 在 main.ts 的 createApp/mount 前同步读取偏好与 matchMedia。重复安装不增加监听，返回幂等清理；HMR dispose 使用清理函数。无 matchMedia 时初始 light；手动选择在写存储失败后仍在本页固定。用户切换才写主题键，系统/storage 变化不回写制造事件循环。localStorage 合法值切固定，remove/clear 回当前系统值，非法值/其他存储区域忽略。根 CSS 同时设置 color-scheme，原生控件继承。按钮dark时aria-label为“切换到浅色主题”、aria-pressed=true，light时为“切换到深色主题”、false。

以下是用户已确认的正式 token 值；保持当前紫色品牌方向，稍调亮度满足对比度，主按钮改单色。现有圆角 6/8/12/16px 和动效120/180/240ms保留。

| token（省略 --color-） | light | dark |
|---|---|---|
| bg-canvas / bg-subtle | #f5f6f8 / #f3f4f7 | #0f141c / #171e29 |
| bg-surface / bg-raised | #ffffff / #ffffff | #1c2533 / #253247 |
| text-primary / text-secondary / text-tertiary | #202939 / #4b5565 / #5d687a | #f0f3f8 / #c0c9d8 / #a0aec0 |
| primary-500 / primary-600 / primary-50 | #5b50e6 / #4c40d1 / #eeecff | #aaa3ff / #bdb7ff / #302b55 |
| text-on-solid | #ffffff | #101828 |
| border-default（装饰） / border-control / border-strong | #d0d5dd / #7c8798 / #5d687a | #344155 / #8090a8 / #a0aec0 |
| success-600 / success-50 | #117558 / #e8f5ee | #67d6ac / #173c33 |
| warning-600 / warning-50 | #925b0a / #fff3da | #f6c76a / #3e321b |
| danger-600 / danger-50 | #b42335 / #fff0f2 | #ff9aab / #422631 |
| accent-500 / focus-ring | #117558 / #5b50e6 | #67d6ac / #aaa3ff |

RGB token 随对应语义色更新；mask、shadow、minimap mask 的透明颜色同样仅在 index.css 定义。现有浅色布局里的深色侧栏仍用明确 bg-dark/text-on-dark 语义，颜色登记到设计规范；不在本阶段重排导航。light/dark 三档阴影通过全局 shadow token 给出，组件不留 rgba fallback。

主/辅助/弱文字对四个基础 surface 的最小对比为 light 5.124、dark 5.726；control 最小3.306/3.981；solid 按钮文字最小5.623/7.937。以上为方案计算，不冒充实际 CSS/透明混色/浏览器验收。Task2/4 仍检查真实映射与具体使用背景。

正式映射：Element Plus 的 primary/success/warning/danger、fill/bg/overlay/text/placeholder/input-border/disabled/menu/dialog/shadow/radius；Vue Flow 的边、点阵、handle、选中、controls、minimap；ECharts 线、轴、网格、tooltip。CSS 加载顺序为厂商样式先、index.css 后，避免静态白色厂商样式覆盖主题。

8 个缺失旧名直接改为现行正式 token：bg-elevated→bg-raised，bg-secondary→bg-subtle，border-light→border-default，danger→danger-600，danger-soft→danger-50，primary→primary-500，primary-soft→primary-50，success→success-600。不新增旧名别名。

## Task 1：启动、偏好策略与按钮（UI01-A、UI01-B；T01-01/02/05）

**Files:** 新 useTheme.ts；修改 main.ts/App.vue；新 tests/composables/use-theme.spec.ts、tests/theme-bootstrap.spec.ts；扩展 tests/app-shell.spec.ts。

**Interfaces:** 提供上节三个导出；App 消费 isDark/toggleTheme；启动层消费 installTheme；后续图表只读取 theme，不访问业务层。

- [x] 写系统深浅初始/手动覆盖/系统后续变化/非法存储/三类存储异常/storage remove+clear/错误区域事件/重复安装与清理测试；按钮断言 aria-pressed、图标与目标主题名称。启动测试在 createApp.mount 的 spy 中直接断言根 data-theme，包含 hideShell 登录/注册路径。
- [x] 专项运行确认 RED，记录每个预期失败；缺模块收集错误单列，不把它当完整行为 RED，最小接口骨架后须观察行为断言失败。
- [x] 实现主题状态与安装；顶部按钮接实际行为，鼠标按下避免移走编辑焦点，键盘激活仍保留按钮正常焦点；不新增第三种选择、不改路由/注销。HMR 释放监听。
- [x] 专项 GREEN：`npm --prefix agent-web run test -- tests/composables/use-theme.spec.ts tests/theme-bootstrap.spec.ts tests/app-shell.spec.ts --maxWorkers=2`；全量 test/type-check/build 通过。Expected: 全部 exit 0，theme 键以外无新增持久化写入。
- [x] 记录账本并常规提交 `feat(web): add persistent light and dark theme state`。

## Task 2：双主题 token 与控件映射（UI01-B/C；T01-03/04/05）

**Files:** styles/index.css；tests/design-tokens.spec.ts；新 tests/theme-contrast.spec.ts；更新 agent-web/README.md 已确认设计值。

**Interfaces:** 消费根 data-theme；提供上表正式 token、第三方 CSS 映射及原生控件样式。现有布局 class 和尺寸保持，后续任务引用同一 token。

- [x] 写 RED：两种主题的正文/placeholder/链接/语义文字对实际基础和 soft 背景≥4.5，控件/焦点≥3，solid 按钮文字≥4.5；本任务涉及的 token 和全局样式不得有缺失引用或旧渐变主按钮，Task3 的组件清单另行迁移。契约断言读取实际 CSS 数值，并保留 Element Plus/画布/reduced-motion 门禁，不删测试绕过改色。
- [x] 实现 root/light 与 data-theme=dark，映射所有已用第三方状态；背景/装饰边框与操作边界分开。原生 button/input/textarea/select/pre/code/placeholder/readonly/disabled/focus 统一，Element Plus 内部输入样式不被粗暴全局规则覆盖。
- [x] 设计规范登记 token、按钮、color-scheme、浅色侧栏保留深色及第三方映射；不改变表单结构或控件尺寸规划。
- [x] 专项 `npm --prefix agent-web run test -- tests/design-tokens.spec.ts tests/theme-contrast.spec.ts --maxWorkers=2` GREEN；Task3 尚未迁移的组件引用检查按明确清单分阶段记录，不假称全仓已清零。全量 test/type-check/build exit 0。
- [x] 记录账本并提交 `feat(web): define accessible theme tokens and control surfaces`。

## Task 3：当前页面、画布与图表接入（UI01-C；T01-04/05）

**Files:** EChartCard.vue、WorkflowCanvas.vue；仅样式/颜色属性修改 App.vue、WorkflowAppCard.vue、WorkflowDesignerView.vue、CanvasContextMenu.vue、NoteNode.vue、PseudoIoNode.vue、Login.vue、Register.vue、McpServerToolCallDialog.vue、ChatSessionView.vue、ChatMessageList.vue、ChatHilCard.vue、ChatTraceDrawer.vue；必要的 Loop/End/普通节点样式仍只消费全局 token。扩展 tests/components/echart-card.spec.ts；新 tests/views/theme-cross-path.spec.ts，复用现行 history/SSE/monitoring/real-flow fixtures。

**Interfaces:** 图表消费 useTheme().theme，主题变化只对已有 chart.setOption；Background/MiniMap 用当前库的颜色 props/CSS token，Controls 用统一覆盖，不新建主题状态。editor/debug/SSE 接口不改。

- [x] 写 RED：同一 chart 上切主题颜色/tooltip 更新、labels/values 不变，init/dispose/resize 监听计数不增长，卸载正确释放；四图页面主题切换不增加 getWorkflowStatistics 次数。
- [x] 写跨路径回归：输入半段 JSON/数字并聚焦、保存当前节点选择/definition/dirty/history；切主题后文本/selection/所有权完全相同。Task 接收重复/乱序事件时切主题，继续补读并断言连续游标、实例和终态，与不切换相同；不多一次 streamTask/GET/PUT。
- [x] 实现图表现有实例更新、Vue Flow 点阵/边/handle/controls/minimap 状态；移除列出的旧色名及 fallback。所有 solid 背景文字改用 text-on-solid，避免 dark 下拿 bg-surface 充当按钮文字。仅样式变动，不抽取运行控制器、不重构节点表单。
- [x] 全仓缺失 color token/组件色值检查此时必须 GREEN。专项运行 `npm --prefix agent-web run test -- tests/components/echart-card.spec.ts tests/views/theme-cross-path.spec.ts tests/views/workflow-editor-history.spec.ts tests/views/workflow-p6-sse-cross-path.spec.ts tests/views/workflow-monitoring-view.spec.ts tests/views/workflow-designer-real-flow.spec.ts --maxWorkers=2`，再全量 test/type-check/build，均 exit 0。
- [x] 记录账本并提交 `feat(web): apply themes to charts canvas and existing pages`。

## Task 4：独立复核、七维验收与文档收口（UI01-D；T01-01–05）

**Files:** Spec01、web-ui README、agent-web README、唯一 progress.md、evidence/spec-01/final/。

**Interfaces:** 不增加生产接口。验收采用最终源码/依赖/配置摘要，区分本阶段新跑与前置历史证据。

- [x] 最终全量 test、type-check、生产 build；一次全量运行采集新增主题核心与受影响模块 coverage，目标核心≥80%，低覆盖模块按真实行为核查，不删除有效业务断言。检查最终 diff 的生产文件仅 agent-web；后端/依赖/DTO 逐字保持。
- [x] 真实浏览器加载实际前端，后端为本任务拥有的本地 fake；登录、注册、资源长表单、模型/菜单/Teleport、工作流画布与四图两主题。执行1440×900/1280×800/1920×1080、768px、390px既有页面适用矩阵，不把后续布局交付提前纳入。
- [x] 浏览器验证系统初始/手动刷新/两个标签页同步/删除偏好；长输入焦点与选中节点；运行过程中切主题且游标不重置；反复切换无额外业务请求/监听；查看 console/network 和实际计算颜色/对比度。截图与数值并存，不只比较截图相似度。组合事件若合成则明确标注，不能声称操作系统原生 IME。
- [x] 一次 fresh-context 独立整段复核（按 executing-plans 最终 reviewer 要求）；交完整任务、Review Focus、裁决及证据。重要问题集中修复，每个行为缺陷实际 RED→GREEN并重新执行受影响门禁；不无理由重启整段复核。
- [x] 按 rdp-verification 完成七维适用验收：编译/单元/功能/当前接口/覆盖/既有回归/性能。纯前端无后端签名修改及历史格式门禁，注明 N/A 的依据；用前置现有快照证明后端未变化。无必需浏览器证据不得宣称完成。
- [x] 将原始命令、实际退出码、失败/通过日志、coverage、token/对比度、浏览器证据、复核、任务/语义映射和源码摘要持久保存并核对，再清理本任务拥有的临时资源；不得先删执行器 workspace。唯一 ledger 与原 spec/导航状态同步，后续 spec 继续待实施。
- [x] 全部验收通过后提交最终文档；保留当前本地分支。不 push/merge/deploy，无隐式整合操作。

## 交接与自检

UI01-A→Task1；UI01-B→Task1/2；UI01-C→Task2/3；UI01-D→Task4；T01-01/02→Task1，T01-03→Task2/4，T01-04→Task2/3/4，T01-05→Task1/2/3/4。五类 Review Focus 均有对应测试与浏览器检查。

执行顺序 Task1→2→3→4。三方主题/旧引用门禁先限当前交付范围，Task3 后全量收敛，防止 Task2 被尚未迁移引用制造假失败；不降低最终标准。计划不存在未定产品语义或后端契约改动；用户已确认颜色方案与本计划，四任务现已完成；准备阶段仅修改文档的边界作为历史记录保留，最终以账本和七维验收报告为准。
