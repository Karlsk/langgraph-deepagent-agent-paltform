# 工作流引擎 · 编码契约 v2（CONTRACT v2）

> **2026-10-10 团队权限调整（用户确认）**：取消 `WORKFLOW_ADMIN_USERNAMES` 与管理员角色门禁；所有已登录用户均可创建、编辑、删除、发布、校验、同步、临时调试及复制/粘贴工作流。管理接口统一使用宿主 `get_current_user`，保留认证、限流、输入校验和执行安全规则。兼容 `GET /workflows/capabilities` 对已登录用户返回 `can_edit=true`；前端管理入口不依赖该查询。聊天会话审计仍按 `Session.user_id` 隔离，task 补读仍核对创建者与 workflow_id，不再有管理员例外。以下历史变更记录中的管理员描述仅反映当时状态。

> 状态：**v2.6.5：新增 `KIND_IMMUTABLE`（`kind` 首次保存后不可变，删除后同 ID 重建是唯一改类型途径）与 AgentApp 绑定期门禁（存在 + `kind=chat` + `status=published`），见 §12-10（2026-10-10 用户裁决）；冻结签名逐字不变，未新增 Phase 或异常类。v2.6.4：团队工作流管理取消管理员白名单；P6-03获批范围已实现、独立复核并完成七维验收与文档收口（2026-10-10，修复 `2334c51b`），8项非阻塞Minor保留。** 书面稿 `ed8c65a1`、独立计划 `effdf1b7` 分别获批准，EXP CLOSED。P6-02获批范围已[验收](evidence/p6-02/verification-report.md)，六项非阻塞Minor保留。P6-01A/01B及P3/P4/P5/Fix-01结论保持；旧日期条目保留历史边界。P6-03收口时仅更新状态；本次权限修订以顶部的2026-10-10用户确认规则为准，其余冻结语义不变。
> 八项裁决及提交 `518c22b` 的完整书面稿已批准；后续方案 B 已另获批准，修复提交 `2dc51bc` 经独立限定复核通过，P4 获批范围已完成正式验收。详见 [验收记录](p4-acceptance.md)。
> 裁决见 [P4 进度记录](p4-progress.md)，完整设计见 [P4 spec](spec-p4-subworkflow-contract.md)。
> 获批 P3 范围已实现并验收（最终源码 `963faa4`），见 [P3 验收记录](p3-acceptance.md)；本次交付不改变已验收的 Fix-01 结论。
> 包含 v2.2.1/2 修订及 Fix-01 的 DB 真源、隔离、显式条件 body、sync 和输出规则；
> **Task 2 原生配方/预算 EXP 与独立评审已关闭**；Tasks 3–11 已实现并逐任务评审通过。
> Task 12 最终检查与交接见 [Fix-01 验收记录](fix-01-acceptance.md)；整分支独立终审另行完成。旧 P1 409 仅为历史。
> 取代：`docs/workflow-reimpl-plan/spec/CONTRACT.md`（v1 契约，头部已加取代通告；仅对 v1 存量代码继续生效）。
> 权威链（冲突时上者胜）：**本文件 > spec-fix-01 / spec-p1..p8 > analysis-05 > v1 代码约定**。
> 配套：[README](README.md) · [spec-p1](spec-p1-dsl-v2-skeleton.md) · [spec-p2](spec-p2-varpool-ref-validation.md) ·
> [spec-p3](spec-p3-audit-run-tree.md) · [spec-p4](spec-p4-subworkflow-contract.md) ·
> [spec-p5](spec-p5-chat-memory-endpoints-publish.md) · [spec-p6](spec-p6-streaming-debug-snippet.md) · [spec-p6-01b](spec-p6-01b-sse.md) · [spec-p6-02](spec-p6-02-single-node-debug.md) · [spec-p6-03](spec-p6-03-snippet-copy-paste.md) ·
> [spec-p7](spec-p7-neo4j-node.md) · [spec-p8](spec-p8-assign-merge-state.md)

> **2026-10-14 产品前提与01–04文档收口（用户确认）**：产品尚未上线，无历史版本兼容要求。后续按一套当前契约演进，不新增schema3、双解释器、转换器、旧版编辑器或历史业务数据迁移门禁。发布快照、pin、聊天历史、审计与安全仍是产品要求。截至该日期Spec01/02已实施，03–04设计已收口；当前Spec03亦已于2026-10-15验收，Spec04仍待实施。旧批准/验收记录保留其时点；先前文档整理本身不授权代码/数据库操作，Spec02另获用户确认的实施计划及§4.20授权。
>
> **2026-10-13 Spec 01 定向修订（批准记录）**：配置/描述共享、提交准入与历史快照策略、只读描述接口及删除草稿规则见[已批准修订](../workflow-config-redesign/spec-01-contract-proposal.md)。本批准记录反映Spec01时点；Spec02已获批，当前输出/参数/准入以§4.20及同步正文为准。实施计划及实现已完成，最新状态见[当前收口报告](../workflow-config-redesign/evidence/spec-01/prelaunch-closeout/verification-report.md)。

## 0. 四项裁决决策（2026-09-20 用户已拍板）

| # | 决策 | 内容 |
| --- | --- | --- |
| **AD-V2-13** | **P1+P2 合并交付（无迁移器）** | 不做影子期：DSL 模型 / 快照表与 VarPool / 统一值语法 / 条件树 / 校验链 / 新执行链在**同一里程碑一次切换**。spec-p1 原文「PUT 一律写新 DSL」维持。**迁移器已于 2026-09-22 整体删除**（裁决：无线上业务数据、无历史包袱，破坏性改造优于兼容层）——存量 v1 定义**不迁移**，需以新 DSL 重建；`status` 枚举不含 `needs_migration`，`MIGRATION_*` issue 码全部取消；DB 内禁止双规范共存，切换 revision 直接清理 legacy 定义行（§4.17） |
| **AD-V2-14** | **VarPool = 只读视图 + 写入收集** | 节点拿到基于当前 LangGraph state 构造的 VarPool；`set*()` 只记入 pending，`drain()` 交出 channel 更新。读值、写收集、drain、初始状态和派生视图均隔离嵌套可变对象；类型保真不保证对象身份共享，assign-only 写守卫不变 |
| **AD-V2-15** | **loop = 父图环 + 游标节点** | 串行 body 保留父图环与 `{key}.__cursor__`，并行用隔离 Send 实例执行 body 条件图（原生配方受 §7 EXP 门控）。保留原生 checkpoint/中断/流式与节点级审计；Fix-01 禁同图 loop 嵌套，body 按显式边执行条件 DAG。EXP 不通过则阻塞依赖实现，禁止并行降级为串行 map |
| **AD-V2-16** | **校验 = 单一入口 + 结构化报告** | `validate_definition(defn, ctx) -> ValidationReport`；子检查器返回 `ValidationIssue`（code/message/path/severity/phase）。废弃 spec-p1 `validate_v2 -> list[str]` 与 spec-p2「返回异常对象」两种形态 |

> 以下日期块保留历史裁决；与 v2.3.0 冲突的 P1 409、旧公式及旧实现描述已失效，以当前正文为准。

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
> ④ **手工循环的规范形态**：v1「环内 python 写 state_schema 字段」的等价新形态 =
> state（reducer=add）+ assign 节点 + dispatch 回边（spec-p8）；改写靠人工重建，
> 不做自动迁移（原 `MIGRATION_MANUAL_LOOP` error 码随迁移器删除而取消，见 v2.2.0 ①）。

> **2026-09-22 第三轮裁决（v2.2.0，P1 落地回写，均已在正文就地落实）**：
> ① **迁移器整体删除**：无 `app/workflow/migrate.py`（原 §4.13 整节作废）、无
> `migrate_v1_to_v2` / `MigrationReport`；`status` 枚举去 `needs_migration`；
> `ISSUE_CODES` 去 `MIGRATION_*` 三码；存量 v1 定义一律以新 DSL 重建。
> ② **五表布局 + 定义三表为唯一真源**（§4.17 重写）：`workflows` / `workflow_nodes` /
> `workflow_edges`（复数，全列化）为定义的**唯一事实源**，`body` 列与磁盘 YAML
> （`app/workflow/config/user/`）降级为**运行态镜像**；审计两表 `workflow_runs` /
> `workflow_node_runs` 与快照表 `workflow_version` 同批落库（P1 建表，P3 写入）。
> ③ **全局去 v2 代码命名**（左为废弃名，右为冻结名）：`models_v2.py` → `dsl.py`、
> `WorkflowDefinition-V2` → `WorkflowDefinition`、`Node-V2` → `Node`、`Edge-V2` → `Edge`、
> `StateVar-V2` → `StateVar`、各 `*Config-V2` → `*Config`、
> `load_definition_v2_from_yaml` → `load_dsl_from_yaml`、`create_v2_state` → `create_state`；
> 过渡期与 v1 `models.py` 的同名共存以模块路径区分，P2 删 v1 后唯一化。
> ④ **§4.5 三处口径修正**：`ValidationIssue.path` 段全为 `str`；
> `FIELDS_DEPTH_INVALID` 上限冻结为 `MAX_FIELDS_DEPTH = 3`；`MEMORY_ON_TASK`
> 触发口径 = kind=task 且 `features.memory.enabled is true`。
> ⑤ **历史 P1 过渡期运行态（已被 P2/Fix-01 撤销，不再生效）**：新 DSL 保存后只入 registry「未编译集」（可 list / GET），
> execute 返回 **409**，直至 P2 新执行链落地（§4.16）。
> ⑥ **遗留缺口**：workflow 级 `output` 通道如何由节点输出投影填充，本契约尚未规定；
> 现行样例的做法是 workflow `outputs` 的 key 与终端节点输出 key 同名、不新造字段，
> 该缺口须由 P2（引用校验）或 P5（发布门禁）闭合。

## 1. 契约效力与优先级

**P6-03 书面裁决（2026-10-08，v2.6.3，用户已批准 `ed8c65a1`）**：当前未保存规范草稿可复制；loop 容器或任意 body 选区扩展完整 loop；外部路径显式绑定；仅复制节点/内部边/节点布局及无值依赖描述；外部/END 边与入口由用户重新连接；源只证明选区及必要依赖的原作用域；子流保留 pin，缺 pin 导出时仅在副本固定；目标允许先加入待接线草稿。采用后端只读 export/prepare、前端原子应用。
字段/转换/限额细则定向冻结于 [P6-03 spec](spec-p6-03-snippet-copy-paste.md) §3–6，适用新 §4.18；不得据 ready_to_apply 跳过正式保存/发布/执行门禁。书面批准只授权契约同步和生成独立实施计划；计划批准及 EXP-P6-03 关闭仍是编码前置条件。

**P6-02 书面裁决（2026-10-02，v2.6.2，用户已批准）**：

1. 仅执行所选可执行节点；subworkflow 包含钉选子 task，React 包含内部工具/迭代。loop 容器不单独调试，body 可模拟游标调试。
2. 已创建工作流允许未保存根草稿及合法引用的字面样例；原表达式、正式解析/输出/安全/tracing/嵌套规则保持。只检目标相关范围，保存/发布仍完整校验。
3. 根与子流仅请求内存过程，脱敏后一次 JSON 返回；不写定义/版本/引用/审计/镜像/Valkey/聊天/checkpoint，不提供历史或补读。实际工具副作用与部署 tracing 不被“临时”自动撤销。
4. 登录用户 prepare/debug 两入口，独立限流；执行前定位错误 4xx/装配不可用 503，执行后业务失败 HTTP 200 且 status=failed。关闭/断线不取消已启动工作，亦不自动重跑。
5. 预算默认上限 600 秒并取草稿 timeout 的较小值，正式更短期限生效；同步调用不承诺即时强杀。入站默认 2 MiB，过程 1,000 节点 activation/2 MiB，最终输出另 2 MiB；收集时有界并明确截断/省略/不完整，真实业务状态不因展示超限改变。

细则见 [P6-02 spec](spec-p6-02-single-node-debug.md) §3–8；书面批准不等于实施计划批准、EXP 关闭或验收完成。以下增补只适用于 P6-02，不改变既有公共签名、正式入口或数据表。

**P5 设计裁决（2026-09-27，书面稿已批准）**：

1. 每次 PUT 仍创建不可变 draft 快照；publish 门禁通过后另建 published 快照，当前定义 status/version 指向该快照。仅当前版已发布且期间没有 PUT 的重复 publish 返回 `no_change=true`，不写库。
2. AgentApp 发布时钉选最新已发布 chat 快照；之后每轮沿用该版本，只有重新发布 AgentApp 才升级。task API 执行当前定义以供草稿调试。
3. chat 可选声明必填 `outputs.answer: str`，优先于 LLM/react 的 `is_answer` 节点；未声明时取本轮最后完成的标记节点文本结果。
4. publish 门禁证明每条可能成功路径的 task 必填输出或 chat Answer 可得；无法静态证明则拒绝，运行期仍复核。

完整数据流、失败语义与验收矩阵见 [P5 书面设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)；P5 正式实施状态仍以 [进度记录](p5-progress.md) 和 [Spec-P5](spec-p5-chat-memory-endpoints-publish.md) 为准。

**P4 开工裁决（2026-09-26，v2.5.0，完整书面稿已批准）**：

1. 宿主提供按版本的子流定义及全局深度上限；统一校验器不访问数据库。
2. 按实际钉选快照单向展开；路径内重复 workflow_id 即为环，包括不同版本；根计一层，默认最多三层。
3. 删除保护覆盖当前定义经钉选快照可达的完整依赖链，纯历史引用不阻止删除；快照及审计保留。
4. 子流旧字段及多余配置在统一保存校验中拒绝；通用 DSL config 保持开放，不要求 YAML 解析即拒绝。
5. 新增 `SUBWORKFLOW_CONFIG_INVALID` 与 `SUBWORKFLOW_VERSION_PINNED`，后者仅为自动固化提示。
6. 子流超时采用节点边界检查，默认 600 秒；嵌套期限不能延长，不承诺中断已开始的同步代码。
7. 引用存储接口显式接收 Session，与定义/快照同事务保存，删除影响面结构化。
8. CLI/直接 registry 执行必须显式钉选且加载目标版本，缺失报错；API 保存仍可自动固化。

**P3 开工裁决（2026-09-25）**：

- TC-P3-08 本阶段覆盖普通节点、子流、串并行 loop、fan-out 与已有普通回边执行的审计；
  dispatch 精确轮次 / `iteration_index` 和 `max_cycles` 业务计数及告警留 P8 联合验收。
- `NodeMeta.meta` 为默认空的字典；`workflow_node_runs.meta` 为 JSON 列，保存结构化节点审计元数据。
  允许仅为该列进行保留数据的增量迁移；P3 不增加 run 级 meta，也不重建或清空审计表。
- `RunContext.input_data` 为默认空的字典，引擎为每个实际运行填充输入的隔离副本，
  宿主持久化统一脱敏及截断；不增加运行表入参列。
- 会话审计：所有用户仅可查自己会话及其子流；所有运行列表、
  root_run_id 树、run_id 详情均使用同一权限规则。非会话运行保留现有访问策略。
- P3 自动验收使用真实 Langfuse SDK + 离线 exporter + 假 LLM，验证 trace/span/token
  关联；真实 Langfuse 平台可见性为独立环境联调项，不能用离线结果宣称平台已验证。
- run/node 审计开始即持久化为 `running`，完成改为 `success` / `failed`；
  进程异常退出而未完成的记录保持 `running`，不伪造成功。本阶段不增加自动恢复任务。
- 旧 runs 扁平列表接口保留一个版本周期并始终提供弃用提示；仅当部署配置固定
  下线日期时发送 `Sunset`，未配置则省略，不计算滚动日期或编造发布时间。

1. 本文件冻结的公开签名（§4）**逐字一致**（导入路径 `app.workflow.*`），偏差打回。
2. 八份 spec（p1..p8）中与 §4 冲突的签名，以本文件为准；差异清单见 §11.3「spec 回写清单」。
3. spec-p2/p4 中出现的基类名 `WorkflowError` 一律读作 `WorkflowEngineError`（v1 已上线名字，不重命名，见 §5）。

## 2. 范围契约

### 2.1 P1–P5 允许创建/修改的引擎文件（白名单）

```
app/workflow/
  models.py            # 异常族、ExecutionLog、共享 RunResult（§4.11/§5；v1 模型已于 P2 删除）
  dsl.py               # 新：DSL 数据模型（§4.1，纯数据契约层）
  var_pool.py          # 新（§4.2）
  value_resolver.py    # 新（§4.3）
  conditions.py        # 新（§4.4）
  validation.py        # 新（§4.5）
  topology.py          # Fix-01：纯拓扑事实，供 validation/compiler/catalog/output 投影共用
  loop_config.py       # Fix-01 终审修正：共享纯 LoopConfig；nodes.loop_node 保持原公开导出
  node_configs.py / node_descriptors.py / node_types.py  # Spec 01：共享纯配置、描述及不透明注册
  catalog.py           # 新（§4.6）
  rules.py             # 新（§4.14）
  outputs_contract.py  # 新（§4.15）
  state.py             # 追加 create_state（§4.10）
  graph_builder.py     # 新编译分支 + loop/fan-out 编译（§4.9）
  registry.py          # 执行链 + RunResult 兼容导出（§4.11）；P1 曾追加「未编译集」容器
  ports.py             # 扩展 Protocol + NodeDeps（§4.12）
  nodes/base.py        # BaseNode 改造（§4.7）
  nodes/{llm,http,python,react,loop,subworkflow,neo4j,assign,merge}_node.py  # 改造（§4.8）
  api.py               # 端点变更（§4.16，组合根）
  store.py             # 三表读写/快照/回读（§4.17）
  sandbox.py / security.py / logging_conf.py / cli.py  # 仅按需微调
app/utils/neo4j_helper.py                              # 新（P7，宿主侧，实现 Neo4jQueryPort；在 app/workflow 白名单之外）
app/models/workflow_definition.py · workflow_run.py     # §4.17（五表）
app/services/workflow/db_run_recorder.py               # 新（P3，宿主侧）
alembic/versions/*                                    # §4.17
tests/unit/workflow/ · tests/integration/workflow/     # AD-08 布局
```

> `app/workflow/migrate.py` 已从白名单移除（v2.2.0 ①：迁移器整体删除）。

**P6-02 白名单增补（v2.6.2）**：允许新增私有 `app/workflow/single_node.py`，在
`validation.py/topology.py/graph_builder.py/registry.py/_audit.py/rules.py` 按需提取共享私有逻辑；
允许宿主 `app/schemas/workflow_debug.py`、`app/services/workflow/` 的调试服务/内存 recorder/投影、
组合根 API/config 与当前 v2 前端面板接线及相应测试。不得逐节点复制业务实现、新增节点类型或迁移。

**P6-03 白名单增补（v2.6.3）**：新增纯 `app/workflow/snippet_models.py`、私有转换 `snippet.py`；仅按需修改 `validation.py/value_resolver.py/topology.py/catalog.py/dsl.py` 共享纯规则。允许宿主 `app/schemas/workflow_snippet.py`、`app/services/workflow/snippet.py`、组合根 API/config、现有 v2 前端及相应测试。不得增加节点业务、迁移、执行器或 P7/P8 能力。

### 2.2 禁止项

- `app/workflow/` 内 `import app.core.*`（组合根 `api.py` 唯一例外，AD-02）
- `Node.config` 类型化收紧（保持 `dict[str, Any]`，插件友好，沿用 v1 R4）
- 新执行路径引入 `resolve_value` / `render_template` 之外的任何取值函数
- 明文密钥进入任何 DSL YAML / DB 列（门禁 §10）
- 测试内真实网络 / 真实 LLM 调用（R7）

## 3. 包结构与依赖方向

```
models.py（异常族单点；ExecutionLog / RunResult 共享纯数据层）
   ▲
dsl.py（纯数据，含 ConditionTree） ← conditions.py ← value_resolver.py → var_pool.py
        ▲                                    │              │                  ▲
        │                                    └── validation.py ─ catalog.py ───┘
        │                                           ▲              ▲
        └────────────────────────────► graph_builder.py ──► state.py
        │                                       │
   rules.py / outputs_contract.py              │
                                               ▼
   nodes/*（base→var_pool→value_resolver；禁 import app.core）──► registry.py ──► ports.py ──► models.py
                                                                    ▲
                                                        api.py（组合根，唯一例外）
```

Fix-01：`topology.py` 只依赖 DSL/本包纯分析及第三方库，不依赖 DB/registry/节点实例；
validation、graph_builder、catalog、output 投影共用它的外层图、body、终端、join 和环入口事实。
`loop_config.py` 仅依赖 DSL / Pydantic / stdlib，持有下列冻结 LoopConfig 数据模型；
`nodes.loop_node.LoopConfig` 原公开导入路径继续导出同一类。state / validation / compiler
复用该模型的非 strict Boolean 解析，避免 state 导入节点行为产生循环依赖。

规则：依赖只能沿上图箭头方向；`dsl.py` 不 import 本包任何行为模块（仅 pydantic / stdlib / yaml）。
P6-02 的私有目标校验与执行适配仅依赖本包与第三方；HTTP DTO、数据库事实和展示投影仍在宿主。
不得让引擎 import 宿主 debug schema/service，不复制 DSL、RunResult 或冻结端口数据类。
P6-03 共享纯模型单点位于 `snippet_models.py`，仅依赖 DSL/Pydantic/stdlib；宿主 HTTP 外层引用同一模型。片段编排消费宿主注入的已提交事实，不访问 DB 或反向引用宿主 schema/service/core；DSL 不依赖行为，不能制造循环引用。
`ports.py` 仅可 import 本包纯数据层 `app.workflow.models` 中的 `RunResult`；
不得 import `registry.py`、节点、编译器、宿主或本包其他行为模块。
`models.py` 不 import `ports.py` 或任何本包行为模块。`registry.RunResult` 是从
`models.RunResult` 导入后直接重导出的同一个类，不得复制定义或改变原导入路径。

## 4. 接口冻结清单

### 4.1 `app/workflow/dsl.py`

> **P1 已交付（2026-09-22）**：本节全部模型与 `load_dsl_from_yaml` 已在
> `app/workflow/dsl.py` 逐字落地；过渡期与 v1 `app/workflow/models.py` 的同名
> `WorkflowDefinition` 以模块路径区分（P2 删 v1 后唯一化）。

```python
import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

# 字段 key（inputs/outputs/state，用户命名空间）保持 slug 约束
FIELD_KEY_RE: re.Pattern[str] = re.compile(r"^[a-z][a-z0-9_]*$")
# 节点 key 双形态：slug ∪ 小写 uuid4（前端生成 uuid、不可变；v2.7.0）
NODE_KEY_RE: re.Pattern[str] = re.compile(
    r"^[a-z][a-z0-9_]*$|^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)

class FieldType(StrEnum):
    str = "str"; int = "int"; float = "float"; bool = "bool"
    json = "json"; list = "list"; object = "object"

class FieldDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str                              # 必须匹配 FIELD_KEY_RE（字段 key 不接受 uuid 形态）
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
    memory: MemoryConfig | None = None    # kind=task 且 enabled=true → MEMORY_ON_TASK（§4.5）
    streaming: bool = False               # 能力位，P6 生效
    timeout: int = 600                    # 秒，>0
    allow_private_networks: bool = True   # 取代 v1 WorkflowDefinition 顶层同名字段

class SecretRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    env: str | None = None                # env / provider 二选一必填
    provider: str | None = None           # 任何其它键（含 value）→ ValidationError

class StateVar(BaseModel):              # v2.1.0（spec-p8）：受限全局变量声明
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
    """单点定义于 dsl（数据）；求值在 conditions.py（行为）。"""
    model_config = ConfigDict(extra="forbid")
    op: ConditionOp
    left: Any                             # 统一值语法（§4.3）
    right: Any | None = None              # 一元 op 必须为 None（model_validator）

class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    target: str                           # 节点 key 或字面量 "END"
    condition: ConditionTree | None = None
    label: str | None = None              # path_map 稳定键 + 画布显示；缺省 = f"{source}->{target}"

class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str                              # slug 或小写 uuid4（NODE_KEY_RE 双形态）；uuid 由前端生成且不可变
    type: str                             # 保持 str：插件类型不受枚举约束（R4）
    name: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)   # 值语法（§4.3），P2 起生效
    config: dict[str, Any] = Field(default_factory=dict)   # 节点私有静态配置
    outputs: list[FieldDef] = Field(default_factory=list)
    is_answer: bool = False               # chat Answer 出口标记（P5）

class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="ignore")   # 顶层容忍注释性键（K1）；组件级一律 forbid
    schema_version: Literal["2"] = "2"
    workflow_id: str
    kind: Literal["chat", "task"] = "task"
    name: str = ""
    description: str = ""
    status: Literal["draft", "published"] = "draft"   # v2.2.0：needs_migration 随迁移器删除
    entry_point: str
    version: int = 1                      # 服务端按历史快照 max+1 分配；客户端回传值忽略（§4.17）
    inputs: list[FieldDef] = Field(default_factory=list)    # 仅 task 允许非空
    outputs: list[FieldDef] = Field(default_factory=list)   # task 必须非空；chat 可选，字段出口须含必填 answer:str（P5）
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    config: dict[str, Any] = Field(default_factory=dict)    # v1 state_schema 常量迁入
    secrets: dict[str, SecretRef] = Field(default_factory=dict)
    state: dict[str, StateVar] = Field(default_factory=dict)   # v2.1.0：受限全局变量（V-19）
    max_cycles: int = Field(default=25, ge=1)   # v2.1.0：dispatch 回边环每环最大轮次（V-21/§4.9）
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    ui_layout: dict[str, Any] = Field(default_factory=dict)
    # model_validator：key 唯一、nodes 非空；图级/引用校验归 validation.py

def load_dsl_from_yaml(path: str | Path) -> WorkflowDefinition: ...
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
                 overlay: Mapping[str, Any] | None = None,
                 state_vars: Mapping[str, StateVar] | None = None,
                 writer_kind: str | None = None) -> None: ...
    # writer_key=None 为只读池（校验/审计/条件求值/调试）
    # state_vars：state 变量声明（dsl.StateVar），set_state 判 add/last 的唯一依据（v2.2.2）
    # writer_kind：写者节点类型（Node.type）；set_state 仅 writer_kind="assign" 放行（v2.2.2）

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
    #   运行期守卫（v2.2.2）：writer_kind != "assign" / 只读池 / var ∉ state_vars
    #   → WriteOutOfScopeError
    # add：value wrap 成 [value] 追加；last：覆盖（按 state_vars[var].reducer）。
    # drain 交出 state__{var} channel 更新。
    def drain(self) -> dict[str, Any]: ...                # 交出 pending（channel 名 -> 值）并清空

    # --- 派生视图 ---
    def iteration_overlay(self, index: int, item: Any) -> VarPool: ...
    # 只读叠加：遮蔽 sys.iteration_index / sys.iteration_item；writer_key=None
    def scoped(self, writer_key: str) -> VarPool: ...     # 换写入身份（子流根/调试替身）
    # 派生视图继承 state_vars；writer_kind 一律退化为 None（派生视图不得写 state，v2.2.2）
```

与 spec-p2 §3.1 的差异（§11.3 回写）：`set(node_key, field, value)` → `set(field, value)`（写入身份构造期绑定，跨节点伪造写结构上不可能）；`init_inputs / init_static` 收敛为 §4.9 `build_initial_state` 纯函数；新增 `has / drain / scoped`；v2.2.2 构造器增 `state_vars` / `writer_kind`（set_state 的 add/last 判定与 assign 守卫的信息来源，用户裁决 2026-09-22）。

**Fix-01 隔离边界（不改以上公开签名）**：get/get_or 命中结果、snapshot、iteration_overlay、
scoped 都提供类型保真的嵌套隔离副本；set/set_meta/set_system/set_state 收集与 drain 交付
同样隔离外部持有者。get→set→drain 后任一旧对象的修改不能污染 state、pending、其他视图
或后续 run。build_initial_state 的 payload/config/default/secrets 与各 Send 实例也必须隔离。
不以只读包装类型替代 list/dict，不绕过 writer 身份及 assign-only 守卫。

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

**P6-03 私有改写（v2.6.3）**：上述 `rewrite_ref_paths` 签名及既有泛命名空间/转义行为不变。片段在本模块增加私有完整路径适配，复用正式提取/解析与模板识别；仅处理节点 inputs、子流 inputs_mapping、loop items/while/exit_when、保留边条件左右值。每个原路径一次转换：内部 nodes key 改名，实际外部路径按显式 bindings 替换，生成字段保留；不能再次改写已绑定的目标节点路径。保留转义 `$${...}` 原字节、静态代码/config、声明 default 与普通字面量，不求值或插值。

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

> **P1 已交付（2026-09-22）**：本节模型 + `validate_definition` 五段调用骨架 +
> `check_structure`（10 个结构码）已在 `app/workflow/validation.py` 落地；
> 历史 P1 的四个检查器占位中，`check_contracts` / `check_refs` 已由 P2/Fix-01 实现；
> `check_nesting` / `check_publish_gate` 仍属 P4 / P5 完整交付边界。

```python
from enum import StrEnum
from pydantic import BaseModel, Field

MAX_FIELDS_DEPTH = 3   # v2.2.0 冻结：fields 嵌套深度上限（与 §4.14 引用 MAX_DEPTH 对齐；
                       # 声明深度 > 3 的字段不可能被合法引用）

class Severity(StrEnum):
    error = "error"; warning = "warning"

class Phase(StrEnum):
    save = "save"; publish = "publish"; migrate = "migrate"

class ValidationIssue(BaseModel):
    code: str          # ISSUE_CODES 冻结枚举
    message: str       # 含节点 key + 完整路径 + 违例规则（中文）
    path: tuple[str, ...] | None = None   # DSL 定位，段全为 str，如 ("nodes", "3", "inputs", "url")
                                            # （v2.2.0：原示例的 int 下标以注解 tuple[str, ...] 为准修正）
    severity: Severity = Severity.error
    phase: Phase = Phase.save

ISSUE_CODES: frozenset[str] = frozenset({
    # 结构（spec-p1）
    "NODE_KEY_INVALID", "NODE_KEY_DUP", "ENTRY_MISSING", "KIND_INPUTS_FORBIDDEN",
    "KIND_OUTPUTS_REQUIRED", "SECRET_PLAINTEXT", "SECRET_REF_AMBIGUOUS",
    "MEMORY_WINDOW_INVALID", "MEMORY_ON_TASK", "FIELDS_DEPTH_INVALID",
    "JSON_FIELDS_FORBIDDEN",
    # kind 首次保存后不可变更（v2.6.5，§12-10，2026-10-10 用户裁决）
    "KIND_IMMUTABLE",
    # P6-01A 编辑器预检与 PUT 共享的输入定位码
    "DSL_SHAPE_INVALID", "NODE_POLICY_INVALID",
    # Spec 01/02 当前统一节点准入（所有来源同一规则）
    "NODE_TYPE_UNKNOWN", "NODE_CONFIG_INVALID", "NODE_PARAMETER_CONFLICT",
    "NODE_PARAMETER_UNSUPPORTED", "NODE_INPUT_REQUIRED",
    # P6-02 请求调试的定位码（不新增异常类；§4.16/spec §2）
    "DEBUG_NODE_UNSUPPORTED", "DEBUG_INPUT_MISSING", "DEBUG_INPUT_INVALID",
    "DEBUG_BINDING_CONFLICT", "DEBUG_DEFINITION_MISMATCH",
    # P6-03 片段定位码（不新增异常类或 Phase；§4.18）
    "SNIPPET_FORMAT_UNSUPPORTED", "SNIPPET_SELECTION_INVALID",
    "SNIPPET_BINDING_MISSING", "SNIPPET_BINDING_INVALID",
    "SNIPPET_DEFINITION_MISMATCH", "SNIPPET_LIMIT_EXCEEDED",
    # MEMORY_ON_TASK 触发口径（v2.2.0）：kind=task 且 features.memory.enabled is true；
    # inert 的 memory: {enabled: false} 不报。
    # 引用（spec-p2 §4）
    "REF_INVALID", "GRAPH_TOPOLOGY_INVALID", "GRAPH_JOIN_AMBIGUOUS",
    "LOOP_NESTING_FORBIDDEN", "LOOP_BODY_INVALID", "LOOP_CONFIG_INVALID",
    "CYCLE_ENTRY_AMBIGUOUS", "REF_NOT_GUARANTEED",  # Fix-01 新增八码
    "REF_NOT_FOUND", "REF_DEPTH_EXCEEDED", "REF_TYPE_INCOMPATIBLE",
    "REF_DOWNSTREAM", "REF_SIBLING_INVISIBLE", "REF_LOOP_SCOPE",
    "JSON_BLACKBOX_PATH", "WHILE_MAX_ITERATIONS_REQUIRED",
    "CHECK_BEFORE_FIRST_SCOPE", "LOOP_MEMBER_MISSING", "LOOP_NESTED_CROSS",
    "LOOP_EDGE_BACK_TO_LOOP", "LOOP_BODY_FANOUT",
    # 契约（spec-p2 §3.5 / §4.8）
    "PYTHON_MAIN_MISSING", "PYTHON_PARAMS_MISMATCH", "PYTHON_RETURN_KEYS",
    "NODE_INPUTS_UNKNOWN_KEY",
    # chat声明output保留同名投影；task正式绑定（§4.20）
    "OUTPUT_KEY_UNPROJECTED",
    "OUTPUT_BINDING_INVALID", "OUTPUT_BINDING_TYPE_MISMATCH",
    "OUTPUT_SCHEMA_CONFLICT", "OUTPUT_WRITER_CONFLICT",
    # 嵌套（spec-p4）
    "NEST_CHAT_FORBIDDEN", "NEST_CYCLE", "NEST_DEPTH", "SUBWORKFLOW_NOT_FOUND",
    "MAPPING_MISSING_FIELD", "MAPPING_EXTRA_KEY",
    "SUBWORKFLOW_CONFIG_INVALID", "SUBWORKFLOW_VERSION_PINNED",  # P4 v2.5.0
    # 发布（spec-p5）
    "PUBLISH_OUTPUTS_INCOMPLETE", "PUBLISH_DEP_NOT_PUBLISHED", "ANSWER_OUTLET_MISSING",
    "ANSWER_OUTLET_INVALID",  # P5：answer 字段类型/必填性或 is_answer 节点类型非法
    # 迁移码（MIGRATION_*）已随迁移器删除而取消（v2.2.0 ①）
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
    workflow_versions: dict[str, dict[int, WorkflowDefinition]] = Field(default_factory=dict)
    max_nesting_depth: int = Field(default=3, ge=1)
    # P4：宿主加载的隔离快照事实；第一层 key=id，第二层 key=version。

def validate_definition(defn: WorkflowDefinition,
                        ctx: ValidationContext) -> ValidationReport:
    """保存/发布期总入口。内部按序调用子检查器并聚合：
       1 check_structure（spec-p1）2 check_contracts（节点 inputs/AST/outputs 声明 + 按kind的正式输出 V-23）
       3 check_refs（spec-p2 §4 八规则，v2.2.1 计数修正）4 check_nesting（spec-p4 rules）
       5 check_publish_gate（phase=publish 时）
       任一 error → PUT/Publish 422（api 层序列化 to_http_422）。"""

def check_structure(defn, ctx) -> list[ValidationIssue]: ...
def check_contracts(defn, ctx) -> list[ValidationIssue]: ...
def check_refs(defn, ctx) -> list[ValidationIssue]: ...
def check_nesting(defn, ctx) -> list[ValidationIssue]: ...
def check_publish_gate(defn, ctx) -> list[ValidationIssue]: ...
```

**P4 校验事实与归一化（v2.5.0）**：`known_workflows` 表示当前仍存在的定义，
`workflow_versions` 表示校验涉及的不可变快照，键与快照自身 id/version 必须一致。
子流 kind/inputs/outputs/下级 pin 一律取选中快照，不取当前 `WorkflowMeta.inputs/kind`；
自动选版取事务内该 ID 的最高已提交快照号，不接受客户端顶层 version 指派版本。
新增事实字段均有默认值，不改变既有调用签名；无子流的校验不要求数据库事实。
保存子流时必须提供其完整可达依赖事实；缺当前定义、缺快照、历史链有未钉选边均不得放行。

校验入口在隔离副本中解析 pin、同步节点 outputs 为子流选中版本的完整契约，再按冻结顺序
执行检查器；不修改调用者的定义或事实。宿主在同一事务事实下复用同一私有归一化逻辑
生成待持久化定义，不在 API 另写映射/环/类型规则。已指定的 pin 不得重绑。
`SUBWORKFLOW_CONFIG_INVALID` 定位非法配置；缺当前定义或快照用 `SUBWORKFLOW_NOT_FOUND`；
自动 pin 仅记 warning `SUBWORKFLOW_VERSION_PINNED`，带 config.version 路径。
`validate_inputs_mapping` 检查键及可静态判断的字面量/模板类型，直接 ref 的源类型仍由
`check_refs` 结合子契约判断；复用既有 `REF_TYPE_INCOMPATIBLE`，不另建引用解析器。

**P5 保存/发布校验（v2.6.0）**：chat 保存期必须有至少一种 Answer 出口：
`outputs.answer`（必填 `str`）或 LLM/react 节点的 `is_answer=true`；字段格式及标记节点
类型不合法用 `ANSWER_OUTLET_INVALID`，完全缺失用 `ANSWER_OUTLET_MISSING`。
chat `input.query` 是保留的运行时键，纳入 chat 专用 catalog 和引用校验，不进入 DSL
`inputs` 声明；task 不获得该键。保存草稿允许尚不能证明每条成功路径的产出，但发布时
`check_publish_gate` 必须对全部可能成功到 END 的路径证明 task 必填 `outputs`、
chat 所有已声明的必填 `outputs` 和 chat Answer 必定产生；条件互斥、并行汇合、
loop 零轮/退出及回边均纳入，无充分静态证据时保守拒绝。字段缺失用
`PUBLISH_OUTPUTS_INCOMPLETE`，chat Answer 缺失用 `ANSWER_OUTLET_MISSING`。
P4 子流发布门禁核对**所钉快照**为 published，不取该子流当前定义的状态；未发布用
`PUBLISH_DEP_NOT_PUBLISHED`。错误定位到字段、节点或边，发布 422 返回全部 issue。

**kind 不可变（v2.6.5，§12-10）**：`kind` 决定整份文档契约（`inputs` vs. 会话 `query`、
Answer 出口、memory、子流可嵌套性），首次保存后不得由 PUT 就地翻转。该事实属宿主数据库
快照，引擎校验器不查库，因此由宿主在 `_preview_definition` 内比对已存定义行后**前插**
`KIND_IMMUTABLE`（`path=("kind",)`，severity=error）：PUT 与 `POST /workflows/validate`
共用同一形态，前端据此定位到工作流元信息面板。前插保证它领跑 422 顶层 `message`；
不短路其余检查器，预览副本仍完整钉选子流。已存行不存在（新建，或删除后以同 ID 重建）
时任意 kind 均放行——删除只移除当前定义行，快照与审计按 §4.17 保留。

Fix-01 错误码使用：非法 ref 对象/模板路径 → REF_INVALID；不存在目标才用 REF_NOT_FOUND。
边端点/不支持结构 → GRAPH_TOPOLOGY_INVALID；汇合边界不能唯一推导 → GRAPH_JOIN_AMBIGUOUS；
任意同图 loop 嵌套 → LOOP_NESTING_FORBIDDEN；body 缺边、断连、多入口/末节点、内部环、
越界 → LOOP_BODY_INVALID；驱动/parallel 配置冲突 → LOOP_CONFIG_INVALID；普通回边环入口
不唯一 → CYCLE_ENTRY_AMBIGUOUS；inputs 自引用/求值时刻不保证已产生 → REF_NOT_GUARANTEED。
保留更具体的既有码（如 LOOP_BODY_FANOUT / REF_LOOP_SCOPE / REF_DOWNSTREAM），不叠加
重复通用 issue。递归覆盖全部值位置；InvalidRefError 在保存期转精确 DSL 路径的 issue/422，
运行期异常族不变。拓扑校验不实例化插件，未知类型不妨碍结构诊断；Spec 01 新提交的完整保存/预检同时以 NODE_TYPE_UNKNOWN 拒绝未注册类型，已注册插件合法。

**P6-02 目标校验（v2.6.2）**：保存/发布仍由上述 `validate_definition` 完整校验；调试使用
validation 模块唯一的纯私有目标适配，复用结构、契约、ref/作用域、嵌套规则和
`extract_ref_paths`，不新增 Phase、不改冻结签名、不在 API 自拼规则。完整草稿先做基本
DSL 解析；所选配置/输入/输出、相关引用/声明/原拓扑/loop 归属及实际执行子流完整闭包才是
语义校验范围。无关坏配置、未连接、不可用子流、根最终输出/Answer 未完成不阻断；相关
作用域不可靠则具体诊断拒绝。不得调用完整预检再滤掉错误、删边补链或放宽合法性。
替身仅实际合法引用可用、严格类型、无多余/重复/父子冲突，值为字面数据，不再次求值；
config/宿主密钥/generated/context 不能被 bindings 覆盖。具体诊断、默认/null、路径及 pin 细则见 spec §2–4。

**P6-03 片段校验（v2.6.3）**：validation 的唯一纯私有片段适配选取实际范围，共享正式结构、契约、ref/类型/作用域、loop 与子流规则，不新增 Phase 或改冻结签名。源证明依赖原拓扑，相关作用域不可靠则拒绝；无关语义问题不阻断。导入重建实际引用/使用位置，核对 dependency 路径集合，不信任 source/type/uses 授权。片段内部/组件/跨 body/非法绑定/子依赖是阻断项；合法绑定后的目标待接线、相应前驱保证与目标无关问题作为 draft_issues。分类依具体原因，不按诊断码一律降级，不完整预检后丢错或删边补链伪造可见性。bindings 只重定向读取路径，不提供替身值或覆盖生成字段；合法 sys 读取目标仍按实际使用位置证明。

### 4.6 `app/workflow/catalog.py`

Spec03新增消费位置候选投影见§4.21；保留此声明目录的冻结形状。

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

def build_catalog(defn: WorkflowDefinition) -> VariableCatalog: ...
```

### 4.7 `app/workflow/nodes/base.py`（BaseNode v2）

```python
from copy import deepcopy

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
            updates = pool.drain()
            # 引擎模板统一发布完整 outputs，out={} 也必须覆盖旧 channel；
            # 中央模板适配使用现有映射；节点 execute 不得自行触碰 channel。
            output_channel, _ = channel_name_for(("nodes", self.key, "outputs"))
            updates[output_channel] = deepcopy(out)
            return updates
        return RunnableLambda(_fn)"""

def _validate_outputs_contract(node: BaseNode, out: dict) -> None:
    """单点实现复用validate_field_values：str/int/float/bool严格，bool不作int/float；
    list验实际列表；object验mapping、已声明子字段及extra；json黑盒。
    输出不补default/null，不裁剪；违例 → ContractMismatchError。"""
```

**v2.1.0 唯一例外（spec-p8）**：`AssignNode` **覆写** `build_runnable`（写 state 不走
outputs dict 模板：execute 内经 `pool.set_state(var, value)` 收集，drain 交出
`state__{var}` channel 更新；outputs 契约恒为空）。其余节点类型一律沿用唯一模板。

**Fix-01 决策 15**：上面模板里的完整 outputs 发布必须覆盖空字典场景：前次返回可选字段、
本次返回 `{}` 时终态 channel 必为 `{}`。仅 `for out.items()` 加 drain 不足以保证此语义。
实现应在 BaseNode 中央模板的一处私有适配完成，保持 execute/build_runnable/VarPool 公开签名
及统一 `_validate_outputs_contract` 闸门；不得逐节点类型绕过。meta 同样完整覆盖。

线程安全（V-15）：fan-out 并发依赖 LangGraph 线程执行器；节点不得持有跨 run 可变实例属性（v1 `LLMNode.messages` 实例缓存为典型违例，llm v2 改造中删除）。

### 4.8 各节点类型契约（config 模型由各节点模块公开导出，`extra="forbid"`）

| 类型 | inputs keys（值语法） | config 模型（v2 字段） | 默认 outputs |
| --- | --- | --- | --- |
| llm | `system_prompt`、`user_prompt`（模板/引用）；可选 `messages: [{role, content}]`（显式逃生舱） | `LLMConfig`：llm_type/model_name/base_url(+env)/api_key_env/temperature/max_tokens/top_p/max_retries/retry_base_delay/extra_params/provider_ref/output_mode/business_schema（参数省略规则见§4.20） | text：`response: str`、`model: str`、`tokens: object{in,out,total}`；structured：`result: object{business_schema}`、model/tokens |
| http | `url/method/headers/body/params/query`（全部值语法） | `HTTPConfig`：timeout/max_retries/retry_base_delay/retry_on_status/mock_enabled/mock_responses/verify_ssl（去 url/method/body_template/response_path，全迁 inputs） | `status_code: int`、`url: str`、`response: json`（默认黑盒；可改 object+fields） |
| python | 模块顶层同步 `main`，普通/keyword-only 形参名集合 = inputs keys；可按 kwargs 调用，拒绝 positional-only、*args、**kwargs、多定义或覆盖 main（AST 强校验） | `PythonConfig`：code/sandboxed（去 entry/state_keys/inputs dot-path） | 必须显式声明（缺失 → error） |
| react | 同 llm + `tools`（list，值语法） | `ReactConfig`：模型调用字段/max_iterations/tool配置，无output_mode/business_schema | `result: str`、`messages: list` |
| loop | —（见 LoopConfig） | `LoopConfig`（nodes/loop_node.py） | `collected: list` |
| output（Spec 02） | 任意结果名，统一值语法；每个绑定必需解析 | 空config={}；仅task外层/END | 绑定正规化契约（§4.20） |
| subworkflow | —（映射在 config） | `SubWorkflowNodeConfig`（spec-p4 §3，微调见 §11.3） | 子流 outputs 契约（P4 自动同步） |
| neo4j（v2.1.0） | `graph_db_name`、`event_name`（值语法，任意形态）+ 可选 `current_node`（v2.1.1，supervision 游标，推荐 `{ref: [state, current_node]}`） | `Neo4jNodeConfig`：`graph_db: Literal["neo4j"]`、`function: Literal["plan_supervision", "plan_simple"]` | 恰一个 `json_str: str` |
| assign（v2.1.0） | —（写入项在 config.values，统一值语法） | `AssignNodeConfig`：`values: dict[str, Any]`（key=state 变量名） | 无（覆写 build_runnable，见 §4.7） |
| merge（v2.1.0） | 任意键（值语法；未执行侧容忍 → None，V-20） | `MergeNodeConfig`：`strategy: Literal["first_non_null"]` | 恰一个字段 |

```python
# app/workflow/nodes/loop_node.py 公开导出；类实现位于纯数据模块 loop_config.py
class LoopConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: Any | None = None                # 值语法（list）；items/while 二选一必填
    while_: ConditionTree | None = Field(default=None, alias="while")
    body: list[str]                         # 成员集合，非空不重复；顺序只由显式 edges 决定
    max_iterations: int = Field(default=100, ge=1)
    exit_when: ConditionTree | None = None
    check_before_first: bool = False
    parallel: bool = False
    max_concurrency: int = Field(default=5, ge=1)
    raise_on_max: bool = False
```

Fix-01 LoopConfig 语义：body 是唯一入口、唯一共同末节点的条件 DAG；所有成员从入口可达
且可达末节点。单成员无需内部边；多成员必须显式连边，禁止隐式补链、body fan-out、
内部回边、同图 loop 套 loop（所有串并组合）及跨 loop 共用成员。外部只进 loop，body
不直连外部/END；末节点→cursor 由编译器合成。loop 单条普通出边是完成后去向，缺省结束。
parallel 仅 foreach，不能配 while/exit_when/check_before_first；不合法保存期拒绝。
loop→task 子流→子流自身 loop 允许；子流独立运行，完整 pin/kind/depth/cycle/mapping 由 P4 交付。

**P4 子流配置（v2.5.0；公开导出路径不变）**：

```python
# app.workflow.nodes.subworkflow_node
class SubWorkflowNodeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: str
    version: int | None = Field(default=None, strict=True, ge=1)
    inputs_mapping: dict[str, Any]       # 必填；无入参也显式写 {}
    timeout: int = Field(default=600, strict=True, gt=0)
```

workflow_id 必须为合法非空工作流标识；version/timeout 不接受 bool 或字符串冒充整数。
`Node.config` 仍为通用字典；`inherit_input`、`input_map` 等未声明字段在统一保存校验
产生 `SUBWORKFLOW_CONFIG_INVALID`/422，直接构造配置模型产生 ValidationError。
DSL 解析不导入节点实现；配置结构校验不得实例化运行节点或编译图。节点 outputs 在保存时
从所选子快照同步；运行仅返回子流声明的 outputs，沿用中央输出校验和隔离副本。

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

    def build_graph(self, defn: WorkflowDefinition, *,
                    default_edges: dict[str, str] | None = None) -> BuildResult: ...
    # 步骤（顺序冻结）：
    #  1 create_state(defn)（§4.10）
    #  2 复用 topology：显式条件 body DAG、禁同图嵌套/越界/fan-out；
    #    普通回边环按 entry_point 或环外连接确定唯一入口，多入口拒绝；保留 V-22、
    #    CYCLE_NO_CONDITIONAL_EXIT / CYCLE_UNCONDITIONAL_EXIT / max_cycles 范围。
    #  3 add_node：业务执行单元（BaseNode.build_runnable；assign 为覆写例外）与
    #    loop cursor、join 等合成节点，具体隔离图配方由 §7 EXP 冻结。
    #  4 连边：条件出边 router_fn 按 Edge 顺序 evaluate_condition，首个命中即走；
    #    全不命中 → no_match_policy（raise=ConditionNotMatchedError / default_edges[source]）；
    #    同 source 混合普通边+条件边 → ValueError（沿用 v1）；多无条件出边 = fan-out（原生并行）
    #  5 loop 编译（AD-V2-15，见 §6 V-16）；dispatch 环 = 普通边直接成环（AD-V2-15 扩展，V-21）
    #  6 recursion_limit 计算

    def recursion_limit(self, defn: WorkflowDefinition) -> int:
        """Fix-01：返回 W + 1（本节下方冻结成本账本公式）。
           W = U + Σserial(1 + N*(B+1)) + Σparallel(3) + Σcycles(max_cycles*C)。
           私有账本统计所有实际生成的父图节点，区域互斥、合成节点不漏计。
           parallel body 子图单独使用 B+1；task 子流另算。registry 注入本值。"""

def build_initial_state(defn: WorkflowDefinition, payload: dict[str, Any],
                        *, secrets_env: Mapping[str, str]) -> dict[str, Any]:
    """run 引导纯函数（取代 VarPool.init_inputs/init_static）：
       input = 契约校验+默认值填充后的 payload 隔离副本；config = defn.config 隔离副本；
       secrets = {k: env/解析值}；sys = {trace_id, run_id, started_at}；
       state = {var: default}（v2.1.0，dispatch 环跨轮变量首轮安全的唯一保证）；
       output = {}；nodes__* = {}。作为 astream/invoke 的 input。"""
```

**Fix-01 原生配方与有限预算（Task 2，2026-09-24；EXP CLOSED）**

实测载体：`tests/unit/workflow/test_fix01_experiments.py`（原生 StateGraph，无项目编译器）。
配方：串行 loop 保留父图 cursor→显式条件 body→cursor；每 loop 独占游标/当前轮
outputs/meta/collected channel，不写全局 sys。结构化 fan-out 每个实际启动分支产生
一个稳定 completion 节点，`add_edge([completion_1, ...], join)` 建立屏障；条件分支
先收敛到共同末节点再发一个 token，不能把互斥候选节点同时加入等待列表。嵌套 fan-out
先完成内层 join；loop 分支仅退出 cursor 后发 completion。屏障在每次激活后自动复位。
并行 loop = dispatch→Send(instance wrapper)→finalize；wrapper 在所属 loop 信号量内
invoke 独立 body 条件子图，显式传递 config/checkpoint，并设置该子图自己的有限预算。
body 内仍为字典/统一输出闸门；只把完成实例的 `{iteration_index, outputs}` 发给父图
聚合 channel。空 items 从 dispatch 条件路由直接到 finalize（不能只返回空 Send 列表）。

冻结计算（以同一个拓扑分析结果生成私有编译成本账本；公开签名不变）：

```text
B(l) = loop l（serial 或 parallel）的 body DAG 最长可执行路径节点数（含 body 内合成节点）
N(l) = l.max_iterations
U    = 普通无环部分所有父图节点的单位成本之和；包括 bootstrap/output 投影（如另建
       节点）、completion、join、loop 外部 successor 等实际生成的合成节点；
       排除以下 serial/parallel/cycle 区域已计费的节点，START/END 不计节点成本
C(c) = 普通回边环 c 单轮展开后的全部父图节点单位成本之和，包含其内部嵌套
       fan-out 的 completion/join 等合成节点；不包含任何 loop 节点/body
W    = U + Σ serial l [1 + N(l) * (B(l) + 1)]
         + Σ parallel l [3]
         + Σ ordinary cycle c [defn.max_cycles * C(c)]
recursion_limit(defn) = W + 1
parallel body child_limit(l) = B(l) + 1
```

推导：普通节点/合成节点各占一次 superstep；同 superstep 的并行任务可以合占一步，
所以求和账本是保守上界，无需把并行串行化。串行初始 cursor 一次，每轮 body 最长
路径 B 次与返回 cursor 一次；最后 cursor 自身决定退出，不另加隐藏一次。parallel
父图 dispatch、整个实例包装、finalize 各一次（空项只两次，仍用三次保守计）；子图
步数独立，不乘 items 数、不以父预算替代子预算。普通环先把其内部合成节点加入 C，
再整体乘 max_cycles，不能只给业务节点乘系数。外部完成 token 独立计入 U，避免漏计
或双计。原生实测 `max(metadata.langgraph_step)=S` 时 limit=S 抛 GraphRecursionError，
limit=S+1 成功，因此需要严格不等式 `S <= W < recursion_limit`，末尾 +1 是终止检测
fencepost，不是任意“安全余量”；无基础 25 或极大常数。

适用前提：拓扑中的串行 loop、parallel loop 和普通环区域互不重叠；普通回边环有唯一
入口及可确定的一轮展开边界，每节点每轮最多一次（fan-out 各分支最多一次）。同图
loop 嵌套、body fan-out、loop 内回边、外部回路重新进入已完成 loop 均拒绝，后者使用
`LOOP_EDGE_BACK_TO_LOOP`；因此不能把含 loop 的 SCC 套用 C 公式。无法确定边界的复杂
普通环/歧义 join 按既有码拒绝，不额外拒绝已承诺的不等长/条件/独立 loop 分支。
max_cycles 的精确业务计数仍由 P8 负责；此式保证合法有限执行预算，并为不终止图提供
有限运行安全阀，不把 recursion_limit 冒充业务轮数。task 子流另算，不能隐式继承父
loop overlay 或父预算。恢复/重试可能重放节点副作用，本预算不保证恰好一次。

私有元数据至少记录：每个生成节点的 region/单位成本、每个 serial body 的 B/N、每个
parallel body 的独立 child_limit、普通环成员与 C/max_cycles、每个 fan-out 的分支
completion 集合及 join。分析器、编译器、`recursion_limit` 必须共享该账本；实现可用
私有 dataclass/字典，不添加公开 DSL 字段或改变 BuildResult。新增合成节点必须入账。
Task 8/9 必须经项目编译器复测 EXP 全矩阵、空字典覆盖/字段合并/输出闸门、私有游标、
并发重叠、交替分支清理、空项 finalize、超限零分发、排序及 checkpoint 恢复；Task 6
另验证 VarPool get/set/drain/overlay/scoped 的真实深副本边界。原生 EXP 不等于这些生产
回归已通过，也不表示 P3 checkpoint/audit 接线或 P4 子流完整交付。

**P6-02 根引导例外（v2.6.2）**：隔离目标引导仅要求被引用的业务数据与必要模拟上下文，
无关 workflow 必填输入可不提供；复用正式类型/默认/config/secrets/history/state 初始化规则，
不得改 `build_initial_state` 的公共签名或正式行为。所选节点经正式工厂与 BaseNode Runnable
执行，保留输出闸门、审计/tracing 与 deadline；body 模拟游标同时正确进入 NodeMeta。
实际子 task 仍完整 `build_initial_state` 与 registry 编译执行，不继承根替身/history/loop 游标；
根不计算整流最终 outputs/Answer。具体范围与预算见 spec §1/§4–5。

### 4.10 `app/workflow/state.py`

```python
def create_state(defn: WorkflowDefinition) -> type[BaseModel]:
    """v2 state 模型：
       sys/input/config/secrets：bootstrap LastValue；迭代游标按 loop/run/实例隔离，
         不得由多个 cursor 覆写全局 sys，也不能仅给 sys 添加 merge reducer。
       state__{var}：reducer=add → Annotated[list, operator.add]（assign 单元素追加），
         reducer=last → LastValue；写守卫保留。
       每普通节点 outputs/meta：LastValue dict，每次完整覆盖（包括空 dict）。
       task output：只合并正式output节点贡献，重复键即使同值也ContractMismatchError。
       chat output：保留终端同名投影及可选字段替换清理，不使用task冲突reducer（V-23）。
       loop outputs：dict，collected 单点维护完整列表或等价幂等增量，禁止完整列表反复 add。
       并行实例内部 outputs 始终为该实例字典；聚合 channel 可按 EXP 调整，
         不得把聚合 list 暴露成节点 outputs。不得机械要求所有聚合使用 add reducer。
       ConfigDict(extra="forbid")：channel 集合构造期冻结（EXP-G8 沿用）"""
```

v1 `StateModelFactory.create_state_model` 随 P2 切换日一并删除（v2.2.1 修正原「P6 清理」口径；测试删除前确认零引用）。

### 4.11 `app/workflow/registry.py`（v2 执行链）

`RunResult` 的唯一类定义在 `app/workflow/models.py`，与 `ExecutionLog` 同属共享数据层。
`app/workflow/registry.py` 从该模块导入并直接重导出原公开路径 `registry.RunResult`；
两条路径的类身份相同，以下字段、默认值、不可变性和 `duration_ms` 保持冻结。

```python
# app/workflow/models.py（唯一类定义）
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

# app/workflow/registry.py（直接导入并重导出 RunResult）
class WorkflowRegistry:
    def __init__(self, *, no_match_policy: Literal["raise", "default"] = "raise",
                 deps: NodeDeps | None = None,
                 max_nesting_depth: int = 3,
                 recorder: RunRecorder | None = None) -> None: ...
    # recorder=None → no-op（CLI 路径不受影响）

    def register_workflow(self, defn: WorkflowDefinition, *,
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

**P4 选版与期限（v2.5.0）**：`WorkflowRunner` 保留 §4.12 三个位置参数。
私有适配从本次运行持有的不可变父定义和 caller_label 取得子 pin/timeout，不能查询
父流最新版替代。宿主提前加载选定的可达版本快照并以私有隔离上下文传入；registry
不查询 DB。版本缓存不是快照真源，冷缓存/进程重启仍须能执行同一指定版本。
同一 run 可同时调用同一子流的不同版本；版本不存在、未钉选均报错，不回退最新版。
CLI/直接 registry 路径必须显式加载所需版本；不自动连接数据库或内存改绑。

子流从调用开始用单调时钟计算期限；取自身 timeout 与祖先子流期限的较早者。
期限只沿本调用链传递，平行兄弟及其他 run 不共享可变期限。业务节点启动前/返回后、
loop 调度及子流进入/返回边界检查；超时不再启动后续业务节点，已启动任务等待实际返回，
超期结果不得发布为成功，相关子 run/父调用节点以既有 NestedWorkflowError 路径记 failed。
已完成节点保留真实状态；不新增审计终态，不以线程等待超时假装任务已结束。
这不是到点强杀或整体工作流 features.timeout 的实现，不改变 HTTP/沙箱等节点自身超时。

**P6-02 隔离执行（v2.6.2）**：上述正式 registry 公共执行链不变。私有单节点入口持有
隔离根草稿、请求内存 recorder 与请求专属 registry；active definition、运行栈（根深度 1）、
trace/collector/deadline 均按请求设置并成对 reset。子流只从本次已装配 pin 快照取定义，
不回退 DB/YAML 最新版、不修改进程全局 registry/缓存。调试根的总期限按 spec §5 约束，
祖先期限不能被子调用延长；不向正式 task/chat 引入新的总 timeout 承诺。

### 4.12 `app/workflow/ports.py`（扩展；仅 import 本包共享数据模型）

```python
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol
from app.workflow.models import RunResult

# ---- v1 三个 Callable 别名保留（不破坏既有注入）----
ChatModelFactory = Callable[[str, dict[str, Any]], Any]
WorkflowRunner = Callable[[str, dict[str, Any], str], dict[str, Any]]
ToolResolver = Callable[[list[str] | None, list[str] | None], list[Any]]

# ---- v2 Protocol / 数据类 ----
class RunRecorder(Protocol):
    """引擎层审计端口。正式宿主注入 DB，P6-02 注入请求内存实现；禁引擎依赖宿主。"""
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

`RunContext` / `NodeMeta`（dataclass；v2.4.0 增 input_data / meta，其余冻结字段不变）：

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
    input_data: dict[str, Any] = field(default_factory=dict)
    # 每个 run 自己的实际输入隔离副本；DB recorder 负责脱敏/截断，不允许子流继承父输入。

@dataclass
class NodeMeta:
    attempt: int = 1
    iteration_index: int | None = None
    sub_run_id: str | None = None       # subworkflow 节点 -> 子 run
    span_id: str | None = None
    tokens: dict[str, int] | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    # loop 上限告警：{"warnings": ["loop_max_iterations_hit"]}；保持与业务 outputs 分离。
    execution_id: str | None = None     # v2.6.1：每次节点/loop activation 的独立身份

@dataclass
class RunEvent:                          # P6 EventSink 载荷
    type: str                            # run_started | node_started | node_finished |
                                         # run_finished | answer_delta | answer_reset
    run_id: str = ""
    node_key: str | None = None
    node_type: str | None = None
    outputs: dict | None = None
    iteration_index: int | None = None
    duration_ms: float | None = None
    status: str | None = None
    execution_id: str | None = None
    workflow_id: str | None = None
    workflow_version: int | None = None
    root_run_id: str | None = None
    parent_run_id: str | None = None
    parent_node_key: str | None = None
    sub_run_id: str | None = None
    attempt: int | None = None
    error: str | None = None
    content: str | None = None
```

**P6-01B 事件顺序与隔离（v2.6.1）**：上述追加字段均有默认值，旧位置参数、
`EventSink.emit`、`NodeDeps`、`RunRecorder`、`RunContext` 及 registry 公开执行签名不变。
`start_run/start_node` 审计调用之后发对应 started，`finish_node/finish_run` 审计调用之后
发对应 finished；审计或事件端口故障不改变业务状态。普通节点、每次 loop activation、
并行 Send 与子流每次执行均以 `execution_id` 配对；`attempt`、`iteration_index`、
`sub_run_id` 不代替身份。节点审计既有 `meta` JSON 保存 execution_id，不新增列；历史
行无此键时用原审计行 ID。子流独立 run，共享 root_run_id 并带父链。进程共享
registry/编译节点不得保存请求级 sink，运行级 ContextVar 须成对 reset；具体帧投影和
验收见获批 [Spec-P6-01B](spec-p6-01b-sse.md) §2.1–2.2。

**P6-02 内存 recorder（v2.6.2）**：端口与 RunContext/NodeMeta/RunResult 所有字段/签名不变，
根及实际子流均注入同一请求专属内存实现，不允许从 deps 回退到 DbRunRecorder。正式入口继续
DB 审计，V-18 容错不变；调试记录故障只标过程不完整，根真实终态须可返回。使用实际
execution_id、loop activation/Send/父子链配对，收集时控制条数与投影字节；未获得 finish
的已启动记录仍 running，不伪造状态或树节点。只随本次响应返回，完成后释放、无历史查询；
不注入持久化 checkpointer、真实会话或 SSE 缓冲。tracing 要求仍有效。

### 4.13 `app/workflow/migrate.py`（已作废 —— v2.2.0 ①）

**本节整体作废**：迁移器于 2026-09-22 经用户裁决**整体删除**（无线上业务数据、无历史包袱，破坏性改造优于兼容层）。

- 不存在 `app/workflow/migrate.py`，也不存在 `MigrationReport` / `migrate_v1_to_v2`；`M1..M14` 自动转换规则表随之一并作废。
- `MIGRATION_MANUAL_LOOP` / `MIGRATION_INHERIT_INPUT` / `MIGRATION_PLAINTEXT_SECRET` 三个 issue 码取消（§4.5）；`status` 枚举无 `needs_migration`（§4.1）。
- 存量 v1 定义**不迁移**：需要保留的流以新 DSL **手工重建**（含 sdn 巡检流，已按 spec-p8 dispatch 规范形态重写，见 §12 第 7 项）。
- 手工循环的规范形态 = `state`(reducer=add) + `assign` 唯一写入口 + 条件回边（V-19/V-21/V-22，样例见 spec-p8 §2.5）。
- DB 侧不保留双规范：切换 revision（`r5a8c2e9d4f1`）直接删除 legacy 定义表并重建（§4.17），无回填、无双写、无影子期。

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

P4 补充：上述签名不变。保存期私有遍历按 `(id, version)` 选择后继，逐路径使用
规则；不能把不同版本/不同分支的边合并成一个 ID 图而造成假环或假超深。
环以路径中 workflow_id 重复为准，根深度为 1；运行守卫复用相同纯规则。
所有声明的子流调用均参与静态检查，不因条件分支可能不执行而豁免。

### 4.15 `app/workflow/outputs_contract.py`（spec-p5 §3；运行期入参/出参契约校验，返回 FieldError——区别于保存期 ValidationIssue）

```python
class FieldError(BaseModel):
    field: str
    message: str
    code: str = "FIELD_INVALID"

def validate_inputs(defn: WorkflowDefinition, payload: dict) -> list[FieldError]: ...
    """task 执行前入参契约纯检查（key/type/required/default 规则）；不修改 payload。"""

def validate_outputs(defn: WorkflowDefinition, output: dict) -> list[FieldError]: ...
    """task/chat 声明出参契约的纯检查；缺失/多余/类型不符均报错。"""

def extract_answer(defn: WorkflowDefinition, pool_snapshot: dict) -> str: ...
    """chat 回复出口（优先级）：
    1 outputs 契约含必填 answer:str -> output.answer，不满足时失败且不回退
    2 is_answer: true 的 LLM/react 节点 -> 最后实际完成者的文本结果
      （LLM=response，react=result；无效结果不回退更早候选）
    3 无有效出口 -> ValueError（保存期/发布期已拦截静态缺口，运行期兜底）"""
```

**P5 字段与 Answer 运行语义（v2.6.0）**：`FieldError` 按字段稳定排序，
`validate_inputs/outputs` 不修改调用者数据；私有标准化入口与 `build_initial_state`
共用校验及可选字段 default 的隔离副本规则。`required=true` 即使声明 default 也必须
显式传值；仅缺失的可选字段可取 default。拒绝多余键；递归检查 `object.fields`，
`json` 保持黑盒；bool 不充当 int/float，int 可满足 float。chat Answer 还须是
`strip()` 后非空的字符串，返回原字符串；HumanMessage 当前内容只接受非空纯文本，
非字符串/多模态内容不隐式拼接。task 输出校验在图完成后、
`finish_run` 前执行，违约使 run 和审计均为 failed。chat 声明的输出也复核；其最终
回复写入既有 `RunResult.output.answer`，不扩展公开结果模型。`is_answer` 候选由每个
run 独立的线程安全收集器按实际完成顺序记录，不能靠节点声明顺序、执行日志或最终
私有 channel 猜测；并行/loop 重复执行同样适用。收集器在 finally 清理，不跨 run 共享。

### 4.16 `app/workflow/api.py`（端点变更）

> **Fix-01 当前语义**：服务端启动/GET/执行只从 DB 三表取得已提交定义，不扫描或回退 YAML；
> DB 整体不可用报服务不可用，损坏行逐项定位。启动仅反序列化，不实例化节点或编译图。
> PUT 保存草稿不编译，首次执行指定版本才编译，成功缓存 `(workflow_id, version)`；失败不缓存，
> 不影响其他定义。新版本不得原地修改 active run 持有的定义/图；查询返回值隔离；并发首次
> 编译不得发布半初始化缓存。显式 register_workflow 立即编译端口保留。
> **P1 的未编译 execute=409 已撤销**；编译失败沿用现有 execute 脱敏错误信封。
> 同步 Session 接口保留；async 路由的 DB/文件阻塞适配须在执行器 worker 中运行。
> **P6-02 定向例外（v2.6.2）**：登录用户单节点根可使用提交的临时草稿，依据的保存快照仍须存在；
> 该草稿不是已保存版本，不更新 DB/global registry。子流仍 DB 不可变 pin 真源；其他入口保持上述规则。
> **P6-03 定向例外（v2.6.3）**：两个片段接口读取提交的当前草稿；合法 ID 的全新未保存根也可用，不要求根保存版本存在。子流 pin 和必要宿主事实仍来自 DB 已提交数据；此例外不扩展到正式运行或 P6-02。

| 端点 | 变更 |
| --- | --- |
| `GET /workflows` | 当前 DB 定义摘要，按 workflow_id 排序；registry 仅为缓存，不覆盖 DB 真源 |
| `GET /workflows/{id}` | 从三表一致性重建完整 DSL（format=json\|yaml）；未知 ID → 404，无磁盘 fallback |
| `PUT /workflows/{id}` | DSL 解析 → validate_definition/既有安全守卫 → DB 事务分配版本并保存三表/不可变 draft 快照 → commit → 权威回读并发布未编译定义、尽力更新镜像（两者失败互不阻断）。即使正文与上次相同也创建新 draft；200 data 仍为完整 DSL；DB 失败 rollback/500，镜像失败仅 metadata 告警 |
| `POST /workflows/validate` | Spec03（§4.21）：登录用户无写入预检，仅接收 `{definition,consumer?,accepted_types?}`；独立 `workflows_validate` 限流键。成功 200 data=`{definition,catalog,warnings,candidates?}`，无consumer定向省略candidates；失败 422 `data.metadata.issues` 为 `{field,message,code}` 清单。认证/授权沿用 401/403，DB 不可用为 503 |
| `POST /workflows/{id}/tasks` | 新（P5）：body = inputs 对象（不解包 `input`）→ `{outputs, run_id, workflow_version, duration_ms}`；422 字段级；kind=chat → 409；当前定义可为 draft |
| `POST /workflows/{id}/tasks/stream` | P6-01B：同 `/tasks` body/当前定义及子流 pin 闭包，登录用户、独立 `workflows_tasks_stream` 限流；开流前 404/409/422/503，无 run；成功返回 `text/event-stream`，一次执行 |
| `GET /workflows/{id}/tasks/updates?task_id=&cursor=` | P6-01B：登录用户、独立 `workflows_tasks_updates` 限流；创建者且 workflow_id 匹配才可补读；未知/越权 404，负 cursor 422，缓存不可读 503 |
| `POST /workflows/{id}/publish` | 新（P5）：登录用户发布当前定义；门禁通过后同事务新建 published 快照并更新当前定义 → `{version, published_at}`；仅当前版已发布且期间无 PUT 时原版 + `no_change=true`；422 门禁清单 |
| `GET /workflows/{id}/versions` | 新（P5）：从不可变快照读 version/kind/created_at/comment/status，version 倒序、稳定分页；不从 YAML 推断 |
| `GET /workflows/{id}/catalog` | 新（P2）：`VariableCatalog` |
| `POST /workflows/{id}/execute` | DB 当前版本懒编译并执行，未知 ID → 404；不再采用 P1 未编译 409。P5 起 task 与 /tasks 共用内部执行服务并加 `Deprecation: version="workflow.execute"`，chat → 409，一个周期后移除（原定边界不变） |
| `GET /workflows/{id}/runs?root_run_id=` | 新（P3）：run 树；详情含 `nodes[].sub_run_id` |
| `GET /runs?session_id=` | 新（P3）：**全局端点**，跨 workflow 查会话数据流（按 session 聚合 run 树） |
| `DELETE /workflows/{id}` | 先提交定义三表删除，再清当前 registry/cache、尽力删镜像；保留快照与 run 历史，同 ID 重建续号。被引用 → 409 + 影响面仍由 P4 交付 |
| `POST /workflows/{id}/nodes/{key}/debug/prepare` | P6-02：登录用户，完整草稿目标预检、所需引用/类型/默认值、相关自动 pin/hash/limits；无执行、无写入 |
| `POST /workflows/{id}/snippet` | P6-03：登录用户，只读导出当前草稿选区，完整 loop/内部边/布局/依赖，副本自动 pin；无保存或执行 |
| `POST /workflows/{id}/snippet/prepare` | P6-03：登录用户，只读重验片段/显式绑定，确定性改名、隔离补丁、草稿诊断及输入 hash；无应用或执行 |
| `POST /workflows/{id}/nodes/{key}/debug` | P6-02：登录用户，临时草稿/hash/字面替身/模拟上下文重新校验后仅执行目标；一次 JSON 的真实状态/脱敏输出/内存过程 |

**P3 会话审计权限（v2.4.0）**：上述 run 树/会话端点及既有 run 列表和详情均须鉴权。
所有用户仅可查自己会话的记录及其子流。权限不得因换用 workflow_id、
root_run_id 或 run_id 绕过。非会话运行沿用既有访问策略；未知或无权访问的记录不泄露内容。

**Fix-01 新路由**：`POST /workflows/sync`（在动态 ID 路由前登记），沿用 API 前缀、
登录鉴权、DB 依赖、统一响应信封和独立 `workflows_sync` 限流键；不接收任意路径。
`data` 为 §4.17 `WorkflowSyncReport`。请求 DTO 单点定义于 `api.py`：

```python
class WorkflowSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_ids: list[str] | None = None
    dry_run: bool = False
```

null/省略 ID = 当前 DB ID 与受管理镜像 ID 的并集；非空列表去重后稳定按 ID 排序。
空列表/非法 ID（含不安全路径）→ 422。dry-run 仅比较，DB/registry/文件/版本零写入。
批量完成 → 200（单项失败隔离，ok=false）；DB 整体不可访问 → 503，不能伪装成成功空报告。
401/403/422 沿用现有鉴权/格式语义。仅执行一次，不隐含后台重试或定时任务。
PUT 镜像失败 metadata.warnings 冻结为列表，每项 `{code: "WORKFLOW_MIRROR_SYNC_FAILED", workflow_id: str, version: int}`；
data 仍为已提交完整 DSL。失败日志事件
`workflow_mirror_sync_failed`，不回显异常原文、服务器路径或凭据。

422 报文红线：`message` 走 `_redacted_summary`，**不得回显密钥输入值**（R5）；字段级明细只出现在 `metadata.issues`，
其 `message` 由校验器生成（含节点 key + 完整路径 + 违例规则），同样不得包含用户提交的密钥明文。

**P5 API 细则（v2.6.0）**：三个新增端点和旧 `/execute` 均须鉴权、独立限流，沿用
`{code,message,data}` 统一信封；422 的字段或发布门禁清单位于 `data.metadata.issues`，
每项 `{field,message,code}`。`/tasks` 输入 422 发生在 run 创建前；输出违约返回
脱敏错误并保留 failed run。`/publish` 允许省略 body 或仅传 `{comment}`。
`/versions` 沿用 `page`/`pageSize`（默认 1/20，最大 100）与既有 PageResult。
旧 `/execute` 的弃用头始终提供，不配置固定下线日期时不发送虚构的 Sunset。
AgentApp chat 必须执行其发布时所钉的最新已发布 chat 快照；旧已发布 App 的 pin
若为空，运行时拒绝并要求重新发布；工作流已删除也不得仅凭历史快照启动日常会话。
**绑定期门禁（v2.6.5，§12-10）**：`engine="workflow"` 的 App 在创建与改绑时即校验
`workflow_id` 指向**存在、`kind=chat` 且 `status=published`** 的定义，否则 422 且
不写入、不递增 `version`；`engine="deepagents"` 忽略该字段。宿主经 `workflow_bridge`
门面读取工作流事实，API 不直查他模块模型。发布期仍按上句重新钉选，绑定期通过不构成
发布承诺：目标后续被取消发布或转换类型时，需重新发布 App 才能继续服务会话。

**P6-01A 预检（2026-09-28）**：`POST /workflows/validate` 与 PUT 共用 DSL 解析、节点安全、
`provider_ref` 可用性、引用、子流依赖和自动 pin 校验，读取同一类数据库事实快照。
成功 `definition` 是隔离的规范化预览副本，可显示自动钉选的子流版本；它不是已保存版本或提交承诺。
`catalog` 是该副本的 `VariableCatalog`；`warnings` 为本次校验提示。结构错误与节点安全守卫
分别使用 `DSL_SHAPE_INVALID`、`NODE_POLICY_INVALID`；`provider_ref` 可用性错误使用
`NODE_POLICY_INVALID`，同样给出脱敏的字段级
issue。所有 422 issue 的 `field` 使用 `/` 分隔 DSL 路径，`message` 不回显提交值或凭据；
PUT 对同一错误也使用相同定位形态。预检成功或失败均不写定义、快照版本、引用、审计、镜像或
registry，不分配版本。PUT 独立重新校验并在原持锁事务内提交，不能复用预检结论。

**P6-01B SSE 与缓存（v2.6.1，获批范围已实现，验证见报告）**：`/chat/stream`、
`/chat/stream_async`、`/chat/updates`、`/chat/task_status` 保留原路径与会话所有权；
两个 chat 启动入口共用 workflow 帧投影、Answer 校准、任务缓冲与一次执行语义，
异步入口返回 task_id 后由 updates 补读，未知过程 chunk 不得作为 `message`。
只有已发布、版本钉选、DSL `features.streaming=true` 的 workflow App 启用增强；
deepagents/streaming=false 的现有消息兼容。显式 task stream 始终给节点进度。
新补读入口不得以 task_id、run_id 或 root_run_id 绕过 §4.16 的会话审计权限；
task 补读须核对创建者及 workflow_id，不按用户名授予例外。

宿主 `StreamEvent` 追加 `run_started`、`node_started`、`node_finished`、
`run_finished`、`answer_delta`、`answer_reset`、`answer_final`、`task_result` 帧，
保留现有 `task_init/error/done/message/tool_call/summary/interrupt`。每帧为一条 JSON
`data:`，在缓存写入前分配任务内自 `task_init.seq=0` 递增的 seq，身份为
`(task_id, seq)`。started/finished 以 `run_id + execution_id` 配对；节点
`display_kind=llm` 当且仅当类型是 llm，其余为 tools，节点 outputs/error 与
`workflow_node_runs` 一样脱敏、截断 10,000 字符；task_result 则保留完整业务
outputs。并行节点按实际完成次序发，loop 轮次与子流父链可见；P8 dispatch 精确
业务轮次不在本阶段伪造。chat 的 Answer 与节点过程分离：仅可静态证明唯一外层终端
`is_answer` LLM 直接产出回复、且未声明 `outputs.answer` 的路径用真正模型 stream
产生增量；至少两个非空可展示文本片段才发 delta，其他拓扑/单片段完成后一次发
权威 `answer_final=RunResult.output.answer`。重试/失败清除部分 Answer，最终帧
替换增量文本，wrapper 消息不得重复显示。

`run_finished.status` 是业务 run 终态；`done.status` 是整轮交付终态，可因内层
run 成功但外层等待完成的 checkpointer/结果投影失败而不同。`done` 在后台处理
完毕时仅生成一次，已知根业务终态时含 `workflow_status`，根 run 未启动时省略；
传输断开/队列满/缓存不可用时不承诺客户端收到它，只能走有权审计。开流前先
完成鉴权、kind、输入及缓存初始化；任务元数据、task_init、
`replay_state=pending` 和 3600 秒安全 TTL 原子写入并确认，随后独立后台 pump
启动，才返回 StreamingResponse。初始化失败 503 且不运行；开流后缓存故障
不改业务结果。运行中每 60 秒续期，完成后 300 秒 TTL。事件 append 首次失败
或确认不明后停止后续缓存写，在线事件继续带原 seq 并提示缺口；本地粘性故障
禁止标 complete。只有全部帧写入已确认，且 `done` 与
`replay_state=complete` 原子写入并可读，跨进程补读才宣称完整。updates 返回
`{events,status,next_cursor,replay_state,replay_incomplete,run_id}`；
`replay_state=pending|complete|incomplete`，pending 不代表完整，心跳失效/过期
返回 incomplete 或 503。客户端按最后**连续已展示**的 seq 补读，并按身份去重；
慢消费者队列满则断开该连接、不阻塞 run。`/chat/updates` 同样给出完整性字段。
完成态长期真源仍是既有审计，不建 Think 表。详细字段、错误和验收见
[Spec-P6-01B](spec-p6-01b-sse.md) §2–3。

**P6-02 HTTP/生命周期细则（v2.6.2，已批准、未实施）**：两个入口使用
`get_current_user`，独立 `workflows_node_debug_prepare`/`workflows_node_debug` 限流键，
默认各 `20 per minute`。请求/结果 DTO 单点定义在宿主 `app/schemas/workflow_debug.py`，
复用 WorkflowDefinition；精确字段/枚举见 [P6-02 spec](spec-p6-02-single-node-debug.md) §3。
根当前 ID 须存在，path/key 与草稿相符；依据的旧保存版本允许，未保存草稿明确标
`temporary_draft`，hash 不替代鉴权或 execute 复核。prepare 固化相关 pin，仅返回隔离副本；
execute 不自动选新版本，读取事务结束后用同批隔离事实执行，不影响全局 registry。

入站字节解码前限额，默认 2 MiB；执行前认证/输入/能力事实问题用 401/403/429/404/413/422/503，
无节点执行。启动后业务失败仅此入口用 HTTP 200/`data.status=failed`，宿主协议故障仍可 500。
等待一次 JSON 结果；没有 SSE、Valkey、历史/补读、自动重跑。断线后 worker 继续到真实结束再释放。
前端请求用本次预算加 15 秒，关闭执行请求现有 401 自动认证重发，其他请求默认不变；
草稿/节点/工作流改变或面板关闭使旧成功/错误响应失效，不将样例或结果持久化到浏览器。

`WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS` 默认 600 秒，总预算取其与草稿 features.timeout 的较小值；
正式节点/子流更短限制仍有效，soft deadline 不强杀同步调用、超期返回不得 success。
输入 `WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES`、过程 `WORKFLOW_NODE_DEBUG_MAX_PROCESS_BYTES`、
最终结果 `WORKFLOW_NODE_DEBUG_MAX_RESULT_BYTES` 各默认 2,097,152 字节；
`WORKFLOW_NODE_DEBUG_MAX_PROCESS_NODES` 默认 1,000 次 activation，均正整数、宿主注入。
收集时有界、按紧凑 UTF-8 JSON 投影计预算；根终态/摘要另有界保留，超限明确省略/不完整，
不改业务状态。统一审计脱敏与单文本截断（inputs/meta 500、outputs/error 10,000），
投影问题/身份配对也不能无界；非 JSON 值明确省略，不改变执行原值或输出契约。
不写定义/版本/引用/审计/镜像/聊天/checkpoint，不变更正式 retention；工具实际副作用、
部署 tracing 和第三方内部资源不属于可撤销/硬内存上限承诺。完整验收以 spec §7–9 为准。

### 4.17 `app/workflow/store.py` / DB 模型（Alembic）—— 五表布局，定义三表 = 唯一真源

> **v2.2.0 ②（2026-09-22 裁决，P1 已落地）**：原「加列 + body YAML 为磁盘真源」方案作废。
> 现存 schema-1 定义表（`workflow_definition` / `workflow_node` / `workflow_edge` / `workflow_run`）
> 由 revision **`r5a8c2e9d4f1`**（down_revision `q2e5f7g9h3i4`）**整体删除并重建**为下列五表 +
> 快照表 `workflow_version` + P4 的 `workflow_reference`。**无数据回填、无双规范共存**（迁移器已删，§4.13）。

**布局总览（五表）**

| 分组 | 表 | 职责 |
| --- | --- | --- |
| 定义（3 张，**唯一真源**） | `workflows` | DSL 文档头：所有顶层字段全列化 |
| | `workflow_nodes` | 每节点一行：key/type/name/inputs/config/outputs/is_answer |
| | `workflow_edges` | 每边一行：source/target/condition(ConditionTree JSON)/label |
| 审计（2 张） | `workflow_runs` | run 树（root/parent/session/trace + P3 全列） |
| | `workflow_node_runs` | 每节点执行一行（attempt/iteration/sub_run/inputs/outputs/tokens…） |
| 附属 | `workflow_version` | 不可变版本快照（每次成功保存写一行） |
| | `workflow_reference`（P4） | 子流引用关系，供 DELETE 影响面分析 |

```
workflows（定义头，全列 = DSL 全字段）：
  workflow_id    VARCHAR(64) PK           -- 与 YAML 文件名 stem 一致
  schema_version VARCHAR(8)  NOT NULL DEFAULT '2'
  kind           VARCHAR(8)  NOT NULL DEFAULT 'task'
  name           VARCHAR(128) NOT NULL DEFAULT ''
  description    TEXT NOT NULL DEFAULT ''
  status         VARCHAR(16) NOT NULL DEFAULT 'draft'   -- 无 needs_migration（v2.2.0 ①）
  entry_point    VARCHAR(128) NOT NULL
  version        INT NOT NULL DEFAULT 1                 -- 快照 max+1 的冗余值，非独立计数器
  inputs         JSON NOT NULL DEFAULT '[]'             -- list[FieldDef]
  outputs        JSON NOT NULL DEFAULT '[]'             -- list[FieldDef]
  features       JSON NOT NULL DEFAULT '{}'             -- FeaturesConfig
  config         JSON NOT NULL DEFAULT '{}'             -- 流级静态常量
  secrets        JSON NOT NULL DEFAULT '{}'             -- dict[name -> SecretRef]，仅存 env/provider 引用（R5）
  state          JSON NOT NULL DEFAULT '{}'             -- dict[key -> StateVar]（type/default/reducer）
  ui_layout      JSON NOT NULL DEFAULT '{}'
  max_cycles     INT  NOT NULL DEFAULT 25
  body           TEXT NULL                              -- 渲染后的 YAML 镜像（运行态产物，非真源）
  content_hash   VARCHAR(64) NOT NULL DEFAULT ''        -- sha256(body)，磁盘/DB 比对用
  scope          VARCHAR(16) NOT NULL DEFAULT 'user' 索引
  created_at / updated_at TIMESTAMPTZ NOT NULL

workflow_nodes（每节点一行）：
  id PK autoincrement
  workflow_id VARCHAR(64) NOT NULL FK workflows.workflow_id ON DELETE CASCADE 索引
  name   VARCHAR(128) NOT NULL      -- 存 node key（NODE_KEY_RE），非展示名
  label  VARCHAR(128) NOT NULL DEFAULT ''  -- 存展示名 node.name
  type   VARCHAR(64)  NOT NULL
  config JSON NOT NULL DEFAULT '{}'
  inputs JSON NOT NULL DEFAULT '{}'       -- 统一值语法（{ref:} / ${} 模板 / 字面量）
  outputs JSON NOT NULL DEFAULT '[]'      -- list[FieldDef]
  is_answer BOOL NOT NULL DEFAULT false

workflow_edges（每边一行）：
  id PK autoincrement
  workflow_id VARCHAR(64) NOT NULL FK workflows.workflow_id ON DELETE CASCADE 索引
  source VARCHAR(128) NOT NULL
  target VARCHAR(128) NOT NULL            -- 节点 key 或字面量 "END"
  condition JSON NULL                     -- ConditionTree dict；无条件边为 NULL
  label  VARCHAR(128) NULL                -- 稳定 path_map 键 + 画布展示标签

workflow_version（不可变快照，P1 交付，预埋 P4/P5）：
  id PK autoincrement
  workflow_id VARCHAR(64) NOT NULL 索引
  version     INT NOT NULL
  body_hash   VARCHAR(64) NOT NULL
  body        TEXT NOT NULL
  created_at  TIMESTAMPTZ NOT NULL / created_by VARCHAR NULL / comment VARCHAR(512) NULL
  UNIQUE (workflow_id, version)           -- 无 UPDATE 路径

P5 版本状态（v2.6.0）：每次 DB PUT 同事务创建正文 `status=draft` 的快照，
当前定义 `status/version` 指向该快照；publish 与 PUT 共用同 ID 跨进程协调，先在
同一事务事实下完成门禁，再以 `max(version)+1` 创建正文 `status=published` 的新快照，
同时更新三表，提交后权威回读并尽力刷新 registry/镜像。不得调用会自行提交的公开
`save_version_snapshot` 将 publish 拆成两个事务。无 intervening PUT 的重复 publish
不写 DB、引用投影、registry 或镜像；即使传入新 comment，也不改旧快照。
`published_at` 取新 published 快照的 `created_at`。读历史版本时校验 body/hash、
workflow_id/version/status；坏快照 fail-fast，不跳过后另选版本。P4 发布依赖按
所钉快照的 status 判断，父子流当前 draft 不使旧 published pin 失效。

AgentApp 以保留数据的增量迁移新增 nullable `workflow_version`，仅 `engine=workflow`
使用；发布 workflow App 时持有与工作流 PUT/publish 相同的 workflow ID 锁，
在锁内校验并选取最新 published chat 快照且提交 App pin；锁内选取为“最新”的
线性化边界。发布指纹与运行时缓存指纹均包含 `workflow_id`、所钉
`workflow_version`、所选快照 `body_hash`；相同正文的新版本重发 App 仍更换缓存
身份。deepagents 原有指纹算法不变。以后只有 App 再发布才换 pin。按 pin 加载根
定义及已钉子流闭包；旧 App 空 pin 不回退当前定义。`/tasks` 与旧 task
`/execute` 仍执行当前定义。
`AgentAppRead` 增加只读 `workflow_version: int | null`，投影 ORM 中已钉版本；
deepagents App 返回 null，创建/PATCH 请求不接受该字段。

workflow_reference（P4，本轮未建）：
  id PK autoincrement
  workflow_id VARCHAR(64) NOT NULL FK workflows.workflow_id ON DELETE CASCADE 索引（当前父流）
  referenced_id VARCHAR(64) NOT NULL 索引
  referenced_version INT NOT NULL
  node_key VARCHAR(128) NOT NULL
  UNIQUE (workflow_id, referenced_id, node_key)

workflow_runs（审计 run 树，P1 建表含 P3 全列，P3 只做读写）：
  id PK autoincrement
  workflow_id VARCHAR NOT NULL 索引
  run_id      VARCHAR NOT NULL 唯一索引
  status      VARCHAR NOT NULL            -- running | success | failed
  input_data / output_data JSON NOT NULL
  error_message TEXT NULL
  execution_logs JSON NOT NULL            -- 兼容旧逐节点日志数组
  duration_ms FLOAT NOT NULL DEFAULT 0 / node_count INT NOT NULL DEFAULT 0
  created_by VARCHAR NULL
  root_run_id VARCHAR NULL 索引            -- 根 run 时 = run_id
  parent_run_id VARCHAR NULL / parent_node_key VARCHAR(128) NULL
  session_id VARCHAR NULL 索引 / trace_id VARCHAR NULL
  workflow_version INT NOT NULL DEFAULT 1
  kind VARCHAR(8) NOT NULL DEFAULT 'task'
  mode VARCHAR(16) NOT NULL DEFAULT 'release'      -- debug | release | single_node
  trigger VARCHAR(16) NOT NULL DEFAULT 'api'       -- api | chat | subworkflow
  definition_snapshot TEXT NULL
  created_at TIMESTAMPTZ NOT NULL 索引

workflow_node_runs（审计节点行，P1 建表；P3 增 meta 列并填充）：
  id PK autoincrement
  run_id VARCHAR NOT NULL FK workflow_runs.run_id ON DELETE CASCADE 索引
  node_key VARCHAR(128) NOT NULL / node_type VARCHAR(64) NOT NULL
  attempt INT NOT NULL DEFAULT 1 / iteration_index INT NULL / sub_run_id VARCHAR NULL 索引
  status VARCHAR(16) NOT NULL
  -- start_node 为 running；finish_node 为 success / failed
  inputs JSON NOT NULL（脱敏 + 每键截断 500）/ outputs JSON NOT NULL（截断 10000）
  error TEXT NULL / span_id VARCHAR NULL
  started_at / finished_at TIMESTAMPTZ NULL / duration_ms FLOAT NULL / tokens JSON NULL
  meta JSON NOT NULL DEFAULT '{}'           -- v2.4.0：节点审计元数据，含 warnings
  created_at TIMESTAMPTZ NOT NULL
```

P3 仅为 `workflow_node_runs.meta` 新增保留数据的增量 migration，既有行默认 `{}`；
其余 P1 审计列不重建、不清表、不回填运行历史。该字段经与审计输入输出一致的脱敏边界后落库。

**P4 引用服务（v2.5.0，宿主 store 适配）**：

```python
class WorkflowReferenceImpact(BaseModel):
    workflow_id: str
    node_key: str

def rebuild_references(session: Session, workflow_id: str) -> None: ...
def assert_deletable(session: Session, workflow_id: str) -> list[WorkflowReferenceImpact]: ...
```

前者读取本事务内已 flush 的当前定义，替换其直接引用投影，不自行 commit/rollback；
后者只读查询影响面，按 workflow_id/node_key 去重排序；非空由路由映射到 409，
统一响应信封的 `metadata.referenced_by` 为上述对象列表。间接引用的对象指向当前根定义中
通往被删目标的第一跳节点；历史中间节点不冒充当前定义节点。

表只投影当前父定义的直接引用，不为每个历史父版本建行；删除检查必须沿所选历史快照
继续展开，保护全部当前定义可达依赖。纯历史不可达引用不阻止删除；历史回放可解析
保留快照，但当前日常入口仍拒绝已删除 ID。新保存不得把已删除 ID 重新纳入依赖链。
引用检查/重建与定义、快照保存处于同一一致事务；并发父保存/子删除以及相互引用的
并发保存必须跨进程协调，使最终结果等价于某个串行顺序。现有单 ID 锁单独不足以保证
跨 ID 关系；协调同时覆盖直接 store 入口，不能只保护 API。失败无新快照、引用或镜像。
提交后的缓存/镜像仍按既有尽力发布规则处理，不能重复保存来取告警。

P4 迁移只新增引用表/约束/索引，保留既有定义与全部历史；引用是可重建投影，不改写
历史快照来补 pin。既有当前定义需要投影重建，未完成重建或遇损坏/未钉选链时，删除检查
必须以当前定义和快照复核或明确拒绝，不能把空引用表当作无依赖。修复经正常 PUT 新建版本。

**store 冻结签名与语义（Fix-01 已实现；最终证据见验收记录）**

```python
def save_definition(definition: dsl.WorkflowDefinition, *, session: Session | None = None) -> Path:
    """公开参数名保持现有 definition（旧文档 defn 为简写，不授权代码改名）。
       session 非空：同 ID 跨进程协调下分配快照 max(version)+1（无历史为 1），
       忽略客户端 version；先定版本，再渲染规范 body/hash；三表及快照同事务 commit。
       DB 失败 rollback，不更新 registry/磁盘；成功后尽力原子更新镜像。
       返回目标 Path；镜像失败只告警，Path 不保证存在。宿主负责提交后权威回读注册；
       私有保存结果可携带版本/告警，不能再次保存来获取 metadata。
       session=None：显式离线只写文件，文件失败报错；引擎不自持连接。"""

def load_definition(session: Session, workflow_id: str) -> dsl.WorkflowDefinition:
    """**从定义三表拼装重建** DSL（不解析 body）；未知 id 或行损坏 → `ValueError`（fail fast，
       pydantic ValidationError 本身即 ValueError 子类）。
       原 v1 `_asset_to_definition` 的 body 优先 + state_schema/ui_layout 回读丢失缺陷由「列齐全」根治；
       v1 函数原样保留供 v1 引擎使用，P2 随 v1 删除。"""

def save_version_snapshot(session: Session, workflow_id: str, body: str, *,
                          created_by: str | None = None,
                          comment: str | None = None) -> WorkflowVersionAsset:
    """独立快照入口：同 ID 协调下 version=max(version)+1，再以分配版本规范化正文；
       body_hash=sha256(最终 body)，无 UPDATE 路径；同步冗余 parent.version。"""

def backfill_workflows_from_disk(session: Session) -> int:
    """历史兼容声明，不属于本轮服务端路径；启动/GET/执行/sync 禁止调用，
       Fix-01 不交付 YAML 导入、双向同步或自动 backfill。"""
def user_workflow_dir() -> Path: ...   # app/workflow/config/user
```

**Fix-01 sync DTO 与服务冻结（均在 store.py，不新增模块）**：

```python
class WorkflowSyncItem(BaseModel):
    workflow_id: str
    version: int | None
    status: Literal["unchanged", "created", "updated", "would_create", "would_update", "orphan", "failed"]
    db_hash: str | None
    disk_hash: str | None
    error: str | None

class WorkflowSyncReport(BaseModel):
    dry_run: bool
    ok: bool
    summary: dict[str, int]
    items: list[WorkflowSyncItem]

def sync_workflow_mirrors(session: Session, workflow_ids: list[str] | None = None,
                          *, dry_run: bool = False) -> WorkflowSyncReport: ...
```

summary 必含全部七计数器（零也返回）：unchanged / created / updated / would_create /
would_update / orphan / failed；计数和等于 items 数。items 去重按 workflow_id 排序；ok 恰为
failed==0。db_hash 为三表权威定义规范化后的 SHA-256，disk_hash 为替换前文件字节 hash；
缺失/不可读取的 hash 为 null，失败项可保留已知 version/hash。orphan 的 version/db_hash
为 null，保留文件且不当作失败；指定 ID 两边都不存在 → failed/WORKFLOW_NOT_FOUND。
error 成功时 null，失败仅可为脱敏稳定码 WORKFLOW_NOT_FOUND / DEFINITION_INVALID /
MIRROR_READ_FAILED / MIRROR_WRITE_FAILED / SYNC_FAILED，不带异常、路径或凭据；DB 整体
不可用（连接/可用性故障）由路由转 503；单定义解析损坏仅 failed/DEFINITION_INVALID，
不得误报整体故障。dry-run 使用 would_create/would_update，不产生 created/updated。

真源与镜像：三表是当前定义真源；快照是历史及版本分配真源。body/content_hash/YAML
只为派生产物，sync 必须从三表一致重建，不能信任旧 body/hash。规范 YAML 为 UTF-8、固定
换行/结尾换行、mapping 键排序，所有 list 顺序保留（尤其条件 edges）。hash 相同跳过替换，
缺失创建，差异临时文件+原子替换；失败保留旧完整文件。只管 user_workflow_dir 受管理路径，
孤立项仅报告，禁止导入、双向同步、删孤立文件。sync 不分配版本/快照、不编译、不改 registry。

保存/删除/sync 必须使用跨进程有效的同 ID 协调：包括首次创建、删除后重建、版本分配、
一致性回读和发布前重新确认当前 DB 状态。迟到的保存/sync 不得覆盖更高版本或复活已删 ID；
registry 只发布重新确认的当前已提交定义，active run 持有的旧图/定义不被原地修改。
DB commit 后进程退出，重启仍从三表恢复。阻塞适配由宿主 executor 承载，同步 Session
冻结端口不改；store 不依赖 registry。正常删除仅删定义三表，DB 失败保留现有缓存/镜像，
成功后清当前缓存并尽力删镜像，镜像失败告警。历史快照/run 保留，残留 YAML 成 orphan；
删除后日常 execute 不得执行该 ID，同 ID 重建从历史最大版本继续编号。

**Schema 与本次 reset 例外**：WorkflowVersionAsset.created_at 及上列工作流所属时间列
ORM/DDL 同为有时区 UTC/TIMESTAMPTZ；旧 naive 时间按 UTC 转换，不按机器本地时区猜测，
不全局修改其他模块时间列。增量 migration 保留当前定义三表，与历史 reset 分开。
独立维护脚本默认 dry-run，维护窗口显式 apply；仅清 workflow_node_runs / workflow_runs /
workflow_version，保留当前定义业务字段及其他所有模块/模板/孤立 YAML。先验证三表可重建，
旧显式子流版本 pin 阻断 apply；事务内每个当前定义重建 version=1 的 body/hash/基线快照，
提交后清缓存、从 DB 重载、复用 sync 重建镜像。镜像失败不回滚 DB；报告受影响发布指纹但
不改 AgentApp。不得启动自动 reset、日常迁移清历史或在用户开发/生产库执行验收 reset。
正常删除续号规则不变；此一次性例外及门控见 §13 和 spec-fix-01 §11。

### 4.18 P6-03 snippet 只读转换契约（v2.6.3）

两个 `/api/v1/workflows/{workflow_id}/snippet` 与 `/snippet/prepare` POST 接口使用 `get_current_user`，独立限流 `workflows_snippet_export`、`workflows_snippet_prepare`，默认均 `20 per minute`。请求/响应字段、严格格式、定位和转换定向冻结于 [spec](spec-p6-03-snippet-copy-paste.md) §3–6；宿主信封为 `{code,message,data}`。路径 ID 与完整原始草稿 ID 一致，不将原始声明存在性在解析时合并。

片段 `format=workflow-snippet`、严格整数 `snippet_version=1`、`schema_version="2"`；复用 Node/Edge/FieldType，只含扩选节点、内部非 END 边、节点布局和无 default/取值的依赖类型描述。字段 default 未声明与显式 null 保留，静态及未知配置无损；source 仅来源说明。原 key 最大 128 字符，超长拒绝；先保留所有目标和片段原 key，再依源顺序分配 `_copy`、`_copy_2` 后缀，冲突时仅截短新 key 基干。节点/边/body/layout 同步改名，路径依 §4.3 一次改写；边 label 保留。

空目标可在 prepare 做组件解析后组装，不能插假节点/入口或放宽普通 WorkflowDefinition 非空约束。全部实际外部路径必须显式合法绑定；缺绑定返回 `200/ready_to_apply=false/prepared=null`，非法已提交绑定/片段返回 422 无补丁。完成时 prepared 仅为 nodes/edges/layout；ready_to_apply 不承诺整图可执行。hash 对原输入 UTF-8 规范 JSON 计算，排序 mapping、紧凑分隔、ensure_ascii=false、保留数组/声明存在性且拒绝非有限数；仅辨认输入，不作签名/权限或跨语言浮点一致性依赖。

导出缺 pin 子流按正式规则仅在副本固定并同步 outputs；prepare 保留已有 pin，不选最新。目标合法 ID 纳入完整必要闭包的单向嵌套/环/深度证明。只读事实来自一致的已提交视图，隔离 caller-local new/dirty，保持 caller 事务所有权，不 flush/commit 或调用会更新 registry 的保存/刷新 helper；不读未提交镜像，不解密或实例化能力。不写定义三表、版本、引用、审计、镜像/checkpoint/聊天/Valkey，不创建 run/trace，不执行节点。

宿主正整数设置默认：`WORKFLOW_SNIPPET_MAX_REQUEST_BYTES=4194304`、`WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES=4194304`（完整信封）、`WORKFLOW_SNIPPET_MAX_NODES=512`、`WORKFLOW_SNIPPET_MAX_GRAPH_NODES=2048`、`WORKFLOW_SNIPPET_MAX_GRAPH_EDGES=8192`、`WORKFLOW_SNIPPET_MAX_JSON_DEPTH=64`（根容器深度 1）。graph 限额同时约束单图/候选与必要子流闭包累计；正式 fields 深度仍 3。实际入站流解码前早止，不只信 Content-Length；拒绝重复 mapping key/非法 Unicode/非有限数，昂贵分析前检查规模/深度。超限 413，不截断或返回部分补丁；小型错误也有界。不宣称 RSS 硬上限或生产 SLO。

前端独立多选与原单节点焦点；用户复制 JSON、手动粘贴/显式绑定/预览后一次本地应用，构建 next definition/完整投影全部成功才替换并标 dirty。保留旧图和全局字段，布局整体平移，外部连线/入口手动设置。草稿/布局/片段/bindings/权限/选区及关闭/切换等以本地代次和原快照阻断旧 success/error；重复应用不重复添加。剪贴板失败提供手动复制，状态只在组件内存，不保存历史。EXP-P6-03 与正式 TC/七维验收分别闭环；新增/改动可执行行前后端总体及各非零变更文件均 ≥80%。

### 4.19 Spec 01 描述与准入（2026-10-13 用户已批准）

当前接口定义集中于本节；[批准记录](../workflow-config-redesign/spec-01-contract-proposal.md)仅作归档。产品尚未上线，无历史版本兼容目标；下述已实现入口与默认值记录当前代码，02–04目标契约在各阶段编码前同步，不能把文档更新当作代码已改变。

`app/workflow/node_descriptors.py`定义以下Pydantic DTO：

| DTO | 字段与类型 |
|---|---|
| NodeDescriptor | type:str；revision:str；config_schema/defaults:dict[str,Any]；input_slots:dict[str,InputSlot]；inputs_open:bool；output_mode:Literal["fixed","declared","dependency","response-schema"]；default_outputs:list[FieldDef]；capabilities:NodeCapabilities；editor_hints:dict[str,Any] |
| InputSlot | accepted_types:list[FieldType]；required:bool；supports_ref:bool；supports_template:bool；exclusive_with:list[str] |
| NodeCapabilities | debug_supported:bool；topology:Literal["ordinary","loop"]；side_effects:bool |
| NodeDescriptorCollection | revision:str；node_types:list[NodeDescriptor] |
| NodeStaticIssue | code:str；path:tuple[str,...]；message:str |

static_check只在服务端运行，不进入HTTP DTO；问题适配为现有ValidationIssue与Phase，纯描述不反向导入validation。描述包含模型schema/非required默认值，required字段的编辑占位放editor_hints。六类内置输出模式为llm/react/loop=fixed、http=response-schema、python=declared、subworkflow=dependency。

当前注册接口：

```python
def register_node_type(
    type_name: str,
    node_class: type[BaseNode],
    *,
    descriptor: NodeDescriptor | None = None,
    static_check: StaticCheck | None = None,
) -> None: ...
```

StaticCheck=Callable[[Node],list[NodeStaticIssue]]。构造类须是BaseNode子类，否则TypeError；显式descriptor.type须匹配注册key，否则ValueError。注册原子替换描述/构造项，factory统一lookup；当前descriptor缺省时生成开放JSON描述。此缺省是现有接口行为，后续无需为旧插件构造保留额外兼容分支。注册/读取返回深隔离值，revision对规范内容作稳定hash。

认证限流 `GET /api/v1/workflows/node-types` 在动态ID路由前登记，宿主200信封data={revision,node_types}，按type排序；无DB依赖，不返凭据/环境值。初始化不构造client、工具或资源。

Spec02统一当前规则：ValidationContext不再包含node_admission；`check_node_static(node: Node) -> list[NodeStaticIssue]`无mode，所有来源检查配置/静态参数/必需输入。debug/snippet仍只检查实际相关范围，不能扩大无关错误阻断。

配置模型在纯模块，节点模块重导出同一类；默认输出/input接受类型单源，validation/catalog禁止导入运行节点或factory。节点/流统一list/object检查，json保持黑盒，见§4.20。参数temperature/max_tokens/top_p/extra_params零值保真，LLM/React仅在单模型调用边界tenacity重试，工作流SDK retry=0；React不得重放已执行工具。实际响应/client模型身份用于输出和审计，调用间不共享。

当前宿主装配扩展为 `build_chat_model(provider: Provider, model: ModelConfig, *, workflow_overrides: dict[str,Any] | None = None) -> ChatOpenAI`，能力通过service facade注入，workflow不得直接import宿主store。节点覆盖资源参数，保留键不能覆盖端点/凭据/model/重试；模型行与配置dict不原地修改。LLM/ReAct采样缺省不覆盖、跟随资源/SDK默认；显式null拒绝、0保真，无固定0.7或旧默认兼容分支。

删除按完整新DSL一次安装，入口清空、body同步、无隐式补边，数据引用/输出草稿/outputs保留失效定位；含body Loop选择保留/删除成员/取消。JSON语法草稿保留或显式放弃，语义错误允许继续编辑，由正式校验阻断。


### 4.20 Spec 02 正式输出与结构化LLM（2026-10-14 用户已批准）

> 用户2026-10-14明确“确认”，批准[实施计划](../../superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md)与本节完整增补。本节及同步后的§4.5/4.7/4.8/4.10/V-23为Spec02当前实施契约。实施和验收已完成，见[Spec02最终报告](../workflow-config-redesign/evidence/spec-02/final/verification-report.md)；本次状态收口不改变已批准签名或语义。采用一套当前schema 2，不另建兼容解释器或提案。

**范围与输出规则**：schema_version="2"。task的正式output节点直接替代终端同名投影；chat按kind保留当前文本Answer/声明answer取值与stream机制。output.config={}，inputs任意结果字段绑定，全部必需解析；outputs为正规化字段契约。output仅task外层，不在Loop body/普通回边，不允许业务后继，只到END。运行走BaseNode统一模板，节点返回字典，编译包装才写流output；task使用冲突检测reducer，chat保持自身投影/reducer。重复写同名字段即使值相同也失败，不last-wins。

**纯正规化与检查接口**：

```python
# app/workflow/node_output_contracts.py
def llm_output_contract(config: LLMConfig) -> list[FieldDef]: ...
def effective_node_outputs(node: Node, *, defaults: list[FieldDef]) -> list[FieldDef]: ...

# app/workflow/output_bindings.py
class OutputStaticIssue(BaseModel):
    code: str
    path: tuple[str, ...]  # 完整DSL路径
    message: str

def normalize_output_definition(defn: WorkflowDefinition) -> tuple[WorkflowDefinition, list[OutputStaticIssue]]: ...
def check_output_writers(defn: WorkflowDefinition, facts: TopologyAnalysis) -> list[OutputStaticIssue]: ...

# app/workflow/outputs_contract.py
def validate_field_values(fields: list[FieldDef], values: dict[str, Any], *, prefix: str = "") -> list[FieldError]: ...
```

正规化只返回隔离副本，幂等且不读DB/client/环境。宿主先解析精确子流pin，再推导LLM模式/正式绑定及流schema；同一逻辑用于preview/save/build/catalog。ref取声明原类型，模板str，字面量按FieldType；json子路径/list索引拒绝，未知类型须显式声明，不能猜str。流同名类型/对象结构须一致；已有required/default/description保留，新字段required=true；未声明绑定/没有提供者/显式类型冲突报错，不静默删声明或放宽required。推导来源可以从正规化nodes.inputs与对应字段路径确定，不存ui_layout执行值。

节点、流、子流和结构化结果复用同一运行检查：bool不是int，int→float允许，list检查实际列表，object检查实际mapping及声明子字段/extra键，json黑盒。输出不填default、不补null、不裁剪；缺绑定始终失败，optional只影响不同成功路径可缺字段。

**错误与发布**：新增OUTPUT_BINDING_INVALID、OUTPUT_BINDING_TYPE_MISMATCH、OUTPUT_SCHEMA_CONFLICT、OUTPUT_WRITER_CONFLICT；引用本身的非法仍使用既有REF族，配置/不允许的拓扑沿NODE_CONFIG_INVALID/GRAPH_TOPOLOGY_INVALID。绑定定位nodes/{index}/inputs/{key}，契约定位nodes/{index}/outputs，流合并定位outputs/{index}，writer冲突定位各相关output字段。required未证继续PUBLISH_OUTPUTS_INCOMPLETE。条件互斥同名同型允许，可能共同执行或不能证明互斥拒绝；复用拓扑guaranteed_before/有效同轮边与guaranteed_completion_groups，不用字段并集证明所有成功路径。Loop零轮body不提供required证据，绑定scope和实际必需解析有效。运行冲突/最终类型失败沿ContractMismatchError，审计终态failed，不增加异常类。

**统一准入**：删除ValidationContext.node_admission及其调用方区分；`check_node_static(node: Node) -> list[NodeStaticIssue]`无mode。PUT/preview/build/快照按当前规则；debug/snippet保留相关范围，不因根输出或无关坏配置扩大阻断。GraphBuilder、NodeDeps、ChatModelFactory、RunResult和既有异常族签名保持，快照加载不回填正文/hash。

**LLM配置与参数**：LLMConfig增加output_mode:Literal["text","structured"]="text"及business_schema:list[FieldDef]；structured要求至少1字段/深度≤3，text允许保留合法的未启用schema草稿但不用于生成。text输出response/model/tokens；structured输出result:object{business_schema}/model/tokens。显式Node.outputs须与模式契约一致；ReAct只保留自己的模型调用字段/result/messages，chat不允许structured。

LLM/ReAct共用私有模型调用配置基类，LLM独有mode/schema，React不继承结构化字段。现有公开helper仅扩宽cfg类型，其余参数/返回保持：`build_chat_client(cfg: LLMConfig | ReactConfig, *, key: str, deps: NodeDeps | None, label: str = "LLMNode") -> Any`；`resolve_api_key(cfg: LLMConfig | ReactConfig, *, key: str, label: str = "LLMNode") -> str`；`resolve_base_url(cfg: LLMConfig | ReactConfig) -> str | None`。这些是本次用户批准的明确签名变化，不能按旧签名比对忽略。

LLM/ReAct的temperature/max_tokens/top_p在内部可用None表示省略，但wire显式null拒绝；只有实际设置的值进入override/持久化，0保留。描述defaults不生成采样null或固定0.7。节点显式→资源默认→SDK默认；环境路径省略覆盖由SDK决定，不再强行传4096。参数能力/range以已验证adapter明确支持为准，未知网关不按model_id猜；SDK/server拒绝给脱敏诊断。extra_params不得重复正规参数或伪装覆盖端点/凭据/model/retry/profile/结构化能力；LLM/React仅单模型tenacity，SDK retry=0。

**结构化策略与接口**：模型资源ModelConfig.extra_params中技术元数据`structured_output_method: Literal["json_schema","json"]`缺省json，非法声明拒绝。仅宿主消费并移出SDK生成参数；以返回model.profile声明结构化能力，节点extra不得覆盖。此声明通过现有资源高级JSON配置，不新增DB列、资源CRUD或NodeDeps参数。环境路径只在已验证官方endpoint的SDK profile明确支持且adapter能表达schema时原生，未知/自定义endpoint只JSON，不发探测请求。声明原生不支持或一次请求被拒时明确失败，不悄悄重试JSON；没有实际vendor能力探测。

```python
# app/workflow/llm_structured.py
class StructuredResult(NamedTuple):
    result: dict[str, Any]
    raw: Any

def prepare_structured_invocation(model: Any, fields: list[FieldDef]) -> tuple[Any, bool]: ...
def decode_structured_result(response: Any, fields: list[FieldDef], *, native: bool) -> StructuredResult: ...
```

原生OpenAI使用已验证with_structured_output(method="json_schema",include_raw=True,strict=False)，Anthropic使用method="json_schema",include_raw=True；SDK具体kwargs由Task1矩阵验证。unknown能力使用固定schema JSON指令，严格json.loads对象/重复键/字段检查，不剥围栏/多余文本、不自动纠正、不再发第二次请求。原生也检查实际生成内容和解析错误，不把SDK宽松parser当业务校验。格式错误不重试；raw usage/span/callback在解析失败时仍保留，model身份按实际响应/client局部读取。

**前端与验收**：output是真实Node，值/契约存inputs/outputs，布局只存位置；task删除旧伪输出执行配置，开始/注释仍可布局。LLM模式/字段表只task，元信息只读；清采样覆盖删除键，保存/重载保持0，模式切换保留schema与失效ref可定位。精确原子编辑helper：`setOutputBinding(node: NodeV2DTO, field: FieldDefDTO, value: unknown): NodeV2DTO`和`removeOutputBinding(node: NodeV2DTO, key: string): NodeV2DTO`。不实施Spec03全部表单/consumer API或Spec04history。O01–O12和S02-01..16全部通过独立复核、fresh自动/PG/浏览器和rdp-verification后才标完成。

### 4.21 Spec 03 节点表单与上下文引用（2026-10-15 用户已批准）


用户2026-10-15回复“确认”，批准十任务实施计划及本节完整接口；Task2同期替换preview请求，不保留旧wire格式。

**纯DTO（app/workflow/editor_contracts.py，均extra="forbid"）**：

```python
class VariableConsumer(BaseModel):
    node_key: str
    field_path: list[str]  # DSL相对完整位置；非空字符串段，不含外层definition
    phase: Literal["input", "edge-condition", "loop-condition-initial", "loop-condition-late"]
    binding_mode: Literal["ref", "template"]  # 用户2026-10-15已确认该字段

class VariableCandidate(BaseModel):
    path: list[str]
    label: str
    source: Literal["input", "node", "sys", "config", "meta", "state"]
    type: FieldType
    available: bool
    reason: str | None
    declaration_path: list[str]

class VariableCandidates(BaseModel):
    revision: str
    entries: list[VariableCandidate]

def build_variable_candidates(
    defn: WorkflowDefinition,
    consumer: VariableConsumer,
    *,
    ctx: ValidationContext,
    accepted_types: list[FieldType] | None = None,
) -> tuple[VariableCandidates | None, ValidationReport]: ...
```

函数位于variable_candidates.py，DTO不反向导入ValidationContext。输入为宿主在同一只读事实快照准备的隔离definition与ctx，不重读DB或修改事实。非法consumer返回None及定位报告；合法则entries含不可用条目的原因，沿既有REF族判定。`available`只证明声明/类型/作用域，不保证动态值存在或内容符合服务端业务。

consumer.node_key必须对应field_path消费节点或edge.source，phase与真正输入/边/Loop位置匹配；允许指向已存在容器中尚未填写的可编辑值叶，不能指向code、endpoint静态配置等不执行统一值语法的位置。初始/late遵现有Loop检查，不能以伪造phase绕开首次求值约束。

整值ref的accepted_types以描述input_slots、子流所选输入FieldDef、output声明或条件槽为基础，客户端列表只能收窄，int→float沿现行规则。template仅在真正接受字符串且支持模板的值位置生效，候选可使用现行解析器可字符串化的类型；json仍黑盒。开放参数的正式契约允许全部FieldType时按该显式范围处理，不把缺描述当成可绕过预检。

revision由正规化文档、描述集合内容、consumer及有效类型范围的稳定内容摘要生成。无secrets项/值样本；config只顶层、meta仅现行finished_at；state由已声明state派生。declaration_path指正规化DSL中声明位置，生成sys无可编辑声明用[]，meta指所属nodes/index；展示label不参与身份。

**HTTP DTO（app/schemas/workflow_editor.py）**：`WorkflowPreviewRequest`为`definition: WorkflowDefinition`、`consumer: VariableConsumer | None = None`、`accepted_types: list[FieldType] | None = None`；extra禁止。`WorkflowValidationPreview`为definition、VariableCatalog、现有warnings列表及`candidates: VariableCandidates | None = None`。无consumer响应仅定向省略candidates，不对整份文档使用exclude_none而丢失显式null或字段缺省事实；复用既有wire序列化约定，缺省/null/0/false须往返保真。只有accepted_types而无consumer为422字段报告；空accepted_types产生无可用类型，不扩大范围。

`POST /workflows/validate`仅接受wrapper，不保留旧body；全部调用同期更新。完整definition解析/准入沿现有安全路径，definition错误继续返回DSL相对定位；consumer/accepted_types错误定位对应请求字段，新issue为`VARIABLE_CONSUMER_INVALID`，其他既有code不改。认证/限流/只读/503及metadata.issues沿现有端点；结构或语义无法完成预检时422，不附伪权威候选。前端只把当前revision匹配的成功结果标为权威。

**版本契约**：`WorkflowVersionContract`字段workflow_id:str、version:int>0、schema_version:Literal["2"]、kind:Literal["task","chat"]、status:Literal["draft","published"]、body_hash:str、inputs/outputs:list[FieldDef]、descriptor_revision:str；仅此投影，不返回完整正文。status及I/O取该精确快照，descriptor_revision取当前描述集合。公共辅助函数：

```python
# app/services/workflow/version_contract.py
def read_version_contract(
    session: Session,
    workflow_id: str,
    version: int,
) -> WorkflowVersionContract: ...
```

`GET /workflows/{workflow_id}/versions/{version}/contract`沿当前认证快照访问范围，只读repeatable-read/no-autoflush，按精确行校验hash/身份/schema；不回退current、不写入、不执行、不查询模型或凭据。version路径须正十进制整数，`0/-1/1.0/abc`为422。401沿现有认证；404 WORKFLOW_VERSION_NOT_FOUND；500 WORKFLOW_SNAPSHOT_INVALID；503 WORKFLOW_STORE_UNAVAILABLE；422 VALIDATION_FAILED。外层code始终数值HTTP状态，业务码存`data.metadata.code`，不把字符串放入外层code。新限流键workflows_version_contract缺省20/minute；日志脱敏。缺失/损坏用私有ValueError子类区分，不新增公共引擎异常族或改现有loader签名。

自动pin先列表最高一项再精确contract，保留draft.version=null；不跳坏最高版、不跳非task。preview/PUT仍各自重新选择最新快照，参数表显示差异；缓存不能绕过服务端校验，A→B切换后A结果不可回写。成功保存才统一安装实际pin与正规化正文，预览不改原稿；App/运行闭包不自动升级。


### 4.22 Spec 04 编辑状态与编排交互

**Spec 04 编辑状态与编排交互**：DSL文档是唯一可提交真源。所有入口先计算完整next，再原子安装并更新revision；失败保留正式文档和待修输入。画布为受控投影，保留现有baseline/provenance与未知合法字段/声明顺序，不新增持久化图或通用命令总线。新建UUID，显示名非身份；单节点不改key，全文替换不按位置猜身份。

**草稿与请求**：语法原文按node key/字段path/弹窗source归属，活动注册卸载仅解除该注册；用户选择保留的原文及其待修原因独立保留，不能无条件false清别的来源。语义错误允许继续修复。请求按文档上下文、revision、请求序号隔离；迟到结果不得覆盖后来编辑。保存期间遵现有锁；失败不改history/clean baseline，成功安装规范可编辑内容及服务端元信息。preview/catalog不写正文、不改pin。

**history**：只保存当前格式的可编辑内容，workflow_id/kind/version/status单独管理。数量固定最多100个快照（含当前项），无跨页/跨schema持久化；新操作清redo。一个拖拽、批量删除、片段应用或全文替换是一项，嵌套值隔离。保存/发布成功替换当前内容项并清redo，保留较早用户项；clean baseline取同一规范内容。undo/redo不能回退服务器version/status或撤销快照创建；redo恢复保存后的实际pin/派生outputs。输入/代码焦点原生undo优先，弹窗/组合输入/无效语法草稿下不跨越未提交内容。

**添加与分支**：工具栏/右键/节点旁同一描述和原子操作，添加后选中配置。节点旁先预览，已有分支/Loop约束不猜替换。条件按edges声明顺序first-match，重复边保留来源身份；普通无条件fan-out独立表达。没有默认出口，不自动生成恒真兜底、结束节点或隐含连线。task手动配置正式output，chat沿现行Answer出口规则，缺失时由现有保存门禁拒绝。条件全部不命中沿ConditionNotMatchedError；不新增节点、AND/OR或后端路由策略接口。

**Loop与实例**：body由明确成员操作管理，普通位置变化不入/离组；成员变更有预览、确认及取消。容器移动带成员仅改布局，每key一次位移；外层handle连接loop，内部边表达真实执行顺序。跨界/嵌套/共享/body fan-out/回边遵现有限制，不生成隐含边；不完整可保留待修草稿，正式预检不降级。删除复用保留/连同成员删除，失效数据引用保留定位。运行overlay以node_key及准确execution_id/iteration/sub-run展示实例，临时debug准确命名；网络、预检、run、overlay与debug不进编辑history。

**验收**：E01–E10、S04-01–24与Spec04§8十类浏览器场景全部满足；真实Vue Flow鼠标/handle、一次性PG、完整自动门禁、独立整段复核和rdp-verification不可互相替代。冻结DSL、GraphBuilder/NodeDeps/RunResult/RunContext、公共API/DTO/异常族继续以此前条款为准；本节不增加后端公共签名。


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
| 只读池调 set / set_state、写顶层键、非 assign 调 set_state、set_state 未声明 var | `WriteOutOfScopeError` | 执行期（编程错误） |
| while 缺 max_iterations / json 黑盒子路径 | `ValidationIssue`（WHILE_MAX_ITERATIONS_REQUIRED / JSON_BLACKBOX_PATH） | 保存期 422 |
| max_iterations 命中且 raise_on_max | `LoopLimitExceededError` | 执行期 |
| task 出参契约不符 | `validate_outputs` → run status=failed + 明确错误 | 执行期（P5） |
| 子流禁嵌 chat / 环 / 超深 | 保存期 `ValidationIssue`；运行期 `WorkflowRuleError`/`NestedWorkflowError` 双检（P4） | 422 / 500 |
| v1 场景（ConfigError/LLMNodeError/HTTPNodeError/PythonNodeError/WorkflowNotFoundError/ConditionNotMatchedError） | 沿用 v1 映射表 | 不变 |

**P6-02 定向 HTTP 映射（v2.6.2）**：异常族不新增/重命名。调试执行前仍按字段 issue 与
4xx/503 拒绝；执行后业务异常、输出违约、soft timeout 返回 200 信封的 failed 结果及脱敏诊断。
`failure_reason=EXECUTION_FAILED/TIMEOUT` 只是响应枚举；宿主无法形成协议响应可 500，
不能自动重跑。上表正常 task/chat/SSE/子流的原映射与正式 failed DB 审计不变。

**P6-03 定向 HTTP 映射（v2.6.3）**：成功导出/准备包括缺 binding 的 ready=false 均 200；非法格式/结构/引用/已提交 binding/子依赖 422；实际字节/规模/深度超限 413；必要已提交事实不可读 503，无 YAML 替代；未知宿主故障 500 脱敏信封及 structlog exception。401/403/429 沿既有规则，不新增异常族或改变其他入口映射。

## 6. 行为语义契约

### 6.1 v1 S 条目处置（仅列本契约有证据的条目）

| v1 语义 | 处置 |
| --- | --- |
| S4 双写（`{node}_result` + flat） | **作废**：v2 只写 `nodes__{key}__outputs` 私有 channel |
| S11 ContextVar token 配对 | **保留**（`_RUN_STACK`、`_RUN_COLLECTOR` 纪律沿用） |
| S12 execution_history 仅留最后一次 run | **保留至 P2**，P3 后由 `workflow_node_runs` 取代（JSON 列一个周期后清理） |
| S16 仅 `yaml.safe_load` | **保留** |
| S21 `synthesize_run_input`（字符串 input→messages） | **作废**：task=payload→`input.*`；chat=query + `sys.history*`（P5 分流） |
| S22 沙箱（AST 白名单/rlimits/子进程） | **保留**（v2 python 节点沿用 `sandbox.py`） |
| S23 运行栈 + 嵌套守卫 | **保留**，环/深度检查**前移保存期**（P4，运行期双检） |
| 其余 S1..S24 | **P1 开工前逐条复核**（任务 TC-P0-A，产出补遗表附本节后；未复核前默认保留） |

### 6.2 v2 新增语义（V 系列，冻结）

- **V-01 值语法三叶**：`{ref: [...]}` / 字符串模板（`${}` 插值、`$${` 转义）/ YAML 字面量；点分文本只允许出现在 `${}` 内。
- **V-02 类型保真**：ref 类型保真且隔离副本传递（不保证对象身份）；模板插值 str 化（dict/list 用 json.dumps）。
- **V-03 唯一校验管线**：所有值（含 inputs_mapping、prompt、条件左右值、loop items）递归经 `extract_ref_paths` → 同一 `check_refs`；非法形态统一 REF_INVALID/422，转义模板不算引用，不抛漏 InvalidRefError。P6-02 目标适配仅选择所需值位置，复用同一 ref/作用域规则，不复制或放宽校验。
- **V-04 secrets 只引用**：YAML/DB 中仅 `SecretRef{env|provider}`；解析在 `build_initial_state`（宿主注入 `secrets_env`）。
- **V-05 契约深度规则**：引用深度 ≤ 声明 `fields` 深度；引用可见性基于 topology 与求值时机，inputs 自身 outputs 不可见，完成后出边条件可读自身本次输出，互斥/可跳过路径值未保证产生则拒绝；`type: json` 黑盒禁子路径引用（拆字段过 python 节点）。
- **V-06 写入守卫**：节点只能写 `nodes.<key>.outputs.*` 与 `meta.*`；`sys.*` 仅游标/引导节点。
- **V-07 fan-out**：同一 source 多条无条件出边 = 原生并行；**兄弟分支互不可见**（无拓扑序即不可引用）；join 每次激活仅在实际启动的全部分支完成后执行一次，支持不等长/内部条件/loop 分支，未选择条件路径不得被等待；歧义拓扑保存期拒绝。
- **V-08 loop 作用域**：body 节点 outputs 仅 body 内可见；body 外唯一可见 `nodes.<loop>.outputs.collected`（投影过 python 节点）。body 为显式条件 DAG，禁止任何同图 loop 嵌套与 body fan-out，独立 task 子流 loop 允许（P4 完整契约仍待交付）。
- **V-09 do-while**：`exit_when` / `while` 仅在**首轮 body 完成后**求值；`check_before_first: true` 首轮前额外检查，只可读 body 外已有值，不可读迭代游标/body 输出；正常检查可读本轮游标和保证已执行的输出；一次边界只求值一次，允许零轮。
- **V-10 while 安全阀**：while 模式 `max_iterations` 保存期必填；命中记 `loop_max_iterations_hit` warning 后正常退出，`raise_on_max` 才抛错。并行 foreach 分发前解析一次 items，超 N 且 raise 时零 Send/零 body；否则只前 N 项并 warning，恰 N 不误报。
- **V-11 collected 结构**：`[{iteration_index: int, outputs: {<body_key>: {...}}}, ...]`，每轮恰一项且只含实际执行节点，不为未执行节点填旧值/占位；每轮清 body 输出/meta 视图。并行按 index 排序，失败不伪造成功项；空 items/前置退出产生 collected=[]。
- **V-12 memory 显式引用**：chat DSL `inputs=[]`，当前非空文本以运行时保留键 `input.query` 暴露。registry 的 chat 私有 payload 恰为 `{query: str, history: list[{role,content}]}`；按 kind 分流校验，`validate_inputs` 只用于 task，不把 payload 的 `history` 放进 input 池。会话历史不含当前 query，仅保存先前 user/assistant 消息；关闭时 `sys.history=[]`、`sys.history_text=""`，window=N 取最近 N **条消息**，full 取全部。历史以只读 `sys.history`（按原序的 `{role,content}` 列表）/ `sys.history_text`（确定性角色行及安全转义）暴露；prompt 未显式引用则不注入（无任何隐式合并），节点默认消息构造不读取全局历史。配置与运行输入均取 AgentApp 钉选的同一根快照。
- **V-13 llm 消息构造**：`[SystemMessage(system_prompt), HumanMessage(user_prompt)]`；`inputs.messages` 声明即覆盖；不读全局 messages。
- **V-14 节点无状态**：task 连续两次执行，第二次 VarPool 不含第一次任何输出（纯函数语义，TC-P5-06 防回归）。
- **V-15 线程安全**：fan-out 依赖 LangGraph 线程执行器；节点禁跨 run 可变实例属性。
- **V-16 loop 编译**（AD-V2-15，Fix-01 修订）：cursor + 显式条件 body 唯一入口/共同末节点回边；不取 body[0] 猜入口、不按列表补链。loop/run/Send 实例各自持有游标 overlay，body 节点及条件读取所属 sys.iteration_*，不得共享全局 sys；while 无 item 不残留旧值，body 外不可读游标。并行每实例执行条件图并保留输出闸门，per-loop max_concurrency、finalize 等所有实际实例、空项也走完成后继；具体原生配方与有限预算见 Task 2 实测冻结的 §4.9，禁止串行降级。子 task 独立 VarPool/预算，不隐式继承父 overlay。
- **V-17 版本不可变**：run 执行钉 `(workflow_id, version)` 快照，后续编辑不影响旧 run 重放；AgentApp 发布时钉选最新 published chat 快照，后续 PUT 或工作流 publish 不自动升级 App。每次 PUT 创建新 draft，publish 创建新 published；仅无 intervening PUT 的重复 publish `no_change`。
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
  轮次记 `workflow_node_runs.iteration_index`；跨轮保留数据仅经 state（reducer）；
  顶层 `max_cycles`（默认 25）为每环轮次上限，超限 run 置 failed（错误信息含环成员）；
  环内节点**无条件出边禁止离环**（`CYCLE_UNCONDITIONAL_EXIT`），退出路径必须是条件出边。
  P3 只对当前实际执行的环成员逐次留痕；本条精确业务轮次、`iteration_index` 与
  上限告警在 P8 联合验收，不作为 P3 本次里程碑完成条件。
- **V-22 环引用规则**（v2.1.0，spec-p8）：① 环成员间引用仅允许**同轮拓扑序在前**
  （`REF_DOWNSTREAM` 按环的单轮展开序判定）；入口由 entry_point 或环外连接唯一确定，
  不按 nodes 排列猜测，多入口/复杂边界拒绝；inputs 自引用不允许；② 跨轮上下文一律走 state（`default`
  兜首轮安全）；③ 环外引用仅允许 **exit 节点**（拥有离环条件出边的节点）的末轮
  outputs + state，其余环成员 → `CYCLE_MEMBER_INVISIBLE`（exit 节点角色等价于
  loop 节点的 `collected`：环对外的结论门面）。
- **V-23 正式输出（2026-10-14 Spec02批准替代）**：task只由真实output节点绑定结果，
  同名同型且可证互斥的提供者允许；共同执行或无法证明互斥拒绝（OUTPUT_WRITER_CONFLICT）。
  类型/schema/绑定问题见§4.20；发布对每条成功END证明required，运行重复写同名字段失败。
  chat保留外层终端唯一同名提供者的声明输出投影（OUTPUT_KEY_UNPROJECTED）及文本Answer，
  不接受正式output节点或structured LLM。task不保留旧终端投影执行路径。

**P6-03 片段行为补充（v2.6.3）**：独立副本、完整 loop 闭包、显式完整路径 binding、不可变子 pin、无写入准备及原子应用遵守 §4.18。允许待接线草稿只改变编辑状态，不放宽 V-03、loop/body 边界、正式前驱保证或输出/发布门禁。片段内部非法引用不能作为待接线诊断跳过。

## 7. 探索先行规则（R-EXP）

编码前必须在 `docs/workflow-reimpl-plan/spec/api-exploration-1x.md` 体系内关闭：

| EXP | 内容 | 阻塞 |
| --- | --- | --- |
| **Spec02 SDK/reducer（CLOSED，2026-10-14）** | 两家原生raw/parsed/errors/usage/callback、省略参数、未知网关JSON路径；真实StateGraph字段合并/冲突/checkpoint serde，8项离线实测见api-exploration-1x追加节 | Spec02 Task2–8依赖编码；不替代产品验收 |
| **EXP-SEND** | `Send`/map-reduce 与 checkpointer 重放、add-reducer channel 并发累积、NodeMeta.iteration_index 注入、条件路由组合边界实测 | TC-P2-12（并行 loop） |
| **EXP-LOOPCYCLE** | 图环 + conditional edges + `recursion_limit` 注入 + checkpoint 断点恢复实测（含 §4.9 公式验证） | TC-P2-09（loop 串行） |
| **EXP-VARCHAN** | pydantic 动态 state + `nodes__{key}__outputs` channel 并发写（两节点同 superstep 写不同 channel）+ extra="forbid" 行为复核 | TC-P2-03 |
| **EXP-CALLBACK** | langchain 1.x `.invoke(messages, config={"callbacks": [...]})` 传播 + span_id/usage 提取 | TC-P3-05 |
| **EXP-P6-03（CLOSED，2026-10-08）** | 真实本地 VueFlow 多选/框选事件与焦点/DSL隔离；DSL/Pydantic声明存在性及空目标组件解析；命名空间/转义/内外路径一次改写与旧 helper 对照。记录于 api-exploration-1x，原始证据和独立复核后方可关闭 | TC-P6-03-01..06 全部产品编码；计划批准后仅 Task 0 离线探针可先行 |
| **EXP-P6-02（CLOSED，2026-10-03）** | 真实既有 Runnable 的 callback/离线 tracing/线程上下文、body 模拟 NodeMeta、active definition→pin 子 registry、soft deadline/finally reset；12 核心探针加 8 清理/日志回归通过；独立契约/质量及限定修复复核闭环，失败/源码/命令见 [探索记录](p6-02-exploration.md)；不改产品 | TC-P6-02-04 及依赖执行器的可行性门禁已关闭；TC-01..07 产品验收仍独立完成，不能用 EXP 代替 |

**Fix-01 原生 EXP 门控：CLOSED（Task 2，2026-09-24）**。新证据见 api-exploration-1x.md
三个 Fix-01 追加节及 39 项原生实验；预算已冻结于 §4.9。项目实现必须重复相应断言。
上述旧 P2 已关闭记录只证明当时实验形态；
不能证明新条件 body、独立 loop、交替分支清理、正确 join 或预算。旧串行 map 降级预案作废；
原生配方不成立则报告反例并阻塞依赖实现。Task 2 已关闭 VARCHAN/LOOPCYCLE/SEND 的
原生追加门控；生产适配仍须满足 §4.9 配方/账本前提，不能用旧探针替代新回归。
**EXP-CALLBACK：CLOSED（2026-09-25）**，真实 SDK 离线回调、trace/span/usage 及并发回传
经探索和主代理复跑通过，见 [P3 探索证据](p3-callback-exploration.md) 与 api-exploration-1x.md 追加节。
仅关闭技术可行性门禁，P3 生产接入和验收尚未完成。历史公式、直接嵌套、全局 sys、强制 body add reducer 的
观测与结论保留在 api-exploration-1x.md 的历史块，不是 Fix-01 验收证据。

## 8. 红线（R1..R10 沿用 v1，v2 追加）

- **R11** 值取用唯一入口：`resolve_value` / `render_template`；节点内出现 `str.format` / `.replace("{` / 手写 dot-path 解析 → 打回。
- **R12** 保存/发布完整校验唯一入口：`validate_definition`；P6-02 调试和 P6-03 片段分别仅用 §4.5 的唯一私有范围适配，共享原规则。api 层不得散落各处自拼校验，不得完整校验后过滤错误假装局部校验。
- **R13** 异常族单点：v2 新异常只准在 `models.py` 定义；spec 文档引用 `WorkflowError` 视为笔误。
- **R14** 并发正确性：任何「共享可变对象跨节点传递」的实现（而非 channel 更新）→ 打回（AD-V2-14 的动机）；包括嵌套读值/写收集/drain/overlay/scoped/初始状态/Send 边界，类型保真不能作为共享身份理由。

## 9. 适配决策

- **v1 AD-01..12**：全部保留，其中 AD-08（测试布局）、AD-02（组合根例外）在 v2 原样适用。
- **AD-V2-13..16**：见 §0。
- **AD-V2-17 模型容差**：`WorkflowDefinition` 顶层 `extra="ignore"`（K1），所有组件模型 `extra="forbid"`（抓拼写错）。
- **AD-V2-18 异常命名**：不重命名 v1 根类（`WorkflowEngineError`）；spec 中 `WorkflowError` 一律按此读。
- **AD-V2-19 NodeDeps 收敛**：v1 工厂散落 kwargs（chat_model_factory 等）收敛为单一依赖包注入。
- **AD-V2-20 存量整改窗口**（v2.2.0 修订）：迁移器删除后不再有「批量迁移报告 + `needs_migration` 隔离」路径。存量流一律**以新 DSL 手工重建**：保存期校验链（AD-V2-16）是唯一门禁，error 硬 422 拒绝写入，人工修复后重新 PUT；校验不降级、不给明文密钥等 error 项发豁免开关。整改窗口由「未编译集 + 422 拒绝」提供（可反复保存草稿，Fix-01 首次执行懒编译；发布门禁仍由 P5 控制），而非校验放宽。

## 10. 机器门禁（P1+P2 合并里程碑切换后全绿；`rg` 均指 ripgrep）

```bash
# —— P1 已绿（2026-09-22）——
rg -n "migrate_v1_to_v2|MigrationReport|needs_migration|MIGRATION_" app/   # 0 命中（迁移器整体删除，§4.13）
rg -n '__tablename__ = "workflow_(definition|node|edge|run|node_run)"' app/models/   # 0 命中（五表复数名，§4.17）
rg -n "\bV2\b|_v2\b" app/workflow/ | rg -v 'AD-V2-[0-9]+'   # 0 命中（v2.2.0 ③；无 v2 代码命名。
                                                       # 第 2 段过滤 AD-V2-nn 决策编号引用——glob 无法按行排除）
rg -n 'schema_version.*"1"' app/workflow/dsl.py app/workflow/store.py app/models/workflow_definition.py
                                                       # 0 命中（DSL 只接受 "2"）。例外：api.py `_compiled_summary`
                                                       # 为 legacy 已编译流填 `schema_version: "1"` 常量摘要，属 P1
                                                       # 过渡态（spec-p1 §8/§11），P2 删 v1 引擎时随该分支移除
rg -n '^\s*(from|import) app\.core' app/workflow/ --glob '!api.py' --glob '!auth.py' --glob '!security.py'
                                                       # 0 命中（依赖方向红线）。例外白名单 = 组合根 api.py
                                                       # + 宿主适配层 auth.py / security.py（AD-02）；锚定行首以
                                                       # 排除 docstring 内的 "never import app.core.*" 提示文本
rg -n "yaml\.load\(" app/workflow/                             # 0 命中（S16；只允许 safe_load）
rg -nUP '^(?P<indent>[ \t]*)(api_key|password|passwd|secret|token|access_key)[ \t]*:(?:[ \t]*(?!\{\s*(ref|env|provider)\s*:)[^\s#]|\n(?P=indent)[ \t]+(?!(?:ref|env|provider)\s*:)[^\s#])' \
     app/workflow/config/ -g '*.yaml'                 # 0 命中（R5：凭据只允许 ref/env/provider 引用形态；
                                                       # `-U` 必需——冒号后只吃水平空白，块式 YAML（safe_dump 输出）
                                                       # 的值在下一行，需跨行判定；旧式 `\s*:` 会把下一行的 `ref:`
                                                       # 误判为字面量。同一正则由 tests/unit/workflow/test_samples.py
                                                       # 携带双向对照断言：明文（同行+块式）必命中、ref/env 必放行）

# —— P2 及之后转绿 ——
rg -n "inherit_input" app/                                     # 0 命中（P4 后）
rg -n "ConstSpec|TemplateSpec|\{ *const:" app/                 # 0 命中
rg -n "resolve_dot_path" app/workflow/                         # 0 命中（P2 后，v1 助手退役）
rg -n "_PLACEHOLDER_PATTERN" app/workflow/                     # 0 命中（regex 只活在 value_resolver）
rg -n 'state\[.messages.\]|\.get\("messages"\)' app/workflow/nodes/  # 0 命中（llm 不读全局）
rg -n "dual_write|state_keys" app/workflow/                    # 0 命中（P2 后）
rg -n "_result\b" app/workflow/                                # 0 命中（魔法键消失；migrate.py 白名单已随迁移器删除取消）
rg -n "str\.format\(" app/workflow/nodes/                      # 0 命中（R11）
# 既有门禁沿用：print / print() / clear_execution_history / 领域字段特判
```

## 11. v1→v2 破坏性变更映射表

### 11.1 核心映射

> 合并交付（AD-V2-13）后，阶段列的 P1 与 P2 属**同一交付里程碑**（里程碑内仍有先后：DSL 模型/校验/五表/store 先行合入，VarPool/编译/执行链随后）；P4/P5/P6 不变。
> **下表为历史 P1 阶段迁移图，非当前实现状态；已交付项以 ✅ 标注**（2026-09-22）。迁移器删除后，「P1 迁移」阶段列一律读作「以新 DSL **手工重建**」。

| v1（现实现） | v2 | 阶段 |
| --- | --- | --- |
| `NodeDefinition.name` | `Node.key`（`name` 变显示名） | P1 ✅ |
| `WorkflowDefinition.state_schema` | `inputs`/`outputs`/`config`/`secrets` 四分 | P1 ✅ |
| `EdgeDefinition.condition: str`（`"path == 'x'"`） | `Edge.condition: ConditionTree` | P1 ✅（DSL）/ P2（生效） |
| `OperatorLog.{input,output}_schema` | `Node.outputs: list[FieldDef]` + inputs 值语法 | P1 ✅ / P2 |
| `{node}_result` 魔法键 + dual_write | `nodes__{key}__outputs` 私有 channel | P2 |
| `resolve_dot_path`（静默 None） | `VarPool.get` + `resolve_value`（MissingRefError） | P2 |
| http `{key}` 占位符 + 未命中留原文 | `${}` 模板 + MissingRefError | P2 |
| `HTTPNodeConfig.{url,method,body_template,response_path}` | `HTTPConfig` 精简 + 全迁 `inputs` | P2 |
| `LLMConfig.system_prompt` + 隐式读 `state["messages"]` | `inputs.system_prompt/user_prompt` + V-13 | P2 |
| `PythonNodeConfig.{inputs dot-path, state_keys, entry}` | inputs 值语法 + outputs 强校验；entry 删除 | P2 |
| `SubWorkflowNodeConfig.{input_map, inherit_input}` | `inputs_mapping`（值语法）+ version 钉选 | P4 |
| 顶层 `allow_private_networks` | `features.allow_private_networks` | P1 ✅ |
| `ExecutionLog`（内存 + JSON 列） | `workflow_node_runs` 表（RunRecorder 端口） | P1 ✅（建表）/ P3（填充） |
| registry per-workflow RLock | 锁仅护 registry dict | P3 |
| `synthesize_run_input` | task/chat 分流（`/tasks` vs AgentApp 会话） | P5 |
| `state_schema` 的 `reducer: add` 累积字段 | `state` 声明（StateVar）+ assign 写入（**人工改写**为 dispatch 形态，见 spec-p8 §2.5 参考实现） | P1 ✅（DSL）/ P8 |
| 无版本快照表 | `workflow_version` 不可变表 | P1 ✅ |
| `BaseNode.validate_config() -> bool` | `-> None`（raise） | P2 |
| store `_asset_to_definition` 丢 state_schema/ui_layout | **定义三表全列化 + 三表拼装重建**（body/YAML 降为镜像，§4.17） | P1 ✅ |
| 定义表单数命名（`workflow_definition`/`workflow_node`/`workflow_edge`/`workflow_run`/`workflow_node_run`） | 五表复数命名（`workflows`/`workflow_nodes`/`workflow_edges`/`workflow_runs`/`workflow_node_runs`），revision `r5a8c2e9d4f1` 删表重建 | P1 ✅ |
| `schema_version` 双规范共存（'1' 与 '2'） | 只接受 `"2"`；legacy 行随删表清空，无回填 | P1 ✅ |
| 代码/文件带 `V2` 后缀（`models_v2.py`、`WorkflowDefinitionV2`…） | 去后缀命名（`dsl.py`、`WorkflowDefinition`…），v1 同名类靠模块路径区分至 P2 删除 | P1 ✅ |

### 11.2 v1 模块处置（合并切换）

- 历史里程碑合入期（P2/Fix-01 已取代该过渡实现）：`dsl/validation/catalog/var_pool/value_resolver/conditions/store` 随各自 TC 卡合入。**P1 已合入**：`dsl.py`（DSL 模型）、`validation.py`（`check_structure` + 报告/422 投影，其余四检查器为 P2/P4/P5 占位）、五表模型 + revision `r5a8c2e9d4f1`、`store.py` 三表读写与快照、registry 未编译集、`api.py` DSL-only PUT/GET/execute(409)。v1 引擎（`models.py`/`graph_builder.py`/`nodes/*`/`registry` 编译路径）在 P2 交付编译器之前**保持可运行**，供里程碑内部验收与既有已编译流使用。
- 切换日（P2 交付后）：`graph_builder/registry/nodes/*` v2 成为唯一执行路径，v1 `models.py` 及其 `WorkflowDefinition`/`NodeDefinition`/`OperatorLog` 删除，未编译集与已编译集合流。**无批量迁移步骤**（迁移器已删，§4.13）：需要保留的流以新 DSL 手工重建后 PUT 保存；DB 内 legacy 定义行已在 revision `r5a8c2e9d4f1` 删表时清空。v1 `StateModelFactory`/`utils.map_output_to_state`/`synthesize_run_input` **随 P2 切换日一并删除**（v2.2.1 修正：§10 门禁要求 `resolve_dot_path`/`dual_write|state_keys`/`_result\b` 在 P2 后 0 命中，原「P6 清理」口径与门禁冲突作废；测试删除前先确认零引用）。
- 切换回滚：里程碑整体 revert（git）+ DB 用切换前备份恢复（`alembic downgrade q2e5f7g9h3i4` 会重建 legacy 四表结构，但**不恢复数据**）——无中间态可退一半，这是合并交付 + 破坏性改造的既定代价（AD-V2-13、v2.2.0 ①②）。

### 11.3 spec 回写清单（本契约对 spec 的覆盖，评审后回写）

| spec | 原文 | 改为 |
| --- | --- | --- |
| spec-p1 §3 | `validate_v2(defn) -> list[str]` | 删除；并入 `validate_definition`（AD-V2-16） |
| spec-p1 §1 | 「PUT 一律写 v2」 | 维持原文（合并交付，AD-V2-13）；**v2.2.0：迁移器整体删除**，原「切换日一次性批量迁移 + error 流置 `needs_migration`」表述作废，改为「存量流以新 DSL 手工重建」；回滚语义 = 整体 revert + DB 备份恢复 |
| spec-p1/p2 全文 | P1、P2 两个独立里程碑 | 合并为一个交付里程碑（AD-V2-13）：阶段标题、验收命令、依赖关系相应重排；内部先后仍按「DSL 模型/校验/五表/store → VarPool/编译/执行链」 |
| spec-p1 §4/§5 | 迁移器 TC-P1-02/03、`M1..M14` 规则表 | 卡片取消；TC-P1-04/05/06 改为「三表读写 + DSL-only API + 快照」（v2.2.0 ①） |
| spec-p1 DB 段 | `workflow_definition` 加列方案 | 五表删表重建 + 定义三表为唯一真源（§4.17，v2.2.0 ②） |
| spec-p1/p2 全文 | `models_v2.py` / `*V2` 命名 | `dsl.py` / 去后缀命名（v2.2.0 ③） |
| spec-p2 §3.1 | `set(node_key, field, value)`；`init_inputs/init_static` | `set(field, value)`；`build_initial_state`；新增 `has/drain/scoped` |
| spec-p2 §3.1 | `class RefPath = tuple[...]`（语法错误） | `RefPath: TypeAlias = tuple[str, ...]` |
| spec-p2 §3.1/§3.3 | `WorkflowError` 基类；`ConditionTree` 定义于 conditions.py | `WorkflowEngineError`；模型移 dsl.py（数据/行为分离） |
| spec-p2 §3.5 | llm outputs `tokens: object` | `tokens: object{in,out,total}`（fields 显式） |
| spec-p2 §4.x/§12 | `output` 通道（流级 outputs）投影规则缺失 | **已闭合（v2.2.1）**：冻结「同名投影」为规范形态（V-23，唯一命中 + 直投），保存期校验 `OUTPUT_KEY_UNPROJECTED`（check_contracts）；此为2026-09-22历史闭合记录，task已由Spec02正式绑定替代；chat保留投影，见现行V-23/§4.20 |
| spec-p3 §3 | `RunRecorder.finish_run(run_id, result: RunResult)` | 保留；`RunResult` 唯一定义于 `models.py`，`registry.py` 原路径直接重导出，字段冻结于 §4.11（v1 形态 + workflow_version/root_run_id） |
| spec-p3 §4 | 建表/回填 migration | 审计两表由 P1 建好；v2.4.0 仅允许节点 `meta` JSON 列的保留数据增量迁移；不重建表，`root_run_id` 历史回填仍作废 |
| spec-p4 §3 | `WorkflowRuleError(WorkflowError)`；`validate_inputs_mapping -> list[str]` | 基类改 `WorkflowEngineError`；返回沿用 list[str]（规则级，不与 ValidationIssue 混用） |
| spec-p4 TC-P4-05 | `inherit_input` 迁移期兼容 / 解析期即拦截 | P4 裁决 4：通用 Node.config 保留；子流严格配置在统一保存校验中拒绝并返回 422，直接构造配置模型仍 ValidationError；无兼容迁移 |
| spec-p5 §3 | `FieldError` 未定义；`validate_inputs/outputs` 返回 `list[FieldError]` | `FieldError` 冻结于 outputs_contract.py（§4.15） |
| spec-p5 §3 | `extract_answer` 兜底 `ValueError` | 保留（保存期 ANSWER_OUTLET_MISSING 已拦截） |
| spec-p5 §1/§3/§4 | “PUT 只改 draft”、chat 只可空 outputs、React 回复读 response、422 detail、publish 幂等范围未限定 | **v2.6.0 已批准**：PUT 每次新 draft 快照，publish 新 published 快照；chat 可选必填 answer:str；react 读 result；错误用统一 `data.metadata.issues`；仅无 intervening PUT 的重复 publish 为 no_change。详见 [P5 书面设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md) |
| spec-p8 §2.4 | 边条件写作 `{op, path, value}` | 冻结形态为 `{op, left, right}`（`left` 通常是 `{ref: [...]}`；一元 op 无 `right`，§4.1/§4.4） |

## 12. 已决问题与遗留门控项（v2.3.0 Fix-01）

1. `json` 黑盒经 python 投影后，子字段类型只能靠人工声明（object+fields）。**已裁决**：v2 接受无自动样例推断；前端便利性（从样例响应推断 fields）保留为 spec-p2 §10 所列 UI 项，不进引擎。
2. `workflows.version` 为冗余值；快照 max(version)+1 为唯一编号来源。先分配再渲染，客户端 version 忽略；正常删定义保留快照/run，同 ID 重建续号。三表是当前业务定义真源，快照是历史与编号真源（§4.17）。
3. run 保留策略（TC-P3-09）是否级联删 `workflow_node_runs`。**已裁决**：是（FK CASCADE 已保证，debug TTL 清理只删主行即可）。
4. loop body 内 fan-out（body 含并行分支）。**已裁决**：P2 保存期拒绝（新 issue code `LOOP_BODY_FANOUT`，已加入 §4.5 ISSUE_CODES）；P6 再评估放开。
5. **Fix-01 原生执行预算门控 CLOSED（Task 2，2026-09-24）**：39 项原生实验覆盖长链、条件/嵌套 fan-out、重复激活、独立 loops、Send 与单入口环；§4.9 冻结 W+1 与子图 B+1。旧基础 25/深嵌套/公式不变结论撤销；生产实现必须复测并核对合成节点账本，同图嵌套及外部回边重入 loop 仍非法。
6. react 节点 `tools` 引用在 catalog 的暴露形态。**已闭环（2026-09-24 用户裁决，TC-P2-13）**：catalog **不新增 tools 段、不暴露工具清单**——它是变量目录，不是工具注册表；react 节点在 `nodes.<key>` 下只出 `outputs`（`result`/`messages`）与 `meta`，`tools` 引用的合法性由 `check_refs` 规则1/2 判定（`INPUT_PARAM_TYPES["react"]["tools"] = {list, json}`）。§4.6 冻结签名不变（`VariableCatalog` 仍为 `sys/input/config/state/nodes` 五段，无 secrets 段）。同轮定稿三项实现口径：① `CatalogEntry.path` 为**完整 ref 路径**（如 `["nodes","fetch","outputs","response"]`），可直接落入 `{ref:[...]}`/`${...}`；② `sys.iteration_index/iteration_item` **仅当定义含 loop 节点时**列出（chat 键仍按 `kind=chat` 门控，V-12）；③ `NodeCatalog.meta` **只列 `finished_at`**（str）。展开规则复用保存期口径：`type=json` 黑盒不展开、嵌套止于 `MAX_FIELDS_DEPTH`、节点outputs取§4.20有效模式契约（其他类型声明优先，空则回落描述默认）。
7. sdn 存量明文密钥：~~切换日批量迁移将报 error，该流置 `needs_migration` 不可执行~~（迁移器删除后该路径作废）。**已裁决（2026-09-21）+ 已落地（2026-09-22，P1）**：不给一次性豁免开关；sdn 样例已按新 DSL 手工重写为 `state` + `assign` + 条件回边的 dispatch 规范形态（spec-p8 §2.5 参考实现），密钥改为 `secrets.sdn_password.env: SDN_PASSWORD`（R5，`.env.example` 已登记注释项）；保存期校验对该样例零 error 级 issue。其余用户流如遇同类 error，一律 422 拒绝 + 人工修复后重新 PUT（AD-V2-20）。
8. sdn DSL 已保留为 tracked `app/sdn/config/sdn_alert_inspection.template.yaml`，由 `test_samples.py` / `test_samples_refs.py` 无条件校验。它是 P8 规范参考，不能据此宣称 assign/dispatch 业务能力已交付。Fix-01 条件 body、task 子流和负例全部在 tracked examples/fixtures，验收不依赖 ignored user YAML。
9. **历史裁决，task已由Spec02正式output替代（见现行V-23/§4.20）**。流级 `output` 通道的投影规则（v2.2.0 ⑥）。**已闭合（2026-09-22 用户裁决，v2.2.1）**：「同名投影」冻结为规范形态（V-23）——workflow `outputs` 的每个 key 必须在终端节点 outputs 契约中**唯一**命中同名 key（0 命中/多命中 → 保存期 `OUTPUT_KEY_UNPROJECTED`，check_contracts，TC-P2-04 附用例），编译期直投 `output.<key>`。投影实现归编译器（graph_builder），P5 `outputs_contract.validate_outputs` 只做运行期类型复核。
10. `kind` 可变性与 AgentApp 绑定校验（**已裁决，2026-10-10 用户裁决，v2.6.5**）。原状：PUT 的 upsert 直接覆写 `kind`，创建/改绑 App 接受任意 `workflow_id` 字符串，错误只在发布期或运行期暴露；前端绑定下拉列出全部工作流。两项裁决：① **`kind` 首次保存后不可变**——新增 issue code `KIND_IMMUTABLE`（已加入 §4.5 ISSUE_CODES）并**走 report 通道**而非新异常，使 PUT 与 `POST /workflows/validate` 给出同形态的字段级 422（定位 `kind`），删除后以同 ID 重建是唯一改类型途径；② **绑定期门禁取最严口径「存在 + `kind=chat` + `status=published`」**，创建与改绑同校验，前端下拉按同一条件过滤。先例：`LOOP_BODY_FANOUT`（本条第 4 项）同为「保存期新码 + 后续再评估放宽」。遗留非阻塞项：已绑定的 App 若目标后续被取消发布/改类型，下拉会显示裸值且再次保存将 422（`SubWorkflowNodeForm.vue` 的「保留当前值」禁用项是同类问题的既有解法），本次不实现。

## 13. 变更管理与 Phase 自检

- **2026-10-15 Spec03实施与验收收口**：批准的十任务计划及§4.21已实现；源码截至fc331678，一次fresh整段复核的两项Important及作者发现的审计default存在性问题均真实RED→GREEN修复。4452 unit、402 workflow集成、1486前端、静态/构建/编译、精确PG只读事务及本机资源CSP浏览器八场景通过；[报告](../workflow-config-redesign/evidence/spec-03/final/verification-report.md)记录94.26%后端/98.73%前端核心覆盖、初轮字体隔离缺口及最终重跑。保留快照/hash/pin/审计/L2/草稿，未引入历史兼容，Spec04仍待实施。

- **2026-10-15 Spec03计划与§4.21获批**：用户确认4ce948e7呈现的十任务计划及精确接口；F01起顺序实施，整体验收尚未完成，不提前标记交付。

- **2026-10-14 Spec02计划与§4.20获批**：用户“确认”批准0151be36所呈现文档；同步正式task输出、统一类型检查、采样省略、单一当前准入和精确新增接口。仅Task1实验通过可解除依赖门控，整体功能与验收完成状态见Spec02账本；不更改不可变快照/hash，不操作数据库。

- **2026-10-14 上线前01–04文档收口**：用户明确产品尚未上线、无兼容性问题；01已实现/复验/收口，02–04仅设计收口、待实施。移除双schema/解释器/转换器/旧版编辑器和历史兼容门禁；继续使用当前schema_version="2"，保留快照/pin/审计功能。§4.19集中当前DTO/注册/API与实际入口事实，归档提案不再是独立契约来源。本次只修改文档，不删除兼容代码、数据库或原验收证据；后续02 O05实现统一检查。

- **2026-10-14 Spec01历史参数补修**：后续只读验证复现旧provider保留键及token双表示被runtime新增拒绝，用户要求修复并commit。只修装配兼容，新提交门禁及全部冻结接口不变；35新RED→GREEN/87专项/4198unit/PG48及独立限定复核C0/I0/M0通过。已跟踪前端1418/type/build通过，当前工作区用户未跟踪“ 2”副本语法错误仍使typecheck FAIL，未改动/提交。最新[补修验收](../workflow-config-redesign/evidence/spec-01/history-compat-fix/verification-report.md)替代此前历史覆盖完整性判断；无正文/hash/DB迁移、push/merge/deploy。

- **2026-10-14 Spec 01 获批范围验收收口**：§4.19 的已批准描述/注册扩展与新提交/历史快照策略已实现，N01–N09 完成；独立终审两项 Important 经一次行为回归修复，后端4163、前端1418、一次性PG45与真实浏览器通过，workflow覆盖94.47%。[七维报告](../workflow-config-redesign/evidence/spec-01/final/verification-report.md)记录源码指纹、历史行为变化、完整证据和边界。只更新交付事实，不更改冻结语义；spec02–04未实施/未冻结，无数据库迁移、push/merge/deploy。

- **2026-10-13 v2.7.0 节点 key 值域放宽为 slug ∪ uuid4（用户裁决：key 改为前端自动生成的不可变 uuid，界面以 name 展示；无存量迁移）**：
  §4.1 拆分冻结正则——新增 `FIELD_KEY_RE`（`^[a-z][a-z0-9_]*$`，专管 FieldDef/SnippetFieldShape 等
  用户命名空间字段 key，**不接受 uuid 形态**），`NODE_KEY_RE` 改为双形态
  `slug ∪ ^[0-9a-f]{8}-…-[0-9a-f]{12}$`（小写 uuid4）。消费点 `validation.py:_check_node_keys`/
  snippet 入站校验统一 `.fullmatch`（顺带封堵旧 `.match` 尾随换行漏洞）。运行期引用解析
  （`.` 切分模板、`nodes__{key}__outputs` channel、pydantic 动态字段、langgraph 节点名）
  对连字符无假设，经实测全部兼容，零行为改动；DB VARCHAR(128) > uuid 36 字符，schema 不变。
  `snippet._paste_conflict_key`：slug 冲突保留 `_copy` 后缀，uuid 冲突分配全新 `uuid4()`
  （spec-p6-03 §"粘贴冲突命名"补 uuid 分支）。前端配套（agent-web）：新建节点 key 一律
  `crypto.randomUUID()`、key 输入框只读、改名机制整体删除、引用/边列表/入口下拉等全部展示
  `node.name`。既有 slug key 测试与手写 DSL 示例继续合法（双合法）。
- **2026-10-10 v2.6.5 kind 不可变与 AgentApp 绑定门禁（§12-10 用户裁决）**：§4.5 新增
  `KIND_IMMUTABLE`（结构码，宿主在 `_preview_definition` 内比对已存定义行后前插，
  `path=("kind",)`），§4.5 增「kind 不可变」段，P5 API 细则 AgentApp pin 段增绑定期门禁
  「存在 + `kind=chat` + `status=published`」。冻结的 `ValidationIssue` / `ValidationContext` /
  `WorkflowMeta` / `validate_definition` 及五个子检查器签名逐字不变，未新增 Phase 或异常类；
  PUT 与 `POST /workflows/validate` 共用同一投影，前端 `mapV2Issues` 无需改动即可定位到
  工作流面板。AgentApp 侧走 API → `agent_apps_service.validate_workflow_binding` →
  `workflow_bridge.assert_bindable_chat_workflow` 门面，校验先于任何写入。既有公共端点、
  数据表与执行路径不变；未 push/merge/deploy。

- **2026-10-08 P6-03 Task 1 闭环**：共享纯模型/HTTP DTO/六码已实现，源码6025ac9c；79专项/3700unit/lint/typecheck及168/168新增语句覆盖通过，两席独立复核批准（C0/I0）。[收口记录](evidence/p6-03/controller/task-1-closure.md)保存原失败和当前证据；两项Minor保留，Task2–6与整体验收待完成。旧公共函数/DSL模型/Phase/异常不变。

- **2026-10-08 P6-03 Task 0 技术门禁闭环**：候选 `7a09a63a` 的守卫 Important 经 `a610992c` 修复，两席独立限定复审全项 ADDRESSED，无新增 Critical/Important；[主控收口](evidence/p6-03/controller/task-0-closure.md)记录 EXP CLOSED、最终源/命令/结果与历史限制。仅关闭技术前置门禁，TC-01..06 与七维产品验收待完成；哨兵独立性 M3 与告警/来源/前端测试覆盖率边界保留，旧冻结接口和业务规则未改。

- **2026-10-08 P6-03 实施计划另获批准**：用户确认实际计划提交 `effdf1b7`，从 Task 0 顺序执行；当前 EXP OPEN、产品尚未编码，既有公共签名/字段/Phase/异常与业务契约不变。书面稿 `ed8c65a1` 的独立批准保持，下方“计划待批准”记录是前一交接时点。

- **2026-10-08 v2.6.3 P6-03 实际书面稿获批**：用户确认 `ed8c65a1` 的独立 spec/设计/定向增补；据此回写 §1–3/§4.3/§4.5/§4.16/新§4.18/§5/§6.2/§7/R12。新增六个 SNIPPET 定位码、两只读 HTTP、纯私有适配及冻结限额；所有旧公共函数/数据类/Phase/异常签名与旧 rewrite_ref_paths 行为不变，无迁移或执行路径。独立实施计划待批准，EXP-P6-03 OPEN，尚未编码/验收；此前 P6-02 六项 Minor 与各阶段验收边界保留。

- **2026-10-08 P6-02获批产品收口**：TC-01..07已实施/独立复核和[七维验收](evidence/p6-02/verification-report.md)，源码7c8620dd、证据76e23c79；一次整段和唯一限定复核闭环，M1/M8关闭，M2–M7六项非阻塞Minor保留。M7越界索引筛选探针真实exit1，当前完整HTTP响应及内部顶层排除不触达，不宣称过滤兼容完整；历史RED依赖provenance缺项仍披露。所有必需当前门禁/接口/无持久化/隔离证据通过，仅更新状态，§0–12冻结字节不变；P6-03/P7/P8未提前关闭，未push/merge/deploy/reset。

- **2026-10-05 P6-02 Task 1 闭环**：TC-01 DTO/纯目标校验/字面绑定已实施，`ca162cb` 经独立限定复验关闭 I1–I5；[收口记录](evidence/p6-02/controller/task-1-closure.md)保留同源码门禁/96.06%新增行覆盖率及一个非阻塞 serializer Minor，最终整段复核须处理。公共 DSL、数据类及既有公共签名未变；TC-02..07 和完整产品验收未关闭。
- **2026-10-03 P6-02 Task 0 EXP 闭环**：[探索记录](p6-02-exploration.md)及其持久证据通过独立契约/质量复核；`57bbf3e` 修复后的限定复审确认三项全部关闭。20 专项、3188 unit、lint/type/compile 同源码通过。仅技术门禁 CLOSED，TC-01..07 从 Task 1 顺序实施，未宣称产品交付；公共签名、数据类、业务行为不变。
- **2026-10-02 v2.6.2 P6-02 书面稿及 spec §2 增补获用户批准**：用户确认提交 `51257b8` 的[spec](spec-p6-02-single-node-debug.md)与[设计](../../superpowers/specs/2026-10-02-workflow-p6-02-single-node-debug-design.md)。§1–3/§4.5/§4.9/§4.11–12/§4.16/§5/V-03/R12 明确目标校验、临时根、请求内存记录、调试 HTTP 200 failed 及新诊断码；现有公共签名/数据类/正常入口/DB schema 不变。EXP-P6-02 OPEN，独立实施计划另行审阅，未编码或验收；本次批准不提前关闭 P6-03/P7/P8。
- **2026-09-30 P6-01B 实施与验证记录**：用户另行确认[八任务计划](../../superpowers/plans/2026-09-29-workflow-p6-01b-sse.md)后，沿当前分支逐任务实施/独立复核；整段复核后的唯一集中修复与限定复核已关闭四项问题，源码/测试截至 `b8dee89`。七维技术检查及冻结公共签名比对通过，最终文档收口与验收结论见[报告](evidence/p6-01b/verification-report.md)。保留历史广泛集成 exit 1 与适用未变化证据、最终受影响 PG9、warning/历史证据/平台边界；不改任何冻结签名或业务语义。P6-02/03 未实施，仍须分别冻结。未 push/merge/deploy。
- **2026-09-29 v2.6.1 P6-01B 书面稿获用户批准（历史）**：专项 [EXP](p6-01b-exploration.md) 只关闭技术可行性；批准的 [独立 spec](spec-p6-01b-sse.md) 与 [设计](../../superpowers/specs/2026-09-29-workflow-p6-01b-sse-design.md) 将运行级事件身份/顺序与 NodeMeta/RunEvent 尾部字段冻结于 §4.12，将 chat/task SSE、Answer、断线游标、Valkey 故障降级、权限和终态冻结于 §4.16。沿用 Valkey 作为部署缓存组件；不因本次批准更换 Redis。批准当时实施计划和产品验收尚未完成，不能将当时的契约冻结写成能力已交付；当前实现状态见上方记录。P6-02/03 仍待分别冻结。
- **2026-09-28 P6-01A 增补与验收**：已批准的完整 DSL v2 编辑器 spec 将管理员无写入 `POST /workflows/validate`、独立限流、与 PUT 共用的校验及脱敏字段定位写入 §4.16，`DSL_SHAPE_INVALID`/`NODE_POLICY_INVALID` 加入 §4.5，`AgentAppRead.workflow_version` 只读投影写入 P5 App pin 段。实施中补齐 React 的 `provider_ref` 可用性校验，并在不泄露任意输入键的前提下定位已注册固定端口；不改变既有冻结执行端口。TC-P6-01A-01..04 经[七维验收](evidence/p6-01a/verification-report.md)关闭；当时 01B SSE 的事件/checkpointer 契约仍须专项 EXP 后另行冻结，现见上方 v2.6.1 记录。
- **2026-09-26 v2.5.1 方案 B 修订，用户另行批准**：原 v2.5.0 冻结后发现 `ports.py` 在 `TYPE_CHECKING` 下从 `registry.py` 引入 `RunResult`，违反 §3/§4.12 的绝对禁止。用户确认共享数据模型方案：`RunResult` 与 `ExecutionLog` 同属 `models.py`，`ports.py` 只允许从该纯数据层导入 `RunResult`，`registry.py` 继续导出同一个类以保留旧公开路径；禁止接口层反向依赖行为模块。§2/§3/§4.11/§4.12/§11.3 相应修订，冻结字段、方法签名与业务语义不变。代码见 `2dc51bc`；方案 B 的独立限定复核通过，P4 整体验收另见 [验收记录](p4-acceptance.md)。
- **2026-09-27 v2.6.0 P5 书面稿获用户批准**：五项产品语义和三部分口头设计已逐项确认，新增 PUT/publish 双阶段不可变快照、AgentApp published chat pin、显式 query/history/Answer、全路径发布证明、严格 no_change 与端点字段错误规则。§1/§4.1/§4.5/§4.15–17/§6/§11.3 同步；书面批准不表示 P5 代码已交付。见 [设计](../../superpowers/specs/2026-09-27-workflow-p5-design.md)。
- **2026-09-26 v2.5.0 P4 修订，完整书面稿已批准**：八项逐项裁决见
  [P4 进度记录](p4-progress.md)；新增版本事实与深度上限、两诊断码、引用 Session/影响面
  接口，明确按 pin 单向嵌套、完整依赖链删除保护、保存期配置拒绝、节点边界超时及离线
  显式 pin。未改变三参数 WorkflowRunner、四个 rules 函数或 registry 公开执行签名。
  当时 P4 尚未编码/验收；这是 v2.5.0 获批时的历史状态。本次修订不使已验收 P3/Fix-01 结论失效。
- **2026-09-25 v2.4.0 P3 开工修订**：用户逐项批准 §1 的 P3/P8 边界、节点 meta 与
  最小增量迁移、会话审计权限、RunContext.input_data、离线 Langfuse 验收口径、running 中间态
  及旧接口可选固定 Sunset 日期。
  EXP-CALLBACK 技术探索已关闭（§7），P3 实施/验收尚未关闭；不得把本次契约批准写成实现完成。
- **2026-09-25 Task 12 交接**：Tasks 2–11 的原生/生产/隔离 PostgreSQL 证据已汇总到 [验收记录](fix-01-acceptance.md)，保留 P3–P8 边界；整分支终审待控制器执行。
- **历史：2026-09-24 v2.3.0 Fix-01 修订获批**：§3 变更清单逐项落入本契约；新增 sync DTO/服务
  端口与八个保存码，保留无关冻结端口。一次性历史 reset 仅为 §4.17 精确例外，正常删除
  保留历史不变；不得自动执行。Fix-01 整体验收未完成。
- **2026-09-24 Task 2 EXP 回写**：原生门控 CLOSED，§4.9 有限公式冻结；未修改任何生产编译器代码。
- 下列 v2.0–v2.2.2 记录为历史修订日志，旧 P1 409、旧预算安全结论不再构成有效要求。

- 变更记录：2026-09-20 草案；2026-09-21 全量文档审计修正 + **v2.0.0 冻结**（§0 四项裁决 + 补充裁决、§12 已决项）；同日第二轮评审（spec-p7/p8 + 四项歧义裁决：assign=set_state+覆写模板 / 环引用=方案 C / 禁无条件离环 / M9 升级）→ **v2.1.0 冻结**（新增 §4.1 StateVar 与两顶层字段、§4.2 state 根与 set_state、§4.5 十四个新 issue code、§4.6 state 区、§4.7 覆写例外、§4.8 三节点行、§4.9/4.10/4.12/4.13 扩展、V-19..V-22、§11.1 一行）。同日 spec-p7 §6 参考代码回填（neo4j 查询语义定稿：PLAN_JSON 形状 / Cypher / supervision 游标 = 可选输入键 `current_node` + `run()` 增同名形参 / next-node 失败回退完整 DAG）→ **v2.1.1**（签名扩展：Neo4jQueryPort.run 增 `current_node: str | None = None` 形参 + §4.8 neo4j 行增可选 inputs 键；spec-p7 §6 由待补转冻结）。2026-09-22 **P1 落地回写 → v2.2.0 冻结**（第三轮裁决，六项）：①**迁移器整体删除**（§4.13 整节作废、§2.1 白名单去 `migrate.py`、§4.5 去 `MIGRATION_*` 三码、§4.1 `status` 去 `needs_migration`、AD-V2-20 与 §11.2/§11.3/§12-7 相应改写；TC-P1-02/03 取消）；②**§4.17 重写**为「五表布局 + 定义三表 = 唯一真源」（`workflows`/`workflow_nodes`/`workflow_edges` 全列化，`body` 列与磁盘 YAML 降为运行态镜像，`workflow_runs`/`workflow_node_runs` 审计双表本轮建表，revision `r5a8c2e9d4f1` 删表重建、无回填）；③**全局去 v2 代码命名**（`models_v2.py→dsl.py`、`WorkflowDefinitionV2→WorkflowDefinition`、`NodeV2→Node`、`EdgeV2→Edge`、`StateVarV2→StateVar`、`*NodeConfigV2→*NodeConfig`、`load_definition_v2_from_yaml→load_dsl_from_yaml`、`create_v2_state→create_state`、`test_models_v2.py→test_dsl.py`；v1 同名类靠模块路径区分至 P2 删除）；④**§4.5 三处口径修正**（`ValidationIssue.path` 段一律 `str`、冻结 `MAX_FIELDS_DEPTH = 3`、`MEMORY_ON_TASK` 触发条件改为 `kind=task 且 memory.enabled=true`）；⑤**P1 过渡期运行态**入契约（§4.16：保存不编译 → registry 未编译集，`execute` 返回 409，GET 列表/详情合并两集）；⑥记录**遗留缺口**：流级 `output` 通道投影规则未冻结（§12-9，须由 P2 或 P5 闭合）。同步回写 spec-p1/p2/p3/p4/p5/p6/p7/p8 + README；spec-p8 §2.4 边条件示例由 `{op,path,value}` 修正为冻结形态 `{op,left,right}`。P1 实现偏差三项记入 spec-p1 §10。2026-09-22 **P2 开工前契约-spec 差异审计 → v2.2.1**（四项回写）：① `check_refs` 计数修正为**八规则**（含 dispatch 环 V-22；§4.5 注释与 spec-p2 TC-P2-04 同步）；② **output 同名投影冻结**（新增 V-23 + `OUTPUT_KEY_UNPROJECTED` 入 ISSUE_CODES + §11.3/§12-9 缺口闭合；用户裁决 2026-09-22：同名投影为规范形态 + 保存期校验，不引入显式映射声明）；③ **一元 op 违例双层口径定稿**（dsl 模型层 pydantic `ValidationError` + `evaluate_condition` 运行期 `InvalidRefError`，spec-p2 TC-P2-05 回写）；④ **v1 退役口径修正**（§4.10/§11.2 的「`StateModelFactory`/`utils.map_output_to_state`/`synthesize_run_input` P6 清理」与 §10 门禁冲突作废，改为随 P2 切换日一并删除）。2026-09-22 **TC-P2-01 开工歧义裁决 → v2.2.2**（第五轮裁决，一项）：`VarPool.__init__` 增可选关键字 **`state_vars: Mapping[str, StateVar] | None = None` + `writer_kind: str | None = None`**（`set_state` 的 add/last 判定与「仅 assign」运行期守卫在原冻结签名下无信息来源，用户拍板取「扩构造器」方案）；`set_state` 违例统一 `WriteOutOfScopeError`（非 assign / 只读池 / var ∉ state_vars）；派生视图（`iteration_overlay`/`scoped`）继承 `state_vars`、`writer_kind` 退化为 `None`。§4.2/§5 同步；spec-p2 §3.1 与 spec-p8 §2.2 回写。此后任何签名改动仍走本节变更流程（提案 + 影响面 + 评审），禁止静默修改。
- 每 Phase 交付自检（逐项打勾）：
  1. `uv run pytest -m unit tests/unit/workflow` 全绿；新增文件覆盖率 ≥ 80%
  2. `uv run pytest -m integration tests/integration/workflow` 全绿
  3. `make lint && make typecheck` 通过
  4. §10 对应阶段门禁全绿
  5. 本阶段 spec 的 TC 全部关闭 + DoD 全勾
  6. 触及签名的改动未偏离本文件 §4（或已走变更流程）

- **2026-10-06 P6-02 Task 2 闭环**：TC-02 只读事实、精确 pin、hash 与准备响应已实施，`303c5f2` 经独立限定复验关闭 I1/I2；[收口记录](evidence/p6-02/controller/task-2-closure.md)保存同源码门禁、97.06% 修复新增行覆盖率与两个非阻塞 Minor 的最终复核义务。公共端口及正式审计行为未变；局部 fact reader 不释放 caller 事务，Task5/7 仍需证明真实只读事务生命周期。TC-03..07 和完整产品验收未关闭。

- **2026-10-06 P6-02 Task 5 闭环**：TC-05管理员临时调试HTTP入口、容量/错误准入、真实Session释放和断线worker已实施，`2c12a69`独立SPEC/QUALITY均批准；[收口记录](evidence/p6-02/controller/task-5-closure.md)保存同源码门禁、139/142新增语句覆盖率、原始失败及三项Minor最终复核义务。冻结接口/行为不变；§4.16“已批准、未实施”标签是2026-10-02冻结时状态，以本条及头部为当前实施状态。TC-06/07、实际PG零写入、完整产品和七维验收未关闭，P6-03未冻结。

- **2026-10-06 P6-02 Task 6 闭环**：TC-06临时前端DTO/API/面板/画布接线已实施，`dfe5c11`关闭两席独立复核的非草稿capture和key恢复锁定问题，独立限定复核全项ADDRESSED；[收口记录](evidence/p6-02/controller/task-6-closure.md)保留965前端/强制type/build、适用后端门禁、最终新增执行行307/307及原始失败/保密例外/Minor。仅TypeScript default形状补齐absence、两全新debug请求禁auth replay，正式后端冻结签名/数据类/业务规则不变。TC-07实际PG/golden/整段复核/七维产品验收未关闭，P6-03未冻结。

- **2026-10-09 P6-03 TC-02 状态收口**：源码 4273fff5 + 布局修复 fa447a08 经两席限定复审通过；65 专项/3765 unit、lint/typecheck 同源通过，累计变更覆盖 277/292。仅完成纯导出卡，不改变冻结语义；配置准入及后续 HTTP/DB/UI/七维验收继续待完成，见[收口](evidence/p6-03/controller/task-2-closure.md)。

- **2026-10-09 P6-03 TC-03 状态收口**：纯准备源码 6bdc36cf 经两个 Important 修复及两席限定复审通过；3844 unit、lint/typecheck、748 覆盖率回归同源通过，累计变更覆盖 430/448。仅完成纯准备卡，冻结接口/语义不变；配置准入及后续 HTTP/DB/UI/七维验收仍待完成，见[收口](evidence/p6-03/controller/task-3-closure.md)。

- **2026-10-09 P6-03 TC-04 闭环**：已提交只读事实与两个管理员接口源码 `2f369cf7` 经两席独立初审、HTTP mock 归一化 I1 修复及两席限定复审闭环；106专项/3950unit/lint/typecheck 同源通过，产品419/444（94.37%）。[主控记录](evidence/p6-03/controller/task-4-closure.md)保存全部失败、原字节证据及九项工程裁决；冻结接口/业务规则未改。真实PG/前端/三条产品链与整体七维验收留TC05/06。

2026-10-09 TC-P6-03-05 收口：前端源码 `863529ed`；两席初审发现解析异常丢失请求上下文的 I1，经真实 RED（16FAIL/67PASS）修复和两席限定复审关闭，无新增 Critical/Important。最终 137 专项、1108 前端全量、3950 后端 unit（442 deselected、4 条既有告警）、强制前端类型/构建和后端 lint/typecheck 同源通过，修复产品行6/6、累计321/323（99.38%）；1421个提交文件与复核字节一致。见[Task5收口](evidence/p6-03/controller/task-5-closure.md)。原 Minor 证据缺口和浏览器数值限制保留到最终复核；额外全原始证据空白检查 FAIL 与当前14源码检查 PASS 分开记录。真实PG、后端生成golden、完整产品链/性能和整体七维验收继续待完成，进入Task6。

2026-10-10 TC-P6-03-06 技术收口：产品链/观察器测试提交 `dd88d088`，最终作用域修复 `2334c51b`；原 Task6 产品 RED NOT_OBTAINED、推测产品修复 N/A，观察器与最终 I1 有各自真实 RED/GREEN，未制造失败。一次整段最终审查与唯一限定复核闭环，I1 ADDRESSED、SPEC PASS/QUALITY APPROVED，8项非阻塞Minor保留。final-source-2九门禁同源通过：3986后端unit、1124前端、16native；变更产品执行行BE1317/1367（96.34%）、FE358/359（99.72%），19文件各自≥80%。1515冻结候选及1525修复提交blob字节经主控独立核对；613输入冻结快照身份不变。详见[七维报告](evidence/p6-03/verification-report.md)和[交接](p6-03-acceptance.md)。文档候选8份/265本地链接及21冻结Python块核对通过；5462份本轮workspace文件已逐字节持久归档并仅清理本计划目录；P6-02既有Minor及P7/P8保持独立边界。
