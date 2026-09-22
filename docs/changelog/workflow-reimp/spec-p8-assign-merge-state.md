# Spec-P8 · state 通道 / assign / merge 节点 / dispatch 回边

> 阶段：P8（核心编排扩展；与 P7 并行，排在 P1+P2 合并里程碑之后）
> 前置依赖：P1（DSL 骨架）、P2（VarPool / 统一值语法 / validate_definition / graph 校验）
> 上游文档：CONTRACT-v2 §13 变更流程（本文件即变更提案，评审通过后回填 CONTRACT 并冻结）
> 状态：**已冻结（随 CONTRACT v2.1.0，2026-09-21 第二轮评审通过；四项歧义已裁决：① assign 写入 = set_state + 覆写 build_runnable；② 环引用规则 = 方案 C（V-22）；③ 环内节点无条件出边禁止离环；④ 迁移器已删除；存量 v1 定义不迁移。sdn 巡检流已在本里程碑内手工重写为新 DSL 的规范环形态（见 §2.5），明文凭据改为 `secrets.sdn_password.env: SDN_PASSWORD`（R5））**
> 关闭缺口：#2（跨轮累积）、#4（条件分支未执行侧 ref）、#5（state 通道 + dispatch 回边）

## 1. 定位与动机

调度型流程（LLM 驱动、事件式决策、滚动上下文累积）用 loop 节点的
`body/exit_when` 表达过于死板：退出条件是运行时 LLM 结构化输出，不是静态表达式；
跨轮累积（「所有 react 结果组成的 params」）在「节点只写自己 outputs」的纯函数模型下
需要特设的 loop 累积通道。2026-09-21 用户裁决：引入**受限全局变量（state）+ assign/merge
节点 + 显式回边（dispatch 形态）**，不走 loop。

**裁决记录（2026-09-21 用户拍板）**：

1. state 变量带 type + default，**reducer 首版仅 `add | last`**；
2. 新增 **assign 节点**（写端口）与 **merge 节点**（条件分支收敛）；
3. 放弃 loop 包裹，改**显式回边**；`max_cycles` 默认值**对齐 recursion_limit 公式**。

### 与 AD-V2-14 / AD-V2-15 的关系

- AD-V2-14（VarPool 只读 + 写收集）**加 carve-out**：新增 `state` namespace 为一等
  可读命名空间；写入仅经 assign 节点（merge 首版不写 state），写入值按 reducer 合并。
  VarPool 的只读性质对其余 namespace 不变。
- AD-V2-15（loop = 父图环 + 游标节点）**扩展**：显式回边是 loop 的 dispatch 表层
  形态，**编译产物与现有「父图环」一致**，不是新图语义；DSL 上把 `body/exit_when`
  换成「条件出边 + 图级 max_cycles」。loop 节点（foreach/while）保留，服务数据驱动迭代。

## 2. DSL 契约（草案）

### 2.1 顶层 `state` 声明（WorkflowDefinition 新增字段）

```yaml
state:
  evidence: {type: list, default: [], reducer: add}   # add 仅允许 type: list
  latest:   {type: str,  default: "", reducer: last}
```

```python
class StateVar(BaseModel):
    type: Literal["str", "int", "float", "bool", "list", "json"]
    default: Any = None
    reducer: Literal["add", "last"] = "last"
```

- VarPool 新增可读 namespace：`{ref: [state, evidence]}` / 模板 `${state.evidence}`。
- **写端口唯一**：只有 assign 节点的 `config.values` 能写 state（校验强制，见 §5）。
  fan-out 并行分支写同一变量有确定语义（add = 顺序无关的追加；last = 串行图内按轮覆盖，
  并行分支内禁止声明 —— `STATE_PARALLEL_LAST`，见 §5）。

### 2.2 assign 节点

```yaml
- key: commit_round
  type: assign
  config:
    values:
      evidence: [{ref: [nodes, merge_action_results, outputs, round_result]}]
      latest:   {ref: [nodes, merge_action_results, outputs, round_result]}
```

```python
class AssignNodeConfig(BaseModel):
    values: dict[str, Any]   # key = state 变量名；value = 统一值语法（{ref}/模板/字面量）
```

- **无 outputs**（节点 outputs 通道恒为空 dict）；效果即 state 写入。
- **写入机制（裁决 ①，V-19）**：`AssignNode` **覆写** `build_runnable`（CONTRACT §4.7
  唯一例外）——execute 内经 `pool.set_state(var, value)` 收集进 pending，
  `drain()` 交出 `state__{var}` channel 更新；`VarPool.set_state` 的写入守卫只对
  assign 节点放行（其余节点调用 → `WriteOutOfScopeError`；v2.2.2：reducer 判定经
  `VarPool` 构造器 `state_vars`，assign 守卫经 `writer_kind="assign"`）。
- reducer 语义：
  - `add`：写入值 **wrap 成单元素 list** 追加（`old + [value]`，杜绝嵌套歧义）；
  - `last`：直接覆盖。
- 审计：assign 的 node run 行记录写入的变量名与解析后的值（RunRecorder 现有行即可，
  无需新表）——「谁在哪一轮写了什么」在 run 树中显式可见，这是相对 v1 隐式
  state_schema 的审计增强点。

### 2.3 merge 节点

```yaml
- key: merge_action_results
  type: merge
  inputs:
    device_result:     {ref: [nodes, execute_device_tool, outputs, result]}
    controller_result: {ref: [nodes, execute_controller_tool, outputs, result]}
  outputs:
    round_result: {type: str}
  config:
    strategy: first_non_null
```

```python
class MergeNodeConfig(BaseModel):
    strategy: Literal["first_non_null"] = "first_non_null"
```

- `first_non_null`：按 inputs 声明顺序取**第一个非 None** 的解析值，赋给
  outputs 第一个字段（outputs 恰好声明一个字段）。
- **未执行侧容忍（关闭缺口 #4）**：merge 节点的 inputs 引用「本轮未执行的节点」
  （条件分支另一侧）时，ref 解析为 None 而**不抛 InvalidRefError**。该容忍**仅限
  merge 节点**；其他节点引用未执行侧仍是运行期错误——防止吞掉真实的引用错误。
  保存期校验不受影响（两节点静态存在，`check_refs` 照常通过）。

### 2.4 dispatch 回边（显式环）

```yaml
edges:
  - {source: merge_action_results, target: commit_round}
  - {source: commit_round, target: fetch_plan}          # 回边（构成环）
  - source: reflection_scheduler                        # 环的条件出边（退出路径）
    target: prepare_analysis_context
    condition: {op: eq, left: {ref: [nodes, reflection_scheduler, outputs, target_type]}, right: final}
```

顶层新增：

```yaml
max_cycles: 20        # 每个 dispatch 环的最大轮次；默认 25（见 §4）
```

- **环上节点重入语义**：每轮重跑，节点 `nodes__{key}__outputs` 覆盖（LastValue，
  与 v1 一致）；跨轮要保留的数据只能走 state（reducer）——这正是本 spec 的核心动机。
- 退出路径不靠静态 `exit_when`，而是环内某节点的**条件出边离开环**（上例：
  reflection_scheduler 的 final 分支）。
- **环引用规则（裁决 ②，V-22）**：
  - 环成员间引用仅允许**同轮拓扑序在前**（`REF_DOWNSTREAM` 按环的单轮展开序判定；
    环回边不算序）；
  - **跨轮上下文一律走 state**（`default` 兜首轮安全——直接引用环成员 outputs 的
    跨轮读取首轮必抛 MissingRefError，属设计错误）；
  - **环外引用仅允许 exit 节点（离环条件出边的 source）的末轮 outputs + state**，
    其余环成员 → `CYCLE_MEMBER_INVISIBLE`（exit 节点角色等价于 loop 节点的
    `collected`：环对外的结论门面；多个 exit 节点均可见）。
- **环内节点无条件出边禁止离环（裁决 ③）**：环内节点的出边只能指向环内，或为
  条件边离开环（退出路径必须显式是条件判定）——否则每轮都会 fork 一份执行流到
  环外（`CYCLE_UNCONDITIONAL_EXIT`）。
- 审计：轮次写入 `workflow_node_runs.iteration_index`（P3 NodeMeta 预留位复用）。

### 2.5 规范形态参考实现（2026-09-22）

sdn 巡检流已手工重写为本 spec 的规范 dispatch 环形态（裁决④），作为参考实现：
`app/workflow/config/user/sdn_alert_inspection.yaml`（gitignored 运行期目录）。

- 明文凭据改 `secrets.sdn_password.env: SDN_PASSWORD`（R5，一次性豁免作废）；
- `state`：`accumulated_checks: list + reducer add`、`remaining_alerts: list + reducer last`；
- **环内唯一 state 写端口 = 单个 assign 节点 `assign_round`**（`config.values`
  用统一值语法 `{ref: [...]}`）；
- dispatch 回边 `assign_round → prepare_check`（条件 `has_next eq "true"`），
  退出边 `assign_round → prep`（`eq "false"`）；零告警短路 `prepare_check → prep`
  （`is_empty`）；尾部 `prep → llm_summary → report → END`；`max_cycles: 25`；
- 所有环成员的离环出边均为条件边（裁决③）；
- 样例位于 gitignored user 目录，其单测断言以 `skipif` 守护；tracked 的 v1 平行
  副本 `app/sdn/config/sdn_alert_inspection.template.yaml` 保持 v1 形态，直至
  P2 删除 v1 引擎（记录为遗留项）。

## 3. 代码契约（冻结签名草案）

### 3.1 `app/workflow/dsl.py`

`WorkflowDefinition` 追加：

```python
state: dict[str, StateVar] = {}
max_cycles: int = 25
```

### 3.2 `app/workflow/state.py` 扩展（§4.10 对应）

```python
def create_state(defn: WorkflowDefinition) -> type[BaseModel]:
    """在 §4.10 基础上追加：
       state__{var}: reducer=add → Annotated[list, operator.add]（单元素追加）；
                     reducer=last → LastValue。default 进 build_initial_state。"""
```

`build_initial_state` 同步：`state = {var: default for ...}`。

### 3.3 `app/workflow/nodes/assign_node.py` / `merge_node.py`

```python
class AssignNode(BaseNode):
    """build_runnable：解析 config.values（统一值语法）→ 写 state__{var}
       （add: state + [value]；last: 覆盖）→ outputs = {}。"""

class MergeNode(BaseNode):
    """build_runnable：容忍缺省地解析 inputs（未执行侧 → None）→
       first_non_null → outputs 首字段。"""
```

VarPool 侧配套：`resolve_value` 对 `state.*` 路径走只读视图（不变）；
merge 的缺省容忍实现在 merge 节点私有解析入口，**不改通用 resolve_value**。

### 3.4 `GraphBuilder` 扩展（§4.9 对应）

- 步骤 2「loop 结构校验」扩展为「环结构校验」：loop 环（既有规则）+ dispatch 环
  （新规则，见 §5）。
- `recursion_limit` 冻结公式扩展：

```
25 + Σ loops( max_iterations × (len(body) + 1) )
   + Σ dispatch_cycles( max_cycles × (环内节点数 + 1) )
```

`max_cycles` 默认 25 与公式基数对齐；**裁决：默认值不另设新常量，直接取公式基数 25，
并在计算时以 `max_cycles × (环内节点数 + 1)` 与 loop 同权重计入**——上限显式、
不误杀多轮调度（LangGraph 默认 25 会误杀）。
- 超过 `max_cycles`：环上第 N 轮入口处终止，run 置 failed，
  沿用 CONTRACT §5 异常族的递归上限异常（错误信息标明 `max_cycles` 与环成员）。

## 4. 校验规则（validate_definition 集成）

新 ValidationIssue codes（已入 CONTRACT §4.5 ISSUE_CODES，v2.1.0）：

| code | severity | 触发条件 |
| --- | --- | --- |
| `STATE_UNDECLARED_WRITE` | error | assign 的 `values` 含未在 `state` 声明的变量名 |
| `STATE_REDUCER_TYPE_MISMATCH` | error | `reducer: add` 但 `type != list` |
| `STATE_WRITE_OUTSIDE_ASSIGN` | error | 任何非 assign 节点 config 出现 state 写入路径 |
| `STATE_PARALLEL_LAST` | error | `reducer: last` 变量出现在 fan-out 并行分支可达的 assign 写入中 |
| `CYCLE_NO_CONDITIONAL_EXIT` | error | dispatch 环内不存在「条件出边可离开环」的节点 |
| `CYCLE_UNCONDITIONAL_EXIT` | error | 环内节点的**无条件**出边离开环（裁决 ③） |
| `CYCLE_MEMBER_INVISIBLE` | error | 环外节点引用非 exit 环成员的 outputs（裁决 ②/V-22） |
| `MAX_CYCLES_RANGE` | error | `max_cycles` 超出 [1, 200] |
| `MERGE_STRATEGY_UNKNOWN` | error | `strategy` 不在枚举内 |
| `MERGE_OUTPUTS_SHAPE` | error | merge 的 outputs 不是恰好一个字段 |

## 5. 行为语义（CONTRACT §6.2 V-19..V-22，已冻结；本 spec 早期草案的
S17–S19 编号已废弃，以契约为准）

- **V-19 state 写入**：见 §2.2/§3.3（set_state + 覆写模板，裁决 ①）。
- **V-20 merge 缺省容忍**：见 §2.3。
- **V-21 dispatch 环重入**：见 §2.4（含 CYCLE_UNCONDITIONAL_EXIT，裁决 ③）。
- **V-22 环引用规则**：见 §2.4（方案 C，裁决 ②）。

## 6. 测试卡片（TC）

| TC | 层 | 内容 |
| --- | --- | --- |
| TC-P8-01 | unit | StateVar 模型 + create_state state__ 通道（add/last 两个 channel 形状、default 注入） |
| TC-P8-02 | unit | assign：add 追加单元素 / last 覆盖 / 未声明变量保存期 STATE_UNDECLARED_WRITE |
| TC-P8-03 | unit | merge：first_non_null 取值顺序；未执行侧 None 不抛错；其他节点同场景抛 InvalidRefError（对照） |
| TC-P8-04 | unit | 环校验：CYCLE_NO_CONDITIONAL_EXIT / CYCLE_UNCONDITIONAL_EXIT / CYCLE_MEMBER_INVISIBLE / MAX_CYCLES_RANGE / STATE_PARALLEL_LAST |
| TC-P8-05 | unit | recursion_limit 公式扩展：dispatch 环计入项与 loop 同权重 |
| TC-P8-06 | integration | 调度循环全链路（fake LLM scheduler 输出 device→controller→final；fake react；scheduler 读 `state.latest`、react 读 `state.evidence`——按 V-22 修正后的引用形态）：state.evidence 累积 2 项、latest 最终值、iteration_index 递增、final 出边退出；环外读 exit 节点（scheduler）末轮 outputs 合法、读非 exit 环成员 → 保存期 CYCLE_MEMBER_INVISIBLE |
| TC-P8-07 | integration | max_cycles 打满 → run failed + 错误信息含环成员 |
| TC-P8-08 | integration | sop_diagnosis_flow v2 样例（含 neo4j 节点 + 回边 + state）保存校验全绿 |

## 7. DoD

1. `uv run pytest -m unit tests/unit/workflow` 全绿，新增文件覆盖率 ≥ 80%
2. `uv run pytest -m integration tests/integration/workflow` 全绿（TC-P8-06/07/08）
3. `make lint && make typecheck` 通过
4. TC-P8-01..08 全部关闭
5. ~~CONTRACT 回填~~已完成（v2.1.0：StateVar + WorkflowDefinition 两字段 / set_state +
   RESERVED_ROOTS 含 state / ISSUE_CODES 十项 / VariableCatalog.state 区 / §4.7 覆写例外 /
   §4.8 三节点行 / §4.9-4.10 公式与 channel 扩展 / V-19..V-22 / §11.1 一行 / §13 变更记录）

## 8. 开放项（不阻塞评审）

1. merge 节点是否需要写 state 的能力（当前裁决：首版不需要，策略收敛 + assign 分工）；
2. `first_non_null` 之外的战略（如 `merge_all`）：首版冻结仅一个，扩展走 §13；
3. 回边目标限定：当前允许环内任意回边；若实际使用中出现「跨环回边」需求再裁决
   （首版按同环校验）。
