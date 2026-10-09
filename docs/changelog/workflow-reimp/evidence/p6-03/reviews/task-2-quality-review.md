### Spec Compliance

- ❌ **Issues found（Task2 gate）**：I1 实际 v2 草稿布局格式未被导出适配，违反 layout 随所选结构复制的要求（`app/workflow/snippet.py:226`、`app/workflow/snippet.py:234`；实际调用方 `agent-web/src/workflow/v2Graph.ts:156`、`agent-web/src/workflow/v2Graph.ts:250`）。
- ✅ 除 I1 外，此卡可见实现符合原作用域证明、loop 闭包、选区相关规则、pin/历史闭包、raw config/default 保真、无值依赖及容量前检要求；以下逐项列证据，未把实现报告作为成立依据。
- ⚠️ **Cannot verify from Task2 diff**：Task4 必须在 composition 层以正式 LLM/HTTP/React 配置模型与 static admission 检查 selected/必要节点；纯层未承担完整 config shape admission（`controller/config-admission-boundary.md:3`）。该分工本身不是 Task2 缺陷，但 Task4/最终验收必须验证相关坏配置拒绝及无关坏配置不阻断，不能把此卡成功 report 当最终产品准入。
- ⚠️ request/完整 envelope 的实际 bytes、严格 JSON decoder/413、auth/rate limit、必要事实的 503、已提交一致 DB 视图与 caller transaction/ORM 隔离、prepare binding/rewrite、UI clipboard/代次/原子替换、最后正式完整校验和假能力执行，分别属于后续卡及最终验收；此 diff 不证明这些全局保证。
- ⚠️ Task0 guard/sentinel 边界、既有 frontend coverage 范围和七维最终同快照验收未在本卡重复审计；本卡记录明确 `P6_ALLOW_PG=0`，不作为 PG/integration/真实网络/LLM 验收结果（`task-2/final-unit-01.command.json:3`、`task-2/implementation-report.md:55`）。

### Strengths

- ✅ 精确私有接口与 frozen dataclass 均具备：`app/workflow/validation.py:2121`、`app/workflow/validation.py:2129`、`app/workflow/validation.py:2243`；`app/workflow/snippet.py:42`、`app/workflow/snippet.py:83`、`app/workflow/snippet.py:189`。对应测试直接断言 dataclass 不可重赋值与 input/ctx 隔离（`tests/unit/workflow/test_snippet_export.py:142`、`tests/unit/workflow/test_snippet_export.py:277`、`tests/unit/workflow/test_snippet_export.py:315`）。
- ✅ 容量前检在 model/topology/nesting 前执行；单图、扩选、必要 provider/selected child 的不可变 snapshot 节点/边数均参与预算，路径按 workflow_id/version 去重；有限 JSON/cycle 也在递归 copy/nesting 前检查（`app/workflow/snippet.py:51`、`app/workflow/snippet.py:97`、`app/workflow/snippet.py:121`、`app/workflow/validation.py:2175`；测试 `test_snippet_export.py:297`、`:303`、`:330`、`:434`、`:470`）。
- ✅ owner/body 扩选保存源节点顺序，正式 analyzer 负责缺成员/归属冲突/嵌套/fan-out/body-edge 判定；证明消费完整 parsed/prepared 原图及 reverse proof cone，未裁边修入口或制造前驱（`app/workflow/validation.py:2162`、`:2199`、`:2268`、`:2272`）。既有 analyzer 保留所有 incident 原边与 opaque outgoing boundaries（归档 topology 快照 `sources/0d04ec6a71ee0896a26b9b5af9086466f56de2647a04634fd63c013f20c19080.txt:463`、`:506`），测试证明 downstream/cross-body/相关歧义/非法边端点拒绝（`test_snippet_export.py:42`、`:118`、`:366`）。
- ✅ source_only 没有给 selected 子流逃逸：只传入 `needed - selected_set`，完整所选配置由默认 config parser 解析，再校验真实 mapping 和子流历史路径；源 provider 只需输出事实，但其必需 snapshot 仍计容量（`app/workflow/validation.py:319`、`:2259`、`:2318`；`app/workflow/snippet.py:114`；`test_snippet_export.py:393`、`:434`、`:470`）。
- ✅ 三个新增私有 scope 参数均维持原默认行为：`_subworkflow_config(source_only=False)` 解析完整原 config；`_node_ref_sites(mapping_without_child=False)` 仍要求实际 child 契约；`_check_loop_configs(node_keys=None)` 检查全体 loop（`app/workflow/validation.py:319`、`:1093`、`:1195`；直接 default-call 回归 `test_snippet_export.py:448`）。独立 AST 对照确认 baseline/final 的 14 个 public functions/classes 完全相同；归档既有验证/catalog 回归 491 passed（`task-2/green-regression-01.log:23`）。
- ✅ raw 导出仅在深复制副本显式 pin、同步 selected child outputs，ordinary config 不扫描或推断；原 absent/default=null 与 nested declarations 通过字段提供状态 serializer 保留（`app/workflow/snippet.py:205`、`:211`；`test_snippet_export.py:142`、`:167`、`:277`、`:491`）。
- ✅ 正式值位置通过共享 ref 提取/解析；保留 internal edges 的 operands 才形成 uses，边界/END 仅有无 condition 描述。relative uses 重编号一次，full path 首次出现顺序去重，internal/generated 不列外部 dependency（`app/workflow/validation.py:2207`、`:2325`；`app/workflow/snippet.py:156`、`:216`；`test_snippet_export.py:31`、`:50`、`:215`、`:242`、`:376`）。
- ✅ metadata 只复制 type/fields/key/required/description，不复制 values/default/secret env/provider；未知 config/secrets/free meta 类型为 None，parent/child actual paths 不折叠（`app/workflow/snippet.py:146`、`:171`；`test_snippet_export.py:215`）。具名 state metadata 风险检查只读取 `app/workflow/outputs_contract.py:142` 的 helper：它仅 deepcopy/normalize default，未创建能力、读取客户端或修改 ctx；此值没有进入 metadata DTO。

### Issues

#### Critical (Must Fix)

- **C0：无。**

#### Important (Should Fix)

- **I1 — 导出对真实 v2 ui_layout 的节点位置读取错误。** `app/workflow/snippet.py:226` 读取整个 raw.ui_layout，`:234` 把顶层键当 node key 筛选；但实际草稿保存/读取位置在 `ui_layout.nodes[node.key]`（`agent-web/src/workflow/v2Graph.ts:156`、`:250`、`:258`、`:261`）。因此选择普通节点时正常画布坐标丢失，snippet.layout 成为空；合法节点 key 为 `nodes` 时可能把所有节点位置误当该节点的 record 收入片段。该卡 fixture `tests/unit/workflow/snippet_fixtures.py:36` 使用了扁平 ui_layout，`test_snippet_export.py:277` 只覆盖这个测试自造格式，掩盖生产格式错配。修复应复用现有 v2 草稿布局事实，从 ui_layout.nodes 抽取所选节点 map，保留所选记录扩展数据；用真实 v2-shaped draft 覆盖普通导出、loop 扩选、合法 key=nodes、无布局和源隔离。若仍需兼容扁平历史格式，应明确规则并单独测试，不能从测试 fixture 推断正式格式。此项属于当前导出正确性，而非仅 Task5 待做 UI 行为。

#### Minor (Nice to Have)

- **M1 — 验证输出仍有 4 条既有弃用 warning。** `task-2/final-unit-01.log:195`、`:200`、`:204` 和 `task-2/coverage-export-final.log:28`、`:33`、`:47` 记录 `react_node.py:132` 的 create_react_agent 弃用 warning；最终并非 pristine output。此 warning 来源未被此卡修改，不扩大 Task2 修复范围；controller 应继续保留已知限制并在合适卡迁移/处置，不用忽略过滤把日志伪装为无告警。
- **M2 — 新增 proof 的 output-provider 与 selected Python 分支缺乏直接 export 回归。** 实际 final coverage 将 `app/workflow/validation.py:2233`、`:2234`、`:2279`、`:2288`、`:2293`、`:2294` 标为 missing。已有 child-Python 与普通 node refs 测试不经过这两个新的 source-adapter 入口。门槛已经满足，此项不以“覆盖不够”阻断；可在布局修复的限定测试中补正/反例，以防新作用域边界错误被旧 full-validation 回归掩盖。

### Checks and Evidence

- ✅ 审查对象固定 BASE `be15c24cee82a23755a5b3221af7f9bc519586cb` / HEAD `4273fff5da8998ea316c048272291f5f33439074`。完整 package 的 90 sections、40 唯一 source snapshots 分段登记/读取；产品/test hunks、manifest/log、历史功能 delta 按来源去重审读，重复完整历史快照不重复逐字输出。未执行 git 命令，不修改产品/index/HEAD；只写本评审报告。
- ✅ 独立核算 added lines：直接解析评审 diff 的 hunk 新行号，与 `task-2/coverage-export-final.json` 实际 executed_lines ∪ missing_lines 相交，未复用实现者的 changed-line 结果或 old-file coverage 作为分母。snippet **140/145=96.55%**；validation **133/143=93.01%**；合计 **273/288=94.79%**；每个非零变更产品文件 ≥80%。`task-2/changed-line-coverage.json:1` 与独立结果一致。
- ✅ 未覆盖新增 executable lines 独立结果：snippet 117,197,239,240,241；validation 2177,2233,2234,2249,2252,2279,2288,2293,2294,2310。coverage.py 7.15.2 / branch_coverage=false，故这是要求的 executable-line coverage，不声称 branch completeness（`task-2/coverage-export-final.json:1`）。
- ✅ 由原日志核对最终 **3752 passed / 442 deselected / 4 warnings**、coverage **635 passed / 4 warnings**，以及 lint/typecheck exit 0；命令各有 `source_changed_during_command={}`（`task-2/final-unit-01.log:204`、`task-2/coverage-export-final.log:47`、`task-2/final-lint-01.log:2`、`task-2/final-typecheck-01.log:2`）。
- ✅ RED 的 missing-interface exit2、child nonfinite/cycle 2 fail、provider capacity 1 fail、pin notice 1 fail 与对应 GREEN 已归档且可读；interim lint/typecheck 和 verifier 原失败也保留（`task-2/red-export-01.log:22`、`task-2/red-child-shape-01.log:168`、`task-2/red-provider-capacity-01.log:74`、`task-2/red-pin-notice-01.log:50`、`task-2/final-evidence-verify-01.log:4`）。
- ✅ 40 归档 snapshot 的 bytes 均与文件名 SHA256 相符；当前四 owned source fingerprints 与 final 归档相符。独立 AST 对照确认 public validation API 未变；runner 历史唯一功能 delta 是 SOURCES 添加 verifier inventory，未替換 product runner 算法。controller 的 441-reference audit 是来源完整性补证而非代码正确性依据（`controller/task-2-evidence-integrity.json:4`）。
- ✅ 本席没有重复 unit/coverage/lint/typecheck，没有运行服务、DB、真实网络或 LLM。具名跨层检查仅读取 v2Graph 布局读写调用点；已有 Task0 guard/EXP/catalog/type contracts 的原快照及结果作为证据，不重新做全量验证。未派子代理。
- ✅ I1 的一次离线可执行 probe 已由独立 SPEC 席运行并归档，本席只读核对，未重复执行（`reviews/task-2-spec-layout-probe.md:14`、`:36`）。真实输入 `ui_layout.nodes.copy={x:110,y:90,plugin:{default:null}}`，观测 `report.ok=true`、`snippet.layout={}`、`issues=[]`、command exit0；exit0 是观测命令成功，不能视为产品正确性通过。`spec-p6-03-snippet-copy-paste.md:98`、`:103`、`:230` 的 selected layout records/extra data/relative coordinates 要求进一步绑定 I1。

### Assessment

**Spec verdict：❌ Issues found。**

**Task quality：Needs fixes。**

**Reasoning：** 原作用域与 scope-default 兼容实现清晰，容量、raw/pin 隔离和无值依赖均有真实行为测试及合格变更行覆盖证据；但实际 v2 草稿布局被错误投影，当前成功导出不可可靠支持计划要求的布局复制。先闭环 I1，再以限定修复 diff/同源证据复核；M1/M2 与跨卡边界继续显式保留。
