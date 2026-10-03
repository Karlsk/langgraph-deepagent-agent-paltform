# Task 1 实施候选报告（TC-P6-02-01）

状态：**已实现候选，等待控制器独立契约与质量复核**。不以本报告关闭 P6-02 产品 DoD 或其他 TC。基线为 `af28a4b3dbd8d74ef82dd93b9df494ee89802611`，工作分支 `workflow-reimp`；没有 push、merge、部署、DB 或外网操作。

## 实施与接口

- `app/schemas/workflow_debug.py` 定义全部 13 个指定 DTO；内部 `DebugProcessSnapshot` 只聚合既有 HTTP 过程字段。直接复用 `WorkflowDefinition`/`FieldDef`，不复制 RunResult。组件 extra=forbid、请求标量严格，绑定 value 必须存在且为有限 JSON；显式 null 与未提供上下文可以区分。
- `validation.py` 注册五个冻结 DEBUG 定位码，实现冻结任务接缝 `_analyze_debug_target(definition, *, node_key, ctx, allow_pin)` 与 `_validate_debug_values(target, bindings, context)`；三个内部 frozen dataclass 无宿主依赖。
- 目标引用位置提取与完整保存校验共同调用 `_node_ref_sites` → `_sites_in` → 原 `_check_ref_site`/`_RefScope` 规则。保留旧入口、Phase、参数规则和错误码；不运行整流 validator 再过滤问题。
- 只需要输入/config/state/history 的外层目标不做无用图门禁。需要节点/output/游标引用或 body 归属时，从所选节点与来源节点出发对原始边及 loop 成员关系做连通闭包，排除 END 作为连通顶点；交给共享私有 `_analyze_topology`。原定义、节点位置、真实边下标、entry_point 和相关分支/loop 成员全部保留，不创建裁边/补链 WorkflowDefinition。另一分量的来源声明仍存在，原可见性规则继续拒绝该引用。
- 子流准备辅助增加私有选择参数。仅所选执行子流遍历完整 pin 闭包并校验子定义；仅读取输出的来源子流只取 workflow_id/version 对应的有效输出声明，不要求其未执行 mapping、timeout 或其他业务配置完成。自动 pin 仅 prepare 允许，execute 缺 pin 仍用 SUBWORKFLOW_CONFIG_INVALID；输入 definition 与 ctx 都不被改写。
- 绑定采用最短**实际被引用**路径；重复、父子、未用及服务端来源路径均拒绝。值按 `_check_value` 复用正式字段约束并保持有限 JSON；只有原表达式进 resolver，`${...}` 和 `{ref:...}` 样例内容不二次求值。channels、默认值与读出结果均隔离副本。
- 必填字段的 default 不替代显式值；可选输入及 state 使用正式默认规则，可选父对象默认中实际存在的子值可以供对应引用使用。不要求没有引用的兄弟字段；绑定完整 object 时检查完整 fields、多余键和默认值归一化后的有限性。
- body index 默认 0，合法 body 可显式设置非 bool 非负整数；foreach 仅实际引用 item 才必须提交，显式 null 可表达；while 与 body 外拒绝 item/游标。history 仅 chat 实际引用时可提交，复用正式 role/content、转义文本，应用关闭/full/window 策略，不读取会话。

## 批准的窄范围共享提取

实施前向控制器报告 `validation ↔ graph_builder` 循环风险；控制器批准将 `_normalize_chat_payload`、`_render_history_text`、`_state_var_default` 原样下沉至已有 `outputs_contract.py`。builder 顶部导入后保留原名称路径。`interface-audit.json` 证实三个函数 AST 完全相同、14 个既有模块级公开函数参数/返回注解相同，所改引擎文件无 app.core/services/schemas 反向依赖。没有改变公共 registry、GraphBuilder、BaseNode、端口或数据类。

## TDD 及原始失败

每次 RED/GREEN/format/静态检查/最终门禁前，runner 将所有 workflow 源与测试、宿主 DTO、tests/conftest.py、pyproject.toml 及自身保存为完整 UTF-8 字节的内容寻址 `.py.txt`。command JSON 记录每个路径、SHA-256、字节数、快照路径、基线 HEAD、真实 argv/cwd、P6_ALLOW_PG、wrapper/guard hash、起止时间及 exit；完整 stdout/stderr 留在同名 log。未改动的消费源码由上述快照及明确提交基线固定。旧命令和快照均未覆盖或修剪。

所有应用/测试/lint/type/compile 命令由 `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh` 执行；未安装、同步或下载依赖，未导入 app.main/lifespan。wrapper/guard 完整留存于 Task 0 证据，本轮记录其实际哈希。

| 命令标签 | 实际结果 | 原因/修复 |
| --- | --- | --- |
| red-01 | exit 1，47 failed、1 warning | 新 DTO 与私有目标函数尚不存在；通过显式功能缺失断言 RED，无收集/联网故障 |
| green-01 | exit 0，47 passed、2 warnings | 首次 GREEN；两条 Pydantic 序列化 warning 来自测试临时字典赋给 MemoryConfig/SecretRef，随后改真实模型组件，未隐藏 warning |
| red-02 | exit 1，2 failed、60 passed | 可选父对象默认未传给引用子字段；非有限 default 未在 prepare 拒绝 |
| green-02 | exit 0，430 passed | 上述两项修复，并含全部指定旧回归，无 warning |
| red-03 | exit 1，2 failed、48 passed | 仅作来源的子流错误地要求执行配置完整；输入专用目标错误地被无用后继结构阻断 |
| green-03 | exit 0，433 passed | 来源身份/声明与执行范围分开；无需拓扑的目标不启动拓扑校验 |
| lint-01 | exit 2，55 lint errors | 54 个缺失公开 docstring 和一个未使用循环变量；补文档/改私有变量名，无 suppression |
| typecheck-01 | exit 0 | 0 errors、0 warnings |
| red-04 | exit 1，2 failed、50 passed | object 默认归一化后未再检查有限性；缺失原 entry 时未保留 ENTRY_MISSING |
| green-04 | exit 0，435 passed | 两项最小修复；含指定旧回归与覆盖记录 |
| red-05 | exit 1，1 failed、52 passed | 开放 config/secrets 键 `api-key` 被错误用作 FieldDef 声明键，暴露校验异常 |
| green-05 | exit 0，436 passed | 无声明类型的描述使用内部占位字段键，保留原引用路径；含指定旧回归与最终专项覆盖 |
| format-01/02/03 | 均 exit 0 | 精确八个源/测试文件 ruff format；各格式化前均有完整源快照 |

所有明细见本目录 `*.command.json` 和 `*.log`，索引追加在 `../commands.md`。red-01 源快照保留缺实现行为断言；GREEN 后测试正常直接导入 DTO/函数，未保留动态缺失判断。

## 最终同源码检查

产品/测试在 `green-05` 后未修改；以下最终门禁对应 `final-source-hashes.json` 的同一八文件快照。

| 命令标签 | 实际 argv 后缀 | 结果 |
| --- | --- | --- |
| final-unit | `uv run pytest -m unit -q` | exit 0；3256 passed、418 deselected，125.95 秒；无 warning |
| final-lint | `make lint` | exit 0；All checks passed |
| final-typecheck | `make typecheck` | exit 0；0 errors、0 warnings、0 informations |
| final-compile | `uv run python -m compileall -q app` | exit 0；无输出 |
| green-05 | 新 DTO/目标测试 + test_validation_refs.py、test_subworkflow_validation.py、test_var_pool.py、test_topology.py、test_chat_state.py | 436 passed；真实 resolver/VarPool 与正式 chat/state 引导回归通过 |

新增 68 项参数化用例；没有把纯实验或 Task 0 可行性证据替代产品单元测试。

## 覆盖率

最终专项加指定旧回归，对五个受影响产品模块计量：整体 1687/1990 行（84.77%，pytest 显示 85%）。相对 BASE 新增可执行行 **489/507 = 96.45%**，每个文件均超过 80%。移入的原 helper 按当前 diff 的新增行计入分母，不用全仓平均掩盖改动。

| 文件 | 新增覆盖/新增可执行行 | 比例 | 未覆盖当前行 |
| --- | --- | --- | --- |
| app/schemas/workflow_debug.py | 130/133 | 97.74% | 25、52、59 |
| app/workflow/validation.py | 324/337 | 96.14% | 1562、1611、1620、1624、1625、1723、1819、1827、1828、1889、1936、1937、1950 |
| app/workflow/topology.py | 6/6 | 100% | 无 |
| app/workflow/outputs_contract.py | 27/29 | 93.10% | 148、149 |
| app/workflow/graph_builder.py | 2/2 | 100% | 无 |

机器明细与源哈希在 `new-line-coverage.json`；原始 coverage.py 输出在 `final-focused-coverage.json`；复算脚本 `coverage-analysis.py.txt`。未声称已执行 Task 7 的全仓 backend/frontend 最终覆盖率与七维验收。

## TC 与行为映射

- DTO 缺失/null、extra、strict scalar、finite JSON、hash/limits：test_node_debug_models.py。
- 无关坏前驱/未 pin 子流、无关拓扑、相关 join 歧义、原 entry、兄弟/下游/自引用/body 外：test_node_debug_validation.py 的 target/scope/body 用例；旧 topology/refs 同跑。
- literal/ref/escaped、深副本、最短实际 binding path、父子重复、未用路径、server-owned 数据、类型/缺失/default/object 子字段：同文件 binding/default/object 用例；真实 resolve_value/VarPool 测试，不以 mock 断言代替。
- 来源子 pin 及 selected 子 task 完整闭包/输入映射：同文件 subworkflow 用例 + 既有 test_subworkflow_validation.py。
- chat history/default/window、模拟 body index/item、while/outside、task/无引用多余历史：同文件 context/chat 用例 + test_chat_state.py。

## 消费者交接（Task 2/3/4）

1. `_analyze_debug_target` 返回独立规范化 definition、该副本中的 node、tuple requirements、可空 loop_context；issues/uses 的 DSL 路径**已加 definition 前缀**。请勿重复添加。missing node 暂给 REF_NOT_FOUND，宿主先按规范映射不存在 root/key 为 404。
2. `allow_pin=True` 仅 prepare，execute 用 False。仅输出来源的 subworkflow 可能保留不完整执行配置，宿主不得为此实例化或装配能力，也不应遍历其不实际执行的子闭包。实际 selected 子流则必须完整装配所有 pin 快照。
3. 宿主 Task 2 仍需在只读准备中复用各正式节点 config 模型、安全/provider/tool 事实：Task 1 引擎只复用其现有层的 Python AST、输入登记、ref、loop/subworkflow 规则，没有从 validation 反向导入 nodes/*。能力配置不可用必须在启动前定位；本卡不实现宿主服务或执行器。
4. 把 HTTP binding.path 转为 tuple，把 `DebugContext` 转成 `model_dump(exclude_unset=True)`；否则默认序列化 null 会被误当显式非法 index/history。纯 state 仅业务/default/config/history/模拟游标，不含解析 secret 或伪造 run/trace/time/session。
5. Task 4 负责注入真实生成身份与必要宿主 secret、对所有实际原表达式纯预解析及安全复核，然后通过正式 Runnable 执行。没有执行节点、没有造 run、不含记录器、没有完整 root bootstrap/最终 output/Answer 提取。
6. Task 3 消费 DebugLimits/DebugRunView/DebugNodeView/DebugProcessSnapshot/DebugProjectionIssue。模型保留 running、null、精确身份与省略字段；DTO 本身不代替 recorder 的字节预算、脱敏与终态一致性实现。
7. Optional FieldDef 的 `default=None` 沿用正式 `_check_fields` 的未填充语义；has_default 展示显式 null 的声明信息，但并不将未提供绑定转成 null。合法 null 必须显式提供，state 则沿用自己的正式初始化规则。

## 自查与关注点

已自查全部产品 diff：无公共接口改动、无新节点类型、无 engine→host、无 app.main/网络/持久化、无 source-only 能力实例化、无新 Phase、无全量验证后筛错。三项引导 helper AST 原样，原 builder 导出可继续使用。最终格式与静态检查通过。

维护性关注：validation.py 原已 1476 行，本卡在既定唯一校验模块增加约 480 净行；保留私有分工，未擅自拆文件/扩大架构。拓扑适配对需要原图事实的目标保守分析完整相关连通分量，不对合法性失败提供替身绕过；独立契约复核应重点检查此范围与原保证产生规则。

完整 API 配置/能力安全、真实 Runnable/trace/期限、内存 recorder、只读 DB/HTTP/UI/产品链均为后续已批准任务，不宣称本卡已交付上述能力。所有产品 DoD 和最终验收判定仍归控制器。

提交前暂存检查：精确八个产品/测试文件已核对。`git diff --cached --check -- app tests` exit 0；全暂存检查 exit 2 仅因 red-01/red-05 的 pytest 原始 traceback 行尾空白。遵守不可修剪原始证据的要求，原样保留，完整输出见 staged-all-whitespace.log；未声称该全证据空白检查通过。没有已安装 pre-commit hook，未下载/安装或跳过 hook。
