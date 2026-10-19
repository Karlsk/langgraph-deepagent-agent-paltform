# Spec11 实施与验收记录（2026-10-19）

**结论：代码已交付，整体验收未通过。** UI11-A/B 已完成；UI11-C 仍有 BLOCKED/NOT_RUN，不能关闭整个 Web UI 重设计里程碑。UI11-D 已如实记录本轮交付与限制，没有降低原验收门槛。

基线 `workflow-reimp/8fc73d14`；最终产品代码 `219691f7`，当前本地分支，无 worktree、push、merge 或部署。本报告按 rdp-imp 验收交接和 rdp-verification 七维核对；产品未上线，采用唯一当前 schema2，历史业务兼容验收 N/A。原始日志、截图、覆盖率、源码指纹、失败与复核裁决仅保存在本机 ignored `evidence/spec-11/`，新 clone 不保证存在。

## 1. 已交付实现

| 原条目 | 实现与回归位置（agent-web 下） | 结果 |
|---|---|---|
| T11-01 / UI11-A/B | `src/composables/useWorkflowRuns.ts`、`WorkflowLogsView.vue`；runs、logs、真实 Axios ownership 测试 | PASS：工作流/筛选/页请求代际与 AbortSignal，旧500/401/finally失效；区分初始错误、无记录与筛选无匹配；保留新结果内的原选择 |
| T11-02 / UI11-A/B | `useWorkflowMonitoring.ts`、`WorkflowMonitoringView.vue`、既有 EChartCard 回归 | PASS：7/30天与工作流身份，原样 UTC labels/四列/totals；同目标刷新失败保留本目标结果，切目标清旧数据，主题不重建实例或重请求 |
| T11-03 / UI11-A/B | `src/workflow/apiExamples.ts`、`WorkflowApiView.vue`、纯 shell argv/API view 回归 | PASS：只按正式类型递归占位，BASE_URL/TOKEN不读取真实凭据；字面字段/原型名/编码ID与shell单引号安全；读取与复制反馈隔离，失败保留手动复制 |
| T11-04 / UI11-A/B | `BundleImportExport.vue`、新增 Bundle 8例与 retained routes 3例；原 permission/provider/chat/router 测试 | PASS（实现与自动回归）：保留列表/嵌套模型/预览/确认；目录与文件失败可重试，重选拒绝旧预览/结果，读文件前锁定导入；payload与原 selection 不变 |
| T11-05 | `src/api/workflow.ts` 两个本地可选signal，完整增量 diff 与现有跨路径测试 | PASS：8个生产前端模块；后端、router、认证、通用request与依赖零改动；无新HTTP字段、DSL/pin/执行控制器/历史恢复逻辑 |
| UI11-C | §3 黄金路径、§4 浏览器和性能 | 未完成：原生IME、持续内存/浏览器监听增长等必需项缺实测证据 |
| UI11-D | 本报告、原Spec、目录README、frontend README、获批计划 | PASS：实际完成与未测项同步，不把自动测试数量当全站验收 |

日志筛选切换先撤销旧行和公开选择，私有候选仅在同工作流当前 generation 的成功结果仍含它时恢复；换工作流、明确取消选择均失效。未重写已关闭的审计 owner。监测仍使用服务端 totals.users=2、avg=1.5，未将每日 distinct 相加。Task仍跑当前已保存定义；Chat仍经已发布 App pin；发布只固定快照，SSE补读不代表重新执行。

## 2. 七维验证与独立复核

| 维度 | 命令/核对与真实结果 | 状态 |
|---|---|---|
| 编译 | `npm --prefix agent-web run type-check` exit0，5.51s；`npm --prefix agent-web run build` exit0，13.26s | PASS |
| 单元测试 | 最终一次全量 Vitest + V8 coverage：2009/2009，216文件，exit0，runner82.55s；TCP/fetch guard，零真实网络/LLM/DB | PASS |
| 功能 | T11-01..05实现/测试映射见§1；当前真实浏览器见§3，必需人工场景见§4 | 部分PASS，整体BLOCKED |
| 接口 | 两个 wrapper仅增加可选本地signal；page/pageSize/status/q/start_time/end_time和days映射保持；Bundle仍原bundle+selection；无后端diff | PASS |
| 覆盖 | 总行97.51%、函数85.74%、分支90.20%；8个触及生产模块行均100%（门槛≥80%） | PASS，细项见下表 |
| 既有行为/依赖 | 全量测试含 token/路由/SSE/dirty/pin/输出/片段等门禁；无依赖、request/router/backend改动。未上线产品无历史迁移/兼容层 | PASS；历史兼容N/A |
| 性能 | 同机器/同浏览器、保存的8fc构建与同合成fixture；100节点/默认10卡/150行长对象操作耗时无明显回退；持续heap/浏览器监听未能证明 | 冒烟PASS，完整要求BLOCKED |

无Python改动，Python compileall/ruff/pyright/pytest、`app.main`导入及数据库迁移按本次前端范围 N/A；不为凑七维触发外部初始化。前端无独立lint脚本，token与源码约束沿全量Vitest执行。单项测试无 >5s。构建既有大chunk提示不是新增依赖或运行失败。

| 生产模块 | 行 | 函数 | 分支 |
|---|---:|---:|---:|
| api/workflow.ts | 100% | 100% | 93.18% |
| composables/useWorkflowRuns.ts | 100% | 100% | 100% |
| composables/useWorkflowMonitoring.ts | 100% | 100% | 95.65% |
| workflow/apiExamples.ts | 100% | 100% | 100% |
| views/workflow/WorkflowLogsView.vue | 100% | 93.33% | 85.29% |
| views/workflow/WorkflowMonitoringView.vue | 100% | 66.66% | 100% |
| views/workflow/WorkflowApiView.vue | 100% | 100% | 92.85% |
| views/bundle/BundleImportExport.vue | 100% | 88.88% | 83.63% |

无未覆盖行。未命中的函数包括Bundle两个模板model更新处理器（257/388）、日志下一页模板回调162、监测错误重试模板回调64。未命中分支源行：API包装130/148/237，monitor owner61/92，API页19/48/55/57/75，日志60/66/70/135/148；Bundle105/116/137/176/183/186/192/198/202/220/227/240/242/281/289/308/381/451。V8的Vue模板映射有生成代码归并，100%行不代表所有交互都测完。

仅一次 fresh-context 完整增量复核 `8fc73d14..ea90e181`，1 Important/P2、0 Critical、0 Minor。R11-01复现“过滤仍包含第二条选中run却跳到首行”；正式回归 RED2失败/19通过，集中修复后定向绿色，最终2009项包含同工作流保留、移除回退、交错过滤与换身份失效。修复提交 `219691f7`，无遗留代码阻断项，未重复派完整复核。reviewer明确未判定的IME/heap/黄金路径由本报告逐项裁决，未默认通过。

## 3. 原最终接受矩阵

本轮浏览器只连接自有127.0.0.1合成API与预览，测试用户/配置/审计均为合成数据。fake验证接口返回不等同真实后端编译/模型执行；服务端授权、统计聚合和脱敏正确性不作本轮承诺。自动回归采用当前正式DTO，无旧契约兼容解释。

| 原路径 | 当前证据与边界 | 状态 |
|---|---|---|
| 主题→资源→弹窗→刷新 | 浏览器20次主题、刷新保持，双主题390px资源表单长值与嵌套模型；原主题/表单回归。原生IME及整段菜单键盘焦点未完成 | 部分PASS / NOT_RUN |
| 工作流卡→编排→API/日志/监测 | 实际卡片进入，单侧栏=1；身份v13，dirty修改离开提示取消后保留，撤销后可导航；认证由实际router回归 | PASS |
| LLM/HTTP/Python→output保存运行 | 普通表单分别改prompt/code/url并保存；output仍保留sub引用；v13已保存定义合成Task结果fast；正式输出回归通过 | PASS（合成服务范围） |
| 子流精确pin/Loop/条件→运行 | child v2精确契约、Loop成员/并行信息、truthy边显式应用及undo/redo；保存后的合成Task与运行树。真实服务端拓扑执行不在本轮 | PASS（合成与自动回归范围） |
| 文本/JSON错稿→关闭/切换/修复 | 非法节点JSON关闭后原文保留、保存禁用，重开修复后启用；dirty守卫实测，issue/文本与JSON回归 | PASS |
| 拖拽/连线/删除/片段→undo/redo | 实际拖拽后撤销回原坐标；react→END新增/删边6↔7/撤销重做；手写合成片段预览/加入/撤销/重做，计数4→0→4；原布局/未知字段由真实flow回归覆盖 | PASS上述路径；系统剪贴板复测BLOCKED |
| task→断线补读→结果/追踪/变量 | gap只传初始化和后续断帧，实际补读完整结果；隐藏继续接收；v7/v13独立来源，已保存运行与只读audit不安装snapshot | PASS |
| chat App→会话流式与审批 | App91 pin chat v3，会话不变；实际合成流与待echo审批，切深色后仍在；显式拒绝并提交，显示0批准/1拒绝。初版fake遗漏task_init已纠正，非产品缺陷 | PASS（合成服务范围） |
| 两轮/子流→不同实例选择 | audit轮0有0/false/[]/null/空串/掩码/截断/150行对象，切轮1仅second invocation；选child显示child/v2与单节点，不混根身份 | PASS |
| 历史摘要/监测/日志 | 摘要45版本真实分页，第2页合成503保持第1页；日志真实筛选空匹配；UTC统计3/2/180/1.5，20次主题请求79→79；无恢复入口 | PASS |
| 权限/配置迁移/回收站 | 390px权限长表局部滚动不撑页面；删除原确认后取消；Bundle multipart预览create/skip禁用，取消skills后显式导入payload无skills；回收站空态和模型嵌套。硬删确认完整回归已跑，浏览器未点真实硬删 | PASS上述范围；全套硬删浏览器操作NOT_RUN |

上述“PASS（合成与自动回归范围）”只裁决对应明确范围，不能据此掩盖原矩阵尚缺的完整浏览器场景；UI11-C保持未完成。

## 4. 浏览器、性能及剩余验收

两主题各1440×900/1280×800/1920×1080/768×900长图截图已保存：画布分别860×761、700×661、1340×941、768×723.5，102个可视节点（100业务+2IO），页面无横向溢出。双主题390×844资源弹窗为390×844；长文本保留，配置预览与权限表使用局部滚动。中间一次批量主题操作被弹窗关闭动画干扰，错误记录未采纳；浅色另行核对dataset.theme=light后补截图。该检查不替代所有页面所有尺寸的完整黄金路径。

| 同机同fixture操作 | 基线/最终次数 | 基线中位数 | 最终中位数 |
|---|---:|---:|---:|
| 100节点适应画布+底部面板开关 | 20/20 | 834ms | 821.5ms |
| 默认10张提供商卡主题切换 | 20/20 | 298.5ms | 286ms |
| 150行对象展开/inputs与outputs完整选择 | 40/40 | 427ms | 408.5ms |

这些是自动化往返耗时，非帧率/纯渲染耗时；只能证明该同机交互冒烟未明显变慢，不承诺后端吞吐。变更前基线在任何产品修改前保存8fc构建、fixture指纹和原始JSON；暂停丢失旧REPL最终数组后，最终修复构建已重新采集并立即落盘。监测20次主题统计请求79→79、四图保留；自动测试验证四次init、主题不dispose、卸载四次dispose及resize监听对称。

| 剩余项 | 状态 | 原因与下一步 |
|---|---|---|
| 原生中文IME候选窗、组合态提交及面板切换 | BLOCKED | OS有简体拼音但原生Codex应用控制被拒；tab ctrl-space未证明切到原生IME，ABC未改。需人工使用真实候选窗补验，不用CompositionEvent代替 |
| 浏览器持续heap/监听增长、20次路由回环 | BLOCKED / NOT_RUN | 只读浏览器scope不暴露performance/heap；先前RSS为不能确认归属的renderer候选且暂停后进程变化，不能证明tab无泄漏。现有init/dispose单测不能替代持续实测；需可归属内存/监听工具补验 |
| 全套菜单键盘/焦点返回、隐藏区域焦点 | NOT_RUN | 部分Enter/Escape工具操作未取得稳定可采纳结果；没有把“点击可用”写成完整键盘通过。需人工补完整矩阵 |
| 系统剪贴板备份与片段复制复测 | BLOCKED | 自动审批拒绝读取无关剪贴板，另一次复制动作亦被拒；恢复后未执行这两次动作。使用手写合成片段完成其余UI路径。暂停前API占位复制已实测，备份仅在旧REPL中，暂停后无法确认恢复；未再覆盖剪贴板 |
| 回收站有行硬删确认全浏览器链 | NOT_RUN | 本轮fake为空列表；相关确认/payload由最终自动回归覆盖，浏览器需补合成墓碑行并取消确认；不得动真实数据 |

以上不是新的产品语义待批准事项。没有通过删验收项或降低级别来关闭里程碑，代码可审阅并已提交，未测项应在可用环境中继续补验。已完成场景控制台快照无error/warn；合成版本503、候选端点缺失及重启后过期task响应属有意/能力有限的fake，不能宣称所有请求均2xx。

## 5. 提交与保留记录

- `358bf9ea` 日志归属与外观；`088c9b8a` 监测归属与主题；`50de3923` 占位API与复制。
- `ea90e181` Bundle外观及异步导入修复；`219691f7` 复核集中修复。
- 获批计划：[五任务计划](../../superpowers/plans/2026-10-19-web-ui-redesign-spec-11.md)；规范：[Spec11](spec-11-observability-validation.md)。
- 本地证据包括commands.jsonl、RED/GREEN与最终日志、coverage、tests.json、review.md、progress.md、final-source-manifest.json、final-code.diff；browser含baseline-dist、baseline/final JSON、requests、截图和当前fake。仅本地保留，不强制加入Git、不删除历史证据。
