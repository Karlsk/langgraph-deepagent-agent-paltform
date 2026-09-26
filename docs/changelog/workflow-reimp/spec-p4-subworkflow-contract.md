# Spec-P4 · subworkflow 契约化：映射校验 / 版本钉选 / 依赖保护

> 阶段：P4；2026-09-26 **获批范围已实现、独立复核并完成正式验收**。
> 八项语义已逐项确认；具体记录见 [P4 进度与裁决](p4-progress.md)。
> 上位：[CONTRACT-v2.md](CONTRACT-v2.md) v2.5.1，当前冻结生效。
> 前置：P1/P2 + Fix-01 已验收；P3 审计联测基础已验收，见各阶段验收记录。
> 上游分析：[analysis-05 §1.d / §1.e](2026-09-20-analysis-05-issues-and-backend-redesign.md)。

## 1. 目标与验收原则

让任何实际执行的子流调用都使用明确版本、明确入参和明确出参，保存时发现依赖错误，
运行时保留防线；父子执行互不污染，删除不会破坏当前定义仍在使用的依赖链。

- `inputs_mapping` 的键、类型和引用按**所选子版本**校验，不随子流最新草稿变化。
- 子节点 outputs 在保存时自动同步为所选子版本的完整 outputs 契约；父流只收到这些字段。
- 服务端保存未指定版本时，选择当时最新快照并持久化数字 pin；执行从不回退最新版。
- 仅允许父 chat/task → 子 task。沿钉选快照单向嵌套；同一路径重复 workflow_id 即拒绝，版本不同也不例外。
- 根计第 1 层，程序级默认最多 3 层；环、深度、kind 在保存期和运行期双检。
- 引用投影、定义三表和新版本快照同事务；删除保护覆盖当前定义实际可达的完整依赖链。
- 子流超时在执行边界检查，失败与 P3 审计真实对应，不承诺强制终止同步代码。

Fix-01 已验证父 loop → task 子流 → 子流自身 loop 的四种串并组合；P4 必须在真实 pin、
规则和持久化接入后重复验证。保留独立 VarPool、迭代游标和执行步数预算；父轮次数据只能
通过 mapping 显式传入。既有证据见 [Fix-01 验收](fix-01-acceptance.md)，不能替代本阶段验收。

## 2. 范围与设计取舍

本轮包括 TC-P4-01..06、上述八项裁决及相应回归。保留当前分支和逐任务子代理实施、
独立复核的既定方式。本稿于提交 `518c22b` 后获用户回复“确认”；实施计划另行呈现审阅。

范围外：P5 的依赖发布门禁、发布/版本查询端点和整体 task/chat 改造；P6 的流式透传、
取消接口；整个工作流 `features.timeout` 的执行机制；到期强杀；前端功能；历史 reset。
P4 新增保留数据的引用表迁移，不清理定义、版本或审计，不自动改写历史快照。

采用的方案是“宿主提供不可变版本事实，纯校验入口解释这些事实”。另外两种方案不采用：
只看最新定义的 ID 图会误判历史 pin；让校验器查询 DB 会破坏依赖方向及离线使用能力。
运行端口保持三参数，通过本次不可变父定义取 pin/timeout，不把控制信息塞进业务 payload。

## 3. 接口与事实边界

### 3.1 子流配置

准确模型见 CONTRACT §4.8，公开路径仍为 `app.workflow.nodes.subworkflow_node.SubWorkflowNodeConfig`。

| 字段 | 约束 |
|---|---|
| workflow_id | 合法非空工作流标识 |
| version | 正整数或 None；API 保存可省略/None，运行必须是明确正整数；不接受 bool/字符串 |
| inputs_mapping | 必填字典；无输入时显式 `{}`；每个值使用统一值语法 |
| timeout | 正整数秒，默认 600；不接受 bool/字符串 |

`Node.config` 保持通用字典。子流配置模型 `extra="forbid"`，统一保存校验拒绝
`inherit_input`、`input_map`、拼写错误和其他未声明字段；直接构造配置模型也拒绝。
YAML/DSL 通用解析不负责这些节点专属检查，原“解析期已满足、无需代码”的断言作废。
保存不得实例化运行节点或编译图；配置模型可经纯数据实现供校验与节点共同复用，
公开导出路径保持不变，私有组织方式在计划中说明。

### 3.2 保存校验事实

CONTRACT §4.5 的 `ValidationContext` 增加：

```python
workflow_versions: dict[str, dict[int, WorkflowDefinition]] = Field(default_factory=dict)
max_nesting_depth: int = Field(default=3, ge=1)
```

`known_workflows` 继续表示当前仍存在的工作流；`workflow_versions[id][version]` 保存
宿主提供的隔离快照，id/version 键必须与正文一致。旧 `WorkflowMeta.inputs/kind` 不能
替代所选快照的字段。宿主对相关依赖加载完整事实，不能因漏查误判为可保存。

`validate_definition` 在隔离副本中解析 pin、同步子节点 outputs，再执行原检查器顺序；
不修改调用者定义和上下文。宿主复用同一私有归一化逻辑持久化最终副本，不另建 API 规则。
原 `validate_definition`、`check_*` 和四个 rules 函数的公开签名不变。

自动 pin 仅针对此次待保存定义的直接子流节点。快照内的下级 pin 必须已经明确；不能
递归改写历史快照来“修复”旧的未指定版本。新保存所用完整链路必须同时满足当前定义存在、
指定快照存在且内容有效；坏链报错，修复按子流到父流顺序经正常 PUT 创建新版本。

### 3.3 规则、映射与 outputs

纯规则仍为 CONTRACT §4.14：`check_nesting_kind`、`check_cycle`、`check_depth`、
`validate_inputs_mapping`。规则级返回保持 list[str]，结构化 issues 由统一校验入口生成。

版本遍历按每条实际钉选路径执行，不将不同路径的同名不同版本合并成一个 ID 图。
例如 A@2 → B@1，B@1 无子流，而 B@2 → A@1：不得仅因最新定义的 ID 图互指而判环。
但 A@2 → B@1 → A@1 必须拒绝，因为同一路径重复 A。所有声明的子流调用都检查，
不因所在条件分支暂未执行而豁免。不同独立路径可以复用同一工作流。

mapping 缺必填键/有多余键分别使用 `MAPPING_MISSING_FIELD` / `MAPPING_EXTRA_KEY`。
字面量及模板结果可静态判断的类型由纯规则检查，ref 的源类型由 `check_refs` 按子契约
比较，类型冲突使用 `REF_TYPE_INCOMPATIBLE`。所有引用递归走既有 `extract_ref_paths`，
保持拓扑可见性、loop 作用域、json 黑盒和既有类型兼容规则；不能跳过映射里的嵌套引用。
FieldDef 的 list 无元素类型，本轮验收 list-vs-str，不承诺 `list[str]` 元素级检查。
缺省与可选字段沿用既有 FieldDef/初始化语义，不以 P4 新造另一套默认值规则。

选中子快照的 outputs 是子节点 outputs 的唯一来源，在保存副本中完整替换客户端声明，
包括 fields、required、default 等属性。父引用和同名 output 投影校验必须看到同步后的
契约；不能先使用客户端旧声明通过校验，再在持久化时替换。运行仅返回子流声明字段，
缺失/类型错误沿用中央契约闸门；内部 input/sys/节点状态不作为结果返回。

### 3.4 存储接口及响应

准确冻结定义见 CONTRACT §4.17：

```python
class WorkflowReferenceImpact(BaseModel):
    workflow_id: str
    node_key: str

def rebuild_references(session: Session, workflow_id: str) -> None: ...
def assert_deletable(session: Session, workflow_id: str) -> list[WorkflowReferenceImpact]: ...
```

`rebuild_references` 读取同事务内已 flush 的当前定义，替换当前父流的直接引用，不自行提交。
`assert_deletable` 只读返回影响面，结果按 workflow_id/node_key 去重排序；非空由路由
返回 409，统一信封 `metadata.referenced_by` 为对象列表。间接依赖的来源指向仍存在的
当前父定义及其第一跳节点，不能返回已经被新版本删除的历史节点冒充当前节点。

新增诊断码：`SUBWORKFLOW_CONFIG_INVALID` 为 error，`SUBWORKFLOW_VERSION_PINNED` 为 warning。
成功保存响应保留完整已提交 DSL，并在 `metadata.warnings` 追加自动 pin 提示：

```json
{"code":"SUBWORKFLOW_VERSION_PINNED","workflow_id":"parent","node_key":"call_child","referenced_id":"child","version":3,"field":"nodes/0/config/version"}
```

每个自动 pin 节点一项，按节点声明顺序；显式 pin 不发此提示。镜像失败告警保留原格式，
与 pin 提示共存，不能相互覆盖。保存失败不得返回“已固化”的成功提示。
422 仍按既有 `metadata.issues` 投影，位置与诊断不得回显密钥输入。

## 4. 保存、删除与执行流程

### 4.1 保存事务

1. 通用 DSL 解析，定位请求中的父 workflow_id；不信任客户端顶层版本号。
2. 宿主取得跨进程的依赖写入协调，在一致事务中加载当前定义及必要的版本事实。
3. 唯一校验入口解析直接子 pin、同步 outputs，并检查结构/契约/引用/嵌套；失败返回 422。
4. 复用同一事实与归一化逻辑，分配父版本 max+1，写三表、完整快照与直接引用投影。
5. 一次提交；任何失败全部回滚，既有定义/快照/引用不变，不发布镜像或缓存。
6. 提交后沿用 Fix-01 的权威回读、未编译定义发布及尽力镜像更新；返回最终 DSL 与告警。

并发父保存/子删除、两个工作流交叉保存必须等价于某个串行执行顺序；不能只靠原单 ID
锁，也不能在提交后再重算引用。锁定顺序及超时处理必须固定，覆盖直接 store 入口。
计划须给出 PostgreSQL 多连接竞争测试；不能用单线程替身代替并发正确性证明。

### 4.2 引用表与删除

新增 `workflow_reference`：id 主键；workflow_id 外键引用 workflows、ON DELETE CASCADE；
referenced_id、referenced_version、node_key 非空；唯一键仍为
`(workflow_id, referenced_id, node_key)`；workflow_id 与 referenced_id 均有查询索引。

表只存**当前父定义的直接引用**，不存历史父版本全量边，不替代不可变快照。删除时沿
当前定义及其所选快照继续展开，保护完整依赖链：A 当前 → B@1 → C@1，即使 B 当前
已是无 C 引用的 B@2，C 仍不可删除。影响面包含 A 的第一跳子流节点。

仅存在于历史、当前定义已不可达的引用不阻止删除。删除父定义级联删除它的直接引用行，
保留快照与审计；历史运行需要的显式 pin 仍可解析。日常执行入口对已删除 workflow_id
继续返回 404，同 ID 重建沿历史 max+1，不改变旧 pin。

引用表迁移保留现有数据，既有当前定义的投影须重建。表空、投影未重建或事实损坏不能
被解释为无依赖；以当前定义/快照复核或明确拒绝相关删除。坏的历史 pin 不自动改绑，
通过人工修正当前定义、正常 PUT 形成新快照；本轮不执行 reset。

### 4.3 运行与隔离

宿主从 DB 加载根及所选可达快照，registry 仅消费隔离事实、不查库；缓存仍按 `(id,version)`。
三参数 WorkflowRunner 保持不变，私有适配以本次不可变父定义和节点键取得 pin/timeout。
冷缓存、进程重启、执行过程中父/子更新都不能改变已选版本；同一父运行调用子流两个
不同版本时各自解析，不被以 ID 为键的“最新版字典”覆盖。

mapping 每次通过 resolve_value 取隔离副本。子流建立自己的 input/config/secrets/sys、
state 与节点池；只透传规定的 run/root/parent/session/trace 关联，不复制父池或 loop overlay。
父节点 `sub_run_id` 指向实际子 run；子失败传播到父调用节点及父 run，保留真实审计关系。

CLI/直接 registry 执行要求配置有显式 pin，且所需版本已经加载。遗漏 pin 或找不到版本
必须在相关调用执行前报错，不回退最新版、不临时改写 pin、不自动连接数据库。
tracked 示例与测试 fixture 应补显式 pin；不能通过放宽运行守卫维持旧样例通过。

### 4.4 超时边界

子流调用开始用单调时钟计算绝对期限，包含其解析/编译耗时；有效期限取本调用期限与
祖先子流期限的较早者。进入更深子流不会重置上层计时，兄弟调用、loop 实例及其他 run
不得共享可变期限。只传执行期限，不传父 VarPool/游标/步数预算。

在业务节点启动前、返回后，以及 loop 调度、子流进入/返回边界检查。到期后不再启动
后续业务节点；并行中已经启动的任务等待真实返回，超期结果不作为成功输出发布。
通过既有 NestedWorkflowError 传播失败，父调用节点和受影响子 run 留失败审计。
已经成功完成的节点保留其真实状态；期限不放进业务 outputs。

同步节点不支持任意时刻强制终止，可能晚于期限才返回；代码永不返回时，不能承诺本
机制强制结束。HTTP/沙箱等自身超时继续有效。测试用可控单调时钟和事件同步，避免
长时间 sleep；验证停止推进、嵌套期限取最早、并发隔离与实际结束后才完成审计。

## 5. 任务卡与行为证据

### TC-P4-01 · 嵌套规则

- 纯函数：任何父类型嵌 chat 拒绝；chat/task → task 通过；根含在最多三层中。
- A@2 → B@1 → A@1 拒绝；A@2 → B@1（叶子）不受 B@2 → A@1 的边干扰。
- 同一路径不同版本也不能重复 ID；不同独立分支复用同一子流允许。
- 保存期 422 与运行期守卫一致；宿主配置深度上限同时作用于两端。
- 对应 `tests/unit/workflow/test_rules.py`、`test_subworkflow_validation.py`、运行嵌套测试。

### TC-P4-02 · 映射与契约同步

- 子输入含 required list 字段：缺键、多余键、str 源分别 422；list 源通过。
- 字面量、模板、直接/嵌套 ref、json 黑盒、loop 可见性沿用统一规则。
- child 不存在/无快照/指定版本不存在均拒绝；类型取指定快照，不取最新版本。
- outputs 自动同步后，父引用及 output 同名投影正确校验；客户端旧声明不能影响结果。
- 输入定义和上下文不被校验修改；无子流定义仍可无 DB 上下文校验；保存不编译。
- 对应 `test_subworkflow_validation.py` 及 API 保存集成测试。

### TC-P4-03 · 实际运行、隔离与超时

- 只传 mapping；父 messages/其他节点输出/loop overlay 不进入子池。
- 子流只返回声明 outputs；缺失或类型错误失败；P3 子 run、父节点关联正确。
- 真实编译器复测父 loop → task → child loop 四种串并组合，含显式 iteration_item 映射。
- 超时后不启动后继；运行中节点未返回时不声称已结束；返回超期不发布成功输出。
- 验证首节点前已超时、最后节点返回后超时、loop 调度、嵌套期限、并发兄弟及不同 run 隔离。
- 对应节点/registry 单元测试、P3 审计与隔离 PostgreSQL 联测。

### TC-P4-04 · 版本不可变

- 自动 pin 持久化到当前定义/快照/镜像/引用，响应提示正确；显式 pin 不发自动提示。
- 子更新到 v4 后父仍执行 v3；父更新也不改变 active run 持有的子 pin。
- 清缓存/新建 registry 后从持久快照仍可执行 v3；同父两个节点可分别执行同子不同版本。
- 历史父快照仅有的子依赖在当前定义删除后仍按保留快照解析，不能误用同 ID 重建后的版本。
- CLI/直接 registry 缺 pin 或缺目标版本拒绝；已有正确 pin 的离线执行通过。
- 对应 `test_version_pinning.py`、CLI 测试及历史快照集成测试。

### TC-P4-05 · 旧字段排除

- `inherit_input`、`input_map`、未知字段统一保存 422/SUBWORKFLOW_CONFIG_INVALID，零持久化。
- 通用 DSL 仍接受开放 config；严格子流配置直接构造时 ValidationError。
- inputs_mapping 缺失、version/timeout 非法值被拒绝；有效空 mapping 明确 `{}`。
- 不做兼容迁移；未知插件草稿的通用结构校验保持原行为。
- 对应 `test_subworkflow_validation.py`、`nodes/test_subworkflow_node.py`、API 测试。

### TC-P4-06 · 引用持久化与删除

- 保存/重存父流后直接引用行准确且无残留；删除父流级联删投影、保留快照/审计。
- 被直接或经旧版中间子流间接引用时删除 409，metadata.referenced_by 稳定、去重、可定位。
- 纯历史不可达引用不阻止删除；子新版本不改变父 pin 或引用投影。
- 引用写入失败时三表/快照/引用全部回滚；没有缓存/镜像发布。
- 多连接并发父保存与子删除、互相引用保存无悬空依赖/漏检；同 ID 保存版本续号不回归。
- 迁移保留数据；空/滞后引用投影不使删除错误放行；损坏事实明确失败，不当成无引用。
- 对应 `tests/integration/workflow/test_workflow_reference.py` 及迁移、事务竞争测试。

## 6. DoD（1–8 全部完成）

- [x] TC-P4-01..06 的行为、失败和并发用例全部有实现、测试与独立复核证据。
- [x] 冻结公开签名与已批准契约一致；三参数 WorkflowRunner 保持不变。
- [x] 保存不编译；校验入口唯一；版本链/映射/配置错误稳定 422，受引用删除稳定 409。
- [x] 当前/历史/删除/重建/冷缓存情况下 pin 均不可变；离线入口不回退最新版。
- [x] 父子池和 loop 隔离、P3 run 树关联及失败审计通过联合验收。
- [x] 超时行为与文档限制一致，无假终止、成功输出或串运行期限。
- [x] 项目要求的单元、工作流集成、lint、typecheck、红线门禁通过，新增代码覆盖率 ≥80%。
- [x] rdp-verification 验收、证据归档、原 spec/导航/遗留项收口完成。

## 7. 验收与交接

2026-09-26 当前结果见 [P4 验收与交接](p4-acceptance.md)：最终源码 `cf6032d`，完整单元 2847、工作流 PostgreSQL 320 通过；新增可执行行覆盖率 97.07%。既有 `ports.py` 类型导入冲突已按另行获批的 v2.5.1 方案 B 修复；最终技术验证 2850 单元、320 工作流 PostgreSQL、650/669 新增可执行行覆盖和依赖门禁通过。DoD 8 的文档、归档、链接及本任务资源清理已完成。详见 [最终技术验证](evidence/p4-acceptance/verification-final.md)。

```bash
uv run pytest -m unit
uv run pytest -m integration tests/integration/workflow
make lint
make typecheck
```

每任务遵循项目 AGENTS.md 的 TDD 与门禁；最终覆盖原 spec 工作流单元集和完整项目单元集。
集成仅用隔离测试数据库，单元测试零真实网络/LLM。精确测试选择、覆盖率命令、数据隔离、
故障注入和证据路径在批准后的实施计划中给出，不借用 P3 数字作为 P4 结果。

执行器完成最终代码复核后，先把任务映射、裁决、测试与复核证据持久归档，再做
rdp-verification 和文档收口；最后才清理本任务临时资源、处理分支交付。无自动推送/合并。

## 8. 前端对接与限制

未来子流表单按选中版本展示 inputs/outputs，映射值使用统一变量选择器；P4 不实现前端。
当前没有完整历史版本详情端点，不能用 GET 当前定义替代所选版本的契约；该端点归后续阶段。
自动 pin 提示与删除影响面格式见 §3.4。

快照目前是 PUT 即产生，P4 允许引用满足契约的草稿快照；依赖必须 published 的规则留 P5。
历史数据不自动补 pin；未钉选的旧链需正常保存产生新快照。节点边界超时不是严格墙钟
截止或副作用回滚；外部操作和已执行代码产生的副作用不能由该机制撤销。

## 9. 批准与实施交接

2026-09-26，用户在审阅提交 `518c22b` 后回复“确认”，批准本 spec 及 CONTRACT 的
P4 修订。八项裁决、准确字段、签名、响应形状、失败路径和验收矩阵一并进入冻结版本
v2.5.0。实施计划见 [P4 实施计划](../../superpowers/plans/2026-09-26-workflow-p4-subworkflow-contract.md)，
该计划于提交 `3f22711` 后获用户回复“确认”，开始实施；该批准当时不代表 P4 已实现或验收；最终交付见 [P4 验收与交接](p4-acceptance.md)。
