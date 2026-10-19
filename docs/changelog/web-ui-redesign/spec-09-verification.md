# Spec09 试运行与结果追踪停靠验证报告

最新状态：2026-10-19联合复验发现的两项Major已修复并通过[补修验收](#2026-10-19-联合复验补修)。下方原阶段统计保留其时间边界。

2026-10-18—19，**PASS：范围内必需项通过**。基准为[Spec09](spec-09-run-dock.md)、[四任务计划](../../superpowers/plans/2026-10-18-web-ui-redesign-spec-09.md)、共同规则、前置[09A验收](spec-09a-verification.md)及Spec08和AGENTS.md。09A在6567cbf3关闭后才实施09；受验09源码`6567cbf3..35b5712a`，本地workflow-reimp、无worktree。用户确认两份计划、主体进设置/状态标记进实例/多轮明确选择。

## 七维结果

| 维度 | 状态 | 证据及范围 |
|---|---|---|
| 编译与静态检查 | PASS | 最终type-check exit0/4.31s，build exit0/9.79s（Vite7.50s）。无前端lint脚本；未改Python，compileall/ruff/pyright为N/A。既有>500kB分包警告保留。 |
| 单元及组件集成 | PASS | 最终**1927项/205文件**，零失败，命令72.25s，同次生成覆盖率/JSON耗时。Node TCP/fetch guard隔离真实网络、LLM、DB；真实协调器/已安装Flow参与交叉路径。 |
| 功能 | PASS | T09-01–06、UI09-A–D、验收1–6逐项映射如下；没有引入10/11变量/费用平台。 |
| 接口契约 | PASS | 09A控制器直接复用。新增audit/controller、RunInstanceKey、纯Panel/Overlay与run inspector目标均为局部接口；getWorkflowRun仅可选signal透传。后端、wire/body、request/auth/router、存储tuple和依赖未改。 |
| 覆盖率 | PASS | 总行95.18%、函数85.42%、分支90%；13个触及生产模块行均100%，达到逐模块80%门槛。Vue行映射不等于每函数/分支覆盖，下表保留差异。 |
| 当前契约回归/依赖 | PASS | 原输入/发布/pin/Task恢复/草稿/引用/Loop/边/history/debug/片段全量回归。审计源不依赖视图，Overlay无请求副本；无YAML解释器/DSL回填/自动保存。产品未上线，历史迁移及旧版兼容N/A。 |
| 性能冒烟 | PASS | 最慢单项1.195s，无>5s；按run读取缓存/请求合并，非逐节点请求。稳定尺寸和无横向溢出通过；没有生产负载SLO声明。 |

## 原任务与验收映射

| 原条目 | 实现和测试/检查位置 | 证据 | 状态与边界 |
|---|---|---|---|
| UI09-A/B、T09-01/02、验收1/3/6 | Designer、Actions、TaskRunPanel和TaskRunView消费唯一09A controller。Task入口先原inspector守卫再open，dirty已有任务可读而execute仍blocked；列表仍独立wrapper，chat仍App pin。 | task-run-panel、task-controller-cross-path、workspace-actions、execute/publish；hide-edit-stop-resume、list-final、chat-pin-final | PASS；零自动PUT/执行，不执行未保存整图。 |
| UI09-A/B、T09-03、验收2/3 | ×/Escape/换设置仅隐藏，stop/离页按09A清理；业务输出与deliveryStatus分别展示。 | 原controller/cursor全量；gap-failed-light、leave-list-restore、three-versions | PASS；恢复只授权GET，不声称服务端取消或GET版本锁定。 |
| UI09-B、T09-04、验收2/6 | 结果/详情/追踪保留同一输入和实例。输出标来源任务事件/授权审计；根审计也能独立供结果，SSE交付仍未确认。实例耗时不回退运行总耗时；错误原文和状态可见，0与缺失区分。 | panel/trace、review-red/green2、reviewer-repro-green；audit-tokens、repair-instance-details | PASS；不估算tokens/费用，不解析秘密样本。 |
| UI09-C、T09-05、验收4 | useWorkflowRunAudit按workflow/run/generation/request abort；完成态缓存，运行中显式刷新；失败子流可重试，tree独立可见。完整RunInstanceKey选择同步所选run；实时与audit分来源列出。 | audit、trace、overlay、selection跨路径；two-live-instances、nested-identity、repair-selection | PASS；相同node_key/轮次/attempt/子流不会最后值覆盖，旧GET不替换新选择。 |
| UI09-C、T09-06、验收5 | verifiedCanvasKey要求实际根版本与GET来源一致、root/父链完整、来源/current节点内容一致（未知字段参与、布局独立）；状态按钮nodrag/nopan并隔离鼠标/键盘，主体仍设置。 | run-identity、Canvas/Node/Loop及真实Flow；three-versions、unmatched-audit、same-version-edit、keyboard-status | PASS；无法核对则审计可读、定位disabled、无徽标/错误高亮。 |
| UI09-D、验收1–6 | 局部RED/GREEN、当前全量/类型/构建、一次独立整段review、集中修复、浏览器和文档闭环。 | commands、tests-final、coverage-final、metrics-final、final-review、final-snapshot、execution-archive | PASS；无遗留Critical/Important/Major或延期Minor，10/11待实施。 |

## 真实浏览器

仅自有loopback fake63014和production preview5379，所有身份/数据合成，没有真实后端、数据库、设备或模型调用。最终双主题各四尺寸共8组：

| 视口 | 画布CSS宽×高 | 右宿主 |
|---|---|---|
| 1440×900 | 860×761 | 380px |
| 1280×800 | 700×661 | 380px |
| 1920×1080 | 1340×941 | 380px |
| 768×900 | 768×723.5 | 380px覆盖 |

8组均无全页横向溢出，所选audit run/id保持不变。约9KB JSON在380px可读/滚动；原生Tab从输入进入运行按钮，键盘宽度380→348→380，768×550焦点仍在原输入。状态按钮Enter打开运行而非设置，节点坐标/dirty不变；同版本编辑节点名使旧徽标和高亮消失，已有审计仍可查看，undo恢复。

暗/浅主题均操作，明确记录：隐藏→实际编辑→返回同task/input→stop/resume、gap补读、业务输出后failed done、GETv7/实际v8，再reload来源v8/实际v9而当前v7三版本并列。未核对审计可读、定位按钮均disabled。两轮live、两轮audit（attempt1/2）、子/孙run同audit id3保留run链，核对后定位根sub调用节点。tokens0与未记录分别显示。

修复前浏览器复现“所选root/1而trace child”，修复后child pending时tree仍可见，返回root实例后trace为root，迟到不替换。缺失实例耗时显示未记录，已有失败原文可读。运行中audit刷新和503重试由当前unit/组件及7个诊断验证，未把fake浏览器的固定审计终态当成这两项额外浏览器证明。

active离页后列表授权恢复原run，列表新运行/关闭/重开同tuple，说明准确。Chat当前定义v9通过App pinv3创建session，仅POST `{agent_app_id:91,name:"Offline chat pin"}`，导航`/chat/offline-session`；无chat task执行请求或真实消息发送。fake Chat最初误复制task inputs，修正为空后重启自有API再复验；阶段1资源PID59214、阶段2PID65125分别归档。重启后的合成task编号从1重新起，报告按资源阶段/请求原文区分，不冒充跨进程唯一真实run。

总计9次显式合成Task POST、7次updates GET、0 PUT、1次pin session POST；另2次POST validate仅预检。Chat会话页有1条fake未实现`GET /messages`的404 console，属于会话历史fixture范围，pin创建与导航已验证；不声称全历史console为空或已验真实chat执行。OS输入法候选窗及辅助阅读器人工测试未执行，已有composition自动回归不冒充OS人工PASS。

初始一次768采样赶在ResizeObserver更新前，诊断matrix保留，最终accepted-layouts等待overlay类切换后8组稳定。立即主题切换的浅色截图含旧合成层，未作为最终截图；重新读取UI并截图`accepted-light-final.png`已视觉核对。SVG path点击被label拦截，后一次label调用和诊断工具超时，reset CUA后重连同tab，界面已进入条件边；随后真实pending边切Task，Continue聚焦且原文保留，明确放弃再进入同任务。没有把工具超时冒充产品缺陷或通过。

最终light/default viewport恢复，关闭自建tab76；核对端口/PID后只通过各自PTY停止两阶段fake与preview59269。无监听残留，evidence/用户数据保留。最终截图浅色`accepted-light-final.png`、深色`accepted-dark.png`；没有发布站点或PR。

## 逐模块覆盖

| 模块 | 行 | 函数 | 分支 |
|---|---|---|---|
| api/workflow.ts | 100% | 100% | 89.18% |
| composables/useWorkflowInspector.ts | 100% | 100% | 94.11% |
| composables/useWorkflowRunAudit.ts | 100% | 100% | 89.88% |
| views/workflow/WorkflowActionsV2.vue | 100% | 68.42% | 92.3% |
| views/workflow/WorkflowDesignerView.vue | 100% | 88.73% | 87.26% |
| views/workflow/canvas/LoopContainerNode.vue | 100% | 100% | 72.22% |
| views/workflow/canvas/WorkflowCanvas.vue | 100% | 89.28% | 90.39% |
| views/workflow/canvas/WorkflowNode.vue | 100% | 100% | 76% |
| views/workflow/canvas/WorkflowRunOverlay.vue | 100% | 100% | 92.59% |
| views/workflow/panel/TaskRunPanel.vue | 100% | 42.85% | 94.25% |
| views/workflow/panel/TaskRunView.vue | 100% | 60% | 100% |
| views/workflow/panel/WorkflowRunTracePanel.vue | 100% | 78.57% | 82.35% |
| workflow/runIdentity.ts | 100% | 100% | 96.15% |

## 独立复核与一次集中修复

fresh-context reviewer审阅6567cbf3..47262b02的24文件及相关调用。独立51项/7文件通过，7个隔离诊断失败对应6 Important/P2、0 Critical/Minor；主会话浏览器也复现跨run错配。全部6项采纳，一次集中修复35b5712a：运行中审计允许显式刷新；完成态可缓存；树独立于详情loading/error且可重试；选实例同步所选run并abort旧读；根审计结果标来源；缺耗时不冒用run总耗时，失败状态和原文可达。

主会话新增5项有效RED（5失败/24通过），覆盖组合场景；保留reviewer七项原诊断，修复后同七项全部GREEN。第一次GREEN有1失败是retry mock把child工作流返回为rich，被新身份检查正确拒绝；修正fixture实际workflow后51项/6文件PASS，再跑最终全量。依inline规则没有再派同范围review或修复review；既有独立失败诊断、正式回归及完整绿套件共同验证修复，无延期Minor。

首次全量1917通过/5失败：原跨路径测试依赖被取消的designer dialog或手工Actions.live/Overlay.loaded，且audit mock缺正式身份。迁入真实页面controller/RunPanel，保留history/viewport/loop/完整实例断言，22项/4文件PASS，7cd22e0e仅改测试。没有删真实行为门槛或把首次失败隐藏。

## 裁决、Declined与代价（完整）

- 无YAML解析器，按来源定义/实际版本/节点完整内容核对；代价没有证据的旧运行仅审计，不按名称猜定位。
- 已有Task dirty仍能查看/停止，新execute继续blocked；代价已保存输入/运行与当前草稿并列，必须标版本来源（09A已裁决）。
- 同一可变进度账本移交09身份，09A ledger冻结归档、原complete行加09A前缀；代价旧阶段从归档恢复，避免09任务编号被误判完成。
- 新cross-path行为更新原09A harness，未复制两份同内容run-dock/selection文件；代价测试文件名不涵盖全部现有用例语义，报告按实际位置映射。
- 原Overlay竞态/卸载/错误/版本检查移入唯一audit owner测试，Overlay只测展示/委托/身份；代价未来宿主变更需同时查看owner与view测试。
- 09A已验收SSE/恢复仅检查本增量集成，不重复整段review；代价沿用09A已固定证据，当前全量仍包含原恢复用例。
- 服务端取消/版本锁定/幂等/授权后端不扩范围；代价没有这些新增保证，原wire保留。
- 历史DSL/迁移/审计回填不做；代价开发fixture使用当前schema2，审计不变编辑文档。
- live与audit无正式关联时分来源计数；代价同一物理调用可能出现两行，避免无证据覆盖。
- hide/tab不自动读审计；代价需要显式读取，控制器仍持续原任务接收。
- Task4文档/覆盖率在集中修复后关闭，未将中间未勾状态当产品遗漏；代价阶段完成等待最终快照，未重复审批。
- 浏览器/IME/生产性能reviewer未独立操作；主会话负责browser，OS候选窗/辅助阅读器/真实负载保留人工或隔离集成边界；代价不声明这些未测项通过。
- 新临时审计GET取消目标后不缓存其迟到结果，完成态缓存可复用；代价被取消的未完成详情再次选中会重新读取，保证旧错误/401隔离。

本地ignored evidence/spec-09保存命令真实退出码、全部失败、coverage/JSON耗时、评审原诊断与裁决、浏览器请求/截图及413份源码/测试/配置/依赖SHA256（v25.6.1、npm11.9.0）。新克隆不包含这些原始文件；本报告可读结论保留。09A在前置提交已独立收口；两阶段均只本地commit，未push/merge/deploy。

## 2026-10-19 联合复验补修

PASS。本次为`998c8ec4`之后的本地工作区补修，源码摘要保存在ignored `evidence/spec-09-joint-fix-2026-10-19/source-snapshot.json`；仅改TaskRunPanel、TaskRunView和组件回归测试。初次联合复验的3个诊断失败及旧1927项通过记录保存在`evidence/spec-09-joint-recheck-2026-10-19/`，不以原覆盖率替代本次状态组合验证。

| 原条目 | 修复与检查 | 证据与状态 |
|---|---|---|
| T09-04/05，验收4 | 任务事件结果回退必须同时匹配所选run、根run及结果run；子运行加载中/失败显示未记录，返回根运行正常显示其记录。 | 正式回归loading/failed两项RED→GREEN；浏览器真实点击child，3秒加载及合成503后均无根输出/耗时。PASS。 |
| T09-01/06、R09-04，验收1/5 | 实际显示版本优先controller证据；缺失时仅取同workflow、同root run的授权审计缓存。TaskRunView通过只读可选prop显示，不回写controller或输入定义；选child v42仍提示root v8，外来run/workflow不能提供版本。 | 空replay恢复→root审计v8、输入v7/当前v9的正式回归；保留输入及pending交付；两项外来身份控制。PASS。 |
| UI09-D，七维门禁 | 原任务/列表/草稿/实例回归；冻结HTTP、storage、request/auth/router及依赖；没有新增后端、自动执行或DSL写入。 | 1932项/205文件，exit0/75.88s；type-check exit0/11.54s，build exit0/8.65s；最慢单项1.077s。PASS；Python与历史迁移为N/A。 |
| 覆盖率与复核 | 同次V8总行95.20%、函数85.42%、分支90.05%；TaskRunPanel行100%/函数42.85%/分支95.23%，TaskRunView行100%/函数60%/分支100%，逐模块行门槛80%达到。 | 一次fresh-context修复范围只读复核，无Critical/Important/Minor；未重复已关闭的整段review。PASS。 |

正式回归先3失败/7通过。第一次GREEN剩1失败：既有测试手工安装root结果却没有rootRunId；补齐生产控制器已有的身份前提，保留原输出、交付失败、零值与tokens断言。相关57项/5文件随后全绿，最终全量1932项通过。原联合复验3个独立诊断也复用验证。

本次浏览器使用自有loopback fake63015与构建preview5380：1440×900、380px面板，浅色child pending/503详情均未记录；reload后的授权空补读先显示未知版本，读取root审计后浅/深主题均显示输入v7/实际v8及当前v7/实际v8差异，输入`keep-after-recovery`保持、无横向溢出。1次显式合成Task POST、1次updates GET、0 PUT；审计不补认SSE交付成功。原8组布局、列表/pin等未改范围沿用上一阶段证据，本轮没有重跑完整浏览器矩阵。413份既有指纹中仅上述2个组件和1个测试改变。

浏览器记录包含预期合成child503、登录后会话列表的fake未实现`GET /apps`提示，以及1条Element Plus表单宽度0警告；不宣称console全空。首个标签页在服务启动前连接失败，后续成功页78完成验收并关闭；主题恢复浅色、视口reset，自建两个服务按核对后的PID关闭。原始截图/请求/命令/失败及复核保存在本地ignored补修目录。真实后端、DB/Redis/LLM负载及OS输入法/辅助阅读器人工边界沿用，不冒充本轮通过。

裁决：实际审计版本作为停靠视图的只读展示输入，避免展示层修改唯一任务控制器；代价是列表继续使用其控制器已有审计路径。独立复核未判断的旧范围沿用有效证据，当前全量和本次浏览器由主会话验收；真实服务与人工边界保留上述限制。两项Major关闭，无延期Minor；10/11仍待实施。
