# EXP-P6-02 · 既有 Runnable 与请求上下文离线探索

状态：**CLOSED（2026-10-03）：Task 0 探针、独立契约/质量复核及限定修复复核通过，控制器已核查持久证据**。
本记录只证明当前已安装依赖中的接线可行性；不交付调试执行器、DTO、端点或内存 recorder，不能提前关闭 TC-P6-02-04。上位权威为 [CONTRACT-v2 §7](CONTRACT-v2.md#7-探索先行规则r-exp) 与 [P6-02 spec §7](spec-p6-02-single-node-debug.md#7-前置门禁文件范围与任务卡)。

探针：[test_p6_debug_exploration.py](../../../tests/unit/workflow/test_p6_debug_exploration.py)。
完整持久证据：[task-0](evidence/p6-02/task-0/)，命令索引：[commands.md](evidence/p6-02/commands.md)。
实施基线为 `1835b11`（控制器导航/批准记录；产品与 `00b142c` 相同），当前分支 `workflow-reimp`。

## 环境与实际版本

恢复既有 task-8 完整 wrapper/guard，本轮路径为 `/private/tmp/p6-02-env.sh` 和 `/private/tmp/p6-02-guard/sitecustomize.py`。
持久可读源为 `task-0/p6-02-env.sh.txt`、`network-guard.py.txt`，每次命令的 JSON 包含源码 SHA-256。
设置为 `APP_ENV=test`、`LANGFUSE_TRACING_ENABLED=false`、`UV_NO_SYNC=1`、`UV_OFFLINE=1`、
`UV_CACHE_DIR=/private/tmp/p6-uv-cache`、`P6_ALLOW_PG=0`；wrapper 保留指定真实 tokenizer 缓存并在任何 app 导入前验证真实 `cl100k_base`。
未下载、安装或同步依赖，未加载私有 PG 配置、未连接数据库或运行 app.main/lifespan。

| 已安装包 | 实测版本 |
| --- | --- |
| langgraph | 1.2.11 |
| langchain | 1.3.15 |
| langchain-core | 1.5.4 |
| langchain-openai | 1.0.2 |
| langfuse | 3.9.1 |
| opentelemetry-sdk | 1.34.1 |
| pydantic | 2.11.1 |
| tenacity | 9.1.2 |
| httpx | 0.28.1 |

版本由实际 `importlib.metadata.version` 读取并精确断言；历史索引中的 1.0.x 数字不是本次依赖事实。升级后须重新表征此配方，不能直接沿用此 EXP 结论。

负向 smoke 在 app 导入前完成：DNS/socket、psycopg module/class/async/native psycopg2 与 pool connection class、继承 bootstrap 的 Python 子进程全部被阻断；追加 connect_ex、httpx 同步/异步真实 transport 和 OpenAI 真 SDK transport 同样被 guard 阻断。
原始日志 `guard-smoke.log`、`sdk-smoke.log` 均 exit 0。这里子进程证据是继承环境的 Python bootstrap；并不宣称对任意原生外部可执行文件建立了 OS 网络沙箱。

真实 Langfuse SDK 仅在测试 fixture 内启用：先替换 OTLP exporter 为真实 OTel 的 `InMemorySpanExporter`，安装 httpx MockTransport，再创建 Langfuse 客户端、打开隔离作用域；退出时使用 ExitStack 独立清理本 fixture 拥有的 prompt-cache task manager（含 atexit hook）、media/score consumers、同步/异步 HTTP client 和 provider；SDK singleton、OTel provider 与 settings 由 monkeypatch 恢复。初始化开始即捕获本作用域的新 instance，因此 singleton 登记前失败也能清理；嵌套 fixture 不接管原有资源。模型 fake 仅替换 `BaseChatModel._generate`，真实 Runnable、LangChain callback manager、WorkflowCallbackHandler、trace/span/usage 链未被替换，也不手工发 callbacks。

## 实测断言与观察

| 探针 | 当前行为 |
| --- | --- |
| Python/LLM × foreach/while body | 真实 factory/BaseNode.build_runnable 在线程池中调用，公开 `iteration_index=0`、非空 execution_id、`mode=single_node`；loop 容器未执行 |
| 非零 body | 私有 cursor 保存 `index=5`，真实 resolver 与 NodeMeta 同时读到公开轮次 4；包含 `${...}` 与 ref 对象的样例仍为字面量且副本隔离 |
| 两个重叠 SDK 根 | Barrier 确认两条真实模型链重叠；重复 callback 注入经真实合并只产生两个 generation，各自保留 trace、span、usage、父链和原 metadata/configurable |
| pinned 子流 × serial/Send | 根所选 subworkflow → child@2 的真实 loop → leaf@3 的完整 task（LLM→Python）；registry 已有冲突 child@9 仍只执行选中快照；根/子模式、root_run_id、parent_run_id、parent_node_key、sub_run_id、每 activation 身份正确 |
| 子引导与游标 | child 仅接收 marker，leaf 仅接收 marker/index；leaf 的 NodeMeta 无父 loop 轮次，运行栈实际为 draft→child→leaf；child 自己完整引导与输出校验 |
| 期限传播 | 重叠根的期限分别为 15/20；根期限 20、子调用更短期限 13；较晚子期限不能延长祖先，父/子和并发根独立 |
| provider 失败与 soft timeout | 真 LLM 模板异常/超期不发布输出 channel；迟到返回只留 recorder 原始诊断值与 usage；同一工作线程下一次调用成功，身份/span/attempt/tokens 不串 |
| 同步等待 | 开始的 fake generation 阻塞时跨过 deadline，future 仍未完成、无伪 finish；释放后真实返回再由模板抛超期 |
| finally reset | 每次成功/失败/超期后的所有受测 ContextVar 与 OTel 当前上下文按对象身份恢复到进入前值；body 额外保留非空 sentinel run/stack，真实子 registry 同样复位 |

受测上下文完整列表：`_RUN_CONTEXT`、`_RUN_STACK`、`_ACTIVE_DEFINITION`、`_SELECTED_VERSIONS`、
`_RUN_COLLECTOR`、`_NODE_META`、`_LLM_INVOCATION`、`_LOOP_AUDIT`、`_ANSWER_COLLECTOR`、
`_ANSWER_STREAM_POLICY`、`_EVENT_SINK`、`_DEADLINE`、LangChain `var_child_runnable_config`、Langfuse `_current_public_key`，另断言 OTel 上下文恢复。
原始 `focused-final-2.log` 逐次输出 reset 名单、真实 SDK span 树、父子摘要与实际版本。

## 给 TC-P6-02-04 的适配配方

1. 宿主先完成只读快照/能力装配；给请求专属 registry 和同一个请求内 recorder，不能借全局 registry 注册临时根或从 deps 回退到 DB recorder。
2. `_workflow_trace` 包在根生命周期外；持有原完整根草稿作为 active definition。根栈必须从根深度 1 开始；`_selected_versions` 显式绑定本次不可变 `(id,version)` 事实，不能回退当前版。实验使用未来执行器的测试私有接缝，不添加公开方法。
3. 在 worker 中按运行级作用域设置 run、stack、active definition、collector、总 deadline；token 按 finally/ExitStack 成对复位。子 registry 自己建立独立运行上下文并完整 `build_initial_state`、编译图、复核出参。配置 pin 从 active definition 的 caller key 查找，而非从根最新版本查找。
4. 用真实工厂生成所选节点并调用 `BaseNode.build_runnable().invoke`。输入求值与输出闸门保留；不得直接调用 execute 绕过审计、tracing 或 deadline。根不编译前后继/loop/join，不输出整流最终 output。
5. body 的 channel 是 `loop__<loop_key>__cursor`，不是公共 sys merge：内部 `index=公开 index+1`；foreach 可持有单个 `item`，while 不提供 item。为执行视图加入本次 sys overlay，同时 `_audit_loop_channel` 指向同一所属 cursor，才能让输入与 NodeMeta 都正确。实验复用 `LoopNode._iteration_view`，不运行 cursor 调度；正式目标适配须保持等价身份及合法作用域。
6. callbacks 使用现有 `_invocation_config` 做身份去重与父 manager 合并；model config 保留 metadata/configurable。真实 SDK 自己创建/结束 generation，WorkflowCallbackHandler 将该次 span/usage 交给 NodeMeta。
7. 总 deadline 用单调时钟和既有 `_deadline_scope/_check_deadline`；子 scope 取更早期限。节点返回、输出闸门与发布边界检查仍保留。不能用 future 等待超时伪造线程结束或取消；TC-04/05 仍须实现根 failed/TIMEOUT 投影与 worker 真实生命周期。

## 保留的失败历史与边界

- `focused-1` 与 `focused-sdk-diagnostic` exit 1：测试 harness 把重复 callback 原列表直接传给外层 Runnable，造成 SDK chain observation 重复/覆盖、父 span 缺口。诊断日志保留完整真实 span 父链。修正为现有 `_invocation_config` 后全部原断言成立；这是 harness 接线错误，不是产品缺陷或 TDD RED。
- `focused-3` exit 1：新增观察错误地要求 `configurable.thread_id` 出现在普通 callback metadata。已安装 core 1.5.4 的 `_get_langsmith_inheritable_metadata_from_config` 只将其传给 LangSmith tracing；实际模型 `ensure_config()` 的 configurable 仍保留。改为在真实模型边界断言 metadata/configurable，未修改引擎。
- 初始 evidence-runner 使用本机旧 Python 不支持的 `datetime.UTC`，启动前失败；改用 `datetime.timezone.utc`，没有 app 导入或验证运行。原始故障说明另存 `runner-setup-failure.log`。
- 正常成功根也会出现两条 Langfuse “No active span” WARNING：未改宿主 `_workflow_trace` 在创建 workflow_run 前读取 current trace/span，SDK 对 INVALID_SPAN 各警告一次。新增 caplog 回归在真实成功 LLM 根上断言恰好两条，仍有真实 workflow_run span 与正确响应。pytest 成功日志未展示捕获警告不代表告警消失；本轮未修改产品或全局屏蔽告警。离线 SDK 可行性不等于真实 Langfuse 平台可见性验收。
- EXP 根 harness 只围绕真实节点调用设置上下文，没有实现正式 root start/finish RunResult、目标校验、失败 DTO、容量限制、HTTP 或 DB 无写入验收。这些仍属于 TC-01..07。

## 命令与门禁

所有实际 argv、环境、exit、源 SHA-256 与原始完整 stdout/stderr 已落盘，最终汇总以 `task-0/task-0-report.md` 为准。
聚焦命令为 `P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q`；原提交 12 个核心探针通过，fix round 1 追加 7 个 SDK 生命周期回归与 1 个成功路径日志观察，本轮 20 项通过；完整 unit/lint/typecheck/compileall 结果见持久报告，不将模板当运行证据。
原候选提交保持 OPEN；2026-10-03 完成独立复核与证据核查后关闭门禁，详见下方闭环记录。

## Fix round 1：证据补齐与 SDK 资源退出（2026-10-03）

原提交 `122d2a3` 保存了历史命令的 SHA 与日志，但没有当次完整测试源码快照；这是 spec §7 的真实证据缺项。此次从原始会话中的创建文本与精确补丁**事后重建**全部 10 个独特版本，包含格式化前后、focused-final/final-2 与 lint 修正前后，逐字节匹配全部旧命令 SHA。不能把这些称为当时已经保存。旧 21 条命令/日志与 source-hashes 共 43 文件与原提交逐字节一致，未修改旧 hash。

完整文本见 `evidence/p6-02/task-0/source-snapshots/<完整 SHA>.py.txt`；`source-snapshots/manifest.json` 映射 21 条旧命令（18 个测试源码引用，3 条发生在测试文件创建前），列出 bytes、SHA、原会话一基行号、tool call ID、恢复时间与方法。只持久必要的 1 次创建/7 次补丁，没有复制整份会话。两次原 Ruff 格式化按当前未变的 Ruff 0.11.4 在 stdin 上重放，前后 SHA 都匹配；静态检验用 stdlib+Rich，不导入或执行测试/app。旧 manifest 的 current_test_sha256 是恢复开始时 `122d2a3` 的源码；本轮最终源码与每次新执行的完整快照由 `fix-round-1/source-manifest.json` 单独记录。

质量复核 I1：SDK 3.9.1 的 resource.shutdown 未关闭 prompt task manager 或异步 HTTP client，原 fixture 退出遗留 daemon consumer 和 atexit 强引用。7 个退出回归分别覆盖正常退出、测试异常、client/handler 构建异常、singleton 登记前的 SDK resource 初始化异常、首个 flush 失败及 resource.shutdown 内部 flush 失败。每个回归验证新建 prompt/media/score consumers 退出、sync/async client 关闭，且原 SDK 资源/consumer/client 不被关闭。原 fixture 的真实 RED、新清理的 GREEN 及所有当次完整源码均保留，不把 harness 捕获同一 singleton 两次的初次失败当作有效 RED。

I1 修复、M1 告警观察、命令/exit 与最新同 hash 全量门禁详见 `evidence/p6-02/task-0/task-0-report.md` 的追加报告及 `fix-round-1/` 原始日志；EXP gate 仍 OPEN，尚待独立复核与控制器裁决。

## 控制器闭环（2026-10-03）

原候选 `122d2a3` 的独立契约复核通过，历史源码证据缺项由控制器确认为必修；质量复核 I1/M1 经 `57bbf3e` 修复。限定复审逐项确认 F1/I1/M1 全部 ADDRESSED，无新增 Critical/Important 问题。完整复核见 [契约](evidence/p6-02/reviews/task-0-spec-review.md)、[质量](evidence/p6-02/reviews/task-0-quality-review.md)、[限定复审](evidence/p6-02/reviews/task-0-fix-round-1-review.md)。

最终测试源码 SHA 为 `3edab7f350adf9906b45c19a8d2955bee1ad59b41421a38cbd1c8f374a7c9317`；20 项专项、3188 项 unit（418 deselected）、lint、typecheck、compileall 同源码 exit 0，控制器核对记录见 [检查](evidence/p6-02/controller/task-0-fix-evidence-check.json)。20 份完整源码、42 次命令源码映射、43 份原始文件未改的证据核验通过；事后恢复事实与失败日志保持原样。仅 EXP-P6-02 CLOSED，TC-01..07 仍须逐卡实现和产品验收；成功根两条 SDK warning、真实平台可见性边界仍保留。
