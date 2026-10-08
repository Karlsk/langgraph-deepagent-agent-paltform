## Task 7: 实库/前后端产品链、最终复核与七维收口（TC-P6-02-07）

**Files:** Create `tests/integration/workflow/{p6_debug_pg_fixtures.py,test_p6_node_debug_product_chain.py}`、`agent-web/tests/fixtures/workflow-node-debug.json`、`agent-web/tests/views/workflow-p6-node-debug-cross-path.spec.ts`、`docs/changelog/workflow-reimp/evidence/p6-02/verification-report.md`；更新spec/设计/本计划/进度/候选清单/README/CONTRACT状态，仅按实际证据关闭。

**Interfaces:** 后端真实路由响应生成固定JSON fixture，不由frontend手写未来response；mounted前端使用同一fixture。每TC映射实际实现/测试/复核/command/hash，源码基准为本轮产品commit。实库spy/SQLproof与全局registry前后快照证明调试无写入；正式task/chat仍照常落审计。

- [ ] **Step 1: 建立非破坏性实库样例。** 先核验DB/容器/live revision，测试专属schema或事务内唯一ID样例；不得请求旧pg_engine清表fixture。记录基线定义/version/reference/audit/chat/checkpoint及SQL DML捕获，debug阶段用只读连接并监视绕路DbRunRecorder/缓存/镜像调用。覆盖prepare成功/失败、execute成功/失败/timeout/断线、pin新PUT对照和root拒绝；只清本轮样例，保留既有数据。

  `test_debug_route_writes_no_workflow_tables` 以隔离样例 client 调实际路由；捕获器只保存SQL动词/表名，禁止保存参数或原SQL含值：
  ```python
  assert response.status_code == 200
  assert response.json()["data"]["status"] == "success"
  assert workflow_table_digests_after == workflow_table_digests_before
  assert captured_workflow_dml == []
  assert formal_registry_snapshot_after == formal_registry_snapshot_before
  ```
- [ ] **Step 2: 产品链发现缺口则TDD修复。** `P6_ALLOW_PG=1 bash /private/tmp/p6-02-env.sh uv run pytest -m integration tests/integration/workflow/test_p6_node_debug_product_chain.py -q`；实际正式node/child graph+fake模型/tools/离线SDK、两重叠根、serial/parallel childloop/fanout/body、capacity/SSRF/sandbox；新增缺口先RED，再限定修复。实库不仅查询零row，还证明无写端口/SQL旁路。
- [ ] **Step 3: 前后端契约联测及同快照回归。** 从后端fixture生成测试写出当前成功/失败/incomplete结果，经mounted node panel执行同原草稿；运行cross-path及前端全量/type/build。后端完整unit/compile/lint/typecheck、冻结公共接口/依赖AST门禁及workflow相关integration。共享validation/topology/registry改动要求完整相应旧回归；实库broad运行前确认所有fixture不会清public，否则先隔离。未能安全运行的必需检查为NOT_RUN，不能凭新用例数量关闭。
- [ ] **Step 4: 覆盖率与性能证据。** backend：`P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run pytest -m unit --cov=app --cov-report=json:/private/tmp/p6-02-unit-coverage.json -q`；PG追加使用独立coverage文件不覆盖unit。frontend：`npm test -- --maxWorkers=2 --coverage --coverage.reporter=json --coverage.reporter=text`。按diff新增可执行行报告≥80%、文件/未覆盖行/分母/源码hash，同时报告整体，禁止用全repo平均掩盖新代码。fake相同输入规模/并发、接纳节点与投影bytes对照，collector停止后计账不增长、worker结束释放；不声称生产model/SLO或硬内存上限。
- [ ] **Step 5: 整段独立复核与正式验收。** reviewer覆盖完整diff/原spec/五项Review Focus/冻结签名，重要问题按SDD限定修复和复核；保留每任务及整段review/rulings原文。**在清理执行器临时workspace前**持久保存raw命令/exit/EXP/source hashes/任务映射/裁决代价，主代理核对可读性，再将同一快照交rdp-verification七维验收。缺强制证据、重要缺陷或环境阻断不判PASS。
- [ ] **Step 6: 文档收口及提交。** 七维通过后同步spec实际DoD/进度/navigation/CONTRACT§13与报告，保留历史失败和环境限制，EXP仍仅可行性；P6-03/P7/P8不提前关闭。提交具体交付文件 `docs(workflow): close P6-02 debug acceptance`，然后才进入finishing-a-development-branch；继承不push/merge/deploy，保留当前分支交付。

## 任务映射、批准与自查

| 原任务 | 本计划 | 核心验收 | 当前状态 |
| --- | --- | --- | --- |
| EXP-P6-02 | Task 0 | 真实Runnable/SDK/thread/body/child/deadline/reset配方 | CLOSED，独立复核闭环 |
| TC-P6-02-01 | Task 1 | DTO/合法作用域/绑定/literal/默认与类型 | 已实施/独立复核，见 Task 1 收口记录 |
| TC-P6-02-02 | Task 2 | readonly装配/pin/hash/base/零隐藏写入 | 已实施/独立复核，见 Task 2 收口记录 |
| TC-P6-02-03 | Task 3 | 有界recorder/投影/真实身份/非JSON/容错 | 已实施/独立复核，见 Task 3 收口记录 |
| TC-P6-02-04 | Task 4 | 五节点/body/完整子task/安全/tracing/并发/期限 | 已实施/独立复核，见 Task 4 收口记录 |
| TC-P6-02-05 | Task 5 | 管理员API/bytes/状态/断线worker/释放 | 已实施/独立复核，见 Task 5 收口记录 |
| TC-P6-02-06 | Task 6 | 临时面板/代次/认证不重发/零storage | 未实施 |
| TC-P6-02-07 | Task 7 | 实库与mounted联测/强制门禁/coverage/独立复核/七维/收口 | 未实施 |

立项时主代理inline自查（历史记录）：spec各节映射到表中任务；内部类型生产/消费名称一致、HTTP细则仍单点引用；五项Review Focus均有归属测试，任务按依赖顺序且有独立拒绝/批准边界。scope与旧pg_engine清表、401重发、nonJSON/UTF-8、body身份、短child deadline风险已明确落实为验收，不靠“自行处理边界”推进。当时没有运行上述产品命令或关闭任何EXP/TC；当前完成状态以本表及后续Execution Gate为准。

**Execution Gate:** 用户于 2026-10-02 确认本计划，执行授权已生效；当前 Task 0 EXP 已关闭，Task 1–5 已完成实施及独立复核；[Task 5 收口](../../changelog/workflow-reimp/evidence/p6-02/controller/task-5-closure.md)记录源码、门禁及待最终复核的非阻塞 Minor，后续最终复核仍须处理。已选择的执行方法与当前分支继续有效，不重问偏好。计划批准后先Task 0门禁，再逐卡实施；遇到需改变冻结契约的实际反例，报告冲突并仅暂停受影响工作，不以工程自主判断替代用户批准。
