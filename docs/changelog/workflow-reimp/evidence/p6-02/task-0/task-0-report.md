# Task 0 · EXP-P6-02 实施报告

日期：2026-10-03。分支：`workflow-reimp`。任务基线：`1835b11`，产品/既有测试与 `00b142c` 相同。
状态：**Task 0 测试/证据候选完成，EXP gate 保持 OPEN，等待独立契约/质量复核与控制器关闭**。

## 已实现范围

仅新增 `tests/unit/workflow/test_p6_debug_exploration.py`、探索文档与可重跑持久证据，更新 index 和 CONTRACT §7 的 OPEN 实测状态。没有产品代码、公开接口、数据类、节点行为、执行器、DTO、HTTP 或 DB schema 修改；未关闭 TC-P6-02-04，没有创建任何子代理。

12 个探针消费当前真实 factory/BaseNode Runnable、LLM BaseChatModel 链、registry/_selected_versions、active definition、ContextVar、宿主 `_workflow_trace` 和真正 Langfuse/OTel SDK：

- Python/LLM × foreach/while 的真实线程池 body 调用：0 轮身份、execution_id、mode、非空原始 run/stack 的复位；loop 容器零执行。
- 非零轮次 4：私有 cursor 5；ref/模板样例为字面量，真实输出副本不污染样例。
- 两个真正重叠根：重复 callback 注入经真实 `_invocation_config` 去重，真实 generation 各保留 trace/span/usage、父链、metadata/configurable 与独立期限 15/20。
- provider 失败与迟到 soft timeout：真实模板失败、不发布成功输出、保留真实诊断/usage；同一 worker 的下一调用身份及 span/token 独立。
- 同步阻塞调用：跨过期限仍等待真实返回，释放之后抛超期，不伪造已结束。
- 根 selected → child@2 loop（serial/Send）→ leaf@3 task（真实 LLM→Python）：child@9 冲突事实不被选中；完整子引导、真实出参、根/子父链/模式/sub_run_id/activation/trace/span/token 正确，叶子 NodeMeta 不继承根/父 loop 游标。根期限 20、叶子较短期限 13，结束时复位父期限。
- 精确安装版本由 metadata 读取并断言，升级需重新表征，不依赖旧索引的版本数字。

14 个 ContextVar 加 OTel 上下文逐次按对象身份比对恢复：run、stack、active definition、selected versions、collector、node meta、LLM invocation、loop audit、Answer collector/stream policy、event sink、deadline、LangChain child config、Langfuse current key。日志保留成功、失败、超期及子链的完整 reset 名单。

## 隔离与实际依赖

wrapper `/private/tmp/p6-02-env.sh` 与 guard `/private/tmp/p6-02-guard/sitecustomize.py` 从 p6-01b/task-8 的持久模板恢复，只改本轮 guard 路径；文本副本与每次 hash 已留存。先执行真实 tokenizer readiness、负向 guard/SDK smoke 后，才进行 app 导入或 pytest。

每个 app 命令使用完整环境：APP_ENV=test、LANGFUSE_TRACING_ENABLED=false、UV_NO_SYNC=1、UV_OFFLINE=1、UV_CACHE_DIR=/private/tmp/p6-uv-cache、指定真实 TIKTOKEN_CACHE_DIR、PYTHONPATH=/private/tmp/p6-02-guard:$PWD、P6_ALLOW_PG=0。
没有依赖下载/同步、真实 LLM、真实网络连接、DB 连接、私有 PG 配置载入或 app.main/lifespan 运行。

负向 smoke 实际覆盖 DNS/socket/connect_ex、psycopg/psycopg2 原生入口及 sync/async pool connection class、继承 guard 的 Python 子进程、httpx sync/async 与 OpenAI 真实 SDK transport。
这证明受测 Python 路径被阻断；不声称 wrapper 是针对任意外部原生二进制的 OS 网络沙箱。
Langfuse 只在 exporter 与 HTTP mock transport 安装后启用，关闭时 flush/shutdown 并恢复 singleton/provider/settings。

实际版本：langgraph 1.2.11、langchain 1.3.15、langchain-core 1.5.4、langchain-openai 1.0.2、langfuse 3.9.1、OTel SDK 1.34.1、pydantic 2.11.1、tenacity 9.1.2、httpx 0.28.1；真实读取输出在 `focused-final-3.log`。

## 最终门禁

| 命令（全部加 P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh） | exit | 结果 | 原始证据 |
| --- | --- | --- | --- |
| uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q | 0 | 12 passed，13.71s | focused-final-3.log / .command.json |
| uv run pytest -m unit -q | 0 | 3180 passed，418 deselected，89.50s | unit-final.log / .command.json |
| make lint | 0 | All checks passed | lint-final.log / .command.json |
| make typecheck | 0 | 0 errors / 0 warnings | typecheck-final.log / .command.json |
| uv run python -m compileall -q app | 0 | 编译通过 | compileall-final.log / .command.json |

最终五项命令的测试源码 SHA-256 均为 `b353a3c722dd11806a3d18d2ecbb63be30a34b91c87e0f93f3d01cb6f4803933`；产品源码未变化。55 个实际消费的源码/SDK/契约/锁文件及 wrapper/guard hash 在 `source-hashes.json`，每条实际命令另带当次源码 hash。
仅测试/文档变更，新增产品可执行代码覆盖率分母为 0，本任务不伪造新增产品覆盖率 ≥80% 或七维产品验收；该要求留给后续 TC。未运行 PG/integration/前端，因为本任务无对应产品交付。

## 原始失败与修正

1. evidence-runner 初次启动 exit 1：本机系统 Python 无 `datetime.UTC`，尚未启动 wrapper/app；替换为 `datetime.timezone.utc`。失败位置/argv/exit 保留于 `runner-setup-failure.*`。
2. `focused-1`、`focused-sdk-diagnostic` exit 1：probe harness 把含重复 handler 的列表直接注入外层 Runnable，产生 SDK chain observation 覆盖与断开的 span 父链。对照既有 registry 的真实调用，改为 `_invocation_config` 按身份合并，保留重复 injections 并仍断言真实父链/usage。未改产品。
3. `focused-3` exit 1：probe 错把 configurable.thread_id 当作普通 callback metadata。已安装 core 1.5.4 的源码只将该配置投影进 LangSmith 的 inheritable metadata；实际 model config 仍保留。改在真实模型 `ensure_config()` 的 configurable/metadata 断言，仍保持真实 callbacks。
4. 首次 `lint` exit 2：两处测试 __init__ 缺 docstring，fixture 显式假 secret_key 触发 S106。补 docstring，并让 Langfuse 从已有假环境凭据读取；重跑 focused/full unit/lint/typecheck/compileall 全通过。

所有失败均为真实观测，未删旧产品制造 RED、未改终态/输出/接口或弱化 assertion 来关闭 gate；完整原日志保留，修正原因可追溯。SDK 首轮的 No active span warning 保留于失败日志；有效离线 span 父链/trace/token 已断言，不能宣称真实平台联调通过。

## 自评与交接

逐项复核 task-0 brief/global-context、最高 CONTRACT-v2 与目标 spec：全部 Task 0 所需真实链与环境证据已提供；完整 unit/lint/typecheck/compileall 为实际有效命令，独立复核未执行。
`git diff -- app agent-web evals` 为空，`git diff --check` 通过；只暂存本任务测试、docs/index/CONTRACT §7 与 task-0/commands 证据，不暂存控制器文件或 ignored .superpowers 交接目录。

关键配方在 `p6-02-exploration.md`：body 私有 cursor=index+1 与执行 sys overlay 同时设置；真实 callback 身份合并；active-definition pin、根深度 1 和完整子引导；更早 deadline 与 finally reset。
EXP root harness 未实现产品根 start/finish RunResult、目标校验、收集容量、失败 DTO、HTTP worker 生命周期或无持久化产品验收，TC-01..07 仍必须实现并完整验证。

没有发现需变更冻结契约的冲突。待办/关注：独立契约与质量复核通过前保持 gate OPEN；控制器核查原始证据后才可关闭。未来依赖升级必须重新运行 EXP，离线 SDK 不替代真实平台联调。
旧 p6-01a/b 私有资源均保留，本轮临时 wrapper/guard/runner 也保留供复核重跑；没有清理旧测试资源，没有 push/merge/deploy/reset。

## 实际命令账本（自动从原始 JSON 汇总）

| 记录 | 实际 argv | exit |
| --- | --- | --- |
| compileall-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app` | 0 |
| compileall.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app` | 0 |
| focused-1.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -q` | 1 |
| focused-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -q` | 0 |
| focused-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -q` | 1 |
| focused-4.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| focused-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| focused-final-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| focused-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| focused-sdk-diagnostic.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py::test_overlapping_real_sdk_roots_keep_callbacks_spans_and_tokens -s -q` | 1 |
| format-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run ruff format tests/unit/workflow/test_p6_debug_exploration.py` | 0 |
| format.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run ruff format tests/unit/workflow/test_p6_debug_exploration.py` | 0 |
| guard-smoke.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python /private/tmp/p6-02-guard-smoke.py` | 0 |
| lint-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint` | 0 |
| lint.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint` | 2 |
| runner-setup-failure.command.json | `python3 /private/tmp/p6-02-run.py guard-smoke uv run python /private/tmp/p6-02-guard-smoke.py` | 1 |
| sdk-smoke.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python /private/tmp/p6-02-sdk-smoke.py` | 0 |
| typecheck-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck` | 0 |
| typecheck.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck` | 0 |
| unit-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q` | 0 |
| unit.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q` | 0 |

## 文件清单

- `tests/unit/workflow/test_p6_debug_exploration.py`
- `docs/changelog/workflow-reimp/p6-02-exploration.md`
- `docs/changelog/workflow-reimp/CONTRACT-v2.md`
- `docs/workflow-reimpl-plan/spec/api-exploration-1x.md`
- `docs/changelog/workflow-reimp/evidence/p6-02/commands.md`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/compileall-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/compileall-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/compileall.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/compileall.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/evidence-runner.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-1.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-1.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-4.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-4.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-sdk-diagnostic.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/focused-sdk-diagnostic.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/format-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/format-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/format.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/format.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/guard-smoke.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/guard-smoke.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/guard-smoke.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/lint-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/lint-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/lint.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/lint.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/network-guard.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/p6-02-env.sh.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/runner-setup-failure.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/runner-setup-failure.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/sdk-smoke.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/sdk-smoke.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/sdk-smoke.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-hashes.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/task-0-report.md`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/typecheck-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/typecheck-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/typecheck.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/typecheck.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/unit-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/unit-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/unit.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/unit.log`

## Fix round 1/5 追加报告（2026-10-03）

上文保留 `122d2a3` 原交付报告供历史查证；其“全部证据已提供”的自评由独立契约/质量复核纠正。原交付确实遗漏 spec §7 要求的当次完整历史源码快照，且 SDK fixture 的资源退出不完整。本轮补齐证据并修复测试资源生命周期，仍不实现产品，不关闭 EXP gate。状态：**fix round 1 候选完成，等待独立复核与控制器裁决，OPEN**。

### 历史源码证据补齐

原测试的 10 个独特版本全部从原会话创建文本/精确补丁事后重建，完整 UTF-8 bytes 与各 command.json 记录的 SHA-256 精确匹配，包含两次 format 前后、focused-final/final-2、unit/lint 修正前后及最终原交付源码。不能称为当时已经保存，也未修改旧命令/hash/log、旧 `source-hashes.json` 或原提交。

`source-snapshots/manifest.json` 将 21 条历史命令映射到完整 `<fullsha>.py.txt`、bytes、SHA、原始会话一基行号、call ID、恢复 UTC 时间和完整方法链。18 条有测试源码 hash；guard-smoke/sdk-smoke/runner-setup-failure 发生在测试文件创建前，明确标记无当次测试源码，不伪造它们的 snapshot。`recovery-inputs/` 只包含必要的 1 次创建与 7 次补丁及 provenance，未复制整份会话。两次原 Ruff format 以未变的 Ruff 0.11.4/配置在 stdin 重放；输入与输出的全部旧 SHA 均匹配，不导入/执行 app 或测试。

`original-records-baseline.json` 按 git show 122d2a3 与现文件逐字节比对建立基线；最终静态核查确认 43/43 旧 command/log/source-hashes 文件 unchanged，8/8 provenance 输入有效，10/10 历史 SHA、21/21 旧映射全部通过。最初提取器遇到同一 exec 的非补丁附加命令而 IndexError，未进入 app/test；过滤非补丁后成功，仅正确提取的必要文本持久保存。

### 质量 I1：真实 SDK 清理 RED → GREEN

已读本任务质量报告及精确诊断。已安装 Langfuse 3.9.1 的 resource.shutdown 不会关闭 prompt-cache task manager（独立 daemon consumer/atexit hook）或 async HTTP client；而 resource 内部 force_flush 抛错会跳过 media/score 消费线程退出。

- `cleanup-red.command.json` exit 1：首次观察器把同一资源经两个真实 Langfuse client 构造捕获两次，部分回归先失败于 capture 数量；完整源码 `c8f19b53…` 与日志保留，**不作为有效 RED 证明**。去重后再运行旧 fixture。
- `cleanup-red-2` exit 1：5 failed，所有正常/测试异常/client 异常/handler 异常/首个 flush 异常路径，真实失败断言均为 `all(not consumer.is_alive() for consumer in consumers)`；旧 fixture 行为尚未修复，完整源码 `039fbc36…`。
- 最小清理后的 `cleanup-green` exit 0：5 passed，完整源码 `f0c58c12…`；直接断言新消费者退出及 sync/async HTTP 已关闭，原资源仍存活。
- `partial-init-red` exit 1：真实 SDK 在 prompt/media consumers 已启动而 singleton 尚未登记时，ScoreIngestionConsumer 构造失败；原改进仅扫描 registry 无法清理，同一个 alive 断言失败，完整源码 `6ff37f0e…`。
- `resource-flush-red` exit 1：resource.shutdown 内部第二次 force_flush 抛错，prompt 已停止而 media/score 仍 alive，断言失败，完整源码 `07ccec35…`。

最终 fixture 在真实 `_initialize_instance` 开始时捕获本 registry 作用域拥有的实例，保留真实初始化；对已创建属性/线程逐个登记 ExitStack callback，独立完成 prompt task manager.shutdown（真实 SDK 自己 unregister atexit）、media/score pause/join、SDK resource.shutdown、async client.aclose、sync client 退出与 provider flush/shutdown。某步失败仍执行其他 owned cleanup；初始化、测试体异常均在同一退出作用域内。嵌套 fixture 的 registry 身份判断阻止原作用域接管其他 fixture 创建的资源。未改 SDK 或产品代码。

7 个清理回归覆盖上述全部退出路径，最终逐项断言新建 prompt/media/score 消费线程退出、sync/async client 关闭；同时验证原 singleton 映射/资源对象、原 prompt/media/score 消费线程继续存活、原 sync/async client 不被关闭。新回归 finally 还负责释放 RED 故意暴露的线程，避免本轮失败进程遗留资源。

### 质量 M1：真实成功根 warning 边界

新增 caplog 观察：worker 从 INVALID_SPAN 开始，真实健康 LLM 根成功输出 index=0 并创建 workflow_run span；langfuse logger 恰好发出两条 `No active span in current context` WARNING。原因是未改宿主 `_workflow_trace` 在创建根 span 前分别读取 current trace/span。成功 pytest 日志不显示被捕获警告不代表警告消失；最终 `focused-final-3.log` 明确输出 warning_count=2 和两条完整消息。未修改产品或全局屏蔽告警。

### 最新同源码门禁

所有 app/test/lint/typecheck 命令继续通过未变的完整 wrapper/guard；原 negative smoke 已通过且 guard/wrapper SHA 与原提交一致，本轮未重复烟测、未调用 app.main/lifespan、没有下载或真实网络/LLM/DB。

| 最新记录（fix-round-1/） | exit | 实际结果 |
| --- | --- | --- |
| focused-final-3 | 0 | 20 passed，54.12s（12 核心 + 7 cleanup + 1 warning） |
| unit-final-2 | 0 | 3188 passed，418 deselected，118.44s |
| lint-final-3 | 0 | All checks passed |
| typecheck-final-3 | 0 | 0 errors / 0 warnings |
| compileall-final-3 | 0 | compileall -q app 通过 |

五条最终记录的完整测试源码 SHA-256 均为 `3edab7f350adf9906b45c19a8d2955bee1ad59b41421a38cbd1c8f374a7c9317`。本轮新命令每次执行前即保存完整源码，`fix-round-1/source-manifest.json` 映射 21 次新的 test/format/gate 执行、10 个新版本；加原 10 版，共 20 个完整源码快照。

原始核心探针与所有 SDK 版本精确断言、父链/span/usage/deadline、ContextVar/OTel finally reset 断言全部保留。早期修复门禁已通过后，自评补入全部原 media/score 消费线程存活断言；因此测试 SHA 改变，刷新同源码五门禁是有新增断言后的验证，并未重复旧原提交的已通过命令。

最终 stdlib+Rich 综合静态核查 `verify-all-snapshots-final` exit 0：43 旧文件不变、8 恢复输入、10 历史 SHA/21 旧映射、10 新源版本/21 新映射、20 完整快照的 bytes/SHA/语法及最新五门禁同 SHA 全通过。脚本、原始输出、实际 argv 和 exit 均持久保存；不将静态 hash check 当产品测试。

### 自评、文件与关注

`git diff -- app agent-web evals` 为空；仅修改本任务测试 fixture/回归、探索记录、命令索引、报告与证据。原 source-hashes 的 55 文件里只有授权的本测试与探索文档改变，其余产品/SDK/契约/依赖锁/wrapper/guard hash 一致。旧 43 命令/log/hash 文件保持原样，未删除任何 scratch/旧私有资源，没有派代理、push/merge/deploy 或关闭 gate。文档变化无需再次运行产品门禁。

历史遗漏的事实仍保留，事后恢复不冒称当时持久保存。当前 SDK 正常成功路径仍有两条 warning，离线结果仍不等价平台联调；产品 executor/DTO/HTTP worker 生命周期/DB 无写入等仍由后续 TC 验收。没有冻结契约冲突。独立复核尚待返回，因此本报告不声称 quality 已批准。

### 本轮全部实际命令/exit

| 记录（fix-round-1/） | 实际 argv | exit |
| --- | --- | --- |
| recover-snapshots.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/recover-snapshots.py.txt` | 0 |
| verify-snapshots.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-snapshots.py.txt` | 0 |
| cleanup-red.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -k closes_owned -s -q` | 1 |
| cleanup-red-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -k closes_owned -s -q` | 1 |
| cleanup-green.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -k closes_owned -s -q` | 0 |
| format.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run ruff format tests/unit/workflow/test_p6_debug_exploration.py` | 0 |
| partial-init-red.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -k resource_failure -s -q` | 1 |
| resource-flush-red.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -k resource_flush_failure -s -q` | 1 |
| format-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run ruff format tests/unit/workflow/test_p6_debug_exploration.py` | 0 |
| focused-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| compileall-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app` | 0 |
| lint-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint` | 0 |
| typecheck-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck` | 0 |
| compileall-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app` | 0 |
| unit-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q` | 0 |
| focused-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| lint-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint` | 0 |
| typecheck-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck` | 0 |
| build-source-manifest.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest.py.txt` | 0 |
| verify-all-snapshots.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots.py.txt` | 0 |
| focused-final-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit tests/unit/workflow/test_p6_debug_exploration.py -s -q` | 0 |
| typecheck-final-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make typecheck` | 0 |
| unit-final-2.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit -q` | 0 |
| lint-final-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh make lint` | 0 |
| compileall-final-3.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python -m compileall -q app` | 0 |
| build-source-manifest-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest.py.txt` | 0 |
| verify-all-snapshots-final.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots-final.py.txt` | 0 |

### 本轮新增证据文件清单

原文件清单在上文；以下均属于 task-0，控制器与 reviewer 文件未纳入本提交。测试、探索、commands.md、报告为既有文件修改；以下为新增证据（所有完整源文件均以完整 SHA 命名）。

- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/build-source-manifest.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-green.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-green.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-red-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-red-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-red.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/cleanup-red.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/compileall-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/extract-recovery-inputs.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/fix-runner.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/focused-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/format-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/format-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/format.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/format.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/lint-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/partial-init-red.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/partial-init-red.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/recover-snapshots.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/recover-snapshots.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/recover-snapshots.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/resource-flush-red.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/resource-flush-red.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/source-manifest-before-ownership-assertion.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/source-manifest.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final-3.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final-3.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/typecheck-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/unit-final-2.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/unit-final-2.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/unit-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/unit-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots-final.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots-final.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots-final.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-all-snapshots.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-snapshots.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-snapshots.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-snapshots.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/039fbc36e022db25b1cd1eaba1c57aac3087fa21532afa9269664f6a2e931df8.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/07ccec359ad6b6883408108bbcee6a8e800a90a49f7cf97bdadeafa2a95c088e.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/1fd28621c3e6b10f1116563ec173f3bba8d1e41bf03e2323ec8aaae40a7fc0de.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/2097c9d1c01e7a5b4094b6bf65c488da0d72cf560e7f4778358ae415279ed3e3.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/34eefad7592d76560d1c360644f4390cec06175e3ce498809bb73f272a2be5fd.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/3edab7f350adf9906b45c19a8d2955bee1ad59b41421a38cbd1c8f374a7c9317.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/4722120e4e26e0824eed25cb4e5d211e13d89eb94643fef915080b3100f9ae74.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/56ab679df4031c7f7edfb973a651b36e1501c19e2d9975374ad79ef2f13f5efc.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/6ff37f0eae3b33fc26162c108949023664011bb3b256c3580114c91fd8fd8958.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/9c06bd4101948ebd53b1b3fd3849d3d653673bdd723dadb1880a5a5d6bb9a7a0.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/README.md`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/a81ce21dbb472d4fd3e82088138cacb8e09f1cfec5d5d3be4b754865f4e59709.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/b353a3c722dd11806a3d18d2ecbb63be30a34b91c87e0f93f3d01cb6f4803933.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/c7844156aee55ef3b5e5bd40e01c9b3d948b3082820750972e18550c1dde8f2d.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/c8f19b535868563466392e6a5750e4672e567b41fd25f0523fbdb57777a396d5.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/d77baa916f0ae66ec931be9bf8e3fc94896016777d7a3c9cc2ce996c907c91b6.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/dbe19839be177383ce02138d2133ad1d203b6ed0f84e7c1f9ba008bd23b46d78.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/eeffe0a046385f761c6b964a36d441510b3a885304f6bf97e4625f526f11790a.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/f0c58c12bb7430917a3e4cc720c8d5f4cfcd1769b318f3c1a471f00390e3f135.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/f2f16f4047352d6b95f8619253b8894188a54445e630209be20dee506516bf06.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/f4695578f6e562bb25417b0af160ba0e0e1d1e9b70a5a3b0ae3078d60c654a53.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/manifest.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/original-records-baseline.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/176-initial-creation.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/197-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/220-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/241-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/269-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/288-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/302-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/360-exact-replacement-patch.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/source-snapshots/recovery-inputs/provenance.json`

### 最后补充静态交付核查

`verify-delivery-files` exit 0：原 55 个被消费的源文件中 53 个 hash 不变，变化仅为授权的本测试和探索记录；当前 56 个源码 hash（补含 SDK prompt-cache/resource-manager）另存 `fix-round-1/final-source-hashes.json`，未改旧 manifest。持久报告与 handoff 报告逐字节一致。无 app/test 导入，脚本/原始输出/exit 已保存。文档报告生成时系统 Python stdin 编码曾拒绝中文脚本，后改用 UTF-8 文件及现有 venv Python 执行；这些文档辅助失败未进入 app/test 或改动旧证据。

| 补充实际命令 | 实际 argv | exit |
| --- | --- | --- |
| verify-delivery-files.command.json | `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-delivery-files.py.txt` | 0 |

补充文件：

- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-delivery-files.py.txt`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-delivery-files.command.json`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/verify-delivery-files.log`
- `docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/final-source-hashes.json`

### 暂存预检

检查暂存 diff 后，`git diff --cached --check` exit 2，仅报告 pytest traceback/Rich 原始 `.log` 中的尾空格；这些是原始 stdout/stderr 字节，必须保留，未为格式化改写证据。`git diff --cached --check -- . ':!docs/changelog/workflow-reimp/evidence/p6-02/task-0/fix-round-1/*.log'` exit 0，代码、文档、完整源码快照与 JSON 无 whitespace 问题。完整当前测试 diff 与103文件暂存清单均已检查，未暂存 controller/reviews 或产品文件。当前 `.git/hooks/pre-commit` 不存在，未新增/绕过 hook。
