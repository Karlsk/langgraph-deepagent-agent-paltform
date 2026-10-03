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
