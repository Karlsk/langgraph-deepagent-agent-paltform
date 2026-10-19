# Spec10 只读变量与版本摘要验收

验证日期：2026-10-19。结论：**范围内七维验收通过**，T10-01–06、UI10-A–D及验收1–6关闭；Spec11未实施。基准为本目录共享规则、Spec10、已批准的[四任务计划](../../superpowers/plans/2026-10-19-web-ui-redesign-spec-10.md)及AGENTS.md。产品尚未上线，采用当前schema2契约，没有增加历史兼容层。

开始于本地`workflow-reimp/25545dca`，无worktree。实现提交`ac983fdf`、`74811621`、`4db1414b`，集中补修`c6530993`。最终门禁对应补修后的源与测试；本地[文件指纹](evidence/spec-10/final-fingerprints.json)标识当时尚未提交的实际快照，提交前核对完全一致。证据保留在ignored `evidence/spec-10/`，新克隆不包含原始日志、截图和覆盖率；本报告保留可共享结论和裁决。

## 1. 七维结果

| 维度 | 状态 | 证据与实际范围 |
|---|---|---|
| 编译 | PASS | `npm --prefix agent-web run type-check`退出0，6.84s；`npm --prefix agent-web run build`退出0，14.85s。见`final-types.log`、`final-build.log` |
| 单元与组件回归 | PASS | 最终1971项、212文件全部通过，83.40s，零失败；TCP/fetch guard隔离真实网络，无LLM/DB调用。见`final-full.log`、`tests.json` |
| 功能 | PASS | 下文逐项实现/测试及本地fake浏览器；新运行清空旧选择、实例与路径不自动替换，原运行实例入口保留 |
| 接口 | PASS | 仅`listWorkflowVersions(id,page=1,pageSize=20,signal?:AbortSignal)`增加本地可选signal；HTTP仍为原GET及page/pageSize。API测试、真实Axios旧500/401归属测试通过；无后端/DTO wire/auth/request/router改动 |
| 覆盖率 | PASS | 10个触及生产模块行99.12%–100%，均超过80%；函数/分支分别列在下表，没有声称所有指标100% |
| 既有能力与依赖 | PASS / N/A | 全量前端回归通过，列表版本popover、Task单owner、Chat pin、保存/发布及undo守卫保留；无新增依赖、持久化或敏感默认值回填。旧契约兼容、迁移及Python导入/pytest不适用本次纯前端范围 |
| 性能冒烟 | PASS | 最慢单项1.377s，无单项超过5s；浏览器按需展开150项返回数组并定位149。只证明此合成数据规模的可用性，不宣称任意深度/大小、真实上游负载或内存上限达标 |

执行环境：Node v25.6.1、npm 11.9.0；沿用已安装依赖，未安装或升级包。`package-lock.json` SHA256为`2774dd391bc74524e1aaab2d40aaec60f29db2ed119ad35ef92c6dfaeb4472d9`。完整命令/退出码/耗时在[commands.jsonl](evidence/spec-10/commands.jsonl)。最终全量同时生成覆盖率及JSON结果，未为不同验证维度机械重跑全套。

最终全量命令：

```bash
npm --prefix agent-web run test -- --coverage --coverage.provider=v8 \
  --coverage.reporter=text --coverage.reporter=json-summary --coverage.reporter=json \
  --coverage.reportsDirectory=../docs/changelog/web-ui-redesign/evidence/spec-10/coverage \
  --reporter=default --reporter=json \
  --outputFile=../docs/changelog/web-ui-redesign/evidence/spec-10/tests.json --maxWorkers=2
```

该命令通过本地`run.py`执行并注入TCP/fetch guard；日志不将既有Vue测试stub警告隐去。浏览器只有登录时一条Element Plus表单宽度0警告，未发现运行时error；分页503为明确注入并成功重试的测试故障。

## 2. 任务与验收映射

| 原条目 | 要求与实现 | 测试/检查 | 状态 |
|---|---|---|---|
| T10-01 | `variableInspection.ts`仅投影声明元信息；`VariableInspector`按namespace、名称/路径、类型、来源及scope展示。当前revision有效catalog才标权威，输入捕获即失效 | `variable-inspection`、`workflow-variable-inspector-cross-path`；浏览器input-only字段改名立即变暂定；延迟catalog返回被拒绝 | PASS |
| T10-02 | `inspectAuditValue`仅取授权run input_data/output_data及明确audit行inputs/outputs；声明、default、config、snapshot不补值，generic meta不充当标志 | 纯投影与组件测试覆盖缺失、null、0、false、空串、空集合、脱敏/截断；浏览器逐项复制显示相同，live execution保持无法确定 | PASS |
| T10-03 | 选择保存完整workflow/root/run/instance/side/path，显式显示iteration/attempt/sub_run；同名跨轮/子流不猜关联，失效字段保留提示，child不借root声明 | 纯投影、组件、真实Designer跨路径；浏览器root两轮、attempt1/2、child/grand同audit3分别为1/2，新运行清空旧选择；150项数组按需展开和路径搜索 | PASS |
| T10-04 | 底部默认收起、240px、只占center，可本页resize；无run只显示声明；三tab共享原运行owner | `workflow-workspace`、`workflow-variable-inspector-cross-path`及原运行回归；8组主题/尺寸，键盘240→256→240，原实例tab可用；无写入或自动执行 | PASS |
| T10-05 | `useWorkflowVersions`独立generation/AbortController；共享`VersionSummaryPanel`真实20条分页及失败目标页重试，已保存元信息由designer canonical `savedMeta`提供 | versions composable/panel、API、真实request归属、save/publish及Designer跨路径测试；浏览器45条3页、第二页失败重试、末页禁用下一页、dirty仍显示已保存v7 | PASS |
| T10-06 | 设计器停靠与列表popover复用摘要，无正文/预览/恢复请求，不替换定义、pin/status/undo | `workflow-version-summary-cross-path`、原publish/actions回归及浏览器DSL前后比对；HTML样式comment为纯文本且无img元素 | PASS |
| UI10-A | 行为RED、纯投影与身份/请求竞态回归 | 各任务RED/GREEN日志，最终全量 | PASS |
| UI10-B | 底部声明/运行值/原实例宿主及守卫 | Task2与补修测试、浏览器 | PASS |
| UI10-C | 共享真实分页摘要及只读边界 | Task3及publish/save补修测试、浏览器 | PASS |
| UI10-D | 最终门禁、浏览器、一次独立整段复核、证据与文档 | 本报告、唯一账本、覆盖率与复核报告 | PASS |
| 验收1 | 无run只声明；换run/实例/ID不带旧值、旧响应不能安装 | 投影/组件/版本请求归属及浏览器new-root/child-loading/tombstone | PASS |
| 验收2 | 多轮分别查看、falsy/null与缺失有区别，无标志不猜省略/未执行 | 纯投影测试及浏览器逐项显示/复制 | PASS |
| 验收3 | sys/state无值不回填，敏感config只元信息；授权审计原标记保留 | 敏感合成sentinel断言、同源复制测试和浏览器 | PASS |
| 验收4 | 真分页、失败重试、长comment文本安全 | composable/panel及浏览器45条数据、注入503 | PASS |
| 验收5 | 呈现操作不变DSL/dirty/undo/pin，无自动保存/运行 | Designer指纹/API调用断言、浏览器DSL相等且撤销仍禁用；后续显式属性编辑单独记录 | PASS |
| 验收6 | 画布仍可操作、窄屏可关闭、隐藏区不可获焦 | 实测fit、边设置、双主题布局、短屏Escape恢复trigger、Tab不进隐藏区 | PASS |

测试名称均对应`agent-web/tests/`下同名`.spec.ts`文件；实现集中在`src/workflow/variableInspection.ts`、`src/composables/useWorkflowVersions.ts`、`src/views/workflow/panel/VariableInspector.vue`、`VersionSummaryPanel.vue`及既有Designer/Actions/Workspace接线。

## 3. 覆盖率

取自最终`coverage-summary.json`与`coverage-final.json`，详见[覆盖核对](evidence/spec-10/coverage-audit.json)。

| 触及生产模块 | 行% | 函数% | 分支% | 未覆盖行 |
|---|---:|---:|---:|---|
| api/workflow.ts | 100 | 100 | 89.74 | 无 |
| composables/useWorkflowDesignerV2.ts | 99.12 | 100 | 92.14 | 306–308：既有空workflow ID保存guard |
| composables/useWorkflowInspector.ts | 100 | 100 | 94.11 | 无 |
| composables/useWorkflowVersions.ts | 100 | 100 | 100 | 无 |
| WorkflowActionsV2.vue | 100 | 62.5 | 94.87 | 无 |
| WorkflowDesignerView.vue | 100 | 87.91 | 87.35 | 无 |
| WorkflowWorkspace.vue | 100 | 90 | 92.05 | 无 |
| panel/VariableInspector.vue | 100 | 100 | 88.23 | 无 |
| panel/VersionSummaryPanel.vue | 100 | 100 | 91.66 | 无 |
| workflow/variableInspection.ts | 100 | 100 | 94.33 | 无 |

未覆盖的既有保存guard不影响本次新增的canonical元信息与变量/版本入口；没有为了覆盖数字删除断言或改写业务分支。Vue生成的事件闭包函数覆盖率单列，行覆盖率不等同全部函数/分支覆盖。

## 4. 浏览器实测

当前production build，独立自有fake `127.0.0.1:63016`和preview `127.0.0.1:5381`，全部为合成账号、设备无关数据及本地响应，不触达真实后端、LLM或工具。操作记录、截图和请求见[浏览器证据](evidence/spec-10/browser/)，41条记录在`checks.json`。

- 两主题各1440×900、1280×800、1920×1080、768×900，共8组。前三种center底高240px，右宽380px独立；无页面横向溢出。768px左右/底互斥；768×600的矮屏底部为覆盖层，Escape关闭并返回底部trigger；右覆盖Escape及Tab没有进入hidden/inert区域。
- 768×900时底部仍是可调整dock，Escape不会关闭；早期诊断原样保留，后按真实短屏覆盖条件重测。没有把诊断中的false写成通过。底部×和互斥切换均正常。
- 实际选择root的两轮审计及child/grand的同audit编号，展示轮次/attempt/sub_run，切换后旧路径保持失效，需明确重选；child加载期没有借用root或前次值。实时execution没有明确audit关联时只显示无法确定。
- 0、false、null、空串、脱敏与截断字符串逐项复制，剪贴板文本与显示完全一致。配置/状态default合成sentinel不进入声明值。150项已返回数组分批展开后搜索149并选中；不测任意超大深层数据上限。
- 第二页第一次注入503，保留第一页与“重试第2页”；重试显示25–6，末页5–1且下一页禁用；含`<img ...>`的长comment仅为文本，面板img数量0。
- 主题、resize、搜索、分页前后高级JSON完全一致，撤销仍禁用；随后单独做属性草稿提示测试，已保存版本仍v7，恢复属性原文。条件边草稿在宽/窄屏取消版本切换均保留；窄屏仅隐藏边面板沿原close guard保留草稿，没有隐式应用。
- 两次**明确点击运行**产生两次`tasks/stream` POST；隐藏运行面板切版本仍接收第二个execution，无额外updates轮询或监听。一次明确预检POST，零PUT、零保存/发布POST。版本/声明呈现本身没有保存或任务请求。未新增pin写入入口。

浏览器剪贴板原为空，已恢复空；主题恢复原浅色，视口override清除，自建tab关闭。核对PID/命令后仅停止本轮preview1519、fake99718，原始证据保留。

## 5. 复核、修复与裁决

一次fresh-context完整增量复核（基准25545dca至本轮所有代码），**0 Critical、1 Important、0 Minor**，完整原报告见[findings.md](evidence/spec-10/whole-review/findings.md)。唯一Important F1：change-only字段只触发input时，旧目录仍为权威且迟到目录可重装。集中修复在既有输入捕获边界`invalidateCatalog()`，保留debug区域排除；正式回归证明未失焦字段尚未进入DSL、迟到响应返回false、目录保持暂定。RED为15 pass/1 fail，补修后4文件47项PASS，之后最终全量1971项PASS，浏览器也证实立即失效。无延期Minor，不重启第二轮整段复核。

独立复核定向运行如实为47 pass/1 fail；该失败是迁移后的detached VTU子元素`.isVisible()`未识别已隐藏祖先。诊断证明真实宿主`display:none/aria-hidden/inert`；改断言检查宿主与signal已abort，保留关闭要求。不是修改产品来迎合测试。首次全量1964 pass/4 fail的日志亦保留：两个旧catalog:{} fixture违反当前DTO，更新为五段目录；旧popover断言迁到新宿主；同版本发布`no_change`的刷新缺口已补回。

其他集中修复包括：搜索过滤后仍能继续加载已返回字段；版本同版本发布后刷新保持原行为；canonical保存元信息不接受raw身份编辑。没有更改契约或删掉失败验收点。

工程裁决：

1. 原计划认为page.savedIdentity足以提供已保存身份；核对发现metadata不参与editable fingerprint，raw身份编辑可使其非canonical。因此在唯一designer owner增加只读`savedMeta`，仅API成功读取/保存/发布刷新安装时更新。版本面板只用此来源；不改变header、DSL、HTTP或保存语义，raw身份变化关闭摘要。
2. 版本面板inactive时abort，保留已完成页；重开沿原popover行为读取第一页。关闭状态发布后延迟至重开GET，省去隐藏预取；可见面板发布成功仍刷新，同版本也刷新。
3. 目录、审计、版本请求不共享可编辑state；live execution不猜audit关联，原09实时结果保持，变量检查需明确审计。缺失数据及generic meta不能伪造省略或未执行标志。

## 6. 验证边界

独立复核未自行判定浏览器、最终门禁、真实后端脱敏授权、OS IME及任意深层对象压力；本轮主验证补齐前两项，其余明确未测。真实权限、持久审计脱敏服务与真实上游负载依赖既有契约，本次只验证前端的消费边界。OS输入法候选窗仍需人工环境；没有新增或变更IME机制。

历史正文/恢复、运行变量写入、state快照、暂停/续跑、自动保存、运行样本持久化和Spec11均在范围外。没有未关闭的必需FAIL/BLOCKED/NOT_RUN项；上述限制不代表已验证范围外能力。
