# P4 Subworkflow Contract Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` to implement this plan task-by-task. Steps use checkbox syntax. 用户已选择当前 `workflow-reimp` 分支、逐任务实施子代理与独立复核；不重问工作区或执行方式。**本计划于 2026-09-26 获用户确认，开始实施；进度以任务账本及 p4-progress.md 为准。**

**Goal:** 完整实现 TC-P4-01..06：明确版本、输入输出契约、单向依赖、删除保护和可核实的子流超时。

**Architecture:** 宿主读取当前定义及不可变版本快照，纯校验器只解释注入事实；事务保存归一化后的定义、快照和直接引用投影。运行持有按 `(id, version)` 选择的隔离快照，三参数 runner 从本次父定义取得 pin/timeout；期限在节点边界检查。依赖变更串行协调，执行不持有 DB 锁或共享 Session。

**Tech Stack:** Python 3.13、Pydantic v2、LangGraph/LangChain 1.x、SQLModel/SQLAlchemy、PostgreSQL、Alembic、FastAPI/slowapi、pytest/pytest-cov、ruff、pyright。

**Spec:** [P4 spec](../../changelog/workflow-reimp/spec-p4-subworkflow-contract.md)；最高权威 [CONTRACT v2.5.1](../../changelog/workflow-reimp/CONTRACT-v2.md)。用户已批准提交 `518c22b` 的完整书面稿。裁决与唯一阶段进度源：[p4-progress.md](../../changelog/workflow-reimp/p4-progress.md)。本计划步骤勾选记录任务执行，不另建竞争的阶段状态表。

## Global Constraints

- 范围 TC-P4-01..06；不实现 P5 发布/新端点、P6 流式/取消、整个工作流 features.timeout 或到期强杀，不执行历史 reset。
- 冻结签名逐字核对：WorkflowRunner 三参数、registry/NodeDeps/RunRecorder 公开接口不变；ValidationContext 只按 §4.5 增两字段；两个新增 store 服务与 DTO 按 §4.17。
- 根计第 1 层，默认最多 3 层；同一路径重复 workflow_id 即拒绝，包括不同版本；沿实际 pin，不合并版本边。
- 引擎不查 DB，不 import app.core；dsl 只依赖数据工具；P4 验收时另获批准的 v2.5.1 允许 ports 仅引用本包纯数据 models.RunResult，仍禁止依赖 registry 等行为模块。宿主适配仍在 store/api/host bridge，不能让节点反向依赖 registry。
- mapping 必填（空也写 {}）；version 是正整数或保存期 None；timeout 正整数、默认 600 秒；整数均拒绝 bool/字符串。
- 保存不实例化节点、不编译；统一 validate_definition，引用只走 extract_ref_paths/resolve_value；未知插件草稿通用规则不收紧。
- 不修改输入定义/事实；输出契约取所选子快照；父子池/游标/步数预算隔离；期限为调用链控制信息，不写业务 payload/outputs。
- 依赖投影/三表/快照同事务；失败零新快照/投影/镜像；现有调用方写事务不能被私自 rollback。正常删除保留历史，同 ID 重建续号。
- 所有 DB/file 同步适配在宿主 worker 内执行，Session 不跨并行节点；业务执行不持定义锁。
- TDD RED → GREEN → REFACTOR；每任务 `uv run pytest -m unit`、`make lint`、`make typecheck`；新增代码覆盖率 ≥80%；单元测试零真实网络/LLM。
- 所有 imports 位于文件顶部；structlog 小写下划线事件；异常用 logger.exception；重试若必要只用 tenacity；控制台使用 rich。
- 只改本次文件，保留用户修改；逐任务 conventional commit，不自动 push/merge/deploy。任何新冻结契约冲突停止受影响部分并报告，不能在计划中覆盖契约。

## Review Focus

1. 同一根执行的两个分支选中同 ID 不同版本，不能被 ID-only map 合并或造成假环；Task 4 真实执行测试。
2. 引用投影缺失或陈旧时不能错误放行删除，尤其 A 当前 → B@1 → C 与 B 最新无 C；Tasks 2/3 删除测试。
3. 保存者持有单 ID 锁再等待全局依赖锁时不得反向获取其他 ID 锁；Task 3 多连接竞争测试用事件控制顺序并设限时。
4. 节点已经启动但尚未返回时，超时不能让审计先报 finished 或发布迟到成功输出；Task 5 事件/假时钟测试。
5. 自动 pin 告警、镜像失败告警同时出现时不能相互覆盖；校验失败不得报告已保存，错误不能回显秘密；Task 3 API 信封测试。

## 基准、证据与任务结构

本计划编写前实测源码/依赖未变，基准 `518c22b6bcd97c363771785dec12c04c083bd341`：
2716 unit passed / 328 deselected；lint 通过；pyright 0 errors / 0 warnings。
证据：[P4 基线](../../changelog/workflow-reimp/evidence/p4-baseline/README.md)。集成尚未重跑，不能引用 P3 集成结果冒充 P4 基线。

任务依赖：`1 → 2 → 3 → 4 → 5 → 6 → 7`。不并行修改共享文件。
Tasks 1–5 各自产出可独立测试的接口；Task 6 交付跨接口行为与最终代码复核；Task 7 正式验收及收口。
每项完成：保存 RED 原因、GREEN 日志、diff、commit、契约复核和质量复核结论；修复回到原实施者，复核者保持独立。

文件边界：

| 文件 | 本轮责任 |
|---|---|
| app/workflow/rules.py（新增） | 纯规则、共享子流配置数据模型、私有版本链遍历/期限上下文；不查 DB、不依赖节点行为 |
| app/workflow/validation.py | 两事实字段、两诊断码、唯一归一化入口、子契约 ref 类型和嵌套校验 |
| app/workflow/store.py | 快照事实读取、引用 DTO/服务、事务协调和原保存/删除路径接入 |
| app/models/workflow_definition.py | WorkflowReferenceAsset；不修改其他模块模型 |
| alembic/versions/v8d4b0f5c3e2_add_workflow_reference.py（新增） | down_revision=u7c3a9e4b2d1；仅新增引用表/FK/索引 |
| app/workflow/api.py | worker 编排、422/409/告警响应；不复制规则 |
| app/core/config.py、.env.example、app/main.py | WORKFLOW_SUBWORKFLOW_MAX_DEPTH 正整数配置，统一注入保存与执行 |
| app/workflow/registry.py、nodes/subworkflow_node.py | 本次父定义选 pin、版本事实/缓存、runtime guards、结果/关联 |
| app/services/agents/workflow_bridge.py | DB 加载当前根及所选历史闭包，执行前释放 DB 边界 |
| app/workflow/nodes/base.py、graph_builder.py | 业务/合成节点期限边界；不破坏输出/审计/loop 模板 |
| app/workflow/cli.py、tracked examples/fixtures | 离线显式 pin、多版本加载边界；不扫生产目录写数据 |
| tests/unit/workflow、tests/integration/workflow | TDD、回归、真实 PG 事务竞争、审计联合验收 |

`rules.py` 内的配置模型通过原 nodes.subworkflow_node 路径重导出同一个类，避免新包层级和 validation→节点行为依赖。
期限代码与规则分区，保持私有；若文件最终过大可提出契约内私有拆分，但不能新增公开接口。

## 公共测试数据（在 Task 1 建立）

创建 `tests/unit/workflow/p4_fixtures.py`，只定义纯构造器；所有 import 位于顶部，不自动注册插件或写 DB。

```python
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition


def leaf(workflow_id: str = "child", *, version: int = 1, value: str = "v1") -> WorkflowDefinition:
    field = FieldDef(key="value", type=FieldType.str)
    return WorkflowDefinition(
        workflow_id=workflow_id, version=version, entry_point="emit", outputs=[field],
        nodes=[Node(key="emit", type="python", inputs={}, outputs=[field],
                    config={"code": f"def main():\n    return {{'value': {value!r}}}", "sandboxed": False})],
        edges=[Edge(source="emit", target="END")],
    )


def caller(workflow_id: str = "parent", *, child_id: str = "child",
           version: int = 1, pin: int | None = 1, timeout: int = 600) -> WorkflowDefinition:
    field = FieldDef(key="value", type=FieldType.str)
    return WorkflowDefinition(
        workflow_id=workflow_id, version=version, entry_point="call_child", outputs=[field],
        nodes=[Node(key="call_child", type="subworkflow", outputs=[field], config={
            "workflow_id": child_id, "version": pin, "inputs_mapping": {}, "timeout": timeout,
        })], edges=[Edge(source="call_child", target="END")],
    )
```

### Task 1: 纯嵌套规则与严格配置（TC-P4-01/05）

**Files:** Create `app/workflow/rules.py`、`tests/unit/workflow/test_rules.py`、`tests/unit/workflow/p4_fixtures.py`；Modify `app/workflow/nodes/subworkflow_node.py`、`tests/unit/workflow/nodes/test_subworkflow_node.py`。

**Interfaces:** 产出 CONTRACT §4.14 四个准确函数；SubWorkflowNodeConfig 按 §4.8、旧导出路径同一类。为后续内部遍历提供：
`_version_paths(root: WorkflowDefinition, versions: dict[str, dict[int, WorkflowDefinition]], max_depth: int) -> list[tuple[tuple[str, int], ...]]`。
只沿已指定版本，路径在重复 ID、缺版本或超深边界停止，调用者据末端事实生成诊断，不无限递归；不得通过跨路径 visited-ID 剪枝遗漏问题。该 helper 不做配置自动 pin。

- [ ] **RED：建立构造器并写规则/配置测试。**

```python
@pytest.mark.parametrize("parent_kind", ["chat", "task"])
def test_chat_is_never_a_child(parent_kind: str) -> None:
    with pytest.raises(WorkflowRuleError):
        check_nesting_kind(parent_kind, "chat")


def test_root_counts_as_one() -> None:
    assert check_depth({"a": {"b"}, "b": {"c"}}, 3) == []
    assert check_depth({"a": {"b"}, "b": {"c"}, "c": {"d"}}, 3)
    assert set(check_cycle({"a": {"b"}, "b": {"a"}})) == {"a", "b"}


@pytest.mark.parametrize("bad", [True, "3", 0, -1])
def test_version_is_a_strict_positive_integer(bad: object) -> None:
    with pytest.raises(ValidationError):
        SubWorkflowNodeConfig.model_validate({"workflow_id": "child", "version": bad, "inputs_mapping": {}})
```

另覆盖 kind task 成功、自环、多分支无环、缺省映射不合法、timeout 同组非法值、两个旧字段、多余键。
版本链测试用 `caller("a", child_id="b", version=2)`、`leaf("b", version=1)`、另一个 B@2 指 A@1，断言 paths 仅含 A@2→B@1；再把 B@1 改指 A@1，断言重复 A 被保留为拒绝证据。

- [ ] **运行 RED：** `uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/nodes/test_subworkflow_node.py -q`，确认失败源于缺实现/旧默认值，而非无效测试数据。
- [ ] **GREEN：纯规则和严格模型。**

```python
class SubWorkflowNodeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: str
    version: int | None = Field(default=None, strict=True, ge=1)
    inputs_mapping: dict[str, Any]
    timeout: int = Field(default=600, strict=True, gt=0)


def check_nesting_kind(parent_kind: str, child_kind: str) -> None:
    if child_kind == "chat":
        raise WorkflowRuleError("子工作流必须为 task")
```

cycle 用路径栈/颜色 DFS，稳定返回环成员；depth 根为1，先处理环避免无限递归。mapping 用 FieldDef required/default 既有语义和统一值形态，不解析父引用类型。重导出模型、调整此前依赖隐式 mapping 默认的测试构造，新增模型类不访问数据库。
- [ ] **REFACTOR/GREEN：** 同一行为只有一个规则实现；本任务不启用 runtime 缺 pin 拒绝，留 Task 4；跑定向及本节公共门禁。
- [ ] **门禁与提交：** `uv run pytest -m unit`、`make lint`、`make typecheck`；提交 `feat(workflow): define subworkflow rules and strict configuration`；独立审核签名及异常族后再继续。

### Task 2: 引用模型、事实读取与删除影响面（TC-P4-06 基础）

**Files:** Modify `app/models/workflow_definition.py`、`app/workflow/store.py`、`tests/integration/workflow/conftest.py`（仅随新表必要调整）；Create migration、`tests/integration/workflow/test_workflow_reference.py`、`tests/integration/workflow/test_p4_reference_migration.py`。

**Interfaces:** 产出准确 `WorkflowReferenceImpact`、`rebuild_references(session, workflow_id)`、`assert_deletable(session, workflow_id)`。
私有 `_load_version_definition(session: Session, workflow_id: str, version: int) -> WorkflowDefinition`，只读指定快照并核验正文 ID/version/hash；缺失/损坏 ValueError，不取 current/body 镜像兜底。
私有 `_load_validation_context(session: Session, definition: WorkflowDefinition, *, max_nesting_depth: int) -> ValidationContext` 的接入在 Task 3，Task 2 先交付快照读取和引用服务，不提前新增未冻结的公开 API。

- [ ] **环境：** 在实施开始后建立本任务专用 PostgreSQL 容器，记录名称、完整容器 ID、标签、端口与测试库身份。复用测试 fixture 的精确守卫：127.0.0.1:15449 / workflow_fix01_test / workflow_test；端口占用则报告，不能连接未知服务。凭据仅存临时环境，不写日志/提交。使用 `APP_ENV=test`、`LANGFUSE_TRACING_ENABLED=false`、离线依赖模式；只在测试库执行 migration。启动时先验证实际数据库名和用户，再运行工作流集成基线并归档；镜像路径全部临时化。
- [ ] **RED：实库建模/事务服务测试。**

```python
def test_reference_services_do_not_commit(pg_session: Session, mirror_dir: Path) -> None:
    store.save_definition(leaf(), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    pg_session.exec(delete(WorkflowReferenceAsset))
    pg_session.commit()
    rebuild_references(pg_session, "parent")
    rows = pg_session.exec(select(WorkflowReferenceAsset)).all()
    assert [(r.workflow_id, r.node_key, r.referenced_version) for r in rows] == [("parent", "call_child", 1)]
    pg_session.rollback()
    assert pg_session.exec(select(WorkflowReferenceAsset)).all() == []
    assert [v.model_dump() for v in assert_deletable(pg_session, "child")] == [
        {"workflow_id": "parent", "node_key": "call_child"}
    ]
```

这同时钉住 Review Focus 2：投影空不代表无引用。新增 A当前→B@1→C、B当前@2无C；删除C影响面定位 A 第一跳。父改为叶子后纯历史引用不再阻止删除。直接更新 fixture 构造历史记录，不修改快照模拟正常更新。
- [ ] **运行 RED：** `uv run pytest -m integration tests/integration/workflow/test_workflow_reference.py tests/integration/workflow/test_p4_reference_migration.py -q`。
- [ ] **GREEN：模型与服务。**

```python
class WorkflowReferenceImpact(BaseModel):
    workflow_id: str
    node_key: str


def rebuild_references(session: Session, workflow_id: str) -> None:
    definition = _load_definition(session, workflow_id)
    session.exec(delete(WorkflowReferenceAsset).where(WorkflowReferenceAsset.workflow_id == workflow_id))
    for node in definition.nodes:
        if node.type == "subworkflow":
            cfg = SubWorkflowNodeConfig.model_validate(node.config)
            if cfg.version is None:
                raise ValueError("subworkflow version must be pinned")
            session.add(WorkflowReferenceAsset(workflow_id=workflow_id,
                referenced_id=cfg.workflow_id, referenced_version=cfg.version, node_key=node.key))
    session.flush()
```

schema 唯一键、父FK CASCADE、双ID索引按 spec；迁移不清表。删除查询从当前定义出发按快照展开，直接投影可加速但不能代替权威事实；损坏/未指定 pin 明确拒绝，不伪装空影响面。影响面只返回当前根及第一跳，稳定去重排序。读取快照核验 `sha256(body.encode()) == body_hash`，不输出 body/秘密。
- [ ] **迁移/GREEN：** 专用库先回到 `u7c3a9e4b2d1` 放置定义/历史/审计，升新revision核对原数据仍在；降级仅删本次引用表，再升恢复，不能对开发库执行。保留多版本数据，验证无更新历史路径。
- [ ] **门禁与提交：** 全 unit、lint、typecheck 及上述 PG 测试；提交 `feat(workflow): persist subworkflow references and query impact`；独立审核事务归属、迁移数据保留。

### Task 3: 统一保存校验、自动 pin 与原子写入（TC-P4-01/02/04/05/06）

**Files:** Modify `validation.py`、`store.py`、`api.py`、`app/core/config.py`、`.env.example`、`app/main.py`；Create `tests/unit/workflow/test_subworkflow_validation.py`、`tests/integration/workflow/test_p4_save_contract.py`；Extend reference/现有 API/store 单元与实库测试。

**Interfaces:** 产出 ValidationContext 两字段、两诊断码。
私有 `_prepare_subworkflows(defn: WorkflowDefinition, ctx: ValidationContext) -> tuple[WorkflowDefinition, list[ValidationIssue]]`：返回深副本与配置/pin 问题，错误也结构化返回；不查DB、不抛出用户输入值。
私有 `_load_validation_context` 签名见 Task 2；从同一事务加载已存在 current 元信息、相关最高快照及选中闭包。
`_SaveResult` 私有增加 `pin_warnings: tuple[dict[str, Any], ...] = ()`，不修改公开 `save_definition` 返回值。
事务拒绝使用 store 私有异常 `_SaveValidationRejected(ValueError)`，持有 `report: ValidationReport`；被引用删除 `_ReferencedWorkflowError(ValueError)` 持有 `referenced_by: list[WorkflowReferenceImpact]`。这是宿主控制结果，不新增 WorkflowEngineError 叶子。

- [ ] **RED：纯校验器行为及纯度。**

```python
def test_pin_syncs_output_before_parent_validation() -> None:
    child = leaf(version=3)
    parent = caller(pin=None)
    parent.nodes[0].outputs = []
    ctx = ValidationContext(
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task", versions=[3])},
        workflow_versions={"child": {3: child}}, max_nesting_depth=3,
    )
    before = parent.model_dump()
    report = validate_definition(parent, ctx)
    assert report.ok
    assert [i.code for i in report.by_severity(Severity.warning)] == ["SUBWORKFLOW_VERSION_PINNED"]
    prepared, issues = _prepare_subworkflows(parent, ctx)
    assert prepared.nodes[0].config["version"] == 3
    assert prepared.nodes[0].outputs == child.outputs
    assert parent.model_dump() == before
```

补 missing/extra/list-vs-str、模板str、递归ref作用域、旧字段/未知配置、缺快照、历史chain缺pin、按所选kind、无子流无facts、错误节点path、不泄密。纯度同时覆盖嵌套输入对象。`check_refs` 的 mapping site 必须携带对应子 FieldDef，不能仍以 param=None 跳过类型判断。
- [ ] **运行 RED：** `uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py -q`；缺实现/错误码失败应明确。
- [ ] **GREEN：共用归一化 + 单一报告入口。**

```python
prepared, preparation_issues = _prepare_subworkflows(defn, ctx)
issues = list(preparation_issues)
for checker in (check_structure, check_contracts, check_refs, check_nesting):
    issues.extend(checker(prepared, ctx))
if ctx.phase is Phase.publish:
    issues.extend(check_publish_gate(prepared, ctx))
return ValidationReport(issues=issues)
```

准备失败的单节点由其特定issue负责，其后不再触发异常或重复泛化诊断。无依赖事实时有子流必须拒绝；更新原调用测试提供真实所需上下文，不能加 skip/放宽。`_prepare_subworkflows` 在通过后由 store 用同一事务事实复用，保证保存版与校验版一致。
- [ ] **RED：API/事务与告警。** 使用现有 TestClient 认证/限流 override；先保存 child，再PUT省略pin的parent；断言响应/三表/快照/镜像/引用全部version=已选子版本，report field=`nodes/0/config/version`。同时注入 `_atomic_write` 失败，断言 `metadata.warnings` 两类均存在；非法配置时三表/快照计数不变且无pin成功提示（Review Focus 5）。注入 rebuild_references 失败，验证全回滚。
- [ ] **GREEN：在原保存/删除路径内接入。**

```python
with _workflow_lock(session, definition.workflow_id):
    try:
        _lock_dependency_writes(session)
        ctx = _load_validation_context(session, definition, max_nesting_depth=max_nesting_depth)
        report = validate_definition(definition, ctx)
        if not report.ok:
            raise _SaveValidationRejected(report)
        prepared, _ = _prepare_subworkflows(definition, ctx)
        stored = prepared.model_copy(deep=True, update={"version": _next_version(session, definition.workflow_id)})
        body = _render_dsl_body(stored)
        _upsert_dsl_definition(session, stored, body)
        rebuild_references(session, stored.workflow_id)
        session.commit()
    except Exception:
        session.rollback()
        raise
```

上块为事务核心，外层保留当前 `_workflow_lock` 的调用者事务保护、提交后镜像规则和精确DTO。上限由宿主注入，store不得 import app.core；私有 `_save_definition_committed(definition: WorkflowDefinition, *, session: Session, max_nesting_depth: int = MAX_DEPTH) -> _SaveResult` 增关键字上限；API 私有 `_save_and_reload` 同样增加默认关键字并透传 settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH。公开 save_definition 独立调用使用 MAX_DEPTH，不改公开签名。
`_lock_dependency_writes(session: Session) -> None` 在PostgreSQL当前事务取得固定二整数命名空间 `pg_advisory_xact_lock(1347243059, 4)`；这与原bigint ID锁分离。顺序固定：单ID锁→依赖事务锁→原始一致读取；持依赖锁时禁止获取其他ID锁。SQLite仅单元替身，不宣称跨进程互斥。
所有改变定义/版本事实或删除的store入口，包括 save_version_snapshot，都参加此协调；sync/镜像发布不分配版本、不取得全局依赖锁。查询用 `_load_definition` 等无额外ID锁私有函数；事务提交释放依赖锁，镜像发布仍持本ID锁。业务执行不持任一锁。
删除在相同事务锁内调用 assert_deletable，拒绝时不清缓存/镜像。API仅识别宿主结果投影422/409；所有阻塞步骤worker执行，路由限流/鉴权保留。新增宿主深度配置正整数，默认3，同时注入保存和runtime；未知插件不编译。
- [ ] **并发 RED/GREEN（Review Focus 3）：** 在两独立 Session/连接中用 Event 屏障钉住事务内“读取依赖事实后、commit前”。父保存先持协调锁时子删除必须等待，之后409；删除先提交时父保存必须422。互相引用的并发保存按实际pin链断言（两条叶子历史链可都成功，重复ID链必须拒绝），不得错误要求最新ID图无环。15秒 Future 上限，finally释放Event，验证无死锁及最终行一致；原同ID并发续号测试仍通过。
- [ ] **门禁与提交：** 全unit、lint、typecheck、引用/保存实库测试；提交 `feat(workflow): validate and pin subworkflows atomically on save`；独立检查归一化顺序、所有写入口与锁顺序，不只审API。

### Task 4: 持久快照执行与离线显式 pin（TC-P4-03/04）

**Files:** Modify `registry.py`、`nodes/subworkflow_node.py`、`app/services/agents/workflow_bridge.py`、`cli.py`；Create `tests/unit/workflow/test_version_pinning.py`；Extend registry/CLI/host bridge tests、tracked subworkflow examples与Fix-01/P3 fixtures。

**Interfaces:** 保留公开接口。registry 私有 `_selected_versions(definitions: Mapping[tuple[str, int], WorkflowDefinition], *, root: tuple[str, int]) -> Iterator[None]` 为 contextmanager，深副本、registry身份隔离、finally reset。原 `_selected_definitions` 的内部调用/测试改用该接口，非公开兼容层不强留。
私有 `_registered_versions: dict[tuple[str,int],WorkflowDefinition]` 区分已加载事实和成功编译cache；不能让缓存成为唯一版本存储。
`_ACTIVE_DEFINITION: ContextVar[WorkflowDefinition | None]` 本次父快照由 execute设置/复位，不是可变实例属性。

- [ ] **RED：同子不同版本和冷缓存。**

```python
def test_explicit_old_version_survives_new_registration() -> None:
    registry = WorkflowRegistry()
    registry.register_uncompiled(leaf(version=1, value="old"))
    registry.register_uncompiled(leaf(version=2, value="new"))
    registry.register_workflow(caller(pin=1))
    result = registry.execute_workflow("parent", {})
    assert result.status == "success"
    assert result.output == {"value": "old"}
```

Review Focus 1：新建parent两个串行sub节点分别pin1/2，再用python终端读取各 `nodes.<key>.outputs.value` 返回 `[old,new]`；并行版本也验证不同channel。新建registry冷缓存经host bridge从DB重跑；更新父子时已开始运行的父保持旧pin。保存metadata/definition_snapshot必须记录实际所选版本。
- [ ] **运行 RED：** `uv run pytest -m unit tests/unit/workflow/test_version_pinning.py -q`；增加 `version=None` 直接执行失败且child execute计数为0。
- [ ] **GREEN：node/registry。**

```python
parent_definition = _ACTIVE_DEFINITION.get()
if parent_definition is None:
    raise NestedWorkflowError("missing active parent definition")
caller_node = next(node for node in parent_definition.nodes if node.key == caller_label)
cfg = SubWorkflowNodeConfig.model_validate(caller_node.config)
if cfg.workflow_id != workflow_id or cfg.version is None:
    raise NestedWorkflowError("subworkflow requires the configured pinned version")
child_definition, _ = self._resolve(workflow_id, cfg.version)
check_nesting_kind(parent_definition.kind, child_definition.kind)
```

此逻辑置于已有私有runner适配；显式内部version与父pin冲突拒绝。路径cycle/depth仍在执行前复用rules。execute调用期间保持不可变父定义ContextVar token；嵌套返回恢复外层。节点保留三参数调用，只返回选中child契约字段；用同一中央输出闸门检验，不把内部pool转为output。
- [ ] **GREEN：host bridge加载。** 从三表选择当前根（未知404），读取其声明pin的快照闭包（键=id/version）；后继从快照读取，不再跟随子当前定义。所有需用事实解析并脱离Session后，再进入 `_selected_versions` 执行；不用DB回调跨LangGraph线程。历史子current已删除但快照存在仍可从历史根运行；当前日常入口仍拒绝已删ID。损坏快照不回退cache/YAML。
- [ ] **CLI/fixtures：** 两阶段加载后注册已显式版本事实，避免文件顺序影响子存在性；加载同ID不同版本时不能覆写成一份“latest”；重复同ID同version不同内容明确拒绝加载集合。直接注册的既有可逆刷新语义保留，不擅自重写公开register契约。更新本仓库所有tracked子流fixture的version/mapping，无隐式pin逃生通道。
- [ ] **门禁与提交：** 全unit、lint、typecheck、snapshot/host/P3 audit集成；提交 `feat(workflow): execute immutable pinned subworkflow snapshots`；独立审核ContextVar、同ID多版本、DB边界和active run。

### Task 5: 子流执行期限与真实失败审计（TC-P4-03）

**Files:** Modify `rules.py`、`registry.py`、`nodes/base.py`、`graph_builder.py`；Create `tests/unit/workflow/test_subworkflow_deadlines.py`；Extend `tests/integration/workflow/test_p3_registry_audit.py` 或新增 `test_p4_deadline_audit.py`。

**Interfaces:** rules 私有 `_DEADLINE: ContextVar[float | None]`、`_deadline_scope(timeout: int) -> Iterator[None]` contextmanager、`_check_deadline() -> None`。模块顶部 `from time import monotonic as _monotonic`；测试只替换 rules._monotonic，不替换全局time时钟。仅stdlib/既有NestedWorkflowError，不新增公开端口。空deadline是无子流期限，不启动顶层features.timeout。

- [ ] **RED：期限边界纯测试。**

```python
def test_nested_deadline_cannot_extend_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: now[0])
    with rules._deadline_scope(5):
        with rules._deadline_scope(100):
            now[0] = 15.0
            with pytest.raises(NestedWorkflowError):
                rules._check_deadline()
    rules._check_deadline()  # token was reset, no inherited deadline outside scope
```

Review Focus 4：可控节点先置 `entered`，阻塞 `release`；推进假时钟越界，断言run仍未返回、DB节点仍running；释放后节点/run失败、后继调用计数0、没有成功业务输出。并行已开始兄弟不能被假标结束；收集真实返回后再finish_run。另测首节点前/最后节点后、串/并loop、不同根run并行隔离；不要依靠真实长sleep。
- [ ] **运行 RED：** `uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py -q`，然后PG审计测试。
- [ ] **GREEN：单调期限。**

```python
@contextmanager
def _deadline_scope(timeout: int) -> Iterator[None]:
    candidate = _monotonic() + timeout
    outer = _DEADLINE.get()
    token = _DEADLINE.set(candidate if outer is None else min(candidate, outer))
    try:
        _check_deadline()
        yield
        _check_deadline()
    finally:
        _DEADLINE.reset(token)


def _check_deadline() -> None:
    deadline = _DEADLINE.get()
    if deadline is not None and _monotonic() >= deadline:
        raise NestedWorkflowError("subworkflow execution deadline exceeded")
```

runner在读取子定义/编译前进入scope；不得先 `_resolve` 再计时。BaseNode在启动业务前、execute返回后、发布outputs前检查；finally配对审计且超时输出不得发布成功。compiler对loop cursor/Send wrapper分发与finalize补边界检查，不能改预算账本/loop状态结构。registry在child返回后完成前再次检查；超期走已有失败路径。验证LangGraph异常返回是否等待已运行线程：若默认不会等待，增加本run私有完成追踪并等待实际已启动工作，不能创建“超时即丢弃”的后台线程；无需停止其他根run。
- [ ] **门禁与提交：** 全unit、lint、typecheck、期限PG审计与P3 loop回归；提交 `feat(workflow): enforce cooperative subworkflow deadlines`；独立审核超时前后状态、token复位、并行真实结束。

### Task 6: 跨路径集成与完整代码复核（TC-P4-01..06）

**Files:** Tests `tests/integration/workflow/test_p4_contract_acceptance.py`（新增）、`tests/unit/workflow/test_registry_nesting.py`、真实Fix-01四组合fixtures；修复仅限 Tasks 1–5 触及的模块。报告 `docs/changelog/workflow-reimp/p4-final-review.md`。

**Interfaces:** 使用 Tasks 1–5 的公开/私有边界，不再新增语义；遇契约缺口由主代理裁决，不以测试改写掩盖。

- [ ] **RED：写缺口驱动集成断言。**

```python
def test_pin_and_audit_survive_child_update(pg_session: Session, mirror_dir: Path) -> None:
    store.save_definition(leaf(value="old"), session=pg_session)
    store.save_definition(caller(pin=None), session=pg_session)
    store.save_definition(leaf(value="new"), session=pg_session)
    registry = WorkflowRegistry()
    result = bridge._execute_current_workflow(pg_session, registry, "parent", {})
    assert result.status == "success"
    assert result.output == {"value": "old"}
    assert store.load_definition(pg_session, "parent").nodes[0].config["version"] == 1
```

把真实DbRunRecorder按既有P3fixture注入后的同例，继续查询child run.workflow_version=1、parent node.sub_run_id=child.run_id、root/trace关联；映射仅含显式inputs。测试四种父/子loop串并组合、隔离、空outputs覆盖、失败传播；审计故障仍best effort不改变业务结果。这里无失败则记录首次GREEN，不删实现制造RED。
- [ ] **签名机器核对：** 用inspect.signature对照CONTRACT逐项断言class字段/default以及rules、store、registry、RunRecorder/NodeDeps；两个新增Session函数和三参数WorkflowRunner都要核对，不能仅看调用成功。保存JSON证据。
- [ ] **定向修复：** 发现问题先写能复现的失败断言，再按原任务所有权修复；不重构无关模块。每次修复跑对应路径和项目unit/lint/typecheck门禁。
- [ ] **整体验证：** 全unit、完整 `tests/integration/workflow`、lint、typecheck。集成所有DB身份/镜像隔离守卫保持，网络只允许专用PG；LLM/HTTP使用替身/离线SDK。
- [ ] **最终独立代码复核：** 新审查者阅读完整 `518c22b..HEAD` 代码差异、批准spec/契约、TC矩阵、测试证据，分别给契约符合性/质量结论；重大问题修复并针对性复核。保存原审查记录和闭环，不以另一轮同范围审核替代有效结论。
- [ ] **提交：** 测试/必要修复使用 `test(workflow): verify P4 composition and persistence boundaries`（实际有修复则相应fix消息）。归档后转Task 7，不先清临时记录或finish branch。

### Task 7: rdp-verification、证据归档与文档收口

**Files:** Create `docs/changelog/workflow-reimp/p4-acceptance.md`、`evidence/p4-acceptance/verification-report.md` 与日志/coverage/签名证据；Update本计划、p4-progress、原spec、README及CONTRACT交付状态。

**Interfaces:** 消费最终代码提交、Task 1–6完整证据和批准的DoD；本任务不放宽要求、不把缺测标成通过。

- [ ] **读取技能并交接：** 主代理读取 rdp-imp 的 references/acceptance.md 和 rdp-verification SKILL，交给独立验证者同一source SHA、spec/CONTRACT、每TC映射、环境身份、全部证据；验证者不修改生产代码，不再派生子代理。
- [ ] **正式快照验证：** 编译、全unit、完整workflow integration、API兼容、覆盖率、历史/离线兼容和性能七维逐项给证据；必要的复跑以同一最终代码为准，测试和coverage配置记录完整。

```bash
uv run python -m compileall -q app/workflow app/services/agents/workflow_bridge.py app/models/workflow_definition.py
uv run pytest -m unit --cov=app/workflow --cov=app/services/agents --cov=app/models --cov=alembic --cov-branch --cov-report=json:docs/changelog/workflow-reimp/evidence/p4-acceptance/unit-coverage.json
uv run pytest -m integration tests/integration/workflow --cov=app/workflow --cov=app/services/agents --cov=app/models --cov=alembic --cov-branch --cov-append --cov-report=json:docs/changelog/workflow-reimp/evidence/p4-acceptance/coverage.json
make lint
make typecheck
```

同时覆盖本次新增配置行所在app/core配置等实际变更模块，目录selector要在最终命令中补齐，不允许漏计改变的生产文件；新代码coverage以基准 `518c22b` 新增可执行行交集计 ≥80%，新增文件单列，不能靠总仓库比例掩盖未测新模块。
性能使用离线固定图：冷/热cache选版、深度上限链、多根并发不被DB锁串行化；记录样本次数、耗时/波动，不捏造未经spec冻结的性能SLA。
- [ ] **红线与记录：** CONTRACT §10 P4适用门禁，包括 app/ 无 inherit_input、无秘密、统一解析/依赖方向；签名核对和TC矩阵齐全。不得打印环境凭据；压缩大报告保留可重读原始数据，辅助脚本归档为 `.py.txt` 避免进入生产lint。
- [ ] **归档先于清理：** 从本任务临时目录复制命令/退出码、RED/GREEN、裁决、复核、环境说明到 `evidence/p4-acceptance/`，核对完整可读再清理。不能让临时workspace成为唯一证据。
- [ ] **文档收口：** 每个DoD有实现/测试/复核/验证映射后才打勾，写准确source SHA、次数/覆盖率、未完成项。P5/P6/P8边界保留；已批准契约不为迁就实现改写。
- [ ] **清理和交付：** 仅清理记录了完整ID/标签且再次核验一致的P4容器/临时目录，不碰其他容器、生产库或既有user YAML。运行finishing-a-development-branch处理已授权交付；不自动push/merge/deploy。提交 `docs(workflow): close P4 acceptance with verified evidence`。

## 自检与审阅交接

本计划自检：TC01→1/3/4/6，TC02→1/3/6，TC03→4/5/6，TC04→2/3/4/6，TC05→1/3，TC06→2/3/6；正式DoD→7。
五项Review Focus均有归属测试；所有跨任务私有接口在生产者任务或消费任务明示，不以计划文字扩大冻结公开签名。

**本计划已获用户批准（提交 3f22711 后回复“确认”）。** 当前分支和子代理执行选择继续有效，从Task 1开始。

## 2026-09-26 执行状态说明

Tasks 1–6 实现、修复及独立复核已完成，最终源码 `cf6032d`。上方步骤保留获批计划原文，实际 RED/GREEN 时序和偏差以 [逐任务证据](../../changelog/workflow-reimp/evidence/p4-implementation/README.md) 为准，不通过批量勾选制造严格 TDD 时序。Task 7 初次形式验收发现既有依赖红线冲突；用户后续批准方案 B，修复提交 `2dc51bc` 已经独立限定复核，修复后全单元与完整工作流实库测试通过。最终形式验收与资源清理已完成，见 [P4 验收与交接](../../changelog/workflow-reimp/p4-acceptance.md)。详见 [验收与待办](../../changelog/workflow-reimp/p4-acceptance.md)。

### 最终任务与验收对应

| 任务 | 交付结论 | 证据 |
|---|---|---|
| Task 1–5 | 实现、TDD 修复及逐任务独立复核完成；计划上方原始步骤保留批准时原文，真实时序与偏差见报告 | [过程证据](../../changelog/workflow-reimp/evidence/p4-implementation/README.md) |
| Task 6 | 跨路径联测及完整独立代码复核完成，M1 修复经限定复核 | [完整复核](../../changelog/workflow-reimp/p4-final-review.md) |
| Task 7 | 方案 B v2.5.1 修复、独立限定复核、正式验证及文档/资源收口完成 | [验收与交接](../../changelog/workflow-reimp/p4-acceptance.md) |
