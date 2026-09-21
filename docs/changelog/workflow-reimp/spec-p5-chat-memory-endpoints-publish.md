# Spec-P5 · chat 记忆开关 + task/chat 端点分流 + 发布与版本

> 阶段：P5
> 前置依赖：spec-p1+P2 合并里程碑（kind/features/版本快照表）、spec-p3（session_id 审计列）
> 上游文档：[analysis-05 §1.c §1.g §4.4-4.6](2026-09-20-analysis-05-issues-and-backend-redesign.md)
> 状态：已冻结（随 CONTRACT v2.1.0，2026-09-21；内容较 v2.0.0 零变更）

## 1. 阶段目标

1. **task 一次性语义收口**：新增 `POST /workflows/{id}/tasks` 端点——body 即
   inputs 对象，按契约校验（422 字段级错误），返回 `{outputs, run_id}`；
   无 session、无历史、无记忆。
2. **chat 会话语义收口**：chat 工作流只经 AgentApp 会话发消息接口运行；
   旧 `POST /workflows/{id}/execute` 按 kind 分流，kind=chat 返回 409 +
   引导信息（deprecated 一个周期后移除）。
3. **features.memory 显式开关**（chat 专属）：
   - `enabled=false`：每轮只带当前 query（会话记录仍留档但不进入工作流上下文）
   - `enabled=true` + `window=N`：chatflow 包装层按窗口裁剪历史注入
   - `strategy=full`：维持现状全量重放
4. **chat Answer 出口定义**：废弃"猜末尾 AIMessage"（chatflow_graph.py extract_reply），
   改为显式 answer 约定。
5. **draft/published 状态机**：PUT 只改 draft；`POST /workflows/{id}/publish`
   生成新版本快照并置 published；发布门禁校验（outputs 完整、引用合法且已发布、
   禁嵌 chat）。
6. task 强制 outputs 契约校验：结束 run 的 output 必须符合 outputs 声明。

## 2. 范围外

- SSE 流式（P6）
- 节点级 memory 开关（第一版放包装层，见 §9 决策）
- 前端执行对话框改造（下阶段）

## 3. 冻结契约

```python
# app/workflow/outputs_contract.py（新文件；FieldError 冻结于 CONTRACT v2 §4.15）

class FieldError(BaseModel):
    field: str
    message: str
    code: str = "FIELD_INVALID"

def validate_inputs(defn: WorkflowDefinitionV2, payload: dict) -> list[FieldError]:
    """task 执行前入参契约校验（key/type/required/default 填充）。"""

def validate_outputs(defn: WorkflowDefinitionV2, output: dict) -> list[FieldError]:
    """task 结束出参契约校验；缺失/多余/类型不符均报错。"""

def extract_answer(defn: WorkflowDefinitionV2, pool_snapshot: dict) -> str:
    """chat 回复出口（按优先级）：
    1. 定义了 outputs 契约含 answer 字段 -> 取 output.answer
    2. LLM/react 节点配置 is_answer: true（可多个时取最后一个执行者）-> 该节点 response
    3. 兜底：output.answer 不存在且无标记 -> ValueError（保存期已拦截，运行期兜底）
    """

# app/workflow/api.py（端点变更）

# POST /workflows/{id}/tasks        body = inputs 对象
#   200: {outputs: {...}, run_id, workflow_version, duration_ms}
#   422: {detail: [{field, message}]}         # 契约校验失败
#   409: kind=chat 时 {"message": "chat workflow must run via agent session"}

# POST /workflows/{id}/publish      无 body（或 {comment})
#   200: {version, published_at}
#   422: 门禁失败清单
# GET  /workflows/{id}/versions     版本列表（P1 快照表的读端点）
```

## 4. 任务卡（TC）

### TC-P5-01 task 端点与契约校验
- RED：`tests/unit/api/v1/test_workflow_tasks.py`
  - 合法 inputs → 200，outputs 字段与契约一致
  - 缺 required 字段 / 类型错 / 多余键 → 422 字段级错误
  - outputs 校验失败（工作流产出缺字段）→ run 落库 status=failed + 明确错误
  - kind=chat 调 /tasks → 409
- GREEN：端点 + validate_inputs/validate_outputs 接入 registry 执行链

### TC-P5-02 execute 端点分流与废弃
- RED：`tests/unit/api/v1/test_workflow_execute_split.py`
  - kind=task 的旧 execute → 内部转发 /tasks 逻辑，响应加
    `Deprecation: version="workflow.execute"` header
  - kind=chat 的旧 execute → 409 + 引导信息
- GREEN：路由改造；api.py:429-431 的 `{"input": {...}}` 特判删除

### TC-P5-03 memory 开关
- RED：`tests/unit/services/agents/test_chatflow_memory.py`
  - enabled=false：包装层不把历史写入 `sys.history`（工作流侧引用为空列表）
  - enabled=true window=6：`sys.history` 为裁剪后最近 6 条；`sys.history_text`
    为渲染好的可读文本（供 prompt 模板显式引用）
  - strategy=full：全量（现状行为回归）
  - **显式引用断言**：llm 节点 prompt 未写 `${sys.history_text}` → 即使
    memory.enabled=true，该节点的 messages 也不含历史（无隐式合并，对齐 spec-p2 §3.5）
  - 会话记录在 AgentApp session 体系照常留档（enabled=false 不影响留档断言）
- GREEN：chatflow_graph 按 features.memory 裁剪并注入 `sys.history*` 只读位
  （配置随版本快照，run 用 definition_snapshot 中的配置而非实时定义）

### TC-P5-04 Answer 出口
- RED：`tests/unit/services/agents/test_chatflow_answer.py`
  - outputs 契约含 answer → extract_answer 取 output.answer
  - LLM 节点 is_answer: true → 取该节点 response（多标记取最后执行者）
  - 两者都无 → 保存期（PUT）即 422，错误文案给出两种修复方式
- GREEN：extract_answer 实现；chatflow_graph 的 extract_reply 猜测逻辑删除；
  PUT 校验链加「chat 必须定义 answer 出口」规则

### TC-P5-05 发布状态机
- RED：`tests/unit/api/v1/test_workflow_publish.py`
  - publish 生成新版本快照，status=published，version 自增；重复 publish 幂等
    （无变更时报错或返回当前版本——选定：返回当前版本 + no_change: true）
  - publish 门禁：outputs 契约不完整 / 引用未发布流 / 嵌套 chat → 422 清单
  - PUT published 流 → 只更新 draft（published 快照不可变断言：重跑旧 run
    仍用旧快照）
- GREEN：publish 端点 + 门禁（复用 validation.check_publish_gate、P4 rules）

### TC-P5-06 task 无记忆断言
- RED：`tests/integration/workflow/test_task_no_memory.py`
  - 同一 task 连续两次执行，第二次的 VarPool 快照不包含第一次的任何节点输出
    （inputs 相同则 outputs 确定性——纯函数语义）
- GREEN：无需新码（防回归测试；若失败说明引擎有隐藏跨 run 状态）

### TC-P5-07 版本列表端点
- RED：GET /workflows/{id}/versions 返回快照列表（version/kind/created_at/comment），
  按 version 倒序；分页
- GREEN：读端点（P1 快照表）

## 5. DoD

- [ ] task/chat 两类流在 API 层完全分流；旧 execute 端点带 deprecation 标记可用
- [ ] chat 记忆三种配置行为有测试覆盖；配置随 definition_snapshot 生效
- [ ] publish 后旧版本 run 重放/查看不受后续编辑影响
- [ ] `make lint && make typecheck`；新增代码覆盖率 ≥ 80%
- [ ] chat 流必须定义 answer 出口，否则无法保存（前端可提前提示）

## 6. 验收命令

```bash
uv run pytest -m unit tests/unit/api/v1/test_workflow_tasks.py \
  tests/unit/api/v1/test_workflow_publish.py tests/unit/services/agents/test_chatflow_memory.py
uv run pytest -m integration tests/integration/workflow
make lint && make typecheck
```

## 7. 前端对接契约预告

- 执行对话框按 `kind` 切换：task → inputs 契约渲染的表单（复用
  ExecuteInputFields，数据源从 state_schema 换为 inputs）+ POST /tasks；
  chat → 跳转 AgentApp 会话
- 版本管理 UI：versions 列表 + publish 按钮 + 门禁错误清单展示
- chat 设置面板：memory 开关 + 窗口数值输入

## 8. 依赖与顺序

- 依赖 P1（kind/features/快照表）与 P3（session_id 审计）；与 P4 的关系：
  P4 钉版本可用"最新快照"，P5 合入后门禁升级为"必须 published"（P4 §9 注明）

## 9. 关键决策记录（来自 analysis-05 §4）

- **记忆放置层**：第一版放 chatflow 包装层（改动小、与 AgentApp 会话体系一致）；
  节点级 memory toggle 延后评估
- **chat 历史暴露**：包装层裁剪后以只读位 `sys.history` / `sys.history_text` 暴露，
  llm 节点须在 `inputs.user_prompt` 模板中显式 `${sys.history_text}` 引用才生效
  （无任何隐式合并，对齐 spec-p2 值语法与 prompt 显式化决策）
- **publish 幂等语义**：无变更 publish 返回当前版本 + `no_change: true`（不新建快照）
- **chat 当裸 task 调用**：旧 execute 对 chat 直接 409，不做兼容转发
