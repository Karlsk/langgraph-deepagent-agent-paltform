# Spec-P1 · DSL v2 骨架：schema_version / kind / inputs-outputs / v1 迁移

> 阶段：P1（**与 spec-p2 合并为同一交付里程碑**，CONTRACT v2 AD-V2-13；
> 里程碑内先行交付本 spec：模型/迁移器/快照表，VarPool/执行链随后）
> 前置依赖：[CONTRACT v2](CONTRACT-v2.md)（冻结签名以契约为准）
> 上游文档：[analysis-05 §2 DSL v2 草案](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 状态：已冻结（随 CONTRACT v2.1.0，2026-09-21；本版修订：TC-P1-02 / §6 DoD / §9
> 的 sdn 手工循环条目按 M9 分级裁决更新——「python 写 state_schema 累积」形态为
> error 级 MIGRATION_MANUAL_LOOP，sdn 样例在本里程碑内顺带改写为 dispatch 回边 +
> state/assign 规范形态，详见 spec-p8）

## 1. 阶段目标

1. 引入 DSL v2 顶层骨架字段：`schema_version`、`kind: chat|task`、`name`、`status`、
   `inputs` / `outputs`（类型化契约）、`features`、`config`、`secrets`。
2. v1 定义在**切换日一次性批量迁移**为 v2（`migrate_v1_to_v2` 全量 + 迁移报告落档）；
   PUT 一律写 v2。报告含 error 的流置 `status=needs_migration`（列表可见、
   GET 返回 v1 详情 + 报告摘要、不可执行、不可发布），人工修复后重新保存。
   **不做惰性迁移**（读路径不自动改写，DB 内禁止长期双规范共存）。
3. 修复 store 已知缺陷：DB 重建丢 `state_schema`（store.py:296 写死 `{}`）、
   `ui_layout` / `operator_logs` 同样不落表导致回读丢失。
4. API GET/PUT DTO 增量扩展，旧前端不传新字段时行为不变（向后兼容一个迁移周期）。

## 2. 范围外（本阶段不做）

- VarPool 运行时命名空间与结构化 Ref（同一里程碑后半段，[spec-p2](spec-p2-varpool-ref-validation.md)）
- 审计 run 树（P3）
- subworkflow 契约化（P4）
- 发布门禁与 draft/published 状态机（P5；本阶段只落 `status` 字段与不可变版本快照表）
- 前端改动（下阶段）

## 3. 冻结契约（CONTRACT v2 条目，实现须逐字匹配）

**数据模型不在本 spec 内嵌副本**：`FieldType / FieldDef / MemoryConfig / FeaturesConfig /
SecretRef / ConditionTree / EdgeV2 / NodeV2 / WorkflowDefinitionV2` 全部冻结于
[CONTRACT v2 §4.1](CONTRACT-v2.md)，以其为单一事实源（含 `NodeV2.is_answer`、
组件级 `extra="forbid"`、`status` 含 `needs_migration`；**无** `state_keys` 兼容位、
**无** 顶层 `subworkflow` 字段——两者已废弃，见契约 §10 机器门禁与 AD-V2-13）。
本 spec 早期版本内嵌的模型副本已删除，避免双源漂移。

本 spec 独有的冻结条目（同步冻结于 CONTRACT v2 §4.13）：

```python
# app/workflow/migrate.py（新文件；migrate_v1_to_v2 与 MigrationReport 逐字见契约 §4.13）

# MigrationReport.issues: list[ValidationIssue] —— error 级 = 无法自动转换
#   （明文密钥 / inherit_input / 引用悬空），warning 级 = 自动转换需人工复核。
# 本 spec 及 spec-p2/p4 后文出现的「迁移报告 errors / warnings 清单」字样，
# 均指 report 中 severity=error / warning 的 issue 集合，不再有独立字段。

# 保存期校验唯一入口（CONTRACT v2 AD-V2-16 / §4.5）：
# validate_definition(defn, ctx) -> ValidationReport   # app/workflow/validation.py
# 子检查器返回 ValidationIssue（code/message/path/severity/phase），
# error 级 issue -> PUT 硬 422（ValidationReport.to_http_422）。
# 本 spec 的 `validate_v2 -> list[str]` 形态已废弃删除。
```

## 4. 数据模型变更（Alembic migration）

`workflow_definition` 表加列（body YAML 仍是磁盘同步真源，列用于查询与钉选）：

```
schema_version VARCHAR(8)  NOT NULL DEFAULT '1'   -- 存量为 1，切换日批量迁移后变 2
kind           VARCHAR(8)  NOT NULL DEFAULT 'task'
name           VARCHAR(128) NOT NULL DEFAULT ''
status         VARCHAR(16) NOT NULL DEFAULT 'draft'
inputs         JSON NOT NULL DEFAULT '[]'
outputs        JSON NOT NULL DEFAULT '[]'
```

修复 `WorkflowNodeAsset` / `WorkflowEdgeAsset` 回读：`store._asset_to_definition`
改为从 `body` YAML 反序列化（不再手拼 dict），缺失 body 时回退到表字段拼装并在
日志中告警 `workflow_body_missing`。

## 5. 任务卡（TC）

### TC-P1-01 v2 模型与校验器
- RED：`tests/unit/workflow/test_models_v2.py`
  - FieldDef key 非法标识符、非法 type 报 `ValidationError`
  - `validate_definition`：kind=chat 且 inputs 非空 → error issue；kind=task 且
    outputs 为空 → error issue；`secrets` 值含明文 value 字段 → error issue
    （只允许 env/provider 引用）
- GREEN：实现 `models_v2.py` + `validation.py` 的结构/契约子检查器
- REFACTOR：校验规则表驱动

### TC-P1-02 v1→v2 迁移器
- RED：`tests/unit/workflow/test_migration_v1_v2.py`
  - `config/examples/condition_branch.yaml` 迁移后 kind=task、entry_point 不变
  - state_schema 无 default 的字段迁入 inputs（type 映射 str/int/float/bool/list→json）
  - state_schema 有 default 的常量迁入 config
  - sdn 样例：`sdn_password` 有明文 default → MigrationReport.errors 包含该项，
    且 v2.secrets 不含明文
  - nodes[].name → nodes[].key 同步改写 edges / condition 字符串中的引用
    （`{node}_result` 前缀保持原样，P2 才改写引用语法）
  - **手工循环检测（M9，v2.1.0 分级）**：定义中存在"python 节点写游标 + 条件边回流"结构
    （如 sdn 的 prepare_check/parse_result + `has_next == 'true'` 回边）→
    **环内 python 写 state_schema 字段（累积写入）→ MigrationReport 含 error 级
    `MIGRATION_MANUAL_LOOP`**（v2 下该累积语义静默破损：M2/M3 把 state_schema 字段
    迁为静态 inputs/config；人工改写为 dispatch 回边 + state/assign 形态，
    见 spec-p8 / CONTRACT V-19..V-22）；
    纯游标判断、无累积写入 → warning 级 `MIGRATION_MANUAL_LOOP` + 改写建议文案；
    两种情况均**不自动改写**（结构变换风险高；v2 下回边本来就合法）
  - v1 llm `config.system_prompt` → v2 `inputs.system_prompt`（字符串语义统一：
    无 `${}` 即字面量）；v1 隐式读全局 `messages` 的行为在 v2 由 P2 显式化取代
- GREEN：实现 `migrate_v1_to_v2`（纯函数）
- REFACTOR：规则拆分为独立小函数（constant→config / field→inputs / secret 报错）

### TC-P1-03 kind 推断
- RED：被任一 AgentApp（engine="workflow"）绑定的 workflow_id → 迁移时 kind=chat
  并记 warning `kind_inferred_chat_by_agent_app`；其余 → task
- GREEN：迁移器接受可选参数 `chat_workflow_ids: set[str]`（由 api 层查询后传入，
  引擎层不 import app.models）

### TC-P1-04 store 双向同步修复
- RED：`tests/integration/workflow/test_store_roundtrip.py`
  - save → load 后 state_schema / ui_layout / operator_logs 与原定义相等
  - DB 记录缺 body（旧数据）→ 回退拼装 + 结构化日志告警，不抛异常
- GREEN：`_asset_to_definition` 改为 body 反序列化优先
  - 注意：v2 定义 load 时 `schema_version=2` 直接用；`=1` 仅允许出现在
    `needs_migration` 流（GET 返回 v1 详情 + 迁移报告摘要），**不做惰性自动改写**

### TC-P1-05 API DTO 扩展
- RED：`tests/unit/api/v1/test_workflow_api.py` 增用例
  - GET 返回新增字段（kind/name/status/inputs/outputs）
  - PUT 不带新字段 → 默认值填充成功（旧前端兼容）
  - PUT 带 `secrets: {x: {value: "abc"}}` → 422
- GREEN：schema 与路由更新；PUT 校验链接入 `validate_definition`（error 级
  issue → 硬 422，AD-V2-16）

### TC-P1-06 版本快照表（为 P4/P5 预埋）
- 新表 `workflow_version(workflow_id, version, body_hash, body, created_at,
  created_by, comment)`，`(workflow_id, version)` 唯一
- P1 行为：每次 PUT 成功后写入一条不可变快照（version 自增）；不做发布语义
- RED：连续两次 PUT 产生 version=1,2 两条快照；快照不可 UPDATE（无更新路径）

## 6. DoD

- [ ] `uv run pytest -m unit tests/unit/workflow/test_models_v2.py
      tests/unit/workflow/test_migration_v1_v2.py` 全绿，新增文件覆盖率 ≥ 80%
- [ ] `uv run pytest -m integration tests/integration/workflow/` 全绿
- [ ] `make lint && make typecheck` 通过
- [ ] **sdn 样例修正**（本里程碑内完成）：`config/user/sdn_alert_inspection.yaml`
      明文密码改为 env 引用（`SDN_PASSWORD`，v2 secrets 为
      `{sdn_password: {env: SDN_PASSWORD}}`），部署文档同步注明环境变量
- [ ] `config/examples/` 与 `config/user/`（含修正后的 sdn 样例）迁移报告
      零 error 级 issue（sdn 手工循环属「python 写 state_schema 累积」形态，
      M9 报 error——**sdn 样例在本里程碑内顺带改写为 dispatch 回边 + state/assign
      规范形态**（与 sdn_password 改 env 引用同批处理），使迁移报告零 error；
      其余纯游标手工循环保留原模式，记 warning 级 `MIGRATION_MANUAL_LOOP`）
- [ ] Alembic migration 在 dev 库 `make migrate` 成功，存量行 schema_version=1 可读

## 7. 验收命令

```bash
uv run pytest -m unit tests/unit/workflow -k "models_v2 or migration"
make lint && make typecheck
make migrate && uv run python -c "from app.workflow.store import WorkflowStore; ..."
```

## 8. 前端对接契约预告

- GET/PUT DTO 增 `kind/name/status/inputs/outputs/config/secrets` 字段；
  旧字段全部保留，旧前端零改动可用
- 前端后续按 `kind` 渲染不同表单（执行对话框 task=结构化表单 / chat=对话）
- `inputs[].type` 枚举与前端 ExecuteInputFields 现有类型映射对齐
  （str/int/float/bool/list/json）

## 9. 风险与决策点引用

- 存量 sdn 样例含明文密钥：迁移器必须报 error 而非静默吞掉（analysis-05 §4.1）；
  **已裁决（2026-09-21，CONTRACT v2 §12-7）**：不给豁免开关，sdn 样例在本里程碑
  内改为 env 引用（§6 DoD），其余用户流如遇同类 error 仍按 `needs_migration`
  隔离 + 人工修复（AD-V2-20）
- **sdn 手工循环（M9，v2.1.0 升级裁决）**：python 写 state_schema 的累积形态报
  error（v2 迁移后语义静默破损），sdn 样例随本里程碑顺带改写为 dispatch 回边 +
  state/assign 形态（spec-p8）；纯游标形态维持 warning + 建议文案，不自动改写
- `(workflow_id, version)` 唯一化影响 PK 语义：本阶段 workflow_id 仍为主键，
  版本只存在于快照表，P5 再评估是否改复合键（analysis-05 §4.3）
- **切换与回滚**（AD-V2-13）：合并交付无中间态可退——切换失败回滚 =
  里程碑整体 revert（git）+ DB 用切换前备份恢复；切换前必须完成 DB 全量备份
