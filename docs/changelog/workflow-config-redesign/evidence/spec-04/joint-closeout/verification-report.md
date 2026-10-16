# Spec01–04 联合复验补修验收报告

日期：2026-10-16；结论：**PASS**。本次补修无未解决的 Critical / Major / Important / Minor。

用户在联合复验后要求“修复”。基准 `ec6a42a4`，本地 `workflow-reimp` 分支，不使用 worktree。适用原 Spec01–04、总设计、CONTRACT-v2 §4.19–4.22 和 AGENTS.md；产品未上线，仅保留当前契约。本报告补充此前各阶段验收，不改写历史执行日期或结果。

## 修复内容与裁决

1. 纠正 [Spec03 原报告](../../spec-03/final/verification-report.md)的 S03-18/19 对应关系：18 是请求/缓存身份与迟到响应，19 是参数必填/缺省展示、绑定保留与显式升级。原始测试结果不变，原 hash 与更正记录保存在该目录 evidence-manifest.json。
2. 删除 8 个已无产品入口的旧编辑链源模块及其 8 个专属测试/夹具文件。完整清单见 [deleted-paths.json](deleted-paths.json)。API 仅暴露现行 schema 2 DTO，节点 renderer 仅消费当前投影 `data.node`，删除仅旧链使用的 `nextNodeName`。HTTP 路径、请求体和后端生产实现未改。
3. 补充有效 API 行为，以及 worker 协议、限制拒绝、LLM 参数/schema/工具回退和超时取消测试。使用现有完整 PostgreSQL 集成套件补充真实存储覆盖，不编造 PG 分支或将合并覆盖冒充单元覆盖。

**Ruling：**清理已证实不可达的旧链，而非为未使用组件补测试。依据：当前路由只用 `useWorkflowDesignerV2`，删除闭包经引用检查与独立复核确认。成本：旧模块内部导出被移除；以全量类型/行为测试和当前完整 DTO 夹具验证现行消费者。未删除用户草稿、发布快照、pin、审计或聊天数据。

补测刻画已有正确行为，不为制造 RED 改坏产品。首轮 pytest 因保留参数名 `request` 收集失败（exit 2），改为 `payload` 后通过；这不是行为 RED。新增测试的 docstring 静态问题也已纠正。原失败日志原样保留。

## 七维验证

| 维度 | 状态 | 本次证据及边界 |
|---|---|---|
| 编译与静态 | PASS | compileall app/tests、make check、前端 type-check、生产 build 均 exit 0；pyright 零错误/警告。构建原有大 chunk 提示仍存在，不是失败 |
| 单元测试 | PASS | 后端 **4474 passed / 469 deselected / 332 warnings，220.82s**；前端 **1453 passed / 158 files，73.55s**；Python/Node 网络 guard 阻断真实 HTTP/TCP、LLM/工具调用 |
| 功能 | PASS | 当前有效编辑器、图往返/并发冲突、保存/撤销/重做、节点表单与引用全量回归通过；独占 PG 完整 workflow 集成 **402 passed / 2 warnings，136.05s**；新增专项后端139、前端47通过 |
| 当前接口契约 | PASS | **15** 个冻结函数签名 AST 逐项比对、**10** 组 DTO 字段通过；异常族和后端生产实现未改；API 新测试检查 wire 查询键、精确版本错误透传 |
| 覆盖率 | PASS | 后端 unit 总 **94.65%**，workflow 单独 **94.82%**；合并 PG 后总 **95.96%**。前端65个现存受影响模块全部≥80%，总行 **99.38%**，API/workflow 与 nodeCatalog 均100%。范围与逐行数据见 coverage 文件 |
| 依赖与既有功能回归 | PASS；历史格式门禁 N/A | 生产后端、依赖锁与配置相对已验收快照未变；完整 unit/PG/FE 与隔离 app.main 导入通过。产品未上线，不增设旧格式解释器、迁移或历史兼容门禁 |
| 性能冒烟 | PASS | 隔离 app.main 导入 **3.675s**，最慢 unit **3.62s**，未发生真实网络/业务 DB 连接；固定规模 snippet 性能观察保存在 unit-performance/。不据此宣称生产吞吐或延迟 SLO |

测试总数变化：前端基准1589，删除旧实现专属断言140，新增有效 API 断言4，得到1453；现行编辑器行为测试未删除。后端新增14项，4460→4474。独立限定复核另行复跑后端27、前端40，通过且无遗留，见 [review.md](review.md)。

### 低覆盖建议的实际闭环

| 模块 | 原 unit 行覆盖 | 本次 unit | 本次 PG | 实际合并 |
|---|---:|---:|---:|---:|
| sandbox_worker.py | 40.00% | **98.82%** | 未单列 | **98.82%** |
| services/llm/service.py | 73.91% | **90.43%** | 未单列 | **90.43%** |
| workflow/store.py | 72.13% | **72.13%** | **86.72%** | **91.31%** |

store 单元覆盖仍是72.13%；本模块的事务、版本、并发和落库行为由真实一次性 PG 执行覆盖，单 PG 已超过80%。合并使用 coverage 原生执行数据取行并集，没有求均值。unit 未覆盖的存储行和合并后剩余53行可从 unit/combined JSON 和日志复核；不是遗漏一个仍需补到80%的单元验收门槛。项目门槛按目标包计算，workflow unit 已94.82%。worker 仅剩 CLI 入口行254未覆盖；LLM service 剩余行见 combine 日志。

## 原任务与语义验收关联

| 原条目 | 实现/测试与状态 | 原始依据及本次证据 |
|---|---|---|
| Spec01 N01–N09、S01 各条 | PASS；当前描述、共同准入、参数与配置保真测试保留 | [阶段收口](../../spec-01/prelaunch-closeout/verification-report.md)；本次 unit、FE、contracts 日志 |
| Spec02 O01–O12、S02-01–16 | PASS；正式输出、writer/required、结构化LLM、精确 pin/debug/audit 实现未改 | [阶段报告及逐项映射](../../spec-02/final/verification-report.md)；本次 unit、完整 PG、FE 日志 |
| Spec03 F01–F09、S03-01–24 | PASS；表单/ref/template、子流契约及缓存/竞态测试保留；更正18/19归属 | [阶段报告及更正记录](../../spec-03/final/verification-report.md)；本次 unit/PG/FE；当前触点为 BoundValueField/StructuredValueEditor |
| Spec04 E01–E10、S04-01–24 | PASS；当前 coordinator/图编辑/历史/Loop/运行投影测试保留 | [当前语义映射](acceptance-matrix.json)、[阶段报告](../final/verification-report.md)、[S04-03补修](../conflict-fix/verification-report.md)；本次 FE/PG |
| S04-06 保存锁、完整规范响应 | PASS；当前 use-workflow-designer-v2、use-workflow-editor-history、workflow-designer-save | 本次 FE 日志；当前映射替换历史矩阵已删除的旧 designer 测试引用，历史矩阵不改写 |
| 本次覆盖补测与清理 | PASS；worker10、LLM4、API4新增；当前 Node renderer 测试夹具 | targeted/full 日志、源码指纹、独立复核；无下一步阻断项 |

**浏览器证据边界：**本次未启动浏览器。沿用 [Spec04 final](../final/verification-report.md) 十类真实浏览器正常路径的历史证据；后端生产实现与现行交互逻辑未改，renderer 的当前 `data.node` 分支保持同一渲染内容。当前完整 Vue Flow、画布、表单和 coordinator 测试本次重新执行。不能据此声称本次重新原生操作浏览器或 OS 输入法。相关源码变化/保留依据见 [evidence-reuse.json](evidence-reuse.json)；上轮 S04-03 补修仍有直接回归通过。

## 隔离资源、记录与清理

本次新建 tmpfs PostgreSQL `pml-spec04-final-pg-aa845c2b`，完整 ID、双标签和端点见 [pg-cleanup.json](pg-cleanup.json)。仅允许本任务 `127.0.0.1:15449`，迁移至 `w9e5c1a7f3d4` 后执行402项；fixture 身份断言未放宽。结束后核对 ID/name/labels/port/tmpfs，再移除该容器并确认端口释放。未操作其他容器或持久业务数据。

原始日志、逐行 coverage（含原生合并数据库）、测试观测、命令/环境和 harness 已持久保存；凭据 env 文件不归档。[commands.json](commands.json)明确命令路径归一化和重建记录边界；[source-sha256.json](source-sha256.json)标识测试时当前源码，删除清单独立记录。日志 gzip 均解压逐字比对，文件 manifest 记录 hash/字节数。原 Spec04 final/conflict-fix 字节保持不变；原 Spec03 只修正文档编号并保留更正链。

完成证据校验后仅清理本次拥有的临时目录；唯一进度来源仍为 [progress.md](../progress.md)。交付保留本地当前分支，按原授权 commit，不 push/merge/deploy。
