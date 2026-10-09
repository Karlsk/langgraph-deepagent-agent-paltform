### Spec Compliance

- ❌ Issues found — **I1: 正式草稿的节点布局被静默丢弃**。候选 `4273fff5da8998ea316c048272291f5f33439074` 的 `app/workflow/snippet.py:226`、`:234` 按顶层 `ui_layout[key]` 导出；正式来源是 `ui_layout.nodes[key]`。这使本卡未满足选区布局及附加字段保真，不能进入下一卡。详见 Important 与实际单次探针记录。
- ✅ 除 I1 外，本卡的私有接口、原拓扑作用域证明、loop 完整扩选、实际选中子流完整 mapping/config/nesting 校验、provider snapshot 容量、复制隔离、无值依赖、omitted_edges、共享 helper 默认行为与任务边界均有下列代码及现有证据支持。
- ⚠️ Task4 的正式 LLM/HTTP/React config 形状和宿主静态准入不能从本卡 diff 验证。`docs/changelog/workflow-reimp/evidence/p6-03/controller/config-admission-boundary.md:3` 明确将此工作分配给 Task4，纯层必须保留已有 loop/subworkflow/Python/secret/port/ref 规则。本卡 `validation.py:2276`、`:2281`、`:2316` 确实执行已有纯规则；不把这一明确分工误判为本卡遗漏，也不把纯层 PASS 当完整产品准入。
- ⚠️ 实际 request/完整 response 字节限制、HTTP 权限及限流、一致已提交 DB 视图及事务隔离属于 Task4；绑定和改名属于 Task3；UI 原子应用和最终三条产品链属于 Task5/6。`task-2-report.md:33`、`:35` 明确保留这些边界；本报告不给予跨卡验收通过。

### Strengths

- **接口与边界准确**：`snippet.py:43` 的 frozen `_SnippetExportResult`、`:83` 的 `_snippet_selection`、`:189` 的 `_export_snippet` 及 `validation.py:2122`、`:2130`、`:2243` 的源适配结果与签名符合 brief；四个计划产品/测试文件都有相应 hunk。`snippet.py:10`、`:23` 只依赖纯 DSL/snippet/validation 模块，没有导入宿主、core、Node 实现或实例化能力。新增产品主体分别约 244 与 237 行，职责为 bounded export 与 scoped proof，未另建执行器。
- **原拓扑证明先于裁边**：`validation.py:2168`、`:2199` 通过 loop 归属闭包与原图 reverse cone 检查结构，`:2259` 仅准备 pin/声明，`:2268`、`:2269` 在保持原节点和边的 definition 上调用正式 topology；`:2286` 共享 `_check_ref_site`。`snippet.py:217` 才投影内部边和边界预览。`test_snippet_export.py:42`、`:118`、`:366`、`:376` 覆盖下游、跨 body、相关混合路由/坏端点与 retained edge 的真实引用位置，未完整 validate 根后滤错，也未删边修复证明图。
- **loop 规则与无关语义隔离**：`validation.py:2181`、`:2188` 完整加入 owner/all body，并及时限制扩选规模；`:2203` 与 `:2271` 调用原 loop config checker。`test_snippet_export.py:31`、`:92`、`:129` 测源顺序、多 loop、缺成员、共用、嵌套、fan-out、断开、跨边界与 driver；`:61` 证明无关坏 Python config/不可用子流/根 output 未完成不会阻断复制。`:417` 则保持正式 basic shape、重复组件、明文 secret、非法 ID 与 nonfinite 拒绝。
- **source_only 分工保持实际选中子流完整校验**：`validation.py:319` 默认解析整个 config；`:323` 才对显式 source_only 提取 ID/version；`:2259` 仅把 `needed - selected_set` 作为 source_only，实际选中及 loop 扩选后的子流都保留完整 config。`:2281` 再扫描真实 pin 对应字段，`:2316`、`:2317` 对选中子流调用正式 `check_nesting`，后者执行 mapping/历史 pin/kind/ID-cycle/depth 和历史子图完整结构/ref/contract 校验。`test_snippet_export.py:393` 的真实 extra mapping 被拒绝，`:190` 与 `:470` 覆盖不可用、chat、cycle、depth、坏 child Python 与历史缺 pin。
- **provider 容量与默认兼容性有针对性反例**：`snippet.py:100`、`:115` 同样使用共享 ID/version 提取读取外部 provider 必要 snapshot；`:127` 至 `:139` 累计必要图节点/边并在递归 proof 前检查 depth/cycle/finite JSON；`:142` 保留 ancestry/depth 阻断；`:144` 只对实际选中子流递归其完整执行树。`test_snippet_export.py:434` 同时证明无关 caller mapping 不阻断 output 声明且 provider snapshot 仍计容量；`:448` 锁住 `_node_ref_sites`、`_subworkflow_config`、`_check_loop_configs` 的旧默认。共享 public validation AST 不变的历史证据见 `task-2/evidence-integrity.json:6`，controller 已独立查验全部 441 source 引用。
- **pin、声明与依赖隔离清楚**：`snippet.py:205` 从 raw 隔离副本投影，仅 `:212`、`:213` 同步子流 pin/output；`validation.py:2262` 的 snippet warning 增加最终 version，不改正式 warning 默认。`test_snippet_export.py:142`、`:167`、`:215`、`:277`、`:491` 证明 ctx/input 深层不变、pin 不升级、absent/null/nested defaults 与未知 config 保真。`snippet.py:156`、`:161`、`:177` 保持实际完整路径首次使用顺序、relative uses、internal/generated 排除与不据 host 值推测类型；`:223` 的边界描述不携带 condition 表达式。依赖无 defaults/values/env 的具体断言位于 `test_snippet_export.py:215`。

### Issues

#### Critical (Must Fix)

- 无。本次只读评审未发现本卡新增的执行、持久化或安全边界绕过证据。

#### Important (Should Fix)

- **I1 — 从错误布局层提取，正式复制成功却丢失全部所选位置/附加布局字段。** `app/workflow/snippet.py:226` 将 `raw["ui_layout"]` 当 node-key map，`:234` 直接过滤顶层 key。正式画布在 `agent-web/src/workflow/v2Graph.ts:156` 读取 `def.ui_layout.nodes?.[dto.key]`，`:250`、`:258`、`:261` 合并并写回同一层；review 包已有 `sources/50fc6a267164cc19d517f448231bf00d7f30199adf9a822122ed289c59d1858f.txt:40` 使用这个真实形状，`:149` 也断言 `saved.ui_layout.nodes?.first`。当前 fixture `tests/unit/workflow/snippet_fixtures.py:36` 却构造扁平布局，使 `test_snippet_export.py:277` 的隔离断言只验证错误配方。

  唯一具名离线 probe 传入 `ui_layout={nodes:{copy:{x:110,y:90,plugin:{default:null}},...},viewport:{zoom:1}}`；实际结果为 `report.ok=true`、`snippet.layout={}`、`issues=[]`。既有证据未覆盖这个调用方形状，因而运行这一单例有依据。命令、完整 probe 源码、实际 stdout、exit 和来源范围持久保存在 `reviews/task-2-spec-layout-probe.md`；exit 0 表示观测过程完成，不表示产品行为正确。

  `docs/changelog/workflow-reimp/spec-p6-03-snippet-copy-paste.md:98`、`:103` 要求只复制片段节点布局记录及附加字段；`:230` 要求相对坐标和附加字段保留。默认位置仅适用于未提供位置的节点。该错误会让已经布局的普通节点或完整 loop 在后续粘贴时失去相对坐标及附加记录，是明确的功能遗漏，不属于 Task4 config-admission 分工。

  修复应从正式 `ui_layout.nodes` 提取 expanded selection 的记录，排除 viewport/无关节点布局，保留完整所选记录，并让 fixtures 使用正式 shape。添加正式布局源的 RED→GREEN：至少覆盖两个选中节点的相对位置及附加字段、未选记录/viewport 不复制、源草稿隔离；合理补充名为 `nodes` 的合法 node key，避免容器名与节点名混淆。保留现有错误 flat fixture 的历史失败/源码，不重写历史证据。

#### Minor (Nice to Have)

- **M1 — 最终测试输出仍含 4 个既有弃用 warning。** `docs/changelog/workflow-reimp/evidence/p6-03/task-2/final-unit-01.log:195`、`:201` 及 `coverage-export-final.log:28`、`:34` 记录 `react_node.py:132` 的 `LangGraphDeprecatedSinceV10/create_react_agent`。实现报告 `task-2-report.md:60` 诚实保留该噪声与旧行为边界；这不是新增回归，不要求在本卡扩展 React 改造。controller 应继续在最终验收限制中列明，并在批准的升级范围解决，不能写成 pristine/no-warning。

### Assessment

**Task quality:** Needs fixes

**Reasoning:** 源证明、实际选中子流与 provider 的差异化事实范围、容量、raw 声明隔离和历史证据均有可信实现与行为断言；I1 则是直接且可复现的正式数据形状不兼容。当前高执行行覆盖率没有覆盖真实布局来源，需修复 I1 并对限定修复重新评审后才可关闭本卡。

### Checks and evidence assessment

- **范围与只读方法**：先读 `task-reviewer-prompt.md`、`task-2-brief.md`、`global-constraints.md`、`task-2-report.md`，再读取唯一 review package `review-be15c24c..4273fff5.diff`（1,487,119 bytes，90 文件 sections，1 commit，4 个产品/测试文件及 86 个证据文件）。没有重新执行 Git 命令、切换 HEAD/index、派发子代理、改产品源码、跑全套/重复测试、启动服务/DB/模型/网络。只新增要求的 review 文档与 probe transcript；临时解析产物位于 `/private/tmp/task2-spec-package`，不作为产品或原证据替代。
- **大型快照处理**：完整解析每个 section 并保留原 package 为可回溯依据；产品/test hunk 与现有纯依赖/guard 基准逐段阅读，历史同源重复内容通过 exact raw delta 和去 docstring/格式的 AST 对比覆盖，不重复输出整份 2,000 余行 validation。40 个唯一内容快照均纳入映射；validation 7 版本（`ddecc85d34bc` 为基线，另 `fcac5553b3bc`、`a717a0fa0073`、`24e9a5bda825`、`402f8027d7e9`、`8143767b1a23`、`3890c4d7dd88`）、snippet 3（`1419b99ef5fb`、`7112f6fde24e`、`bfbbbc11d185`）、export tests 7（`069ebfe90a89`、`3a2787042681`、`46072629b85b`、`2f00abd5951c`、`f26ca6c872c2`、`a66ae620762b`、`d910bae9de90`）、fixtures 2（`600fa77a9c2b`、`dda5701aced5`）、runner 2 与 verifier 2，以及 wrapper/guards/trust/bootstrap/旧探索/model/DTO/topology/catalog/coverage config 的 17 个单版本全部覆盖。AST 对比只帮助识别重复/纯格式改变，原 raw source 和 package 不被其替换。
- **metadata**：解析全部 20 command manifests 的 argv/cwd/baseline/source inventory/trusted binary inventory/exit/source-changes；441 source 引用的 hash 与实际 durable snapshot 一致性采用 controller 独立 `controller/task-2-evidence-integrity.json:4`、`:14` 查验，并与 package 的来源映射核对，不重复生成证据。唯一 absent record 为初始 RED 的 snippet.py。所有完成 command 的 `source_changed_during_command={}`；两版 runner 的唯一区别确是 SOURCES 增加 verifier 路径（`sources/15d306f732883d6a05d8fb8642127c74583e49d9959378de5c3c17255dc8df59.txt:10` 与 `sources/71f551c858b586526909ab1857b68de616e7186a38c2cc8101dd8f8861146cbd.txt:10`），历史执行算法未换。没有把当前 runner hash 与历史执行 hash 不同当作运行时漂移。
- **coverage**：两个 coverage JSON 全量解析，meta 明确 `branch_coverage=false`；functions/classes 每份 99 个嵌套记录的 executed/missing/summary 一致，不将 statement coverage 写成 branch coverage。最终实际新增可执行行 `snippet.py 140/145=96.55%`、`validation.py 133/143=93.01%`、合计 `273/288=94.79%`，均超过 80%；依据 `changed-line-coverage.json:7`、`:20`、`:39`，而非旧 validation 文件总体覆盖率。原始未覆盖行保留；I1 表明行覆盖不能替代真实 shape 的语义验收。
- **具名外部检查仅一次**：风险名称“正式 ui_layout.nodes 与扁平 exporter 的形状兼容性”；只检查 `v2Graph.ts:156`、`:250` 至 `:261` 两个明确调用方片段，以及已获批 spec 的 layout 条款 `:98`、`:103`、`:230`。未浏览更广代码。唯一动态命令为 `reviews/task-2-spec-layout-probe.md` 的 `source /private/tmp/p6-03-env.sh; P6_ALLOW_PG=0 uv run python` heredoc，实际 exit 0、stdout 无 warning。完整源码在该 transcript，未再次运行或扩大 probe。

### Retained runs and limitations

| 原始证据记录 | 实际 exit / 结果 | 审查判断 |
| --- | --- | --- |
| `red-export-01` (`.log:18`) | 2，missing `app.workflow.snippet`；snippet source absent | 合法接口 RED，不假称行为断言失败 |
| `green-export-01` (`.log:49`) | 0，39 passed | 初始导出行为 GREEN；未覆盖正式布局 |
| `red-child-shape-01` (`.log:68`, `:161`, `:168`) | 1，2 failed / 46 passed；nonfinite 意外通过、cycle projection exception | 两个真实失败保留；最终 BaseModel container preflight 与 finite/copy 检查修复此路径 |
| `green-child-shape-01` (`.log:58`) | 0，48 passed | 对应 GREEN 来源完整 |
| `red-provider-capacity-01` (`.log:64`, `:74`) | 1，1 failed / 48 passed；broken external mapping 导致必要 snapshot 未计容量 | 未忽略该失败；最终 shared source_only identity 同时用于容量读取与声明 preparation |
| `green-provider-capacity-01` (`.log:59`) | 0，49 passed | 同一反例转 GREEN |
| `red-pin-notice-01` (`.log:28`, `:50`) | 1，1 failed / 51 deselected；notice 缺具体 version | 保留原 warning 文本，当前仅 snippet copied notice 加具体 pin |
| `green-pin-notice-01` (`.log:62`) | 0，52 passed | 对应 GREEN；未改普通 warning |
| `lint-interim-01` (`.log:2`, `:13`, `:23`, `:454`) | 2，50 errors（F401、S101、B007、D103、E701/E702） | 全部原诊断 inventory 已读；不是“只有格式失败”，包含原 assert guard/unused 等，最终 guard return 和 lint 清除 |
| `typecheck-interim-01` (`.log:3`) | 2，固定长度 `tuple[str]` 推断错误 | 明确 `tuple[str,...]` 修复，原失败保留 |
| `lint-interim-02` / `typecheck-interim-02` (`.log:2`) | 各 0 | 历史 GREEN；不冒充最终快照 |
| `green-regression-01` (`.log:23`) | 0，491 passed | 既有 validation/ref/catalog/chat-catalog/subworkflow/debug 回归 |
| `coverage-export-01` (`.log:42`) | 0，507 passed，4 warnings | 历史覆盖率；不用来替代最终结果 |
| `final-unit-01` (`.log:204`) | 0，3752 passed / 442 deselected / 4 warnings，197.87s | 读取完整 test inventory及 final summary；未重跑 |
| `final-lint-01` / `final-typecheck-01` (`.log:2`) | 各 0，lint all checks，pyright 0 errors/warnings/informations | 最终同 owned-source快照，有原始 manifest 支持 |
| `coverage-export-final` (`.log:47`) | 0，635 passed，4 warnings，23.45s | 最终覆盖率数据；M1 保持开放 |
| `final-evidence-verify-01` (`.log:4`) | 1，`KeyError: source_changed_during_command` | 首次自审检查自身尚未结束 manifest，证据 bookkeeping failure 未删除 |
| `final-evidence-verify-02` (`.log:47`) | 0，20 manifests / 441 refs / owned-source 与 public AST 等核对 | snapshot delta 只处理尚未完成自审记录，controller 再独立确认完成 records；不推定任意 pending record 都可被忽略 |

- `task-2-report.md:85` 的 incidental outer-system-Python/sitecustomize `No module named psycopg` 被显式记录；接受的 guarded uv 产品 gate logs 没有该异常。不得把它当缺失驱动导致产品 gate 未执行，也不得把其记录从限制删除。
- `task-2-report.md:93` 的 raw RED log whitespace 和单次 hooksPath commit 例外已说明；raw logs 作为来源保留，代码/test gate 均有 exit 0。未借此修改 hook/git 配置或归档源码。
- guards/sentinels 仅证明历史定义的普通 I/O 入口边界，不扩称 arbitrary-native-code 隔离；PG/integration/真实网络/LLM 未启用。本卡不能独立验证 Task0 所有历史 provenance、Task1 长期 schema isolation 或后续最终七维验收，沿用已记录限制。
