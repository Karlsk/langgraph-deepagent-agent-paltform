# Workflow P6-03 Snippet Copy/Paste Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **状态（2026-10-10）：书面稿 `ed8c65a1` 与本计划 `effdf1b7` 已分别获批，EXP CLOSED；Tasks0–6实现、独立复核及七维技术验证通过，文档/归档清理已收口。最终修复 `2334c51b`，8项非阻塞Minor保留。** 原Task6 Step3产品RED未获得，Step4推测产品修复N/A；观察器和最终I1真实RED另列，不修改原期望或制造失败。

**Goal:** 从当前未保存 DSL v2 草稿复制节点片段，在目标显式绑定外部路径后原子加入独立副本，保留完整 loop、子流 pin、声明与字面量，继续由正式入口验证并运行。

**Architecture:** 共享纯模型复用 DSL；引擎编排选区、改名与一次路径转换，validation 内私有范围适配共享正式规则。宿主只读加载已提交事实，提供两个管理员 HTTP；前端独立多选、JSON 复制/粘贴、绑定预览和一次本地应用，不引入执行路径。

**Tech Stack:** 现有 Python/Pydantic v2、FastAPI、SQLModel/PostgreSQL、Vue 3/TypeScript、VueFlow、Vitest；正式执行联测使用现有 LangGraph/LangChain/Langfuse SDK 与离线假能力。复用 uv.lock/package-lock 和已安装依赖。

**Spec:** [获批 spec v0.1](../../changelog/workflow-reimp/spec-p6-03-snippet-copy-paste.md) · [获批设计](../specs/2026-10-08-workflow-p6-03-snippet-design.md) · [CONTRACT v2.6.3](../../changelog/workflow-reimp/CONTRACT-v2.md) · [获批增补](../../changelog/workflow-reimp/p6-03-contract-amendment.md)。字段/HTTP/限额的细则单点见 spec §3–6。

## Global Constraints

- 仅 EXP-P6-03、TC-P6-03-01..06。现有 llm/http/python/react/subworkflow/loop 与结构合法未知插件无损复制；不新增节点、迁移、执行器、片段库或 P7/P8 能力，不放开同图 loop 嵌套/body fan-out。
- 根是当前规范草稿，合法 ID 与路径一致，新建根不要求已保存；子流仍是 DB 已提交不可变 pin。导出缺 pin 只改隔离副本，prepare 不升级 pin；三条产品链最后经正式完整校验与假能力执行。
- `format=workflow-snippet`、严格整数 `snippet_version=1`、`schema_version="2"`；原 node.key 上限 128。default 未声明/null、嵌套 fields、未知 config 保真；不修改普通 DSL model_dump 或 P6-02 任意 selector serializer。
- 先保留全部目标 key 和片段原 key，依源顺序分配 `_copy`、`_copy_2`…；仅冲突新 key 可截短基干。结构 key/边端点/body/layout 同步；路径对原输入一次转换，外部 target 不再次内部改名。
- 正式值位置仅 node.inputs、subworkflow.config.inputs_mapping、loop.config.items/while/exit_when、保留边条件 left/right。转义 `$${...}` 原字节、静态代码/config/default/普通字面路径保持；旧 `rewrite_ref_paths` 签名与行为不变，私有适配复用正式提取/解析，不求值。
- 源必须在原拓扑证明选区及必要依赖；未知或歧义相关作用域拒绝，无关语义问题不阻断。导入重建真实引用/uses，metadata 不能授权。合法绑定后的待接线问题是 draft_issues，内部非法 ref/body/端点/子流闭包仍阻断；不得全量校验后丢错或按同一码统一降级。
- bindings 仅完整路径重定向，不是 P6-02 字面替身；父子实际路径分别绑定。generated 原路径不重绑；合法目标 sys 读取按使用位置证明。目录无 values/default/密钥内容，保持原 VariableCatalog 五段接口。
- 默认正整数：request/完整 response 各 4,194,304 bytes，片段节点 512，单图/候选和必要子闭包累计节点 2,048、边 8,192，JSON 根容器深度 1、上限 64；正式 fields 深度仍 3。实际字节流早止，拒绝重复 JSON key/非法 Unicode/非有限数；超限 413，不截断或返回部分补丁。
- `/api/v1/workflows/{workflow_id}/snippet`、`/snippet/prepare` 均 POST、`require_workflow_admin`、独立默认 `20 per minute`；信封 `{code,message,data}`。缺绑定 200/ready=false/prepared=null，非法输入 422，必要事实不可读 503，未知故障 500 脱敏。
- 不写定义/版本/引用/审计/镜像/checkpoint/聊天/Valkey，不改 registry，不创建 run/trace 或执行节点；不解密、不创建能力客户端、不访问网络。保持 caller 事务和 ORM new/dirty 不变，事实来自一致已提交视图。
- UI 临时多选与配置焦点分离；仅明确复制写剪贴板，失败可手动复制，粘贴用文本。全部构建成功才替换 definition/nodes/edges/baseline，保留旧图/global/status/version/entry，整体平移布局并标 dirty。代次及原快照防止旧 success/error、重复应用；不存浏览器或服务端历史。
- 引擎不依赖宿主/core/schema/service；共享数据模型单点，不复制 Node/Edge/FieldDef/RunResult。旧 public signature、Phase、异常族和正式 save/publish/tasks/chat/SSE/debug/catalog 不变；imports/structlog/限流遵循 AGENTS.md。
- RED→GREEN→REFACTOR；每卡 `uv run pytest -m unit`、`make lint`、`make typecheck`，前端卡另跑全量 Vitest/强制 type/build。新增/改动可执行行前后端分别总体及每个非零变更文件 ≥80%；最终同快照七维验收。
- 沿用当前 `workflow-reimp` 分支，顺序派发新实施子代理，主代理派独立 SPEC/QUALITY 复核；实施者不再委派。完成一次整段复核及必要限定修复复核，重要问题未关闭不进入下卡。不 push/merge/deploy/reset。
- 保存原始 RED/GREEN、exit、源码指纹、复核/裁决/限制到 evidence/p6-03，归档可读后才清本轮临时记录；不清理此前保留的数据/容器。提交只暂存本卡显式文件。

## Review Focus

1. **命名空间串改及二次转换**：片段 fetch 冲突、外部 input.fetch 绑定目标 nodes.fetch 时，外部 target 不能变成 fetch_copy；Task 3 `test_binding_target_is_not_renamed_twice`，并保留转义/静态位置。
2. **原声明存在性在完整 HTTP wire 丢失**：缺 default 与 default=null、嵌套 fields、未知 config 必须穿过后端信封/Axios/前端应用；Task 1 `test_snippet_wire_preserves_absence_and_null`、Task 6 实际 golden/mounted 链。
3. **只读读到 caller-local dirty 或混合版本视图**：两个请求不能 autoflush、提交/释放 caller 或消费其 pending ORM；Task 4 `test_fact_reader_ignores_pending_and_preserves_caller`，Task 6 PostgreSQL 两连接并发提交证明 snapshot 一致。
4. **同一诊断码的合法待连线与非法结构混淆**：空目标可准备，待连线是 draft_issue，非法端点/跨 body 是 422；Task 3 `test_draft_classification_uses_cause_not_code`，Task 6 正式接线/完整校验重新证明。
5. **取消后的旧错误及半个 UI 状态回写**：修改/布局/选择/权限/关闭/切换使 success/error 失效，投影失败保持四份状态且重复应用无效；Task 5 `stale callbacks do not change draft or notify`、`projection failure leaves all state unchanged`。

## 文件与接口归属

| 单元 | 精确文件 | 职责/归属 |
| --- | --- | --- |
| 纯数据 | `app/workflow/snippet_models.py` | Task 1；JsonObject、片段/依赖/binding/限额/notice/patch/variable 数据；只依赖 DSL/Pydantic/stdlib |
| HTTP DTO | `app/schemas/workflow_snippet.py` | Task 1；export/prepare 请求与响应；复用纯类型，不让引擎导入它 |
| 纯编排 | `app/workflow/snippet.py` | Task 2 export；Task 3 prepare，隔离转换/有界收集/规范 hash |
| 正式共享规则 | `app/workflow/validation.py` | Task 2/3 私有范围适配；复用 `_node_ref_sites`、`_check_ref_site`、正式 topology/类型/嵌套事实；增加已批准六码 |
| 路径改写 | `app/workflow/value_resolver.py` | Task 3 私有一次路径适配，原 helper 不变 |
| 宿主事实 | `app/services/workflow/snippet.py` | Task 4 独立已提交只读视图、精确 pin/配置事实和纯引擎调用 |
| 组合根 | `app/workflow/api.py`、`app/core/config.py` | Task 4 async 路由、DI/鉴权/限流、流式 bytes、HTTP 投影限额 |
| 前端 | `agent-web/src/workflow/v2Snippet.ts`、`src/composables/useWorkflowSnippet.ts`、`src/views/workflow/WorkflowSnippetDialog.vue` | Task 5 DTO/临时流程/绑定预览/手动复制；src 均以 agent-web 为根 |
| 编辑器接线 | `agent-web/src/api/workflow.ts`、`src/composables/useWorkflowDesignerV2.ts`、`src/views/workflow/canvas/WorkflowCanvas.vue`、`src/views/workflow/WorkflowDesignerView.vue` | Task 5 API、多选、原子应用、视口位置与输入锁定 |
| 必要共享提取 | `app/workflow/topology.py/catalog.py/dsl.py`、`agent-web/src/workflow/v2Graph.ts` | 仅 Task 2/3/5 在原职责中必要提取；不得改冻结签名/放宽语义，未改则不暂存 |

## 执行环境与证据约定

Task 0 创建本轮 `/private/tmp/p6-03-env.sh`，从已归档 [离线环境说明](../../changelog/workflow-reimp/evidence/p6-01b/controller/backend-offline-env.md)、[shell 模板](../../changelog/workflow-reimp/evidence/p6-01b/task-8/p6-task8-env.sh.txt)、[网络 guard](../../changelog/workflow-reimp/evidence/p6-01b/task-8/network-guard.py.txt) 恢复，路径改为本轮所有权。guard 覆盖 DNS/socket、原生 psycopg/pool 和子进程，不能仅设 UV_OFFLINE；固定依赖/cache 已有，不安装、不导入 app.main/lifespan、不启动服务。凭据从现有私有环境文件仅 source，不打印、写证据或纳入 git。

下文后端命令均在项目根、先 `source /private/tmp/p6-03-env.sh`，常规命令 `P6_ALLOW_PG=0`；实库专用命令才 `P6_ALLOW_PG=1`。前端命令工作目录 agent-web，直接运行已安装二进制，不通过 npx 下载。执行前核对当前依赖可用；不可用记阻断，不编造通过。

保留容器 `codex-workflow-p6-db`/标签 `codex.task=workflow-p6-editor`/loopback `127.0.0.1:15449`、DB `workflow_fix01_test`/用户 `workflow_test`、public revision `w9e5c1a7f3d4`。Task 6 在任何写入前核对容器/端口/实际 DB 身份与 revision，只创建本轮 `p6_snippet_<uuidhex>` schema，清理仅此 schema。禁止使用会全表清理的既有 `pg_engine` fixture；身份不匹配停止实库步骤，其他离线工作可继续。

固定证据根 `docs/changelog/workflow-reimp/evidence/p6-03/`：`exp/`、`task-1/`…`task-6/`、`reviews/`、`controller/` 与 `verification-report.md`。每卡命令写执行日期、完整 argv/exit、测试名、源码 commit/tree 或相关文件 SHA256；实际失败原文保留，不能只追加修复后摘要。唯一当前审批/阶段记录是 p6-progress.md；执行器任务勾选账本使用本计划专属记录，并持久归档，不另造矛盾状态。

---

### Task 0: EXP-P6-03 离线技术门禁

**Files:** Create `tests/unit/workflow/test_snippet_exploration.py`、`agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts`、`docs/changelog/workflow-reimp/p6-03-exploration.md`、`evidence/p6-03/exp/`；Modify `docs/workflow-reimpl-plan/spec/api-exploration-1x.md`、`docs/changelog/workflow-reimp/CONTRACT-v2.md` §7/§13、`p6-progress.md`。此卡不修改产品。

**Interfaces:** Consumes installed Node/FieldDef/WorkflowDefinition、`extract_ref_paths(value: Any) -> list[RefPath]`、`parse_ref_string(s: str) -> RefPath`、`rewrite_ref_paths(value: Any, mapping: dict[str,str]) -> Any`、真实 VueFlow；Produces CLOSED/OPEN 记录与可复用已验证配方，不产出产品 helper。

- [x] **Step 1: 建立本轮离线 wrapper 和可追溯 baseline。** 验证 guard 拒绝非允许 DNS/socket/native pool/子进程网络；记录基线 commit 与依赖版本，不运行真实 LLM/外网。
- [x] **Step 2: 写并运行三个离线探针。** `test_declaration_wire_roundtrip` 断言 absent default 不存在/null 存在/nested fields 与未知 config 不变；`test_empty_target_component_assembly` 证明空目标分阶段解析，不插假节点/入口；`test_single_pass_path_recipe_and_legacy_control` 对内部 nodes/external target/escape 与旧 helper 做对照。真实 mounted VueFlow 测框选/多选/拖动/配置焦点，确认 selected 临时属性不进入 DSL。使用测试本地配方，不借探针修改旧 helper。
- [x] **Step 3: 运行验证并归档原始结果。** `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_exploration.py -m unit -v`；前端 `npm test -- tests/components/workflow-snippet-selection-exploration.spec.ts --maxWorkers=2`。期望全部 PASS；配方失败保持 OPEN，展示反例，不能降级语义或开始 Task 1。
- [x] **Step 4: 完成两席独立复核并定向记录 CLOSED。** 主代理核查真实依赖/命令/源文件与无产品改动；EXP 只证明可行性，不能计作六卡产品验收。
- [x] **Step 5: 提交本卡显式探针/记录/索引。** `git commit -m "test(workflow): verify snippet exploration gates"`；不暂存私有 wrapper/凭据。

### Task 1: TC-P6-03-01 共享模型与声明保真

**Files:** Create `app/workflow/snippet_models.py`、`app/schemas/workflow_snippet.py`、`tests/unit/workflow/test_snippet_models.py`；Modify `app/workflow/validation.py` ISSUE_CODES（六码）。

**Interfaces:** Produces `JsonObject = dict[str, JsonValue]`（Pydantic JsonValue）；`SnippetDocument`、`SnippetDependency`、递归 `SnippetFieldShape`、`SnippetBinding`、`SnippetLimits`、`SnippetPatch`、`SnippetNotice(code,field,message)`、`SnippetVariable(path,type,fields,scope,loop_key)`、`SnippetOmittedEdge(source,target,label,has_condition)`；exact wire 见 spec §3。`SnippetVariable.scope` 为 `global|loop_body`，loop_key 默认 null，types 未知为 null；无值/default。HTTP `SnippetExportRequest(definition: JsonObject,node_keys: list[str])`、`SnippetPrepareRequest(definition: JsonObject,snippet: JsonObject,bindings: list[SnippetBinding]=[])`、`SnippetExportResponse`/`SnippetPrepareResponse` 字段按 spec。Consumes Node/Edge/FieldType 原类；Produces `_snippet_wire(value: BaseModel | JsonValue) -> JsonValue` 在纯模型文件作无 selector 的完整声明保真投影。

- [x] **Step 1: 写失败模型用例。** `test_snippet_wire_preserves_absence_and_null` 的核心断言：

```python
assert "default" not in wire["nodes"][0]["outputs"][0]
assert wire["nodes"][0]["outputs"][1]["default"] is None
assert wire["nodes"][0]["config"] == original_unknown_config
```

  加 `test_format_version_is_strict`（true/"1"/2 拒绝）、`test_extra_keys_and_nonfinite_layout_rejected`、`test_dependencies_have_no_values_or_defaults`、`test_key_length_and_field_depth_are_distinct`、`test_definition_keeps_raw_presence_and_empty_target`。DTO definition/snippet 暂存原始 JSON；片段结构在 Task 3 严格解析，hash 仍以实际原输入为准，不提前用普通非空 WorkflowDefinition 拒绝空目标。
- [x] **Step 2: 运行 RED。** `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_models.py -m unit -v`；期望新模块/类型缺失或新断言 FAIL，记录失败原因，不能是环境缺失。
- [x] **Step 3: 实现以上模型和 `_snippet_wire`。** 新 envelope extra=forbid，复用原 DSL config 容差；递归看 FieldDef.model_fields_set 保留 default 存在性，不引入任意 include/exclude selector。限额正整数与 default 按 Global Constraints，组件存在性不靠审计截断。
- [x] **Step 4: 运行 GREEN 和本卡门禁。** 同 RED 命令应 PASS；`P6_ALLOW_PG=0 uv run pytest -m unit`、`make lint`、`make typecheck` 均 exit 0；检查纯模型依赖方向，归档结果/变更行覆盖率。
- [x] **Step 5: 独立 SPEC/QUALITY 闭环后提交显式文件。** `git commit -m "feat(workflow): define lossless snippet models"`。

### Task 2: TC-P6-03-02 原作用域证明、选区闭包和导出

**Files:** Create `app/workflow/snippet.py`、`tests/unit/workflow/test_snippet_export.py`、`tests/unit/workflow/snippet_fixtures.py`；Modify `app/workflow/validation.py`；topology/catalog 仅必要提取。

**Interfaces:** Consumes Task 1 类型、`ValidationContext`、正式 ref/topology/嵌套规则。Produces validation 私有 `_validate_snippet_source(definition: JsonObject, *, selected_keys: tuple[str,...], ctx: ValidationContext) -> _SnippetSourceScope`；本卡在 validation 定义 frozen dataclass `_SnippetRefUse(path: RefPath, location: tuple[str,...])`、`_SnippetSourceScope(definition: WorkflowDefinition | None, selected_keys: tuple[str,...], expanded_keys: tuple[str,...], ref_uses: tuple[_SnippetRefUse,...], report: ValidationReport)`。Produces snippet 私有 `_snippet_selection(definition: JsonObject, *, node_keys: tuple[str,...], limits: SnippetLimits) -> tuple[tuple[str,...], ValidationReport]`（仅结构闭包，不需子流事实），frozen dataclass `_SnippetExportResult(snippet: SnippetDocument | None, selected_node_keys: list[str], expanded_node_keys: list[str], omitted_edges: list[SnippetOmittedEdge], report: ValidationReport)` 及 `_export_snippet(definition: JsonObject, *, node_keys: tuple[str,...], ctx: ValidationContext, limits: SnippetLimits) -> _SnippetExportResult`。fixtures 提供 `ordinary_definition()`、`loop_definition()`、`pinned_subworkflow_context()`，均返回隔离 raw JSON/真实 ValidationContext，不是预造成功结果。

- [x] **Step 1: 写失败导出用例。** `test_body_selection_expands_complete_loop` 断言只选 body 也包含 owner/all body、源顺序及内部边，外部/END 边仅描述、其条件不产生依赖；`test_source_visibility_proved_before_cutting_edges` 断言下游/跨 body/歧义相关 topology 拒绝。另测无关坏配置/子流/根 outputs 不阻断、多个 loop/归属冲突/缺成员/嵌套/fan-out 拒绝、未知 config 保真和独立副本。
- [x] **Step 2: 写 pin 与依赖反例。** `test_export_pins_only_copy_and_syncs_child_outputs`、`test_dependencies_deduplicate_uses_without_defaults`；实际 path 首次出现顺序，internal/generated 不列依赖，history 与外部 config/state/secrets 按正式规则，类型未知不根据宿主值猜测；父子实际路径独立。原 JSON/ctx 深层指纹不变。
- [x] **Step 3: 运行 RED。** `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_export.py -m unit -v`；新接口缺失或上述行为断言 FAIL，保留完整证据。
- [x] **Step 4: 实现私有源适配与 `_export_snippet`。** `_snippet_selection` 共享正式结构/loop归属事实做有界闭包，供宿主先确定必要事实范围；源语义证明仍基于原 topology，不以裁剪图作前驱证明。共享正式 ref sites/loop/nesting 分析，按范围调用规则，绝不删边修图或完整 validate 后滤错。保留 raw 声明存在性，模型规范值仅用于证明和显式 pin/output 同步。及时检查单图/扩选/必要闭包规模，生成无值依赖和 omitted_edges。
- [x] **Step 5: 运行 GREEN、原校验/catalog 回归和每卡 unit/lint/typecheck。** 断言 ctx/输入隔离、无节点实例化；所有要求 exit 0，归档覆盖率与必要共享提取的旧行为对照。
- [x] **Step 6: 独立 SPEC/QUALITY 闭环后显式提交。** `git commit -m "feat(workflow): export scoped workflow snippets"`。

### Task 3: TC-P6-03-03 一次路径改写、显式绑定和准备

**Files:** Modify `app/workflow/snippet.py`、`validation.py`、`value_resolver.py`；Create `tests/unit/workflow/test_snippet_prepare.py`、`test_snippet_rewrite.py`（均 tests/unit/workflow/）；catalog/topology/dsl 仅必要共享提取。

**Interfaces:** Consumes Task 1/2。Produces resolver `_rewrite_snippet_value(value: JsonValue, mapping: Mapping[RefPath,RefPath]) -> JsonValue`，只接受预构建的完整原路径表。Produces validation frozen `_SnippetImportScope(report: ValidationReport, draft_report: ValidationReport, variables: list[SnippetVariable])` 与 `_validate_snippet_import(definition: JsonObject, *, patch: SnippetPatch, requirements: tuple[SnippetDependency,...], bindings: tuple[SnippetBinding,...], ctx: ValidationContext) -> _SnippetImportScope`。Produces snippet frozen `_SnippetPrepareResult(ready_to_apply: bool, prepared: SnippetPatch | None, key_mapping: dict[str,str], requirements: list[SnippetDependency], variables: list[SnippetVariable], remaining_dependencies: list[list[str]], report: ValidationReport, draft_report: ValidationReport, target_hash: str, snippet_hash: str)`、`_prepare_snippet(definition: JsonObject, *, snippet: JsonObject, bindings: tuple[SnippetBinding,...], ctx: ValidationContext, limits: SnippetLimits) -> _SnippetPrepareResult`。report 承载 blockers/warnings，不新造异常族；宿主统一投影正式 issue。

- [x] **Step 1: 写失败改写用例。** `test_binding_target_is_not_renamed_twice`：internal fetch→fetch_copy；external input.fetch→target nodes.fetch.outputs.response 保持 fetch。`test_namespace_escape_static_and_original_keys_reserved` 覆盖 input/config/state/secrets 同名、所有原 key 提前保留、后缀跳号/128上限、嵌套对象/list/多模板、转义原字节、代码/静态/default/label 不动；旧 rewrite_ref_paths 全部原断言仍 PASS。
- [x] **Step 2: 写失败 prepare 用例。** `test_draft_classification_uses_cause_not_code` 对空目标/待接线 vs 非法端点/跨 body 分别 draft/block；`test_missing_bindings_returns_no_patch`、`test_metadata_cannot_hide_real_dependencies`、`test_bindings_validate_full_path_type_and_sys_scope`、`test_prepare_never_upgrades_pin_and_checks_target_cycle`。重复/多余/source生成字段/非法目标拒绝，父子独立且不推断前缀；候选 secrets 只含声明路径；类型/黑盒/实际使用位置按正式规则。
- [x] **Step 3: 运行 RED。** `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_prepare.py tests/unit/workflow/test_snippet_rewrite.py -m unit -v`；期望新 private 接口缺失或行为 FAIL。
- [x] **Step 4: 实现改名表、完整路径表和私有改写。** structural rename 与原路径表分开；复用 TEMPLATE_RE/extract/parse，escape 返回原 match，无二次串改/求值。只扫描正式运行位置，不遍历任意 config 猜引用。
- [x] **Step 5: 实现 `_prepare_snippet` 与唯一 import 适配。** 以 SnippetDocument 严格解析 raw snippet，但保留原始 JSON 单独计算 hash（不能对已补默认值的 model_dump 计算）；重建 refs/uses 核对依赖 pathset；组件级解析空目标后组装真实候选，不插 fake 节点/入口。分类按原因和范围；vars 一次收集。缺绑定无补丁，非法已填绑定 report→422；hash 按原 canonical JSON，完整候选与闭包也有界，target ID 纳入子流证明。
- [x] **Step 6: 运行 GREEN 及每卡 unit/lint/typecheck。** 加固定 canonical hash/数组顺序/default 存在性断言，以及不修改 target/snippet/ctx、旧 resolver/catalog/validation 回归；归档新增变更行覆盖率。
- [x] **Step 7: 独立 SPEC/QUALITY 闭环后显式提交。** `git commit -m "feat(workflow): prepare bound snippet patches"`。

### Task 4: TC-P6-03-04 已提交只读事实与 HTTP

**Files:** Create `app/services/workflow/snippet.py`、`tests/unit/workflow/test_snippet_service.py`、`test_snippet_api.py`；Modify `app/workflow/api.py`、`app/core/config.py`；必要宿主共享静态事实只在原 `app/services/workflow/node_admission.py` 提取，不能更改节点业务。

**Interfaces:** Consumes Task 1–3 纯结果/DTO、既有 store `_load_version_definition(session: Session, workflow_id: str, version: int) -> WorkflowDefinition`、ValidationContext、静态准入配置事实。Produces service `_snippet_fact_reader(caller: Session) -> Iterator[Session]` contextmanager、`export_workflow_snippet(session: Session, request: SnippetExportRequest, *, limits: SnippetLimits, max_nesting_depth: int) -> SnippetExportResponse`、`prepare_workflow_snippet(session: Session, request: SnippetPrepareRequest, *, limits: SnippetLimits, max_nesting_depth: int) -> SnippetPrepareResponse`。Produces API `async export_snippet`/`async prepare_snippet` 两路由及 `_decode_snippet_request(body: bytes, *, limits: SnippetLimits) -> JsonObject`（HTTPException 精确定位），配置六个正整数 settings 与两个 rate-limit key；不暴露新的引擎公共端口。

- [x] **Step 1: 写服务 RED 用例。** `test_fact_reader_ignores_pending_and_preserves_caller` 断言 new/dirty 不被 flush/消费，caller transaction 未提交/回滚/释放；`test_needed_facts_only_and_no_runtime_clients` 断言未选坏能力不读、必要事实失败503、缺根DB行的新草稿可用、子 snapshot/pin 不回退 YAML、不解密/compile/register。并发请求各持有隔离副本。
- [x] **Step 2: 写实际 ASGI RED 用例。** 两路由经真实 auth/limiter/schema/信封，401/403/429/422/413/503/500 与 missingbinding200；`test_actual_stream_bytes_and_whole_envelope_limits` 包括无/错 Content-Length、多字节和边界±1、响应超限、小型错误无原值；`test_invalid_json_is_not_normalized_away` 包括 duplicate keys/NaN/Infinity/非法UTF8/过深，先限额再模型/图。设置0/负数启动拒绝；新ID错配定位六码/既有具体码。
- [x] **Step 3: 运行 RED。** `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_service.py tests/unit/workflow/test_snippet_api.py -m unit -v`；期望入口/行为 FAIL，保留失败原因。
- [x] **Step 4: 实现已提交一致读视图与静态事实装配。** reader 从 caller 的 Engine（get_bind 若为 Connection 取其 engine）开独立 Connection，PG 使用 REPEATABLE READ 和 READ ONLY，独立 Session/autoflush=false；不借用/关闭 caller Connection。仅关闭自有 reader/transaction；消费 `_snippet_selection` 和正式引用提取，确定选中节点及实际引用提供者所需契约；prepare 仅读片段/绑定目标证明必需的事实，不全图读取无关能力。读必要版本闭包与静态事实前累计限额，不用 store 全局加载/刷新 registry helper。SQLite 单测明确只证明 seam，snapshot 由 Task 6 PG 验证。自有只读 transaction 的释放 rollback 不算修改 caller。
- [x] **Step 5: 实现 async 路由、设置和有界 JSON/响应投影。** Request.stream 逐段检查实际bytes后解码，去重 key/有限数/容器深度检查；DI Session 同步事实在 worker/threadpool，全程无执行。字段/HTTP按spec；使用 `_snippet_wire` 输出完整信封后计bytes，不超限交付。未知故障 structlog exception，响应不含原草稿/凭据。
- [x] **Step 6: 运行 GREEN、每卡 unit/lint/typecheck 和接口兼容回归。** 正式 PUT/publish/tasks/chat/SSE/debug/catalog 使用原规则；写端口 spies 与SQL观察辅助，无假称实库已验收；覆盖率/原始命令归档。
- [x] **Step 7: 独立 SPEC/QUALITY 闭环后显式提交。** `git commit -m "feat(workflow): expose readonly snippet endpoints"`。

### Task 5: TC-P6-03-05 多选、复制粘贴和原子应用

**Files:** Create 三个前端单元见文件表；Create `agent-web/tests/workflow/v2-snippet.spec.ts`、`tests/composables/use-workflow-snippet.spec.ts`、`tests/components/workflow-snippet-dialog.spec.ts`、`tests/views/workflow-snippet-real-flow.spec.ts`（后3均 agent-web/）；Modify 文件表编辑器/API及既有 real-flow 测试。先读完整 agent-web/README.md。

**Interfaces:** v2Snippet.ts 导出 `SnippetDocumentDTO`、`SnippetBindingDTO`、`SnippetLimitsDTO`、`SnippetPatchDTO`、`SnippetExportResponseDTO`、`SnippetPrepareResponseDTO` 等与 Task 1 wire 对应；复用 WorkflowDefinitionV2DTO 的 Node/Edge/Field 类型。api/workflow.ts 新 `exportWorkflowSnippet(workflowId: string, definition: WorkflowDefinitionV2DTO, nodeKeys: string[], signal?: AbortSignal): Promise<SnippetExportResponseDTO>`、`prepareWorkflowSnippet(workflowId: string, definition: WorkflowDefinitionV2DTO, snippet: SnippetDocumentDTO, bindings: SnippetBindingDTO[], signal?: AbortSignal): Promise<SnippetPrepareResponseDTO>`。Designer 新 `applySnippetPatch(patch: SnippetPatchDTO, anchor: {x:number;y:number}): void`。composable 导出 `useWorkflowSnippet(options: WorkflowSnippetOptions)`，options 定义为 `capture: () => {definition: WorkflowDefinitionV2DTO; selectedNodeKeys: string[]; canEdit: boolean; inputReady: boolean; anchor: {x:number;y:number}} | null` 与 `applyPatch: (patch: SnippetPatchDTO, anchor:{x:number;y:number}) => void`；返回 `open(mode:'copy'|'paste')`、`close()`、`exportSelection()`、`prepare()`、`apply()`、`copyJson()` 和面板所用内存 refs；exportSelection/prepare/copyJson 为 Promise<void>，open/close/apply 为 void。Canvas 新 `selection-change(keys: string[])` emit，与原 select-node 焦点事件并存。

- [x] **Step 1: 写 mounted/实际请求层 RED 用例。** `stale callbacks do not change draft or notify` 参数化草稿/布局/片段/binding/选择/权限/close/unmount/route；success和422/401晚回均无旧提示/状态污染，不依赖服务器 hash。`projection failure leaves all state unchanged` 对 definition/nodes/edges/baseline 深比较；`applying one preview twice adds only once`。真实Axios wire测试继承现有request认证策略，不引入自动执行或跨语言hash比较。
- [x] **Step 2: 写真实 VueFlow 流程 RED 用例。** 多选/框选/drag 与配置焦点独立，END不加入，选择不dirty；未同步非法表单/JSON/key draft/graphconflict禁复制，不相关后端semantic issue可复制；loop自动扩选preview、显式同名binding、缺binding无apply、clipboard拒绝手动复制、缺位置fallback/整体相对平移/附加布局保留、失败/取消不改草稿。
- [x] **Step 3: 运行 RED。** `npm test -- tests/workflow/v2-snippet.spec.ts tests/composables/use-workflow-snippet.spec.ts tests/components/workflow-snippet-dialog.spec.ts tests/views/workflow-snippet-real-flow.spec.ts --maxWorkers=2`；期望新模块/交互断言 FAIL，保存证据。
- [x] **Step 4: 实现 DTO/API/composable。** 所有HTTP走统一 request.ts，复用其只读认证策略；用 generation+raw snapshot 与 abort/失效处理保护旧success/error，bindings每次显式确认，close清空内存，无browserstorage/URL/serverhistory；剪贴板仅明确用户动作。
- [x] **Step 5: 实现 Designer 原子 patch 与真实 Canvas/dialog 接线。** 在隔离 next 中追加节点/边/layout，先完整投影再一起赋值四份状态；更新revision/catalog失效/dirty，oldglobal/entry/status/version不覆盖。按viewport anchor整体平移，缺位置用旧投影；保留run/debug状态及已有编辑锁，应用只消费当前预览一次。
- [x] **Step 6: 运行 GREEN 和每卡前后端门禁。** 上述focused PASS；`npm test -- --maxWorkers=2`、`./node_modules/.bin/vue-tsc -b --force`、`npm run build`；根目录后端全量 unit/lint/typecheck。无现有前端 lint script，不虚报此门禁；归档变更可执行行覆盖率。
- [x] **Step 7: 独立 SPEC/QUALITY 闭环后显式提交。** `git commit -m "feat(web): add workflow snippet copy and paste"`。

### Task 6: TC-P6-03-06 产品链、实库隔离、最终审查与收口

**Files:** Create `tests/integration/workflow/p6_snippet_pg_fixtures.py`、`test_snippet_pg_contract.py`、`test_snippet_product_paths.py`、`tests/unit/workflow/test_snippet_performance.py`；Create `agent-web/tests/fixtures/workflow-snippet.json`（后端实际生成）、`tests/views/workflow-snippet-cross-path.spec.ts`（agent-web/）；Create `evidence/p6-03/verification-report.md`、`p6-03-acceptance.md`、持久 reviews/controller 记录；Modify 本计划/spec/CONTRACT状态/README/p6-progress/原P6候选的准确当前状态。

**Interfaces:** Consumes全部产品接口；fixture独立定义 `SnippetDatabase(engine: Engine, schema: str, statements: list[tuple[str,str]])` 与 `snippet_database` pytest fixture，仅本轮schema。可复用 `p6_debug_pg_fixtures.retained_identity()`/`public_digests(engine)` 两个只读guard函数，不使用其前阶段schema/fixture和 legacy pg_engine。Produces backend actual ASGI golden、前端actualAxios/mounted消费及七维报告；golden不得手工伪造为后端产物。

- [x] **Step 1: 写三条失败产品链与 frontend golden 消费用例。** 普通/完整loop/钉选子task 各走实际选择→export→bindings→prepare→原子应用→手动接线/入口→正式validate→正式task执行；最终使用fake LLM/HTTP/tools、真实离线SDK tracing，断言原引用/默认/pin与业务结果及审计关联。`test_actual_http_wire_preserves_absence_through_frontend` 对完整信封/声明存在性不归一化；固定ID样例，golden仅必要非确定字段可清洗并记录规则。
- [x] **Step 2: 写隔离 PG readonly 与 snapshot 反例。** 成功/缺绑定/拒绝/异常/并发 export/prepare 前后七表及涉及资产count/content digest不变，SQL只记录verb/table不写参数或行。caller pending/new/dirty和transaction保持；第二连接在第一次读取后commit新版本，reader整次只读一致snapshot，下次请求可见新提交；原pin不升级、删pin必要事实503/422按原因，正式保存重验。public retained表前后只读hash一致。
- [x] **Step 3: 运行 RED 并记录。** 专属guard后 `P6_ALLOW_PG=1 uv run pytest tests/integration/workflow/test_snippet_pg_contract.py tests/integration/workflow/test_snippet_product_paths.py -m integration -v`，frontend `npm test -- tests/views/workflow-snippet-cross-path.spec.ts --maxWorkers=2`；期望未满足联测行为 FAIL，环境不可用/错误fixture不得当作有效RED。正式执行产生的审计仅本轮schema，单独分段，不能污染前面零写入证明。
- [x] **Step 4: 修复实际跨层缺陷并生成 backend golden，GREEN 全链。** 回到所属任务测试和产品单元修正，不删验收断言、手工结果或扩大scope；每次新变更重跑相关门禁，持久保存原始失败及源码。
- [x] **Step 5: 完成规模/限额与性能证据。** `test_snippet_performance.py` 固定普通/loop/大量独立路径样例，request/response/node/edge/depth限额±1、子闭包累计超限、单次与并发prepare/重复粘贴。记录样例规模/运行次数/时间/可观测资源与拒绝时机，目录一次收集、不为每依赖复制图；不使用脆弱绝对计时阈值冒充生产SLO/RSS保证。
- [x] **Step 6: 对最终候选完成一次整段独立代码复核。** 覆盖全部diff、接口/依赖/正式回归与五项Review Focus；保留原评审/修复/裁决，按执行器规则只做必要限定修复复核。重要问题未关闭不声称完成，Minor/已有P6-02限制具体披露。
- [x] **Step 7: 同一最终源码快照运行七维验收。** 后端全量 `P6_ALLOW_PG=0 uv run pytest -m unit`、`make lint`、`make typecheck`、`uv run python -m compileall -q app`；前端全量Vitest/强制type/build；上述真实PG/golden链/适用受影响集成和性能。检查旧公共签名/数据类/Phase/异常与依赖AST，原rewrite helper及PUT/publish/tasks/chat/SSE/debug/catalog/画布editing/progress回归。前后端coverage分别算本轮baseline→最终snapshot新增/改动可执行行，总体和每个非零变更文件均≥80%，报告分母/未覆盖行，不能拿历史coverage代替。
- [x] **Step 8: 主代理按 rdp-verification 整理验收与文档收口。** 报告逐项TC/七维/实际限制和源码/命令指纹；spec六项DoD只按实际证据勾选，CONTRACT仅更新实际EXP/状态，不改冻结语义。同步导航/进度/原P6候选，核对所有持久证据可读后才清本轮临时workspace；既有容器/public数据/前阶段证据保留。
- [x] **Step 9: 显式提交验收与收口文件。** `git commit -m "test(workflow): verify snippet product contract"`（测试/必要修复），`git commit -m "docs(workflow): close snippet acceptance"`（实际通过后的文档）；每次检查staged diff，无push/merge/deploy/reset。

**实际结果注记（2026-10-10）**：Step1/2所需三链、反例及只读/快照实库均已执行；Step3勾选仅代表执行并归档，原产品RED仍为 **NOT_OBTAINED**（现有行为通过），不代表预期FAIL发生。Step4原推测产品修复 **N/A**；观察器重要缺陷和最终作用域I1均另有真实RED、最小修复/GREEN及独立限定复核。Step5固定批次观测不代表SLO/RSS；Step6恰为一次整段/一次最终限定复核；Step7采纳final-source-2九条同源实际结果。见[报告](../../changelog/workflow-reimp/evidence/p6-03/verification-report.md)，原裁决及错误成本不变。

## 主代理计划自查与审批交接

2026-10-08，主代理本人自查，不派发子代理：spec §1/4→Task2/3，§2/3/6→Task1/4，§5→Task5，§7→Task0及六卡，§8→Task6，§9→本审批边界。五项 Review Focus 均有具名用例；跨任务纯类型/adapter/result/API/composable接口统一，host DTO不反向进入引擎。最危险的 caller transaction/snapshot 已落实独立连接读视图；空目标仍组件解析后组装；既有helper/M7不被本轮偷改。计划明确实际请求/信封边界和真实PG所有权，不通过泛化filter/旧fixture伪造证明。

本文件已按实际提交 `effdf1b7` 获用户批准（2026-10-08）。保留既有“当前分支、逐任务子代理实施和独立复核”选择，不重复询问。现从 Task 0 离线EXP开始；CLOSED 后才派 Task 1 产品实施。此前计划批准前仅文档检查与提交；本次批准后允许按顺序执行，不提前越过EXP门禁。

2026-10-09 TC-P6-03-05 收口：前端源码 `863529ed`；两席初审发现解析异常丢失请求上下文的 I1，经真实 RED（16FAIL/67PASS）修复和两席限定复审关闭，无新增 Critical/Important。最终 137 专项、1108 前端全量、3950 后端 unit（442 deselected、4 条既有告警）、强制前端类型/构建和后端 lint/typecheck 同源通过，修复产品行6/6、累计321/323（99.38%）；1421个提交文件与复核字节一致。见[Task5收口](../../changelog/workflow-reimp/evidence/p6-03/controller/task-5-closure.md)。原 Minor 证据缺口和浏览器数值限制保留到最终复核；额外全原始证据空白检查 FAIL 与当前14源码检查 PASS 分开记录。真实PG、后端生成golden、完整产品链/性能和整体七维验收继续待完成，进入Task6。

2026-10-10 TC-P6-03-06 技术收口：产品链/观察器测试提交 `dd88d088`，最终作用域修复 `2334c51b`；原 Task6 产品 RED NOT_OBTAINED、推测产品修复 N/A，观察器与最终 I1 有各自真实 RED/GREEN，未制造失败。一次整段最终审查与唯一限定复核闭环，I1 ADDRESSED、SPEC PASS/QUALITY APPROVED，8项非阻塞Minor保留。final-source-2九门禁同源通过：3986后端unit、1124前端、16native；变更产品执行行BE1317/1367（96.34%）、FE358/359（99.72%），19文件各自≥80%。1515冻结候选及1525修复提交blob字节经主控独立核对；613输入冻结快照身份不变。详见[七维报告](../../changelog/workflow-reimp/evidence/p6-03/verification-report.md)和[交接](../../changelog/workflow-reimp/p6-03-acceptance.md)。文档候选8份/265本地链接及21冻结Python块核对通过；5462份本轮workspace文件已逐字节持久归档并仅清理本计划目录；P6-02既有Minor及P7/P8保持独立边界。

Step8已完成七维报告、文档核对和本计划5462文件逐字节归档/清理；Step9测试/修复已提交dd88d088及2334c51b，本计划与验收记录随本次本地文档提交一起交付，实际提交和blob核对见提交后的root receipt。保持当前分支，不集成到其他分支。
