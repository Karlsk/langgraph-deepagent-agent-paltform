# Agent Web 前端规范

Agent 平台管理前端（Vue 3 + TypeScript + Vite + Element Plus）。本文档是前端设计
规范、代码规范、基础组件库与统一请求层的唯一权威说明；完整产品规格另见
[`docs/frontend-spec.md`](../docs/frontend-spec.md)。

## 1. 技术栈与环境

| 类别 | 选型 | 版本 |
|---|---|---|
| 框架 | Vue（组合式 API） | ^3.5.13 |
| 语言 | TypeScript（strict） | ~5.7.3 |
| 构建 | Vite | ^6.0.7 |
| UI 库 | Element Plus + @element-plus/icons-vue | ^2.9.3 |
| 路由 | vue-router | ^4.5.0 |
| HTTP | axios | ^1.7.9 |
| 测试 | Vitest + @vue/test-utils + happy-dom | ^3.2.4 |

环境要求：Node.js >= 20（见 `package.json` engines）。

## 2. 快速开始

```bash
npm install        # 安装依赖
npm run dev        # 开发服务器（默认 5173），/api 代理到 BACKEND_URL（默认 http://localhost:8000）
npm run dev:docker # Docker 模式（读 .env.docker，代理 http://app:8000）
npm run build      # vue-tsc -b 类型检查 + vite build
npm run type-check # 仅 vue-tsc -b
npm test           # vitest run（一次性运行全部测试）
```

代理无 rewrite：后端 `API_V1_STR=/api/v1` 与 `src/utils/request.ts` 的 baseURL
一致；若修改 `API_V1_STR`，须同步 Vite 代理规则与 baseURL。

## 3. 目录结构

```
src/
  api/           # API 模块：对接后端端点（assets.ts 为五大资产模块范式）
  components/    # 通用组件：WebAgentTable、WebAgentFormDialog
  composables/   # 可复用逻辑：useRequest、useConfirm
  router/        # 路由定义（懒加载，meta.title 驱动面包屑）
  styles/        # index.css：全局设计令牌与通用样式（唯一全局样式入口）
  types/         # 跨层契约类型：PageQuery / ApiResponse / PageResult
  utils/         # 基础设施：request.ts、notify.ts、paginate.ts
  views/         # 按业务域划分的页面（agent/skill/mcp/provider/chat）
tests/           # Vitest 测试（design-tokens / router / request / 组件与视图）
```

依赖方向自顶向下：`views → components/composables → utils/types`，反向不引用。

## 4. 设计规范（Design）

### 4.1 设计令牌体系

所有视觉变量集中在 `src/styles/index.css`。2026-10-16 用户确认的双主题方案如下；根 `data-theme="light|dark"` 与 `color-scheme` 控制主题，无第三种主题。无偏好时跟随系统，手动选择仅保存 `localStorage["agent-web.theme"]`；登录/注册在 mount 前同样生效。

| 令牌（省略 `--color-`） | light | dark |
|---|---|---|
| primary-500 / primary-600 / primary-50 | #5b50e6 / #4c40d1 / #eeecff | #aaa3ff / #bdb7ff / #302b55 |
| accent-500 | #117558 | #67d6ac |
| bg-canvas / bg-subtle | #f5f6f8 / #f3f4f7 | #0f141c / #171e29 |
| bg-surface / bg-raised | #ffffff / #ffffff | #1c2533 / #253247 |
| text-primary / text-secondary / text-tertiary | #202939 / #4b5565 / #5d687a | #f0f3f8 / #c0c9d8 / #a0aec0 |
| text-on-solid | #ffffff | #101828 |
| border-default / border-control / border-strong | #d0d5dd / #7c8798 / #5d687a | #344155 / #8090a8 / #a0aec0 |
| success-600 / success-50 | #117558 / #e8f5ee | #67d6ac / #173c33 |
| warning-600 / warning-50 | #925b0a / #fff3da | #f6c76a / #3e321b |
| danger-600 / danger-50 | #b42335 / #fff0f2 | #ff9aab / #422631 |
| focus-ring | #5b50e6 | #aaa3ff |

深色区域保留以下语义令牌：bg-dark=#0b0f16、bg-dark-raised=#161b26、text-on-dark=#f1f1f6、text-on-dark-muted=#9a9ab0；Spec01仅交付主题，当前导航布局见文末Spec02规范。RGB令牌随主/成功/警告/危险色变化。圆角sm/md/lg/xl仍为6/8/12/16px，动效fast/base/slow为120/180/240ms。

阴影sm/md/lg分别为浅色 `0 1px 2px rgb(23 23 37 / 5%)`、`0 8px 24px rgb(23 23 37 / 10%)`、`0 20px 48px rgb(23 23 37 / 16%)`；深色为 `0 1px 3px rgb(0 0 0 / 24%)`、`0 8px 24px rgb(0 0 0 / 32%)`、`0 20px 48px rgb(0 0 0 / 40%)`。overlay-mask为黑色48%/68%，minimap-mask为canvas颜色70%；均只在全局CSS声明。

Element Plus 通过 `--el-color-*` 与派生light-3/5/7/8/9、dark-2、rgb映射品牌/语义色；bg/fill/input/menu/overlay/placeholder/disabled/shadow/radius全部读取正式token，Teleport浮层从根继承。`border-default`仅装饰分隔，`border-control`用于操作边界。正文/辅助/语义文字≥4.5:1，控件和焦点≥3:1；solid按钮用text-on-solid，不能把bg-surface当文字色。

实心EP按钮才使用text-on-solid，排除is-link/is-text/is-plain；行内操作保留语义文字色。info系列映射text-secondary/bg-subtle等中性token，按钮outline明确消费focus-ring。原生输入的scoped样式也必须使用border-control，不能覆盖全局边界后退回装饰色。`tests/theme-consumer-contrast.spec.ts`加载实际厂商/项目/编译scoped CSS验证消费者级联，真实浏览器仍是必需验收。

Vue Flow和ECharts消费同一组token；主题变化不得改图/dirty/undo、重挂业务页、初始化新图表或重新请求统计。组件局部样式只引用正式token，不硬编码十六进制/rgb、不留未知旧名或fallback；新增颜色先在index.css定义。

**契约执行者**：`tests/design-tokens.spec.ts`保留EP/画布/shell/动效门禁，`tests/theme-contrast.spec.ts`读取实际CSS计算基础/soft背景及solid按钮对比度；主题行为和真实浏览器验证另行执行，不能用CSS字符串断言代替交互验收。

### 4.2 页面骨架

新页面统一使用 `.page-view` 骨架（`index.css` 提供）：

```html
<div class="page-view">
  <header class="page-view__header">
    <div>
      <h1 class="page-view__title">页面标题</h1>
      <p class="page-view__desc">页面描述。</p>
    </div>
    <div class="page-view__actions"><!-- 右侧按钮区 --></div>
  </header>
  <section class="content-card page-view__body"><!-- 内容 --></section>
</div>
```

- `.content-card`：surface背景、1px 边框、`--radius-lg` 圆角、`--shadow-sm`、20px 内边距
- `.page-view__body`：`min-height: 320px`
- 可选 `.page-view__eyebrow`：品牌色小标签（大写、0.18em 字距）

### 4.3 按钮规范

所有 `el-button` 统一加 `class="app-btn"` 并搭配修饰类，不得自定义圆角/背景：

| 类 | 外观 |
|---|---|
| `app-btn app-btn--primary` | 单色primary底、text-on-solid文字、hover使用primary-600 |
| `app-btn app-btn--secondary` | surface背景、control描边，hover变品牌色描边+文字 |
| `app-btn app-btn--danger` | danger实心、text-on-solid文字，hover保留清晰反馈 |

表格行内操作使用 `el-button link`（`type="primary"` / `type="danger"`）。

### 4.4 响应式与无障碍

- `@media (max-width: 768px)`：页头纵向堆叠、操作区取消左外边距（App.vue 另收窄侧边栏）
- `:focus-visible` 统一焦点轮廓：`2px solid var(--color-primary-500)`
- `@media (prefers-reduced-motion: reduce)`：动画/过渡压缩至 0.01ms

## 5. 代码规范

- **组件写法**：`<script setup lang="ts">` + 组合式 API；TS strict，函数签名全类型标注
- **依赖方向**：views → components/composables → utils/types，反向不引用
- **命名**：通用组件 `WebAgent` 前缀（如 `WebAgentTable`）；TS/样式文件小驼峰或 kebab-case；CSS 类名 BEM 风格（`block__element--modifier`）
- **样式作用域**：组件局部样式写 `<style scoped>`，穿透 Element Plus 用 `:deep()`；全局样式只进 `src/styles/index.css`
- **状态字段**：不引入 Pinia/SSR/monorepo 工具链；页面级状态用组件内 `ref`/`reactive`
- **配置纪律**：`tsconfig*.json`、`package.json` 严格 JSON，不得含注释（pre-commit `check-json`）
- **测试规范**：Vitest + happy-dom；Element Plus 组件一律 stub（不做真实渲染）；零真实网络、零真实 LLM 调用；fake timers 覆盖异步时序

## 6. 五个基础组件

### 6.1 WebAgentTable（`src/components/WebAgentTable.vue`）

泛型列表表格：分页请求、三态托管、列配置 + 具名插槽自定义单元格。

```ts
// 关键契约
interface TableColumnConfig { label: string; prop: string; width?: string | number; slot?: string }
props: {
  columns: TableColumnConfig[]
  api: (query: PageQuery) => Promise<PageResult<T>>  // 分页契约先行
  pagination?: boolean      // 默认 true
  query?: Record<string, unknown>  // 额外过滤条件，变化时重置到第 1 页
  immediate?: boolean       // 默认 true（挂载即请求）
  defaultPageSize?: number  // 默认 10
}
expose: { refresh(): Promise<void> } // 保留当前页；可不await，完成含最多一次末页补读
```

- `column.slot` 存在时，以同名具名作用域插槽渲染单元格：`<template #status="{ row }">`
- 后端真分页端点直接传入；mock/全量数组用 `paginateLocal` 包装，组件零改动切换
- 表格与卡片共用 `usePagination<T>({ api, query?, pagination?, immediate?, defaultPageSize? })`。通过 `setPage` / `setPageSize` 切页，`refresh()`保留合法页；query实际变化或pageSize改变回到1，等值query不重复读。参数快照与generation隔离迟到成功/失败/loading，卸载后不安装结果。
- 仅当前成功total证明超界时归一到最后有效页，并最多补读一次；total=0回page1为空，补读仍超界明确错误/重试，不无限请求。pagination=false只隐藏分页器，api返回的items原样保留，不隐式切片。
- 请求失败保留最近成功rows/total并显示错误与重试，加载中明确标识旧结果；未请求/加载/失败不冒充成功空列表。错误toast由统一请求层承担，不重复弹出；refresh完成表示处理结束，成功应检查error/结果状态。

### 6.2 WebAgentFormDialog（`src/components/WebAgentFormDialog.vue`）

带校验与快照恢复的表单弹窗。

```ts
props: { modelValue: boolean; title: string; width?: string; rules?: FormRules }
emit: { 'update:modelValue'; submit: [data: Record<string, unknown>] }
expose: {
  open(data?): void          // 不传 data = 新增模式；传 data = 编辑模式（深拷贝回填）
  close(): void
  setSubmitting(v: boolean): void  // 驱动确定按钮 loading
  getForm(): Record<string, unknown> // 同一个 reactive 引用，允许显式回填
}
```

- 默认插槽提供作用域 `{ form, mode }`，`form` 为 reactive 表单模型
- 确定时先 `formRef.validate()`，通过才 emit `submit`（携带 `{ ...formModel }`）
- 关闭自动重置回 `open()` 时的初始快照（新增为空、编辑为原始数据）
- 异步提交方使用 `useFormSubmission(dialogRef, visible, context?)`：通过其 `open(data?)` 打开，`begin()`取得本次身份；请求的`finally`调用`finish()`，成功后先检查`isCurrent()`再关闭、提示、刷新或派发事件。每次打开、关闭、卸载和宿主变化使旧身份失效，旧HTTP完成不能影响新草稿或loading；取消表单不撤销已发出的服务端请求。嵌套表单传入宿主可见性及资源身份，列表读取也需独立身份保护。

公共外观采用顶部标签、36px普通控件和14px正文，说明使用 `.app-form-help`（13px）。`WebAgentFormSection` 只接受 `title`、可选 `description` 与默认插槽，生成有名称的语义分区；不管理值、校验或请求。长内容在弹窗正文独立滚动，每次打开从首字段开始，底部操作区保持可见，窄屏仍保留16px边距。原生字段可以显式使用 `.app-form` / `.app-form__control`，画布紧凑控件不自动迁移。

本阶段结构样板是 Agent 的基础信息、模型与提示词、资源、权限四区，以及权限组的基础信息、审批规则两区。其余资源先继承容器外观，分区随各资源spec实施；现有详情、生成、发现模型等高级弹窗保留。分区不创建第二份模型，不修改 prop/rules、隐藏字段、未知合法值、API payload 或业务 loading。自动异步回填需要独立请求身份及用户编辑保护，不能用稳定的 getForm 对象识别打开上下文；显式生成回填沿原流程。异步正文的加载文案只作为独立状态展示，不写入正文值；空正文继续按原必填校验拦截，用户填写实际正文后可以保存。

### 6.3 useConfirm（`src/composables/useConfirm.ts`）

一行完成"确认删除 → 执行 → 成功提示"。

```ts
function useConfirm(
  message: string,
  api: () => Promise<unknown>,
  options?: { title?: string; successMessage?: string },
): () => Promise<boolean>
// resolve true = 确认并执行成功；false = 用户取消或执行失败
```

调用方通常在 resolve true 后刷新表格。错误提示由全局拦截器承担，不弹重复错误。

### 6.4 useRequest（`src/composables/useRequest.ts`）

请求三态管理，替代手写 try-catch-finally。

```ts
function useRequest<T, A extends unknown[] = []>(
  api: (...args: A) => Promise<T>,
  options?: { immediate?: boolean; defaultParams?: A },
): { data: Ref<T | null>; loading: Ref<boolean>; error: Ref<unknown>; execute: (...args: A) => Promise<T | null> }
```

- `execute` 不向外抛异常；失败时保留旧 `data`（避免 UI 闪烁）并返回 `null`
- 错误提示由统一请求层全局拦截器承担，此处只做状态收敛

### 6.5 notify（`src/utils/notify.ts`）

统一 ElMessage 封装，全站提示一致外观与停留时长：

| 函数 | 停留 |
|---|---|
| `notifySuccess(message)` | 3s |
| `notifyError(message)` | 5s |
| `notifyWarning(message)` | 3s |

均带 `showClose: true`。业务代码不直接调 `ElMessage`（request.ts 拦截器除外）。

### 组合范式

完整 CRUD 页面示例见 `src/views/provider/ProviderList.vue`（mock 数据）：
WebAgentTable 列表 + WebAgentFormDialog 新增/编辑 + useConfirm 删除 + notify 提示，
对应测试 `tests/components/provider-list.spec.ts`（EP stub + fake timers 全流程）。

## 7. 统一请求层

### 7.1 request.ts（`src/utils/request.ts`）

统一 axios 实例与响应信封处理：

- `baseURL: '/api/v1'`，`timeout: 15000`
- **信封契约**：后端统一返回 `{ code, message, data }`，`code` 数值与 HTTP status
  完全一致（成功 2xx、创建 201；错误为对应错误码）
- **isEnvelope 守卫**：要求三字段齐全（`data` 键必须存在，值可为 null），避免把
  形状碰撞的裸响应误判为信封；豁免端点（`/health`、SSE 流）返回裸响应原样透传
- **成功**：2xx（含 201）自动解包，调用方直接拿到 `data` 载荷
- **失败**：非 2xx 提取可读文案（信封 `message` 优先，回退 FastAPI `detail`），
  `ElMessage.error` 提示后 reject
- token 注入与 401 处理目前为 TODO 占位（待接入认证体系）

导出四个泛型方法，返回解包后的业务数据：

```ts
get<T>(url, config?): Promise<T>
post<T>(url, data?, config?): Promise<T>
put<T>(url, data?, config?): Promise<T>
del<T = void>(url, config?): Promise<T>   // DELETE 的 data 恒为 null
```

### 7.2 API 模块约定（`src/api/assets.ts` 范式）

- 模块函数返回值即解包后的 `data` 载荷（信封处理由拦截器完成）
- 全量列表端点（`GET /<module>`）返回裸数组；分页端点（`GET /<module>/page`）返回
  `PageResult<T>`（后端 `pageSize` 为驼峰，行字段为 snake_case）
- `PageQuery` 经 `toParams` 透传为 `page/pageSize/keyword` 查询参数
- 每个后端资源定义对应 `Row` 接口（如 `SubAgentRow`、`LlmConfigRow`）

### 7.3 paginateLocal（`src/utils/paginate.ts`）

本地分页适配器：把裸列表包装为 `PageResult<T>`，支持可选 `filter` 谓词。仅用于
mock 数据或已持有全量数组的场景；与真分页端点共享同一契约，WebAgentTable 两种
数据源无缝切换。

### 7.4 类型契约（`src/types/index.ts`）

```ts
interface PageQuery { page?: number; pageSize?: number; keyword?: string }
interface ApiResponse<T = unknown> { code: number; message: string; data: T | null }
interface PageResult<T> { items: T[]; total: number; page: number; pageSize: number }
```

## 8. 相关文档

- 完整前端产品规格：[`docs/frontend-spec.md`](../docs/frontend-spec.md)
- 项目级 Agent 开发指南（含前端红线）：[`AGENTS.md`](../AGENTS.md)

### 平台导航与工作流布局（Web UI Spec02）

公共顶部固定占用 56px，统一提供现有平台入口、主题、全屏及用户操作；平台导航在
1024px 以下收进菜单。普通管理页保留标题与内容滚动区。

工作流编排、API、日志、监测及新建设计共用 App 持有的单一应用壳，不显示全局面包屑。
侧栏 border-box 宽 200px；1280px 起常驻，较窄视口通过顶部“应用导航”打开覆盖层。
覆盖层支持 Tab/Shift+Tab、Escape、遮罩关闭与焦点恢复；前景确认对话框继续使用自己的焦点控制。
开闭不重挂正文，不持久保存导航状态。设计器在剩余 flex 空间中工作，API、日志、监测独立滚动。

侧栏身份是 App 作用域的只读投影：设计器/API 提供已有定义，日志/监测仅在缺少当前身份时
共享现有 summary；按 ID 和 generation 忽略过期响应，不回写编辑文档。未知状态/版本明确显示
未知；新建辅助入口保持禁用，直至原有保存流程成功并进入已建设计路由。


### 公共资源卡片与列表（Web UI Spec04）

`WebAgentResourceCard` 只展示 title/identityLabel/description/状态及 metadata/icon 槽，
主入口为原生按钮并覆盖卡片主体，菜单独立使用 Element Plus dropdown；`open` 与
`action(key)` 交由包装组件/页面处理。actions 含 key/label/disabled/loading/danger/hint，
未知、禁用或 pending 动作不派发。Escape 使用 vendor handleClose 并返回触发按钮；
打开确认框/详情前先聚焦稳定按钮，关闭后正确返回。不要新增手写浮层或卡片写 API。

`WebAgentResourceGrid` 接收 loading/error/hasData/filtered/emptyMessage，发出 retry，
default 槽放卡片、create 槽复用原按钮或链接；显示加载、错误、空列表、无匹配及旧结果。
网格使用最小280px弹性列，390px单列，长元信息可换行、摘要最多两行；无描述显示
“暂无描述”，不能用 system_prompt、凭据或工具输入填补。稳定 key 使用资源原有 ID。

服务端分页列表直接消费 `usePagination`，不再通过 Table 私有状态取数据；保留既有 API
投影、keyword300ms防抖与删除后 refresh。全量列表使用
`useLatestList<T>(api, { immediate? })`，返回 rows/loading/error/hasLoaded/refresh():Promise<void>，
默认挂载读取；generation覆盖success/error/finally及卸载，失败保留最近成功数组，不重复toast。
hasLoaded仅由当前成功响应设置，空数组也算成功，失败保留既有标记；统计首次成功前显示占位，刷新保留数字并独立标注旧统计，不能用过滤后卡片数判断统计是否已加载。
它不做分页，不修改全局request生命周期。

Workflow 卡显示实体kind/状态/版本/节点数，ID/entry移入已有summary高级信息；
Agent卡显示App引擎/版本与资源数量或workflow pin。总览 `/apps` 全量统计，本地过滤
不改统计；每次最多一次 `/workflows` 汇总核对绑定，不逐卡详情。workflow App只按精确
workflow_id进入当前图，pin不作为历史画布参数；空绑定、目标缺失、目录失败分别提示。
deepagents到现有Agent管理页，总览创建仅导航，管理页仍负责原表单/发布/删除。

验收及已关闭的统计展示问题见
[Spec04报告](../docs/changelog/web-ui-redesign/spec-04-verification.md)。


### Spec05 资源列表（2026-10-17）

MCP、技能、子代理页直接消费`usePagination`和公共Card/Grid；三者主入口编辑，菜单各自提供探活/工具、正文/生成/同步、测试/历史。三页keyword均300ms防抖，刷新与末页删除归一使用同一分页实例；错误保留上次成功结果并可重试，空态/无匹配分开显示。包装卡仅展示现有元数据，不逐卡读取正文、配置或探活。

MCP卡的启用与最近探测健康独立；列表DTO没有工具计数，未经主动测试显示“工具数未读取”，成功空数组显示0。缓存按name/content_hash持有，观察到配置变化及本页编辑/删除成功即永久失效旧缓存和请求，分页离开不当删除。辅助dialog按目标、可见周期和请求序号保护结果/错误/pending。当前DTO无法识别未观察到的跨客户端同名同配置删除重建；需再次主动测试更新最近结果。

技能“生成正文”菜单进入原编辑和生成流程，生成回填草稿后仍需保存；正文自动加载不当手写冲突，等待期间手写修改保留并提示。单条同步loading按name，最近发起操作拥有共享报告；目录预览/应用/结果保持原语义。子代理摘要使用description，卡片区分技能null继承和[]=0，提交仍沿用既有空工具/技能数组→null、空MCP→[]与显式0规则。表单依次分基础信息、连接/正文或模型提示词、资源等区段；辅助报告和调用弹窗使用有界视口宽度。

验收与限制见[Spec05验证报告](../docs/changelog/web-ui-redesign/spec-05-verification.md)；原始测试/截图只保留本地ignored evidence。


### Spec06 提供商与模型界面（2026-10-18）

ProviderList复用Card/Grid/usePagination，名称为模型管理主入口，菜单保留编辑、测试连接和软删除；服务端名称搜索300ms防抖。卡片按provider.id稳定标识，enabled与health独立，model_count标注“已启用模型”；0保持0，缺失/UNKNOWN明确未知或未探测，不逐卡读取详情或模型。仅展示api_key_masked，编辑密钥初始为空，留空不提交auth_config，非空才替换；OLLAMA创建可省略空密钥。

模型和墓碑列表保留紧凑表格及正式ref，不用显示名/model_id拼引用。模型管理外层有界，列表独立滚动，内层编辑/发现位于父工具栏下；关闭内层后恢复焦点、父数据和滚动。宿主关闭/换目标同时关闭两个内层。串行批量创建开始固定provider及targets，之后改选只供下一批使用；宿主变化不撤销已开始批次，也不将旧结果装入新周期。

本轮提供商API包装接受可选的本地isCurrent回调，透传现有request上下文，隔离旧错误通知和认证重放；不进入HTTP参数/payload，不改变request.ts或认证策略。页面/表单/模型/墓碑用已有目标、周期和请求序号提供该回调。回收站继续全量GET后本地筛选分页，模型硬删成功刷新当前子表；精确名称确认、hard=true和X-Confirm-Hard-Delete保留，无恢复入口。

隐藏的跨客户端同名删除重建仍受当前按名称写接口限制，需后端实体版本条件才能保证身份。验收与完整裁决见[Spec06验证报告](../docs/changelog/web-ui-redesign/spec-06-verification.md)；原始日志/截图仅本地ignored evidence。


### Spec07 工作流画布工作台（2026-10-18）

设计器为紧凑工具栏、中央画布、右侧结构/问题宿主和默认收起的底部运行实例宿主。私有WorkflowWorkspace仅管理组件内尺寸和开关：右侧默认380px、320–480px，受实际父区及最小画布宽限制；空间不足或768px切覆盖，矮视口右/底互斥。独立滚动、可关闭及键盘resize，关闭恢复可见入口；使用v-show/inert保留业务组件。尺寸、主题和开合不写DSL、dirty/history/storage，不自动fitView。

保存、预检、原Task/Chat、发布、版本保持原守卫；属性/IO/Secrets/导入导出在高级菜单，关闭菜单先建立稳定焦点再打开原弹窗。版本历史可重复点击关闭，加载中也可关闭且不重发请求。高级JSON移入私有弹窗，父仍持有原文与invalid；转发Teleport后的input/change capture，关闭不丢错误草稿，仍阻断保存、运行及离页。节点配置、临时调试和Task执行继续原modal，后续08–10另行接入，不放空占位入口。

普通卡片border-box220px，一行安全摘要与聚合状态；Loop保留成员包围区域，Note保留用户尺寸。HTTP只显示method和origin，隐藏userinfo及全部path/query/hash；Python不显示代码，子流显示目标/pin，不从运行样本推导声明。多轮失败与成功同时保留，完整run/execution/iteration/子流记录在原Overlay。开始、真实output与END分别展示；匿名左右handle保留原source/target、边condition、声明顺序及来源身份，旧坐标/zoom不重排。Control/Command多选不会打开节点配置。

见[Spec07验证报告](../docs/changelog/web-ui-redesign/spec-07-verification.md)。当前1847项/197文件、type-check/build通过；响应式右/底覆盖切换尊重可见弹窗焦点，全局Delete/Backspace尊重弹窗及IME，隐藏/inert弹窗不阻断正常编辑。追加双主题12组实际缩放焦点检查通过；原始证据仅本地ignored evidence。OS输入法人工操作及真实后端/上游负载未在本轮验证。


### Spec08 节点、边与属性设置停靠（2026-10-18）

节点设置/临时调试、条件边、开始输入/返回结果及显式属性使用右侧Workspace。useWorkflowInspector只管理目标、显示和切换generation，useWorkflowDesignerV2独占可提交DSL。节点字段与高级JSON原文由页面按owner持有；隐藏使用v-show/inert保留表单/调试实例，不写DSL/dirty/history，也不自动执行或停止接收。真实切节点/改定义仍沿原debug hash/revision失效；独立“停止接收”只停止交付，不宣称服务端取消。

无效原文在卸载前选择继续/明确放弃，沿用既有保留草稿能力；有效change-only输入先走原处理器。条件边保留明确应用，切换提供应用后切换/继续/放弃，无效仅继续/放弃。隐藏边仍保留单条草稿，遇到切换阻断先显示原owner；空闲边同步新revision，已有待应用内容继续拒绝过期写入。待应用边显示未保存，文档dirty/history只由原子commit改变。

稳定key在高级信息可复制，节点删除移到更多操作但沿原确认/Loop策略。issue按正式labels和字段owner展开可见目标；高级节点/全文JSON、Secrets、导入仍可使用独立浮层。四个无其他生产调用的普通dialog已移除，测试迁到Panel/Designer，不保留兼容壳。Task控制器与结果停靠已分别由09A/09完成。

见[Spec08验证报告](../docs/changelog/web-ui-redesign/spec-08-verification.md)。当前1875项/200文件、type-check/build通过，11个触及生产模块行100%；两主题配置、长Schema、消息、覆盖/焦点及边修复实测通过。OS输入法人工候选窗未验证，原始证据只留本地ignored evidence。

### Task控制器（Spec09A）

设计器页面持有唯一`useWorkflowTaskRun`，纯TaskRunView/外部dialog隐藏仍接收；列表wrapper自己持有，关闭结束本次接收，重开经授权恢复。stop不等于服务端取消，resume优先自己的任务，冷启动才读既有storage tuple。已有任务dirty时可查看，新执行仍须保存。输入GET来源与实际task/audit版本分别显示，显式reload保留原文；输出不等于交付成功。[验收](../docs/changelog/web-ui-redesign/spec-09a-verification.md)完成，09的右侧三视图与实例联动见下节。

### 运行停靠与实例（Spec09）

设计器Task入口走原草稿处置后显示右侧输入/结果/详情/追踪；×、Escape及切设置只隐藏，停止接收另有明确入口。节点主体设置，状态按钮选择完整run+execution/audit身份，多轮明确列表。页面唯一audit源保护迟到请求，运行中显式刷新、完成态缓存；树始终可达且失败可重试。结果标任务事件/授权审计来源，交付终态独立；缺值显示未记录，不借用run总耗时填实例。只有输入来源与实际根版本一致且节点内容/父链核对成功才定位当前图；未知历史实例仍可审计，不安装snapshot或猜配两种来源。列表wrapper与Chat App pin入口保持。[验收报告](../docs/changelog/web-ui-redesign/spec-09-verification.md)含完整裁决、覆盖率和验证边界，该节完成时10/11未实施，当前状态见后续小节。

2026-10-19补修：子运行详情加载/失败时不回退root输出或耗时。恢复缺少初始化帧时，停靠视图可用身份匹配的授权root审计版本补充差异提示；只读传给TaskRunView，不修改controller/输入来源或交付状态。1932项、type-check/build及修复浏览器通过，见上述报告最新补修节。


### 只读变量与版本摘要（Spec10，2026-10-19）

工作台底部默认收起、展开240px，只占画布center，可本页resize；无run可查声明，有run另有运行值及原实例页签。有效当前revision目录才标权威，尚未提交字段输入也立即失效；声明只展示路径/类型/来源/scope元信息。变量值仅取明确选择的授权持久run/audit输入输出，完整run+instance+path身份；换实例后旧路径显示失效，需重新选择。live execution没有明确audit关联时显示无法确定。缺失sys/state/config不借default或snapshot补值；展开和复制同源，服务端脱敏/截断内容原样保留。

设计器版本按钮走原草稿守卫，在右侧显示已保存版本和真实20条分页摘要；列表保留popover复用同组件。当前版本来源为designer canonical savedMeta，dirty只提示未保存；没有预览/恢复/历史正文或伪草稿快照。独立请求generation与AbortSignal保护换目标/隐藏/卸载，重开第一页；可见发布后刷新，关闭时延后至重开读取。UI操作不改DSL/undo/pin，不自动保存或运行，不持久化审计样本。

[Spec10验收报告](../docs/changelog/web-ui-redesign/spec-10-verification.md)：1971项/212文件、type-check/build、双主题8组布局及关键交互通过，独立复核1 Important已修复。原始证据仅本地ignored evidence；真实后端授权/脱敏、OS IME及任意深度压力未在本轮实测。11代码已交付、整体验收待补，见后续小节。


### 日志、监测与占位API（Spec11，2026-10-19）

日志与监测页面各自拥有目标请求：generation/AbortController覆盖换workflow、查询或范围及卸载，旧错误不能触发新目标通知或认证重放；HTTP参数不变，仅既有runs/statistics包装增加可选本地signal。日志区分无记录、已查询无匹配和读取错误，筛选后保留仍存在的原选择。监测保留服务端UTC labels和独立totals，Token不显示货币；同目标刷新失败保留其数据，主题只更新原图实例。

API示例只从正式输入类型生成递归占位值，使用BASE_URL/TOKEN变量、编码ID与shell安全JSON，不读default/config/真实登录凭据。定义和复制反馈按身份失效，失败可手动复制。Bundle保持原列表、全选/部分导出、文件预览与选择性导入，重选使旧结果失效、读文件前上锁并显示可重试错误。

[Spec11验收记录](../docs/changelog/web-ui-redesign/spec-11-verification.md)：代码219691f7，2009项/216文件与types/build通过，8个触及模块行100%；一次独立复核1 Important已修复。全站整体验收尚未关闭，真实IME、持续内存/监听、完整键盘/焦点等仍需补验；已测浏览器与自动回归范围不可替代未测项。原始evidence只保留本机ignored。

2026-10-20补修：资源卡片菜单在捕获阶段处理Escape，避免Element Plus的self-only冒泡边界导致子项关闭后焦点落到body；其他按键和动作不变。`cb5f232f`、2010项/216文件、type-check/build和聚焦复核通过，9模块行100%；双主题宽窄菜单/弹窗Tab/工作台隐藏焦点及20轮SPA回环已实测，回收站墓碑三处名称不匹配确认后取消、无DELETE。Spec11不限定Chrome；整体验收仍待原生IME与持续内存/监听实测，不能仅凭DOM/请求不增长判完整通过。
