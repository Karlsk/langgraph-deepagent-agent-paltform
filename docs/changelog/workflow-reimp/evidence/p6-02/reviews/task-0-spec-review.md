# Task 0 独立契约复核

**Spec compliance：PASS（可核实的 Task 0 探索要求）**。Critical 0 / Important 0 / Minor 0。**EXP-P6-02 仍 OPEN；本结论不是控制器关闭门禁的动作。** 历史完整源码快照的可恢复性列为下方 ⚠ 待控制器核查，不能把这项强制证据要求视为已通过。

审查范围：BASE `1835b11` → HEAD `122d2a3`，仅 Task 0 / EXP-P6-02。依据 `task-0-brief.md`、`global-context.md`、实施报告、指定 review package，以及最高 `CONTRACT-v2.md` 的 §1/§4.7/§4.11–12/§7 和 `spec-p6-02-single-node-debug.md:219` 起的 §7。未读取整段实施计划、未扩展至其他 TC、未派代理、未运行 app/pytest、未改变实现/index/HEAD。分段读取提供的 diff；初次并行读取曾发生工具总输出截断，随后使用 diff 的完整测试段和证据段完成判断，没有用截断输出作缺项依据。

## 已核实项及 verdict

| 要求 | Verdict / 具体证据 |
| --- | --- |
| 仅测试/文档，不修改产品或冻结端口 | PASS。review package 文件清单为一个新测试、探索文档、命令/原始证据、CONTRACT §7 状态行和既有索引；无 `app/` / `agent-web/` 实现 hunk。`CONTRACT-v2.md:1604` 只回填 OPEN 实测状态，没有修改 §4 冻结签名/数据类/正常执行序。 |
| EXP 不提前关闭；执行器仍门控 | PASS。`p6-02-exploration.md:3` 保持 OPEN；`CONTRACT-v2.md:1604` 保持 OPEN 并明确独立契约/质量复核及控制器关闭前不得编码依赖执行器；`api-exploration-1x.md:24` 同样保持 OPEN。未关闭 TC-P6-02-04。 |
| 真实 Python/LLM Runnable 在线程池调用 | PASS。测试 `:227` `_invoke_target` → `:261` `create_node` → `:275` 真 `build_runnable().invoke`；body 测试 `:293` 参数化 Python/LLM、foreach/while，`:335` 在线程池调用。没有直接调用业务 execute，没有手工发送 callbacks。 |
| body 私有 cursor=index+1；公开轮次/身份正确；loop 零执行 | PASS。测试 `:266` 设置真实 cursor channel、`:268` 保存 index+1、`:272` 使用既有 `_iteration_view`；`:339`–`:353` 断言真实 finish_node 收到 index=0、非空 execution_id、mode=single_node、worker 身份、真实解析入参及唯一 selected 完成记录。`while_body` 不放 item。 |
| 非空原 run/stack 成对复位 | PASS。测试 `:325` worker 创建 sentinel，`:327` 绑定非空 run/stack，`:331`–`:332` 按原对象/原值比对。不会以全部默认 None 掩盖所要求的 run/stack 恢复。 |
| 非零轮次与字面样例不二次解析、输出副本隔离 | PASS。测试 `:674` 非零 body，`:685` 包含 ref 对象及模板文本的字面样例，`:688` index=4，`:690`–`:693` 对真实结果、NodeMeta 和修改输出后原样例不变分别断言。 |
| 真 Langfuse/OTel SDK 离线链 | PASS。测试 `:185` fixture 先安装 `InMemorySpanExporter` 和 MockTransport，再在 `:193` 后启用 SDK；`:198` 使用真 Langfuse；`:209` finally flush/shutdown。fake 层为 `OfflineChat._generate`（`:140`），外层 BaseChatModel/Runnable/回调 manager/WorkflowCallbackHandler 均真实。 |
| 两个真正重叠根；callback 去重和独立 trace/span/token | PASS。测试 `:362` 使用 Barrier(2)，`:365` 重复注入相同 handlers，`:378` 双 worker；`:398` generation 和 callback start 恰为 2、独立 run ID，`:403`–`:418` 校验各自 trace、span、SDK usage 与 NodeMeta token，并追溯 llm/debug_parent/workflow_run 父链。`:419` 分别断言根期限 15/20。 |
| 真实 active definition → pinned 子 registry，不能回退 current | PASS。测试 `:510` child@2，`:550` root selected pin=2，`:490`/`:527` leaf@3；`:561` 故意注册冲突 child@9，`:563` 传入精确 selected facts；`:576` 验证真实两轮输出，`:582`–`:583` 原 registry 定义事实不变/leaf 未全局注册。 |
| 子 task 完整引导与完整 serial/Send 子图 | PASS。测试 `:482` 参数化 parallel False/True，`:540`–`:549` 叶子追加真 LLM→Python 边，`:564` 真实调用 selected subworkflow；`:584` 三个实际子 run，`:589` child 输入仅 marker，`:591` leaf 输入的 index 集合 0/1，`:576` 完整 collected 输出，`:613` 所有真实子 RunResult 为 success。未拿单个 fake runner 输出代替完整子图。 |
| 根/子身份、parent_node_key/sub_run_id/activation/叶子游标隔离 | PASS。测试 `:584`–`:612` 校验 child/leaf 的具体版本、父 run/key、root/trace、selected→child 与 inner→leaf sub_run_id、每 activation 独立 execution_id、emit 不继承父 loop 轮次及 leaf 栈 draft→child→leaf。真实模型边界 `:142` 也要求 single_node/根栈/active definition/LLM invocation。 |
| 较早期限、子返回父期限恢复 | PASS。测试 `:574` 根预算 10，单调时钟固定 10；`:528` leaf 调用 timeout=3；`:610` 在 finish_node 实际上下文断言 leaf=13、其余=20，包含返回后的 parent/selected。重叠根另断言 15/20，期限没有共享为一个可变值。 |
| provider 失败/迟到 soft timeout，下一次同 worker 干净 | PASS。测试 `:430` 参数化两种失败，`:457` 真模板调用必须抛相应错误；`:462` 单 worker 随后执行健康根，`:469`–`:479` 校验失败/成功、execution_id/span 不复用及 token；soft timeout 保留真实诊断输出/usage而不返回成功 updates。 |
| 超期不强杀同步调用、不伪造完成 | PASS。测试 `:643` Event 控制真模型 `_generate` 阻塞，`:663` 确認已开始，`:664` 推进时钟，`:665` 必须 future 未结束且 recorder 无 finish；`:667` 真释放后 `:668` 才等待 deadline 异常，`:670` 保留真实返回诊断。 |
| 所有受测 ContextVar 与 OTel 成对恢复 | PASS。测试 `:57` 定义 14 个 ContextVar，`:75` 包含当前 OTel；`:241` 入口 snapshot，`:278` finally exit 后逐对象身份比较和 reset 名单。所有根 success/provider failure/timeout/nested 均经过该 finally；最终 focused 原始日志逐次包含两类 SDK context 和 OTel restored。该证据范围是列出的变量，不宣称涵盖未来 HTTP worker 生命周期。 |
| 当前安装依赖、原始观察与适配配方 | PASS。测试 `:696` 实际 metadata.version 并精确断言九个依赖版本，原始 `focused-final-3.log:377` 起保留版本/12 passed。`p6-02-exploration.md:56`–`:64` 记录实际 channel、身份合并、active definition/pin、根深度、子引导、deadline/finally 顺序。没有用历史 1.0.x 版本代替当前安装事实。 |

## 环境/最终同快照证据

- PASS：`evidence/p6-02/task-0/p6-02-env.sh.txt:3`–`:9` 为完整 wrapper：test/tracing=false/UV_NO_SYNC/UV_OFFLINE/cache/tokenizer/PYTHONPATH；普通命令 `P6_ALLOW_PG=0`，tokenizer readiness 在 app 导入前。`network-guard.py.txt:9` PG 四元组和 allowance、`:45` audit hook 阻断 DNS/socket；AF_UNIX 允许是既有测试通信边界，不能误称允许 TCP。
- PASS：`guard-smoke.command.json:2` 06:04:26、`sdk-smoke.command.json:2` 06:04:54，均早于 `focused-1.command.json:2` 06:09:13。原始 smoke logs 为 PASS，guard smoke 含 DNS/socket、psycopg/psycopg2/native/pool/async/Python 子进程；SDK smoke 含 connect_ex/httpx/OpenAI transport。子进程只证明继承 bootstrap 的 Python 路径；文档 `p6-02-exploration.md:33` 没有夸大为任意原生二进制的 OS 沙箱。
- PASS：只读 hash 核对 `source-hashes.json` 55 项，零 missing/零 mismatch；最终 focused/unit/lint/typecheck/compileall 五条 `.command.json` 的全部所列 source_sha256 与当前 checkout/runtime wrapper/guard 比对，零 mismatch。五条测试 hash 均为 `b353a3c722dd11806a3d18d2ecbb63be30a34b91c87e0f93f3d01cb6f4803933`。smoke 原始运行文件与持久文本副本逐字节一致。
- PASS：`focused-final-3.log:389` 12 passed / 13.71s；`unit-final.log:46` 3180 passed、418 deselected / 89.50s；`lint-final.log:2` All checks passed；`typecheck-final.log:2` 0 errors/0 warnings；compileall 空日志配合明确 exit=0。没有复跑已通过同快照的测试。
- PASS：所有原始失败 exit/警告原样保留：`focused-1.log:36` 真 SDK 父链失败，`:41` 起 No active span/model-name warnings；`focused-3.log:27` callback metadata 缺 thread_id；`lint.log:1` 起 D107/S106；`runner-setup-failure.log:6` datetime.UTC 故障。未伪称这些是产品 TDD RED。最终源码 `:273` 使用原 `_invocation_config`，`:147`–`:148` 在真 model config 保留 metadata/configurable，`:133` model identifying params，`:91`/`:110` docstring 和 `:198` 读取离线假环境凭据；最终有效父链断言仍保留。最终有效 focused 日志无历史 warning 文本，但成功输出不独立证明 SDK 内部从未产生任何被 pytest 捕获的 log。

## 针对具体风险的一次 unchanged 检查

1. 风险：异常断言本身不一定证明超期输出未发布。读一次 `app/workflow/nodes/base.py:93`–`:187` 的真实模板：`:142` 返回后期限检查先于 `:145` 写入；`:150` 更新返回前再检查；`:153` 异常上抛，`:163` finish_node 留真实 out/error，`:185` reset NodeMeta。这支撑测试的“诊断保留、不给成功 updates”范围，不等同未来根 failed/TIMEOUT DTO 已实现。
2. 风险：probe 自建 callback config 可能掩盖生产父 manager 合并。读一次 `app/workflow/_callbacks.py:8`–`:20`：ensure_config、copy manager、按 identity 添入 handlers/inheritable_handlers。最终 probe 真调用该 helper，并保持重复注入与父链断言，未复写配方。
3. 风险：registry.selected facts 可能仍借 current cache 回退。读一次 `app/workflow/registry.py:565`–`:612`：selected facts deep copy / finally reset；有匹配 registry selection 时只查精确 `(workflow_id, version)`，不存在即报错，不进入 fallback。probe 的冲突 current@9 因此具有辨别力。
4. 风险：while body 的探针使用通用 `_iteration_view`，可能错误提供 item。读一次 `app/workflow/nodes/loop_node.py:164`–`:178`：清除旧 sys iteration 键，cursor index−1，只有 cursor items/item 才提供 item。probe 的 while path 不放 item，配方保持该行为。

没有产品代码冻结冲突，无需提议改变 CONTRACT。

## ⚠ 无法仅 diff 核实 / 控制器关闭前必须核查

1. **历史完整源快照可恢复性**。`spec-p6-02-single-node-debug.md:240` 要求“保留原始日志、命令、源快照”；`global-context.md` 同时要求持久 source hash。各次 `.command.json:65` 有当次测试 hash，最终源码在本 HEAD 可恢复；例如 focused-1=`f4695578…`、diagnostic=`34eefad7…`、focused-3=`eeffe0a0…`，明确不是最终 `b353a3c7…`。diff 仅包含最终完整测试；早期日志包含失败函数片段，不能由 SHA-256 或该片段恢复每次全文件。**未找到于这个 diff 不等于不存在**。控制器应核查实施者已有持久历史快照/commit/object/archive 的定位与 hash，若实际没有，则列为强制证据缺项并补齐可恢复历史或明确不可恢复限制；不得宣称已证明各次完整原源码与改动完全一致。本席只验证原始失败的可见断言与最终修正方向一致，未擅自降级此要求。
2. **系统级“零网络/无任何 DB 写入”**。现有源码/guard/smoke证明列出的 Python/SDK/psycopg路径和实验 mock transport；没有 OS 级全程网络包/原生任意二进制审计，也没有本任务 SQL before/after 证明。文档明确此界限（探索 `:33`/`:72`），Task 0 未调用 DB/持久 recorder；真正产品无持久化及宿主只读装配仍由 TC-02/05/07 验收。本席不把这项边界误判为本 EXP 必须先交付产品验收。
3. **后续调试根完整生命周期和全部规则**。probe 私有 `_invoke_target` 明确不做 root start/finish RunResult、target-only 校验、collector 容量、DTO、HTTP/断线；`p6-02-exploration.md:72` 承认，属于 TC-01..07。本次结论不能替代后续 real entry 验收或七维产品验收。
4. **真实 Langfuse 平台可见性**。只有真 SDK/离线 exporter，不是平台联调；`p6-02-exploration.md:71` 明确保留此限制，不得回写为平台已通过。

## 缺陷分级与结论

Critical：0。Important：0（未发现能从本 diff 确认的缺项/冻结冲突）。Minor：0。历史完整源码快照作为强制证据待控制器核查项，不能因尚未定位而判定不存在，也不能因当前 PASS 就免除该核查。

**Task quality（本席契约关注范围）：Approved**。测试以真实模板、真实 SDK 和真子图构成有辨别力的 EXP，精确保留边界和 OPEN 状态；最终同快照通过证据真实可读且 hash 匹配。本席不代替独立质量席，也不执行 gate CLOSED。
