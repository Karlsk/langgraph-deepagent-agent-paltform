# Spec-P2 · VarPool + 统一值语法 + 结构化 Ref + 条件树 + Loop/并发编排

> 阶段：P2（**与 spec-p1 合并为同一交付里程碑**，CONTRACT v2 AD-V2-13；
> 含 loop 与并发编排，原 P6 项经评审前移到本阶段）
> 前置依赖：[CONTRACT v2 §4.2/4.3](CONTRACT-v2.md)（签名逐字冻结）；**spec-p1 骨架
> 已落地**（`app/workflow/dsl.py` 的 `Node.key` / `FieldDef` / `config` / `secrets` +
> `app/workflow/validation.py` 的 `validate_definition` 与 `check_structure`；
> `check_contracts` / `check_refs` 已由本阶段与 Fix-01 填充；
> `check_nesting` / `check_publish_gate` 完整实现仍属 P4 / P5）。
> **无迁移器前置**：迁移器已整体删除（2026-09-21 裁决：无线上数据、无历史包袱），
> P2 直接建在 spec-p1 骨架上，样例一律为手写 DSL。
> 上游文档：[analysis-05 §1.a §1.b](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 修订记录：v2（三轮评审后定稿）——删除 ConstSpec/TemplateSpec 三形态并存，值语法统一为
> 递归解析器；outputs 契约支持嵌套声明；loop（串行/while）与 fan-out/for-each 并发纳入
> 本阶段；python 节点返回值契约校验；llm prompt 升级为可引用的 inputs
> 修订记录：v2.1.0（随契约第二轮评审）——VarPool 增 `state.*` 保留根与
> `set_state` 写口（spec-p8 state 通道）；check_refs 增第 8 条 dispatch 环
> 作用域规则（V-22）；catalog 增 state 段
> 修订记录（2026-09-22，T9 文档同步）：按 spec-p1 已落地代码回写——去 v2 命名
> （`dsl.py` / `WorkflowDefinition` / `create_state` 等）、删除全部迁移器依赖
> （TC-P2-05 / TC-P2-08 / §8 DoD / §11 改为手写样例口径）、§12 新增 workflow 级
> `output` 通道投影缺口
> 修订记录（2026-09-22，契约-spec 差异审计 D1–D4 回写，随 CONTRACT v2.2.1）：
> check_refs 计数统一为**八规则**（TC-P2-04，含 dispatch 环）；TC-P2-05 一元 op 违例
> 改为**双层口径**（dsl 模型层 pydantic `ValidationError` + `evaluate_condition` 运行期
> `InvalidRefError`）；§12 output 投影缺口经用户裁决闭合为「同名投影」（CONTRACT
> V-23 + `OUTPUT_KEY_UNPROJECTED`，TC-P2-04 附用例）
> 修订记录（2026-09-22，TC-P2-01 开工歧义裁决，随 CONTRACT v2.2.2）：`VarPool.__init__`
> 增可选 `state_vars` / `writer_kind`（set_state 的 add/last 判定与「仅 assign」运行期
> 守卫的信息来源）；违例统一 `WriteOutOfScopeError`（§3.1 同步）
> 当前状态（2026-09-25）：P1/P2 合并里程碑与获批 Fix-01 范围已实施并完成验收；
> 十二任务及最终独立审查闭环。最终 W/U/I/L/T/M 实测见 [验收记录 §8–9](fix-01-acceptance.md)，
> 首轮 5 Important / 2 Minor 与唯一 scoped 复核原文见 [最终评审归档](fix-01-final-review.md)。
> 源码修正 `14a857d`、文档 `843aa78` 后，I1–I5 全部 ADDRESSED，
> Spec PASS / Quality APPROVED / Ready to merge；M1/M2 为非阻塞维护项。
> 历史 P2/EXP 数字不替代最终证据；未 merge/deploy，未在真实开发/生产目标执行 reset。

## 1. 阶段目标

1. 运行时变量收敛为**有保留根的逻辑树 VarPool**（实现仍基于 LangGraph channels，
   对外只暴露 VarPool 抽象）：`sys.* / input.* / nodes.<key>.outputs.* /
   nodes.<key>.meta / output.* / config.* / secrets.* / state.*（v2.1.0，受限
   全局变量，spec-p8）`。
2. **值语法统一为单一递归解析器**：整份 DSL 只剩一种引用对象 `{ref: [...]}`；
   字符串一律按模板处理，非字符串按 YAML 字面量处理（**ConstSpec / TemplateSpec
   两个显式类型从 DSL 中删除**）。
3. **引用规范形态唯一**：路径段数组是规范形态（规范形式 `nodes.<key>.outputs.<field>`
   只是它的点分序列化），模板 `${}` 内嵌同文法，校验器只有一个。
4. 各节点类型登记 **outputs 契约**（升级空壳 operator_logs），支持嵌套字段声明；
   节点只能写自己的 `nodes.<key>.outputs.*`，删除 dual_write / state_keys 通道。
5. 条件边升级为**结构化条件树**，废弃 `"path == 'literal'"` 字符串解析。
6. **loop 节点（items / while）纳入本阶段**：游标 + 迭代注入 + collected 聚合 +
   三通道退出（游标耗尽 / max_iterations / exit_when），全部基于 LangGraph 原生
   图环与条件边实现。
7. **并发编排纳入本阶段**：分支并行 fan-out（零新语法，只加校验规则）与
   for-each 并行（`loop.parallel: true`，Send API，前置 EXP 探索项）。
8. python 节点：`config.code` 的 `def main` 形参 ↔ inputs、返回值 ↔ outputs 契约
   的保存期（AST best-effort）与运行期（强校验）一致性。
9. 新增 `GET /workflows/{id}/catalog` 变量目录 API（含循环作用域可见性标注）。

## 2. 范围外（本阶段不做）

- subworkflow 契约映射（P4，但引用校验复用本阶段 check_refs）
- 审计运行链（P3；审计两表结构已在 P1 建齐，本阶段保证循环迭代上下文可被
  recorder 消费）
- 发布门禁 / 记忆开关 / 端点分流（P5）
- SSE 流式、单节点调试、snippet（P6）

## 3. 冻结契约

### 3.1 VarPool

```python
# app/workflow/var_pool.py（新文件；AD-V2-14 只读视图 + 写入收集）

from collections.abc import Mapping
from typing import Any, TypeAlias

RESERVED_ROOTS: tuple[str, ...] = ("sys", "input", "nodes", "output", "config", "secrets",
                                   "state")   # v2.1.0：state.*（spec-p8 受限全局变量）
RefPath: TypeAlias = tuple[str, ...]      # 如 ("nodes","get_token","outputs","response")

def channel_name_for(path: RefPath) -> tuple[str, tuple[str, ...]]:
    """RefPath -> (LangGraph channel 名, channel 内余下段)。唯一映射点：
       ("sys", k…) -> ("sys", (k,…))；("input"|"config"|"secrets"|"output", …) 同理；
       ("nodes", key, "outputs", rest…) -> (f"nodes__{key}__outputs", rest)
       ("nodes", key, "meta", rest…)    -> (f"nodes__{key}__meta", rest)
       ("state", var) -> (f"state__{var}", ())          # v2.1.0（spec-p8）
       非法根 / 节点段缺失 -> InvalidRefError"""

class VarPool:
    """LangGraph state 的只读视图 + 当前节点写入收集器。
    不持有跨节点可变共享状态；fan-out 各节点池实例互不可见对方 pending。"""

    def __init__(self, state: Mapping[str, Any], *,
                 writer_key: str | None = None,
                 overlay: Mapping[str, Any] | None = None,
                 state_vars: Mapping[str, StateVar] | None = None,
                 writer_kind: str | None = None) -> None: ...
    # writer_key=None 为只读池（校验/审计/条件求值/调试）
    # v2.2.2：state_vars = state 变量声明（set_state 判 add/last）；
    #         writer_kind = 写者节点类型（set_state 仅 "assign" 放行）

    # --- 读 ---
    def get(self, path: RefPath) -> Any: ...              # MissingRefError（消息含路径）
    def get_or(self, path: RefPath, default: Any = None) -> Any: ...
    def has(self, path: RefPath) -> bool: ...
    def snapshot(self) -> dict[str, Any]: ...             # 审计导出（嵌套副本）

    # --- 写（收集到 pending，不落 state）---
    def set(self, field: str, value: Any) -> None: ...    # 仅 nodes.<writer_key>.outputs.<field>
    def set_meta(self, key: str, value: Any) -> None: ... # 仅 nodes.<writer_key>.meta.<key>
    def set_system(self, key: str, value: Any) -> None: ...  # 仅游标/引擎引导节点
    def set_state(self, var: str, value: Any) -> None: ...   # v2.1.0：仅 state.<var>；写入
    #   唯一合法调用者为 assign 节点（V-19，spec-p8）；其余节点 -> WriteOutOfScopeError
    #   （v2.2.2 运行期守卫：writer_kind != "assign" / 只读池 / var ∉ state_vars）；
    #   add = wrap 成 [value] 追加，last = 覆盖（按 state_vars[var].reducer）
    def drain(self) -> dict[str, Any]: ...                # 交出 pending（channel 名 -> 值）并清空

    # --- 派生视图 ---
    def iteration_overlay(self, index: int, item: Any) -> VarPool: ...
    # 只读叠加：遮蔽 sys.iteration_index / sys.iteration_item；writer_key=None
    def scoped(self, writer_key: str) -> VarPool: ...     # 换写入身份（子流根/调试替身）

class MissingRefError(WorkflowEngineError): ...       # 运行期未命中（替代静默 None）
class WriteOutOfScopeError(WorkflowEngineError): ...  # 越界写
class InvalidRefError(WorkflowEngineError): ...       # 运行期引用形态非法（ref 段非 str 等）；
                                                      # 保存期违规走 ValidationIssue，不抛此异常
class ContractMismatchError(WorkflowEngineError): ...  # 运行期：返回值与 outputs 契约不符
class LoopLimitExceededError(WorkflowEngineError): ... # max_iterations 命中且策略为 raise 时
```

与初稿的差异（CONTRACT v2 §11.3）：`set(node_key, field, value)` → `set(field, value)`
（写入身份构造期绑定，跨节点伪造写结构上不可能）；`init_inputs / init_static` 收敛为
`build_initial_state(defn, payload, *, secrets_env)` 纯函数（graph_builder 侧，
CONTRACT v2 §4.9）；新增 `has / drain / scoped`。异常基类为 v1 已上线的
`WorkflowEngineError`（不重命名，AD-V2-18）。

Fix-01：上述签名不变；get/get_or、snapshot、写收集及 drain、iteration_overlay/scoped、
build_initial_state 和 Send payload 均隔离嵌套可变值。ref 类型保真，不保证共享 Python 身份；
不以只读包装替代 list/dict，assign-only 与 writer 守卫不变（CONTRACT §4.2/R14）。

### 3.2 值语法（单一递归解析器）

DSL 中**任何节点入参/映射值**都是一个递归解析器处理的 JSON/YAML 值。叶子仅三种：

| 叶子 | 形态 | 语义 |
| --- | --- | --- |
| 引用 | `{ref: [seg, seg, ...]}` | 类型保真取值（唯一引用语法） |
| 字符串 | `"任意文本"` | **一律按模板处理**：`${a.b.c}` 为引用插值，不含 `${}` 即字面量；转义 `$${` |
| 字面量 | `true / 10 / [..] / {..}` 内部结构 | 原样传递（对象/数组递归解析其叶子） |

```python
# app/workflow/value_resolver.py（新文件）

def resolve_value(value: Any, pool: VarPool) -> Any:
    """递归解析（所有节点类型、inputs_mapping、prompt、url 共用同一个函数）"""
    if isinstance(value, dict) and set(value.keys()) == {"ref"}:
        return pool.get(tuple(value["ref"]))                    # 叶子1：类型保真引用
    if isinstance(value, str):
        return render_template(value, pool)                     # 叶子2：字符串=模板
    if isinstance(value, list):
        return [resolve_value(v, pool) for v in value]          # 复合结构递归
    if isinstance(value, dict):
        return {k: resolve_value(v, pool) for k, v in value.items()}
    return value                                                # 叶子3：YAML 字面量

def extract_ref_paths(value: Any) -> list[RefPath]:
    """保存期用：递归收集值内全部引用（含模板内 ${}），供 check_refs 逐个校验"""

def render_template(s: str, pool: VarPool) -> str: ...          # 未命中 raise MissingRefError
```

规则：
- **点分文本永不作为独立值出现**，只允许出现在 `${}` 内（`${nodes.x.outputs.y}`）；
- 需要 list/int/object 原类型传递时用 `{ref: [...]}`（模板插值会 str 化）；
- 校验只有一个入口：`extract_ref_paths` 收集 → `check_refs`（validation.py）逐个吃路径段数组。

### 3.3 ConditionTree

```python
# app/workflow/dsl.py（模型定义，spec-p1 已落地；数据/行为分离，CONTRACT v2 §11.3）
# app/workflow/conditions.py（求值行为）

class ConditionTree(BaseModel):
    op: Literal["eq", "ne", "contains", "not_contains", "gt", "ge", "lt", "le",
                "is_empty", "not_empty", "truthy", "in", "not_in"]
    # 实现冻结为 dsl.ConditionOp（StrEnum；Python 成员名 in_，YAML 值 "in"），
    # 上例 Literal 仅为取值示意（CONTRACT v2 §4.1）；一元 op 集合冻结为 dsl.UNARY_OPS
    # （is_empty / not_empty / truthy），此时 right 必须为 None
    left: Any            # 值语法：{ref:[...]} 或模板字符串或字面量
    right: Any | None = None       # 一元 op（is_empty/truthy 等）为 None

def evaluate_condition(cond: ConditionTree, pool: VarPool) -> bool:
    """左/右值均先经 resolve_value；未命中抛 MissingRefError（不静默 False）"""
```

### 3.4 节点 outputs 契约（含嵌套与黑盒规则）

```python
# spec-p1 的 FieldDef（已落地于 app/workflow/dsl.py，见 spec-p1 §3；本阶段只新增
# 下面两条硬规则的保存期校验，模型本身不再改动）
class FieldDef(BaseModel):
    key: str
    type: FieldType = FieldType.str
    required: bool = True
    default: Any | None = None
    description: str = ""
    fields: list[FieldDef] | None = None   # type=object 时的子字段显式声明
```

消灭隐藏参数的两条硬规则：

1. **引用深度不得超过契约声明深度**：`nodes.get_alerts.outputs.response.data`
   合法的前提是 `response.fields` 里声明了 `data`；未声明层级 → 保存期
   ValidationIssue（`REF_DEPTH_EXCEEDED`，AD-V2-16，不抛异常）；
2. **`type: json` 为黑盒逃生舱**：可整体引用/传递，**禁止对其做子路径引用**；
   要拆字段必须过 python 节点投影为自己的 outputs。

### 3.5 节点 inputs/outputs 登记表（v2 终态）

| 节点 | inputs（值语法） | outputs 契约 |
| --- | --- | --- |
| llm | `system_prompt` / `user_prompt`：模板或引用；可选 `messages: [{role, content}]`（显式逃生舱，替代魔法 context） | `response: str`, `model: str`, `tokens: object`（fields 显式声明 `in` / `out` / `total`，CONTRACT v2 §11.3） |
| http | `url/method/headers/body/params/query` 全部值语法；无独立模板语法 | `status_code: int`, `url: str`, `response: json` 或 `object + fields` |
| python | 形参名 = inputs 的 key | 必须声明 `outputs: [FieldDef]`（返回值强校验） |
| react | 同 llm + `tools` 引用 | `result: str`, `messages: list` |
| loop | 见 §5 | `collected: list`（迭代聚合） |
| subworkflow | 见 spec-p4 | 子流 outputs 契约（P4 自动同步） |

### 3.6 变量目录

```python
# app/workflow/catalog.py（新文件）
# 全文出现的 WorkflowDefinition 均指 app/workflow/dsl.py 的定义；
# 与 v1 同名类按模块路径区分仅是历史 P1 过渡状态，P2 已删除 v1 DSL。

def build_catalog(defn: WorkflowDefinition) -> VariableCatalog: ...

class CatalogEntry(BaseModel):
    path: list[str]; type: str; description: str = ""

class NodeCatalog(BaseModel):
    key: str
    kind: str                                   # llm/http/python/loop/...
    outputs: list[CatalogEntry]
    meta: list[CatalogEntry]
    scope: Literal["global", "loop_body"] = "global"
    loop_key: str | None = None                 # scope=loop_body 时所属 loop

class VariableCatalog(BaseModel):
    sys: list[CatalogEntry]                     # 含 iteration_index/iteration_item（loop 内）
    input: list[CatalogEntry]
    config: list[CatalogEntry]
    state: list[CatalogEntry]                   # v2.1.0：受限全局变量（含 reducer 标注）
    nodes: dict[str, NodeCatalog]
```

## 4. 保存期校验规则（validation.check_refs，PUT 失败 422）

> 实现位置为 `app/workflow/validation.py` 的 `check_refs(defn, ctx) -> list[ValidationIssue]`
> （CONTRACT v2 §2.1 白名单 / §4.5 冻结签名；**不新建 ref_validator.py**，
> 早期版本的 `validate_definition -> list[InvalidRefError]` 形态已随 AD-V2-16 废弃）。
> 历史 spec-p1 以透传桩接入 `validate_definition` 的固定调用序
> （check_structure → check_contracts → check_refs → check_nesting，phase=publish 时
> 追加 check_publish_gate）；P2/Fix-01 已填充引用与契约检查，签名与调用序不变。

```python
# app/workflow/validation.py 中的 check_refs（八条规则，违反即 ValidationIssue）

def check_refs(defn: WorkflowDefinition, ctx: ValidationContext) -> list[ValidationIssue]:
    """
    1. 先递归识别非法引用形态（空 ref/非 list/空段/非 str/非法模板）→ REF_INVALID；
       保存期聚合 issue，不泄漏 InvalidRefError；转义与普通业务对象不误判。
       引用存在性：node_key / 字段必须在契约内（含嵌套深度，§3.4）→ REF_NOT_FOUND
    2. 类型兼容：ref 目标类型 ↔ 参数声明类型（int→float 放宽；json→str 需 str 化提示）
       → REF_TYPE_INCOMPATIBLE
    3. 拓扑规则：禁止引用下游节点 → REF_DOWNSTREAM；
       **并行兄弟分支互不可见** → REF_SIBLING_INVISIBLE；统一 topology 按求值时机
       判定：inputs 自引用或互斥分支值未保证产生 → REF_NOT_GUARANTEED；出边条件
       可读源节点本次输出，真实 join 后才可读已完成分支。
    4. 循环作用域：loop body 节点的 outputs 只能被 body 内引用；
       body 外只能引用 nodes.<loop_key>.outputs.collected（§5.4）→ REF_LOOP_SCOPE
    5. json 黑盒：禁止对 type=json 的字段做子路径引用 → JSON_BLACKBOX_PATH
    6. while 模式必须显式配 max_iterations（§5.3）→ WHILE_MAX_ITERATIONS_REQUIRED
    7. 模板内 ${} 与 {ref} 走同一收集-校验管线（extract_ref_paths）
    8. dispatch 环作用域（v2.1.0，V-22，细化见 spec-p8 §2.4）：
       入口由 entry_point 或环外连接确定，多个入口 → CYCLE_ENTRY_AMBIGUOUS；
       不按 nodes 列表猜序。环成员引用环内单轮展开序在后的成员 → REF_DOWNSTREAM（V-22 ①，跨轮上下文
       必须走 state + assign，禁止直接引用）；环外节点引用环成员 → 仅离环条件
       出边的 source 节点（exit 节点）末轮 outputs 可见，其余 → CYCLE_MEMBER_INVISIBLE
    """
```

## 5. Loop 节点：编排与实现

### 5.1 YAML 终态

```yaml
# foreach 模式（items 驱动）
- key: loop_alerts
  type: loop
  config:
    items: {ref: [nodes, get_alerts, outputs, response, data]}   # list；或模板字符串
    body: [inspect_interface, enrich]                             # 显式成员（禁止靠边推断）
    max_iterations: 50                                            # 默认 100
    exit_when:                                                    # 可选：业务提前退出
      op: le
      left: {ref: [nodes, enrich, outputs, remaining_count]}      # 可引用 body 节点 outputs
      right: 0
    parallel: false
  outputs:
    - {key: collected, type: list}    # [{iteration_index, outputs: {<body_key>: {...}}}, ...]

edges:
  - {source: get_alerts, target: loop_alerts}     # loop 节点像普通节点一样接入图
  - {source: inspect_interface, target: enrich}   # body 内部边照常声明
  - {source: loop_alerts, target: llm_summary}    # loop 完成后的唯一下游

# while 模式（条件驱动）
- key: poll_until_done
  type: loop
  config:
    while: {op: eq, left: {ref: [nodes, poll, outputs, response, status]}, right: "RUNNING"}
    body: [poll]
    max_iterations: 30                              # while 模式必填（保存期强制）
```

### 5.2 LangGraph 编译：显式条件 body 与独立游标

body 仅声明成员，执行顺序由显式 edges 决定，不取 body[0] 或隐式补链。
body 必须是唯一入口/共同末节点的 DAG，所有成员从入口可达且可达末节点；每个 source
只能单条普通出边或顺序首选条件出边。禁止 fan-out、内部回边、越界进出、断连及多入口/末节点。
末节点→cursor 由编译器生成；loop 本身的单条普通出边表示结束去向（省略即结束工作流）。
保存校验、编译、catalog、output 投影共用 topology.py，不在各处重建不同事实。

cursor 保留父图环语义，每 loop/run/Send 实例独立上下文；body 节点及条件经只读视图读取
所属 sys.iteration_index/item，不写全局共享 sys（添加 sys merge reducer 也不合格）。
while 无 item 不残留其他 loop 的 item。独立 loops 可在 fan-out 并发，body 外不可读游标。
Task 2 已证明 completion-token 屏障、私有 cursor channel 与隔离 Send 条件子图；
按 CONTRACT §4.9 成本账本计算 `W = U + Σserial(1+N*(B+1)) + Σparallel(3) + Σcycles(max_cycles*C)`，
父图 limit=W+1，Send body child_limit=B+1。全部实际合成节点入账；普通环内合成成本
先计入 C 再乘轮数，外部回边重入 loop 拒绝。任务子流预算独立。生产回归不得复用原生
测试结论替代，具体矩阵/版本/计数见 api-exploration-1x.md 的 Fix-01 追加记录。

### 5.3 退出条件（配置位置 + 求值时机）

`loop.config` 三通道，router 按序判定（每轮 body 完成后、下一轮开始前求值）：

| 通道 | 配置 | 触发 | 备注 |
| --- | --- | --- | --- |
| ① 游标耗尽 | `items`（foreach 主路径） | `index >= len(items)` | 无需额外配置 |
| ② 安全阀 | `max_iterations`（默认 100；while 必填） | 超限 | 记 `loop_max_iterations_hit` warning 后正常退出；配 `raise_on_max` 则抛错 |
| ③ 业务提前退出 | `exit_when`（ConditionTree，可选） / while 模式即 `while` 取反 | 条件树求值 | **do-while 语义：首轮 body 之后才求值**（首轮前求值必然引用不到 body outputs） |

需要零轮执行语义时再开 `check_before_first: true`（该模式下 exit_when/while 只允许引用
body 外已有变量，不可读游标/body 输出，保存期强制）；默认不启用。正常 do-while
检查可读本轮游标及保证已执行的输出；每个边界只求值一次。零轮仍输出 collected=[]。

### 5.4 运行期语义与作用域规则

每轮重新开始 body outputs/meta 视图，按本轮选中路径执行；共同末节点完成后聚合恰一项：
`{iteration_index: int, outputs: {实际执行的 body_key: 本次完整字典}}`。
未执行成员不得出现旧值、空占位；失败不伪造成功项。并行实例输出视图始终是 dict，
finalize 按 index 排序，collected 单点维护或等价幂等增量，不对完整列表重复 add。
普通节点 outputs/meta 每次完整覆盖，空 `{}` 同样清旧键；BaseNode 中央模板处理且保留
输出契约闸门（CONTRACT §4.7）。workflow output 合并不同外层终端字段，同名多提供者拒绝。

- body 输出只在 body 内可见，外部只可读 loop.collected；body 不是 workflow output 终端。
- **禁止任何同图 loop 套 loop**（串行/并行全部组合），旧「body 成员可为 loop」撤销。
- loop→task 子流→子 task 自身 loop 可组合，池/游标/预算独立，不继承父 overlay；
  完整 inputs_mapping、版本 pin、kind/depth/cycle 校验仍归 P4。
- 显式回边不能重入已完成 loop（LOOP_EDGE_BACK_TO_LOOP）；普通回边环跨轮数据走 state。

## 6. 并发编排

### 6.1 分支并行（fan-out）：零新语法

```yaml
edges:
  - {source: classify, target: check_a}     # 同一 source 多条无条件出边
  - {source: classify, target: check_b}     # LangGraph 原生并发执行
  - {source: check_a, target: merge}
  - {source: check_b, target: merge}        # 汇合节点等待全部分支（原生 join）
```

- 编译器须建立真实汇合屏障：等待本次实际启动的全部分支，长短分支/内部条件/loop
  分支完成后仅执行一次；普通条件汇合不得等未选中路径。
- 并非所有入边直接 add_edge 就能满足 join，也不能把所有多入边改成 AND。
  无法明确分析边界 → GRAPH_JOIN_AMBIGUOUS 保存拒绝；兄弟引用继续拒绝。
- 测试覆盖不等长、分支内条件、独立 loops、重复激活、无未选择路径等待及真实并发。

### 6.2 for-each 并行：`loop.parallel: true` + Send API

```yaml
- key: enrich_all
  type: loop
  config:
    items: {ref: [nodes, get_alerts, outputs, response, data]}
    body: [inspect_interface]
    parallel: true
    max_concurrency: 5            # LLM 限流保护，默认 5
  outputs: [{key: collected, type: list}]
```

Fix-01 并行语义（Task 2 原生配方见 CONTRACT §4.9）：items 分发前只解析一次，超 max_iterations
且 raise_on_max=true → LoopLimitExceededError、零 Send/零 body；false → 只前 N 项并 warning，
恰 N 不误报。parallel 仅 foreach，与 while/exit_when/check_before_first 冲突在保存期拒绝。
每实例执行显式条件图，不能遍历 body 列表顺序；per-loop max_concurrency 限制实例并发，
不压制无关 fan-out。finalize 等实际实例并按 index 排序；空 items 仍有 collected=[] 并走外部后继。
局部字典隔离及 outputs 契约不许降级，EXP 不成立时阻塞，不可串行 map fallback。

旧 EXP-SEND-1..9 为历史原生观察，不能代替 Fix-01 条件 body/隔离/安全阀/预算验证；
`api-exploration-1x.md` 的 Fix-01 VARCHAN/LOOPCYCLE/SEND 原生门控已 CLOSED（Task 2）；
采用 CONTRACT §4.9 的新配方与有限账本，项目编译器回归仍须单独通过。

## 7. 任务卡（TC）

### TC-P2-01 VarPool 与读写守卫
- RED：`tests/unit/workflow/test_var_pool.py`
  - `set` 越界（写他人命名空间/顶层任意键如 `messages`）→ WriteOutOfScopeError
  - `get` 未命中 → MissingRefError；`get_or` 返回默认值
  - 只读池（writer_key=None）调用 `set` → WriteOutOfScopeError；`iteration_overlay`
    只读且遮蔽 sys.iteration_*
- GREEN：实现 var_pool.py；REFACTOR：守卫集中到 `_assert_writable`

### TC-P2-02 递归值解析器 + 模板
- RED：`tests/unit/workflow/test_value_resolver.py`
  - 三种叶子各一例：`{ref}` 类型保真（list 不被 str 化）、无 `${}` 字符串字面量、
    `$${` 转义
  - 嵌套对象/数组的递归解析；`${nodes.a.outputs.x}` 插值
  - 模板未命中 → MissingRefError（不是 ""）；`extract_ref_paths` 收集全部引用
- GREEN：实现 value_resolver.py

### TC-P2-03 state / graph_builder v2 通道改造
- RED：`tests/unit/workflow/test_graph_builder.py`
  - v2 定义编译后节点读写走 VarPool；`{node}_result` 预声明槽位与
    dual_write/state_keys 通道移除
  - 多出边（fan-out）并发执行且无写冲突（§6.1 用例）
- GREEN：state.py 提供 `create_state()`（每节点 outputs 私有 channel + meta），
  graph_builder 写路径经 VarPool 适配层；spec-p1 保存的「未编译集」定义在本阶段
  接上编译链后，execute 的 409 过渡态随之取消（spec-p1 §11）

### TC-P2-04 check_refs 保存期校验
- RED：`tests/unit/workflow/test_validation_refs.py`
  - §4 八条规则各至少 1 个正/反用例（存在性/深度/类型/下游/兄弟/loop 作用域/json 黑盒/
    dispatch 环作用域）
  - output 同名投影（V-23，v2.2.1）：workflow outputs key 在终端节点 outputs 契约中
    0 命中/多命中同名 key → `OUTPUT_KEY_UNPROJECTED`；唯一命中 → 通过
  - 错误信息含：节点 key + 完整路径 + 违例规则编号
- GREEN：实现 validation.check_refs + check_contracts 的 output 同名投影校验，
  经 validate_definition 接入 PUT 校验链
  （api 层编排，引擎不 import app.core）

### TC-P2-05 条件树
- RED：`tests/unit/workflow/test_condition_tree.py`
  - 全 op 求值；left/right 经 resolve_value；未命中抛 MissingRefError
  - ConditionTree **直接由手写 DSL 文档构造**（迁移器已删除，无「v1 字符串条件
    自动转换」路径）：如 `{op: eq, left: {ref: [nodes, check_result, outputs, response]},
    right: "OK"}`（v1 的 `"check_result.response == 'OK'"` 字符串形态已废弃，
    仅作为历史对照）；一元 op 取 `dsl.UNARY_OPS`，带 right → 双层口径（v2.2.1）：
    dsl 模型层 pydantic `ValidationError`（解析/保存期）+ `evaluate_condition` 运行期
    `InvalidRefError`（CONTRACT §4.4）
  - 条件边编译为 router_fn；no_match_policy（raise/default_edges）语义保留
- GREEN：conditions.py + graph_builder 接入

### TC-P2-06 llm 节点 prompt 显式化
- RED：`tests/unit/workflow/nodes/test_llm_node.py`
  - `inputs.system_prompt / user_prompt` 支持模板与引用；最终 messages 恰为
    [SystemMessage, HumanMessage] 两条（**不再隐式读全局 messages**）
  - `inputs.messages: [{role, content}]` 逃生舱按声明顺序构造
  - 删除 v1 隐式 `state["messages"]` 读取路径
- GREEN：llm_node v2 分支改造

### TC-P2-07 python 节点代码契约
- RED：`tests/unit/workflow/nodes/test_python_node.py`
  - 保存期 AST：`def main` 缺失 → ValidationIssue（`PYTHON_MAIN_MISSING`）；
    只认模块顶层同步 main；嵌套/类方法/async、多个 main 或顶层覆盖 main 拒绝；
    普通/keyword-only 参数与 inputs key 集合必须相等，默认值不放宽；
    positional-only、*args、**kwargs 拒绝 → `PYTHON_PARAMS_MISMATCH`；
    return 字面量 key ⊄ outputs → 报错（静态可见部分）
  - 运行期：返回 key 集合 ≠ 声明 outputs → ContractMismatchError（错误信息列出
    多/缺哪些 key）；类型不符同样报错
- GREEN：python_node v2（state_keys 通道删除）

### TC-P2-08 统一值语法样例校验（原「v1 引用语法迁移」卡）
> 迁移器已整体删除，本卡改为**以手写 DSL 样例为断言对象**校验统一值语法与引用规则；
> TC 编号保持不变。
- RED：`tests/unit/workflow/test_samples_refs.py`
  - 手写样例中的引用形态即规范形态：`{ref: [nodes, extract_token, outputs, access_token]}`、
    http body 内的 `${var}` 模板；不存在 dot-path / `{node}_result` / 裸 `{var}` 形态
    （`extract_ref_paths` 收集结果与样例声明一致）
  - 指向不存在字段 → `REF_NOT_FOUND`（保存期 ValidationIssue，非迁移报告）；
    http 响应未声明 schema 时默认 `response: json`（黑盒），引用其子路径 →
    `JSON_BLACKBOX_PATH`（需显式声明 fields 或经 python 投影）
- GREEN：样例全绿 —— 断言对象为手写样例：
  `app/workflow/config/examples/{minimal,http_demo,condition_branch}.yaml`（已跟踪）与
  `app/workflow/config/user/{demo_minimal,demo-trace,condition_branch_demo,
  sdn_alert_inspection}.yaml`（gitignore 运行期目录，缺失时以 skipif 守卫）；
  `check_refs` 填充后经 `validate_definition` 接入 PUT 校验链

### TC-P2-09 loop（串行）编译与运行
- RED：`tests/unit/workflow/test_loop_node.py`
  - items 3 项 → body 执行 3 次；`sys.iteration_index/iteration_item` 逐轮正确
  - 三通道退出各一例：游标耗尽 / max_iterations 命中（含 warning 断言）/
    exit_when 提前命中（引用 body 节点 outputs）
  - while 模式：首轮必执行（do-while 语义断言）、条件取反退出、max_iterations 必填
  - `collected` 聚合结构与顺序
  - Fix-01：显式条件 body 重排列表不改执行图，交替分支无旧输出/游标泄漏；共同末节点
    后求值、check_before_first 零轮、独立 loop 并发、所有同图嵌套拒绝
- GREEN：loop 编译（§5.2）+ 独立 cursor overlay + 每轮实际路径单点聚合；先关闭 Fix-01 EXP

### TC-P2-10 fan-out 校验与并发测试
- RED：`tests/unit/workflow/test_fanout.py`
  - 多出边并发（asyncio 时序断言：两分支重叠执行）
  - 兄弟分支互引用 → 保存期 ValidationIssue（`REF_SIBLING_INVISIBLE`）；
    join 后下游可读双方
- GREEN：§4 规则 3 + graph_builder 多出边路由

### TC-P2-11 EXP-SEND 探索（阻塞 TC-P2-12）
- 内容：`Send` 与 checkpointer 重放、recorder 迭代标签注入、`returnDirect`/条件路由
  组合边界实测，记录进 api-exploration 文档体系
- DoD（Fix-01）：追加门控关闭，原生配方/有限预算回写；不成立则阻塞，不允许串行降级
- **历史结论（仅旧配方，2026-09-23；以下不得作为 Fix-01 依据）：** 原记录见 `docs/workflow-reimpl-plan/spec/api-exploration-1x.md`
  § EXP-SEND-1..9。当时结论为方案可行、降级预案未触发；以下为历史实测事实及旧推论：
  1. Send 实例真并发（`Barrier(3)` 通过），实例数 = items 数；payload **完全替换**节点入参
     → 分发器必须打包 `{**state_snapshot, "__iteration__": {index, item}}`（EXP-SEND-1/6）；
  2. 并行实例写 LastValue 必冲突（`InvalidUpdateError`）→ CONTRACT §4.10 的
     `nodes__{bk}__outputs` add-reducer 覆盖为必需；`nodes__{bk}__meta` 同根因一并覆盖
     （契约文本遗漏，实现侧补齐，零冻结签名改动）（EXP-SEND-2）；
  3. add-reducer 追加序 = 任务序而非完成序，但 API 不承诺 → finalize 必须显式按
     `iteration_index` 排序（V-11）（EXP-SEND-9）；
  4. `max_concurrency` 用编译期注入的 **per-loop 信号量**实现（实测峰值 = cap）；
     全图 `config={"max_concurrency": N}` 虽被 Pregel 尊重，但会误伤无关 fan-out 分支
     （EXP-SEND-7）；
  5. **空 items**：router 返回 `[]` 合法，但 body/finalize 分支整体跳过 → `collected: []`
     必须由 dispatch 节点自己写入（EXP-SEND-5）；
  6. 断点恢复粒度 = Send 实例（只重跑被中断实例，其余不重放），入口只走
     `Command(resume=...)`；副作用语义「未中断恰好一次、被中断至少一次」（EXP-SEND-4）；
  7. `recursion_limit` 真实需求 = `len(body) + 3`，与 item 数无关；§4.9 冻结公式的
     `max_iterations × (len(body)+1)` 项远超需求（方向安全）→ **公式不改**（EXP-SEND-8）。

### TC-P2-12 for-each 并行

**Fix-01 修订要求**：以 §6.2 为当前语义；增加每实例条件路径、零轮后继、超限零分发、
每轮实际执行集及深层可变值隔离反例。旧 body 顺序链、仅双向拒绝部分嵌套、全局 body
add-reducer 与旧公式安全性结论不再适用，新配方已由 Task 2 原生实验关闭门控，按 CONTRACT §4.9 实现并重复项目编译器断言。

- RED：`tests/unit/workflow/test_loop_parallel.py`
  - N 项 body 并发、`collected` 按 index 排序（乱序完成仍有序）
  - `max_concurrency` 信号量上限断言
  - 实例隔离：body outputs 互不串写（overlay 断言）
- GREEN：Send 条件图实例 + finalize 聚合（依赖 TC-P2-11 的 Fix-01 追加门控，不能复用旧闭环）
- **历史落地结论（2026-09-24，Fix-01 已覆盖；以下仅记录旧实现）**：编译形态 = `{key}.__cursor__`（分发器）→ 条件边返回
  `[Send("{key}.__body__", {**snapshot, "__iteration__": {index, item}}), ...]`
  → `{key}.__body__`（一个实例跑完整条 body 链，per-loop 信号量限流）→
  `{key}.__finalize__`（按 `iteration_index` 聚合成 V-11 `collected`，并承载 V-23 投影）
  → loop 的唯一出边。body 成员**不再单独入图**，但仍由各自的 §4.7 冻结执行单元运行，
  outputs 契约闸门不被 Send 包装绕过。
  卡片文本之外新增的三处编译期守卫（均为「否则静默出错」的必要校验，零冻结签名改动）：
  1. `parallel` 与 `while` 互斥、与 `exit_when` / `check_before_first` 互斥（并行形态
     一次性分发全部 item，没有「轮次边界」可判定）→ `WorkflowValidationError`；
  2. **loop 嵌套双向拒绝**：并行 loop 内含 loop（嵌套 loop 编译为图环，无法在单个 Send
     实例内运行）；普通 loop 内含并行 loop（外层每轮重跑 body，而 §4.10 的 append-only
     通道无法在轮次间复位 → 会累积重复实例）→ `WorkflowValidationError`；
  3. `nodes__{loop}__outputs` 保持 LastValue dict（`collected` 的唯一写者 = finalize），
     add-reducer 只覆盖 body 成员的 outputs/meta 两通道（TC-P2-11 结论 2）。

### TC-P2-13 变量目录 API
- RED：`tests/unit/workflow/test_api.py` 增 catalog 用例（AD-08：workflow API 单测
  统一落在 `tests/unit/workflow/`，不放 `tests/unit/api/v1/`）
  - GET /workflows/{id}/catalog 返回 §3.6 结构；loop body 节点 scope=loop_body；
    `build_catalog` 可对未保存草稿纯内存计算（不表示 GET endpoint 接收未保存草稿）
- GREEN：路由 + build_catalog
- **落地结论（2026-09-24；现行读取源按 Fix-01 更新）**：`app/workflow/catalog.py`
  落地 §4.6 冻结三模型 + 纯 `build_catalog`；路由 `GET /workflows/{workflow_id}/catalog`
  复用详情路由的限流/鉴权/信封口径（404 未知 id、500 缺注册表注入），
  先从 DB 刷新当前定义，再由内存中的定义计算目录；已保存但未编译的草稿可编目，
  未保存草稿只具有纯函数内存计算能力（§4.16）。四项形态裁决（CONTRACT §12-6 已闭环）：
  1. `CatalogEntry.path` = **完整 ref 路径**（`["nodes","fetch","outputs","response"]`），
     前端可直接落入 `{ref:[...]}` / `${...}`；
  2. `sys` 只列**本定义实际可见**的封闭集：bootstrap 三键恒在，`history`/`history_text`
     按 `kind=chat` 门控（V-12），`iteration_index`/`iteration_item` 仅当定义含 loop
     节点时列出——否则会提供 `check_refs` 必拒的候选；
  3. react `tools` **不新增 catalog 段**（catalog 是变量目录，不是工具注册表）；
  4. `NodeCatalog.meta` **只列 `finished_at`**。
  Fix-01 展开口径与保存期同源：body 成员归属/有效输出/终端事实共用 topology.py，
  fields 深度保持 MAX_FIELDS_DEPTH；以下原 private helper 名称只是历史实现，非冻结端口。
  当前展开规则：`type=json` 黑盒不展开、
  嵌套止于 `MAX_FIELDS_DEPTH`、未声明 outputs 回落类型默认；`config` 只出顶层键
  （值为宿主所有，flat-root 规则）；`state` 条目带 `reducer=` 标注（V-19/V-20）；
  **无 secrets 段**（R5：选择器不得枚举凭据键）。为让 catalog 与 `check_refs`
  共用同一 `sys` 封闭集来源，`validation` 的三个私有常量提升为
  `SYS_BOOTSTRAP_KEYS` / `SYS_CHAT_KEYS` / `SYS_LOOP_KEYS`（`raw_loop_bodies` 同理），
  零冻结签名改动，并由 `test_catalog.py` 的漂移用例锁住。

## 8. DoD

**当前验收（2026-09-25）**：获批 Fix-01 范围及 P1/P2 合并里程碑的 DoD 已闭环，
以 [spec-fix-01 §14](spec-fix-01.md#14-验收标准)、[验收记录 §8–9](fix-01-acceptance.md)
及 [最终独立评审归档](fix-01-final-review.md) 为准。首轮整分支审查
`1725133..f3704b4` 的 5 Important / 2 Minor 已经源码 `14a857d` 与文档 `843aa78`
修正；唯一 `f3704b4..843aa78` scoped 复核确认 I1–I5 全部 ADDRESSED，
Spec PASS / Quality APPROVED / Ready to merge。下列勾选为该范围内的当前结论，
不是 P3/P4/P5–P8 完整交付或真实目标环境部署/重建的声明：

- [x] VARCHAN/LOOPCYCLE/SEND Fix-01 门控关闭，有限预算在 CONTRACT §4.9 冻结。
- [x] 显式条件 body、所有同图嵌套拒绝、独立上下文、交替分支、并行安全阀全部覆盖。
- [x] 不等长/条件嵌套 fan-out 真汇合，普通输出完整覆盖（含空 dict），多终端字段合并。
- [x] ref/Python 422、可变值边界隔离，以及 spec-fix-01 §14 的完整回归测试通过；
      文档、首轮整分支终审与唯一 scoped 复核均已关闭。

P3 recorder/审计链、P4 子流完整契约及 P5–P8 完整实现仍未交付；
SubWorkflowNode 当前不转发 DSL `config.version`，direct registry 已有旧版本 API
不等于 P4 version pin。M1（SQLite ResourceWarning 归因/清理）与 M2
（锁定 multidict 维护）是非阻塞后续项，见验收记录 §8 与最终评审归档。

下列仅为 **历史 P2 自检记录**（2026-09-24，覆盖率 95%），不代表 Fix-01 验收：

- [x] `uv run pytest -m unit tests/unit/workflow` 全绿（1019 passed）；新增文件覆盖率
      ≥ 80%：`catalog.py` 100%、`value_resolver.py` 100%、`conditions.py` 99%、
      `var_pool.py` 98%
- [x] `resolve_dot_path` 静默 None 从 v2 执行路径消失；`{node}_result` 魔法键消失
      （全库仅剩 `models.py` / `subworkflow_node.py` 的说明性 docstring 与
      `test_subworkflow_node.py::test_..._magic_key_is_retired` 反向锁）
- [x] sdn 样例 `validate_definition` 全绿（明文密码已按 spec-p1 §6 改为 env 引用；
      形态为 spec-p8 的 dispatch 回边 + state/assign，环内唯一写口 `assign_round`，
      `max_cycles: 25`）—— 用例 `test_samples.py::test_sdn_sample_*`（6 条）
- [x] 手写样例全部通过 `check_refs`（`app/workflow/config/examples/` 与
      `app/workflow/config/user/`；后者为 gitignore 运行期目录，单测以 skipif 守卫）
      —— 用例 `test_samples_refs.py`，含两条负向对照（REF_NOT_FOUND /
      JSON_BLACKBOX_PATH）证明「绿」不是空跑
- [x] v1 引擎删除后，v1 平行副本 `app/sdn/config/sdn_alert_inspection.template.yaml`
      一并处理（spec-p1 §9 记录的遗留项）—— 按用户裁决改写为 schema-2 模板并留在
      模板位（commit `ce638e0`），不再是 v1 形态；其 assign/dispatch 节点在 spec-p8
      落地前不可执行，故只入模板位、不入 `config/user/`
- [x] fan-out 并发测试通过（`test_fanout.py`）；loop 三通道退出各有用例
      （游标耗尽 / `max_iterations` 触顶 + `on_max=raise` → `LOOP_LIMIT_EXCEEDED` /
      `exit_when` 与 `while` 条件，见 `test_loop_node.py`）；while 缺
      `max_iterations` 保存失败（`test_validation_refs.py::test_while_requires_max_iterations`）
- [x] `make lint && make typecheck` 通过（ruff 全绿、pyright 0 errors）；
      EXP-SEND 关闭后 parallel loop 才合入（TC-P2-11 → TC-P2-12 顺序，见 §12）

## 9. 验收命令与环境

当前已执行的完整 W/U/I/L/T/M 命令和结果见 [Fix-01 验收记录 §8](fix-01-acceptance.md)；
隔离环境的精确 `APP_ENV`、`POSTGRES_*`、`WORKFLOW_TEST_DATABASE_URL` 前缀见
同记录 §1。PostgreSQL 仅使用一次性 `127.0.0.1:15439/workflow_fix01_test`
（验收后容器已清理）；不得把旧 `.env.development` 的 compose 内部 `db` 或
历史 `localhost:15432` 映射当成现行命令，也没有在真实开发/生产库执行 reset。
本次文档收口未重跑行为测试。

## 10. 前端对接契约预告

- 节点表单字段提交**统一值语法**：字符串输入框即模板编辑器（`${}` 高亮/补全），
  类型保真场景切换为 ref 选择器；不再有 const/template 两种控件形态
- 变量选择器数据源 = catalog：按节点分组 + 类型 + scope 过滤
  （loop body 内才可选 body 节点 outputs；body 外只给 collected）
- 条件编辑器：左值（ref 选择）+ op 下拉 + 右值（常量/引用），ConditionTree 直通
- loop 节点面板：items/while 模式切换、body 成员勾选、max_iterations、
  parallel 开关（+max_concurrency）、exit_when 条件编辑器
- http 响应字段声明 UI：从样例响应推断 fields（便利性），落库仍显式声明

## 11. 风险与决策记录

- **do-while 默认语义**：exit_when/while 首轮 body 后才求值（评审定稿，analysis 阶段
  §5.3）；需要零轮语义再开 `check_before_first`
- **body 作用域规则**（body outputs 仅体内可见）同时服务于 loop 正确性与
  for-each 实例隔离，是本阶段最关键的单一取舍
- `json` 黑盒与嵌套 fields 二选一由用户声明；HTTP 节点不强制建模动态第三方响应

## 12. 待闭合缺口 / 探索项

- ~~**workflow 级 `output` 通道的投影规则未在契约中规定**~~ **已闭合（2026-09-22 用户
  裁决，CONTRACT v2.2.1 V-23）**：「同名投影」冻结为规范形态——workflow `outputs` 的
  每个 key 必须在外层终端（无后继或到 END，排除 loop body）的 outputs 契约中**唯一**命中同名 key（0 命中/
  多命中 → 保存期 `OUTPUT_KEY_UNPROJECTED`，check_contracts，TC-P2-04 附用例），
  编译期把命中节点 `outputs.<key>` 直投 `output.<key>`（sdn 样例
  `outputs: [{key: report, type: str}]` 即此形态）；**不引入显式 output 映射声明**。
  投影实现归编译器（graph_builder），P5 `outputs_contract.validate_outputs` 只做
  运行期类型复核。
