# 工作流引擎 · 编码契约 v2（CONTRACT v2）

> 状态：**v2.1.1 冻结生效（2026-09-21；v2.1.0 + spec-p7 §6 参考代码回填：
> Neo4jQueryPort.run 增 current_node 形参 + neo4j 节点增可选 inputs 键）**
> ——P1+P2 合并里程碑编码自此可开工；P7/P8 排其后。
> 取代：`docs/workflow-reimpl-plan/spec/CONTRACT.md`（v1 契约，头部已加取代通告；仅对 v1 存量代码继续生效）。
> 权威链（冲突时上者胜）：**本文件 > spec-p1..p8 > analysis-05 > v1 代码约定**。
> 配套：[README](README.md) · [spec-p1](spec-p1-dsl-v2-skeleton.md) · [spec-p2](spec-p2-varpool-ref-validation.md) ·
> [spec-p3](spec-p3-audit-run-tree.md) · [spec-p4](spec-p4-subworkflow-contract.md) ·
> [spec-p5](spec-p5-chat-memory-endpoints-publish.md) · [spec-p6](spec-p6-streaming-debug-snippet.md) ·
> [spec-p7](spec-p7-neo4j-node.md) · [spec-p8](spec-p8-assign-merge-state.md)

## 0. 四项裁决决策（2026-09-20 用户已拍板）

| # | 决策 | 内容 |
| --- | --- | --- |
| **AD-V2-13** | **P1+P2 合并交付** | 不做影子期：DSL v2 模型 / 迁移器 / 快照表与 VarPool / 统一值语法 / 条件树 / 校验链 / v2 执行链在**同一里程碑一次切换**。spec-p1 原文「PUT 一律写 v2」维持。存量 v1 body 在切换日跑**一次性批量迁移**（`migrate_v1_to_v2` 全量 + 迁移报告）；报告含 error 的流标记 `status=needs_migration`（列表可见、GET 返回 v1 详情 + 报告摘要、不可执行、不可发布），人工修复后重新 PUT 保存。不做惰性迁移（DB 内禁止长期双规范共存） |
| **AD-V2-14** | **VarPool = 只读视图 + 写入收集** | 节点拿到基于当前 LangGraph state 构造的 VarPool；`set*()` 只记入 pending，`drain()` 交出 channel 更新。符合函数式 state 模型，fan-out 天然无写冲突，checkpoint 重放安全 |
| **AD-V2-15** | **loop = 父图环 + 游标节点** | body 节点即父图节点，`{key}.__cursor__` 回边成环，并行用 Send。保留原生 checkpoint/中断/流式与节点级审计；EXP-SEND 不通过则并行降级为串行 map |
| **AD-V2-16** | **校验 = 单一入口 + 结构化报告** | `validate_definition(defn, ctx) -> ValidationReport`；子检查器返回 `ValidationIssue`（code/message/path/severity/phase）。废弃 spec-p1 `validate_v2 -> list[str]` 与 spec-p2「返回异常对象」两种形态 |

> 2026-09-21 全量文档审计后的补充裁决（随 v2.0.0 一并冻结，均已在正文就地落实）：
> 校验器统一为 `validation.py` 的 `check_refs`（§4.3/§4.5，废弃 ref_validator.py 形态）；
> `MAX_DEPTH` 为程序级常量、由宿主从全局配置注入（§4.14）；新增全局端点
> `GET /runs?session_id=`（§4.16）；spec 不再内嵌冻结模型副本（单一事实源 = §4.1）；
> sdn 样例明文密钥在 P1+P2 里程碑内改为 env 引用（§12-7）。

> **2026-09-21 第二轮裁决（v2.1.0，四项 + spec-p7/p8，均已在正文就地落实）**：
> ① **state 通道**（AD-V2-14 加 carve-out）：顶层 `state` 声明（type+default+reducer，
> 首版仅 `add|last`）成为 VarPool 一等可读 namespace；**写入唯一端口 = assign 节点**
> （经 `VarPool.set_state`，写收集进 pending，drain 交出 `state__{var}` channel 更新）；
> ② **dispatch 回边**（AD-V2-15 扩展）：显式回边是 loop 的调度器表层形态，编译产物同为
> 父图环；环引用规则 = V-22（环内同轮上游 / 环外仅 exit 节点 + state /
> CYCLE_MEMBER_INVISIBLE / CYCLE_UNCONDITIONAL_EXIT）；`max_cycles` 默认 25 对齐
> recursion_limit 公式（§4.9）；③ **新节点类型**：neo4j（spec-p7）/ assign / merge（spec-p8）；
> ④ **M9 升级**：v1 手工循环含「环内 python 写 state_schema 字段」→ error 级
> `MIGRATION_MANUAL_LOOP`（累积语义静默破损，人工改写为 state/assign）；纯游标判断维持 warning。

## 1. 契约效力与优先级

1. 本文件冻结的公开签名（§4）**逐字一致**（导入路径 `app.workflow.*`），偏差打回。
2. 八份 spec（p1..p8）中与 §4 冲突的签名，以本文件为准；差异清单见 §11.3「spec 回写清单」。
3. spec-p2/p4 中出现的基类名 `WorkflowError` 一律读作 `WorkflowEngineError`（v1 已上线名字，不重命名，见 §5）。

## 2. 范围契约

### 2.1 P1–P5 允许创建/修改的引擎文件（白名单）

```
app/workflow/
  models.py            # 仅追加 v2 异常叶子（§5）；v1 模型保留至批量迁移完成（迁移器输入）
  models_v2.py         # 新：DSL v2 数据模型（§4.1）
  var_pool.py          # 新（§4.2）
  value_resolver.py    # 新（§4.3）
  conditions.py        # 新（§4.4）
  validation.py        # 新（§4.5）
  catalog.py           # 新（§4.6）
  migrate.py           # 新（§4.13）
  rules.py             # 新（§4.14）
  outputs_contract.py  # 新（§4.15）
  state.py             # 追加 create_v2_state（§4.10）
  graph_builder.py     # v2 分支 + loop/fan-out 编译（§4.9）
  registry.py          # v2 执行链 + RunContext（§4.11）
  ports.py             # 扩展 Protocol + NodeDeps（§4.12）
  nodes/base.py        # BaseNode v2（§4.7）
  nodes/{llm,http,python,react,loop,subworkflow,neo4j,assign,merge}_node.py  # v2 改造（§4.8）
app/utils/neo4j_helper.py                              # 新（P7，宿主侧，实现 Neo4jQueryPort；在 app/workflow 白名单之外）
  api.py               # 端点变更（§4.16）
  store.py             # 快照/引用/回读修复（§4.17）
  sandbox.py / security.py / logging_conf.py / cli.py  # 仅按需微调
app/models/workflow_definition.py · workflow_run.py     # §4.17
app/services/workflow/db_run_recorder.py               # 新（P3，宿主侧）
alembic/versions/*                                    # §4.17
tests/unit/workflow/ · tests/integration/workflow/     # AD-08 布局
```

### 2.2 禁止项

- `app/workflow/` 内 `import app.core.*`（组合根 `api.py` 唯一例外，AD-02）
- `NodeV2.config` 类型化收紧（保持 `dict[str, Any]`，插件友好，沿用 v1 R4）
- v2 执行路径引入 `resolve_value` / `render_template` 之外的任何取值函数
- 明文密钥进入任何 v2 YAML / DB 列（门禁 §10）
- 测试内真实网络 / 真实 LLM 调用（R7）

## 3. 包结构与依赖方向

```
models.py（异常族单点，v1+v2 共用）
   ▲
models_v2.py（纯数据，含 ConditionTree） ← conditions.py ← value_resolver.py → var_pool.py
        ▲                                        │              │                  ▲
        │                                        └── validation.py ─ catalog.py ───┘
        │                                               ▲              ▲
   migrate.py ──────────────────────────► graph_builder.py ──► state.py
        │                                       │
   rules.py / outputs_contract.py              │
                                               ▼
   nodes/*（base→var_pool→value_resolver；禁 import app.core）──► registry.py ──► ports.py
                                                                    ▲
                                                        api.py（组合根，唯一例外）
```

规则：依赖只能沿上图箭头方向；`models_v2.py` 不 import 本包任何行为模块；`ports.py` 不 import 本包任何模块。

## 4. 接口冻结清单

### 4.1 `app/workflow/models_v2.py`

```python
import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

NODE_KEY_RE: re.Pattern[str] = re.compile(r"^[a-z][a-z0-9_]*$")

class FieldType(StrEnum):
    str = "str"; int = "int"; float = "float"; bool = "bool"
    json = "json"; list = "list"; object = "object"

class FieldDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str                              # 必须匹配 NODE_KEY_RE
    type: FieldType = FieldType.str
    required: bool = True
    default: Any | None = None
    description: str = ""
    fields: list[FieldDef] | None = None  # 仅 type=object 允许非空；type=json 禁止（model_validator）

class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    strategy: Literal["full", "window"] = "full"
    window: int | None = None             # strategy=window 时必填且 >0（check_structure）

class FeaturesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    memory: MemoryConfig | None = None    # 仅 kind=chat 可非空
    streaming: bool = False               # 能力位，P6 生效
    timeout: int = 600                    # 秒，>0
    allow_private_networks: bool = True   # 取代 v1 WorkflowDefinition 顶层同名字段

class SecretRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    env: str | None = None                # env / provider 二选一必填
    provider: str | None = None           # 任何其它键（含 value）→ ValidationError

class StateVarV2(BaseModel):              # v2.1.0（spec-p8）：受限全局变量声明
    model_config = ConfigDict(extra="forbid")
    type: FieldType = FieldType.str
    default: Any | None = None
    reducer: Literal["add", "last"] = "last"   # add 仅允许 type=list（STATE_REDUCER_TYPE_MISMATCH）
    # 写入唯一端口 = assign 节点（V-19）；并行 fan-out 分支仅 add 变量可写（STATE_PARALLEL_LAST）

class ConditionOp(StrEnum):
    eq = "eq"; ne = "ne"; contains = "contains"; not_contains = "not_contains"
    gt = "gt"; ge = "ge"; lt = "lt"; le = "le"
    is_empty = "is_empty"; not_empty = "not_empty"; truthy = "truthy"
    in_ = "in"; not_in = "not_in"         # 成员名 in_（Python 关键字），YAML 值仍是 "in"

UNARY_OPS: frozenset[str] = frozenset({"is_empty", "not_empty", "truthy"})

class ConditionTree(BaseModel):
    """单点定义于 models_v2（数据）；求值在 conditions.py（行为）。"""
    model_config = ConfigDict(extra="forbid")
    op: ConditionOp
    left: Any                             # 统一值语法（§4.3）
    right: Any | None = None              # 一元 op 必须为 None（model_validator）

class EdgeV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    target: str                           # 节点 key 或字面量 "END"
    condition: ConditionTree | None = None
    label: str | None = None              # path_map 稳定键 + 画布显示；缺省 = f"{source}->{target}"

class NodeV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str                              # 必须匹配 NODE_KEY_RE
    type: str                             # 保持 str：插件类型不受枚举约束（R4）
    name: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)   # 值语法（§4.3），P2 起生效
    config: dict[str, Any] = Field(default_factory=dict)   # 节点私有静态配置
    outputs: list[FieldDef] = Field(default_factory=list)
    is_answer: bool = False               # chat Answer 出口标记（P5）

class WorkflowDefinitionV2(BaseModel):
    model_config = ConfigDict(extra="ignore")   # 顶层容忍注释性键（K1）；组件级一律 forbid
    schema_version: Literal["2"] = "2"
    workflow_id: str
    kind: Literal["chat", "task"] = "task"
    name: str = ""
    description: str = ""
    status: Literal["draft", "published", "needs_migration"] = "draft"
    entry_point: str
    version: int = 1                      # 快照版本号（store 维护，PUT 不可写）
    inputs: list[FieldDef] = Field(default_factory=list)    # 仅 task 允许非空
    outputs: list[FieldDef] = Field(default_factory=list)   # 仅 task 允许非空
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    config: dict[str, Any] = Field(default_factory=dict)    # v1 state_schema 常量迁入
    secrets: dict[str, SecretRef] = Field(default_factory=dict)
    state: dict[str, StateVarV2] = Field(default_factory=dict)   # v2.1.0：受限全局变量（V-19）
    max_cycles: int = Field(default=25, ge=1)   # v2.1.0：dispatch 回边环每环最大轮次（V-21/§4.9）
    nodes: list[NodeV2] = Field(default_factory=list)
    edges: list[EdgeV2] = Field(default_factory=list)
    ui_layout: dict[str, Any] = Field(default_factory=dict)
    # model_validator：key 唯一、nodes 非空；图级/引用校验归 validation.py

def load_definition_v2_from_yaml(path: str | Path) -> WorkflowDefinitionV2: ...
    # 只准 yaml.safe_load（S16 沿用）；schema_version != "2" → ValueError
```

### 4.2 `app/workflow/var_pool.py`（AD-V2-14）

```python
from collections.abc import Mapping
from typing import Any, TypeAlias

RESERVED_ROOTS: tuple[str, ...] = ("sys", "input", "nodes", "output", "config", "secrets", "state")
RefPath: TypeAlias = tuple[str, ...]      # 如 ("nodes", "get_token", "outputs", "response")

def channel_name_for(path: RefPath) -> tuple[str, tuple[str, ...]]:
    """RefPath -> (LangGraph channel 名, channel 内余下段)。唯一映射点：
       ("sys", k…) -> ("sys", (k,…))；("input"|"config"|"secrets"|"output", …) 同理；
       ("nodes", key, "outputs", rest…) -> (f"nodes__{key}__outputs", rest)
       ("nodes", key, "meta", rest…)    -> (f"nodes__{key}__meta", rest)
       ("state", var)                    -> (f"state__{var}", ())      # v2.1.0
       非法根 / 节点段缺失 -> InvalidRefError"""

class VarPool:
    """LangGraph state 的只读视图 + 当前节点写入收集器。
    不持有跨节点可变共享状态；fan-out 各节点池实例互不可见对方 pending。"""

    def __init__(self, state: Mapping[str, Any], *,
                 writer_key: str | None = None,
                 overlay: Mapping[str, Any] | None = None) -> None: ...
    # writer_key=None 为只读池（校验/审计/条件求值/调试）

    # --- 读 ---
    def get(self, path: RefPath) -> Any: ...              # MissingRefError（消息含路径）
    def get_or(self, path: RefPath, default: Any = None) -> Any: ...
    def has(self, path: RefPath) -> bool: ...
    def snapshot(self) -> dict[str, Any]: ...             # 审计导出（嵌套副本）

    # --- 写（收集到 pending，不落 state）---
    def set(self, field: str, value: Any) -> None: ...    # 仅 nodes.<writer_key>.outputs.<field>
    def set_meta(self, key: str, value: Any) -> None: ... # 仅 nodes.<writer_key>.meta.<key>
    def set_system(self, key: str, value: Any) -> None: ...  # 仅游标/引擎引导节点
    def set_state(self, var: str, value: Any) -> None: ...    # v2.1.0：仅 assign 节点（V-19）
    # add：value wrap 成 [value] 追加；last：覆盖。drain 交出 state__{var} channel 更新。
    def drain(self) -> dict[str, Any]: ...                # 交出 pending（channel 名 -> 值）并清空

    # --- 派生视图 ---
    def iteration_overlay(self, index: int, item: Any) -> VarPool: ...
    # 只读叠加：遮蔽 sys.iteration_index / sys.iteration_item；writer_key=None
    def scoped(self, writer_key: str) -> VarPool: ...     # 换写入身份（子流根/调试替身）
```

与 spec-p2 §3.1 的差异（§11.3 回写）：`set(node_key, field, value)` → `set(field, value)`（写入身份构造期绑定，跨节点伪造写结构上不可能）；`init_inputs / init_static` 收敛为 §4.9 `build_initial_state` 纯函数；新增 `has / drain / scoped`。

### 4.3 `app/workflow/value_resolver.py`（统一值语法）

```python
import re

REF_KEY = "ref"
TEMPLATE_RE: re.Pattern[str] = re.compile(r"\$(\$?)\{([^}]*)\}")

def resolve_value(value: Any, pool: VarPool) -> Any:
    """递归解析。叶子仅三种：
       1. dict 且 set(keys)=={ref}：pool.get(tuple(value["ref"]))（类型保真）
          —— ref 段必须全为非空 str，否则 InvalidRefError（运行期形态）
       2. str：render_template(value, pool)
       3. 其余 YAML 字面量原样；list/dict 递归其元素/值"""

def render_template(text: str, pool: VarPool) -> str:
    """${a.b.c} 插值；$${ 转义为字面 "${"；未命中 raise MissingRefError（不静默留空/留原文）。
       字符串化规则（冻结）：str 原样；int/float/bool 用 str()；
       dict/list 用 json.dumps(..., ensure_ascii=False)"""

def extract_ref_paths(value: Any) -> list[RefPath]:
    """保存期：递归收集全部引用（含模板 ${}），去重保序，供 check_refs 校验。"""

def parse_ref_string(s: str) -> RefPath:
    """点分串 "nodes.a.outputs.x" -> 段数组；空段 -> InvalidRefError。"""

def rewrite_ref_paths(value: Any, mapping: dict[str, str]) -> Any:
    """按 key 改名映射重写值内全部引用与模板路径（snippet 复制，P6）。"""
```

规则（V-01..V-03）：点分文本永不作为独立值出现，只允许在 `${}` 内；类型保真传递用 `{ref}`（模板插值会 str 化）；`{ref: [...]}` 是唯一引用对象形态，**不存在** ConstSpec / TemplateSpec / `{const: ...}`（§10 门禁）。

### 4.4 `app/workflow/conditions.py`

```python
def evaluate_condition(cond: ConditionTree, pool: VarPool) -> bool:
    """left/right 先经 resolve_value；未命中 raise MissingRefError（不静默 False）。
       一元 op（UNARY_OPS）：right 非 None → InvalidRefError。
       比较规则（冻结）：eq/ne 直接 ==/!=；gt/ge/lt/le 两边转 float（失败 InvalidRefError）；
       contains/not_contains：left 为 str 时 right 须 str；left 为 list/dict 时按 in 判定；
       in_/not_in：right 必须为 list（否则 InvalidRefError）。"""

def evaluate_condition_static(cond: ConditionTree) -> bool:
    """保存期常量折叠（left/right 全字面量时）；语义同上，遇 ref → InvalidRefError。"""
```

### 4.5 `app/workflow/validation.py`（AD-V2-16）

```python
from enum import StrEnum
from pydantic import BaseModel, Field

class Severity(StrEnum):
    error = "error"; warning = "warning"

class Phase(StrEnum):
    save = "save"; publish = "publish"; migrate = "migrate"

class ValidationIssue(BaseModel):
    code: str          # ISSUE_CODES 冻结枚举
    message: str       # 含节点 key + 完整路径 + 违例规则（中文）
    path: tuple[str, ...] | None = None   # DSL 定位，如 ("nodes", 3, "inputs", "url")
    severity: Severity = Severity.error
    phase: Phase = Phase.save

ISSUE_CODES: frozenset[str] = frozenset({
    # 结构（spec-p1）
    "NODE_KEY_INVALID", "NODE_KEY_DUP", "ENTRY_MISSING", "KIND_INPUTS_FORBIDDEN",
    "KIND_OUTPUTS_REQUIRED", "SECRET_PLAINTEXT", "SECRET_REF_AMBIGUOUS",
    "MEMORY_WINDOW_INVALID", "MEMORY_ON_TASK", "FIELDS_DEPTH_INVALID",
    "JSON_FIELDS_FORBIDDEN",
    # 引用（spec-p2 §4）
    "REF_NOT_FOUND", "REF_DEPTH_EXCEEDED", "REF_TYPE_INCOMPATIBLE",
    "REF_DOWNSTREAM", "REF_SIBLING_INVISIBLE", "REF_LOOP_SCOPE",
    "JSON_BLACKBOX_PATH", "WHILE_MAX_ITERATIONS_REQUIRED",
    "CHECK_BEFORE_FIRST_SCOPE", "LOOP_MEMBER_MISSING", "LOOP_NESTED_CROSS",
    "LOOP_EDGE_BACK_TO_LOOP", "LOOP_BODY_FANOUT",
    # 契约（spec-p2 §3.5 / §4.8）
    "PYTHON_MAIN_MISSING", "PYTHON_PARAMS_MISMATCH", "PYTHON_RETURN_KEYS",
    "NODE_INPUTS_UNKNOWN_KEY",
    # 嵌套（spec-p4）
    "NEST_CHAT_FORBIDDEN", "NEST_CYCLE", "NEST_DEPTH", "SUBWORKFLOW_NOT_FOUND",
    "MAPPING_MISSING_FIELD", "MAPPING_EXTRA_KEY",
    # 发布（spec-p5）
    "PUBLISH_OUTPUTS_INCOMPLETE", "PUBLISH_DEP_NOT_PUBLISHED", "ANSWER_OUTLET_MISSING",
    # 迁移（spec-p1 §5）
    "MIGRATION_MANUAL_LOOP", "MIGRATION_INHERIT_INPUT", "MIGRATION_PLAINTEXT_SECRET",
    # neo4j 节点（spec-p7，v2.1.0）
    "NEO4J_FUNCTION_UNKNOWN", "NEO4J_GRAPH_DB_INVALID", "NEO4J_INPUTS_MISSING",
    "NEO4J_OUTPUTS_SHAPE",
    # state / assign / merge / dispatch 环（spec-p8，v2.1.0）
    "STATE_UNDECLARED_WRITE", "STATE_REDUCER_TYPE_MISMATCH", "STATE_WRITE_OUTSIDE_ASSIGN",
    "STATE_PARALLEL_LAST", "CYCLE_NO_CONDITIONAL_EXIT", "CYCLE_UNCONDITIONAL_EXIT",
    "CYCLE_MEMBER_INVISIBLE", "MAX_CYCLES_RANGE", "MERGE_STRATEGY_UNKNOWN",
    "MERGE_OUTPUTS_SHAPE",
})

class ValidationReport(BaseModel):
    issues: list[ValidationIssue] = Field(default_factory=list)
    @property
    def ok(self) -> bool: ...                 # 无 severity=error
    def by_severity(self, s: Severity) -> list[ValidationIssue]: ...
    def to_http_422(self) -> list[dict[str, str]]: ...
    # [{"field": "/".join(path), "message": message, "code": code}]（error only）

class WorkflowMeta(BaseModel):
    """宿主侧提供的被引用流事实（引擎不查库）。"""
    workflow_id: str
    kind: str
    inputs: list[FieldDef] = []
    versions: list[int] = []
    status: str = "draft"

class ValidationContext(BaseModel):
    phase: Phase = Phase.save
    known_workflows: dict[str, WorkflowMeta] = {}   # 子流校验所需
    chat_workflow_ids: set[str] = set()             # kind 推断（P1）

def validate_definition(defn: WorkflowDefinitionV2,
                        ctx: ValidationContext) -> ValidationReport:
    """保存/发布期总入口。内部按序调用子检查器并聚合：
       1 check_structure（spec-p1）2 check_contracts（节点 inputs/AST/outputs 声明）
       3 check_refs（spec-p2 §4 七规则）4 check_nesting（spec-p4 rules）
       5 check_publish_gate（phase=publish 时）
       任一 error → PUT/Publish 422（api 层序列化 to_http_422）。"""

def check_structure(defn, ctx) -> list[ValidationIssue]: ...
def check_contracts(defn, ctx) -> list[ValidationIssue]: ...
def check_refs(defn, ctx) -> list[ValidationIssue]: ...
def check_nesting(defn, ctx) -> list[ValidationIssue]: ...
def check_publish_gate(defn, ctx) -> list[ValidationIssue]: ...
```

### 4.6 `app/workflow/catalog.py`

```python
class CatalogEntry(BaseModel):
    path: list[str]; type: str; description: str = ""

class NodeCatalog(BaseModel):
    key: str
    kind: str
    outputs: list[CatalogEntry] = []
    meta: list[CatalogEntry] = []
    scope: Literal["global", "loop_body"] = "global"
    loop_key: str | None = None

class VariableCatalog(BaseModel):
    sys: list[CatalogEntry]        # 含 iteration_index/iteration_item（loop 内）
    input: list[CatalogEntry]
    config: list[CatalogEntry]
    state: list[CatalogEntry]      # v2.1.0：受限全局变量（含 reducer 标注）
    nodes: dict[str, NodeCatalog]

def build_catalog(defn: WorkflowDefinitionV2) -> VariableCatalog: ...
```

### 4.7 `app/workflow/nodes/base.py`（BaseNode v2）

```python
class BaseNode(ABC):
    key: str
    node_type: str
    config: dict[str, Any]
    outputs: list[FieldDef]

    def __init__(self, key: str, node_type: str, config: dict[str, Any],
                 outputs: list[FieldDef] | None = None,
                 deps: NodeDeps | None = None) -> None: ...

    @abstractmethod
    def validate_config(self) -> None: ...
    """v1 返回 bool —— v2 改为 raise（WorkflowValidationError；§11 破坏性变更）。
       同时校验 outputs 契约静态部分（python AST 等）。"""

    @abstractmethod
    def execute(self, pool: VarPool) -> dict[str, Any]: ...
    """v2 执行单元：输入 = 池（含本节点 writer 身份）；返回 = outputs 字典（key ⊆ 契约）。
       节点内不得直接读 LangGraph state / 触碰 channels / 持有跨 run 可变实例状态。"""

    def build_runnable(self) -> Runnable:
        """唯一模板（冻结）：
        def _fn(state: dict) -> dict:
            pool = VarPool(state, writer_key=self.key)
            out = self.execute(pool)                  # 异常上抛（registry 捕获 → failed run）
            _validate_outputs_contract(self, out)    # ContractMismatchError（多/缺/类型）
            for k, v in out.items():
                pool.set(k, v)
            pool.set_meta("finished_at", _utcnow_iso())
            return pool.drain()
        return RunnableLambda(_fn)"""

def _validate_outputs_contract(node: BaseNode, out: dict) -> None:
    """单点实现：空契约豁免；str/int/float/bool 严格；list/dict/json 宽松（只验 key 存在）；
    object 验已声明子键。违例 → ContractMismatchError（消息列出多/缺哪些 key）。"""
```

**v2.1.0 唯一例外（spec-p8）**：`AssignNodeV2` **覆写** `build_runnable`（写 state 不走
outputs dict 模板：execute 内经 `pool.set_state(var, value)` 收集，drain 交出
`state__{var}` channel 更新；outputs 契约恒为空）。其余节点类型一律沿用唯一模板。

线程安全（V-15）：fan-out 并发依赖 LangGraph 线程执行器；节点不得持有跨 run 可变实例属性（v1 `LLMNode.messages` 实例缓存为典型违例，llm v2 改造中删除）。

### 4.8 各节点类型契约（config 模型定义在各节点模块，`extra="forbid"`）

| 类型 | inputs keys（值语法） | config 模型（v2 字段） | 默认 outputs |
| --- | --- | --- | --- |
| llm | `system_prompt`、`user_prompt`（模板/引用）；可选 `messages: [{role, content}]`（显式逃生舱） | `LLMConfigV2`：llm_type/model_name/base_url(+env)/api_key_env/temperature/max_tokens/top_p/max_retries/retry_base_delay/extra_params/provider_ref（去 system_prompt，迁 inputs） | `response: str`、`model: str`、`tokens: object{in,out,total}` |
| http | `url/method/headers/body/params/query`（全部值语法） | `HTTPConfigV2`：timeout/max_retries/retry_base_delay/retry_on_status/mock_enabled/mock_responses/verify_ssl（去 url/method/body_template/response_path，全迁 inputs） | `status_code: int`、`url: str`、`response: json`（默认黑盒；可改 object+fields） |
| python | 形参名 = inputs key（`def main(**形参)`，AST 强校验） | `PythonConfigV2`：code/sandboxed（去 entry/state_keys/inputs dot-path） | 必须显式声明（缺失 → error） |
| react | 同 llm + `tools`（list，值语法） | `ReactConfigV2`：max_iterations/tool 配置 | `result: str`、`messages: list` |
| loop | —（见 LoopConfig） | `LoopConfig`（nodes/loop_node.py） | `collected: list` |
| subworkflow | —（映射在 config） | `SubWorkflowNodeConfigV2`（spec-p4 §3，微调见 §11.3） | 子流 outputs 契约（P4 自动同步） |
| neo4j（v2.1.0） | `graph_db_name`、`event_name`（值语法，任意形态）+ 可选 `current_node`（v2.1.1，supervision 游标，推荐 `{ref: [state, current_node]}`） | `Neo4jNodeConfigV2`：`graph_db: Literal["neo4j"]`、`function: Literal["plan_supervision", "plan_simple"]` | 恰一个 `json_str: str` |
| assign（v2.1.0） | —（写入项在 config.values，统一值语法） | `AssignNodeConfigV2`：`values: dict[str, Any]`（key=state 变量名） | 无（覆写 build_runnable，见 §4.7） |
| merge（v2.1.0） | 任意键（值语法；未执行侧容忍 → None，V-20） | `MergeNodeConfigV2`：`strategy: Literal["first_non_null"]` | 恰一个字段 |

```python
# app/workflow/nodes/loop_node.py
class LoopConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: Any | None = None                # 值语法（list）；items/while 二选一必填
    while_: ConditionTree | None = Field(default=None, alias="while")
    body: list[str]                         # 显式成员，非空不重复
    max_iterations: int = Field(default=100, ge=1)
    exit_when: ConditionTree | None = None
    check_before_first: bool = False
    parallel: bool = False
    max_concurrency: int = Field(default=5, ge=1)
    raise_on_max: bool = False
```

llm 消息构造（V-13，冻结）：默认 `messages = [SystemMessage(system_prompt), HumanMessage(user_prompt)]`，二者均先 resolve_value；**不隐式读任何全局 messages / sys.history**；声明 `inputs.messages` 时按声明顺序构造并覆盖默认两条。

### 4.9 `app/workflow/graph_builder.py`（v2 编译）

```python
class BuildResult(NamedTuple):
    compiled_graph: Any                     # langgraph CompiledStateGraph
    nodes_map: dict[str, BaseNode]
    loop_cursors: dict[str, str]            # loop key -> f"{key}.__cursor__"

class GraphBuilder:
    def __init__(self, *, no_match_policy: Literal["raise", "default"] = "raise",
                 deps: NodeDeps | None = None) -> None: ...

    def build_graph(self, defn: WorkflowDefinitionV2, *,
                    default_edges: dict[str, str] | None = None) -> BuildResult: ...
    # 步骤（顺序冻结）：
    #  1 create_v2_state(defn)（§4.10）
    #  2 环结构校验（v2.1.0 扩展）：loop 结构（body 成员存在 / 无交叉包含 / loop 不被
    #    条件边回流）+ dispatch 回边环（含条件出边可离环 CYCLE_NO_CONDITIONAL_EXIT /
    #    无条件出边禁止离环 CYCLE_UNCONDITIONAL_EXIT / 环引用规则 V-22 / max_cycles 范围）
    #  3 add_node：业务节点（BaseNode.build_runnable；assign 为覆写例外）+ 每个 loop 追加 f"{key}.__cursor__"
    #  4 连边：条件出边 router_fn 按 EdgeV2 顺序 evaluate_condition，首个命中即走；
    #    全不命中 → no_match_policy（raise=ConditionNotMatchedError / default_edges[source]）；
    #    同 source 混合普通边+条件边 → ValueError（沿用 v1）；多无条件出边 = fan-out（原生并行）
    #  5 loop 编译（AD-V2-15，见 §6 V-16）；dispatch 环 = 普通边直接成环（AD-V2-15 扩展，V-21）
    #  6 recursion_limit 计算

    def recursion_limit(self, defn: WorkflowDefinitionV2) -> int:
        """= 25 + Σ over loops( max_iterations × (len(body) + 1) )
               + Σ over dispatch_cycles( max_cycles × (环内节点数 + 1) )（冻结公式，v2.1.0 扩展）。
           registry 执行时以本值注入 config（LangGraph 默认 25 会误杀多轮 loop）。"""

def build_initial_state(defn: WorkflowDefinitionV2, payload: dict[str, Any],
                        *, secrets_env: Mapping[str, str]) -> dict[str, Any]:
    """run 引导纯函数（取代 VarPool.init_inputs/init_static）：
       input = 契约校验+默认值填充后的 payload；config = defn.config；
       secrets = {k: env/解析值}；sys = {trace_id, run_id, started_at}；
       state = {var: default}（v2.1.0，dispatch 环跨轮变量首轮安全的唯一保证）；
       output = {}；nodes__* = {}。作为 astream/invoke 的 input。"""
```

### 4.10 `app/workflow/state.py`

```python
def create_v2_state(defn: WorkflowDefinitionV2) -> type[BaseModel]:
    """v2 state 模型：
       顶层 LastValue channels：sys / input / config / secrets / output / state__{var}
         （v2.1.0：state 变量各占一 channel；reducer=add → Annotated[list, operator.add]（单元素追加），
           reducer=last → LastValue）
       每节点：nodes__{key}__outputs: dict = {}、nodes__{key}__meta: dict = {}
       loop 节点：collected 覆盖为 Annotated[list, operator.add]（每轮 append 一项）
       并行 loop 的 body 节点：nodes__{bk}__outputs 覆盖为 Annotated[list, operator.add]
         （每 Send 实例 append {"iteration_index", "outputs"}，finalize 按 index 排序
           收进 collected —— EXP-SEND 验证点）
       ConfigDict(extra="forbid")：channel 集合构造期冻结（EXP-G8 沿用）"""
```

v1 `StateModelFactory.create_state_model` 切换日随 v1 引擎一并退役（P6 清理，测试删除前确认零引用）。

### 4.11 `app/workflow/registry.py`（v2 执行链）

```python
@dataclass(frozen=True)
class RunResult:                             # v1 形态 + 两列
    workflow_id: str; run_id: str; output: dict[str, Any]
    execution_logs: list[ExecutionLog]
    started_at: datetime; finished_at: datetime
    status: Literal["success", "failed"] = "success"
    error_message: str | None = None
    workflow_version: int = 1               # 新
    root_run_id: str = ""                   # 新（自身为根时 = run_id）
    @property
    def duration_ms(self) -> float: ...

class WorkflowRegistry:
    def __init__(self, *, no_match_policy: Literal["raise", "default"] = "raise",
                 deps: NodeDeps | None = None,
                 max_nesting_depth: int = 3,
                 recorder: RunRecorder | None = None) -> None: ...
    # recorder=None → no-op（CLI 路径不受影响）

    def register_workflow(self, defn: WorkflowDefinitionV2, *,
                          default_edges: dict[str, str] | None = None) -> str: ...
    def delete_workflow(self, workflow_id: str) -> bool: ...
    def get_workflow(self, workflow_id: str, *, version: int | None = None) -> Any: ...
    def has_workflow(self, workflow_id: str) -> bool: ...
    def list_workflows(self) -> list[str]: ...

    def execute_workflow(self, workflow_id: str, payload: dict[str, Any], *,
                         version: int | None = None,
                         run_ctx: RunContext | None = None) -> RunResult: ...
    # v2 执行序（冻结）：
    #  1 解析定义（version 钉选，缓存 key=(id, version)）
    #  2 build_initial_state
    #  3 recorder.start_run(run_ctx or 新根 RunContext)
    #  4 compiled.invoke(input, config={"recursion_limit": builder.recursion_limit(defn),
    #                                    "callbacks": deps.callbacks…})
    #  5 校验 output vs outputs 契约（outputs_contract.validate_outputs）
    #  6 recorder.finish_run；返回 RunResult
    # 执行不再持 per-workflow RLock（TC-P3-07；锁仅保护 registry dict）

    def _run_nested(self, workflow_id: str, payload: dict[str, Any], *,
                    version: int | None,
                    parent: RunContext) -> dict[str, Any]: ...
    # 子流路径：生成独立 run_id，parent_run_id/parent_node_key/root_run_id 透传；
    # 废弃 _merge_inner_logs 前缀拍平（P3）
```

### 4.12 `app/workflow/ports.py`（扩展；不 import 本包任何模块）

```python
from typing import Any, Callable, Protocol

# ---- v1 三个 Callable 别名保留（不破坏既有注入）----
ChatModelFactory = Callable[[str, dict[str, Any]], Any]
WorkflowRunner = Callable[[str, dict[str, Any], str], dict[str, Any]]
ToolResolver = Callable[[list[str] | None, list[str] | None], list[Any]]

# ---- v2 Protocol / 数据类 ----
class RunRecorder(Protocol):
    """引擎层审计端口。宿主注入 DB 实现；引擎不得 import app.core/app.models。"""
    def start_run(self, ctx: RunContext) -> None: ...
    def finish_run(self, run_id: str, result: RunResult) -> None: ...
    def start_node(self, run_id: str, node_key: str, node_type: str,
                   inputs: dict) -> None: ...
    def finish_node(self, run_id: str, node_key: str, outputs: dict | None,
                    error: str | None, meta: NodeMeta) -> None: ...

class EventSink(Protocol):
    """SSE 事件端口（P6）。"""
    def emit(self, event: RunEvent) -> None: ...

class NodeDeps:
    """节点依赖包（组合根一次性注入，取代 v1 工厂散落 kwargs）。"""
    def __init__(self, *,
                 chat_model_factory: ChatModelFactory | None = None,
                 workflow_runner: WorkflowRunner | None = None,
                 tool_resolver: ToolResolver | None = None,
                 recorder: RunRecorder | None = None,
                 event_sink: EventSink | None = None,
                 callbacks: list[Any] | None = None,
                 neo4j: "Neo4jQueryPort | None" = None) -> None: ...   # v2.1.0（spec-p7）

class Neo4jQueryPort(Protocol):        # v2.1.0（spec-p7）；v2.1.1 增 current_node 形参（§13）
    """图数据库查询端口。引擎只依赖此协议；实现 = app/utils/neo4j_helper.py（宿主注入）。"""
    def run(self, *, graph_db: str, function: str,
            graph_db_name: str, event_name: str,
            current_node: str | None = None) -> str: ...
    # function: plan_supervision（当前节点+直连节点子图）/ plan_simple（完整 DAG）
    # 返回 DAG 的 json_str 序列化；function 非法保存期已拦截（NEO4J_FUNCTION_UNKNOWN）
    # current_node：supervision 游标（可选输入键经节点透传；helper 侧
    #   target = current_node or event_name，对齐 v1 `state.step or event_name`；
    #   plan_simple 忽略；next-node 查询失败回退完整 DAG——均冻结于 spec-p7 §6）
```

`RunContext` / `NodeMeta`（dataclass，冻结自 spec-p3 §3，仅补默认值）：

```python
@dataclass
class RunContext:
    run_id: str
    workflow_id: str
    workflow_version: int = 1
    kind: str = "task"                   # chat | task
    mode: str = "release"                # debug | release | single_node
    trigger: str = "api"                 # api | chat | subworkflow
    root_run_id: str = ""                # 自身为根时 = run_id
    parent_run_id: str | None = None
    parent_node_key: str | None = None
    session_id: str | None = None
    trace_id: str = ""
    definition_snapshot: str = ""        # 本次运行的完整 YAML
    created_by: str | None = None

@dataclass
class NodeMeta:
    attempt: int = 1
    iteration_index: int | None = None
    sub_run_id: str | None = None       # subworkflow 节点 -> 子 run
    span_id: str | None = None
    tokens: dict[str, int] | None = None

@dataclass
class RunEvent:                          # P6 EventSink 载荷
    type: str                            # node_started | node_finished | run_finished
    run_id: str = ""
    node_key: str | None = None
    node_type: str | None = None
    outputs: dict | None = None
    iteration_index: int | None = None
    duration_ms: float | None = None
    status: str | None = None
```

### 4.13 `app/workflow/migrate.py`

```python
class MigrationReport(BaseModel):
    issues: list[ValidationIssue] = Field(default_factory=list)
    # 复用 §4.5 ValidationIssue（code 用 MIGRATION_* 前缀；
    #   error = 无法自动转换（明文密钥 / inherit_input / 引用悬空）
    #   warning = 自动转换需人工复核（manual_loop / kind 推断 / 版本固化））

def migrate_v1_to_v2(v1: WorkflowDefinition, *,
                     chat_workflow_ids: set[str] | None = None
                     ) -> tuple[WorkflowDefinitionV2, MigrationReport]:
    """v1 -> v2 加载期升级。纯函数，不碰 IO。规则（编号 M1..M14，详见 spec-p1 §5 / spec-p2 TC-P2-08 /
    spec-p4 TC-P4-05，此处冻结总表）：
       M1  nodes[].name -> nodes[].key（同步改写 edges 与值内引用）
       M2  state_schema 无 default 的字段 -> inputs（type 映射：str/int/float/bool/list 不变，dict->json）
       M3  state_schema 有 default 的常量 -> config
       M4  密钥类 state_schema 明文 default -> errors（MIGRATION_PLAINTEXT_SECRET，不进 v2 secrets）
       M5  llm config.system_prompt -> inputs.system_prompt
       M6  http body_template 裸 {var} -> inputs.body 为 ${var} 模板
       M7  {node}_result.x 引用 -> {ref: [nodes, node, outputs, x]}
       M8  边 condition "path == 'lit'" -> ConditionTree（无操作数 -> truthy）
       M9  v1 手工循环（python 游标 + 条件回边）-> 不改写，但分级（v2.1.0 升级）：
           环内 python 写 state_schema 字段（累积语义在 v2 静默破损）-> error 级
             MIGRATION_MANUAL_LOOP（人工改写为 state + assign + dispatch 回边形态）；
           纯游标判断、无累积写入 -> warning 级 MIGRATION_MANUAL_LOOP + 改写建议文案
           （v2 下回边本来就合法，dispatch 形态见 V-21/V-22）
       M10 inherit_input: true -> error（MIGRATION_INHERIT_INPUT）
       M11 input_map 合法键 -> inputs_mapping（值按 M6/M7 规则改写）
       M12 顶层 allow_private_networks -> features.allow_private_networks
       M13 kind 推断：workflow_id ∈ chat_workflow_ids -> chat + warning，否则 task
       M14 python inputs dot-path -> 值语法 {ref}；state_keys 通道删除（其映射字段进 outputs 声明）
    """
```

### 4.14 `app/workflow/rules.py`（spec-p4 §3，保持冻结）

```python
MAX_DEPTH = 3   # 默认值；深度是程序级配置，由宿主从全局配置（app/core/config，
                # 如 WORKFLOW_SUBWORKFLOW_MAX_DEPTH）读取后经参数传入 check_depth，
                # 引擎不自读任何配置；不在 DSL / 节点 config 暴露

def check_nesting_kind(parent_kind: str, child_kind: str) -> None: ...
    # child_kind == "chat" -> WorkflowRuleError（任何父类型禁嵌 chat）

def check_cycle(references: dict[str, set[str]]) -> list[str]: ...
def check_depth(references: dict[str, set[str]], max_depth: int) -> list[str]: ...
def validate_inputs_mapping(mapping: dict[str, Any],
                            child_inputs: list[FieldDef]) -> list[str]: ...
    # 值内引用经 extract_ref_paths 收集后走 check_refs 同一套规则
```

### 4.15 `app/workflow/outputs_contract.py`（spec-p5 §3；运行期入参/出参契约校验，返回 FieldError——区别于保存期 ValidationIssue）

```python
class FieldError(BaseModel):
    field: str
    message: str
    code: str = "FIELD_INVALID"

def validate_inputs(defn: WorkflowDefinitionV2, payload: dict) -> list[FieldError]: ...
    """task 执行前入参契约校验（key/type/required/default 填充）。"""

def validate_outputs(defn: WorkflowDefinitionV2, output: dict) -> list[FieldError]: ...
    """task 结束出参契约校验；缺失/多余/类型不符均报错。"""

def extract_answer(defn: WorkflowDefinitionV2, pool_snapshot: dict) -> str: ...
    """chat 回复出口（优先级）：
    1 outputs 契约含 answer 字段 -> output.answer
    2 is_answer: true 的 LLM/react 节点（多个取最后执行者）-> 该节点 response
    3 都无 -> ValueError（保存期 ANSWER_OUTLET_MISSING 已拦截，运行期兜底）"""
```

### 4.16 `app/workflow/api.py`（端点变更）

| 端点 | 变更 |
| --- | --- |
| `GET /workflows` | 列表项增 `kind/name/status/version` |
| `GET /workflows/{id}` | 响应增 v2 字段（`schema_version: 2` + `kind` 等）；`needs_migration` 流返回 v1 详情 + 迁移报告摘要（含逐项 error/warning 文案，便于修复） |
| `PUT /workflows/{id}` | body 一律 v2 schema（`schema_version: 2`）；校验链 = `validate_definition`（AD-V2-16），error 硬 422（`ValidationReport.to_http_422`）；保存成功即生成新版本快照（spec-p1 原文维持） |
| `POST /workflows/{id}/tasks` | 新（P5）：body = inputs 对象 → `{outputs, run_id, workflow_version, duration_ms}`；422 字段级；kind=chat → 409 |
| `POST /workflows/{id}/publish` | 新（P5）：`{version, published_at, no_change?}`；422 门禁清单 |
| `GET /workflows/{id}/versions` | 新（P5）：快照列表（version/kind/created_at/comment，倒序分页） |
| `GET /workflows/{id}/catalog` | 新（P2）：`VariableCatalog` |
| `POST /workflows/{id}/execute` | 分流（P5）：task 内部转发 /tasks + Deprecation header；chat → 409；一个周期后移除 |
| `GET /workflows/{id}/runs?root_run_id=` | 新（P3）：run 树；详情含 `nodes[].sub_run_id` |
| `GET /runs?session_id=` | 新（P3）：**全局端点**，跨 workflow 查会话数据流（按 session 聚合 run 树） |
| `DELETE /workflows/{id}` | 被引用 → 409 + 影响面（P4） |
| `POST /workflows/{id}/nodes/{key}/debug` | P6 候选（立项时再冻结） |

### 4.17 `app/workflow/store.py` / DB 模型（Alembic）

```
workflow_definition 加列（P1）：
  schema_version VARCHAR(8)  NOT NULL DEFAULT '1'
  kind           VARCHAR(8)  NOT NULL DEFAULT 'task'
  name           VARCHAR(128) NOT NULL DEFAULT ''
  status         VARCHAR(16) NOT NULL DEFAULT 'draft'
  inputs         JSON NOT NULL DEFAULT '[]'
  outputs        JSON NOT NULL DEFAULT '[]'
（body YAML 仍是磁盘同步真源，列用于查询与钉选）

新表 workflow_version（P1，预埋 P4/P5）：
  workflow_id VARCHAR(64) NOT NULL 索引
  version     INT NOT NULL
  body_hash   VARCHAR(64) NOT NULL
  body        TEXT NOT NULL
  created_at TIMESTAMPTZ / created_by VARCHAR NULL / comment VARCHAR(512) NULL
  UNIQUE (workflow_id, version)        -- 不可变：无 UPDATE 路径

新表 workflow_reference（P4）：
  id PK autoincrement
  workflow_id VARCHAR(64) NOT NULL 索引（父流）
  referenced_id VARCHAR(64) NOT NULL
  referenced_version INT NOT NULL
  node_key VARCHAR(128) NOT NULL
  UNIQUE (workflow_id, referenced_id, node_key)

workflow_run 加列（P3）：
  root_run_id VARCHAR NULL 索引（回填：存量行 root_run_id = run_id）
  parent_run_id VARCHAR NULL / parent_node_key VARCHAR(128) NULL
  session_id VARCHAR NULL 索引 / trace_id VARCHAR NULL
  workflow_version INT NOT NULL DEFAULT 1
  kind VARCHAR(8) NOT NULL DEFAULT 'task'
  mode VARCHAR(16) NOT NULL DEFAULT 'release'
  trigger VARCHAR(16) NOT NULL DEFAULT 'api'
  definition_snapshot TEXT NULL

新表 workflow_node_run（P3）：
  id PK autoincrement
  run_id VARCHAR NOT NULL 索引 FK workflow_run.run_id CASCADE
  node_key VARCHAR(128) / node_type VARCHAR(64)
  attempt INT NOT NULL DEFAULT 1 / iteration_index INT NULL / sub_run_id VARCHAR NULL 索引
  status VARCHAR(16) / inputs JSON（脱敏+截断 500/键）/ outputs JSON（截断 10000）
  error TEXT NULL / span_id VARCHAR NULL
  started_at / finished_at TIMESTAMPTZ / duration_ms FLOAT / tokens JSON NULL
```

store 行为修复（P1，冻结）：`_asset_to_definition` 改为 **body YAML 反序列化优先**，缺失 body 时回退表字段拼装 + 结构化日志 `workflow_body_missing`（修复 state_schema/ui_layout/operator_logs 回读丢失）。

## 5. 异常族契约（单点定义于 `app/workflow/models.py`，v1+v2 共用）

```python
class WorkflowEngineError(Exception): ...        # v1 根类，名字不变（§1.3）
# ---- v1 叶子保留 ----
ConfigError / WorkflowNotFoundError / ConditionNotMatchedError
LLMNodeError / HTTPNodeError / PythonNodeError
WorkflowValidationError / NestedWorkflowError
# ---- v2 新增叶子（均挂 WorkflowEngineError）----
class MissingRefError(WorkflowEngineError): ...       # 运行期引用未命中（替代 resolve_dot_path 静默 None）
class InvalidRefError(WorkflowEngineError): ...       # 引用形态非法（保存期由 ValidationIssue 呈现，
                                                      # 本类用于运行期形态错误 / 校验器内部）
class WriteOutOfScopeError(WorkflowEngineError): ...  # 只读池写入 / 越界写
class ContractMismatchError(WorkflowEngineError): ... # 运行期返回值与 outputs 契约不符
class LoopLimitExceededError(WorkflowEngineError): ...  # max_iterations 且 raise_on_max=true
class WorkflowRuleError(WorkflowEngineError): ...     # 嵌套规则（禁嵌 chat），spec-p4
```

场景→异常映射（pytest.raises 按此断言；v1 行全部沿用）：

| 场景 | 异常 | 时机/HTTP |
| --- | --- | --- |
| 引用未命中（get / 模板 / 条件左值） | `MissingRefError` | 执行期 → 500（run status=failed） |
| 保存期校验失败（结构/引用/嵌套/发布门禁） | `ValidationReport`（含 error 级 issue）→ api 层 422（**不抛**） | 保存期 |
| 定义内引用形态非法（ref 段非 str 等） | `InvalidRefError` | 运行期兜底 |
| 节点返回 key ⊄ outputs 契约 / 类型不符 | `ContractMismatchError` | 执行期 → 500（run failed） |
| 只读池调 set / 写顶层键 | `WriteOutOfScopeError` | 执行期（编程错误） |
| while 缺 max_iterations / json 黑盒子路径 | `ValidationIssue`（WHILE_MAX_ITERATIONS_REQUIRED / JSON_BLACKBOX_PATH） | 保存期 422 |
| max_iterations 命中且 raise_on_max | `LoopLimitExceededError` | 执行期 |
| task 出参契约不符 | `validate_outputs` → run status=failed + 明确错误 | 执行期（P5） |
| 子流禁嵌 chat / 环 / 超深 | 保存期 `ValidationIssue`；运行期 `WorkflowRuleError`/`NestedWorkflowError` 双检（P4） | 422 / 500 |
| v1 场景（ConfigError/LLMNodeError/HTTPNodeError/PythonNodeError/WorkflowNotFoundError/ConditionNotMatchedError） | 沿用 v1 映射表 | 不变 |

## 6. 行为语义契约

### 6.1 v1 S 条目处置（仅列本契约有证据的条目）

| v1 语义 | 处置 |
| --- | --- |
| S4 双写（`{node}_result` + flat） | **作废**：v2 只写 `nodes__{key}__outputs` 私有 channel |
| S11 ContextVar token 配对 | **保留**（`_RUN_STACK`、`_RUN_COLLECTOR` 纪律沿用） |
| S12 execution_history 仅留最后一次 run | **保留至 P2**，P3 后由 `workflow_node_run` 取代（JSON 列一个周期后清理） |
| S16 仅 `yaml.safe_load` | **保留** |
| S21 `synthesize_run_input`（字符串 input→messages） | **作废**：task=payload→`input.*`；chat=query + `sys.history*`（P5 分流） |
| S22 沙箱（AST 白名单/rlimits/子进程） | **保留**（v2 python 节点沿用 `sandbox.py`） |
| S23 运行栈 + 嵌套守卫 | **保留**，环/深度检查**前移保存期**（P4，运行期双检） |
| 其余 S1..S24 | **P1 开工前逐条复核**（任务 TC-P0-A，产出补遗表附本节后；未复核前默认保留） |

### 6.2 v2 新增语义（V 系列，冻结）

- **V-01 值语法三叶**：`{ref: [...]}` / 字符串模板（`${}` 插值、`$${` 转义）/ YAML 字面量；点分文本只允许出现在 `${}` 内。
- **V-02 类型保真**：ref 取值原样传递；模板插值 str 化（dict/list 用 json.dumps）。
- **V-03 唯一校验管线**：所有值（含 inputs_mapping、prompt、条件左右值、loop items）经 `extract_ref_paths` → 同一 `check_refs`。
- **V-04 secrets 只引用**：YAML/DB 中仅 `SecretRef{env|provider}`；解析在 `build_initial_state`（宿主注入 `secrets_env`）。
- **V-05 契约深度规则**：引用深度 ≤ 声明 `fields` 深度；`type: json` 黑盒禁子路径引用（拆字段过 python 节点）。
- **V-06 写入守卫**：节点只能写 `nodes.<key>.outputs.*` 与 `meta.*`；`sys.*` 仅游标/引导节点。
- **V-07 fan-out**：同一 source 多条无条件出边 = 原生并行；**兄弟分支互不可见**（无拓扑序即不可引用）；join 节点等全部分支完成。
- **V-08 loop 作用域**：body 节点 outputs 仅 body 内可见；body 外唯一可见 `nodes.<loop>.outputs.collected`（投影过 python 节点）。
- **V-09 do-while**：`exit_when` / `while` 仅在**首轮 body 完成后**求值；`check_before_first: true` 时只允许引用 body 外变量（保存期强制）。
- **V-10 while 安全阀**：while 模式 `max_iterations` 保存期必填；命中记 `loop_max_iterations_hit` warning 后正常退出，`raise_on_max` 才抛错。
- **V-11 collected 结构**：`[{iteration_index: int, outputs: {<body_key>: {...}}}, ...]`，并行模式按 index 排序（与完成顺序无关）。
- **V-12 memory 显式引用**：chat 历史以只读 `sys.history`（list）/ `sys.history_text`（str）暴露；prompt 未显式 `${sys.history_text}` 则不注入（无任何隐式合并）。
- **V-13 llm 消息构造**：`[SystemMessage(system_prompt), HumanMessage(user_prompt)]`；`inputs.messages` 声明即覆盖；不读全局 messages。
- **V-14 节点无状态**：task 连续两次执行，第二次 VarPool 不含第一次任何输出（纯函数语义，TC-P5-06 防回归）。
- **V-15 线程安全**：fan-out 依赖 LangGraph 线程执行器；节点禁跨 run 可变实例属性。
- **V-16 loop 编译**（AD-V2-15）：`{key}.__cursor__` 节点（私有 channel `{index, items}`）+ body 末节点回边成环 + cursor 条件路由 `{continue: body[0], exit: 唯一下游}`；每轮 cursor 经 `set_system("iteration_index"/"iteration_item")` 注入并 append 一项 collected；并行模式 cursor 改为 `dispatch() -> [Send(body[0], {"__iteration__": {index, item}})]`，body channel 为 add-reducer，finalize 排序（EXP-SEND 验证）。
- **V-17 版本不可变**：run 执行钉 `(workflow_id, version)` 快照，后续编辑不影响旧 run 重放。
- **V-18 审计容错**：recorder 写库失败不中断业务 run（结构化日志告警 + best-effort）。
- **V-19 state 写入**（v2.1.0，spec-p8）：state 仅经 assign 节点的 `config.values` 写入
  （`VarPool.set_state` → pending → drain 交出 `state__{var}` channel 更新）；
  `add` = 写入值 wrap 成单元素追加（仅 type=list），`last` = 覆盖；fan-out 并行分支仅
  `add` 变量可被并行写（`STATE_PARALLEL_LAST`）。assign 覆写 build_runnable（§4.7 唯一例外）。
- **V-20 merge 缺省容忍**（v2.1.0，spec-p8）：merge 节点 inputs 引用「本轮未执行的节点」
  （条件分支另一侧）时解析为 None 而**不抛 MissingRefError**；该容忍仅限 merge 节点，
  其他节点同场景仍抛（防止吞掉真实引用错误）。保存期校验不受影响。
- **V-21 dispatch 环重入**（v2.1.0，spec-p8，AD-V2-15 扩展）：显式回边构成父图环（loop 的
  调度器表层形态，编译产物同为父图环）；环内节点每轮重跑、outputs 覆盖（LastValue）；
  轮次记 `workflow_node_run.iteration_index`；跨轮保留数据仅经 state（reducer）；
  顶层 `max_cycles`（默认 25）为每环轮次上限，超限 run 置 failed（错误信息含环成员）；
  环内节点**无条件出边禁止离环**（`CYCLE_UNCONDITIONAL_EXIT`），退出路径必须是条件出边。
- **V-22 环引用规则**（v2.1.0，spec-p8）：① 环成员间引用仅允许**同轮拓扑序在前**
  （`REF_DOWNSTREAM` 按环的单轮展开序判定）；② 跨轮上下文一律走 state（`default`
  兜首轮安全）；③ 环外引用仅允许 **exit 节点**（拥有离环条件出边的节点）的末轮
  outputs + state，其余环成员 → `CYCLE_MEMBER_INVISIBLE`（exit 节点角色等价于
  loop 节点的 `collected`：环对外的结论门面）。

## 7. 探索先行规则（R-EXP）

编码前必须在 `docs/workflow-reimpl-plan/spec/api-exploration-1x.md` 体系内关闭：

| EXP | 内容 | 阻塞 |
| --- | --- | --- |
| **EXP-SEND** | `Send`/map-reduce 与 checkpointer 重放、add-reducer channel 并发累积、NodeMeta.iteration_index 注入、条件路由组合边界实测 | TC-P2-12（并行 loop） |
| **EXP-LOOPCYCLE** | 图环 + conditional edges + `recursion_limit` 注入 + checkpoint 断点恢复实测（含 §4.9 公式验证） | TC-P2-09（loop 串行） |
| **EXP-VARCHAN** | pydantic 动态 state + `nodes__{key}__outputs` channel 并发写（两节点同 superstep 写不同 channel）+ extra="forbid" 行为复核 | TC-P2-03 |
| **EXP-CALLBACK** | langchain 1.x `.invoke(messages, config={"callbacks": [...]})` 传播 + span_id/usage 提取 | TC-P3-05 |

降级预案（冻结）：EXP-SEND 不通过 → for-each 并行编译为串行 map（`parallel: true` 保存期 warning），其余语义不变。

## 8. 红线（R1..R10 沿用 v1，v2 追加）

- **R11** 值取用唯一入口：`resolve_value` / `render_template`；节点内出现 `str.format` / `.replace("{` / 手写 dot-path 解析 → 打回。
- **R12** 校验唯一入口：`validate_definition`；api 层不得散落各处自拼校验。
- **R13** 异常族单点：v2 新异常只准在 `models.py` 定义；spec 文档引用 `WorkflowError` 视为笔误。
- **R14** 并发正确性：任何「共享可变对象跨节点传递」的实现（而非 channel 更新）→ 打回（AD-V2-14 的动机）。

## 9. 适配决策

- **v1 AD-01..12**：全部保留，其中 AD-08（测试布局）、AD-02（组合根例外）在 v2 原样适用。
- **AD-V2-13..16**：见 §0。
- **AD-V2-17 模型容差**：`WorkflowDefinitionV2` 顶层 `extra="ignore"`（K1），所有组件模型 `extra="forbid"`（抓拼写错）。
- **AD-V2-18 异常命名**：不重命名 v1 根类（`WorkflowEngineError`）；spec 中 `WorkflowError` 一律按此读。
- **AD-V2-19 NodeDeps 收敛**：v1 工厂散落 kwargs（chat_model_factory 等）收敛为单一依赖包注入。
- **AD-V2-20 存量整改窗口**：切换日批量迁移报告含 error 的流以 `status=needs_migration` 隔离（列表可见、不可执行、不可发布），人工修复后重新 PUT 保存；校验不降级、不给明文密钥等 error 项发豁免开关。整改窗口由隔离状态提供，而非校验放宽。

## 10. 机器门禁（P1+P2 合并里程碑切换后全绿；`rg` 均指 ripgrep）

```bash
rg -n "inherit_input" app/                                     # 0 命中（P4 后）
rg -n "ConstSpec|TemplateSpec|\{ *const:" app/                 # 0 命中
rg -n "resolve_dot_path" app/workflow/                         # 0 命中（P2 后，v1 助手退役）
rg -n "_PLACEHOLDER_PATTERN" app/workflow/                     # 0 命中（regex 只活在 value_resolver）
rg -n 'state\[.messages.\]|\.get\("messages"\)' app/workflow/nodes/  # 0 命中（llm 不读全局）
rg -n "dual_write|state_keys" app/workflow/                    # 0 命中（P2 后）
rg -n "_result\b" app/workflow/ --glob '!**/migrate.py'        # 0 命中（魔法键消失；migrate 白名单）
rg -n "from app\.core|import app\.core" app/workflow/ --glob '!api.py'   # 0 命中
rg -n "yaml\.load\(" app/workflow/                             # 0 命中（S16）
rg -n "str\.format\(" app/workflow/nodes/                      # 0 命中（R11）
rg -n "password|secret" app/workflow/config/ -g '*.yaml'      # 仅允许 env 引用形态（人工确认）
# 既有门禁沿用：print / print() / clear_execution_history / 领域字段特判
```

## 11. v1→v2 破坏性变更映射表

### 11.1 核心映射

> 合并交付（AD-V2-13）后，阶段列的 P1 与 P2 属**同一交付里程碑**（里程碑内仍有先后：模型/迁移器先行合入，VarPool/执行链随后，全部合入后才切换）；P4/P5/P6 不变。

| v1（现实现） | v2 | 阶段 |
| --- | --- | --- |
| `NodeDefinition.name` | `NodeV2.key`（`name` 变显示名） | P1 |
| `WorkflowDefinition.state_schema` | `inputs`/`outputs`/`config`/`secrets` 四分 | P1 |
| `EdgeDefinition.condition: str`（`"path == 'x'"`） | `EdgeV2.condition: ConditionTree` | P1 迁移 / P2 生效 |
| `OperatorLog.{input,output}_schema` | `NodeV2.outputs: list[FieldDef]` + inputs 值语法 | P1/P2 |
| `{node}_result` 魔法键 + dual_write | `nodes__{key}__outputs` 私有 channel | P2 |
| `resolve_dot_path`（静默 None） | `VarPool.get` + `resolve_value`（MissingRefError） | P2 |
| http `{key}` 占位符 + 未命中留原文 | `${}` 模板 + MissingRefError | P2 |
| `HTTPNodeConfig.{url,method,body_template,response_path}` | `HTTPConfigV2` 精简 + 全迁 `inputs` | P2 |
| `LLMConfig.system_prompt` + 隐式读 `state["messages"]` | `inputs.system_prompt/user_prompt` + V-13 | P2 |
| `PythonNodeConfig.{inputs dot-path, state_keys, entry}` | inputs 值语法 + outputs 强校验；entry 删除 | P2 |
| `SubWorkflowNodeConfig.{input_map, inherit_input}` | `inputs_mapping`（值语法）+ version 钉选 | P4 |
| 顶层 `allow_private_networks` | `features.allow_private_networks` | P1 |
| `ExecutionLog`（内存 + JSON 列） | `workflow_node_run` 表（RunRecorder 端口） | P3 |
| registry per-workflow RLock | 锁仅护 registry dict | P3 |
| `synthesize_run_input` | task/chat 分流（`/tasks` vs AgentApp 会话） | P5 |
| `state_schema` 的 `reducer: add` 累积字段 | `state` 声明（StateVarV2）+ assign 写入（迁移期人工改写，M9 error 级把关） | P1 迁移 / P8 |
| 无版本快照表 | `workflow_version` 不可变表 | P1 |
| `BaseNode.validate_config() -> bool` | `-> None`（raise） | P2 |
| store `_asset_to_definition` 丢 state_schema | body 反序列化优先 + 告警回退 | P1 |

### 11.2 v1 模块处置（合并切换）

- 里程碑合入期：`models_v2/migrate/validation/catalog/var_pool/value_resolver/conditions` 随各自 TC 卡合入；v1 引擎在**全部 TC 合入、批量迁移跑完之前**保持可运行（里程碑内部验收用）。
- 切换日：`graph_builder/registry/nodes/*` v2 成为唯一执行路径；跑一次性批量迁移（`migrate_v1_to_v2` 全量 + 报告落档）；报告含 error 的流置 `needs_migration`。v1 `StateModelFactory`/`utils.map_output_to_state`/`synthesize_run_input` 进退役清单，P6 清理（测试删除前先确认零引用）。
- 切换回滚：里程碑整体 revert（git）+ DB 用切换前备份恢复——无中间态可退一半，这是合并交付的既定代价（AD-V2-13）。

### 11.3 spec 回写清单（本契约对 spec 的覆盖，评审后回写）

| spec | 原文 | 改为 |
| --- | --- | --- |
| spec-p1 §3 | `validate_v2(defn) -> list[str]` | 删除；并入 `validate_definition`（AD-V2-16） |
| spec-p1 §1 | 「PUT 一律写 v2」 | 维持原文（合并交付，AD-V2-13）；补「切换日一次性批量迁移 + error 流置 `needs_migration`」及回滚语义（整体 revert + DB 备份恢复） |
| spec-p1/p2 全文 | P1、P2 两个独立里程碑 | 合并为一个交付里程碑（AD-V2-13）：阶段标题、验收命令、依赖关系相应重排；内部先后仍按「模型/迁移器 → VarPool/执行链」 |
| spec-p2 §3.1 | `set(node_key, field, value)`；`init_inputs/init_static` | `set(field, value)`；`build_initial_state`；新增 `has/drain/scoped` |
| spec-p2 §3.1 | `class RefPath = tuple[...]`（语法错误） | `RefPath: TypeAlias = tuple[str, ...]` |
| spec-p2 §3.1/§3.3 | `WorkflowError` 基类；`ConditionTree` 定义于 conditions.py | `WorkflowEngineError`；模型移 models_v2.py（数据/行为分离） |
| spec-p2 §3.5 | llm outputs `tokens: object` | `tokens: object{in,out,total}`（fields 显式） |
| spec-p3 §3 | `RunRecorder.finish_run(run_id, result: RunResult)` | 保留；`RunResult` 定义冻结于 §4.11（v1 形态 + workflow_version/root_run_id） |
| spec-p4 §3 | `WorkflowRuleError(WorkflowError)`；`validate_inputs_mapping -> list[str]` | 基类改 `WorkflowEngineError`；返回沿用 list[str]（规则级，不与 ValidationIssue 混用） |
| spec-p5 §3 | `FieldError` 未定义；`validate_inputs/outputs` 返回 `list[FieldError]` | `FieldError` 冻结于 outputs_contract.py（§4.15） |
| spec-p5 §3 | `extract_answer` 兜底 `ValueError` | 保留（保存期 ANSWER_OUTLET_MISSING 已拦截） |

## 12. 已决问题与遗留门控项（v2.0.0 冻结版）

1. `json` 黑盒经 python 投影后，子字段类型只能靠人工声明（object+fields）。**已裁决**：v2 接受无自动样例推断；前端便利性（从样例响应推断 fields）保留为 spec-p2 §10 所列 UI 项，不进引擎。
2. `workflow_definition.version`（行内计数器）与 `workflow_version.version`（快照表）双计数器。**已裁决**：切换日起快照表为唯一真源，行内列仅作展示冗余（读路径一律以快照表为准）。
3. run 保留策略（TC-P3-09）是否级联删 `workflow_node_run`。**已裁决**：是（FK CASCADE 已保证，debug TTL 清理只删主行即可）。
4. loop body 内 fan-out（body 含并行分支）。**已裁决**：P2 保存期拒绝（新 issue code `LOOP_BODY_FANOUT`，已加入 §4.5 ISSUE_CODES）；P6 再评估放开。
5. `recursion_limit` 公式（§4.9）在深嵌套 loop 下的上限安全边际。**门控遗留**：EXP-LOOPCYCLE 探索结论回写后关闭，不阻塞冻结。
6. react 节点 `tools` 引用在 catalog 的暴露形态。**门控遗留**：P2 catalog 实现时定稿（不影响已冻结签名）。
7. sdn 存量明文密钥：切换日批量迁移将报 error，该流置 `needs_migration` 不可执行。**已裁决（2026-09-21）：不给一次性豁免开关；sdn 样例在 P1+P2 合并里程碑内顺带改为 env 引用（SDN_PASSWORD，见 spec-p1 §6/§9），使迁移报告全量零 error 级 issue**；其余用户流如遇同类 error，仍按 needs_migration 隔离 + 人工修复流程处理。

## 13. 变更管理与 Phase 自检

- 变更记录：2026-09-20 草案；2026-09-21 全量文档审计修正 + **v2.0.0 冻结**（§0 四项裁决 + 补充裁决、§12 已决项）；同日第二轮评审（spec-p7/p8 + 四项歧义裁决：assign=set_state+覆写模板 / 环引用=方案 C / 禁无条件离环 / M9 升级）→ **v2.1.0 冻结**（新增 §4.1 StateVarV2 与两顶层字段、§4.2 state 根与 set_state、§4.5 十四个新 issue code、§4.6 state 区、§4.7 覆写例外、§4.8 三节点行、§4.9/4.10/4.12/4.13 扩展、V-19..V-22、§11.1 一行）。同日 spec-p7 §6 参考代码回填（neo4j 查询语义定稿：PLAN_JSON 形状 / Cypher / supervision 游标 = 可选输入键 `current_node` + `run()` 增同名形参 / next-node 失败回退完整 DAG）→ **v2.1.1**（签名扩展：Neo4jQueryPort.run 增 `current_node: str | None = None` 形参 + §4.8 neo4j 行增可选 inputs 键；spec-p7 §6 由待补转冻结）。此后任何签名改动仍走本节变更流程（提案 + 影响面 + 评审），禁止静默修改。
- 每 Phase 交付自检（逐项打勾）：
  1. `uv run pytest -m unit tests/unit/workflow` 全绿；新增文件覆盖率 ≥ 80%
  2. `uv run pytest -m integration tests/integration/workflow` 全绿
  3. `make lint && make typecheck` 通过
  4. §10 对应阶段门禁全绿
  5. 本阶段 spec 的 TC 全部关闭 + DoD 全勾
  6. 触及签名的改动未偏离本文件 §4（或已走变更流程）

