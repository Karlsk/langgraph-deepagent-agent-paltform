# Spec-P1 · DSL v2 骨架：schema_version / kind / inputs-outputs / 三表落库

> 阶段：P1（**与 spec-p2 合并为同一交付里程碑**，CONTRACT v2 AD-V2-13；
> 里程碑内先行交付本 spec：模型/五表落库/快照表，VarPool/执行链随后）
> 前置依赖：[CONTRACT v2](CONTRACT-v2.md)（冻结签名以契约为准）
> 上游文档：[analysis-05 §2 DSL v2 草案](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 当前状态（2026-09-25）：P1/P2 合并里程碑与获批 Fix-01 范围已实施并完成验收；
> 十二任务及最终独立审查闭环。最终实测见 [Fix-01 验收记录 §8–9](fix-01-acceptance.md)，
> 两轮评审原文见 [最终评审归档](fix-01-final-review.md)：首轮 5 Important / 2 Minor，
> 修正 `14a857d`、文档 `843aa78` 后，唯一 scoped 复核确认 I1–I5 全部 ADDRESSED，
> Spec PASS / Quality APPROVED / Ready to merge；M1/M2 为非阻塞维护项。
> 此状态不表示已 merge/deploy 或已在真实开发/生产目标执行破坏性迁移、reset。
> 当前 DB 真源、版本续号、懒编译、sync/reset 的实测与环境见 [Fix-01 验收记录](fix-01-acceptance.md)。
> 旧 P1 交付事实保留为历史；execute 未编译 409 已撤销，当前首次执行懒编译。
> 本版修订（2026-09-22，T9 文档同步）：按已落地代码回写——迁移器整体删除，
> TC-P1-02 / TC-P1-03 取消，§1 / §3 / §4 / §5 / §6 / §7 / §8 / §9 的迁移相关条目
> 改为「存量 v1 以新 DSL 重建 + 样例全绿」口径，并新增 §10 实现偏差记录与
> §11 P1 过渡期运行态。文中涉及迁移器 / `MIGRATION_*` / `needs_migration` 的
> 旧条目（含 M9 手工循环分级裁决）仅作为历史记录保留，不再代表当前实现。

## 1. 阶段目标

1. 引入 DSL v2 顶层骨架字段：`schema_version`、`kind: chat|task`、`name`、`status`、
   `inputs` / `outputs`（类型化契约）、`features`、`config`、`secrets`。
2. **不做 v1 → v2 迁移**（2026-09-21 裁决：无线上数据、无历史包袱，迁移器整体删除）：
   存量 v1 定义不迁移，需以新 DSL 重建；PUT 一律只接受 `schema_version: "2"` 的 DSL，
   校验不过直接硬 422。（历史方案「切换日一次性批量迁移 + 报告含 error 置
   `status=needs_migration` 隔离 + 人工修复」已废弃，仅作记录保留。）
3. 落库形态改为**五表重设计**：定义三表（`workflows` / `workflow_nodes` /
   `workflow_edges`）为唯一真源，`body` 列与磁盘 YAML（`app/workflow/config/user/`）
   为运行期镜像；审计两表（`workflow_runs` / `workflow_node_runs`）本阶段只建表，
   由 spec-p3 填充；快照表 `workflow_version`。原「DB 重建丢 `state_schema`
   （store.py:296 写死 `{}`）、`ui_layout` / `operator_logs` 不落表导致回读丢失」缺陷
   随三表全列落库消除（v1 store 函数原样保留给 v1 引擎，P2 随 v1 一并删除）。
4. API GET/PUT DTO 切换到 DSL：PUT 只收 `schema_version: "2"`，保存期跑
   `validate_definition`（error 级 → 硬 422），**保存不编译**并注册进 registry
   定义容器；GET 列表与详情从 DB 三表读取，首次执行才编译。旧 legacy/DSL 双集仅是 P1 历史过渡。

## 2. 范围外（本阶段不做）

- v1 → v2 迁移器（2026-09-21 裁决整体删除：无线上数据、无历史包袱；存量 v1 定义
  需以新 DSL 手工重建）
- VarPool 运行时命名空间与结构化 Ref（同一里程碑后半段，[spec-p2](spec-p2-varpool-ref-validation.md)）
- 审计 run 树（P3；本阶段只建 `workflow_runs` / `workflow_node_runs` 两表）
- subworkflow 契约化（P4）
- 发布门禁与 draft/published 状态机（P5；本阶段只落 `status` 字段与不可变版本快照表）
- DSL 定义的编译与执行链（P2；旧 P1 execute 409 仅为历史，现按 Fix-01 首次执行懒编译，见 §11）
- 前端改动（下阶段）

## 3. 冻结契约（CONTRACT v2 条目，实现须逐字匹配）

**数据模型不在本 spec 内嵌副本**：`FieldType / FieldDef / MemoryConfig / FeaturesConfig /
SecretRef / ConditionTree / ConditionOp / UNARY_OPS / StateVar / Edge / Node /
WorkflowDefinition / NODE_KEY_RE / load_dsl_from_yaml` 全部冻结于
[CONTRACT v2 §4.1](CONTRACT-v2.md)，以其为单一事实源（含 `Node.is_answer`、
组件级 `extra="forbid"`、`status` 仅 `draft|published`（**无** `needs_migration`）；
**无** `state_keys` 兼容位、**无** 顶层 `subworkflow` 字段——两者已废弃，
见契约 §10 机器门禁与 AD-V2-13）。
本 spec 早期版本内嵌的模型副本已删除，避免双源漂移。

落地位置：DSL 模型落在 `app/workflow/dsl.py`（`Node.type` 为无枚举约束的 `str`，
插件类型不设 `NodeType`）。2026-09-22 曾与 v1 同名类过渡共存；P2 已删除 v1 DSL，
`app/workflow/models.py` 仍保留异常族与 `ExecutionLog`，不再定义 v1 DSL 模型。

本 spec 独有的冻结条目（同步冻结于 CONTRACT v2 §4.13）：

```python
# 迁移器条目已作废：app/workflow/migrate.py 不存在，migrate_v1_to_v2 / MigrationReport /
# needs_migration / MIGRATION_* issue code 全部删除（2026-09-21 裁决）。
# 本 spec 及 spec-p2/p4 后文出现的「迁移报告 errors / warnings 清单」字样均为历史记录。

# 保存期校验唯一入口（CONTRACT v2 AD-V2-16 / §4.5）：
# validate_definition(defn, ctx) -> ValidationReport   # app/workflow/validation.py
# 子检查器返回 ValidationIssue（code/message/path/severity/phase），
# error 级 issue -> PUT 硬 422（ValidationReport.to_http_422）。
# 本 spec 的 `validate_v2 -> list[str]` 形态已废弃删除。
# 历史 P1 只实现 check_structure；check_contracts / check_refs 已由 P2/Fix-01 实现。
# check_nesting / check_publish_gate 的完整实现仍由 P4 / P5 交付。
```

## 4. 数据模型变更（Alembic migration）

**五表重设计**（revision `r5a8c2e9d4f1_workflow_five_table_redesign.py`，
down_revision `q2e5f7g9h3i4`）：DROP legacy 三表（`workflow_definition` /
`workflow_node` / `workflow_edge`，存量行随表丢弃）+ CREATE 新定义三表；旧
`workflow_run` 历史行同样丢弃，换成审计两表。裁决为破坏性变更：无线上数据、
无业务价值；downgrade 只重建 legacy 表结构、不含数据。

- **定义三表（唯一真源）**
  - `workflows`（parent）：`workflow_id`(PK) / `schema_version`(默认 '2') / `kind` /
    `name` / `description` / `status` / `entry_point` / `version` / `inputs` / `outputs` /
    `features` / `config` / `secrets` / `state` / `ui_layout` / `max_cycles` / `body` /
    `content_hash` / `scope` / `created_at` / `updated_at`
  - `workflow_nodes`：`key`（列名 `name`）/ `type` / `name`（列名 `label`）/ `config` /
    `inputs` / `outputs` / `is_answer`
  - `workflow_edges`：`source` / `target` / `condition`（ConditionTree JSON）/ `label`
- **审计两表（本阶段只建表，spec-p3 填充）**：`workflow_runs`、`workflow_node_runs`
- **快照表**：`workflow_version(workflow_id, version, body_hash, body, created_at,
  created_by, comment)`，`(workflow_id, version)` 唯一

真源与镜像（Fix-01）：定义三表是当前业务真源；快照是版本编号与历史真源。
服务端冷启动/GET/执行只从三表加载，不扫描 YAML、不 backfill、不在 DB 失败时回退磁盘。
CLI 显式 YAML 离线入口保留。保存先分配历史 max(version)+1（忽略客户端 version），
再渲染 body/hash，三表与快照同事务提交；成功后发布权威回读定义并尽力写镜像，镜像失败
不把 DB 成功变成失败（metadata.warnings 见 CONTRACT §4.16）。启动不编译，首次执行
成功编译后按 (workflow_id, version) 缓存；失败不缓存、不影响其他草稿。
正常删除只删当前定义，保留历史快照/run，重建同 ID 续号；sync 只 DB→YAML，不改版本。
新增 sync DTO/服务、ORM UTC 时间对齐和一次性历史 reset 的精确范围见 CONTRACT §4.16/17；
reset 不属于日常启动/迁移/删除，不执行于用户开发或生产验收库。

## 5. 历史 P1 任务卡（TC；当前检查器/执行状态见文首及 Fix-01 验收记录）

### TC-P1-01 DSL 模型与校验器
- RED：`tests/unit/workflow/test_dsl.py` + `tests/unit/workflow/test_validation.py`
  - FieldDef key 非法标识符、非法 type 报 `ValidationError`
  - `validate_definition`：kind=chat 且 inputs 非空 → error issue；kind=task 且
    outputs 为空 → error issue；`secrets` 值含明文 value 字段 → error issue
    （只允许 env/provider 引用）
- GREEN：实现 `dsl.py` + `validation.py` 的结构子检查器 `check_structure`
  （`NODE_KEY_INVALID` / `NODE_KEY_DUP` / `ENTRY_MISSING` / `KIND_INPUTS_FORBIDDEN` /
  `KIND_OUTPUTS_REQUIRED` / `SECRET_PLAINTEXT` / `SECRET_REF_AMBIGUOUS` /
  `MEMORY_ON_TASK` / `MEMORY_WINDOW_INVALID` / `FIELDS_DEPTH_INVALID` /
  `JSON_FIELDS_FORBIDDEN`）；`check_contracts` / `check_refs` / `check_nesting` /
  `check_publish_gate` 为返回 `[]` 的透传桩（分别随 P2 / P4 / P5 落地）
- REFACTOR：校验规则表驱动（`_structure_rules()`）

> **TC-P1-02 / TC-P1-03（已取消）**：迁移器已整体删除（2026-09-21 裁决：无线上数据、
> 无历史包袱；存量 v1 定义不迁移，需以新 DSL 重建），TC-P1-02/03 取消。
> 其余 TC 编号保持不变。

### TC-P1-04 store 三表往返
- RED：`tests/integration/workflow/test_store_roundtrip.py`
  - `save_definition(defn, session=...)` → `load_definition(session, workflow_id)`
    必须逐列复现原定义：
    - parent：`features` / `config` / `secrets` / `state` / `ui_layout` / `max_cycles` /
      `kind` / `status` / `version` / `body` / `content_hash`
    - node：`key` / `type` / `name` / `config` / `inputs` / `outputs` / `is_answer`
    - edge：`source` / `target` / `condition`（ConditionTree JSON）/ `label`
  - `workflow_version` 快照随每次保存自增（version=1,2,…）
- GREEN（Fix-01 修订）：`save_definition` = 同 ID 协调下先分配版本、三表 upsert
  （子表先 DELETE 后 INSERT）+ 快照同事务提交，之后尽力原子写镜像；`load_definition` 由三表全列组装（fail fast：未知 id / 行损坏 → `ValueError`）
  - DSL 路径不再有「body 缺失回退拼装」分支（三表即真源）；v1 的
    `_asset_to_definition` 保留原样供 v1 引擎使用，P2 随 v1 删除（历史 P1 卡片）

### TC-P1-05 API DTO 切换到 DSL
- RED：`tests/unit/workflow/test_api.py` 增用例
  - PUT 只接受 `schema_version: "2"` 的 DSL；v1 形态 payload → 422
  - PUT 校验链接入 `validate_definition`：error 级 issue → 硬 422
    （`ValidationReport.to_http_422`，AD-V2-16）
  - PUT 成功后**保存不编译**，定义注册进 registry「未编译集」；GET 列表合并
    已编译 + 未编译两集；GET 详情返回 `model_dump`
  - 对未编译 id 首次 execute 懒编译；旧 P1 409 断言已失效（历史见 §11）
- GREEN：schema 与路由更新；服务端使用仅注册定义入口加载 DB，首次执行懒编译；
  `load_definitions_from_dir` 仅留 CLI 显式离线路径，不作为服务端初始化。

### TC-P1-06 版本快照表（为 P4/P5 预埋）
- 新表 `workflow_version(workflow_id, version, body_hash, body, created_at,
  created_by, comment)`，`(workflow_id, version)` 唯一（五表之一，见 §4）
- P1 行为：每次 PUT 成功后写入一条不可变快照（version 自增）；不做发布语义
  （`save_version_snapshot(session, workflow_id, body, *, created_by, comment)`）
- RED：连续两次 PUT 产生 version=1,2 两条快照；快照不可 UPDATE（无更新路径）

## 6. DoD 与当前验收

**当前结论（2026-09-25）**：P1/P2 合并里程碑及获批 Fix-01 范围的 DoD 已按
[spec-fix-01 §14](spec-fix-01.md#14-验收标准) 完成；最终 W/U/I/L/T/M 实测、
覆盖率、隔离 PostgreSQL 目标和修正波次见 [验收记录 §1、§8–9](fix-01-acceptance.md)，
独立评审结论见 [最终评审归档](fix-01-final-review.md)。P3 审计运行链、P4 子流
完整契约、P5–P8 完整交付仍在边界外；SubWorkflowNode 目前不转发 DSL
`config.version`，direct registry 的旧版本 API 既有能力不构成 P4 交付。
M1（SQLite ResourceWarning 归因/清理）与 M2（锁定 `multidict==6.3.0`
维护）保留为非阻塞后续项，见验收记录 §8 与最终评审归档。

以下 **2026-09-22 原 P1 检查清单仅作历史计划**；未勾选不表示今日待办，
也不能由后来 Fix-01 数字逐项倒填当日结果。尤其旧 dev 库破坏性迁移项
不表示曾在真实开发目标执行。现行迁移/reset 验收只在
[验收记录 §1](fix-01-acceptance.md) 指明的隔离 PostgreSQL
`127.0.0.1:15439/workflow_fix01_test` 完成，临时容器已清理；没有对真实开发/生产目标 reset。

- [ ] 当时计划：`uv run pytest -m unit tests/unit/workflow/test_dsl.py
      tests/unit/workflow/test_validation.py tests/unit/workflow/test_samples.py`
      全绿，新增文件覆盖率 ≥ 80%。
- [ ] 当时计划：`uv run pytest -m integration tests/integration/workflow/` 全绿
      （`test_store_roundtrip.py` / `test_save_workflow.py` / `test_examples.py`）。
- [ ] 当时计划：`make lint && make typecheck` 通过。
- [ ] 当时计划：sdn 样例明文密码改为 env 引用（`SDN_PASSWORD`，红线 R5）。
- [ ] 当时计划：7 个样例 `load_dsl_from_yaml` + `validate_definition` 全绿；
      其中 `config/user/` 属 gitignore 运行期目录，原单测以 skipif 守卫。
- [ ] 当时计划：Alembic 五表重设计 migration 在 dev 库 `make migrate` 成功；
      此破坏性 DROP/CREATE 目标未经本次真实开发库验收，不可把计划当执行记录。

## 7. 验收命令与环境

当前已执行的完整命令、结果及隔离测试环境前缀见 [Fix-01 验收记录 §1、§8](fix-01-acceptance.md)；
其 W/U/I/L/T/M 表是现行证据，本次文档收口未重跑行为测试。旧 P1 的 dev 库
`make migrate` 与占位式 store 探针仅为历史计划，不是可直接重放的现行验收命令。

## 8. 前端对接契约预告

- GET/PUT DTO 为 DSL 形态：`schema_version/kind/name/status/inputs/outputs/config/
  secrets/features/state/max_cycles/ui_layout`；PUT **只接受 `schema_version: "2"`**，
  v1 形态 payload 直接 422（原「旧前端零改动可用、向后兼容一个迁移周期」的口径随
  迁移器删除作废，前端需同批改造）
- 历史 P1 前端预告曾要求 GET 列表合并已编译 v1 legacy 与未编译 DSL 两集、
  给 legacy 项填默认值；P2 删除 v1 引擎后此过渡行为已结束。当前列表/详情
  以 DB 定义三表为源，保存未编译草稿可读取，首次执行按版本懒编译（§4）。
- 前端后续按 `kind` 渲染不同表单（执行对话框 task=结构化表单 / chat=对话）
- `inputs[].type` 枚举与前端 ExecuteInputFields 现有类型映射对齐
  （str/int/float/bool/list/json）

## 9. 风险与决策点引用

- 存量 sdn 样例含明文密钥：**已裁决（2026-09-21，CONTRACT v2 §12-7）**不给豁免开关；
  已按裁决改为 env 引用（`secrets.sdn_password.env: SDN_PASSWORD`，§6 DoD，红线 R5），
  全库不落明文。原「迁移器报 error + `needs_migration` 隔离 + 人工修复（AD-V2-20）」
  路径随迁移器删除作废，仅作历史记录
- **sdn 手工循环（M9，v2.1.0 升级裁决；历史样例记录）**：当时按 spec-p8 规范形态手工重写为
  dispatch 回边 + state/assign（`config/user/sdn_alert_inspection.yaml`：
  `state.accumulated_checks`(reducer add) / `state.remaining_alerts`(reducer last)，
  环内唯一写入口 `assign_round`，回边 `assign_round → prepare_check`
  on `has_next eq "true"`，出口 → `prep` → `llm_summary` → `report` → END，
  `max_cycles: 25`）。`MIGRATION_MANUAL_LOOP` 分级随迁移器删除作废。
  **后续处置**：运行期 `config/user/` 位于 gitignore 目录，原单测以 skipif 守卫；
  tracked 平行模板 `app/sdn/config/sdn_alert_inspection.template.yaml` 已在 P2 改为
  `schema_version: '2'`（见 [spec-p2 §8](spec-p2-varpool-ref-validation.md)，
  commit `ce638e0`），不再是 v1 副本。模板仍含 assign/dispatch 形态，
  P8 完整实现未交付；模板位不等于运行期样例已可执行。
- `(workflow_id, version)` 唯一化影响 PK 语义：本阶段 workflow_id 仍为主键，
  版本只存在于快照表，P5 再评估是否改复合键（analysis-05 §4.3）
- **切换与回滚**（AD-V2-13）：合并交付无中间态可退——切换失败回滚 =
  里程碑整体 revert（git）+ `alembic downgrade`（只重建 legacy 表结构，不含数据；
  迁移为裁决过的破坏性变更，legacy 行已清空且无业务价值）

## 10. 实现偏差记录（2026-09-22）

以下为已落地实现相对本文/契约文本的三处经裁决偏差（代码为准）：

1. `ValidationIssue.path` 段全为 `str`（以契约 §4.5 注解为准；示例中的 int 下标已修正，
   如 `("nodes", "3", "inputs", "url")`），`to_http_422` 输出的 `field` 文本不变。
2. `FIELDS_DEPTH_INVALID` 的上限取 `MAX_FIELDS_DEPTH = 3`（与契约 §4.3 引用的
   `MAX_DEPTH=3` 对齐）。
3. `MEMORY_ON_TASK` 触发口径为 kind=task 且 `features.memory.enabled is true`
   （inert 的 `{enabled: false}` 不报）。

## 11. 历史 P1 过渡期运行态（已撤销，不作为 Fix-01 要求）

以下记录仅描述 2026-09-22 的过渡实现。当前服务端 DB 加载、懒编译及 409 撤销以 §4
和 CONTRACT §4.16 为准；目录扫描只可用于显式离线 CLI，不可恢复为服务端 fallback。

- DSL 保存后进入 registry「未编译集」（`register_uncompiled`），可被 list / GET 详情
  读取，但**不编译**；对其 id 调 execute 返回 **409**，直至 P2 的 v2 执行链落地。
- GET 列表把 legacy（已编译 v1）项填常量默认值（kind=task / status=draft / version=1），
  与未编译 DSL 项合并返回；P2 删 v1 引擎后 legacy 项消失。
- 冷启动加载：`load_definitions_from_dir(dir) -> (legacy, dsl)` 按文件内
  `schema_version` 是否为 `"2"` 分派；单文件解析失败 fail fast（抛 `ValueError` 带路径）。
