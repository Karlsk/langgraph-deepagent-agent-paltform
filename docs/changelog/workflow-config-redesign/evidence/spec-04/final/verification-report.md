# Spec 04 最终验收报告

验证日期：2026-10-16。结论：**PASS**。E01–E10、S04-01–24及§8十类浏览器场景均有实现与实际证据；无未解决 Critical / Important，无本阶段延期 Minor。

基准：[Spec04](../../../spec-04-editor-orchestration.md)、[总设计](../../../00-overall-design.md)、[CONTRACT-v2§4.22](../../../../workflow-reimp/CONTRACT-v2.md)、AGENTS.md和获批[九任务计划](../../../../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-04.md)。本地 `workflow-reimp`，无 worktree。产品实现范围 `35069cb997c0baa42744c18b8b36d384b5a0a690..f75a3dfa293c63e989deab85cab39f14d9e6b6b5`；最后的文档提交不改变该产品快照。[源码逐文件 SHA256](source-sha256.json)、[命令与退出状态](commands.json)、[唯一账本](../progress.md)共同标识验收对象。

产品未上线，采用单一 schema_version="2"。未新增解释器、历史格式转换、历史业务数据迁移；快照、pin、审计、SSE、聊天历史及用户草稿继续保留。没有默认出口，不自动补 END/output/Answer 或恒真条件。

## 七维结果

| 验证项 | 状态 | 结果与边界 |
|---|---|---|
| 编译 | PASS | `make check`（ruff、pyright零错误/警告）、compileall、vue-tsc、Vite生产构建均exit0；构建使用任务自有outDir |
| 单元 | PASS | 后端4460 passed、469 deselected，strict markers，219.72s；前端1576 passed /164文件，58.68s；设计token测试包含在全量套件 |
| 功能 | PASS | 下列24条语义、E01–E10和十类浏览器检查均PASS；真实PostgreSQL完整workflow集成402 passed /125.45s |
| 公共接口 | PASS | 后端生产代码、API/DTO、异常族、前端API/v2Model及两锁文件与基准逐字一致；冻结签名/描述回归17 passed；仅新增前端编排接口，见§4.22 |
| 覆盖 | PASS | workflow **94.225%**（7897/8381行）；前端全部27个受影响模块 **99.16%行、90.78%分支、91.62%函数**；七个新增核心模块97.11%行，均达到≥80%行门槛 |
| 既有产品与依赖 | PASS；历史格式兼容N/A | 全量回归、真实快照/hash/pin/SSE/审计路径通过；app.main在网络阻断下可导入；纯workflow无新增宿主依赖，security.py既有适配白名单保持 |
| 性能冒烟 | PASS | 最慢unit call2.80s、集成call3.34s；隔离app.main冷导入3.740s，无真实外部连接；30真实节点长图操作、100项history边界通过。未设生产吞吐/延迟SLA，不把此冒烟称为容量基准 |

覆盖详情：[后端逐模块及missing_lines](backend-coverage.json)、[前端逐模块](frontend-coverage-summary.json)、[前端逐行/分支数据](frontend-coverage-final.json)。V8/SFC映射的行覆盖不表示所有分支都覆盖。新增editorDocument/documentEdits/editorHistory/branchEdits/loopLayout和editorDrafts为100%行，editorShortcuts为80%行（未覆盖13–18行的部分焦点元素路径，可补富文本/代码宿主集成测试）。既有store及sandbox_worker低于80%的单独模块明细保留在JSON；本阶段未修改这些模块，PG/沙箱子进程覆盖未虚报进入父进程unit统计。门槛作用于本阶段workflow整体及新增核心逻辑。

## 任务与语义逐项核对

实现路径均位于 `agent-web/src/`；测试位于 `agent-web/tests/`，后端运行验证位于 `tests/unit/workflow/test_spec04_branch_paths.py`。机器可读的完整编号与真实文件映射见[acceptance-matrix.json](acceptance-matrix.json)。

| 原条目 | 要求 / 实现与测试 | 证据 | 状态 / 下一步 |
|---|---|---|---|
| E01 | 所有权/§4.22/真实Flow生命周期探针 | 计划、preflight/task1 | PASS / 无 |
| E02/E03 | 原子文档与保真冲突；editorDocument/documentEdits/v2Graph | task2；final-review-merge/provenance | PASS / 无 |
| E04 | 草稿/请求所有权与恢复 | task3；final-review-route；浏览器7 | PASS / 无 |
| E05 | 有界history/单次拖拽/规范保存 | task4；editor-history、real-flow；浏览器2/7 | PASS / 无 |
| E06 | 三入口添加、选中、issue、显示名 | task5；editor-add/v2-issues/branches；浏览器1 | PASS / 无 |
| E07 | 有序分支和显式出口 | task6；spec04_branch_paths；浏览器4 | PASS / 无 |
| E08 | 显式Loop容器和成员 | task7；loop-layout/loop-containers；浏览器5/8 | PASS / 无 |
| E09 | 准确overlay/debug及独立history | task8；instance-labels/run-overlay；浏览器9 | PASS / 无 |
| E10 | 独立复核、七维、PG、浏览器、文档 | 本目录与[复核](review.md) | PASS / 无 |
| S04-01 | 唯一文档/完整next/一次安装 | editor-document、document-edits、designer-real-flow | PASS / 无 |
| S04-02 | 移动只改布局，名称不改身份 | loop-layout、v2-graph、loop-move.json | PASS / 无 |
| S04-03 | 全文身份/引用结构、保真、带路径并发冲突 | editor-document、final-review-merge/provenance、v2-graph | PASS / 无 |
| S04-04 | 按owner聚合具体草稿阻断，仍可修复 | workflow-field-drafts、use-workflow-editor-drafts、浏览器7 | PASS / 无 |
| S04-05 | 注册卸载/原文策略/过期请求隔离 | field-drafts、route-reuse、final-review-route | PASS / 无 |
| S04-06 | 规范保存clean baseline、预检无正文变更、失败可重试 | designer-save/history；浏览器7与pin-normalization-history.json | PASS / 无 |
| S04-07 | 三入口同操作，新增配置 | workflow-editor-add；浏览器1 | PASS / 无 |
| S04-08 | 节点旁预览，条件/Loop仅添加 | node-add-preview、editor-add；add-adjacent-preview.dom.txt | PASS / 无 |
| S04-09 | stable issue定位、字段焦点、展示名消歧 | v2-issues、editor-add、workflow-branches；最终画布 | PASS / 无 |
| S04-10 | 临时debug明确命名 | instance-labels、node-debug-cross-path；temporary-debug.dom.txt | PASS / 无 |
| S04-11 | 有序first-match面板、无默认出口 | branches/branch-edits；浏览器4 | PASS / 无 |
| S04-12 | 声明槽重排/重复边/往返 | branch-edits、v2-graph、snippet；真实PG分支记录 | PASS / 无 |
| S04-13 | 现行单比较与类型控件 | condition-edge-dialog、Spec03类型控件全量回归 | PASS / 无 |
| S04-14 | 未匹配报错/缺正式结果保存拒绝 | spec04_branch_paths；branch-no-match、missing-provider-save-rejected | PASS / 无 |
| S04-15 | 容器/外handle/显式拖入移出预览 | real-flow、loop-containers；浏览器5 | PASS / 无 |
| S04-16 | 普通移动不离组/拓扑边界拒绝/不补隐边 | loop-layout、循环边界unit；loop-boundary-rejected | PASS / 无 |
| S04-17 | foreach/while/parallel现行选项和拓扑 | loop-node-form、后端Loop单元/PG；串并行真实试运行 | PASS / 无 |
| S04-18 | 统一保留/删除成员、保留失效引用定位 | v2-deletion、workflow-designer-context-menu、workflow-loop-containers | PASS / 无 |
| S04-19 | node_key/execution/iteration分开显示 | instance-labels/run-overlay；serial-audit、overlay、pg-browser-assertions | PASS / 无 |
| S04-20 | 原子history、拖拽一次、运行/网络不入栈 | editor-history、Flow探针；浏览器2/8/9 | PASS / 无 |
| S04-21 | 完整隔离undo/redo、清redo/跨流清history | editor-history、route-reuse、snippet-loop-collision | PASS / 无 |
| S04-22 | 服务端元信息独立、规范pin与后续新版本 | publish-v2、designer-history；真实PG v4→undo→redo→v5 | PASS / 无 |
| S04-23 | 原生文本undo优先、平台组合键/模态/IME阻断 | workflow-editor-history、use-workflow-editor-history；浏览器3 | PASS / 无 |
| S04-24 | 会话内100快照、无跨页/旧schema持久恢复 | editor-history；源码依赖/存储检查 | PASS / 无 |

## 十类真实浏览器检查

Codex in-app browser，真实本机VueFlow/Vite与FastAPI路由，PostgreSQL私有schema。所有编辑经可见UI或编辑器公开JSON文本框，无组件内部状态注入。DOM、网络与PG记录是主要依据；截图只证明记录的画面，不声称跨浏览器像素验收。

以下文件均位于 [browser/](browser/)，请求方法、路径、状态、耗时和SSE补读cursor见[网络记录](browser/browser-network.jsonl)。

| §8场景 | 实际操作与结果 | 证据 | 状态 |
|---|---|---|---|
| 1 三入口 | 工具栏/右键/节点旁选Python，均生成新UUID并打开配置；Loop旁禁用自动连线且解释原因 | add-toolbar、add-context、add-adjacent-preview/config DOM | PASS |
| 2 鼠标/连线/删/撤销/reload | 真鼠标移动Loop、实际handle从Python连到output；一次undo移除该边；键盘Control+Space多选两节点，Delete确认删除，单步undo恢复原key；保存后reload正文逐字一致 | native-handle-connect.json、batch-delete-undo.json、multi-selected、native-reload.json | PASS |
| 3 中文/文本undo | USER输入甲乙，光标中间插入`${input.query}`得到甲${input.query}乙；键入测试后系统Cmd+Z只撤回文本字符，关闭后画布undo独立。生产PromptTextarea合成CompositionEvent期间零提交，父补丁不覆盖，结束仅一次提交中文组合 | prompt-caret-native-undo、synthetic-ime DOM | PASS；原生OS输入法候选窗口未操作，合成边界如实记录 |
| 4 分支/出口 | 两条eq同时匹配时v1返回left；下移首分支并保存v2后返回right；false全未匹配失败、PG记录ConditionNotMatchedError；删除所有output/flow outputs后保存拒绝KIND_OUTPUTS_REQUIRED，无自动兜底 | branch-right/no-match、missing-provider-save-rejected、pg-browser-assertions.json | PASS |
| 5 Loop | 容器拖动带成员等距位移且body稳定；显式调整模式拖出先预览，取消保留原位置，确认一次提交；再拖入确认，两次undo恢复；body→外output实际handle拒绝且边数仍2；串/并行均按0/1轮返回one/two | loop-move.json、loop-exit-preview/committed、loop-boundary-rejected、serial/parallel-run DOM、PG断言 | PASS |
| 6 output | 表单将count引用改int固定7，正式节点输入立即为7；一次undo恢复原ref，普通返回结果界面无旧转换入口 | output-edited DOM、output-undo.json | PASS |
| 7 保存/恢复 | 保存中变更入口锁定；停止任务自有API导致500，失败保留v2与原草稿，恢复后重试创建v3；节点坏JSON使用保留草稿关闭，重开仍是`{broken`，修复解除阻断；全文坏JSON保留且禁save；dirty离开提示取消后仍在原页；自动pin保存/undo/redo/再保存不回退版本 | save-lock、network-save-failed、retry-and-version-history、json-draft-reopen、full-json-invalid、route-dirty-guard；pin-normalization-history.json、pin-resaved DOM | PASS |
| 8 snippet | 选Loop/body/output复制，原UUID粘回同图，经真实prepare重映射为3个新UUID，body与collected ref一起重写；原3节点完全一致，一次undo恢复 | snippet-loop-collision.json | PASS |
| 9 运行与审计 | 真实Task SSE→逐轮overlay→完成态v1；Python临时debug成功且仍clean/undo禁用、无持久single_node行；历史详情保留实际执行v2，当前workflow已v3；故障注入只交付task_init后断开，客户端从cursor1补读恢复完整结果 | overlay、temporary-debug、persisted-run-detail、sse-truncation-recovered DOM；网络记录和PG断言 | PASS |
| 10 长图/空间/边界 | 30真实节点（另有输入/END）fit、放大、滚动，最小zoom禁减；多选如场景2；1440×1000表单760宽，真实滚动可见footer；底部菜单原越界已修，bottom992，缩为1000×700后right992/bottom692；当前console无意外error/warn | long-graph、form-space-scrolled、menu-bottom-fixed/resize、console-final.json；截图 | PASS |

SSE/数据库、模型替身及故障注入边界：[browser-harness.json](browser/browser-harness.json)、[harness源码](harness/harness.py.txt)。浏览器checkpoint使用MemorySaver；完整PG套件另覆盖真实PG checkpoint。实际ChatOpenAI使用httpx.MockTransport，HTTP配置显式mock，MCP为进程内假工具。CSP仅允许本机资源/连接，Python阻断外部HTTP/TCP（仅放行已验证PG端口），Node单元测试同样阻断真实HTTP/TCP；未发送生产DSL到第三方。

## 独立复核、失败与纠正

[完整复核记录](review.md)包含初始6 Important、1 Minor及来源回归、浏览器菜单缺陷。所有重要修复有实际RED→GREEN，最终全量绿；一位fresh reviewer完成整段复核，后续仅限定复核修复。普通边UUID虽原标Minor，主代理依实际用户影响和S04-09重定Important并完成修复，没有用Minor隐藏契约缺口。Declined to judge为空，延期Minor为空。

保留的失败不是当前通过证据：

- 首次PG运行384 passed /2 failed /16 errors：任务环境误选psycopg驱动，而现行重置fixture要求psycopg2，另锁观察器调用psycopg2接口；纠正私有环境后完整402通过，未改产品或降低资源身份门禁。
- 合并修复中布局原始值带opaque字段，误判字段删除；改为只合并x/y，保留其余字段。来源快照回归另补真实coordinator RED，随后关闭。
- 全量前端中旧branch测试直接伪造一个没有打开/归属的import事件，受到新所有权守卫拒绝；改用真实coordinator产生晚到文档更新，仍检验过期边确认，未删除防护断言。
- 路由复现拷贝时fixture路径包含双斜线及`.ts`，vue-tsc报TS5097；规范为项目已有相对import后通过。
- 文档收口检查首次使用未锚定的`- [ ]`字符串，误将计划第3行的说明示例当成未完成任务；改为只匹配行首实际checkbox，全部任务已完成。
- 首次只读PG补充核对误把DTO execution_id当表列名；按现行`id AS execution_id`修正后PASS。所有失败输出保留于logs。
- 浏览器等待错误标签、HMR清除弹窗、点击禁用最小缩放/无效草稿关闭按钮、右键落到minimap等为操作定位错误；重新观察实际DOM后使用对应公开控件，不当作产品测试通过。系统Control+点击在macOS打开上下文菜单；本次使用VueFlow公开键盘Control+Space完成真实多选。

构建chunk体积提示、既有SDK弃用/SQLite ResourceWarning及Node `--localstorage-file`提示均保留；无本次编译/测试错误。未把警告消音后宣称零警告。

## 工程裁决及成本

1. 自有outDir绕过共享dist的ENOTEMPTY；执行同一生产构建配置。成本：仍须检查最终生产构建，本次已通过。
2. Task1门禁期间准备独立Task2回归，提交按任务择文件。成本：中间可变快照不能作为最终证据，本次最终指纹另行冻结。
3. 前端阶段复用未变化后端门禁。成本：环境漂移风险，最终unit/static/PG已重新执行。
4. 新Loop renderer/cancel探针随Task4/7实现。成本：原生浏览器仍为强制门禁，本次已执行。
5. 旧测试重叠删除改为明确冲突，独立删除另保留。成本：并发重叠编辑需用户手动修复，不再静默覆盖。
6. 普通边UUID重定Important。成本：普通文案字符串变化；稳定key、边身份和高级JSON均不变，显示名消歧回归通过。

资源清理与交付事实见 [resource-cleanup.json](resource-cleanup.json)。仅清理可证明归属的本任务API/Vite/浏览器页、tmpfs PG及计划临时workspace；持久证据与用户源码/数据保留。未push、merge或deploy。
