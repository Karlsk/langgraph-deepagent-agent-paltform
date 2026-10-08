### Spec Compliance

- ❌ **SPEC: Issues found** — Task 0 Step 1 的未守卫子进程拒绝门禁不成立。final Python guard 允许组合 `-ES`，实际 child 跳过 sitecustomize（I1）。三个配方本身符合 Task 0；EXP 应保持 OPEN。
- ⚠️ Cannot verify: 首次 `guard-smoke` 的确切当次 smoke 源码不可从 retained evidence 证明：`docs/changelog/workflow-reimp/evidence/p6-03/exp/guard-smoke.command.json:10` 的 probe_sources 为空；`docs/changelog/workflow-reimp/p6-03-exploration.md:22` 明确承认源码后来被替换。历史证据限制不能被写成完整复现。最终 smoke/全套重跑另有完整快照，因此该历史限制本身不否定最终配方行为，也不证明实际联网。
- ⚠️ Cannot verify: 真浏览器 CSS/像素布局、产品 API/事务/容量/正式拓扑及六张产品卡验收不属于本卡已证明内容；见 `docs/changelog/workflow-reimp/evidence/p6-03/exp/implementation-report.md:109`。CONTRACT §7/§13、p6-progress 的最终 CLOSED 同步由 controller 在两席通过后完成，本轮不作为 implementer 遗漏。

### Strengths

- `tests/unit/workflow/test_snippet_exploration.py:80` 使用真实 Node/FieldDef，七种 node type 的 absent/null/falsy/nested defaults 经 JSON 重解析保持存在性；未知 config 的深层内容保持，普通 model_dump 的既有 null 行为有明确负对照（:89–101）。没有复用 P6-02 任意 selector serializer。
- `tests/unit/workflow/test_snippet_exploration.py:104` 从实际 WorkflowDefinition annotation/FieldInfo 逐组件解析空目标，再用真实复制节点普通 model_validate；没有假 node/entry，原 empty-definition 拒绝仍被断言（:123）。仅证明 parse 可行性，未伪造正式图有效性。
- `tests/unit/workflow/test_snippet_exploration.py:38` 先正式提取/解析原路径再一次变换；:129–160 覆盖内部冲突 key、外部 target 不级联、父子完整 binding、转义原字节、静态/default/label 不改及正式 node/edge 值位置。:135 的旧 helper 控制保持旧行为，未修改产品 helper。
- `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts:90` 的 Control 点击、:113 的 Shift pointer 框选、:132 的 d3 mouse drag 真正经过 mounted VueFlow；没有手动 emit selection/position。:9–32 仅补 Happy DOM measurement。:54 的 derived-selection watch 避免 nodesChange 默认 apply 之前的 stale 读取；:102–110 证明 textarea 草稿、配置焦点和临时选中集合分离且 applyV2Graph 不写 selected。
- `docs/changelog/workflow-reimp/evidence/p6-03/exp/backend-probe-coverage-sandbox-bootstrap.py.txt:9` 固定实际 worker 路径和 SHA，:17 的每个 isolated child 在 unchanged worker 启动前实际拒绝 DNS/socket/subprocess；`backend-probe-coverage-sitecustomize.py.txt:86` 的原 worker 适配限定 argv/env/source，bootstrap SHA 亦校验（:71）。这个 isolated-worker 特例本身窄且可追溯。
- `docs/changelog/workflow-reimp/evidence/p6-03/exp/installed-dependencies-02.log:3` 记录真实 installed versions 和公共 source SHA；本审查逐项核对 DSL/ref/sandbox/worker/v2Graph/installed VueFlow/两个 lock 的当前 SHA，八项全部相符。完整包 SHA 和 212 个去重对应均校验一致，去重未隐藏非相同源码。
- `docs/changelog/workflow-reimp/p6-03-exploration.md:3` 与 `docs/workflow-reimpl-plan/spec/api-exploration-1x.md:646` 正确保留 OPEN，明确 EXP 不代替产品验收。diff 没有产品、锁文件、普通 serializer 或 public signature 改动。

### Issues

#### Critical (Must Fix)

- 无。

#### Important (Should Fix)

- **I1 — child bootstrap 允许列表可绕过，阻断 Step 1。** `docs/changelog/workflow-reimp/evidence/p6-03/exp/backend-probe-coverage-sitecustomize.py.txt:76` 仅把 argv 元素与 `-I`/`-E`/`-S` 完全相等比较；`backend-probe-coverage-frontend-guard.cjs.txt:42` 采用相同逻辑。组合 `-ES` 是正常 Python 参数，会忽略 PYTHONPATH 且不加载 site，却被守卫接受。本席无网络 focused probe 的实际 exit=0，child 输出 `sitecustomize_loaded=false, ignore_environment=1, no_site=1`，parent guard SHA 为 final manifest 同一 `69bc797db323939e92e9d4526b7579d74369e64e681f6b7743882990f6f2aa17`（`final-unit.command.json:15`）。这与 `p6-03-exploration.md:16` 的“unguarded children”拒绝结论冲突。不能因现有 smoke 的独立 `-I` 被拒绝就声称子进程门禁成立；实际网络未测试、未发生。
- **I1 修复边界。** 对允许的实际 Python 工具调用实施可信 interpreter/完整旗标解析或更窄固定 argv 策略，拒绝组合旗标和 shell 执行绕过；Node→Python 同步修复并加入无网络 child-bootstrap refusal 回归。审查还发现 Node guard `backend-probe-coverage-frontend-guard.cjs.txt:46` 的 shell 许可未核实 child NODE_OPTIONS/PYTHONPATH，:58 仅按 basename 放行 esbuild，未限定已安装工具路径/source，且不拒绝 options.shell。Python :75 仅按 python 名称前缀认可解释器。这些静态允许条件也应收紧到声称的实际本地工具范围；固定 isolated worker 的 SHA 特例可保留。修复后只需与受影响验证命令相关的守卫/配方重新归档，不应靠人工“不会调用”关闭门禁。

#### Minor (Nice to Have)

- **M1 — 历史 provenance 缺口必须保留。** `guard-smoke.command.json:10`、`baseline-unit.command.json:10` 缺少 guards/wrapper/smoke 当次 manifest；`guard-smoke-02.command.json:10` 只保留两个测试快照。最初 smoke 源码没有可证明的 contemporaneous snapshot。final guard/suite manifests 所引用快照全部验 SHA 成功，早期 runs 仅可作为已明确受限的历史记录；不能把模板或事后 reconstruction 写成初次当时源码。当前文档已透明说明，无须为了补历史运行反复重跑全套。
- **M2 — 测试输出不是 pristine。** `probe-frontend-05.log:9`、:12、:15（最终 coverage run :6/:9/:12 同样）产生新 mounted 探针的 VueFlow CSS warning。当前 geometry fixture 足以证明事件配方，但不是真实 CSS 呈现。全量既有 warnings 另见 `final-unit.log:196` 的四个 create_react_agent deprecation、`frontend-full-final.log:415` 的 localstorage-file 和原 Vue stub/container warnings；`frontend-build-02.log:7` 有 PURE 注释、:20/:23 的既有 dynamic/static import，以及末尾大 chunk warning。建议以后消除可避免的 probe setup warning；不把这些继承告警当成本卡产品回归。
- **M3 — 前端测试源码 coverage 不可量化。** `frontend-probe-coverage.log:25` 为 0 且 `frontend-coverage/coverage-final.json:1` 为 `{}`；该 provider 排除测试模块。报告未假称达到 ≥80%。Task 0 没有 production changed-line denominator；后续产品卡仍须独立满足前后端 changed-line/per-file 门禁，本轮结果不得用测试通过数替代覆盖率。

### Checks and evidence audit

- 以 logical diff 分块审查全部唯一源/探针/guard/runner/记录；重复源块参照 canonical。完整包 `.superpowers/sdd/2026-10-08-workflow-p6-03-snippet-copy-paste/review-f7765fdc..7a09a63a.diff` SHA256=`fc104391db575388ed711736154030b55603cd78af37992960d6cb022fcf9d2b`，与 dedup index 相同；212 对 added-content 均逐对字节等同。
- 逐 run 核对 28 份 command manifest 的 cwd/argv/baseline/exit 和原始日志结果；所有 manifest 引用的 retained snapshots 均验 hash 一致。guard-smoke-final 的原始输出与 guard-smoke-02 同内容 canonical 相符。已读失败诊断原始关键帧：baseline-unit 的 sandbox Popen refusal、前端 stale-selection/不存在 adapter/threshold/measurement、pyright sys.path 拒绝、platform uname 拒绝及 ResizeObserverEntry 型别错误；没有把这些当作产品 RED。

| run / manifest 与 log 同 basename | exit | 原始结果 |
|---|---:|---|
| guard-smoke | 0 | 12 checks；历史源码缺口 |
| guard-smoke-02 | 0 | 17 checks；仅测试快照 |
| guard-smoke-final | 0 | 17 checks；9 源快照 |
| frontend-guard-smoke | 0 | 12 checks；9 源快照 |
| frontend-guard-smoke-final | 0 | 14 checks；9 源快照 |
| baseline-unit | 1 | 21 failed / 3584 passed / 442 deselected / 4 warnings |
| baseline-sandbox-recheck | 0 | 1 passed；早期测试快照 |
| probe-backend-01 | 0 | 16 passed；测试源码快照 |
| final-unit | 0 | 3621 passed / 442 deselected / 4 warnings；9 源快照 |
| baseline-lint | 0 | all checks passed |
| baseline-typecheck | 2 | 349 errors / 13 warnings |
| baseline-typecheck-02 | 0 | 0 errors / 0 warnings |
| installed-dependencies | 1 | reporting uname child refused |
| installed-dependencies-02 | 0 | versions/source hashes recorded |
| probe-frontend-01 | 1 | npm fixed shell refused |
| probe-frontend-02 | 1 | 3 failed |
| probe-frontend-03 | 1 | 1 failed / 2 passed |
| probe-frontend-04 | 1 | 1 failed / 2 passed |
| probe-frontend-05 | 0 | 3 passed，后续完整测试用最终型别修复源码 |
| frontend-full | 0 | 94 files / 971 passed |
| frontend-full-final | 0 | 94 files / 971 passed；最终源快照 |
| frontend-type-force | 2 | ResizeObserverEntry TS2352 |
| frontend-type-force-02 | 0 | forced type check |
| frontend-build | 2 | 相同 TS2352 |
| frontend-build-02 | 0 | Vite built；既有 warnings |
| backend-probe-coverage | 0 | 16 passed；138/139 statements (99.28%) |
| frontend-probe-coverage | 0 | 3 passed；测试模块 coverage {} |
| diff-check-source | 0 | 排除原始 .log 后 whitespace check |

- **Focused check（未重跑全套，未发起 DNS/socket/DB/LLM）**：cwd 项目根；先 `source /private/tmp/p6-03-env.sh`，再 `P6_ALLOW_PG=0 uv run python`。parent 内实际调用 argv 为 `['/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/.venv/bin/python3', '-ES', '-c', "import json,sys;print(json.dumps({'sitecustomize_loaded': 'sitecustomize' in sys.modules,'ignore_environment': sys.flags.ignore_environment,'no_site':sys.flags.no_site}))"]`。child exit=0、stderr 空、stdout=`{"sitecustomize_loaded": false, "ignore_environment": 1, "no_site": 1}`；parent `sitecustomize.__file__=/private/tmp/p6-03-guard/sitecustomize.py`，SHA 同 I1。前一尝试 `-Es` child exit=0 但 sitecustomize_loaded=true，未把该结果用作绕过证明。
- 本席未重新运行 unit/Vitest/lint/typecheck/build，未运行真实网络/PG/LLM，未修改产品或 git；仅写此报告和同内容归档副本。

### Assessment

**Task quality: Needs fixes. QUALITY: Needs fixes.**

**Reasoning:** 三个真实依赖配方及最终源/命令/结果链可信，scope 未越界；但已复现的 child bootstrap 绕过意味着 Task 0 Step 1 仍未满足，不能关闭 EXP-P6-03 或开始 Task 1。修复 I1 并归档针对守卫边界的真实局部回归后可作限定复核。
