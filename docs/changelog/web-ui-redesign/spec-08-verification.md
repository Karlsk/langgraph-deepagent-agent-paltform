# Spec08 节点、边与属性设置停靠验证报告

2026-10-18，**PASS：范围内必需项通过**。基准为[Spec08](spec-08-inspector-dock.md)、[四任务实施计划](../../superpowers/plans/2026-10-18-web-ui-redesign-spec-08.md)、共同规则、前置 workflow-config 01–04、Web03/07 和 AGENTS.md。受验源码 `3898f0db..bc70cdbe`，当前本地 `workflow-reimp`，无 worktree。用户已确认具体计划及条件边明确应用处置；09A、09–11继续待实施。

## 七维结果

| 维度 | 状态 | 证据与适用范围 |
|---|---|---|
| 编译与静态检查 | PASS | `npm --prefix agent-web run type-check` exit0 / 4.12s，随后 `run build` exit0 / 7.08s（Vite5.54s）。没有前端 lint 脚本；无 Python 生产改动，compileall/ruff/pyright 为 N/A。既有大于500kB分块警告保留。 |
| 单元与组件集成 | PASS | 修复后全量 **1875项 / 200文件**，零失败，命令69.62s；同次生成 V8 覆盖率和耗时。Node TCP/fetch guard 隔离真实网络、LLM、数据库；真实协调器及已安装 Vue Flow 覆盖交叉路径。 |
| 功能 | PASS | UI08-A–D、T08-01–06与六项验收均有实现、回归和适用浏览器证据，映射如下。 |
| 接口契约 | PASS | backend、HTTP/API/DTO、request/auth/router、依赖及存储无变更。专用字段、consumer、原子文档操作和运行接口沿原契约；新控制器只管展示。 |
| 覆盖率 | PASS | 全前端行95.16%、函数85.83%、分支89.77%；11个存续生产模块逐模块行100%，均达到80%门槛。V8 Vue源码行映射不等于全分支覆盖，明细如下。 |
| 当前契约回归与依赖 | PASS | 全量包含原草稿、引用、参数、Loop、边顺序、output、history、Task/Chat与debug回归。没有第二份可提交DSL、旧版适配或后续运行控制器。产品未上线，历史版本兼容与数据迁移为N/A。 |
| 性能冒烟 | PASS | 最慢单项1.250s，无大于5s项。宿主测量仅本地DOM，隐藏不自动prepare/execute或读取审计。实际画布尺寸达既有指标；没有生产后端负载测试，不声明生产SLO。 |

唯一账本及原始日志仅本地 ignored `evidence/spec-08/`：`commands.jsonl`、`final-full/types/build.log`、`results-final.json`、`coverage-final/`、`metrics-final.json`、`slow-tests-final.json`、`final-snapshot.json`、`final-review.md`、`repair-review.md`、`execution-archive/`、`browser/`。最终402份源/测试/配置/依赖SHA256与源码提交匹配，Node v25.6.1、npm11.9.0；文档收口不改变源码快照。新克隆没有这些本地证据，本报告保留可交付结论与裁决。

## 原条目与验收映射

| 原条目 | 实现及测试/检查位置 | 证据 | 状态与后续 |
|---|---|---|---|
| UI08-A/B、T08-01、验收1 | Designer、useWorkflowInspector和Workspace接节点/边/开始输入/output/显式属性，标题沿正式labels；空白不打开属性。NodeConfigPanel复用原表单，稳定key在高级信息、删除进更多。 | inspector-dock/cross-path、node-config-panel、真实Flow及14组表单实测 | PASS；没有所选历史运行空tab。 |
| UI08-A/B、T08-02、验收1/4/6 | 原LLM/HTTP/Python/子流/output、ReAct/Loop表单保持参数、模型、消息、引用和未知高级值语义；局部380px布局复用控件。 | 原表单/契约/branches/Loop/history全量回归，forms-golden-matrix、消息/引用/下拉实测 | PASS；不重做专用控件平台。 |
| UI08-A/B、T08-03、验收2/4 | 单一协调器持有DSL，页面key/path原文草稿保持；切换先处理无效文本，放弃只清owner。边保留单条待应用草稿，显式应用/继续/放弃，失败不清输入；隐藏保留登记。 | field-drafts、condition-edge-panel、inspector-dock/cross-path；edge-switch-dark、repair-browser | PASS；隐藏边遇阻先显示原owner，真正过期草稿仍拒绝应用。 |
| UI08-C、T08-04、验收3 | 设置/debug保持唯一实例，隐藏或切属性保留有效样例及同一请求；节点/定义改变和明确停止接收沿原hash/revision失效。 | inspector-debug、p6-node-debug-cross-path、node-debug-panel；debug-hide-dark/debug-stop-light | PASS；隐藏不停止、停止接收不等于服务端取消。 |
| UI08-C、T08-05、验收2/5 | 高级节点JSON独立浮层，原文/invalid仍由父持有；全文JSON原三方合并和history保持。issue打开正确目标/设置tab/details，按owner定位可见字段，异步后再验token。 | inspector-debug/dock、snippet/advanced-json回归；resize-focus-matrix、long-schema双主题 | PASS；同名节点沿正式labels消歧。 |
| UI08-A/D、T08-06、验收3/6 | ×、Escape、入口、覆盖互斥走同一守卫，v-show/inert保留组件。决定焦点可见、取消返回可见来源；resize不抢已有面板输入或前景modal焦点。 | workflow-workspace、inspector-cross-path；8组layout、6组resize-focus、2组Secrets、2组bottom-guard、双主题repair | PASS；长表单错误仍可修复。 |
| UI08-D、验收1–6 | 四任务局部RED/GREEN、全量/类型/构建、一次整段独立复核、一次集中修复和修复范围复核；任务文档及导航收口。 | task1–4、review-red/green-2、final-*、两份review及指纹 | PASS；无未解决Critical/Important/Major或延期Minor。 |

## 实际浏览器与尺寸

只用自建 `127.0.0.1` 合成API与生产构建预览；没有连接真实后端、设备、模型或数据库。双主题各测四视口，共8组，默认右侧380px：

| 视口 | 画布CSS宽×高 | 宿主 |
|---|---:|---|
| 1440×900 | 860×761 | 侧栏200、右380 |
| 1280×800 | 700×661 | 侧栏200、右380 |
| 1920×1080 | 1340×941 | 侧栏200、右380 |
| 768×900 | 768×723.5 | 侧栏收起、右覆盖380 |

双主题真实键盘resize至320与480，均无全页横向溢出。14组原表单可达/无溢出，黄金配置通过原保存/reload路径，最后恢复合成fixture：除version7→14外JSON语义零差异；30.0→30等仅数值表示变化，初始类型严格比较的4条诊断保留，没有冒称业务差异。表单切换前通过原change处理器提交有效输入，不用脚本修改应用内部状态。

真实模型/子流下拉、两行消息排序、光标插入input.query、原生文本undo和长嵌套object schema错误恢复均有记录。双主题长字段错默认值后关闭，Continue聚焦且owner为`$workflow/inputs/1/default`、无全页溢出。原生逐字符输入的undo删除最后一个字符，属于原生分组；没有把它误报为整个输入块撤销失败。**组合事件由自动测试覆盖，OS输入法人工候选窗未验证**，不冒称该项人工PASS。

6组双主题设置/节点JSON/全文JSON的1440→768焦点检查、2组Secrets嵌套Tab与Escape、2组768×550右/底互斥草稿守卫通过。运行中隐藏→属性→同LLM保留样例及同一结果，fake只有一次prepare/execute；另实测执行中明确停止接收，迟到响应不回写。原Task入口使用已保存v14，得到offline-run/offline-result；fake只证明前端请求和展示路径，不能证明后端执行正确。原编排/Loop/分支顺序及原子undo由当前全量联调继续验证，未修改Canvas/编排算法的鼠标行为可引用Spec07同源码证据。

修复后双主题实际隐藏边→节点均显示原owner与聚焦Continue，继续/放弃/应用路径可完成；属性max_cycles改23→重选未改过的边→新label可应用，原撤销恢复已保存状态。深色长schema额外操作也经原undo恢复，无测试正文残留。最终截图`accepted-light/dark.png`；最终构建期间没有新的console警告/错误。历史记录保留一条旧构建`index-B31...`、03:35:55的ElForm宽度0警告，不能称整个历史日志为空。

## 逐模块覆盖

| 模块 | 行 | 函数 | 分支 |
|---|---:|---:|---:|
| useWorkflowInspector.ts | 100% | 100% | 94.11% |
| NodeAdvancedJsonDialog.vue | 100% | 66.66% | 100% |
| WorkflowDesignerView.vue | 100% | 89.36% | 87.45% |
| WorkflowWorkspace.vue | 100% | 85% | 91.33% |
| ConditionEdgePanel.vue | 100% | 100% | 100% |
| ConditionTreeEditor.vue | 100% | 84.61% | 92.3% |
| FieldDefEditor.vue | 100% | 88.88% | 92.03% |
| NodeConfigPanel.vue | 100% | 88.88% | 95.83% |
| NodeDebugPanel.vue | 100% | 100% | 92.5% |
| WorkflowIoPanel.vue | 100% | 87.5% | 100% |
| WorkflowMetaPanelV2.vue | 100% | 61.11% | 94.93% |

## 复核、修复和裁决

一次fresh-context整段复核覆盖`3898f0db..4ec0fae3`及计划五项Review Focus：0 Critical、2 Important/P2、1 Minor/P3；三项均采纳，在`bc70cdbe`一次集中修复，后续仅复核`4ec0fae3..bc70cdbe`，无可执行遗留问题。评审者新跑相关30项/5文件及两个内存探针，完整1875项与浏览器由主会话执行，未将评审者阅日志说成独立重跑全量。

1. 隐藏待应用边后切换产生不可见决定：现在先显示原owner，再等待明确处置，不先安装目标或写文档；独占覆盖同步隐藏底宿主。
2. 空闲边实例持有旧revision而拒绝新编辑：仅无pending/invalid时同步edge、baseline和revision；真实旧草稿仍保留输入并拒绝过期应用。
3. 待应用边显示已保存：纳入展示阻断，DSL dirty/history保持原值。

新增6项回归先有效RED（6失败/10通过），集中修复后相关47项/5文件通过，再跑最终全量。初次GREEN的两处`toBe`使用非对称matcher属于测试断言API错误，改`toEqual`后通过，失败日志保留。浏览器先发现长表单决定在视口下方、resize抢面板内焦点，均有有效RED和修复前后截图/矩阵。早期测试URL、SVG曲线点击点、折叠区和EP过渡等待的工具错误单列，未当成产品通过或产品缺陷。

完整范围裁决及代价：

- 页面原文草稿仍按owner持有，不另存可提交文档；有效change-only文本切换前走原处理器。代价是隐藏草稿仍可能阻断保存，必须可见定位/明确放弃。
- 边保持显式应用；真正过期revision不能写到重排后的另一声明。代价是旧修改需明确放弃后重新编辑，不自动猜测合并。
- 四个无其他生产调用的普通dialog删除，业务断言迁入Panel/Designer测试，不留re-export壳。高级JSON、Secrets及导入仍用真实浮层。
- 未接受新增09A/09运行控制器、持久化/恢复或服务端强取消；这些属于后续规格。代价是本轮只交付临时debug与现有Task流程。
- 无后端或历史数据兼容改造；真实模型/工具/数据库和生产负载不适用本次前端验收，实际部署仍需隔离集成验证。
- OS候选窗人工验证未进行，合成composition与原生文本优先测试不冒充OS输入法；该平台特有路径仍有人工验证边界。
- 构建分包警告/无实际故障的文件组织建议不追加本轮重构，没有拒绝或延期任何实际发现的缺陷。

命令输出、任务映射、裁决、评审包及指纹在清理前归档到本地evidence；仅清本计划scratch、自建标签页和核对后的两个loopback服务。原主题light及视口恢复，evidence和用户数据保留。保持当前本地分支，未推送、合并或部署。
