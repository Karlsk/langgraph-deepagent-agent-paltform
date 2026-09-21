# Spec-P7 · neo4j 节点（图数据库 DAG 获取）

> 阶段：P7（独立节点扩展；排在 P1+P2 合并里程碑之后，可与 P3 并行）
> 前置依赖：P1（DSL 骨架）、P2（VarPool / 统一值语法 / validate_definition）
> 上游文档：CONTRACT-v2 §13 变更流程（本文件即变更提案，评审通过后回填 CONTRACT §4 并冻结）
> 状态：**已冻结（随 CONTRACT v2.1.0，2026-09-21 第二轮评审通过；§6 参考代码已回填，
> 签名扩展随 v2.1.1：`run()` 增 `current_node` 形参 + 节点增可选输入键）**；
> 契约已回填 CONTRACT §4.1/§4.5/§4.8/§4.12/§2.1
> 关闭缺口：#1（v1 plan 节点契约未入 v2）

## 1. 定位与动机

调度型排障流（sop_diagnosis_flow v2）的入口是从 Neo4j 图数据库获取 runbook DAG 图纸：
「supervision = 当前节点 + 直连节点子图」「simple = 完整 DAG」。v1 的 `type: plan` 节点
在 v2 重设计中未定义契约，导致该类流无法表达。本 spec 将其收编为通用图数据库节点。

**裁决（2026-09-21 用户拍板）**：

1. 节点类型名不叫 plan，叫 **`neo4j`**；
2. 原 `sub_type` 与「获取 DAG」合并为单一 **`function`** 枚举：首版仅支持
   `plan_supervision` 与 `plan_simple`；
3. `graph_db` 固定 `neo4j`（预留后续扩展其他图数据库）；
4. 输入两项：`graph_db_name` / `event_name`；
5. 输出仅一个 `json_str`；
6. `app/utils/` 下提供统一的 Neo4j 操作 helper 类（参考代码待用户提供，见 §6）。

## 2. DSL 契约（草案）

```yaml
- key: fetch_plan
  type: neo4j
  inputs:
    graph_db_name: {ref: [input, database]}
    event_name:    {ref: [input, runbook_id]}
    current_node:  {ref: [state, current_node]}   # 可选（v2.1.1）；supervision 游标，
                                                   # 推荐引用 state 变量；缺省 None
  outputs:
    json_str: {type: str}
  config:
    graph_db: neo4j             # 首版唯一合法值
    function: plan_supervision  # plan_supervision | plan_simple
```

语义：

| function | 语义 |
| --- | --- |
| `plan_supervision` | 以 `current_node or event_name` 为游标锚点，取**当前节点 + 直连下游**形成的子图 DAG；next-node 查询失败回退完整 DAG（§6） |
| `plan_simple` | 取 runbook 对应的**完整** DAG（忽略 `current_node`） |

- `outputs.json_str` 遵循 **json 黑盒规则**（CONTRACT §2）：禁止子路径引用
  （`{ref: [nodes, fetch_plan, outputs, json_str, xxx]}` 保存期报错），取子字段须经
  python 节点投影。调度器直接以模板整体插值（`${nodes.fetch_plan.outputs.json_str}`）合法。
- 未知 `function` / 非法 `graph_db` 均为**保存期 error**（不进运行期）。
- inputs 三键的值为**任意统一值语法**（`{ref}` / 模板 / 字面量均可，如库名直接写字面量）；
  `graph_db_name` / `event_name` 为必填（`NEO4J_INPUTS_MISSING`），`current_node` 为可选
  （缺省 None；supervision 推荐引用 state 游标，simple 模式忽略）。

## 3. 代码契约（冻结签名，已回填 CONTRACT）

### 3.1 `app/workflow/ports.py` 追加

```python
class Neo4jQueryPort(Protocol):
    """图数据库查询端口。引擎只依赖此协议；实现由宿主注入（组合根）。"""

    def run(self, *, graph_db: str, function: str,
            graph_db_name: str, event_name: str,
            current_node: str | None = None) -> str:
        """执行 function 对应查询，返回 DAG 的 json_str 序列化结果（§6 形状）。
           supervision 游标 = current_node or event_name（v2.1.1，对齐 v1
           `state.step or event_name`）；plan_simple 忽略 current_node。
           function 非法时抛 NEO4J_FUNCTION_UNKNOWN 对应异常（不应发生：保存期已拦截）。"""
```

### 3.2 `app/workflow/nodes/neo4j_node.py`

```python
class Neo4jNodeConfigV2(BaseModel):
    graph_db: Literal["neo4j"] = "neo4j"
    function: Literal["plan_supervision", "plan_simple"]

class Neo4jNodeV2(BaseNode):
    """build_runnable：解析 inputs 三键（统一值语法；current_node 可选，缺省 None）
       → deps.neo4j.run(graph_db=..., function=..., graph_db_name=...,
         event_name=..., current_node=...)
       → outputs = {"json_str": result}。无 outputs 声明外的隐藏字段。"""
```

`NodeDeps` 追加 `neo4j: Neo4jQueryPort`（§4.12 同款注入位）。

### 3.3 `app/utils/neo4j_helper.py`（宿主侧实现，不在 app/workflow 内）

统一的 Neo4j 操作 helper 类（用户裁决：按 Python 业界规范的类设计，v1 的模块级
函数族收编为类方法）：

```python
class Neo4jClient:
    """实现 Neo4jQueryPort 协议。

    连接管理：NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD 走宿主全局配置
    （app/core/config），绝不进 DSL / 节点 config —— R5；凭据缺失在入口
    快速失败（对齐 v1 _neo4j_auth，无内置默认密码）。

    方法骨架（自 v1 utils.py 函数族收编，语义见 §6）：
      run(...)                      # 协议入口：按 function 分发
      _execute_query(query, params) # session.run + Node/Relationship 递归转 dict
      _fetch_full_dag(db, event)    # 完整 DAG（= generate_plan_json simple 路径）
      _fetch_next_node(db, target)  # 当前节点直连下游（supervision 主路径）
      _to_plan_json(raw_nodes, raw_edges) / _transform_next_node(raw)  # → PLAN_JSON
    """
```

驱动管理：v1 每次调用建一次性 driver（connection_timeout=3）；v2 允许实现侧
选择一次性 driver 或进程级复用 driver（实现细节，不冻结）。阻塞同步实现由
`Neo4jNodeV2.build_runnable` 侧 `asyncio.to_thread` 驱动（对齐 v1 plan_node
的 to_thread 模式），helper 本身不引入 async。

依赖方向：`app/workflow/nodes/neo4j_node.py` 仅 import `ports.py` 协议；
`app/utils/neo4j_helper.py` 由组合根（api.py 装配层）实例化并注入 `NodeDeps.neo4j`。
引擎红线（不 import app.core / 不反向依赖宿主实现）不受影响。

## 4. 校验规则（validate_definition 集成）

新 ValidationIssue codes（已入 CONTRACT §4.5 ISSUE_CODES；`json_str` 声明为 `str`，
子路径引用由既有 REF_DEPTH_EXCEEDED 拦截，不另设 code）：

| code | severity | 触发条件 |
| --- | --- | --- |
| `NEO4J_FUNCTION_UNKNOWN` | error | `config.function` 不在枚举内 |
| `NEO4J_GRAPH_DB_INVALID` | error | `config.graph_db != "neo4j"` |
| `NEO4J_INPUTS_MISSING` | error | inputs 缺 `graph_db_name` / `event_name` 键（值形态不限） |
| `NEO4J_OUTPUTS_SHAPE` | error | outputs 不是恰好一个 `json_str: str` |

## 5. 测试卡片（TC）

| TC | 层 | 内容 |
| --- | --- | --- |
| TC-P7-01 | unit | DSL 模型：合法/非法 function、graph_db、inputs/outputs 形状 → ValidationIssue 断言（含 REF_DEPTH_EXCEEDED 拦截 `json_str` 子路径引用） |
| TC-P7-02 | unit | Neo4jNodeV2.build_runnable：fake Neo4jQueryPort 注入，断言 outputs.json_str 透传、inputs 模板解析 |
| TC-P7-03 | unit | `app/utils/neo4j_helper.py`（fake driver/session，零真实连接）：PLAN_JSON 形状/序列化、两 function 全语义（§6.5 清单：simple 同名失败+悬空补齐；supervision 游标优先级+排除当前节点+失败回退） |
| TC-P7-04 | integration | sop_diagnosis_flow v2 样例保存校验全绿（配合 spec-p8 的 state/回边规则） |

## 6. 查询语义定稿（参考代码回填，2026-09-21 冻结；TC-P7-03 依据）

> 参考代码：`PML/aiops-workflow/backend/app/workflow/utils.py`（`generate_plan_json`
> 函数族：`_query_sop_nodes` / `_query_sop_edges` / `_detect_dangling_nodes` /
> `_fetch_next_node_direct` / `_transform_next_node_response`）与
> `node/plan_node.py`（v1 节点示例，已由 Neo4jNodeV2 取代；其 `planner_result` /
> `status` / `step` / `current_node` 四输出在 v2 收敛为单输出 `json_str`，
> 游标推进职责移交 spec-p8 的 state + assign）。

### 6.1 PLAN_JSON 形状（`outputs.json_str` 的内容）

```json
{
  "id": "plan_<锚点名>",
  "nodes": {
    "<节点名>": { "type": "start" }
      | { "type": "final_answer", "reason": "..." }
      | { "type": "function_call", "action": "...", "observation": "...",
          "target_type": "..." }
  },
  "edges": [ { "from": "...", "to": "...", "condition": "..." } ],
  "start": "<起始节点名>"
}
```

- 节点类型三枚举：`start`（Event 根）/ `final_answer`（Output，`reason` 优先
  reason→action→name 兜底）/ `function_call`（action + observation，
  `target_type` 可选）；`condition` 边属性可选。
- 序列化：`json.dumps(..., ensure_ascii=False, indent=2)`（v1 `planner_result`
  同款）。
- 两种 function 共用同一形状（下游 LLM/react 的 prompt 模板可统一消费）。

### 6.2 `plan_simple`（完整 DAG）

1. 定位 Event 根：label `Event`，`name` 大小写不敏感匹配 `event_name`，且
   `database = graph_db_name`；找不到 → ValueError（节点 status=failed）。
2. 从 Event 出发沿 `Sequence|Branch*1..50` 可变长路径遍历**同库**所有可达节点
   （`DEFAULT_SOP_MAX_DEPTH = 50` 防环/防爆；节点与关系均按 `database` 过滤——
   红线）。Step/Output 可被多个 event 公用，故不按 event_name 过滤它们。
3. 树内边：两端 elementId 均在可达集合内 + 三方 database 过滤，按
   `elementId` 定身份去重。
4. **同名快速失败**：树内两个节点同名（PLAN_JSON 以 name 为 key）→ ValueError，
   不静默合并。
5. **悬空补齐**：可达、非 Output、非 Event、无出边的末端节点 → 统一补一个合成
   Output `__未终结输出__`（`reason = "该路径无明确结论，大模型根据上下文进行总结"`），
   所有悬空节点指向它（不拆多个）；整棵树无真实 Output 时从 start 接入。
6. Event 作为树根入 nodes（`type: start`），`start` 指向它；`id = plan_<event_name>`。

### 6.3 `plan_supervision`（当前节点 + 直连下游）

1. 游标：`target = current_node or event_name`（对齐 v1
   `step = state.get("step") or event_name`；首轮未推进时即 event 根）。
2. next-node 查询：取 target 的**直接下游邻居**子图（v1
   `fetch_workflow_next_node_data` 同源逻辑；本仓库无该模块，由 helper
   `_fetch_next_node` 按同语义实现——节点查不到抛 ValueError）。
3. 转换（`_transform_next_node_response` 同款规则）：nodes **排除当前节点**、
   仅保留下游；自环过滤；边按 (from, to, condition) 去重；`start` = 首条无条件边
   的目标（全条件边取首条边目标，兜底 nodes_dict 首键）；`id = plan_<target>`。
4. **失败回退**（用户裁决保留，v1 对齐）：next-node 查询失败（如 target 不在
   图中）→ 结构化 warning 日志 + 回退完整 DAG 查询（= §6.2 全流程）。
   完整 DAG 查询也失败才向上抛错。

### 6.4 Cypher 规范（helper 实现必须遵守）

- 参数化查询（`$db` / `$event` / `$ids`），禁止字符串拼接业务值；`max_depth`
  为程序级常量入查询文本。
- 节点查询返回 `elementId(n) AS id, labels(n), name, type,
  coalesce(Action,action,''), coalesce(Observation,observation,''),
  coalesce(FinalAnswer,final_answer,reason,''), target_type`；Node/Relationship
  递归转 plain dict（对齐 v1 `_neo4j_value_to_plain`）。
- 边查询 `MATCH (a)-[r:Sequence|Branch]->(b)` + `elementId(a)/(b) IN $ids`
  + `a/b/r` 三方 `database` 过滤；返回 `from_id/to_id/condition`。
- 错误处理：Event/target 查不到、同名冲突 → ValueError（消息含 event 与
  database）；连接/驱动异常包装为统一异常后上抛，不静默吞。

### 6.5 TC-P7-03 测试要点（fake driver/session）

- plan_simple：Event 定位（大小写不敏感 + db 过滤）、同名快速失败、悬空补齐
  （多悬空合一 + 整树悬空从 start 接入）、PLAN_JSON 形状与序列化（indent=2、
  ensure_ascii=False）
- plan_supervision：current_node 优先 / None 回落 event_name；nodes 排除
  当前节点；start 取无条件边目标；next-node 失败回退完整 DAG（warning 断言）；
  两者均失败上抛
- 计划文档不含凭据；测试 fake driver，零真实 Neo4j 连接（R4 红线）

## 7. DoD

1. `uv run pytest -m unit tests/unit/workflow` 全绿，新增文件覆盖率 ≥ 80%
2. `uv run pytest -m integration tests/integration/workflow` 全绿（TC-P7-04）
3. `make lint && make typecheck` 通过
4. TC-P7-01/02/03/04 全部关闭（TC-P7-03 依据已随 §6 回填冻结，v2.1.1）
5. ~~CONTRACT 回填~~已完成（v2.1.0：StateVarV2 无关本节点；本节点回填项 = Neo4jQueryPort /
   Neo4jNodeConfigV2 / ISSUE_CODES 四项 / §4.8 表行 / NodeDeps.neo4j 注入位）
