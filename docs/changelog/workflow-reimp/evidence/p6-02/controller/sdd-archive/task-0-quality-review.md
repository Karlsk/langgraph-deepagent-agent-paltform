# Task 0 独立质量复核

**Spec compliance：实测功能范围 PASS；质量门禁 Needs fixes。Critical 0 / Important 1 / Minor 1。EXP-P6-02 保持 OPEN，控制器综合核查后才可决定关闭。**

范围：BASE `1835b11` → HEAD `122d2a3`，仅 Task 0 / EXP-P6-02。已阅读 task-0-brief、global-context 的全部绑定原文、实施报告、契约席报告，并分块阅读 5005 行 review package 的提交/stat/全部 diff。初次合并输出、末段大块输出发生截断，均补读缺失范围后才作判断。没有读取整段计划、派代理、重复全量测试或改动产品/index/HEAD；仅新增本席报告与诊断源码副本。

## Strengths

- `tests/unit/workflow/test_p6_debug_exploration.py:261`、`:275` 使用真实 factory → BaseNode.build_runnable → invoke；`:140` fake 限于 BaseChatModel 的生成边界，callback manager、WorkflowCallbackHandler、SDK 和 resolver 都真实。没有手工回调，也没有把子 runner 换成预制结果。
- 测试 `:266`–`:272` 同时设置真实私有 cursor 和真实执行视图；`:339`–`:353` 检查 recorder 收到的 metadata、输入、输出与唯一 selected activation；`:688`–`:693` 用非零轮次和字面 ref/template 样例区分 off-by-one、默认值假通过、二次解释与副本污染。
- 测试 `:362` 的 Barrier 强制两个模型调用重叠；`:398`–`:419` 逐根匹配 trace、span、usage、callback 次数和不同 deadline。断言不依赖 recorder 的并发完成顺序。
- 测试 `:561` 注册冲突 current child@9，`:563` 给精确 facts；`:576`–`:632` 验证 child@2 → leaf@3 的真实 serial/Send loop、完整 LLM→Python 子图、父链/子 run ID/执行身份/期限。最新版本回退、父游标污染和 fake 子输出会改变受断言结果。
- 测试 `:325` 的非空原 run/stack sentinel，`:278`–`:282` 的全部受测 ContextVar/OTel 对象身份比较，以及 `:462` 单 worker 失败后再成功，验证有效的 finally 配对。`:663`–`:670` 使用 Event 与可控单调时钟证明迟到同步调用仍在运行，超期后保留真实诊断值而不能返回成功 updates。
- fixture `:185`–`:203` 在启用 SDK 前安装 in-memory exporter、sync MockTransport，保存 singleton/provider/settings 由 monkeypatch 恢复。外层 Python 工作线程使用 ThreadPoolExecutor 上下文关闭，阻塞测试 `:666` finally 释放 Event，Barrier/Event 的 10 秒限制避免探针失配无限等待。
- 当前同快照原始命令为真实可读证据：`focused-final-3.log:389` 12 passed，`unit-final.log:46` 3180 passed/418 deselected，`lint-final.log:2` 与 `typecheck-final.log:2` 为通过；compileall 配合 JSON exit=0。独立只读校验 55 项 manifest 与最终五条命令所有 source hash，零 missing/mismatch。测试 hash 为 `b353a3c722dd11806a3d18d2ecbb63be30a34b91c87e0f93f3d01cb6f4803933`。没有为确认已通过证据重跑 suite。

## Issues

### Critical

无。

### Important · I1：offline_sdk fixture 遗留 SDK prompt cache 后台线程

**定位：`tests/unit/workflow/test_p6_debug_exploration.py:209`–`:212`，主要遗漏在 `:211` 的 resource.shutdown 调用。**

fixture 每次把 LangfuseResourceManager._instances 换成新空表，再创建真 SDK；退出时只调用 resource.shutdown 和 provider.shutdown。这不是完整 SDK 资源退出：已安装 `langfuse/_client/resource_manager.py:269` 创建 PromptCache；`langfuse/_utils/prompt_cache.py:149` 创建 task manager，`:85`–`:90` 启动独立 daemon PromptCacheRefreshConsumer 并单独注册 atexit；resource manager 的 shutdown `:411`–`:419` 只 flush provider 并 join media/score consumers (`:360`–`:397`)，从未关闭 prompt task manager。

一次限定实测直接进入原 fixture、在线程池执行一个真实健康 root，再退出原 fixture。退出后 **PromptCacheRefreshConsumer Thread-2 仍 alive=true/daemon=true，prompt consumers alive=[true]**；诊断随后显式调用该 task manager.shutdown 后新线程清零。它不是请求 ContextVar 泄漏，却会在每个 SDK fixture case 后累积线程、prompt cache/atexit 强引用，并让“退出作用域完成隔离”的配方不可信。本 EXP 的后续长时间进程/测试并发使用不能依赖这种清理。11 个 fixture case 都走这个清理路径，其中纯 Python body 也创建 SDK。

修复应对本 fixture 新建的每个资源显式 shutdown prompt_cache._task_manager，随后退出原 resource/provider 和 sync HTTP client；为这些新建后台消费者保留明确的退出断言。把资源创建及 cleanup 放在可覆盖初始化失败/测试失败的作用域，避免其中一个 cleanup 抛错跳过其余清理。已安装 resource_manager `:224`–`:232` 还独立创建 async HTTP client，`:411`–`:419` 并不关闭它；本探针未使用它、未建立异步连接，不能声称泄漏了已打开网络 socket，但 fixture 应一并关闭自己创建的客户端，明确拥有权。

这是本任务新测试引入的可复现资源问题；即使计划指定使用真 SDK，也不能免除 fixture 清理质量。此项修复并经限定验证后才能批准 Task quality。

### Minor · M1：成功探针仍产生 No active span warning，最终通过日志隐藏了它

**定位：`tests/unit/workflow/test_p6_debug_exploration.py:248` 的真实 _workflow_trace 调用；`docs/changelog/workflow-reimp/p6-02-exploration.md:71` 的历史警告边界描述。**

同一次限定诊断为一个正常成功 root 捕获两条 Langfuse WARNING，都是 `Context error: No active span in current context...`。未修改的宿主 `_workflow_trace` 在建 workflow_run observation 之前读取 current trace/span (`app/core/workflow_tracing.py:111`–`:112`)；已安装 SDK `langfuse/_client/client.py:2329` 和 `:2362` 调用 `_get_current_otel_span`，它在 INVALID_SPAN 上 `:1468` 记录警告。该行为在当前最终源码仍存在，并非仅历史 harness 故障噪声。

真实 span/usage/父链断言仍有价值，因此这个 warning 不推翻功能可行性。但 `-s` 不关闭 pytest 日志捕获，成功 `.log` 中未出现 warning 不能证明警告已消除。建议本 Task 的测试用 caplog 明确断言这一已知根入口观察及数量，将其写进探索边界；或者在保留真实调用/根身份语义的前提下明确配置预期日志。无需为此越界改产品，也不要默默全局屏蔽 SDK warning。报告不得把成功输出等价为警告全无。

## Focused checks 与可信边界

1. **SDK 清理风险的一次 unchanged 检查**：只查 resource_manager 的创建/shutdown、prompt_cache 的线程启动/shutdown，以及 async client 创建接缝，具体行号见 I1；结论由单次诊断证实。
2. **警告是否仍存在的一次 unchanged 检查**：只查宿主 `_workflow_trace` 的 current-id 读取和 SDK 的相应 current-span 函数，具体行号见 M1；结论由同一诊断日志捕获证实。
3. **recorder 是否吞掉/伪造真实 metadata 的一次 unchanged 检查**：读取 `tests/unit/workflow/test_registry_recorder.py:25`–`:54`，它只是 append/deepcopy 和可选故障；Capture 的真实 finish_node 捕获由 `test_p6_debug_exploration.py:96`–`:104` 加锁串行化。fake recorder 没有补造 span/tokens/身份，断言的值来自模板。开始记录 list append 在该 Python 3.13 CPython 用例下不改变这里的断言辨别力；没有声称一般 recorder 已具跨解释器线程安全保证。
4. **唯一 app 诊断命令**：`env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python /private/tmp/p6-02-quality-diagnostic.py`，exit 0，当前测试 hash b353a3c7…；未调用网络/LLM/DB。它不是 suite 复跑，只创建一次原 fixture 并执行一个受控健康根，回答当前证据未包含的线程退出/捕获日志问题。完整诊断源码保存于同目录 `task-0-quality-diagnostic.py.txt`；准确观测保存于 `task-0-quality-diagnostic-observations.json`（这是工具输出摘录/复核记录，**不是冒称完整原始 stdout**）。诊断 finally 清掉自己观察到的 prompt 线程并关闭该 fixture 的 async client，最终新增线程为 []。
5. **guard 边界**：`evidence/p6-02/task-0/network-guard.py.txt:45`–`:56` 限定 DNS/socket/Python audit hook，`:9` 的 native psycopg 检查阻断普通 P6_ALLOW_PG=0 路径；`sdk-smoke.py.txt:16`–`:35` 覆盖实际 httpx/OpenAI transport。MockTransport/内存 exporter 是受测离线接缝，不能证明任意原生二进制网络隔离。`p6-02-exploration.md:33` 已准确限定。日志中的 actual_network_connections=0 是断言式烟测摘要而非包捕获计数，不扩张其可信边界。
6. **原始环境证据边界**：`evidence-runner.py.txt:12` 把 environment 字典写为固定预期配置，`:14` 运行完整 wrapper；此字典不是运行进程自报全部 env。wrapper `:3`–`:9` 和各命令真实 argv 可以核实列出的覆盖变量与 readiness，不能由该字典推断其他环境变量不存在。最后命令 source hash 与现文件匹配，失败 hash 和当前源码不匹配是已记录的历史差异，不是失败证据损坏。

## ⚠ 无法仅本 diff 核实的项目

- **历史失败完整源码可恢复性**：`focused-1.command.json:65`、`focused-sdk-diagnostic.command.json:66`、`focused-3.command.json:65` 是各历史测试 hash；diff 只有最终完整测试。契约席 `task-0-spec-review.md:45` 已要求控制器核查另有完整历史快照/对象/archive。母代理说明正在处理，本席没有重复扩大搜索，也不把尚未核实当不存在。源快照要求不能靠 final PASS 免除，关闭前应把实际恢复路径与 hash 核验写入控制器证据。
- **全部 ContextVar 非空 sentinel 恢复**：测试 `:57` 与 `:241`/`:282` 验证列出的原对象，body `:325` 只额外给 run/stack 非空原值。这足以证明所观测请求作用域的成对复位，但不能排除未列出的变量、未受测非空上游对象被错误重置为默认值；本席未把它升级为本卡未要求的缺陷。未来真实 HTTP worker/collector/active facts 入口隔离仍必须重复验证，不能把此 EXP 当全生命周期验收。
- **产品/平台范围**：`p6-02-exploration.md:72` 明确未实现 root RunResult、DTO/容量/只读 DB/HTTP worker 等，`:71` 不证明 Langfuse 平台联调。Task 0 的 offline SDK 父链/usage 不能替代这些后续 TC 验收。

## Assessment

**Task quality：Needs fixes。** 真 Runnable/SDK/子图探针具辨别力且最终同快照执行证据可信；I1 是已证实的测试 SDK 资源泄漏，必须修复。M1 应如实捕获并记录。历史完整源快照继续由控制器核查，EXP gate 仍 OPEN，本席不执行关闭。
