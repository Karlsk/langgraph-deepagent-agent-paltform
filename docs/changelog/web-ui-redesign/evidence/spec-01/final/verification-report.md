# Web UI Spec01 验收报告

验证日期：2026-10-16。对象：[Spec01](../../../spec-01-theme.md) UI01-A–D / T01-01–05；依据为原spec、[共享规则](../../../README.md)、AGENTS、获批[四任务计划](../../../../../superpowers/plans/2026-10-16-web-ui-redesign-spec-01.md)及rdp-imp验收规则。**结论：本阶段主题范围通过。** 后续12份spec未实施。

实施基准 `4db17c0029e348f8547f5b59106906db083ebf82`，本地 `workflow-reimp`，没有worktree。前三次实现提交 `331fd07c`、`e12a8457`、`8be2540c`；集中补修提交 `48afa9d9`。最终实际验收快照由[sources.json](sources.json)逐文件SHA256固定，不能只用补修前HEAD代表最终源码。源码、依赖、环境、范围检查见[scope-check.json](scope-check.json)，命令/退出码见[commands.json](commands.json)。

## 七维验收

| 维度 | 状态 | 本次证据与边界 |
|---|---|---|
| 编译 | PASS | frontend type-check exit0；生产build exit0（8.51s）。纯Vue/TS范围，未将Python compileall/pyright强加给前端；无npm lint脚本。git diff --check通过。 |
| 单元/组件 | PASS | 最终guard下全量1492/164文件，61.69s，0失败；原基线1453/158。新增39项，包括19主题、3启动、1按钮、3基础对比、1色彩门禁、3跨路径、1图表和8消费者。无真实网络/LLM。 |
| 功能 | PASS | UI01-A–D与T01-01–05逐项映射如下；真实浏览器及数值记录并存。 |
| 当前接口 | PASS | useTheme/installTheme接口与获批计划一致；data-theme和唯一新增主题键agent-web.theme，值仅light/dark。API、DTO、router、认证权限、DSL、发布/执行接口无改动。 |
| 覆盖 | PASS | 20个受影响TS/Vue模块：语句/行98.62%、分支87.53%、函数90.03%。useTheme语句100%、分支97.67%、函数100%；main全部100%；EChart语句100%、分支92.85%、函数100%。门槛核心≥80%。[逐模块明细](coverage.md)。CSS不由V8计量，另有实际级联/对比和浏览器检查。 |
| 既有回归 | PASS | 1492包含原1453；history/drafts/引用/发布/SSE/画布等既有套件通过。app/、后端测试、锁文件、依赖、API等对基准逐字无diff。历史业务兼容/转换验收N/A：产品未上线、单一当前契约；保留现有快照/pin/审计/补读/草稿功能。未将前置763指纹历史证据冒充本阶段新跑后端测试。 |
| 性能冒烟 | PASS | 实际四图连续切换4次，同一4个ECharts实例ID与数据，新增业务请求0；专项断言init/dispose/resize listener不增长。任务只1次stream、cursor=1补读1次后完成。启动模块导入无DOM/存储副作用。无独立负载/帧率指标，未声称性能基准达标；61.69s为带coverage耗时，不能与42.17s无coverage基线直接比较。 |

所有原始输出已gzip并解压核对，最终coverage JSON与summary均保留；不是只摘录PASS文本。见executor/中的task4-final-*和task4-review-*。前3任务的RED、夹具修正、类型失败/修正、GREEN、完整门禁分别保留在../task1、../task2、../task3。前一轮1484覆盖运行仅保留为补修前记录，不作为最终快照。

## 原条目映射

| 原编号 | 要求 | 实现/测试或检查 | 证据 | 状态 / 问题与下一步 |
|---|---|---|---|---|
| UI01-A、T01-01/02 | 系统初始、手动固定、非法/不可用存储、跨页、按钮可访问性 | useTheme、main、App；use-theme/theme-bootstrap/app-shell tests | task1原始RED→GREEN；browser-checks.json登录/注册、刷新、跨tab/remove、拒绝存储记录 | PASS；无新增第三种主题 |
| UI01-B、T01-03 | 双palette、色彩/边界/阴影、对比门槛 | index.css；theme-contrast + design-tokens + theme-consumer-contrast | 基础数值、[浏览器12组实际对比](browser-contrast.json) | PASS；四项review缺陷已集中补修 |
| UI01-C、T01-04 | EP/原生/浮层/画布/图表统一 | 全局CSS、EChartCard、WorkflowCanvas、现有Vue样式；色彩引用门禁 | 双主题截图、实际scoped边界、真实drawer组件harness；chart实例记录 | PASS；布局由后续spec负责 |
| UI01-C、T01-05 | placeholder/readonly/disabled/error/focus；不影响业务状态 | 全局映射、真实disabled表单/error/empty；theme-cross-path及既有相关测试 | 原生输入、无效JSON、长表单、undo、SSE gap记录 | PASS；原生OS IME未操作，不冒称覆盖 |
| UI01-D | 全门禁、浏览器、独立复核、持久证据 | 最终1492/type/build/coverage；独立整段复核一次；本报告/manifest | [复核结论与集中修复](independent-review.md)、[清理证据](resource-cleanup.json) | PASS；后续12份spec继续待实施 |

## 浏览器与实际交互

使用Codex IAB，真实当前Vue/Element Plus/Vue Flow/ECharts；仅代理本任务127.0.0.1:49731 fake，前端127.0.0.1:49962。账号、设备/模型/运行数据均合成，没有连接真实模型、DB或工具。fixture/harness、请求路径流水、资源身份和脚本全部保存在executor/。系统颜色与storage getter拒绝由专属测试head脚本模拟；未修改OS设置。真实storage事件由同源另一标签页按钮只改theme键触发，不能等同单元测试直接dispatch。

| 场景 | 真实结果 | 截图/数据 |
|---|---|---|
| 登录/注册与偏好 | 初始light；模拟dark且storage拒绝仍可启动；注册继承dark及直接初始light；拒绝存储时手动dark、跨route仍dark；手动后刷新保留；跨tab light/dark与remove恢复系统light | login-denied-dark、register-denied-dark/light；browser-checks.json |
| 资源表单、模型、菜单、select | Provider/模型弹窗、disabled名称、长表单、错误、空态、用户dropdown；深色无厂商亮白info/浮层；link按钮浅色修复前白字已复现并保存 | provider-light-1440、before-fix-inline、dialog-select-dark-1440、model-dialog-*-1920、user-dropdown-light-1920 |
| 长表单/草稿/焦点 | Agent 455字，值/选区429–430/activeElement切换前后一致；无效整图JSON文本和0–1选区及焦点保持；选中llm和无效节点JSON保留；实际整图描述编辑，切主题后undo恢复原描述 | agent-long-form-dark-1280；browser-checks.json |
| 画布 | 点阵、边、handle、control、minimap随根主题；1280 dark、1920 light及768两主题实际检查 | canvas-dark-1280、canvas-light-1920、canvas-*-768 |
| SSE与补读 | 假流发seq0、seq2后断开，实际客户端以cursor1补读；fake等待跨tab切换checkpoint后回seq1–4；同一theme-run/e1成功，输出theme stream result | sse-gap-before.txt、sse-after.txt、sse-dark-1920、请求流水 |
| 四图与视口 | 1920/1440/1280/768双主题图表；数据3/1/12/3不变，4次切换实例ID和DOM标识一致，新增请求为空 | charts-*-{1920,1440,1280,768}；browser-checks.json |
| drawer及pre | 单独测试harness挂载现有WorkflowTraceDrawer，真实EP Teleport，不新增产品路由；drawer与输入代码区两主题继承正确 | existing-drawer-*-1920；browser-checks.json |
| 390资源错误态、768空态 | 两主题文字/错误/操作色可辨；既有固定宽度布局限制见下 | dialog-error-*-390、empty-*-768 |

截图文件均为同名.png。菜单/浮层/harness检查、原生输入/正文/语义/焦点对比均有实际计算颜色。实际PromptTextarea边界light3.6357/dark4.7529，文字14.6069/13.8645；模型link primary5.6226/6.8968，danger6.4966/7.6827；info6.8525/10.0366；键盘focus5.6226/6.8968、2px solid。基础全surface最弱文字≥4.5、功能边界≥3另由CSS数值测试覆盖。ECharts tooltip option由真实组件单元测试核对；未声称完成原生hover帧率测试。

操作中AX把pressed按钮呈现为checkbox、非精确locator重名、viewport覆盖作用于新tab等均按真实DOM/实际尺寸纠正；错误尺寸尝试保留记录，不把1920截图冒充768。辅助tab关闭后重新核对innerWidth=768并覆盖最终画布768截图。实际操作中的一次未提交显示名称尝试没有进入history，改用现有整图编辑路径验证undo；没有因此修改业务代码。

## 问题、边界及裁决

独立复核发现P1×1、P2×3，均通过8项消费者RED→GREEN和真实浏览器确认修复；当前本阶段Important/Critical未解决项0。独立review未替代浏览器或全量门禁。

非本阶段布局交付：390px Provider弹窗的既有560px固定宽度造成左侧裁切；1280/768既有编排工具栏拥挤。基准CSS已有相同`:where(.el-dialog)`规则、Provider弹窗宽度与布局源码未改，分别由Spec03公共表单、Spec07画布工作台处理。这里的PASS仅为主题/色彩与业务状态保持，不代表后续布局spec已验收。

console主页面有1条、storage-denied探查页有3条同类Element Plus `ElForm unexpected width 0`警告（认证表单卸载，drawer日志包含此前同页记录）；无未处理JS异常。早期fixture缺validate路径和helper checkpoint产生的404已补齐专属fake，不改产品API；raw请求和console仍保留，不报“全程零警告”。无原生OS IME会话；已有组合输入相关回归包含在全量，未把合成测试冒充原生IME。build保留基线已有>500KB chunk提示；代码分包不在本spec。

Ruling（全部）：将`env.d.ts`、`src/main.ts`纳入既有test TypeScript project。原因：首次启动测试导入main导致TS6307，缺Vite HMR类型导致TS2339；成本：测试类型检查范围扩大到启动层，保持strict JSON/类型严格度，不增依赖。详见唯一账本及task1失败/修正原始日志。无其他冻结契约变更。

临时服务均由本任务创建并按exec session停止，退出130为主动Ctrl-C；两个端口已验证ECONNREFUSED。默认sandbox拒绝ps，没有凭猜测杀进程。专用标签6/7/8/9已关闭、视口reset、fake账号注销、主题偏好移除；未操作用户业务数据。持久证据核对后仅清理本任务scratch，保留当前本地分支，不推送/合并/部署。

最终任务关闭复跑：主题完整专项59项/9文件通过，见executor/task-4-tests.log.gz（退出0）；这是task-done关闭确认，不替代上方1492全量。
