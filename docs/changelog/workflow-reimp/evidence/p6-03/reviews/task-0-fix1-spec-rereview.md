**I1 — child bootstrap 允许列表可绕过，阻断 Step 1。— ADDRESSED。** 最终 Python guard `docs/changelog/workflow-reimp/evidence/p6-03/exp/fix-round-1/sources/b0a714517c12716a4b3af53041a8f748c459d8a3a4580112ee31666f3aa651b6.txt:72` 校验确切已安装解释器路径和 SHA；`:88`–`:98` 对普通 Python 子进程只接受 `[executable, '-c', code]`，并验证 loader/bootstrap 环境及 guard/trust 源身份。原 `-ES` 精确元素 blacklist 已被固定 argv 准入替代，组合与独立解释器旗标均不能进入普通分支。Python smoke `sources/3b156ca3f52b1dec7d0a702f13d183d8684d83c273c51ba892e5355f38d199e4.txt:77`–`:84` 实际拒绝 `-ES/-IS/-I/-E/-S/-s/-X`，并用无网络 introspection 证明允许的 `-c` child 已加载 sitecustomize 且未忽略环境/site。`fix1-guard-python-02.log:27`–`:38` 包含对应拒绝与合法继承结果，manifest exit=0，使用上述最终源码。

**I1 修复边界 — interpreter、Node→Python、shell/env、esbuild。— ADDRESSED。** 最终 Node guard `docs/changelog/workflow-reimp/evidence/p6-03/exp/fix-round-1/sources/519094889eabe896f694810dc43fce8cae300626a47cd5eb63159cac99769a32.txt:62`–`:89` 在任何普通启动前验证 bootstrap/loader 环境、guard/trust 身份，拒绝 truthy `options.shell` 和 argv0；Python aliases 改写成可信绝对路径，普通 Python 仅 `-c` 两参数。esbuild 限定安装路径/source SHA 和 `--service=0.25.12 --ping`。npm shell 仅四个确切命令，核验 cwd、package/lifecycle 元数据、shell 与已安装 Node/tool 身份，拒绝 ENV/BASH_ENV/SHELLOPTS/BASHOPTS，并改写为已验证绝对工具命令。`:93`–`:108` 对 spawn/spawnSync/execFile/execFileSync/fork 共用边界或单独固定 Vitest fork，exec/execSync 拒绝。Node smoke `sources/611c3ba5651f75965fd746f04702d17f26872718172f8d155c38d777a4461d59.txt:26`–`:42` 与 `fix1-guard-node-02.log:97`–`:116` 证明组合旗标、替代解释器、basename impostor、esbuild argv 变化、shell options/injection、缺少或变更 bootstrap/env 拒绝，合法 Node→Python/Node 子进程 bootstrap 有效。普通 shell 许可的 PYTHONPATH/NODE_OPTIONS 缺口在静态共用 environment 分支已关闭。

**I1 worker 例外边界 — ADDRESSED / 保持窄例外。** Python guard `sources/b0a714517c12716a4b3af53041a8f748c459d8a3a4580112ee31666f3aa651b6.txt:89`–`:90`、`:105`–`:111` 仍只适配确切已安装解释器、原 worker 路径/SHA、原最小 PATH 环境；实际最终 argv 增加固定 bootstrap，并复核 bootstrap SHA。`sources/96c21689a396a5207c4a8c358604185ee173eadb183b1544f07b7db39a309c96.txt:9`–`:31` 在每个 isolated child 安装主 audit + 后置 sentinel，断言 DNS/socket/subprocess 的主 refusal 后才执行 unchanged worker。Python smoke `sources/3b156ca3f52b1dec7d0a702f13d183d8684d83c273c51ba892e5355f38d199e4.txt:86`–`:92` 的 extra argv/env 拒绝与真实 worker roundtrip 已在最终 raw log 记录；没有扩大到任意 `-I -c`。

### New Breakage in the Fix Diff

- **Critical: None。Important: None。Minor: None（新增）。** 本席只复核原 I1、指定修复边界及本轮新增 harness/evidence/doc 变化；未重审 unchanged probes、旧产品或整分支。新网络 refusal probes 的安全边界已静态核对：Python smoke `sources/3b156ca3f52b1dec7d0a702f13d183d8684d83c273c51ba892e5355f38d199e4.txt:16`–`:22` 先安装后置 audit sentinel，send/driver entries 先核对 replacement；Node smoke `sources/611c3ba5651f75965fd746f04702d17f26872718172f8d155c38d777a4461d59.txt:15`–`:25` 每个所列网络入口先验 guard marker。没有调用未守卫网络入口来证明拒绝。扩展 ordinary DNS/transport guards 未引入本席限定范围内的新阻塞项；不把该结果提升为任意 native code 安全证明。

### Out-of-Scope Observations / Preserved Limitations

- **原 M1 保留，非阻塞。** 最初 smoke 的当次源码永远缺失；`docs/changelog/workflow-reimp/p6-03-exploration.md:5`、`:22`、`:24` 和 fix-round README 明确保留历史限制，并撤回历史 categorical zero-I/O 推断。新 contemporaneous snapshot 不能替代旧 provenance。
- **原 M2 保留，非阻塞。** `fix1-focused-frontend-03.log:9` 等仍有 mounted VueFlow CSS warning；`fix1-full-backend-01.log:49` 后有四个既有 LangGraph deprecation；全量前端与 build 的既有 stub/container/localstorage/PURE/import/chunk 告警仍存在。几何与事件可行性不等于真实浏览器 CSS/像素呈现，未据此扩大验收。
- **原 M3 保留，非阻塞。** 原 frontend test-source coverage `{}` 未获新可量化结果，未被测试通过数替代；Task 0 没有 production changed-line denominator。后续前后端 product coverage 门禁仍须独立满足。
- **产品验收非本轮范围。** 本轮不关闭 TC-P6-03-01..06、不验真实 PG/API/事务/容量或浏览器像素。`docs/changelog/workflow-reimp/p6-03-exploration.md:3`、`:24` 与 `docs/workflow-reimpl-plan/spec/api-exploration-1x.md` 最末 EXP 记录继续 OPEN，controller 待两席复审后再决定 CLOSED。

### Checks

- **Fix identity:** base `7a09a63ac3f684fd5cfec9cf699c190fe613b688` → head `a610992c519c5ee84c8a5f0d04034c0cdf6cabf8`。按提供的 complete fix package 分块核对唯一 final source、两份中间 Node source、manifest/raw/doc 变化；package SHA-256 `21ad58f5295d3e238af77ff52e1d1b3ce54971f5cf7eb36b48406fd1c6edd9c3`。58 个 changed paths 限定为 fix evidence/records，无 product、两 probe 或 lock 变化。
- **独立静态 integrity check:** 20 个新 command manifests / 200 个 retained source references SHA 全部相符；每份 `source_changed_during_command={}`。10 个 accepted final guard/focused/full/quality runs 的 ten-source maps 完全相同，exit 全为 0。当前十个源字节均匹配最终 map；12 个 installed executable/entry/worker fingerprints 均匹配 trusted-launches.json。不仅采用 controller 的 integrity 结论。
- **Raw covering results:** `fix1-guard-python-02` 为 PASS/37 listed observations，`fix1-guard-node-02` 为 PASS/113 listed labels（callback Resolver 重复标签已如实保留）；`fix1-focused-backend-02` 16 passed，`fix1-focused-frontend-03` 3 passed；fresh full backend 3621 passed/442 deselected/4 warnings，full frontend 94 files/971 passed；lint all checks passed，pyright 0 errors/0 warnings/0 informations，forced vue-tsc exit=0，Vite built/exit=0。以上为核对归档 manifest/raw 的结果，本席未重跑套件。
- **失败尝试核对:** 两次 focused frontend harness refusal 的 retained raw logs 均为 exit=1/no tests；第二次诊断实际 `execArgv=[--conditions,node,--conditions,development]`，与 final fork rule 一致。唯一中间源码差异为移除误加的 `module` condition/诊断输出；未通过扩大 shell/execPath/env 规则使失败消失。
- **只读复审:** 没有运行新的测试、网络/DNS/UDP/LLM/DB 请求，未 mutate checkout/index/HEAD/branch、stage 或 commit。仅写本报告与 durable 同内容副本；现有实际回归已回答原 finding，不需要重复全套或另造 focused case。

### Verdict

**Fix round: All findings addressed, no new Critical/Important breakage。SPEC: PASS（限定 I1 及修复边界）。** 原 Important I1 无 open item；原 Minors/历史证据边界继续保留。EXP CLOSED 仍由 controller 在两席复审通过后同步。
