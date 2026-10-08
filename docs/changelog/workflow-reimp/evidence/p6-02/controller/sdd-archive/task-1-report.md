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

---

## Fix round 1 / 5 — I1–I5 候选修复（2026-10-05）

FIX_BASE 为 `a50e5f646b5a966864b5f108b1f02bc602cce6f2`；Task BASE 仍为 `af28a4b3dbd8d74ef82dd93b9df494ee89802611`。本节替代上文首轮候选的最终源码、拓扑范围与门禁结果；历史报告/失败原样保留。本轮五项已实现候选修复，**未替控制器关闭独立 SPEC/QUALITY finding 或产品 DoD**。没有扩展 Task 2+ 服务/执行器/接口/前端，没有 subagent、push、merge、部署、真实网络/LLM/DB。

### 修复与回归映射

- **I1**：只在 debug DTO 序列化边界遍历真实 FieldDef，删除原 `model_fields_set` 未声明的 `default`，显式 null 原样保留。覆盖 DebugPrepareRequest JSON、实际 DebugPrepareResponse JSON → DebugExecuteRequest → 目标分析往返，以及 requirement.fields 的嵌套 object 子字段。正式 WorkflowDefinition/FieldDef schema 与默认 model_dump 完全不改；canonical hash 仍须按冻结的 `definition.model_dump(mode="json")` 实现。旧存储 JSON 已有 `default:null` 时不能猜测其历史来源或声称 default 不存在。
- **I2**：先用原草稿真实 sink/END 和 body ownership 事实发现 terminal 候选。`output.<key>` 的 terminal 子流即使客户端 outputs 为空，也按相关明确 pin/prepare pin 读取有效输出声明，再判定唯一来源与原作用域。只读来源不会校验/执行其输入映射或加载其实际不运行的子闭包。新增单提供者、被旧 outputs 隐藏的多提供者、无关 nonterminal 未配置子流回归；原对象 outputs 保持不变。
- **I3**：必要作用域改为目标和实际引用源的反向依赖锥，并闭合相关 loop owner/member。所有通向目标/来源的原路径、条件替代入口、相关 SCC 回边都在锥内；原离锥出边保留真实 edge index 与真实 target，作为局部 postdominance 证明边界。边界无返回路径，否则反向闭包会将其收入锥内。共享 `_join_regions` scoped 模式保留分支的离锥选择，不把它们改写成目标/join/END，也不能凭省略分支造 AND 保证；只把锥内共同完成边界纳入 join。传入始终是完整原 WorkflowDefinition，没有删边补链的新 DSL，也不是完整 validator 后筛错误。正式 analyze_topology 默认全图行为不改。
  - 回归包括 `before→emit→after→missing` 允许；`missing→emit` 回流、未知前驱仍按原 edge index 拒绝；相关 GRAPH_JOIN_AMBIGUOUS 原测试仍拒绝。
  - 并行真正 join 可保证 right；条件 merge 和 right 的不返回替代出口不能保证 right，精确 REF_NOT_GUARANTEED。
  - 不相关后继非法环不抹掉 before 保证；相关 dispatch 环保留轮次入口、回边及合法 exit/non-exit 可见性；两个 loop owner 的歧义仍 LOOP_NESTED_CROSS。
- **I4**：共享 `_check_node_keys` 增加默认不变的私有选取参数，仅对当前目标复用结构规则。真实 WorkflowDefinition.model_validate 后的 Bad-Key 返回 NODE_KEY_INVALID，原始位置 `definition/nodes/0/key`。没有宿主复制正则，也没有更改公共校验入口/Phase。
- **I5**：`_debug_json_safe` 使用现有栈安全 finite JSON 判断、真实 Pydantic `to_json` 和实际隔离复制能力作预检，不设自造深度常量。`_debug_definition_issues` 在 Any 默认/状态/config/输入/条件及全定义序列化/副本边界返回 DEBUG_INPUT_INVALID；无法表示的 600 层有限 JSON 不再泄漏 RecursionError。DTO 入站得到固定安全 ValueError/ValidationError（definition 定位），私有分析给原字段路径（例如 definition/inputs/0/default），不回显异常或值。
  - 覆盖 input default、state default、config、直接私有 binding、loop item、被选中子流 outputs 默认及真实被调用后代默认；仅输出来源不检查未运行后代的深层默认。
  - 可表示的 100 层有限 JSON 经真实 DTO JSON 往返、默认填充、隔离 state 和 VarPool.get 成功，证明没有一概禁止深层 JSON。
  - 对来源只预检将被复制的输出契约；真实 selected child 预检完整实际 pin 调用树（循环身份 visited），保留正式 nesting 规则继续报其错误。

### 本轮自评发现的序列化 schema 回归

wrap serializer 的 `dict[str, Any]` 返回注解使 Pydantic serialization OpenAPI schema 退化成 additionalProperties=true 字典。新增 `test_debug_wire_serialization_retains_named_openapi_contracts` 真实 RED 后，最终使用框架 `__get_pydantic_json_schema__` hook，将当前模型原 typed core schema（只去掉 serializer 描述）交回 handler；没有手写或复制 DSL/DTO schema。字段/必填/嵌套 definitions 继续由 Pydantic 生成，真实 JSON 序列化继续保留 default 存在性。公开 DTO 字段 AST 与 FIX_BASE 完全相同。

中间 `json_schema_mode_override="validation"` 未解决该退化，已移除。离线 `Self` return_type 探针实际出现 PydanticSerializationUnexpectedValue 警告并因递归抛 PydanticSerializationError，保存 `fix1-serializer-probe.py.txt/.log/.command.json`，没有将探针代码并入产品或压制警告。最终 schema/往返测试全部保留，最终检查无 warning。

### RED、失败与中间结果（不冒充最终同快照证据）

- `fix1-red-01`：11 failed / 71 passed。真实缺失 default presence、pin 来源及歧义、后继误阻断、目标 key、有限深层默认/绑定的 RecursionError；非环境/collection 失败。
- `fix1-green-01`：3 failed / 79 passed，剩 I2/I3。
- `fix1-green-02`：1 failed / 449 passed，I2 fixture 的 Python return value 与新声明 result 不一致触发 PYTHON_RETURN_KEYS。修正 fixture 为真实合法返回，并暂时还原 I2 原发现逻辑，单独保存下一轮 RED 源快照，随后恢复修复逻辑。
- `fix1-red-02`：4 failed / 87 passed。两个 I2 真正 pin 反例及两个相关 child 默认复制 RecursionError。`fix1-green-03`：459 passed。
- `fix1-focused-coverage`：459 passed；补充 cycle/真实后代边界后 `fix1-final-focused`：464 passed。这两个名字含 final 的记录均为中间历史版本，不是下文最终快照。
- `fix1-red-03`：1 failed / 19 passed，真实 OpenAPI additionalProperties=true 回归；mode override 后 `fix1-final-focused-02` 仍 1 failed / 464 passed。
- `fix1-final-unit`：误在读取 focused 失败前排入执行，1 failed / 3284 passed / 418 deselected；唯一失败同上述 OpenAPI 回归。修复工作与该旧进程期间交叠，记录仅用于历史失败，不作为稳定快照证据。原进程完成后才再跑完整 unit。
- `fix1-green-schema`：20 passed；`fix1-final-focused-03`：465 passed；`fix1-final-unit-02`：3285 passed / 418 deselected（124.30s）。随后 typecheck 发现声明问题，因此这些通过结果也不是最终同快照门禁。
- `fix1-final-typecheck`：exit 2，1 error / 1 warning：source-only 递归 FieldDef 路径列表被推断为定长二元 tuple；Pydantic schema hook 缺 @override。补显式 `list[tuple[tuple[str, ...], FieldDef]]` 与 @override，无业务逻辑变更；未压制诊断。最终全套门禁在该修正后的同一快照重新确认。
- 所有 `fix1-format-01..05` 实际 exit 0，完整格式命令/修改前字节快照均保留。

### 最终稳定源码门禁

所有 app/test/import/lint/type/compile 命令仍由原 immutable runner 加 `env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh` 执行；wrapper/guard SHA 和完整 argv、actual exit、合并 stdout/stderr 写入每条 `.command.json/.log`。每条命令前保存 112 项消费源的完整 UTF-8 `.py.txt` 字节快照（内容寻址去重），包括未修改消费文件及 runner。本轮最终记录仅以下五条：

| 最终命令标签 | Exit | 实际结果 |
| --- | --- | --- |
| `fix1-final-focused-04` | 0 | 465 passed；五组旧回归及当前 DTO/validation；coverage |
| `fix1-final-unit-03` | 0 | 3285 passed，418 deselected，128.55s |
| `fix1-final-lint-02` | 0 | All checks passed |
| `fix1-final-typecheck-02` | 0 | 0 errors / 0 warnings / 0 informations |
| `fix1-final-compile` | 0 | compileall -q app；空日志 |


`fix1-snapshot-integrity.json` 核对本轮所有历史快照字节/UTF-8/SHA，并确认上述五条 **全部 112 项源字节与当前文件一致**。原始大段 traceback/警告/行尾空白未修剪、未覆盖。统计脚本仅使用 stdlib/Rich 文件读取，不导入 app，因此按授权使用 `.venv/bin/python`；脚本与生成 JSON 一并保留。

### 覆盖率、冻结与最终源码

`fix1-final-focused-04` 覆盖五个 Task 1 产品模块，共 1800/2110 可执行行（85.31%，工具显示 85%）。相对本轮 FIX_BASE 新增/改写行 **140/146 = 95.89%**；相对原 Task BASE 新增行 **609/634 = 96.06%**。分别见 `fix1-final-fix-new-line-coverage.json`、`fix1-final-task-new-line-coverage.json` 和 `fix1-final-focused-04-coverage.json`，可用保留的 `fix1-final-coverage-analysis.py.txt` 按指定 baseline 复算。不是 Task 7 全仓最终覆盖率或产品验收。

`fix1-final-interface-and-source-audit.json` 及其脚本证明：14 个既有模块级公共函数签名保持；全部 debug DTO 字段声明保持；三个移入 outputs_contract 的初始化 helper 与 Task BASE 整函数 AST 仍相同；dsl.py、var_pool.py、models.py 原字节不改；新增 engine 不反向依赖 host 且 imports 在顶部。

| 路径 | 本轮状态 | SHA256 | 字节 |
| --- | --- | --- | --- |
| app/schemas/workflow_debug.py | changed | `38f0d7cd359b20e5867ff6e567f736b5a38bdebc4a323a48a71e53f0f7cbd53c` | 8156 |
| app/workflow/validation.py | changed | `c5007f95e8cf6a12918dacc56dfbc820e456a548cf9dc8dc09c892d7fac295c5` | 90385 |
| app/workflow/topology.py | changed | `0d04ec6a71ee0896a26b9b5af9086466f56de2647a04634fd63c013f20c19080` | 27620 |
| app/workflow/outputs_contract.py | unchanged | `cc7789e098e6609ddef53431ded3cf96913f562bd6030631d01b96d9fe8b1726` | 7427 |
| app/workflow/graph_builder.py | unchanged | `dbb5c5fb09e54dfe66a6ff24f256c9caea4d4730b80a8bac75ceadd06cb94cc4` | 33348 |
| tests/unit/workflow/p6_debug_fixtures.py | changed | `6e4a68f661a4748347a29a70c803c88a60d6b381506d24cc92de604816a55ac1` | 1747 |
| tests/unit/workflow/test_node_debug_models.py | changed | `37be4bf5538d8147ae83bba7b2754e8ccc25d9ccc18d77a83805fdffa2d70dcd` | 7387 |
| tests/unit/workflow/test_node_debug_validation.py | changed | `33d09b2ebbfb01597b19b0570eaef1539e2a81f4f79fb60ecd8440709004c621` | 35095 |


本轮实际修改产品/测试仅上表标注 changed 的 6 条；outputs_contract.py、graph_builder.py 本轮未改，仅为首轮共享语义和同快照消费审计列出。此外修改当前 Task 1 报告、追加 commands.md、保存 Task 1 自有证据。控制器/reviews 目录未暂存。自评已核对产品 diff、依赖方向、原图证明边界、字面 binding、有限 JSON 及 DTO 安全序列化，未把测试样例错误或工具失败隐去。

### Task 2/3/4 必须遵守的交接补充

1. **线上的 definition JSON 使用 debug DTO 序列化**（model_dump(mode="json") / model_dump_json），不可先把单独 `definition.model_dump()` 的结果替换进响应而丢失声明存在性。requirement.fields 同样由 debug DTO 序列化。入站源 JSON 明示 null 就保留为明示 null；无法恢复历史省略信息。
2. canonical hash 继续用冻结 `definition.model_dump(mode="json")`，不要为了存在性私自修改 hash 契约。hash 前先完成 DTO/私有目标分析的 JSON/copy preflight；不能在 preflight 之前对任意接受的 Any 默认执行递归 JSON/hash/copy。内部重新组装 definition/pin 后仍应使用目标分析结果并观察 report；对运行后的非 JSON 输出投影仍归 Task 3/4，不能用本输入预检代替。
3. `output.*` 来源发现需要相关原 terminal pin 的输出契约事实，即使草稿 outputs 没写；来源-only 只读装载声明，实际 selected 子流才完整装配/检查调用闭包。不得把 unrelated nonterminal 子流加入能力依赖。
4. `DebugContext` 仍须 `model_dump(exclude_unset=True)` 后传给私有值校验，避免把未填 index/history 当显式 null。调试预检的 DEFAULT/JSON/copy 错误为执行前结构化问题，不留给真实节点执行器处理。
5. 原报告所列配置模型/provider/tool 安全、真实身份/期限/trace、只读宿主组装和后续 recorder/API/UI 责任保持。维护性关注仍是较大的 validation.py 和需独立复核的必要拓扑证明；本卡没有擅自拆架构或宣布下游任务完成。

提交步骤状态（首次尝试）：精确 git add 的 require_escalated 自动审核两次因模型容量不足失败，动作未执行，非不安全判定；未绕过检查。记录见 fix1-git-approval-failure.json。因此此时 HEAD 仍为 FIX_BASE，尚未执行暂存后 diff/commit；等待控制器处理该审批基础设施阻塞。最终产品门禁及源快照核对不受影响。
