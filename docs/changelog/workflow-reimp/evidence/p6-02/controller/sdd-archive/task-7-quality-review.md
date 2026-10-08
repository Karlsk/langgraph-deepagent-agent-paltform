### Spec Compliance

- ✅ **Task-scoped Spec compliant**：`0e9a0d124d16d1337fc8b63354d520f5e0f11599..30c61528cd9d589b977c66be18fb06264e1d4a6b` 的作者交付满足当前 Task7 实施/证据交接范围；**0 Critical、0 Important、7 Minor**。本结论不是整个 TC-P6-02-07、spec §9 DoD 或七维验收关闭。报告与状态文件把独立复核、整段复核、正式七维和最终文档收口留给 controller，符合最新 handoff；不能按旧 brief footer 把已关闭 Task6 重列 Missing。
- ⚠️ **Cannot verify from this task diff**：Tasks0–6 未修改产品代码的全部契约语义、所有公共签名与业务兼容性，不能仅凭本任务 24 个 PG 用例重新批准。下面逐项标明本次直接证据和 controller 的剩余责任；无论本次 Approved 与否，最终整段复核和正式七维仍必须完成。

### Strengths

- **真实路径与测试替身边界清楚**：`tests/integration/workflow/test_p6_node_debug_product_chain.py:52` 挂正式 `api.router`，只替换管理员/Session 工厂、限流计数和显式模型/工具能力；`:178` 真正运行 Python sandbox，`:257` 使用编译后的串行/Send 子 loop，`:503` 使用真实 React agent/StructuredTool。HTTP 的正式 mock 配置与 SSRF 的窄 DNS 答复没有替换正式安全判定。不存在直接把节点 `execute` 换成恒真结果来证明整条产品链的情况。
- **零写入证据不依赖空审计表**：`p6_debug_pg_fixtures.py:42` 在建 schema 前核验 endpoint/container/label/revision，`:135` 在 SQL 执行前仅捕获动词/表名，`:140` 读取实际事务模式，`:156` 清理前后比较保留 public 的数据/结构/序列；产品测试 `:98` 安装持久化端口 traps，`:124` 比较真实 sentinel registry 定义、版本、编译对象及 edge maps，`:157` 同时断言内容和 SQL 尝试。最终日志包含 24 对一致 digest、23 个 readonly/repeatable-read 观测、24 个 checked_out=0；容量拒绝用例没有事务是实际预期。
- **事务与执行隔离有直接证据**：产品测试 `:65` 包裹真实装配并记录其实际 Session，`:315` 两个请求在模型工厂的 Barrier 上重叠，各自先断言自身读取事务释放，再共同断言连接归还。`:257` 通过独立真实 PUT 写入 child v2 后，新 prepare 选 v2、旧 prepare 仍运行 v1。未把 PUT 的允许写入算入调试零写入区间。
- **断线和释放不是模拟返回值**：产品测试 `:379` 复用的 `tests/unit/workflow/test_node_debug_lifecycle.py:66` 驱动实际 ASGI receive/send、真实 request cancellation/OSError、线程 start/finish 和 `NodeDebugWorkers._active`；四个成功/失败 × loss/cancel 组合仅替换 sandbox 工作内容。`:395` 等待实际同步工作超期返回，检查 failed/TIMEOUT、耗时及 worker 释放。
- **跨端保留原草稿**：`agent-web/tests/views/workflow-p6-node-debug-cross-path.spec.ts:22` 从 original_definition 挂载真实面板与 Axios/request 层，检查 prepare 正文、规范化 snapshot/hash/bindings、原 sandboxed=false 草稿不变、三种状态/树条数、预算+15秒与无 Storage.setItem。后端生成样例的 app 源码与最终 app 源码逐条 SHA 比较无差异；当前 prepare 全对象比较通过。
- **隔离修复有反证与真实子进程证明**：`isolation-guard.py.txt:115` 在 launch 前检查环境、bootstrap hash、解释器参数；`reset-child-probes.py.txt:15` 的负例在创建 marker 前被拒，`:45` 真实复制 reset CLI 的 dry-run/apply 均在空自有 schema；`isolation-probes.py.txt:16` 覆盖两种 SQLAlchemy driver、native/pool/async saver、缺表不回落 public、FK/default/sequence/type/version ownership。最终 broad 记录的三种 driver 均指向同一个自有 schema。
- **有界性能结论与实现边界一致**：`performance.py.txt:29` 使用同样的 768-byte UTF-8 payload，在 128/1024 activations、并发1/4下比较实际 JSON bytes，额外1000次拒绝后所有计账集合不增长；`:48` 检查真实 worker 的 collector weakref 释放。没有把这些毫秒数当生产模型延迟、SLO 或 RSS 硬限。

### Binding requirements and evidence

下表路径未写前缀的验证 helper/日志均在 `docs/changelog/workflow-reimp/evidence/p6-02/task-7/`。`P` 指 `tests/integration/workflow/test_p6_node_debug_product_chain.py`，`F` 指 `tests/integration/workflow/p6_debug_pg_fixtures.py`。

| Binding requirement | 本任务直接判断及位置 | CannotVerify / controller 应核对 |
| --- | --- | --- |
| 仅五类节点、合法 body，loop 容器拒绝，根邻居不执行，P6-03/P7/P8不扩展 | P:178/225/257/315/426/503 覆盖五类、body index7、loop拒绝、坏前驱/未知后继；本任务产品 source diff=0 | 前序完整作用域/ref/topology 规则由整段 reviewer 检查，不以这些代表样例替代 |
| 原表达式/literal、合法引用、默认/null/严格类型、子task完整引导 | P:178 使用原 ref 与含 `${...}` 的字面绑定；P:257 真正子 registry；mounted test:35 保留实际原稿→prepare→execute数据 | default/null、所有非法来源、deep copy、history_text 与完整嵌套闭包在未修改前序代码/当前 unit 中，本任务 diff 无法全面验证 |
| 无定义/版本/引用/审计/镜像/cache/chat/checkpoint写入，无全局registry污染 | F:73/90/135/140/171；P:98/108/124/157；24个 raw PG proofs；checkpoint saver端口和public checkpoint指纹一起检查 | PG fixture 未加载真实聊天会话历史；不能由“表中没有新增行”推出所有读取路径不存在。前序 history/read-port 负例应由整段 reviewer 核实 |
| 精确旧根/子pin，prepare后新PUT不混版，读事务不跨模型 | P:257真实PUT对照，P:315两请求释放；P:225拒绝缺root/base/key/hash | 同子流两版本、已删root的各时点、nested task→task、坏无关子流、环/深度完整矩阵在前序测试，本任务不扩大审查 |
| 正式安全/能力/输出/tracing | P:426保留正式SSRF与sandbox guard；P:503真实React；复用 offline_sdk:188 先安 exporter/MockTransport 再启真实SDK | PG SDK断言是存在span/至少两trace，未单独证明每条run→trace→span→token全部映射；controller需核实当前单测/Task4精确关联断言。真实平台可见性仍NOT_RUN |
| min预算、更短deadline、soft timeout、断线继续、不重跑 | P:395真等待超期；P:379实际ASGI四组合；生命周期原测试:120/132检查active及仅start/finish一次 | min/default600、嵌套更短deadline、finally ContextVar reset的完整分支在未修改前序代码；不从单次1秒用例泛化 |
| request/process/result默认上限、收集时有界、UTF8/nonJSON/truth | P:426的capacity断言读取前零SQL；P:178 process_bytes=1保留真实success与incomplete；performance.py:29检查plateau/bytes | 默认2MiB/1000、精确±1、result另预算、500/10000文本与nonJSON/cycle等由当前unit覆盖，未在Task7 diff再次实现；controller须保留这些映射 |
| 管理员、独立20/min、extra=forbid、4xx/503不执行、200 failed、500交付异常 | P:225/426真实部分拒绝；P:178业务failed=200；P:114仅为PG链禁quota计数并注入admin | 本PG fixture不证明真实auth/rate-limit，不能报告它证明了401/403/429；前序真实路由单测及冻结DTO在整段门禁核对 |
| mounted原稿/真实wire、迟到错误失效、无storage/自动retry | mounted test:22/35/45/52/54 直接证明原稿和成功/失败/incomplete、不storage、专用timeout | late422/401、generation/abort、认证不重发、designer overlay属于未修改Task6；复用当前frontend回归，controller核验映射 |
| public接口/依赖方向不变、top-level imports、日志/重试规则 | Task7没有产品变更；source-audit.py:28/51/59/78 对既有公共签名/重导出/binding/ports/dsl/models及新增imports提供机器证据；新实际.py imports均在顶部 | AST工具对本次选中文件/新增行的检查不是完整语言级API证明；整段 reviewer仍负责冻结表语义和import副作用。无新增重试或生产日志路径 |
| 强制unit/lint/typecheck/compile/frontend/full workflow integration、coverage≥80、零外网LLM | raw final labels均exit0；current源证书覆盖11 gates；backend1585/1643、frontend307/307，每受影响文件≥80；Task7本身无产品执行行 | 不把coverage平均数替代逐文件，也不以guard宣称任意未来代码都安全；实际selected consumer为psycopg async，asyncpg未由本diff全面检查 |
| 逐任务/顺序heavy/持久原始失败/只暂存授权文件/不push等 | 最终heavy序列timestamps不重叠；证据/源字节持久保存，原失败保留；当前diff仅列出的7测试文件及artifact helper/report | 提交动作授权、Rulings完整收集、临时workspace最终清理、最终七维/状态导航收口由controller负责；未把本报告当这些动作证据 |

### Review Focus

- **RF1 迟到响应错误旁路**：Task7没有改 `request.ts/useNodeDebug`，mounted test没有新测晚422/401；⚠️ controller必须保留Task6闭环及当前frontend suite适用性，不能把本次3个goldens当该焦点全覆盖。
- **RF2 隐含写入**：P:108明确拦截 `_refresh_current_definition`；F:90不依赖旧pg_engine；broad先独立迁移/probe再进入旧suite，使用实际native/async/子进程confinement。最终证据可采纳，历史失守见下。
- **RF3 非有限JSON/危险str/巨深对象**：本次性能只测受控UTF8文本，golden只测有限值；⚠️前序投影及当前unit具体分支留整段核对，不能由P:178的incomplete替代。
- **RF4 pin变动混用**：P:257直接证明prepare→新PUT→新prepare/旧execute分离；未把序列化的admin PUT称为“数据库并发写事务压力测试”。其余pin矩阵留前序/整段证据。
- **RF5 身份与上下文**：P:257证明真实child parent_run_id、pin、两个execution_id/iteration；P:426证明body NodeMeta index7，P:315证明双根并发和释放。⚠️精确trace/token和所有ContextVar异常后reset不由这些宽断言单独证明。

### Issues

#### Critical (Must Fix)

- 无本任务当前未关闭 Critical。

#### Important (Should Fix)

- 无本任务当前未关闭 Important。**历史 broad2 为真实重要隔离缺陷，已由当前修复关闭，不能降低为普通fixture噪声**：`task-7-report.md:29` 和私有原始日志记录 copied reset CLI 去掉 PYTHONPATH 后读取 retained public；错误的dry-run返回1，`test_history_reset.py:365` 所在循环立即assert失败，从而未进入apply。`broad-integration-2.isolation.json` 的前后数据/结构/序列指纹相等只说明此次未观察到修改，不能证明当时无越界读取/原guard安全。当前 `test_history_reset.py:347` 保留hash-verified bootstrap，`isolation-guard.py.txt:115` 在缺失/改动环境或isolated解释器/shell启动前拒绝，`reset-child-probes.py.txt:15` 及 final reset-launch/driver/audit记录验证实际修正。最终362通过是新的独立运行；361通过+1失败不作PASS。

#### Minor (Nice to Have)

1. **M1 — golden回归未比较完整确定性响应，未来可能静默漂移。** `P:214–219` 只比较完整prepare和result的status/outputs/process_reasons；若后端将runs/nodes身份字段、failure_reason、diagnostic_outputs、projection_issues、mode等改变，而三项不变，backend检查仍通过，mounted前端仍消费旧JSON。这是新测试的回归防护缺口；当前golden来自同一app源码，不能据此断言当前wire已经不兼容。建议仅归一化随机run/execution ID与duration，再比较整个result（保持跨字段身份对应关系），并加一个删除/改动确定性字段会失败的纯离线对照。

2. **M2 — 全量unit的未关闭SQLite资源警告仍未归因。** `unit-final-2.log:51` 起至`:1927` 有314条ResourceWarning文本记录，末尾`:1941` 报318 warnings（另有归组React警告）；`tests/unit/llm/test_llm_store.py:25–31` 已正确finally dispose，只关闭这一已识别owner缺口。GC触发处不是分配源，不能将其余告警都归到该fixture或声称已无泄漏。影响是测试资源生命周期和新泄漏的可见性；后续在单独定向诊断中用allocation traceback定位各owner、逐个关闭，保留原日志，不添加全局过滤。本任务PG checkout/worker释放有独立断言，尚无证据把这些未归因SQLite告警归为Task7新缺陷。

3. **M3 — 正式React仍走已弃用SDK入口。** `product-final-sequential.log:1276` 的警告指向 `app/workflow/nodes/react_node.py:132`，unit-final-2末尾也保留同类告警：`create_react_agent` 在LangGraph V1弃用、V2删除。当前真实React工具调用成功，但未来SDK升级有兼容风险。以独立迁移任务评估正式替代API并保留max_iterations、callback/span/token和工具调用计数回归；不以测试过滤宣称修复，也不在本Task7暗改正式agent API。

4. **M4 — SDK根span创建前的“No active span”仍是可观测性噪声。** `tests/unit/workflow/test_p6_debug_exploration.py:380–388` 明确期待两条warning并另断言workflow_run span存在；原探索记录`p6-02-exploration.md:71`保留它。它不是当前缺失全部tracing的证据，也不是已修复。影响是每次无active span的ID查询产生误导性warning、掩盖真正关联丢失；controller应给单独宿主/SDK适配事项，避免在合法root初始化阶段查询不存在span，仍保留真实关联验收。不得由offline exporter PASS推断真实平台可见性。

5. **M5 — Node/Vue测试环境噪声尚存。** `frontend-final-2.log:9` 的 `--localstorage-file` 无有效路径、`:96` 未解析router-view、`:120` 起未解析el-pagination，属于实际当前回归输出。影响是环境配置/组件stub不完整，错误更难区分；不能由这些warning推出发生storage写入，也不能反过来据新test的Storage.setItem spy宣称其已解决。应定位Node参数来源并移除/修正，完善各测试的router/pagination注册或stub；保留原始日志。

6. **M6 — 构建主chunk超过告警阈值。** `frontend-build-final-2.log:74–79` 的主index为1,114.56kB（gzip368.43kB），阈值500kB；Designer为318.71kB。构建通过不消除此首屏下载/解析成本风险，也没有生产性能测量支撑“无影响”。后续按实际模块贡献做拆包/懒加载并测量，不仅提高warning阈值。本Task7只改tests，不把现有bundle体积归为本任务新增性能回退。

7. **M7 — 前序serializer标准indexed include/exclude兼容性仍未关闭。** `docs/changelog/workflow-reimp/evidence/p6-02/reviews/task-1-fix-review.md:9` 的原Minor及已保存probe证明 `app/schemas/workflow_debug.py:48` 的strict zip遇 `exclude={"fields": {0}}` 可抛PydanticSerializationError，python/json模式均受影响。Task7未修改该源码，普通完整wire不受影响；本席保留原事实/Minor，不靠作者建议自动注销。controller应在最终triage明确接受边界或安排按原索引处理过滤的限定修复，不重跑旧probe仅为重发现。

### Evidence assessment and readonly checks

- **Diff审查**：完整读取指定 `task-7-complete-codeview.diff` 的22个文件，分块覆盖全部新增/变更源、golden及作者report；文件144,007 bytes、SHA256=`c70e305657b468cf8fb87062006e1129342f2d6946e8250b1a971d6050a79e24`，与review-view一致。未重新生成git diff、未读取862MB canonical全文、未遍历snapshot文件名全集。
- **权威读取**：task-7-brief、global-context全部Global Constraints/Review Focus、handoff、acceptance-context、CONTRACT-v2与live spec；旧footer不覆写最新Task6闭环。作者两份报告的声明按代码/原记录检验，不按recommendation预设严重度。
- **Named risk外部定向读取**：①复用lifecycle是否绕过正式HTTP/worker：读`test_node_debug_lifecycle.py:66–153`；②offline_sdk是否真SDK且先装离线transport、拥有cleanup：读`test_p6_debug_exploration.py:180–240`及warning断言`:380–388`；③formal sandbox的唯一-I子进程豁免是否合理：读`sandbox_worker.py:1–172`，确认自身restricted import/builtins而非任意-I放行；④reset子进程是否仍执行同一脚本与环境、fixture是否破坏public：读diff截断函数相关的`test_history_reset.py:90–151`，结合copy字节断言与actual audit；⑤实际异步consumer：读`test_chat_workflow_sse_checkpoint.py:10/77–103`和pyproject psycopg依赖。旧文档位置`app/core/database.py`与猜测`app/services/workflow/chat_runtime.py`不存在，该次rg不能作为完整asyncpg消费者不存在的证据，故保留范围限制。
- **根证书采纳理由**：读取controller两个checker源及JSON/raw输出。source checker逐blob校验SHA/长度、当前consumer字节、期间stat稳定、私有archive权限/ignore边界；不是仅比较commit标签。49条command、1,820,317 BEFORE refs、33,802 blobs与11 current gates的证书可采纳；7处变化均局限evidence audit脚本，唯一scoped差异是旧backend typecheck没有消费的frontend fixture loader，现有forced Vue typecheck/build已覆盖。首个中断checker空日志/退出143不是PASS；只采纳后续完成证书。未重复运行checker或suite。
- **本席额外只读校验**：用stdlib/hashlib及rich，重算49个raw command日志SHA与9个private/audit relocation的hash/bytes，全部匹配证书；只输出私有incident的模式、长度、测试名与失败摘要，不打印保留数据。核对product-first与product-final-sequential捕获的app SHA无差异；核对最终PG raw的24对digest相等、23项RR/on、24项checked_out=0；核对broad2/final的public前后JSON相等，final连接audit含psycopg/psycopg2/psycopg_async且仅一个schema。没有执行app import、DB、native probe、网络、LLM或pytest/Vitest。
- **当前结果**：`product-final-sequential.log` 24 passed/1 React warning；`broad-integration-final-integration.log:7` 362 passed；`frontend-final-2.log:485–486` 93 files/968 tests；`unit-final-2.log:1941` 3588 passed/442 deselected/318 warnings。forced frontend typecheck、frontend build、backend lint/type/compile各有有效exit0。compiler空日志可由command exit证明成功，不当作缺失输出。
- **覆盖率**：独立controller coverage checker从真实feature baseline f35d569的added lines与当前coverage交集计算，逐文件有source SHA/未覆盖行；backend1585/1643=96.47%，frontend307/307=100%；whole backend13694/15336=89.29%，frontend lines/statements10243/11322=90.46%、functions77.69%、branches88.55%。没有以Task7零产品分母宣称100%，也没有拿PG coverage覆盖unit coverage。
- **原始失败适用性**：product-first的provider factory接线错误导致真实SDK尝试DNS，被guard拒绝；expanded1 barrier/HTTP mock形状/capacity事务预期失败；expanded2默认allow_private_networks=true误设、expanded3 DNS guard→503；这些均为原始FAIL，不是产品RED。最终窄DNS答复只替换解析结果，正式SSRF policy仍拒绝。isolation-proof1的sitecustomize异常被Python忽略、后续cursor/row-factory失败保留；最终fail-closed bootstrap用exit78并有负例。曾并行heavy运行保留历史；当前接受的frontend→build→unit→broad→performance→product-final-sequential按时间不重叠。初次golden生成flag未进入旧动态env allowlist是一项明确历史记录限制，不能补写成原命令已捕获；当前fixture消费/prepare及app字节适用性另有证据。
- **Controller待核对**：完成Tasks0–7全范围review及上述CannotVerify组合；逐项triage M1–M7；保留原reviews/Rulings/失败/private archive和实际权限边界；正式七维报告与最终TC/DoD/navigation/CONTRACT状态提交后才关闭里程碑。当前报告不授权push/merge/deploy、业务库reset或清理旧保留资源。

### Assessment

**Task quality: Approved（7 Minor，0 Critical，0 Important）**。

**Reasoning:** 当前Task7的产品链、零写入和隔离证据由真实执行路径、互补断言及可追溯原始记录支撑，历史实质隔离失守已通过限定fixture seam和启动前guard修复，最终运行证据与当前源码匹配。剩余问题为具体回归防护/既有兼容性与warning债务；本批准只关闭本席Task7质量门禁，不替代controller的整段及七维关闭。
