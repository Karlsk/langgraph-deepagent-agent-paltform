# Spec 01：深浅主题与视觉令牌

> 状态：已实施并验收（2026-10-16）；预算：3 人天。前置：[共同门槛](README.md#2-强制前置门槛)已通过；无本目录依赖。

## 1. 交付

接通顶部已有主题按钮，提供 light/dark 两种完整模式，统一色彩、边框、阴影、控件与画布。所有后续 spec 使用本阶段 token，不各自生成调色板。

## 2. 行为与视觉约束

T01-01：主题状态由轻量 composable 管理，值仅 light/dark；`document.documentElement` 使用统一 data-theme，启动在 mount 前安装。无偏好时初始跟随系统颜色；用户切换后固定其选择，不新增第三个“自动”选项。用户未选择时可跟随系统变化，手动选择后停止跟随。

T01-02：localStorage 只保存主题枚举，键统一为 `agent-web.theme`；非法值忽略。浏览器存储不可用时当前页仍能切换，不阻断启动。两个标签页可响应合法 storage 事件；删除偏好后回到系统初始策略。按钮图标/aria-label/aria-pressed 表达当前深色是否启用；登录注册页继承启动主题，不依赖登录壳挂载。

T01-03：采用浅灰画布、分层 surface、弱边框、小幅阴影、单色主按钮；深色有独立 canvas/surface/raised/text/border 配色，不能用全页面滤镜反转。保留成功/警告/失败区分。首次实现时在 review 中登记 token 值与映射；正文文字对比度至少 4.5:1，非文本控件边界与焦点至少 3:1。

T01-04：颜色唯一来源是 index.css。映射 Element Plus 背景、填充、输入、边框、圆角、overlay 与菜单；Teleport 的 dialog/drawer/select/popover 从根继承。Vue Flow 背景点阵、边、handle、controls/minimap 和 ECharts 轴/网格/tooltip/曲线跟随主题；图表切换只更新 option，不重新请求统计或重复注册 resize 监听。

T01-05：原生 button/input/textarea/select、代码 pre、placeholder、readonly/disabled/focus 有一致样式。替换本轮页面使用的旧 fallback 颜色，保留对业务数据的处理。主题切换不重挂页面、清表单、发请求、改 dirty、打断 SSE 或写入 undo。

## 3. 实现触点

`src/styles/index.css`、`src/main.ts`、`src/App.vue`、`src/components/EChartCard.vue`、Vue Flow 局部样式，以及 `tests/design-tokens.spec.ts`。可新增 `src/composables/useTheme.ts`；依赖 DOM 的安装位于启动层，组件消费状态，API 不引用主题。更新 `agent-web/README.md` 的获批视觉值与按钮规范。

本阶段处理主题基础映射与现有页面色彩；布局/卡片/表单结构由后续 spec 负责。现有认证、权限和依赖版本不改。

## 4. 任务

- [x] UI01-A：RED 覆盖系统初始、手动覆盖、非法/不可用存储、跨标签页和按钮可访问性。
- [x] UI01-B：实现状态与 mount 前安装；用统一 token 建立双主题及三方库映射。
- [x] UI01-C：收敛原生控件/浮层/代码色彩，更新设计规范和 token 门禁。
- [x] UI01-D：执行自动门禁与浏览器矩阵，登记 token 和未验证项。

## 5. 验收

1. 首次启动分别模拟系统深浅，刷新与路由切换保留手动选择；不可用存储仍可切换。
2. 编辑长表单期间切换，文本、焦点和选中节点不丢；运行接收期间切换，事件游标不重置。
3. 深浅模式下 dropdown/select/dialog/drawer、只读输入、错误、画布和四张统计图可读，无残留亮白浮层或被反转的图标。
4. 只切主题不产生业务请求；图表仍显示同一数据，监听数量不增长。
5. 全门禁及真实浏览器按 README 执行；没有浏览器验证不得宣称主题完成。

## 6. 范围外

第三种主题、主题编辑器、远程偏好服务、品牌资源下载、字体依赖升级和业务页面布局重做。

## 7. 实施准备（2026-10-16）

用户调用rdp-imp启动本spec，沿用本地workflow-reimp、不使用worktree，当前会话逐项实施及最终一次独立复核。四份workflow前置验收、最新单一schema2/描述/consumer DTO、草稿与运行控制入口已登记到[四任务实施计划](../../superpowers/plans/2026-10-16-web-ui-redesign-spec-01.md)。计划含具体双主题token、第三方映射、TDD与真实浏览器矩阵，用户已“确认实施”；不新增后端契约。

基准4db17c00，初始干净。前端基线1453/158、type-check/build通过，详见[基线证据](evidence/spec-01/baseline/README.md)；这不是主题完成验收。当前唯一进度来源为[账本](evidence/spec-01/progress.md)。UI01-A–D已完成；最终1492/164、type-check/build、覆盖及真实浏览器通过，详见[七维验收报告](evidence/spec-01/final/verification-report.md)与[独立复核及修复](evidence/spec-01/final/independent-review.md)。原生OS IME未操作；既有390固定弹窗宽度与窄画布工具栏布局分别留给Spec03/07。
