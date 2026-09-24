# Spec-P4 · subworkflow 契约化：映射校验 / 禁 inherit_input / 版本钉选 / 依赖表

> 阶段：P4
> 前置依赖：spec-p1+P2 合并里程碑（kind / workflow_version 快照表 / 统一值语法 / validation.check_refs）
> 上游文档：[analysis-05 §1.d §1.e](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 状态：随 CONTRACT v2.3.0 / Fix-01 对齐组合边界（2026-09-24）；P4 完整功能仍待交付。

## 1. 阶段目标

1. subworkflow 节点改为**契约映射**：`inputs_mapping`（父 Ref → 子 inputs 字段），
   保存期按子流契约做存在性/类型校验；删除 `inherit_input` 全量透传。
2. 父节点可见的子结果**仅子流 outputs 契约字段**，不回传整个内层 state。
3. **版本钉选**：节点配置引用 `(workflow_id, version)`，运行解析到该版本快照
   （不可变），父流后续编辑不受子流草稿影响。
4. 新增静态依赖表 `workflow_reference`：保存时重算，删除/下线被引用流时阻断并列出
   影响面；环检测与深度限制从运行期**前移到保存期**（运行期双检保留）。
5. 嵌套规则强制：**task 禁止嵌套 chat**（父 chat/task → 子 task 均可）。

**Fix-01 边界**：禁止的是同一工作流图中 loop 直接套 loop；允许 loop→task 子流→子流自身
loop。父子池、游标、执行预算独立，父 overlay 不得隐式传入子流；只经 inputs_mapping
显式传值（包括父 sys.iteration_item）。Fix-01 只锁接口兼容和隔离替身，不宣称 P4 的
版本 pin、kind/depth/cycle、映射、依赖表或被引用删除拦截已完成。
tracked `tests/fixtures/workflow/fix01/task_parent_loop.yaml` 与 `task_child_loop.yaml`
通过真实编译器 + 既有 runner 端口的四种串并组合验证；证据见 [Fix-01 验收记录](fix-01-acceptance.md)。
正常删除保留版本/运行历史，重建同 ID 按历史 max+1；本次 reset 的旧显式 pin 必须阻断
apply，不能静默改绑，见 CONTRACT §4.17 / spec-fix-01 §11。

## 2. 范围外

- 发布门禁"父流发布时依赖必须已发布"（P5 的状态机职责；本阶段校验依赖存在 + 类型合法）
- subworkflow 结果流式透传（P6）

## 3. 冻结契约

```python
# app/workflow/nodes/subworkflow_node.py（v2 配置）

class SubWorkflowNodeConfig(BaseModel):
    workflow_id: str
    version: int | None = None      # None => 解析为该流当前最新快照（保存时固化）
    inputs_mapping: dict[str, Any]  # 子 inputs key -> 值（spec-p2 §3.2 统一值语法：
                                    # {ref:[...]} / 模板字符串 / YAML 字面量，无 Const 类型）
    timeout: int = 600

class WorkflowRuleError(WorkflowEngineError): ...
# 基类为 v1 已上线的 WorkflowEngineError（AD-V2-18；原文 WorkflowError 为笔误）
# validate_inputs_mapping 返回 list[str] 维持不变：规则级错误清单，
# 不与 validation.py 的 ValidationIssue 混用（CONTRACT v2 §11.3）

# app/workflow/rules.py（新文件，纯函数规则集）

MAX_DEPTH = 3   # 默认值；深度是程序级配置，由宿主从全局配置（app/core/config，
                # 如 WORKFLOW_SUBWORKFLOW_MAX_DEPTH）读取后经参数传入 check_depth，
                # 引擎不自读配置（CONTRACT v2 §4.14；不在 DSL / 节点 config 暴露）

def check_nesting_kind(parent_kind: str, child_kind: str) -> None:
    """child_kind == 'chat' 时 raise WorkflowRuleError（任何父类型都禁止嵌 chat）。
    命名与签名冻结于 CONTRACT v2 §4.14（本 spec 早期 check_nesting 为旧名）。"""

def check_cycle(references: dict[str, set[str]]) -> list[str]:
    """返回形成环的 workflow_id 清单（保存期调用）。"""

def check_depth(references: dict[str, set[str]], max_depth: int) -> list[str]:
    """返回超深链路描述清单。"""

def validate_inputs_mapping(mapping: dict[str, Any],
                            child_inputs: list[FieldDef]) -> list[str]:
    """按子流 inputs 契约校验：缺失必填、多余键、类型不兼容。
    值内的引用经 spec-p2 §3.2 的 extract_ref_paths 收集后走
    validation.check_refs 同一套规则。"""

# app/workflow/store 侧（宿主）
# workflow_reference(workflow_id, referenced_id, referenced_version, node_key)
def rebuild_references(workflow_id: str) -> None: ...
def assert_deletable(workflow_id: str) -> list[str]:   # 被引用则返回影响面清单
```

## 4. 数据模型变更（Alembic migration）

```
新表 workflow_reference：
  id                 PK autoincrement
  workflow_id        VARCHAR(64) NOT NULL 索引   -- 父流
  referenced_id      VARCHAR(64) NOT NULL        -- 子流
  referenced_version INT NOT NULL
  node_key           VARCHAR(128) NOT NULL
  UNIQUE (workflow_id, referenced_id, node_key)
```

保存流程变更：PUT 成功后调用 `rebuild_references(workflow_id)` 全量重算该父流的
引用行；`DELETE /workflows/{id}` 前调用 `assert_deletable`，非空则 409 + 影响面。

## 5. 任务卡（TC）

### TC-P4-01 嵌套规则与环/深度前移
- RED：`tests/unit/workflow/test_rules.py`
  - parent=task child=chat → WorkflowRuleError；parent=chat child=task → 通过；
    parent=task child=task → 通过
  - a→b→a 环被 check_cycle 检出
  - 深度链 a→b→c→d（>3）被 check_depth 检出
- GREEN：实现 rules.py 纯函数
- REFACTOR：registry 运行期守卫改为调用同一套 rules（单一事实源）

### TC-P4-02 inputs_mapping 保存期校验
- RED：`tests/unit/workflow/test_subworkflow_validation.py`
  - 子流 inputs 契约含 `alert_ids: List[str] required`：
    - mapping 缺 alert_ids → 保存 422
    - mapping 含子流未声明键 → 422
    - mapping 值 ref 指向 list 类型字段 → 通过；指向 str → 422
  - 被引用流不存在 → 422；存在但未有任何快照 → 422
- GREEN：PUT 校验链接入（api 层编排：load 子流快照 → validate_inputs_mapping）

### TC-P4-03 运行期契约执行
- RED：`tests/unit/workflow/nodes/test_subworkflow_node.py`
  - 子流只收到 `{input: {mapping 解析值}}` + `sys`（含 parent_run_id/parent_node_key）
  - **外层 messages / 其他节点 outputs 不出现在子流 VarPool**（inherit_input 删除
    的回归断言）
  - 子流 outputs 契约之外的字段不回传父节点
  - 子流执行失败 → 父流该节点 status=failed，error 透传
  - **loop body 内嵌子流**（spec-p2 §5）：inputs_mapping 允许引用
    `sys.iteration_item`（每轮迭代注入的只读位）；并行实例下每轮映射值互不串写
  - 父 loop→task 子流→子 task loop：两层游标、池、预算独立；子流不继承父 overlay，
    显式 mapping 值以隔离副本传入，子流自身迭代不污染父轮次
- GREEN：subworkflow_node v2 改造（复用 registry._run_nested，注入 RunContext）

### TC-P4-04 版本钉选
- RED：`tests/unit/workflow/test_version_pinning.py`
  - 节点 version=3 → 运行时加载 workflow_version 快照 3 的 body 编译执行
  - 子流 PUT 产生 version=4 后，父流运行仍用 version=3 快照
  - version=None 保存时：解析当时最新快照并把数字固化进定义（保存期校验
    记 warning `subworkflow_version_pinned`；迁移器已删除，无迁移报告环节）
- GREEN：registry 按 (id, version) 解析编译产物（缓存 key 加版本）

### TC-P4-05 inherit_input 排除断言（迁移器已删除）
- RED：`tests/unit/workflow/test_dsl.py` 增用例
  - DSL 无 `inherit_input` 字段（组件级 `extra="forbid"` 在解析期即拦截），
    无需迁移期兼容：含 `inherit_input: true` 的 YAML → 解析期 ValidationError
  - 存量 v1 定义（`inherit_input` / `input_map`）**不迁移**（2026-09-21 裁决：
    迁移器已删除）——须按新 DSL 手工改写为显式 inputs_mapping
    （值按 spec-p2 §3.2 统一值语法：`{node}_result.x` → `{ref: [nodes, node, outputs, x]}`）
- GREEN：无新码（DSL 现状已满足；本卡为防回归断言 + 改写指引文案）

### TC-P4-06 workflow_reference 表与删除拦截
- RED：`tests/integration/workflow/test_workflow_reference.py`
  - 保存父流后引用行与节点配置一致；删除父流级联删引用行
  - DELETE 被引用的子流 → 409，body 含 `{referenced_by: [{workflow_id, node_key}]}`
  - 子流快照被新版本替换不影响既有引用行（钉的是保存时的版本号）
- GREEN：store 扩展 + api DELETE 拦截

## 6. DoD

- [ ] 上述测试全绿；DSL 无 `inherit_input` 字段（组件级 `extra="forbid"` 在解析期
      即拦截，无需迁移期兼容——迁移器已删除）
- [ ] 一次父→子执行：父节点 workflow_node_runs.sub_run_id 指向子 run（与 P3 联测）
- [ ] 环 / 深度 / 禁嵌 chat 三项规则在保存期即可报错（构造非法 YAML 无法 PUT）
- [ ] `make lint && make typecheck`；新增代码覆盖率 ≥ 80%

## 7. 验收命令

```bash
uv run pytest -m unit tests/unit/workflow
uv run pytest -m integration tests/integration/workflow
make lint && make typecheck
```

## 8. 前端对接契约预告

- subworkflow 节点表单：从"手填 workflow_id + input_map"改为
  「选择流（列表只显示 kind=task）+ 选择版本 + 字段映射表格」
- 映射表格左列来自子流 inputs 契约（GET 子流详情），右列用 P2 的变量选择器
- 删除工作流时 409 响应展示影响面列表

## 9. 风险

- 版本快照在 P1 只是"PUT 即快照"，尚无发布语义：钉选可能钉到未验证的草稿版本；
  P5 发布门禁合入后，规则升级为"父流发布时子依赖必须为 published 版本"
  （本阶段先在 API 文档中注明该限制）
- sdn 样例不含 subworkflow；DSL 无 `inherit_input` 字段（组件级 `extra="forbid"`
  在解析期即拦截），无需迁移期兼容（迁移器已删除，存量 v1 流不迁移，
  须手工改写为显式 inputs_mapping）
