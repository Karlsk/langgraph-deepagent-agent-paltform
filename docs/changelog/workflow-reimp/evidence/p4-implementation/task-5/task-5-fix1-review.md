# Task 5 fix1 限定独立复核

范围：仅复核 `task-5-review.md` 的 Important I1，以及 `882882587a0b9a4c9391ad1822b5d7bf7e59eb35..154c662282256a92e53daa89c51c317e569fd2f3` 三文件修复差异可能引入的新破坏；不重新全审未改模块。审查时 HEAD 为 `154c662282256a92e53daa89c51c317e569fd2f3`。未修改生产或测试源码。

## Finding

- **I1 — ADDRESSED。** `app/workflow/registry.py:446-471` 将原有失败结果处理、完成日志及三键 envelope 的完整构造都留在同一个 `_deadline_scope` 中。Python 先求值 `return` 字典（包括选定输出字段的 `deepcopy`），再退出 context manager；`rules.py:27-31` 在退出时执行 `_check_deadline()`，并在 `finally` 复位 ContextVar token。复制阶段跨越期限会抛出既有 `NestedWorkflowError`，不能把 envelope 交给父节点作为成功结果。这符合 CONTRACT-v2 v2.5.0 §4.11 与 spec-p4 §4.4 的子流返回边界和超期输出要求。
- **新问题：无 Critical / Important / Minor。** 本轮生产差异只调整上述语句的 scope；未改变公开签名、envelope 形状、审计状态或子 run 结果。新增 unit 和 PG 用可控时钟在 envelope 字段复制时到期；断言父 run / `call_child` 失败、父输出为空、后继业务未执行、token 复位，同时已按时真实完成的 child run / `emit` 仍为成功，PG 还核对父子 run 与 `sub_run_id` 关联。未见子审计的事后改写。

## 证据与边界

- 阅读了 task-5 brief、global constraints、原 I1 审查、fix1 实施报告、修复 diff、相关源码及契约条款。`git diff 8828825..154c662 --check` 通过。
- 实施者 RED 日志显示修复前 unit 和 PG 回归各 1 failed，实际父结果为 success；GREEN 日志显示 focused 38 passed（资源 warning 严格升格）、PG 30 passed、全 unit 2834 passed / 361 deselected / 361 warnings，lint 和 typecheck 通过，修复差异可执行语句覆盖 5/5。以上大套件结果是核对日志，不是本审查重跑。
- 本审查在当前 HEAD 独立执行 `uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py -k envelope -q --tb=short`，结果 **1 passed / 23 deselected**。未连接 PG、未读取或打印数据库凭据。
- 范围外观察：全 unit 日志仍有 361 条 warnings；未逐条归因，也不把 focused 严格警告通过解释为项目整体无资源警告。审查期间 `docs/changelog/workflow-reimp/evidence/p4-implementation/README.md` 有其他在途修改且 Task 5 归档未跟踪，均未触碰。

**Spec compliance：PASS（本次 I1 限定范围）。Code quality：PASS（本次修复差异）。** I1 已修复，无本轮新增 finding。
