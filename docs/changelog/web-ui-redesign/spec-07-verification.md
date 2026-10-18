# Spec07 工作流画布工作台验证报告

2026-10-18，**PASS：范围内必需项通过**。基准为 [Spec07](spec-07-workspace-canvas.md)、[四任务计划](../../superpowers/plans/2026-10-18-web-ui-redesign-spec-07.md)、共享规则及 AGENTS.md。当前受验源码范围 `4784adc7..7ea2912c`（含本次响应式弹窗焦点补修），当前本地 `workflow-reimp`，无 worktree；只有前端、测试和交付文档变更。08–11（含09A）继续待实施。

## 七维结果

| 维度 | 状态 | 当前证据与适用范围 |
|---|---|---|
| 编译与静态检查 | PASS | `npm --prefix agent-web run type-check` exit0 / 8.56s，随后 `run build` exit0 / 9.26s，Vite 6.90s。本项目没有前端 lint 脚本；本轮没有 Python 变更，compileall、ruff、pyright 为 N/A。保留既有大于500kB的构建分块警告。 |
| 单元与组件集成 | PASS | 补修后全量 **1847项 / 197文件**，零失败，命令66.48s、Vitest65.86s；同次生成覆盖率与耗时 JSON。Node TCP/fetch guard 隔离真实网络、LLM、数据库。真实协调器与已安装 Vue Flow 的联调覆盖文档、视口、宿主身份和迟到审计。 |
| 功能 | PASS | UI07-A–D、T07-01–06及六项验收映射如下。10组布局、4组跨主题宽窄屏拖动/连接、4组Loop、4组片段往返、4组添加预览、8组键盘多选、12组原弹窗焦点及4组历史关闭检查通过；本次追加12组弹窗打开期间的右/底覆盖切换检查通过。 |
| 接口契约 | PASS | HTTP/API/DTO、认证、节点执行、发布与运行调度不变。Actions 原props/emits/openExecute保留；Canvas保留匿名端口和source/target连接数据，仅新增可选DOM拓扑展示目标；高级JSON私有wrapper转发原文、capture及关闭后的焦点事件。DSL继续由原协调器唯一持有。 |
| 覆盖率 | PASS | 全前端行95.11%、函数85.57%、分支89.81%；13个触及生产模块逐模块行100%，均达到80%门槛，明细如下。V8对Vue源码的行映射不等于完整分支覆盖。 |
| 当前契约回归与依赖方向 | PASS | 全量包含已有表单、Chat、Task、分支、Loop、片段、草稿与history回归。backend、API包装、request/auth/router、共享样式及依赖无差异，无新存储或状态管理框架。产品未上线，旧版兼容和历史数据迁移验收为N/A。 |
| 性能冒烟 | PASS | 最慢单项0.886s，无大于5s单项。布局只测量本地DOM并清理observer/监听，不请求模型/子流详情，不自动读取审计；摘要为纯展示投影。满足画布CSS尺寸指标；未进行真实后端、上游或生产负载测试，不声明生产SLO。 |

本地ignored `evidence/spec-07/` 保存 `commands.jsonl`、`accepted-full/types/build.log`、`results-accepted.json`、`coverage-accepted/`、`slow-tests-accepted.json`、`accepted-snapshot.json`、`accepted-scope.json`、`final-review.md`、`browser/`及唯一`progress.md`，不纳入Git。原验收快照记录396份指纹；本次`focus-fix/snapshot.json`记录397份源/测试/配置/依赖SHA256、源码`7ea2912c`、Node v25.6.1、npm11.9.0。本次命令/覆盖/浏览器/针对性复核及资源清理记录在`focus-fix/`，失败复验原始证据在`reverification-20261018/`；文档收口不改变受验源码快照。

## 原任务与验收映射

| 原条目 | 要求与实现/测试 | 证据 | 状态/后续 |
|---|---|---|---|
| UI07-A/B、T07-01、验收1/6 | Designer/Actions保留手动保存、预检、Task/Chat、发布及版本；原属性/IO/Secrets/导入导出进入高级菜单。JSON错误原文由父持有，关闭重开不清invalid，Teleport capture继续使debug/snippet失效；保存失败同时保留未保存提示。 | workspace-actions、publish-v2、designer-save及原表单/编排测试；json-checks、save-reload、dialog-checks、review-focus/history-green | PASS；业务表单与执行继续原modal，08–10接入另行实施。 |
| UI07-A/B、T07-02/03、验收2/5 | Workspace只管理尺寸/开关，右380px、范围320–480；以实际父区和最小画布限制resize，空间不足覆盖。底默认收起，狭小视口互斥覆盖，独立滚动；v-show/inert保留业务实例，关闭与延迟focus清理完整。 | workspace-layout、workflow-workspace、layout/workspace-cross-path；matrix、resize-checks、focus-and-menus、run-checks | PASS；宿主变化不写DSL、dirty、history或storage，不自动fit。 |
| UI07-C、T07-04/05、验收2/3/4 | nodePresentation按文档提供白名单摘要；HTTP只显示method和origin，隐藏userinfo及完整path/query/hash；Python不显示代码。普通节点220px，Loop保留实测包围区域，开始/真实output/END分别展示；左右匿名handle不改变边身份、条件和顺序。 | node-presentation、workflow-node-presentation、canvas/real-flow、instance-labels、topology；cross-theme-interactions、save-reload、adjacent-add-matrix | PASS；未知类型不给原始config摘要，不恢复旧DSL。 |
| UI07-C/D、T07-06、验收3/4 | 卡片显示失败/运行中/成功等聚合，失败后成功不会覆盖失败；完整run/execution/iteration/子流身份保留在原Overlay。Actions及Overlay在折叠间实例不变，live继续接收；仅换工作流才废弃旧审计。 | node-presentation、instance-labels、run-overlay、workspace-cross-path；Task合成SSE、run-checks、run-instances截图 | PASS；底宿主只在已有run身份时可用，不提前抽取09A控制器。 |
| UI07-D、T07-01–06、验收1–6 | 四任务局部门禁、安装版VueFlow联调、实际鼠标/键盘浏览器、全量覆盖、类型/构建、一次整段独立复核及集中修复。 | task1–4日志、accepted-full/type/build、final-review、396文件指纹及browser矩阵 | PASS；OS输入法及鼠标持续按住修饰键的人工手测边界见下文。 |

## 实际尺寸与浏览器行为

自建loopback合成API和Vite，另以生产构建预览排除HMR影响；没有连接真实后端、设备、LLM或数据库。两主题各检查1440×900、1280×800、1920×1080、768×900、390×844，共10组。默认侧栏200px、右宿主380px、底部收起时：

| 视口 | 实际画布CSS宽×高 | 右宿主/侧栏 |
|---|---:|---|
| 1440×900 | 860×761 | 右380，侧栏200 |
| 1280×800 | 700×661 | 右380，侧栏200 |
| 1920×1080 | 1340×941 | 右380，侧栏200 |
| 768×900 | 768×723.5 | 右覆盖380，侧栏收起 |
| 390×844 | 390×609 | 右覆盖380，侧栏收起；不要求手机全功能编排 |

1440右resize上限480时画布760、下限320时画布920；底部最大展开保留240px画布。768×600底部覆盖时画布768×423.5、右区互斥隐藏，Escape回到可见底部入口。Controls为28px按钮，和MiniMap分居两侧；矩阵没有全页横向溢出。面板/主题开合保持viewport transform与已保存状态；用户显式缩放、平移、适应画布及原添加定位另按既有行为执行。

双主题1440/768实际拖拽节点、左右handle连接及一次撤销均保持旧坐标；Loop整体位移、成员拖出预览取消/确认/一次undo、两节点两条件边片段导出→准备→加入→一次undo、节点旁添加取消/确认配置/一次undo分别通过4组。已有条件分支的来源不自动增加无条件边。额外保存失败重试、条件分支重排保存与reload保留坐标/顺序。浏览器服务只模拟前端输入输出，不以这些响应证明后端校验正确。

Control/Command+Enter真实键盘多选在2主题×2宽度×2修饰键共8组从空选区得到http、llm两个节点，不弹配置。单独给鼠标click传modifier flags未能证明持续按键状态，不能冒称鼠标人工多选通过。高级JSON原生文本undo通过；composition事件和原生文本优先由自动回归覆盖，**未进行OS输入法人工操作**。

问题修复证据：初始Controls缺失尺寸/名称、关闭覆盖区恢复隐藏焦点、窄屏菜单超出视口、Loop成功标记及保存失败状态均有RED/修复记录。JSON关闭焦点最初测试未实际移入编辑器而误通过，纠正测试后有效RED→GREEN，失败记录保留。开发页HMR/重载曾出现VueFlow尺寸警告，登录卸载曾有既有ElForm宽度警告；生产构建工作台独立reload警告/错误为零。预期合成保存500单列，不称所有历史日志为空。

## 逐模块覆盖

| 模块 | 行 | 函数 | 分支 |
|---|---:|---:|---:|
| WorkflowActionsV2.vue | 100% | 80.00% | 92.04% |
| WorkflowAdvancedJsonDialog.vue | 100% | 83.33% | 100% |
| WorkflowDesignerView.vue | 100% | 88.37% | 87.62% |
| WorkflowWorkspace.vue | 100% | 80.00% | 91.54% |
| WorkflowCanvas.vue | 100% | 92.59% | 90.30% |
| WorkflowNode.vue | 100% | 100% | 71.42% |
| LoopContainerNode.vue | 100% | 100% | 81.25% |
| PseudoIoNode.vue | 100% | 100% | 100% |
| EndNode.vue | 100% | 100% | 100% |
| nodePresentation.ts | 100% | 100% | 95.16% |
| workspaceLayout.ts | 100% | 100% | 100% |
| editorFocus.ts | 100% | 100% | 100% |
| useWorkflowEditorShortcuts.ts | 100% | 100% | 93.10% |

原交付阶段首次全量1822通过/3失败，暴露保存失败标签丢失可见未保存提示；修复后1833项通过。整段复核两项补修后该阶段1835项通过；初次失败、中间快照和最终受验结果分别保存，不互相覆盖。既有测试中六处读取常驻JSON的夹具改为观察真实协调器，原文档、边顺序和undo断言保留；实际JSON输入测试显式打开新入口。

## 独立复核、裁决与交付

一次fresh-context整段复核覆盖`4784adc7..2440acdf`及五项Review Focus，0 Critical、2 Important、0 Minor。只做一次集中修复，提交`2d7a434c`，没有再次整段复核：

1. 高级菜单原冒泡handler在弹窗打开后抢走焦点；改为capture阶段先关闭菜单并建立稳定返回点，再由原命令打开弹窗。新增回归有效RED→GREEN，12组实际EP弹窗检查初始focus、8次Tab、带节点选区Delete不触发背景删除、Escape关闭和返回入口全部通过。
2. 版本历史原只能Escape关闭，重复点击仍请求第一页；改为重复点击切换，加载中可关闭，关闭不请求、迟到响应不重开。新增回归有效RED→GREEN，4组实际鼠标关闭通过；既有历史安全错误断言保留，按新交互先关闭再重开。

全部工程/Declined裁决与代价：

- 拓扑继续由原Canvas计算，仅Teleport到可选展示目标，菜单采用局部原生details；不复制编排规则或新增窗口系统。代价：展示目标失配会错放拓扑，已由真实VueFlow/浏览器覆盖。
- 08–10内容与09A运行控制器按用户阶段边界后续接入，当前沿用配置/调试/执行modal和实例区。代价：后续规格仍需实施。
- 排除旧DSL、旧伪输出兼容和历史坐标迁移，服从产品未上线的单一当前契约。代价：旧开发夹具需要使用当前格式。
- 真实后端、LLM、DB执行与生产负载不属于本轮前端验证。代价：实际部署环境仍需隔离集成验收。
- OS输入法与鼠标持续按修饰键未记人工PASS；原生文本undo、composition回归及8组真实修饰键键盘多选已验证。代价：OS特有输入法/鼠标组合仍有人工验证边界。

无未解决Critical/Important，无延期Minor。验收命令、任务映射、裁决、复核包与截图先保存到本地evidence，再清理本计划scratch及自建测试资源。保持当前本地分支，未推送、合并或部署。

## 2026-10-18 复验失败与本次修复

上述原交付验收截至源码`2d7a434c`、文档`95349077`。随后fresh复验全量1835项及类型/构建通过，但两项新诊断有效失败：属性弹窗打开时，右区1440→768或底区900→550进入覆盖模式，宿主的异步focus抢走弹窗焦点；带画布选区按Delete会打开背景删除确认。因此当次总体为**FAIL（1项Major/P2）**，此前通过结论不能覆盖该失败。原日志、截图和未改动的诊断用例保留在`reverification-20261018/`。

用户授权“修复”后提交`7ea2912c`：共享可见弹窗判定排除hidden/aria-hidden/inert/display:none/visibility:hidden宿主；右/底覆盖切换在捕获焦点及nextTick后均尊重弹窗焦点。Designer全局Delete/Backspace同时尊重可见弹窗、composition事件及会话状态，返回时不阻止原生文本编辑。现有快捷键composable签名、HTTP契约与文档owner保持。

| 原条目 | 本次检查与证据（本地focus-fix/） | 状态 |
|---|---|---|
| T07-02/03、验收5/6 | 右/底缩放及迟到弹窗focus回归有效RED；原两项诊断未经修改重跑2项通过。两主题×两种覆盖切换×属性/Secrets/高级JSON共12组生产构建浏览器检查，焦点/字段值保持、Tab留在弹窗、Delete无背景确认。`red.log`、`probe-green.log`、`browser/resize-modal-matrix.json`。 | PASS |
| T07-01、验收1/6 | Delete/Backspace可见弹窗及两种IME信号回归；隐藏/inert弹窗不冻结正常宿主。定向46项/5文件通过；真实弹窗关闭后画布删除确认正常，已取消。`focused.log`、`browser/accepted-state.json`。 | PASS |
| UI07-D、验收1–6 | 全量1847/197、类型及构建重新执行通过，13个生产模块行100%；原布局/编排矩阵引用原交付证据，本次无模板/CSS/DSL/API变更。`full.log`、`types.log`、`build.log`、`coverage/`及397份指纹。 | PASS |

本次新增回归先7失败/15通过，再GREEN；inactive弹窗场景补齐后定向46项通过。针对`95349077..7ea2912c`完成一次独立修复复核，无可执行遗留问题，未重复原整段复核；记录在`focus-fix/review.md`，评审者未独立重跑父会话命令。浏览器当前console为`[]`；测试夹具原生Delete曾清空被选中的合成名称，该测试页已丢弃并以干净夹具完成最终矩阵，未将该初次探测计作保存状态通过。原始探测及测试工具修正记录保留。

当前总体恢复**PASS**，无未解决Critical/Major/Important或延期Minor。OS输入法人工验证、真实后端及生产负载边界仍如上。自建服务已按PID/命令/端口确认后停止，端口关闭，自建标签页关闭，原主题/视口恢复；详见`focus-fix/cleanup.json`。evidence继续仅本地保留并Git忽略。
