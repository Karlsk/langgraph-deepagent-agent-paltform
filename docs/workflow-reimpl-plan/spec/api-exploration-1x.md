# 1.x API 探索任务书与报告（api-exploration-1x）

| 项 | 值 |
| --- | --- |
| 文档版本 | v1.3（2026-09-24）：历史实验保留；Task 2 Fix-01 原生门控 CLOSED |
| 角色 | CONTRACT 第 7 章 **R-EXP 探索先行规则**的执行载体 |
| 执行时机 | Phase 0（spec-00 TC4-6），**全部闭环是 M1 开工前置条件** |
| 版本基准（uv.lock） | langgraph 1.0.2 / langchain 1.0.5 / langchain-core 1.0.4 / langchain-openai 1.0.2 / pydantic 2.11 / Python 3.13 / tenacity 9.1.2 / httpx 0.28.1 |
| 门禁映射 | EXP-G → spec-02/06/07；EXP-C → spec-03/07；EXP-L → spec-04；EXP-X → spec-00/01 |

---

## P6-02 追加门控（2026-10-03；CLOSED，独立复核及证据闭环）

用户已批准 [P6-02 spec/设计及定向契约增补](../../changelog/workflow-reimp/spec-p6-02-single-node-debug.md)，
最高权威为 CONTRACT-v2 v2.6.2；[独立实施计划](../../superpowers/plans/2026-10-02-workflow-p6-02-single-node-debug.md)已另获用户批准。
本节仅登记门禁，不修改历史实验结论，不能将历史 CALLBACK/LOOP/SEND 或 SSE 实验当作该门禁已关闭。

| EXP | 实测范围 | 阻塞 | 状态/证据 |
| --- | --- | --- | --- |
| EXP-P6-02 | 真实 BaseNode Runnable 的 callback/离线 tracing/线程上下文，body 模拟 NodeMeta，active definition 到 pinned child registry，soft deadline/finally reset | TC-P6-02-04 及依赖执行器 | CLOSED；12 核心探针 + 8 清理/日志回归通过，独立契约/质量及限定修复复核闭环；失败历史/实际版本/完整源码/命令/复核见 [探索记录](../../changelog/workflow-reimp/p6-02-exploration.md)；不等于产品 TC 验收 |

只能先编写离线表征测试，不为关闭门禁改产品或跳过正式模板。偏差按最高契约变更流程处理；
只有实际探针、主代理核查及独立复核完成后才可 CLOSED，EXP 不等于产品验收通过。

---

## Fix-01 追加门控（2026-09-24；Task 2 原生实验 CLOSED）

最高权威为 [CONTRACT v2.3.0](../../changelog/workflow-reimp/CONTRACT-v2.md)；
Task 2 已记录当前依赖版本、离线命令、观测、所选原生配方及项目编译器回归要求。
这里 CLOSED 表示原生实测与 Task 2 独立评审通过。Tasks 6–10 的生产回归也已逐任务评审；
最终命令/结果及整分支终审状态见 [Fix-01 验收记录](../../changelog/workflow-reimp/fix-01-acceptance.md)。

| 原 EXP 分类 | Fix-01 必测范围 | 状态 |
| --- | --- | --- |
| EXP-VARCHAN | 嵌套可变值读写/drain/overlay 隔离；多个独立 loop scope；多终端 output 合并；无全局 sys 写冲突；普通 outputs 空字典完整覆盖 | CLOSED（原生；生产回归见验收记录） |
| EXP-LOOPCYCLE | 显式条件 body 唯一入口/共同末节点；交替分支无旧值；同图嵌套拒绝；支持结构及合成节点真实步数 | CLOSED（原生；生产回归见验收记录） |
| EXP-SEND | 每实例条件图与本地字典/输出闸门；超限零分发；空 items 后继；乱序有序聚合；独立预算/并发上限 | CLOSED（原生；生产回归见验收记录） |

fan-out 同时测不等长、分支内条件、独立 loop、重复激活与 join 恰一次；不等待未选路径。
**有限预算已冻结**：CONTRACT §4.9 的 `W+1` 与 child `B+1`，包含 cursor/dispatch/
finalize/completion/join、普通长路径和合法环结构。39 项新原生测试关闭可行性门控；
不是项目 compiler/VarPool 已修复的证据。各分类 Fix-01 追加节记录版本、观测与下游断言。

**下文历史证据的适用范围**：所有既有版本、命令、原始观察、勾选与「闭环」小结原样保留，
仅对当时探针成立，不能关闭上表。尤其下列推论已被 Fix-01 撤销：

- 线性 body/等长菱形可推广到隐式 body 链、任意条件 DAG 或不等长 join；
- EXP-LOOPCYCLE-3 的嵌套原生小图可作为同图 loop 嵌套受支持的证明；当前输入一律拒绝；
- 单 cursor 覆写全局 sys 能证明多个 loop/run/Send 的上下文隔离；
- EXP-SEND-2 的共享 LastValue 冲突必然要求所有 body outputs/meta 对节点暴露 add-reducer list；
- EXP-LOOPCYCLE-1/闭环小结、EXP-SEND-8/闭环小结的旧公式安全结论能覆盖新配方或深嵌套；
- 旧 AD-V2-15「失败可降级串行 map」仍可执行。当前原生配方失败须阻塞并报告，不降级。

历史签字不表示 Fix-01 已验收，也不改写历史测量事实；Task 2 已在相应分类追加新证据（与以下历史块明确分开）。

---

## 0. 使用规则

1. **闭环标准**：每个 EXP 项的"实测结果"栏填写实测行为 + 证据（`.venv` 源码 `路径:行号` 或离线脚本输出），并在"结论"栏勾选【吻合】或【偏差】。全部 EXP 闭环后才允许进入被门禁的 spec 编码。
2. **允许手段**（四选一或组合，项内已指定）：
   - `SRC`：读 `.venv` 内已装包源码（`uv run python -c "import <pkg>; print(<pkg>.__file__)"` 定位）；
   - `REPL`：离线实例化/内省脚本（`uv run python -c ...`，**禁止真实网络调用**）；
   - `MOCK`：mock 传输层（`httpx.MockTransport` / 假 transport）驱动的 characterization test；
   - `TEST`：写入 `tests/integration/workflow/` 的 characterization test（可长期保留作回归）。
3. **禁止**：真实调用 OpenAI/Anthropic API；依赖未安装版本的文档记忆（一切以下述锁定版本实测为准）。
4. **偏差处置**：实测与"规划文档假设"不符 → **停止相关编码** → 按 CONTRACT 第 11 章变更流程提出 2-3 个方案（含回退方案）→ 决策后回写本文件与 CONTRACT。
5. **填写规范**：实测结果用客观描述（行为 + 证据），不写推测；无法离线验证的项标记【阻塞】并立即提问。

---

## EXP-G 图构建（langgraph 1.0.2）— 门禁 spec-02 / spec-06 / spec-07

### EXP-G1 pydantic 模型作为 state schema

- **API 点**：`StateGraph(state_schema)` 接受 pydantic `BaseModel` 子类（含 `create_model` 产物）。
- **规划文档假设**：`create_model("DynamicWorkflowState", **fields, __base__=_DynamicStateBase)`（`extra="allow"` 基类）生成的模型可直接传给 `StateGraph`，langgraph 按字段注解推断 channel（D1/D2）。
- **验证方法**：SRC（`langgraph/graph/state.py` 中 `StateGraph.__init__` 与 state schema 分支）+ REPL（生成动态模型 → `StateGraph(model)` → 编译空图）。
- **实测结果**：吻合。`create_model("DynamicWorkflowState", **fields, __base__=_DynamicStateBase)`（`extra="allow"` 基类）可直接传入 `StateGraph` 并编译。SRC：`__init__` 不区分 pydantic/TypedDict，统一走 `_add_schema` → `_get_channels`（`.venv/.../langgraph/graph/state.py:187-239`、`state.py:1306-1326`），后者用 `get_type_hints(schema, include_extras=True)` 从类型注解推 channel，任何带 `__annotations__` 的类型均可；`_warn_invalid_state_schema`（`state.py:92-101`）只拒非 type 对象。REPL：四字段动态模型推得 channels `{input: LastValue, history: BinaryOperatorAggregate, mode: BinaryOperatorAggregate, plain: LastValue}`，`compile()` 成功。TEST：`tests/integration/workflow/test_exploration_graph.py::test_g1_dynamic_pydantic_model_as_state_schema` 绿。
- **结论**：【吻合】

### EXP-G2 Annotated reducer 的 channel 推断

- **API 点**：`Annotated[list, operator.add]` / `Annotated[T, _last]` 在 pydantic 字段上被识别为聚合 channel；未标注字段为 LastValue（后写覆盖）。
- **规划文档假设**：reducer 放 annotation 位置（二元组 `(annotation, FieldInfo)`）即被识别；未标注字段默认 LastValue（K3/D2）。
- **验证方法**：SRC（langgraph channel 推断逻辑）+ TEST（两节点各返回 `{"history": [x]}`，断言终态合并为 `[x, y]`；未标注字段两次写后者覆盖）。
- **实测结果**：吻合。SRC：`_get_channel`（`state.py:1341-1364`）优先识别 `Annotated` 元数据中的 BaseChannel，其次 `_is_field_binop`（`state.py:1381-1399`）把 `Annotated[T, <二元可调用>]` 末位元素识为 reducer → `BinaryOperatorAggregate`（签名必须恰两个位置参数，否则 `ValueError`）；无标注字段 fallback `LastValue`（`state.py:1362-1364`）。pydantic 二元组 `(Annotated[list, operator.add], default)` 形态经 `get_type_hints(include_extras=True)` 正常进入上述判定。TEST：两节点各返 `{"history": [x]}` 终态合并 `["a","b"]`；`Annotated[str, _last]` 与未标注字段均后写覆盖（`test_g2_g3_reducer_merge_partial_update_and_input_form` 绿）。
- **结论**：【吻合】

### EXP-G3 add_node 的输入形态与返回值合并语义

- **API 点**：`graph.add_node(name, RunnableLambda(func))`；节点 func 收到的输入形态（dict 还是模型实例）、返回 dict 如何合并入 state。
- **规划文档假设**：func 收到可 `convert_state_to_dict` 处理的对象；返回 `dict` 为**部分更新**，按 channel 语义合并（K4/R3）。
- **验证方法**：SRC + TEST（EchoNode 返回部分键，断言未返回键保持原值；记录 func 实参类型）。
- **实测结果**：吻合。`add_node(name, RunnableLambda(func))` 形态可用（`state.py:349-462`，Runnable 分支取 `get_name()`）。**func 实参是 pydantic 模型实例**（REPL 实测 `type(state) == DynamicWorkflowState`，state schema 为 pydantic 时 langgraph 先构造模型再传入），可被 `convert_state_to_dict` 的 `model_dump()` 分支处理，符合 R3 假设。返回 dict 为部分更新：`_get_updates`（`state.py:954-967`）把 dict 拆为 `(key, value)` 写入对应 channel，未返回键保持原值（TEST 实测 `input` 未被 node_b 返回仍为 `"hello"`），按 channel 语义合并（add 累加 / LastValue 覆盖）。
- **结论**：【吻合】（备忘：实参是模型实例而非 dict，节点入口必须走 `convert_state_to_dict`，不可直接下标取键）

### EXP-G4 add_conditional_edges 的 1.x 签名与 path_map 行为

- **API 点**：`graph.add_conditional_edges(source, path_func, path_map)`；`path_func(state) -> str` 返回值经 `path_map` 映射到目标节点。
- **规划文档假设**：三参形态可用；`path_map` 为 `dict[str, str]`，可把 `"END"` 映射为 `END` 常量（K7）。
- **验证方法**：SRC（`langgraph/graph/graph.py` 签名与文档字符串）+ REPL（最小条件图编译 + invoke）。
- **实测结果**：吻合。注：1.0.2 无 `graph/graph.py`，签名在 `langgraph/graph/state.py:613-658`：`add_conditional_edges(source, path, path_map=None)` 三参形态可用，`path_map: dict[Hashable, str] | list[str] | None`；`BranchSpec.from_path`（`langgraph/graph/_branch.py:89-120`）将 dict 原样 copy、list 转恒等 dict。REPL/TEST：`path_func(state) -> str` 返回值经 `path_map={"finish": END, "cont": "other"}` 映射，命中 `END` 常量后图正常终止、未路由分支不执行（`test_g4_conditional_edges_path_map_to_end` 绿）。把字面量 `"END"` 映射为 `END` 常量（K7）的做法成立。
- **结论**：【吻合】

### EXP-G5 START / END 常量

- **API 点**：`from langgraph.graph import START, END`；`add_edge(START, x)` / `add_edge(x, END)` / `set_entry_point`。
- **规划文档假设**：常量可导入；`set_entry_point(name)` 等价于 `add_edge(START, name)`；边 target `"END"` 字面量需映射为 `END` 常量（K6）。
- **验证方法**：SRC（`langgraph/constants.py` 或 `langgraph/graph/__init__.py` 导出面）+ REPL。
- **实测结果**：吻合。`from langgraph.graph import START, END` 可用（`__init__.py` 导出面含二者）；实值 `START == "__start__"`、`END == "__end__"`（`langgraph/constants.py:28,30`，`sys.intern` 哨兵字符串）。`set_entry_point(name)` 源码即 `return self.add_edge(START, key)`（`state.py:705-716`），REPL 实测调用后 `(START, "n") in graph.edges`。边 target 用字面量 `"END"` 不会自动等于 `END`（实值是 `"__end__"`），GraphBuilder 必须显式映射（K6 假设成立）。TEST：`test_g5_start_end_constants_and_entry_point` 绿。
- **结论**：【吻合】

### EXP-G6 compile() 产物与 invoke 的输入输出形态

- **API 点**：`graph.compile()` 返回类型；`compiled.invoke(input_dict, config)` 的输入校验、输出形态；`config`（tags/callbacks）向节点 func 的传播。
- **规划文档假设**：返回 `CompiledStateGraph`；`invoke(dict)` 返回终态 dict（含 extra 键）；config 沿 Runnable 协议传播（K6/K8）。
- **验证方法**：SRC + TEST（带 config 的 invoke，断言输出形态与 config 可达性）。
- **实测结果**：吻合（含两条备忘）。`compile()` 返回 `CompiledStateGraph`（`state.py:801-811` 签名；实例是 `Pregel` 子类即 Runnable）。`invoke(dict)` 返回普通 `dict`，config 的 `tags`/`metadata` 可传到双参节点 func（实测 `tags=["mytag"]` 可达，Runnable 协议传播成立）。备忘 1：终态 dict **仅含声明字段**，不含 extra 键（见 G8 偏差）。备忘 2：输入 dict 不经 pydantic 校验——输入直接作为 channel 更新写入，坏类型（如 `history="x"`）直到 reducer 处才报 `TypeError: can only concatenate list...`，而非 `ValidationError`，引擎入口校验需自行把关。TEST：`test_g6_invoke_output_dict_and_config_propagation`、`test_g6_invoke_input_not_pydantic_validated` 绿。
- **结论**：【吻合】（输出含 extra 键的子句除外，归入 G8 偏差处置）

### EXP-G7 节点异常的传播行为

- **API 点**：节点 func 抛出自定义异常（如 `ConditionNotMatchedError`）时，`invoke` 如何传播（原样 or 包装）；无 checkpointer 时的行为。
- **规划文档假设**：异常原样向调用方传播，`execute_workflow` 可捕获并重抛（R6/S6）；本期**无 checkpointer**。
- **验证方法**：TEST（节点抛 `ConditionNotMatchedError` → `pytest.raises` 断言类型与消息不被吞/不包装）。
- **实测结果**：吻合。无 checkpointer 时，节点 func 抛出的自定义异常经 `invoke` **原类型原消息**传播（`pytest.raises(_ConditionNotMatchedError, match=...)` 命中，未被包装为 langgraph 异常）；条件路由 path_func 内抛异常同样原样传播。`execute_workflow` 可直接捕获引擎异常族（R6/S6 可行）。TEST：`test_g7_node_exception_propagates_unwrapped`、`test_g7_path_func_exception_propagates_unwrapped` 绿。
- **结论**：【吻合】

### EXP-G8 langgraph 1.0.2 × pydantic 2.11 兼容性边界

- **API 点**：动态模型（`create_model` + `extra="allow"`）在 langgraph 输入校验/序列化路径上的行为；extra 键在终态中的保留。
- **规划文档假设**：extra 键可写入并在终态保留（K2 Dify 风格）。
- **验证方法**：TEST（节点写未声明键 `foo` → 终态含 `foo`；记录有无告警/异常）。
- **实测结果**：**偏差**。`extra="allow"` 动态模型下，节点返回的未声明键 `foo` **被静默丢弃**（无告警、无异常，`warnings.catch_warnings(record=True)` 捕获为空）；invoke 输入 dict 中的未声明键同样被丢弃。根因（SRC）：channel 集合在 `StateGraph.__init__` 时由 `_get_channels` 从类型注解一次性冻结（`state.py:1306-1326`），运行期节点更新经 `attach_node._get_updates` 按 `k in output_keys` 过滤（`state.py:954-967`），START 输入也按 input_schema 声明键过滤（`state.py:942-948`）：pydantic `extra="allow"` 只影响模型自身校验，对 langgraph 的 channel 写入面**无效**。K2“extra 键写入并在终态保留”假设不成立。TEST 已固化实际行为：`test_g8_extra_keys_silently_dropped`、`test_g8_input_extra_keys_also_dropped`。已按 CONTRACT §11 上报 3 个备选方案，**2026-07-30 决策：采纳方案 1（构建期预声明双写键）**——StateModelFactory/GraphBuilder 在 `create_state_model` 阶段按 `definition.nodes` 为每个节点自动注入 `{node_name}_result: (Any, None)` 声明字段（走 LastValue channel），S4 双写语义完整保留；除此之外的任意 extra 键定为**不支持**，YAML `state_schema` 必须显式声明。具体设计留待 spec-02 实施时落地；CONTRACT §4.3 与 spec-02 已加修订备注。
- **结论**：【偏差-已决策】（CONTRACT §11 已走完：2026-07-30 拍板方案 1；影响面收敛为 spec-02 StateModelFactory 预声明 `{node_name}_result` 字段 + K2 extra 语义改写为“仅声明键”）

---

## EXP-C Runnable 契约（langchain-core 1.0.4）— 门禁 spec-03 / spec-07

### EXP-C1 RunnableLambda func 签名规则

- **API 点**：`RunnableLambda(func)` 的 func 支持哪些签名（单参 `func(state)`；双参 `func(state, config)` 的注入条件——参数名/类型注解要求）。
- **规划文档假设**：单参 `func(state) -> dict` 可直接使用（K4）；若声明第二参，langchain 注入 `RunnableConfig`。
- **验证方法**：SRC（`langchain_core/runnables/base.py` 中 `RunnableLambda` 的 `acall`/调用逻辑与 config 注入判定）+ REPL（两种签名各跑通）。
- **实测结果**（SRC+REPL+TEST，langchain-core 1.0.4）：
  - 单参 `func(state)` 直接跑通：`RunnableLambda(lambda s: {"out": s["in"]+1}).invoke({"in":1})` → `{"out": 2}`。
  - **config 注入判定是「参数名」而非「第二参位置」或「类型注解」**：`utils.py:92 accepts_config` 用 `signature(callable).parameters.get("config") is not None` 判断；注入发生在 `config.py:399 call_func_with_variable_args`（`kwargs["config"]=config`），经 `base.py:4714 RunnableLambda._invoke` 调用。
  - 双参 `def node(state, config)`：`config` 被注入为普通 `dict`，含 `ensure_config` 默认键 `{tags, metadata, callbacks, configurable, recursion_limit}`（REPL 实测 `type=dict`，`keys=['callbacks','configurable','metadata','recursion_limit','tags']`）。
  - 反例 `def node(state, cfg=None)`（第二参名非 `config`）→ **不注入**，`cfg` 保持默认 `None`（证明非按位置注入）。
  - 证据：`tests/integration/workflow/test_exploration_runnable.py::test_c1_*`（3 例，`uv run pytest -m integration` 通过）。
- **结论**：**吻合**（附精确用法：节点若要接收 `RunnableConfig`，第二参数必须**恰命名为 `config`**；引擎节点将采用 `def node(state, config)` 签名，假设 K4 成立）。

### EXP-C2 with_config(tags=[name]) 的 tags 透传

- **API 点**：`RunnableLambda(func).with_config(tags=[name])` 后，tags 是否出现在 func 收到的 config 中（K4 tags 约定依赖此行为）。
- **规划文档假设**：`with_config` 的 tags 合并进运行时 config，可在 func 内（若接收 config）或 callback 中观测。
- **验证方法**：SRC + REPL（双参 func 打印/断言 `config.get("tags")`）。
- **实测结果**（REPL+TEST，langchain-core 1.0.4）：
  - `RunnableLambda(node).with_config(tags=["my_node"]).invoke(...)` → func 内 `config.get("tags") == ["my_node"]`，tags 确实合并进运行时 config 并对（接收 `config` 的）func 可见。
  - 绑定 tags 与 invoke 时 `config={"tags":["b"]}` 合并为**排序去重并集** `["a","b"]`（证据 `config.py:352-355 merge_configs` tags 分支 `sorted(set(base + config))`）。
  - 证据：`test_exploration_runnable.py::test_c2_with_config_tags_visible_in_func`、`::test_c2_bound_tags_merge_with_invoke_tags`。
- **结论**：**吻合**（K4 的 tags 约定成立；注意多来源 tags 会被排序去重合并，节点内不能假设 tags 顺序或单一来源）。

### EXP-C3 RunnableConfig 结构与 callbacks 字段

- **API 点**：`RunnableConfig` 的字段集（tags/metadata/callbacks/run_name 等）与类型。
- **规划文档假设**：`config: RunnableConfig` 为 TypedDict/dict 形态，含 `tags` 与 `callbacks`。
- **验证方法**：SRC（`langchain_core/runnables/config.py`）。
- **实测结果**（SRC，`config.py:49`）：`RunnableConfig(TypedDict, total=False)`，字段集：`tags: list[str]`、`metadata: dict[str, Any]`、`callbacks: Callbacks`、`run_name: str`、`max_concurrency: int | None`、`recursion_limit: int`、`configurable: dict[str, Any]`、`run_id: uuid.UUID | None`（共 8 个，含 `tags` 与 `callbacks`）。`CONFIG_KEYS`（`config.py:101`）为同一集合；`ensure_config` 默认填充 `tags/metadata/callbacks/recursion_limit/configurable` 五键。证据：`test_exploration_runnable.py::test_c3_runnable_config_field_set`。
- **结论**：**吻合**（`config: RunnableConfig` 为 `total=False` 的 TypedDict/dict 形态，含 `tags` 与 `callbacks`；运行时注入的 dict 未设置的键需用 `config.get(k)` 取，不能假设 `run_name`/`run_id`/`max_concurrency` 一定存在）。

---

## EXP-L LLM 客户端（langchain-openai 1.0.2 + langchain-anthropic 1.0.4）— 门禁 spec-04

### EXP-L1 ChatOpenAI / ChatAnthropic 1.x 构造参数

- **API 点**：`ChatOpenAI(model=?, api_key=?, base_url=?, temperature=?, max_tokens=?, timeout=?, max_retries=?)` 与 `ChatAnthropic` 对应参数名与默认值；`extra_params` 的透传通道（`model_kwargs`?）。
- **规划文档假设**：可按 `LLMConfig` 字段直接构造；anthropic 的 `max_tokens` 可能有必填/默认值差异。
- **验证方法**：SRC（两包 `chat_models.py` 的字段定义）+ REPL（离线实例化，env 设哑密钥，断言属性落位）。
- **实测结果**（SRC+REPL+TEST，langchain-openai 1.0.2 / **langchain-anthropic 1.0.4** / openai SDK 2.7.1 / anthropic SDK 0.120.2）：
  - 两类均 `populate_by_name=True`，统一 kwarg 面 `model/api_key/base_url/temperature/max_tokens/timeout/max_retries/model_kwargs` **全部经 alias 落位成功**（REPL 断言属性值逐一吻合）。字段↔alias 映射：
    - `ChatOpenAI`（`langchain_openai/chat_models/base.py:470-641`）：`model_name`(alias `model`，默认 `"gpt-3.5-turbo"`)、`openai_api_key: SecretStr|None|Callable`(alias `api_key`，`secret_from_env("OPENAI_API_KEY", default=None)`)、`openai_api_base`(alias `base_url`)、`temperature: float|None=None`、`max_tokens: int|None=None`(alias `max_completion_tokens`，见 `base.py:2832`)、`request_timeout`(alias `timeout`)、`max_retries: int|None=None`（None 时用 openai SDK 默认 2）、`model_kwargs: dict`（extra_params 透传通道，另有 `extra_body` 供非标准 provider 参数）。
    - `ChatAnthropic`（`langchain_anthropic/chat_models.py:1430-1497`）：`model: str`(**必填**，alias `model_name`)、`anthropic_api_key: SecretStr`(alias `api_key`，`secret_from_env("ANTHROPIC_API_KEY", default="")`)、`anthropic_api_url`(alias `base_url`，默认 `https://api.anthropic.com`)、`temperature: float|None=None`、`max_tokens: int|None`(alias `max_tokens_to_sample`)、`default_request_timeout`(alias `timeout`)、`max_retries: int = 2`、`model_kwargs: dict`。
  - **max_tokens 差异**（假设中的"必填/默认值差异"实测确认）：ChatAnthropic 构造时 `set_default_max_tokens`（`chat_models.py:1587-1591`）按模型家族自动填充——`claude-sonnet-4-5` → 64000，未知家族 fallback 4096（`_default_max_tokens_for`，`chat_models.py:76-88`）；ChatOpenAI 保持 `None`（交给服务端默认）。
  - **陷阱 1**：ChatAnthropic 家族默认 max_tokens（如 64000）+ 非流式 invoke + 未显式设 timeout → anthropic SDK 直接抛 `ValueError: Streaming is required for operations that may take longer than 10 minutes`（`anthropic/_base_client.py:775` 预估耗时 >10 分钟即拒绝）。**spec-04 的 LLMNode 必须显式传 max_tokens（或 timeout）**。
  - **陷阱 2**：ChatOpenAI 在 env 无 `OPENAI_API_KEY` 且未传 `api_key` 时**构造即抛** `openai.OpenAIError`（`validate_environment` 内建 SDK client）；ChatAnthropic 允许空 key 构造（`SecretStr('')`），失败推迟到调用期。
  - 证据：`tests/integration/workflow/test_exploration_llm.py::test_l1_*`（3 例，离线全绿）。
- **结论**：【吻合】（可按 `LLMConfig` 字段直接构造，统一 alias 面成立；max_tokens 差异与两条陷阱已记录，spec-04 需显式归一化 max_tokens/api_key）

### EXP-L2 invoke 返回 AIMessage 形态

- **API 点**：`.invoke(messages)` 返回 `AIMessage`；`.content` 形态（str vs list blocks）；token usage 元数据字段名（`usage_metadata`?）。
- **规划文档假设**：成功输出取 `<AIMessage>.content` 写入 `{"response": content, "model": model_name}`（Phase 4 契约）。
- **验证方法**：SRC + MOCK（以假 transport/假 client 驱动一次 invoke，记录返回结构）。
- **实测结果**（MOCK：`httpx.MockTransport` 驱动，零真实网络。ChatOpenAI 经构造参数 `http_client=` 注入；ChatAnthropic 无该参数，经预填 `cached_property _client`（`chat_models.py:1617`）注入 mock `anthropic.Client`）：
  - 两 provider 的 `.invoke(messages)` 均返回 `langchain_core.messages.AIMessage`（`type(msg) is AIMessage`）。
  - `.content`：纯文本回复时**两家均为 `str`**（anthropic 的单 text block 被折叠为 str）；多 block（tool_use 等）时才是 list。跨 provider 统一读法：`msg.content_blocks`（标准化 list，如 `[{"type": "text", "text": ...}]`）或 `msg.text`。
  - token 用量字段名确认为 **`usage_metadata`**：两家均为 `{"input_tokens", "output_tokens", "total_tokens", ...details}` 标准化 dict（openai 由 `prompt/completion_tokens` 映射而来，`total_tokens` anthropic 侧为自动求和）。
  - `response_metadata`：两家均含 `model_name` 与 `model_provider`（`"openai"`/`"anthropic"`）；provider 特有键不同——openai 有 `finish_reason`/`token_usage`/`system_fingerprint`，anthropic 有 `stop_reason`/`usage`（原始形态）。**取模型名统一用 `response_metadata["model_name"]`**（anthropic 侧 `llm_output` 已做 `model`→`model_name` 补齐，`chat_models.py:1832-1833`）。
  - Phase 4 契约 `{"response": <AIMessage>.content, "model": model_name}` 可行。
  - 证据：`test_exploration_llm.py::test_l2_openai_invoke_returns_aimessage_shape`、`::test_l2_anthropic_invoke_returns_aimessage_shape`。
- **结论**：【吻合】（成功输出取 `.content` 成立；备忘：`.content` 仅纯文本时是 str，稳妥读法是 `msg.text`/`content_blocks`；模型名从 `response_metadata["model_name"]` 取）

### EXP-L3 限流/5xx 异常类型层级

- **API 点**：429 / 5xx 时 langchain 抛出的异常类型（`openai.RateLimitError` / `anthropic.RateLimitError` 是否原样透出）、异常消息文本是否含 "429"/"rate" 字样、状态码属性名。
- **规划文档假设**：tenacity retry 谓词可依据"异常消息命中 429/rate（不区分大小写）"判定（等价原手写循环口径，AD-03）。
- **验证方法**：SRC（两包异常处理路径）+ MOCK（构造 429 响应经 mock transport 触发，记录异常类型与 str(exc)）。
- **实测结果**（MOCK 驱动 429/500/503/529 + SRC 异常树，SDK `max_retries=0` 关闭内建重试后观测）：
  - **SDK 异常原样透出**，langchain 不包装：429 → `openai.RateLimitError` / `anthropic.RateLimitError`；500/503 → 两家 `InternalServerError`（openai 把**所有 ≥500** 归入 `InternalServerError`；anthropic 另有专属 529 `OverloadedError`、503 `ServiceUnavailableError` 等细分子类）。层级：`RateLimitError → APIStatusError → APIError → OpenAIError/AnthropicError → Exception`。
  - 属性与消息：`APIStatusError` 两家均带 **`status_code: int`**；`str(exc)` 形如 `"Error code: 429 - {...}"`——**429 消息必含 "429" 且含 "rate"**（错误体 type 为 rate_limit_error），假设的"消息命中 429/rate"谓词对 429 成立；但 **5xx 消息不含这两个词**，纯消息谓词会漏掉 5xx。
  - **tenacity 谓词建议写法**（推荐 status_code 口径，免 import 两家异常类且覆盖 5xx）：
    ```python
    def _is_retryable_llm_error(exc: BaseException) -> bool:
        status = getattr(exc, "status_code", None)
        return isinstance(status, int) and (status == 429 or status >= 500)

    retry=retry_if_exception(_is_retryable_llm_error)
    ```
    实测该谓词对两家 429/500/529 全判真、400 `BadRequestError` 判假，接入 `Retrying(stop=stop_after_attempt(2), reraise=True)` 重试计数与 reraise 类型均正确。
  - 备忘：SDK 自身有内建重试（openai 默认 2 次、anthropic 默认 2 次），spec-04 用 tenacity 统一管理时应构造 `max_retries=0` 避免双层重试叠加。
  - 证据：`test_exploration_llm.py::test_l3_openai_429_and_5xx_raise_sdk_errors_unwrapped`、`::test_l3_anthropic_429_and_5xx_raise_sdk_errors_unwrapped`、`::test_l3_tenacity_predicate_classifies_and_drives_retry`。
- **结论**：【吻合】（原假设的消息谓词对 429 成立；定稿采用更稳的 `status_code == 429 or >= 500` 谓词，等价覆盖原手写循环口径且补齐 5xx，AD-03 满足）

### EXP-L4 api_key 的 SecretStr 脱敏行为（H6 依赖）

- **API 点**：构造时传入 `api_key` 后，实例 `repr()`/日志序列化是否脱敏（pydantic `SecretStr`）。
- **规划文档假设**：密钥不落日志（H6 验证依赖实例不泄露密钥值）。
- **验证方法**：REPL（哑密钥实例化 → `repr(instance)` / `str(instance)` 断言不含密钥值）。
- **实测结果**（REPL+TEST，哑密钥 `dummy-exploration-key-123`）：
  - 两类的 api_key 字段均为 pydantic `SecretStr`（`ChatOpenAI.openai_api_key` / `ChatAnthropic.anthropic_api_key`）。`repr(instance)`、`str(instance)`、`repr(secret)`（=`SecretStr('**********')`）、`str(secret)`、f-string、`model_dump()`、`model_dump_json()` **全部不泄露**密钥明文；SDK 侧经 `get_secret_value()` 取真值（如 `chat_models.py:1604`）。
  - 两类均声明 `lc_secrets`（openai：`{"openai_api_key": "OPENAI_API_KEY"}`；anthropic 含 `anthropic_api_key`），langchain 序列化面同样脱敏。
  - 证据：`test_exploration_llm.py::test_l4_api_key_never_leaks_from_repr_str_or_dump`。
- **结论**：【吻合】（H6 依赖成立：实例 repr/str/dump 不泄露密钥；日志脱敏 processor 仍按 spec-08 计划补全，作为纵深防御）

### EXP-L5 langchain-anthropic 版本配套区间

- **API 点**：与 langchain-core 1.0.4 / langchain 1.0.5 配套的 `langchain-anthropic` 主版本区间（写入 pyproject 的约束写法，AD-05）。
- **规划文档假设**：存在与 langchain 1.x 同代际的 langchain-anthropic 1.x。
- **验证方法**：SRC/REPL（`uv add` 后查 `uv.lock` 解析结果与 `langchain_anthropic.__version__`；确认 import 链无冲突）。
- **实测结果**（dist-info METADATA + importlib.metadata + TEST；注：包未导出 `__version__` 属性，版本以 `importlib.metadata.version` 为准）：
  - TC2 约束 `">=1.0,<1.1"` 解析装入 **langchain-anthropic 1.0.4**。其 dist-info 依赖声明：`langchain-core<2.0.0,>=1.0.4`（冻结的 langchain-core 1.0.4 恰好满足下界）、`anthropic<1.0.0,>=0.69.0`（实装 0.120.2）、`pydantic<3.0.0,>=2.7.4`（实装 2.11.x）。与 langchain 1.0.5 / langchain-openai 1.0.2 同装无解析冲突，import 链无冲突（EXP-X1 已验证 clean-room 导入）。
  - 假设"存在与 langchain 1.x 同代际的 langchain-anthropic 1.x"成立。上界 `<1.1` 的保守性论证：langchain-anthropic 1.0.x 内的后续 patch 若抬高 langchain-core 下界超过 1.0.4，uv 解析会因本项目 `langchain-core` 被 uv.lock 冻结在 1.0.4 而拒绝升级（fail-fast 而非静默漂移）；放开到 `<2.0` 则允许 minor 升级引入行为变化，与"探索结论按 1.0.4 实测冻结"的口径不符。
  - **最终 pyproject 约束文本（定稿）**：`"langchain-anthropic>=1.0,<1.1"`——**维持 TC2 现状，pyproject.toml/uv.lock 无需改动**。
  - 证据：`test_exploration_llm.py::test_l5_langchain_anthropic_pairs_with_frozen_langchain_core`（元数据配套关系已固化为回归测试）。
- **结论**：【吻合】（AD-05 定稿：`langchain-anthropic>=1.0,<1.1`，解析 1.0.4，与 langchain-core 1.0.4 配套；文件零改动）

---

## EXP-X 1.0 迁移影响 — 门禁 spec-00 / spec-01

### EXP-X1 最小依赖集

- **API 点**：`app/workflow/` 直接 import 的包面（`langgraph`、`langchain_core`、`langchain_openai`、`langchain_anthropic`）；顶层 `langchain` 包（1.0.5）是否仍被需要。
- **规划文档假设**：引擎只依赖 `langgraph` + `langchain-core` + 两个 provider 包；顶层 `langchain` 可不被引擎直接 import（现有 app 代码另有用途，不动）。
- **验证方法**：SRC（规划 import 清单逐一核对 `uv pip show`）+ 结论写入 spec-00。
- **实测结果**（REPL+SRC+TEST，`.venv` 实测 langchain-core 1.0.4 / langgraph 1.0.2 / langchain-openai 1.0.2 / langchain-anthropic 1.0.4）：
  - 引擎规划 import 面全部可导入：`langgraph.graph`（`StateGraph`/`START`/`END`）、`langgraph.graph.state.CompiledStateGraph`、`langchain_core.runnables`（`RunnableLambda`/`RunnableConfig`）、`langchain_openai.ChatOpenAI`、`langchain_anthropic.ChatAnthropic`、`pydantic`（`create_model`/`BaseModel`）。
  - `importlib.metadata.requires` 核查：`langchain-openai`、`langchain-anthropic`、`langgraph`、`langchain-core` 四包均**不**声明对顶层 `langchain` 包的运行时依赖。
  - 干净子解释器只 import 上述引擎面后，`sys.modules` 中**无**顶层 `langchain`（`langchain_core` 在，`langchain_classic` 不在）。证据：`test_exploration_runnable.py::test_x1_engine_imports_do_not_require_top_level_langchain`（clean-room 子进程断言）。
- **结论**：**吻合**。引擎仅依赖 `langgraph` + `langchain-core` + `langchain-openai` + `langchain-anthropic`；顶层 `langchain`（1.0.5，仍随现有 app 代码安装）不被引擎直接 import，也不被上述四包运行时强依赖。（`app/workflow/` 尚未落编码，本项为规划 import 面核查；spec-01+ 实际落码时任一模块若出现 `import langchain` 需回到本项复核。）

### EXP-X2 0.x 假设 vs 1.x 实测对照总表

- **API 点**：规划文档（00-03）中全部基于 langgraph 0.2-0.7 / langchain 0.x 的 API 假设点的汇总对照。
- **填写方式**：EXP-G/C/L 各项闭环后，把结论浓缩进下表，作为 CONTRACT 附录长期留存。

| 假设点 | 来源 | 0.x 假设 | 1.x 实测 | 结论 |
| --- | --- | --- | --- | --- |
| pydantic state schema | EXP-G1 | `create_model` 产物（`extra="allow"` 基类）可直传 `StateGraph`，按注解推 channel | 成立：`_add_schema → _get_channels` 不区分 pydantic/TypedDict，`get_type_hints(include_extras=True)` 推 channel，编译成功（`state.py:187-239,1306-1326`） | 吻合 |
| reducer channel 推断 | EXP-G2 | `Annotated[list, operator.add]` 识为聚合 channel，未标注字段 LastValue | 成立：`_is_field_binop` 识别二元 reducer → `BinaryOperatorAggregate`（签名须恰两位置参数），无标注 fallback `LastValue`（`state.py:1341-1399`） | 吻合 |
| 节点输入/返回合并 | EXP-G3 | func 收可转 dict 的对象；返回 dict 为部分更新 | 成立且更精确：func 实参是 **pydantic 模型实例**（需 `convert_state_to_dict`，不可直接下标）；返回 dict 按 channel 语义部分合并（`state.py:954-967`） | 吻合 |
| add_conditional_edges path_map | EXP-G4 | 三参形态；`path_map: dict[str,str]` 可映射 `"END"`→`END` | 成立：签名在 `state.py:613-658`（非 0.x 的 `graph/graph.py`），`path_map: dict[Hashable,str]|list[str]|None` | 吻合 |
| START/END | EXP-G5 | 常量可导入；`set_entry_point ≡ add_edge(START, name)` | 成立：`START=="__start__"`、`END=="__end__"`（`constants.py:28,30`）；字面量 `"END"` ≠ `END`，GraphBuilder 须显式映射 | 吻合 |
| compile/invoke 形态 | EXP-G6 | 返回 `CompiledStateGraph`；`invoke(dict)` 返回终态 dict；config 沿 Runnable 协议传播 | 基本成立；两条备忘：输出**仅含声明字段**（extra 归 G8）；输入 dict **不经 pydantic 校验**，入口校验需自行把关 | 吻合（附备忘） |
| 异常传播 | EXP-G7 | 节点异常原样向调用方传播（无 checkpointer） | 成立：节点 func 与 path_func 异常均**原类型原消息**透出，不被包装 | 吻合 |
| extra 键保留 | EXP-G8 | `extra="allow"` 下 extra 键可写入并在终态保留（K2） | **不成立**：channel 集合构建期冻结，未声明键被静默丢弃（`state.py:942-967,1306-1326`） | 偏差-已决策（方案 1：预声明 `{node_name}_result` 字段，其余 extra 键定为不支持） |
| RunnableLambda 签名 | EXP-C1 | 单参 `func(state)` 可用；声明第二参则注入 config | 成立且更精确：注入判定是**参数名恰为 `config`**（非位置/注解，`utils.py:92 accepts_config`），注入物为普通 dict | 吻合 |
| tags 透传 | EXP-C2 | `with_config(tags=[...])` 合并进运行时 config | 成立；多来源 tags 按**排序去重并集**合并（`config.py:352-355`），不可假设顺序 | 吻合 |
| RunnableConfig 结构 | EXP-C3 | TypedDict/dict 形态，含 `tags` 与 `callbacks` | 成立：`total=False` TypedDict 共 8 字段；`ensure_config` 默认只填 5 键，未设键需 `config.get(k)` | 吻合 |
| Chat 构造参数 | EXP-L1 | 可按 `LLMConfig` 字段直接构造；anthropic max_tokens 有差异 | 成立：统一 alias 面 `model/api_key/base_url/temperature/max_tokens/timeout` 两家全落位；ChatAnthropic 按模型家族自动填 max_tokens（64000/4096），大 max_tokens 非流式会触发 SDK "Streaming is required" ValueError，spec-04 须显式传 max_tokens | 吻合（附陷阱备忘） |
| AIMessage 形态 | EXP-L2 | 成功输出取 `.content` 写 `{"response", "model"}` | 成立：两家均返 `AIMessage`，纯文本 `.content` 为 str；`usage_metadata` 标准化 `{input/output/total_tokens}`；模型名取 `response_metadata["model_name"]` | 吻合 |
| 限流异常层级 | EXP-L3 | 消息命中 429/rate 的谓词可判定（AD-03） | SDK 异常原样透出（`RateLimitError → APIStatusError`，带 `status_code`）；429 消息含 "429"/"rate"，5xx 不含；定稿谓词 `status_code == 429 or >= 500` | 吻合（谓词升级为 status_code 口径） |
| SecretStr 脱敏 | EXP-L4 | 密钥不落日志（H6） | 成立：两家 api_key 均 `SecretStr`，repr/str/model_dump/model_dump_json 全部脱敏，`lc_secrets` 已声明 | 吻合 |
| anthropic 版本区间 | EXP-L5 | 存在与 langchain 1.x 同代际的 1.x | 成立：`>=1.0,<1.1` 解析 1.0.4，METADATA 声明 `langchain-core<2.0.0,>=1.0.4` 与冻结的 1.0.4 配套；约束定稿维持不变 | 吻合 |
| 最小依赖集 | EXP-X1 | 引擎只依赖 langgraph + langchain-core + 两 provider 包 | 成立：四包均不运行时依赖顶层 `langchain`；clean-room 导入后 `sys.modules` 无顶层 `langchain` | 吻合 |

---

## EXP-VARCHAN 通道写路径复核（langgraph 1.2.11 / pydantic 2.11.1 / langchain-core 1.5.4）— 门禁 spec-p2 TC-P2-03

> P2 阶段新增（2026-09-22）。实测基准为当前 `.venv`（langgraph 1.2.11），与文件头部 1.0.2 基准不同代；EXP-G/C/L 结论不因此失效，本节只覆盖 spec-p2 所需的通道写路径面。

### EXP-VARCHAN pydantic 动态 state 的 channel 写路径（私有 `nodes__*` / add-reducer / `state__*` / `extra="forbid"`）

- **API 点**：同 superstep 并发写 LastValue / add-reducer / 私有 `nodes__{key}__outputs` channel 的冲突语义；`extra="forbid"` 对 channel 写入面的约束力；节点实参与 `invoke()` 返回形态（§4.7 build_runnable 模板 drain 依赖）。
- **规划文档假设**（spec-p2 + CONTRACT §4.10/§4.7）：① 每节点 outputs 私有 channel + `state__*` add-reducer 使 fan-out 并行分支无写冲突（V-19"仅 add 可并行写"的前提）；② `create_state` 的 `ConfigDict(extra="forbid")` 约束 state 形态；③ 冻结模板 `def _fn(state: dict) -> dict: pool = VarPool(state, writer_key=self.key)` 可直接落地，`pool.drain()` 交出 channel 更新。
- **验证方法**：SRC + REPL + TEST（`tests/integration/workflow/test_exploration_varchan.py` 5 例，全离线）。
- **实测结果**（TEST 全绿）：
  1. **同 LastValue channel 并发写冲突**：两节点同 superstep 各写 `state__latest` → `langgraph.errors.InvalidUpdateError: At key 'state__latest': Can receive only one value per step. Use an Annotated key to handle multiple values.`（SRC `langgraph/pregel/_algo.py:319` `apply_writes` → `langgraph/channels/last_value.py:64` `update`）。支撑 V-19 `STATE_PARALLEL_LAST` 保存期规则。TEST `test_varchan_last_value_same_channel_parallel_write_conflicts`。
  2. **异 channel 并发写安全**：add-reducer `state__evidence` 双写累加 `['seed','a','b']`（追加顺序=任务序，5/5 重放稳定但 API 无顺序保证 → 语义按多重集对待；V-11 collected 由 finalize 按 index 排序，不受影响）；`nodes__a__outputs` / `nodes__b__outputs` 各自存活互不覆盖；单写者 LastValue 正常。TEST `test_varchan_add_reducer_and_private_node_channels_parallel_safe`。
  3. **私有 `nodes__*` channel 双写同样冲突**：两节点同写 `nodes__a__outputs` → 同款 `InvalidUpdateError`（正常编译下每节点只写自己的 channel，冲突面仅"同一节点被并行调度两次"，编译约定 + V-15 覆盖）。TEST `test_varchan_private_node_channel_parallel_write_conflicts`。
  4. **`extra="forbid"` 不监管 channel 写入面**（偏差备忘，与 EXP-G8 同根因）：节点返回的未声明键、invoke 输入的多余键均**静默丢弃**（无异常、无告警）——channel 集合在构建期由类型注解冻结，运行期 `_get_updates` 按声明键过滤，pydantic `extra=` 只影响模型自身校验。与 EXP-G8 2026-07-30 决策一致（extra 键不支持，构建期预声明）；v2 把关位置 = 保存期 `check_contracts`/`check_refs` + 运行期 `_validate_outputs_contract`。TEST `test_varchan_extra_forbid_silently_drops_undeclared_keys`。
  5. **节点实参是 state 模型实例，非 Mapping**：普通函数与 `RunnableLambda` 均收模型实例（无 `.get`/`keys`/下标）；`dict(state)` 产出 channel 映射（`BaseModel.__iter__` 成对，模型默认值补全全部字段）；`invoke()` 返回普通 dict，且**从未收到写入的 channel 不出现在输出**（即使模型声明了默认值）——读终态（outputs 投影/审计）须按缺席容忍，或由 `build_initial_state` 铺满全 channel。TEST `test_varchan_node_input_is_model_instance_but_dict_coercible`。
- **结论**：【吻合】（V-19 并发前提、add-reducer 累加、私有 channel 隔离全部成立；冻结模板可直接落地）+ 2 条实现备忘：
  - **备忘 1（实参形态处置，零契约改动）**：§4.7 模板文本与 §4.2 签名**原样保留**；`_fn(state: dict)` 注解照抄；`VarPool.__init__` 入口对非 `Mapping` 入参做 `dict(state)` 规范化（EXP-G3"节点入口需转换"备忘的 v2 对应物，`convert_state_to_dict` 已退役）。若改为放宽 §4.2 注解为 `Mapping | BaseModel` 属 §11 变更——不采用。
  - **备忘 2（缺省 channel）**：`invoke()` 输出缺未写 channel，注册表取 outputs 契约值时按"缺席 = 默认/None"容忍，或由 `build_initial_state` 铺满全 channel 后再读。

---

### EXP-VARCHAN · Fix-01（2026-09-24，原生门控 CLOSED）

共同复现命令：`UV_CACHE_DIR=/private/tmp/codex-uv-review-cache uv run --no-sync pytest -m unit tests/unit/workflow/test_fix01_experiments.py -v`。
版本为本机安装实测：Python 3.13.11、langgraph 1.2.11、langgraph-checkpoint 4.2.0、
langchain-core 1.5.4、pydantic 2.11.1（测试 record_property 同步记入 JUnit）。
原生 StateGraph + TypedDict / 动态 `create_model(extra="forbid")`，无项目 GraphBuilder，
无真实 HTTP/LLM/数据库；上述命令全文件 **39 passed**。

- RED：两个 cursor 在相同步写 `sys`，直接得到 `InvalidUpdateError: At key 'sys'`；
  `test_shared_sys_counterexample` 保留负对照。不是给全局 sys 加 reducer，而是每 loop
  私有 context/body/collected channel，body 只通过所属 scope 构造字典视图。
- GREEN：`test_two_independent_loops_budget` / `test_two_loop_branches_overlap`，a 两轮、
  b 三轮并发且首轮 choose 用 Barrier(2) 证明重叠。每项游标/值仅含 a-i 或 b-i，bootstrap
  sys 不变；两 loop 顺序运行同样成立。串行每次 cursor 深拷贝收集上一轮，清空当前轮
  body，末轮输出仅留在 collected；不存在上一轮互斥分支残值。
- `test_complete_dictionary_overwrite_and_distinct_terminal_merge`：普通 LastValue
  `{optional:[1]}→{}` 完整覆盖、meta `{old:true}→{fresh:true}`；并行终端字段 a/b
  用拷贝后按字段合并得到两个字段，没有 LastValue 冲突。相同字段提供者仍须保存期拒绝。
- `test_detached_channel_updates_survive_later_local_mutation`：native adapter 在读视图、
  overlay、pending→交付等边界显式 deepcopy 后，源/本地嵌套 list 改动不污染 channel。
  Send 同时测试实例嵌套对象修改不污染父 inputs/其它实例。此为**原生适配可行性**；
  本实验不调用项目 VarPool，不宣称 get/set/drain/scoped 的生产实现已修复，Task 6 必须
  在真实公开 API 上重复边界断言。
- `test_send_list_reader_counterexample`：共享 add-list outputs 后，下游按 dict 读 value
  抛 `TypeError: list indices must be integers or slices`。固定配方把实例子图内 outputs
  保留 dict，只把完成项交给父聚合通道；EXP-SEND Fix-01 锁住条件、输出闸门和恢复行为。

## EXP-LOOPCYCLE 图环 / 游标节点 / recursion_limit / 断点恢复（langgraph 1.2.11）— 门禁 spec-p2 TC-P2-09

> P2 阶段新增（2026-09-23）。实测基准为当前 `.venv`（langgraph 1.2.11），与文件头部 1.0.2 基准不同代；
> 本节只覆盖 AD-V2-15「loop = 父图环 + 游标节点」编译方案所需的环语义面。
> 长期回归载体 = `tests/unit/workflow/test_loop_node.py`（TC-P2-09，经本项目编译器断言），本节不另建 characterization test。

### EXP-LOOPCYCLE-1 父图环的迭代语义与 `recursion_limit` 计量（§4.9 公式验证）

- **API 点**：`add_node(cursor) → add_conditional_edges(cursor, router, {"continue": body[0], "exit": downstream}) → add_edge(body_last, cursor)` 构成的图环；`config={"recursion_limit": N}` 的计量单位与超限行为。
- **规划文档假设**（CONTRACT §4.9 / spec-p2 §5.2）：① 图环即迭代，router 每轮判 `continue`/`exit`；② `recursion_limit` 需求 = `25 + Σ loops(max_iterations × (len(body)+1))`；③ 超限抛 `GraphRecursionError`。
- **验证方法**：REPL（离线脚本，body 节点为纯计数函数，零网络零 LLM）。
- **实测结果**：
  1. **环迭代次数正确**：`(body_len=1, max_it=3) → 3 轮`、`(2,3) → 3`、`(3,5) → 5`；每轮 body 各节点各执行一次，执行序 = 声明序。
  2. **公式项即 super-step 数**：每轮消耗 `len(body)+1` 个 super-step（cursor 1 + body N），与 §4.9 一致。
  3. **常数开销 +2**（实现备忘）：实测最小可用 `recursion_limit` = 公式项 **+ 2**（body1/max3 → 8，公式项 6；body2/max3 → 11，项 9；body3/max5 → 22，项 20）。多出的 2 步 = `START` 入口步 + 最后一轮 `exit` 路由步。§4.9 的基础 25 已含充裕边际（单层 loop 场景），**无需调整公式**。
  4. **超限异常**：`langgraph.errors.GraphRecursionError: Recursion limit of 5 reached without hitting a stop condition. You can increase the limit by setting the \`recursion_limit\` config key.`（原类型原消息透出，不被包装，与 EXP-G7 一致）。
- **结论**：【吻合】（§4.9 公式成立；备忘：计量含 +2 常数开销，基础 25 覆盖）

### EXP-LOOPCYCLE-2 环内 channel 语义（`collected` add-reducer / body outputs LastValue / 同轮可见性）

- **API 点**：环内节点写 `Annotated[list, operator.add]` 与 LastValue channel 的跨轮语义；同一轮内 cursor 与 body 的相互可见性（V-09 do-while、V-21 环内覆盖的前提）。
- **规划文档假设**（CONTRACT §4.10 / V-11 / V-21 / V-09）：① `collected` 用 add-reducer 逐轮追加；② body 节点 outputs 为 LastValue，每轮重跑覆盖；③ cursor 写 `sys.iteration_*` 后同轮 body 可读；④ router 读上一轮 body outputs（首轮读不到 → `check_before_first` 须限制引用面）。
- **验证方法**：REPL（`sys` / `nodes__body__outputs` LastValue channel + `collected` add-reducer + `log` add-reducer 记录调用序）。
- **实测结果**：
  1. **add-reducer 逐轮累积**：3 轮 × 2 body 节点 → `collected` 6 条，顺序 = 执行序（V-11 的 `iteration_index` 排序由 finalize 侧保证，与 EXP-VARCHAN 第 2 条同口径）。
  2. **LastValue 逐轮覆盖**：`last_body == "b1@2"`（末轮末节点），前两轮值不可见 → V-21「环内节点每轮重跑、outputs 覆盖」成立。
  3. **同轮 cursor → body 可见**：cursor 写 `sys={iteration_index: 0, iteration_item: "it0"}` 后，同轮 body 读到该值（cursor 与 body 属不同 super-step，写入已提交）。
  4. **router 读上一轮 body outputs**：`('cursor', 1, {'remaining': 5})` —— 第 2 次 cursor 调用读到第 1 轮 body 的 outputs，正是 `exit_when`/`while` 引用 body outputs 所需的 do-while 时序；**首轮 cursor 读到 `None`** → V-09 `CHECK_BEFORE_FIRST_SCOPE`（`check_before_first: true` 时只允许引用 body 外变量）为必需约束，非可选优化。
  5. **一个节点可同时返回 state 更新并持有条件出边**（游标节点形态）：确认成立。
- **结论**：【吻合】

### EXP-LOOPCYCLE-3 checkpointer 断点恢复与嵌套环

- **API 点**：`compile(checkpointer=MemorySaver())` 下环内 `interrupt()` / `Command(resume=...)` 的行为；一个父图内多个环（嵌套 loop）的可编译性与可运行性。
- **规划文档假设**（CONTRACT §4.9 / spec-p2 §5.4 嵌套 loop）：① 环内可断点恢复，恢复后继续迭代至完成；② 嵌套 loop（body 成员为 loop 节点）编译为嵌套环，正常运行。
- **验证方法**：REPL（`MemorySaver` + `thread_id` config；内外两层环各带 cursor）。
- **实测结果**：
  1. **环内断点可恢复**：body 第 2 轮 `interrupt({"round": 1})` → `invoke` 返回含 `__interrupt__: [Interrupt(value={'round': 1}, id=...)]`；`graph.get_state(cfg).tasks → ['body']`（挂起节点定位正确）；`invoke(Command(resume="RESUMED"), cfg)` 续跑至完成，`collected == [{'iteration_index': 0}, {'iteration_index': 1, 'resumed_with': 'RESUMED'}, {'iteration_index': 2}]`、`cursor == {'index': 3}`（游标状态随 checkpoint 持久化）。
  2. **恢复重跑整个节点**（实现备忘）：观测到 body 调用序 `['body@0', 'body@1', 'body@1', 'body@2']` —— resume 从被中断节点**起点**重新执行，`interrupt()` 之前的副作用会重复。recorder（P3）与任何有外部副作用的 body 节点须按「至少一次」语义设计，不得假设恰好一次。
  3. **嵌套环可编译可运行**：外层 body 含内层 loop 节点 → 编译成功，运行产出 `nested OK: ['inner','inner'] {'index': 2}`（内层完整迭代后外层继续）。
- **结论**：【吻合】+ 1 条实现备忘（resume 重跑节点 → 副作用至少一次）

### EXP-LOOPCYCLE-4 游标节点的条件路由可见性（V-16 编译配方的载荷事实）

- **API 点**：`add_conditional_edges(cursor, router, path_map)` 中 `router` 收到的 state 是否包含 **cursor 节点自身在同一 super-step 的写入**。
- **规划文档假设**（spec-p2 §5.2 伪代码）：伪代码把游标推进写在 `cursor_fn`、退出判定写在 `router_fn`，隐含两者对「第几轮」的判断必须一致；若 router 看不到 cursor 的本轮写入，则判定逻辑须在两处重复求值（易漂移）。
- **验证方法**：REPL（cursor 写 `{index: i+1, log: [...]}`，router 打印所见 `index`/`log`；`(body=1, exit at index>=3)`）。
- **实测结果**：**router 看得到 cursor 本轮的写入**。观测序列 `('cursor_in', 0) → ('router_in', 1, ['cursor@0']) → body → ('cursor_in', 1) → ('router_in', 2, ['cursor@0','body','cursor@1']) → …`，终态 `index=3`、3 轮 body。即 router 的入参 = 本 super-step 提交后的 channel 快照（含 source 节点自身写入，不含尚未执行的其他节点写入）。
- **结论**：【吻合】（编译配方可用）+ 1 条实现约定：**游标把本轮路由决定写进自己的私有 channel（`route`），router 只读该字段**——判定单点、零重复求值、零漂移；无需 `Command(goto=...)`，V-16 的 `path_map={"continue","exit"}` 形态原样保留。

### EXP-LOOPCYCLE 闭环小结

- §4.9 `recursion_limit` 公式经实测成立，**CONTRACT §12 第 5 项门控遗留关闭**；
- AD-V2-15「父图环 + 游标节点」编译方案在 langgraph 1.2.11 上全链路可行（迭代 / 退出路由 / collected 聚合 / 断点恢复 / 嵌套环）；
- 无契约偏差；2 条实现备忘（+2 常数开销、resume 重跑副作用）落在实现侧，不改冻结签名。

---

### EXP-LOOPCYCLE · Fix-01（2026-09-24，原生门控 CLOSED）

版本/命令同上 EXP-VARCHAN Fix-01；长期证据 `test_fix01_experiments.py`，**39 passed**。
RED 的 direct edges `short→join` / `long_a→long_b→join` 得到
`[long_a, short, join, long_b, join]`，所需 `count(join)==1` 实际为 2。
负对照保留为 `test_direct_join_counterexample`。固定配方每个分支末尾发稳定 completion，
`add_edge([short_done,long_done],join)`；条件分支只在共同末节点发一个 token。

GREEN：不等长、内部条件短/长路径、两层结构化 fan-out、普通 dispatch 回边 3 次激活；
`test_structured_fanout_really_overlaps` 首分支 Barrier(2) 证明并发。改变每次激活的
条件长度时，外 join 步数恰为 `[9,19,28]`，内 join `[7,17,26]`：上次短路径 token
不能提前释放下次长路径。独立 loop 分支 cursor 退出后才发 completion，不等待未选择
条件节点。串行 body 声明故意为 `[finish,right,choose,left]`，显式边始终执行
`choose→left/right→finish`；轮数 0/1/2/5，交替分支每轮只收集实际执行的三个节点。

**实测预算表**（S 为 `metadata['langgraph_step']` 最大值，步号从 1 开始；每行均先
用 10000 仅观察，再用有限 L 重跑；limit=S 均抛 GraphRecursionError）：

| 原生拓扑/参数 | S | 账本上界 W | 安全 limit L=W+1 |
| --- | --- | --- | --- |
| 普通链 1 / 25 / 26 / 100 | 1 / 25 / 26 / 100 | 同 S | 2 / 26 / 27 / 101 |
| 不等长两分支 + 各 completion + join | 4 | 6 | 7 |
| 两层 fan-out，内部条件短 / 长，1 次激活 | 9 / 10 | 15 | 16 |
| 同结构短 / 长，3 次激活（普通环） | 27 / 30 | 45 | 46 |
| 同结构交替短/长/短，3 次激活 | 28 | 45 | 46 |
| 串行条件 body B=3，N=0 / 1 / 2 / 5，加 done+successor | 3 / 7 / 11 / 23 | 同 S | 4 / 8 / 12 / 24 |
| 独立 serial a=2、b=3，并发 / 顺序，加各 done+共用 successor | 15 / 25 | 25 | 26 |
| 普通单入口环（size,max_cycles）=(1,1)/(2,3)/(3,25)，加 successor | 2 / 7 / 76 | 同 S | 3 / 8 / 77 |
| Send N=0 / 1 / 3，加 successor（子图另计） | 3 / 4 / 4 | 4 | 5 |
| 每个 Send 条件子图 choose→selected→finish | 3 | 3 | 4 |

表中串行 N=0 是提前零轮观测，DSL max_iterations 仍 ≥1，静态预算用配置上限而非运行
预知轮数；故真实生产零轮预算更保守。独立 loop 顺序路径/长普通链/单入口链环达到 W，
减掉 fencepost 在这些边界必失败；子图 limit=3 时，即便父 limit=10000 仍失败。

**冻结公式及前提**完整写入 CONTRACT §4.9：
`W = U + Σserial(1+N*(B+1)) + Σparallel(3) + Σcycles(max_cycles*C)`；
`recursion_limit=W+1`；`parallel body child_limit=B+1`，严格 `S<=W<L`。
B 为 body 最长执行路径；U 含区域外所有普通/合成节点；C 含普通环单轮所有生成节点，
先计入 fan-out/completion/join 成本再整体乘轮数。START/END 不额外计执行节点。
父 parallel 三步来自 dispatch、instance wrapper、finalize，非拟合常数；子图独立。

编译器私有账本必须记录 region/cost、B/N、child_limit、C/max_cycles、completion 集合。
区域互斥、普通环唯一入口且单轮节点最多一次；任何直接同图 loop 嵌套、body fan-out、
body 回边、外部环重新进入已完成 loop 一律按批准规则拒绝（最后一类
LOOP_EDGE_BACK_TO_LOOP）。普通环内嵌 loop 不在公式支持域。不能用该前提额外拒绝
已承诺的不等长/条件/独立 loop 分支；不能串行化分支；max_cycles 精确业务控制仍由 P8
交付，此实验没有声称 production validator 或 P8 已实现。

Task 7–9 必须把以上拓扑/非法结构、每次 join 一次、首分支重叠、循环每轮实际执行集、
预算边界矩阵移到**真实项目编译器**测试，保证新增合成节点都计入成本。旧基础25及同图
嵌套安全推论无效。改变 native recipe 或依赖版本后须重新验证预算，不用大常数兜底。

## EXP-SEND `Send` map-reduce 并行 for-each（langgraph 1.2.11 / pydantic 2.11.1）— 门禁 spec-p2 TC-P2-12

> P2 阶段新增（2026-09-23）。离线 REPL 实测，零网络零 LLM；长期回归载体 = `tests/unit/workflow/test_loop_parallel.py`
> （TC-P2-12，经本项目编译器断言），本节不另建 characterization test。
> 本节决定 AD-V2-15 的降级预案（「EXP-SEND 不通过 → for-each 并行编译为串行 map」）是否触发。

### EXP-SEND-1 分发形态：实例数 / 真并发 / payload 即节点入参

- **API 点**：`add_conditional_edges(dispatch, router, [body])`，router 返回 `[Send(body, payload), ...]`；同一 super-step 内的实例数与并发性。
- **规划文档假设**（CONTRACT §4.10 / V-16、spec-p2 §6.2）：① 每 item 一个 Send 实例，LangGraph 并发调度；② body 实例入参 = `{"__iteration__": {index, item}}`；③ body 仍能读到图 state（V-08 body 作用域要求可读 `nodes.*` / `sys` / `input`）。
- **验证方法**：REPL（3 items，`threading.Barrier(3)` 并发探针 + 逐实例打印 payload）。
- **实测结果**：
  1. **实例数 = items 数**：3 items → body 被调用 3 次，payload 逐实例独立（`index` 0/1/2、`item` 10/20/30）。
  2. **真并发**：`Barrier(3)` 立即通过（三实例同时位于 `execute` 内）；若串行调度则必然超时破裂。
  3. **payload 完全替换节点入参**：body 只见 `['__iteration__']`，`items` 等 channel **不在其视图内**（EXP-SEND-3 复核）。
- **结论**：【部分吻合】——假设 ①② 成立，假设 ③ **不成立**：body 要读图 state 必须由分发器主动打包（落地形态见 EXP-SEND-6）。

### EXP-SEND-2 并行实例写同一 LastValue channel → `InvalidUpdateError`

- **API 点**：N 个 Send 实例在同一 super-step 各写 `nodes__{bk}__outputs`（LastValue）的冲突语义。
- **规划文档假设**（CONTRACT §4.10 第 4 段）：并行 loop 的 body 节点 `nodes__{bk}__outputs` 必须覆盖为 `Annotated[list, operator.add]`。
- **验证方法**：REPL（2 items，body 写 LastValue `nodes__b__outputs`）。
- **实测结果**：`langgraph.errors.InvalidUpdateError: At key 'nodes__b__outputs': Can receive only one value per step. Use an Annotated key to handle multiple values.`——与 EXP-VARCHAN 第 1/3 条同源，但此处冲突面是**同一节点的多个 Send 实例**，编译约定无法回避（不像私有 channel 那样天然单写者）。
- **结论**：【吻合契约】——该异常正是 §4.10 覆盖为 add-reducer 的必要性证据。**1 条偏差备忘**：`nodes__{bk}__meta` 属同根因（并行实例同样各写一次 `finished_at`），契约文本只点名 `outputs`；实现侧一并覆盖为 add-reducer（不改任何冻结签名，口径同 EXP-G8）。

### EXP-SEND-3 payload 是只读入参，写路径仍走返回 dict

- **API 点**：Send payload 的键是否写回 channel；`extra="forbid"` 是否监管 payload。
- **验证方法**：REPL（payload 带未声明键 `__iteration__`；body 返回 add-reducer 写入；finalize 打印所见键）。
- **实测结果**：
  1. body 返回的键正常并入 channel（`collected` 累加 2 条）；
  2. payload 里的 `__iteration__` **不出现在终态**，也不被 state 模型拒绝（未声明键静默通过，EXP-VARCHAN 第 4 条同源）；
  3. finalize 只见 channel 键 `['collected', 'items']`，看不到任何实例的 payload。
- **结论**：【吻合】——payload = 逐实例只读入参；实例之间、实例与下游之间的唯一通信面是 channel。

### EXP-SEND-4 checkpointer 恢复：粒度 = Send 实例（只重跑被中断的那个）

- **API 点**：`compile(checkpointer=MemorySaver())` 下 Send 实例内 `interrupt()` / `Command(resume=...)` 的行为；`get_state().tasks` 的实例定位能力。
- **规划文档假设**（spec-p2 §6.2 前置 EXP 项：「`Send` 与 checkpointer 重放」）：并行 loop 可断点恢复，恢复后 collected 完整。
- **验证方法**：REPL（3 items，`index == 1` 的实例调 `interrupt({"round": 1})`；`thread_id` 固定）。
- **实测结果**：
  1. **首次 invoke 返回中断而非异常**：`{'items': [0,1,2], '__interrupt__': [Interrupt(value={'round': 1}, id='d41e…')]}`，且 `collected` 已含未中断实例的结果（index 0、2 —— 它们的写入在 super-step 提交时已落盘）。
  2. **任务定位**：`get_state(cfg).tasks → [('body5', id_a), ('body5', id_b), ('body5', id_c)]`——三个 Send 任务全部列为 pending，**节点名相同、task id 不同**；要定位到具体实例只能靠 id，不能靠 name（P3 recorder 的 `iteration_index` 注入须自带在 payload 里，不能反查 task name）。
  3. **`Command(resume=...)` 只重跑被中断实例**：调用序 `['body@1']`（index 0/2 **不重放**），终态 `collected` = index 0、1、2 齐全。与 EXP-LOOPCYCLE-3「resume 从被中断节点起点重跑整个节点」不同：Send 的重放粒度是**实例**。
  4. **`invoke(None, cfg)` 不可用作恢复入口**：同样只重跑 body@1，但返回视图里 index=1 的结果缺失（`collected` 仍为 0、2）。恢复一律走 `Command(resume=...)`。
- **结论**：【吻合】+ 1 条实现备忘：并行 loop 的副作用语义 = **未中断实例恰好一次、被中断实例至少一次**（recorder / 有外部副作用的 body 节点按此设计）。

### EXP-SEND-5 组合边界：混合返回 / `Send(END)` / 空 items

- **API 点**：router 返回混合 `["body", Send(...)]`；`Send(END, payload)`；router 返回 `[]`（items 为空）。
- **验证方法**：REPL（三种形态各一次 invoke）。
- **实测结果**：
  1. **混合返回合法**：`["body6", Send("body6", {...})]` → body6 执行两次（`log == ['body', 'body']`），字符串目标走普通入参、Send 走 payload。
  2. **`Send(END, {})` 被拒**：`InvalidUpdateError: Cannot send a packet to the END node`——分发器不得把 END 当 Send 目标（退出必须靠「不发送 + 边到 finalize/下游」）。
  3. **空 items（router 返回 `[]`）编译与运行都合法，但整条分支被跳过**：终态 `nodes__loop1__outputs` **缺席**（finalize 从未运行），`nodes__b__outputs` 为 `[]`（add-reducer 有默认值），图直接结束。
- **结论**：【吻合】+ 1 条实现约定：**空 items 时 `collected: []` 必须由 dispatch 节点自己写入**（或 `build_initial_state` 铺满全 channel，EXP-VARCHAN 备忘 2），否则 V-23 output 投影与 loop 唯一下游读到缺席 channel。

### EXP-SEND-6 overlay 打包形态：`{**dict(state), "__iteration__": {...}}`

- **API 点**：把全量 state 快照 + 逐实例 overlay 一起塞进 Send payload 后，body 的读可见性与实例隔离；快照是否被误写回。
- **规划文档假设**（CONTRACT §4.10 / V-16、spec-p2 §6.2「VarPool 隔离：每个 Send 实例带独立 iteration overlay」）：逐实例 overlay 互不干扰，body 仍能读 body 作用域内的变量。
- **验证方法**：REPL（上游 `a` 写 `nodes__a__outputs` → dispatch 打包 `{**data, "__iteration__": {index, item, overlay: f"only-{i}"}}` → body 打印所见 → finalize）。
- **实测结果**：
  1. **图 state 可见**：body 读到 `sees_a = {'value': 'from_a'}`、`sees_items = [10, 20]`（EXP-SEND-1 第 3 条的缺口被补齐）；
  2. **实例隔离**：`overlay` 逐实例独立（`only-0` / `only-1`），互不覆盖；
  3. **快照不写回**：body 的返回仍只写 channel（`collected` 2 条），终态 channel 键为 `['collected', 'items', 'nodes__a__outputs']`，不含 `__iteration__` / `overlay`。
- **结论**：【吻合】——§4.2 已冻结的 `VarPool.iteration_overlay(index, item)` 可直接落地。实现约定：dispatcher 打包 state 快照，body 侧 `VarPool(payload, writer_key=bk).iteration_overlay(index, item)` 读、把 drain 出的 outputs dict 转成 `[{"iteration_index": i, "outputs": {...}}]` append 进 add-reducer channel，finalize 排序后写 `nodes__{loop}__outputs = {"collected": [...]}`。

### EXP-SEND-7 `max_concurrency` 上限：全图 config vs per-loop 信号量

- **API 点**：`config={"max_concurrency": N}` 是否被 Pregel 尊重、作用域为何；逐 loop 信号量能否作为替代实现。
- **规划文档假设**（spec-p2 §6.2）：`max_concurrency` 默认 5，作为 LLM 限流保护；TC-P2-12 要求「`max_concurrency` 信号量上限断言」。
- **验证方法**：REPL（`Barrier(3)` 探针：3 实例若真同时进入则通过，被压到 2 则超时破裂；另用 `threading.Semaphore(2)` + 峰值计数器实测 5 实例）。
- **实测结果**：
  1. **LangGraph 尊重 `max_concurrency`**：`cap=2` → 三实例全部报 `CAPPED`（Barrier 破裂，耗时 3.01s = 探针超时）；`cap=3` → 全部 `CONCURRENT`（0.00s）。
  2. **但该配置是全图级**：会同时压住无关的 fan-out 分支与其它 loop，不符合「逐 loop 限流」语义。
  3. **per-loop 信号量可用**：5 items / `Semaphore(2)` 包住 body 执行体 → 实测**峰值并发 = 2**，结果与顺序不受影响。
- **结论**：【吻合】+ 实现约定：`max_concurrency` 用**编译期注入的 per-loop 信号量**实现（不用全图 `max_concurrency`）；语义 = 同时执行的 body 实例数上限，不改变 collected 内容与顺序。

### EXP-SEND-8 `recursion_limit` 计量：并行 loop 的成本与 item 数无关

- **API 点**：`dispatch → body → finalize` 形态下最小可用 `recursion_limit`，及其随 N（items 数）与 body 链长的变化。
- **规划文档假设**（CONTRACT §4.9 冻结公式）：`25 + Σ loops(max_iterations × (len(body)+1)) + Σ dispatch_cycles(...)`。
- **验证方法**：REPL（N = 1 / 3 / 10，limit 从 1 递增扫到首个成功值；另测 body 链 2 节点）。
- **实测结果**：
  1. **最小 limit = 4，N=1/3/10 完全相同**（并行实例合占 1 个 super-step）；
  2. **body 链 2 节点 → 最小 limit = 5**；即 `min_limit = super-step 数 + 1 = len(body) + 3`（dispatch 1 + body 链 + finalize 1 + 常数 1）；
  3. 对比串行 loop（EXP-LOOPCYCLE-1）的 `max_iterations × (len(body)+1) + 2`：并行形态的 recursion 成本**与 item 数无关**。
- **结论**：【吻合】——**§4.9 冻结公式无需修改**：并行 loop 同样计入 `max_iterations × (len(body)+1)` 项，其值（如 `max_iterations=100, len(body)=1` → 200）远大于真实需求 `len(body)+3`（=4），过 provisioning 方向安全（limit 只是上限，不影响语义）。备忘：真实需求 = `len(body) + 3`，若将来要收紧公式再走 §11。

### EXP-SEND-9 add-reducer 追加顺序 = 任务序（非完成序）

- **API 点**：乱序完成时 add-reducer channel 内的追加顺序；finalize 排序的必要性。
- **规划文档假设**（V-11）：并行模式 `collected` 按 `iteration_index` 排序，与完成顺序无关。
- **验证方法**：REPL（5 实例，sleep 与 index 反相关 → index 4 最先完成；叠加 `Semaphore(2)` 打乱调度；打印 channel 原始追加序）。
- **实测结果**：channel 原始追加序为 `[0, 1, 2, 3, 4]`（= Send 声明序 / 任务序），**不是**完成序 `[4,3,2,1,0]`；finalize 按 `iteration_index` 排序后 collected 严格 index 序，`{"iteration_index", "outputs"}` 结构逐项完整。
- **结论**：【吻合】（与 EXP-VARCHAN 第 2 条同口径）——但 **API 不承诺该顺序**，V-11「按 index 排序」仍是必需约束而非可选优化；finalize 必须显式排序。

### EXP-SEND 闭环小结

- **`Send` map-reduce 方案在 langgraph 1.2.11 上全链路可行**（分发 / 真并发 / add-reducer 聚合 / overlay 隔离 / 限流 / 断点恢复 / 空 items 边界）→ **AD-V2-15 的降级预案不触发**：`parallel: true` 无需编译为串行 map，保存期无需 warning；
- **契约面**：§4.10「并行 body `nodes__{bk}__outputs` 覆盖为 add-reducer」经实测确认为必需（EXP-SEND-2 的 `InvalidUpdateError`）；`nodes__{bk}__meta` 同根因一并覆盖（契约文本遗漏，实现侧补齐，零冻结签名改动）；§4.9 公式无需修改（过 provisioning 方向安全）；
- **4 条实现约定**（全部落在 graph_builder / state 实现侧）：① dispatcher 打包 `{**state_snapshot, "__iteration__": {index, item}}`；② 空 items 时 dispatch 自己写 `collected: []`；③ `max_concurrency` 用 per-loop 信号量，不用全图 config；④ 断点恢复只走 `Command(resume=...)`，副作用按「未中断实例恰好一次、被中断实例至少一次」设计。

---

### EXP-SEND · Fix-01（2026-09-24，原生门控 CLOSED）

版本/命令同 EXP-VARCHAN Fix-01，`test_fix01_experiments.py` **39 passed**。
选用 `dispatch→Send(instance wrapper)→finalize→successor`；每个 wrapper 调用一个
独立 StateGraph 条件子图（声明顺序打乱，显式 choose→left/right→finish），dict outputs
只属于实例。子图在 wrapper 中只 invoke 一次，透传 config/checkpoint namespace 并把
recursion_limit 设为 B+1；父图不发布各 body 节点的聚合 list 供节点读。输出闸门在每个
业务调用后执行；返回 list 的假业务节点使执行失败，无伪造 collected。

- `test_send_conditional_instances_and_separate_budget`：N=0/1/3；非空父图 4 步、子图
  每实例 3 步，父 limit5、子 limit4 足够，子 limit3 必失败（父无限放大也不能补偿）。
  传给每个 Send 的 item/输出视图都 deep-copy；嵌套 list 仅出现自己 index，父 inputs 不变。
- `test_send_over_limit_raises_before_any_instance`：items4/max3/raise=true 在 dispatch
  抛测试用 ValueError，事件列表为空（生产需映射 LoopLimitExceededError）。
  `test_send_truncates_only_over_limit`：items5/max3/false 恰前三项，准确一次
  loop_max_iterations_hit；items3/max3 完整执行且无 warning。items 只在 dispatch 解析。
- 空 items 条件路由**直接到 finalize**，collected=[] 且 successor 恰一次；不能只发 `[]`
  而让整个分支静默结束。finalize 只对完成项按 index 排序。
- `test_send_inverse_completion_is_index_sorted`：Event 强制 finish 顺序 [2,1,0]，
  collected 仍 [0,1,2]；不依赖 sleep 或线程调度碰巧乱序。
- `test_send_cap_is_local_to_loop_and_covers_whole_instance`：per-loop Semaphore(2)
  包住完整子图 invoke；5 实例峰值恰2，活跃数结束归零。两个实例和一个无关分支使用
  Barrier(3) 同时进入，证明无全图 max_concurrency 限流。生产必须保留整个实例的限流
  生命周期，不能只给单个 body 节点加信号量。
- **checkpoint handoff**：`test_send_interrupt_resume_preserves_local_context_and_unique_collection`
  在父图 MemorySaver/thread_id 下，让 index1 的 right 节点 interrupt，随后
  `Command(resume="continue")`。三个 collected 项完整、每 index 恰一次、未选路径缺席、
  嵌套上下文隔离。实测 wrapper@1 与 right@1 在 interrupt 前的事件各两次，其它 wrapper
  /已完成 body 节点各一次，choose@1 不重跑。初次实验若只原地修改 item 而不返回 channel
  更新，恢复后值丢失；已改成 deepcopy+显式返回，说明恢复要求所有持久状态经返回值提交。
  此为该固定原生图的重放观测，**不承诺任意外部副作用恰好一次**；resume 入口/namespace
  不能被 adapter 丢弃，不新增生产 checkpoint wiring 或 P3 审计接线。

Task 8/9 必须对项目编译图重复上述零分发、条件隔离、字典输出闸门、空项后继、排序、
本地并发上限与 MemorySaver resume 断言；Task 6 深拷贝公开端口另测。并行不降级为串行，
不把本原生 CLOSED 写成完整 Fix-01/P3/P4 验收完成。独立 task 子流预算仍独立。

## 历史闭环签字（不含 Fix-01；新门控见各追加节）

- [x] EXP-G1..G8 全部闭环（执行人 / 日期：spec-00 TC4 执行工程师 / 2026-07-30）
- [x] EXP-C1..C3 全部闭环（执行人 / 日期：spec-00 TC5 执行工程师 / 2026-07-30）
- [x] EXP-L1..L5 全部闭环（执行人 / 日期：spec-00 TC6 执行工程师 / 2026-07-30）
- [x] EXP-X1..X2 全部闭环（执行人 / 日期：X1 由 TC5 执行工程师、X2 总表由 TC6 执行工程师 / 2026-07-30）
- [x] 偏差项已全部走 CONTRACT §11 变更流程并回写（无偏差写"无"）：仅 EXP-G8 一项偏差，2026-07-30 已决策采纳方案 1（构建期预声明 `{node_name}_result` 双写键）并回写 CONTRACT §4.3 与 spec-02；L 组无偏差（L3 谓词升级为 status_code 口径属实现建议优化，非契约偏差）
- [x] EXP-VARCHAN 闭环（执行人 / 日期：spec-p2 T4 执行工程师 / 2026-09-22）——门禁 spec-p2 TC-P2-03 解除；无新增契约偏差（2 条备忘属实现处置，§4.2/§4.7 冻结签名零改动）
- [x] EXP-LOOPCYCLE-1..3 闭环（执行人 / 日期：spec-p2 T6 执行工程师 / 2026-09-23）——门禁 spec-p2 TC-P2-09 解除；§4.9 `recursion_limit` 公式实测成立（CONTRACT §12 第 5 项门控遗留关闭）；无契约偏差（2 条备忘：+2 常数开销、resume 重跑副作用）
- [x] EXP-SEND-1..9 闭环（执行人 / 日期：spec-p2 T7 执行工程师 / 2026-09-23）——门禁 spec-p2 TC-P2-12 解除；**AD-V2-15 降级预案不触发**（`Send` 并行可行，`parallel: true` 不编译为串行 map）；零冻结签名改动（1 条偏差备忘：`nodes__{bk}__meta` 与 outputs 同根因一并覆盖为 add-reducer；4 条实现约定见 EXP-SEND 闭环小结）

> **门禁声明**：本文件全部 EXP 闭环前，spec-01..07 中任何涉及 langgraph/langchain 1.x API 行为的编码不得开工（R-EXP）。


## Fix-01 生产组合交接（2026-09-25）

本节不改写以上原生/历史实验观测。`test_fix01_experiments.py` 是39项 native 实验；
以下是独立的项目实现回归，Tasks 6/8/9 提交 `0636784`、`4aedc65`、`2c48d7e` 已评审：

- VarPool：`test_nested_values_are_detached_at_every_boundary` 检查真实 get/set/drain/派生视图。
- GraphBuilder：`test_unequal_fanout_with_inner_condition_joins_once`、`test_loop_branch_completes_only_after_cursor_exit`、
  `test_nested_completion_tokens_reset_each_ordinary_round` 验证真实屏障与重复激活。
- loop：`test_alternating_body_paths_do_not_leak_previous_outputs`、`test_actual_serial_conditional_budget`、
  `test_actual_parallel_parent_and_child_budgets`、`test_conditional_child_checkpoint_resume`
  验证当前轮隔离、W+1/B+1 和真实 MemorySaver 恢复；恢复仍可能重放中断前副作用。
- task 子流：tracked parent/child YAML 的四种串并组合经已有 runner 端口各自构造
  initial state 和预算；不替代 P4 mapping/pinning/depth/cycle 的完整交付。

当前最终检查见验收记录。没有新增 P3 checkpoint/audit 接线，没有 P5–P8 实施声明。

## P3 EXP-CALLBACK（2026-09-25，CLOSED）

安装版本：langchain-core 1.5.4、langgraph 1.2.11、langfuse 3.9.1、OTel SDK 1.34.1。
三条原生离线脚本经探索子代理执行和主代理独立复跑，退出码均为 0：

- 真实 CallbackHandler + 假 ChatModel + 内存 exporter：callbacks 父链、指定 trace、usage 提取通过。
- threadpool→Send→独立 child invoke：两根 run 共 6 个实例的 ContextVar 隔离通过。
- 同一个宿主 CallbackHandler 子类：两根 run、四个同名 LLM 实例，按当前 callback run_id
  提取真实 observation.id/trace_id，经各调用 ContextVar 回传；4 个 span 与 exporter 精确对应，usage 不串线。

完整脚本、输出、源码行号、失败尝试与生产边界见
[P3 探索证据](../../changelog/workflow-reimp/p3-callback-exploration.md)。
SDK 导入前禁网，假凭据，未访问真实 LLM 或 Langfuse 平台。
仅普通 metadata.trace_id 无法指定 OTel trace；须宿主 root observation 的 trace_context。
不使用并发共享的 last_trace_id；SDK runs 内部映射依赖仅限宿主适配层并须回归验证。
本条关闭 TC-P3-05 技术可行性门禁，不关闭生产节点/DB 接入、重试异常清理、整体 P3 验收或真实平台联调。

## EXP-P6-03 (2026-10-08, CLOSED)

Local installed-dependency Task 0 recipes and raw evidence are recorded in
[P6-03 exploration](../../changelog/workflow-reimp/p6-03-exploration.md).
The probes characterize real DSL/Pydantic default presence and empty component
assembly, formal ref extraction/parsing plus one-pass adaptation versus the
unchanged legacy helper, and mounted VueFlow multi-select/box/drag/configuration
focus isolation. Offline guards include native connection drivers/pool classes
and child-process boundary probes. Initial failed attempts and provenance limits
remain explicit. Both independent review seats and scoped guard-fix re-reviews passed;
[controller closure](../../changelog/workflow-reimp/evidence/p6-03/controller/task-0-closure.md)
records the CLOSED decision. TC-P6-03-01..06 and product acceptance remain separate gates.

Task 0 fix round 1 records exact installed-launch admission and expanded DNS/UDP
refusal regressions in the linked exploration record. Historical guard observations
do not prove categorical historical zero I/O. EXP-P6-03 is now CLOSED after the controller's two independent re-review seats;
historical limitations and the non-blocking sentinel-independence finding remain.

## Spec 02 正式输出与结构化SDK门控（2026-10-14，CLOSED）

用户已确认Spec02实施计划与CONTRACT-v2§4.20；本节只关闭技术可行性门控，
不代表正式output/结构化生成产品代码、发布证明或PG/browser验收已完成。
安装版本：Python3.13.11、langchain-core1.5.4、langchain-openai1.0.2、
langchain-anthropic1.5.5、langgraph1.2.11、pydantic2.11.1；锁文件未变。

复現命令：`UV_CACHE_DIR=/private/tmp/workflow-config-redesign-uv-cache uv run --no-sync pytest tests/unit/workflow/test_spec02_experiments.py -v`。
真实SDK + HTTPX MockTransport + 禁TCP/DNS；真实StateGraph/MemorySaver/JsonPlusSerializer，
**8 passed**，[原始输出](../../changelog/workflow-config-redesign/evidence/spec-02/preflight/experiments-initial.log)。

- OpenAI原生method=json_schema/include_raw=True/strict=False；Anthropic原生
  method=json_schema/include_raw=True：成功parsed字典，解析失败parsed=None/parsing_error保留。
  两者raw均保留2/3/5 usage，真实模型callback start/end精确同run_id，每次生成恰1请求。
- 没有节点覆盖时两者请求不带temperature/top_p；OpenAI不带max_tokens；Anthropic用
  SDK按profile得到的max_tokens。引擎无需固定4096。历史EXP-L1的旧版本默认观察不作当前规则。
- OpenAI1.0.2熟悉model_id的profile仍None；未知网关普通invoke可用固定JSON指令，
  恰1请求且无response_format。仅证明离线调用形态，不证明网关/vendor真实能力。
  资源显式structured_output_method声明与原生失败不降级策略以批准§4.20为准。
- 真实StateGraph同superstep的不同输出字段合并成功，重复同名字段不论同值/异值均由
  私有实验reducer拒绝；不同字段通过MemorySaver中断/resume后值不变，JSON serde往返不变。
  实验reducer不替代生产state/编译器回归；生产必须复测并保持chat自身更新语义。
- SDK JSON解析宽松性不作为业务校验；正式严格对象/重复键/字段校验仍由Task7实现。

先前预探针usage精确字典断言忽略details导致失败，已改为读取in/out/total，
原始失败与修正证据仍保留于同一preflight目录；正式实验首跑8项通过，无真实网络/LLM。
