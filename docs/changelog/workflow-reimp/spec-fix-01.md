# Spec-Fix-01 · P1/P2 根依赖修复与契约收口

> 状态：**实施与最终独立审查已闭环（2026-09-25）；Spec PASS / Quality APPROVED / Ready to merge。**
> 日期：2026-09-24；审查基线：`1725133`。
> 依据：[CONTRACT-v2](CONTRACT-v2.md)、[spec-p1](spec-p1-dsl-v2-skeleton.md)、
> [spec-p2](spec-p2-varpool-ref-validation.md)，以及本次逐项交互裁决。
> 目标：修复 P1/P2 已证实的根依赖缺陷，为 P3–P8 提供一致的保存、编译和运行基础。
> 实施状态：十二项任务已实现并独立评审；原生 EXP/预算门控已关闭。
> Task 12 与最终修正实测、15 项裁决映射和 P3–P8 边界见 [验收记录](fix-01-acceptance.md)。
> 首轮整分支审查 `1725133..f3704b4` 后，唯一一次 scoped 复核 `f3704b4..843aa78` 确认 I1–I5 全部 ADDRESSED。
> [最终评审全文](fix-01-final-review.md)保留原始发现；M1/M2 非阻塞。未 push/merge/deploy，未对开发/生产目标执行历史 reset。

## 1. 问题与范围

以下为 2026-09-24 审查基线的历史反例；后续修复证据见验收记录，不能将此表当作当前未修复列表：

| 问题 | 实测现象 | 本文对应章节 |
| --- | --- | --- |
| 三表真源未贯穿启动 | DB 提交失败的新内容仍写入 YAML，重启后却加载该失败修改 | §4 |
| 启动提前编译草稿 | 可保存的未知插件草稿能阻断服务启动 | §6 |
| 可变对象共享 | VarPool 读取出的 list/dict 可直接修改上游数据，config 可污染后续运行 | §7 |
| fan-out 未建立真正汇合 | 长短不同分支的汇合节点提前执行，读取长分支时报 MissingRefError | §8 |
| loop 上下文共享 | 独立串行 loop 并发写全局 sys 冲突；旧同图嵌套实现覆盖外层上下文 | §9 |
| 并行上限失效 | items 5 项、max_iterations=2、raise_on_max=true 仍执行全部 5 项 | §9.4 |
| 非法 ref 处理不一致 | 顶层非法 ref 被跳过，嵌套非法 ref/模板直接抛出异常 | §10 |
| 校验和编译拓扑漂移 | body 被误算为终端；隐式连接、输出投影与保存期判断不一致 | §8–§10 |
| 版本正文错位 | DB 行版本 2，快照正文及 YAML 仍为 1 | §4.2 |
| 删除后同 ID 无法重建 | 保留旧快照却重新从版本 1 分配，触发唯一约束冲突 | §4.3 |
| 自引用误放行 | 节点 inputs 读取自身尚未生成的 outputs，首轮必失败 | §10.2 |
| 环入口判断错误 | 普通回边环按 nodes 排列猜入口，忽略 entry_point | §8.4 |
| Python AST 漏检 | 嵌套 main、位置专用参数通过保存，执行时无法调用 | §10.3 |
| 退出条件作用域误拒 | 正常 do-while 条件读取当前 iteration_index 被拒绝 | §9.3 |
| ORM 与 DDL 不一致 | WorkflowVersionAsset 缺 created_at，时间列类型与契约不一致 | §11 |
| 契约假设及文字漂移 | 旧递归公式不能保证同图嵌套运行；channel 描述与实际 reducer 不一致 | §3、§9.6 |

审查基线的实测结果：workflow 单测 **1019 passed**，lint/typecheck 通过；
完整 workflow 集成测试 **37 passed / 8 failed**，8 项受数据库连接环境限制。
默认 `db` 无法解析，使用 `localhost:15432` 后沙箱返回 `Operation not permitted`。
这些环境失败不能算作产品缺陷，也不能据此认定完整集成验收已通过。
本轮未重新测量覆盖率、未对真实数据库执行迁移。

### 1.1 本轮交付

- DB 真源保存/读取/启动、服务端版本分配、正常删除与同 ID 重建。
- 手动单向镜像 sync 接口、hash 对比、dry-run、孤立文件报告。
- 草稿懒编译与编译失败隔离；VarPool 可变值隔离。
- 共用拓扑分析、自动 fan-out 汇合、单入口普通回边环引用检查。
- loop 内显式条件图、统一末节点、独立迭代上下文、并行实例及安全阀。
- 保存期 ref/Python 校验一致性、输出投影和聚合规则。
- ORM/DDL 对齐，以及**仅本次切换**的一次性工作流历史清理。
- CONTRACT/spec/EXP 回写、回归测试、隔离测试数据库验收。

### 1.2 不在本轮实现

- 同一工作流中任何 loop 直接嵌套 loop，包括串行与并行的全部组合。
- loop body 内并行 fan-out；本轮仅支持条件分支。
- 新的业务节点类型、前端表单或画布改造。
- P3 完整审计接线、P4 完整子流版本钉选/依赖表、P5 发布/记忆/端点分流、P6 SSE。
- P7/P8 节点提前实现；P2 已负责的 state 通道基础与 V-22 引用检查仍需正确。
- YAML 自动回填数据库、双向同步、清理孤立 YAML、自动执行数据重置。

loop body 可以包含 `subworkflow` 节点并调用 task 子流，子 task 自身可以有 loop。
完整的子流契约映射、kind/深度/防环检查仍由 P4 交付；本轮以接口兼容和隔离测试锁住边界，
不得把“允许组合”表述成“P4 已全部实现”。

## 2. 已确认的交互裁决

以下只记录用户已明确选择或确认的行为。后续具体 DTO、错误码补充、同步并发措施及
切换命令属于本文的实施设计，已随**本文最终人工确认**获批；冻结接口以 CONTRACT §4.16/17 为准。

| 交互项 | 最终裁决 |
| --- | --- |
| 1. 真源与镜像 | DB 保存成功即成功；镜像失败单独告警。增加手动 DB→YAML sync，通过 hash 跳过无变化写入，支持 dry-run |
| 1. 孤立文件 | 保留并报告；不自动导入 DB，服务端不加载 |
| 2. 编译时机 | 启动只加载定义，首次执行编译；缓存按 `(workflow_id, version)` 隔离；失败不影响其他工作流 |
| 3. 输入/输出隔离 | 输入引用读取上游数据；底层提供隔离副本，节点以独立 outputs 返回自己的结果，上游保持不变 |
| 4. fan-out 汇合 | 保持现有 DSL，编译器自动构建屏障；无法明确推导的结构保存期报错 |
| 5. loop 嵌套 | **禁止任何同图 loop 套 loop**；允许 loop→task 子流→子流自身 loop，各自独立运行 |
| 6. 并行安全阀 | 超限且 raise_on_max=true：分发前失败，零 body 执行；false：仅前 N 项，warning，collected 按 index 排序 |
| 7. 非法引用 | 新增 REF_INVALID；统一保存期结构化 422；REF_NOT_FOUND 专指目标不存在 |
| 8. body 执行图 | body 仅声明成员，**显式边决定顺序**；支持条件分支，不支持并行 fan-out；各路径汇合到一个共同末节点 |
| 9. 正常删除 | 保留历史快照、运行记录；同 ID 重建从历史最大版本号继续递增 |
| 10. 自引用 | inputs 禁止引用自身 outputs；执行后出边条件允许引用源节点本次输出；跨轮数据走 state |
| 11. Python | 模块顶层同步 main；参数与 inputs 一一对应；支持普通/关键字专用参数，拒绝位置专用参数、*args、**kwargs |
| 12. 普通回边环 | 唯一入口由 entry_point 或环外连接确定；多入口保存期拒绝，不依赖 nodes 列表顺序 |
| 13. 条件时机 | 保留 check_before_first；首轮前只读 body 外已有值；正常检查可读本轮游标和已执行输出；允许零轮 |
| 14. 本次清理 | 未上线无历史包袱：清理工作流版本/运行历史，保留当前定义，重建版本 1 基线与镜像；其他业务数据不动 |
| 15. 输出语义 | 普通节点覆盖；collected 每轮一项，仅含实际执行节点；工作流不同终端字段合并，同名多提供者保存拒绝 |

**覆盖关系：**交互第 5 项后续说明覆盖了早先“支持串行嵌套”的候选方案；第 8 项
最终裁决覆盖了早先“body 按列表顺序自动连成链”的候选方案；第 14 项的一次性清理
覆盖“修复或兼容旧错误快照”的候选方案，但不改变第 9 项今后的日常删除策略。

## 3. 契约变更清单与生效规则

本文已获批；下表由 Task 1 回写 `CONTRACT-v2.md` v2.3.0（最高权威）。
执行预算精确公式已由 Task 2 实测回写 CONTRACT §4.9，独立评审已通过。
不得依据低优先级 spec 静默覆盖契约。

| 契约位置 | 应修订内容 |
| --- | --- |
| §4.1 version、§4.17、§12-2 | version 由快照序列分配；正文使用已分配版本；三表是当前定义真源，快照是版本编号/历史真源 |
| §4.17 保存顺序 | DB 事务成功后发布 registry、尽力更新镜像；镜像失败不得阻断 registry 更新或把 DB 成功变成失败 |
| §4.16 | 增 sync；服务端启动/GET/执行不得回退磁盘；清晰区分草稿保存与首次执行编译 |
| §4.2、AD-V2-14、R14 | 类型保真不等于对象身份共享；明确读、写收集、初始状态和派生视图的隔离边界 |
| §4.5、V-03/V-05/V-22 | 非法形态归 REF_INVALID；引用可见性使用统一拓扑和求值时机；环单入口 |
| §4.8 LoopConfig、§4.9、V-08/V-16 | body 为成员集合，显式边构成条件 DAG、唯一入口/共同末节点；禁止同图 loop 嵌套及 body fan-out |
| §4.9 recursion_limit、§12-5 | 撤销“已验证深嵌套安全”的结论；同图嵌套变为非法输入；预算覆盖本轮支持的编译结构与合成节点 |
| §4.10 | 普通节点 LastValue；工作流 output 字段合并；loop collected 单点聚合；不得要求所有聚合都机械使用 add reducer |
| V-09/V-10/V-11/V-16 | 分支每轮实际执行集、游标 scope、并行预检查、只聚合已执行路径 |
| §4.8 Python、TC-P2-07 | 模块顶层同步入口及可按 kwargs 调用的显式参数契约 |
| §4.17、§13 | ORM 时间列对齐；本次 reset 是明确的一次性历史清理例外，不是日常保存/删除路径 |

`spec-p1` 的冷启动/镜像描述，`spec-p2` §5、TC-P2-09/12、DoD 以及 EXP-LOOPCYCLE、
EXP-SEND 对应结论必须同步更新。P4 保留 loop 调用 task 子流的用例，并明确其子图隔离。
不得只在代码 docstring 写“偏差”而不更新契约。

保留未被本轮明确修订的公开签名。若新增私有拓扑模块，需在契约白名单中列入；
不得顺带修改 BaseNode/NodeDeps/RunRecorder 等冻结端口。新增 sync 请求/响应模型及路由
按 §5 单独登记，不改变原 PUT 返回的完整 DSL 形态。

## 4. DB 真源、版本与日常生命周期

### 4.1 保存与读取

1. PUT 解析 DSL、执行统一保存校验与既有安全策略；error 硬 422，不写任何持久化结果。
2. 在同一 DB 事务中分配版本、更新定义三表、生成 body/content_hash、插入不可变快照。
3. commit 失败必须 rollback；当前 registry 和镜像继续对应旧的已提交定义。
4. commit 成功后使用三表回读的新定义注册未编译版本；不可把请求对象直接当权威版本。
5. 镜像更新也必须在 commit 成功后尽力执行；它与 registry 发布不要求彼此先后，且失败
   不得阻断 registry 更新。失败记 `workflow_mirror_sync_failed`，PUT 仍返回 200 与
   已提交的定义；使用现有响应 metadata 报告镜像警告，不回显路径内的敏感信息或凭据。
6. 服务端列表、详情以及执行所用定义以 DB 已提交内容为依据。registry 是运行期缓存，
   不得作为覆盖 DB 的持久化真源；执行入口发现版本变化时更新当前定义并懒编译。
7. 进程在 commit 后、registry/镜像更新前退出，重启应从三表恢复已提交版本。

服务端启动移除自动 `backfill_workflows_from_disk` 与 examples/user YAML 扫描注册路径。
CLI 显式指定 YAML 的离线模式保留，并与服务端初始化入口分开。
DB 不可用时报告服务不可用，不静默回退镜像；一份不可编译草稿不等于 DB 不可用。

原同步 Session 的冻结 store 接口不在本轮全量改造为 AsyncSession；宿主 async 路由
必须在合适的执行器中调用现有同步适配，禁止新增阻塞事件循环的 DB/文件操作。
store 只负责持久化和镜像，不依赖 registry；宿主负责提交后的定义注册及响应 metadata。
保留 `save_definition` 的 Path 返回签名，镜像失败时该 Path 仅表示目标位置，不保证文件存在；
宿主可复用内部保存结果取得提交版本及镜像告警，不能通过再次保存来补齐这些信息。
离线 `session=None` 模式仍只写文件，文件写入失败必须报错，不适用“DB 已提交即成功”。

### 4.2 版本分配与正文一致性

- 新版本来自 `max(workflow_version.version for workflow_id) + 1`；无任何历史时为 1。
  `workflows.version` 是冗余展示/关联值，不得单独成为版本分配真源。
- 请求携带的 `version` 不参与编号。具体落地采用只读回显字段口径：允许客户端回传，
  但保存时忽略该值，由服务端分配；本轮不把它悄悄改造成乐观锁参数。
- **先分配版本，再渲染正文**。成功返回、三表回读、快照行、快照正文、body、镜像和
  registry 版本一致；旧快照不 UPDATE。
- 同 ID 的并发保存需在 DB 侧串行分配版本，不能只靠进程内锁或捕获 UNIQUE 冲突。
  同 ID 新建/删除/重建同样受该规则保护；不同 ID 不要求串行。
- 提交后的 registry 发布同样不能倒退版本；延迟完成的旧保存不得覆盖较新定义或复活已删除定义。
- 输出正文含版本，因此保存新版本后 hash 改变是正常行为，即使业务字段相同。
- 从 DB 同步镜像或仅修复镜像，不分配新版本、不新增快照、不触发执行编译。

### 4.3 日常删除与同 ID 重建

- 删除已提交的定义三表，保留 `workflow_version`、`workflow_runs`、`workflow_node_runs`。
- DB 删除成功后清除该 ID 的运行期当前定义/编译缓存，再尽力删除其受管理镜像。
  DB 删除失败时不得先移除可用 registry 定义或镜像。
- 镜像删除失败应告警；残留文件按孤立 YAML 处理，服务端不得加载或反向回填。
- 删除后不能再通过日常 execute 执行该已删除定义；保留历史不等于保留当前可执行对象。
- 同 ID 重建从保留历史的最大版本继续递增，不能复用已存在的 `(id, version)`。
- P4 的被引用删除阻断仍由 P4 交付，本轮不绕过其将来接入的检查位置。

## 5. 手动单向镜像 sync

### 5.1 已批准接口

新增 `POST /workflows/sync`，沿用 API 前缀、管理员鉴权、限流和统一响应信封。
它是受管理 workflow 镜像的操作接口，不接收任意服务器路径。

请求模型：

```json
{"workflow_ids": null, "dry_run": false}
```

- `workflow_ids=null` 或省略：扫描当前 DB 工作流和受管理镜像目录的并集。
- 非空列表：仅处理指定 ID；去重后按 ID 排序。空列表或非法 ID 返回 422。
- `dry_run=true`：只读取和对比，不修改 DB、registry、镜像或版本快照。

请求 `WorkflowSyncRequest` 在 api.py；响应 `WorkflowSyncItem` / `WorkflowSyncReport`
在 store.py，精确字段/类型及公开 `sync_workflow_mirrors(session, workflow_ids=None, *,
dry_run=False) -> WorkflowSyncReport` 以 CONTRACT §4.16/17 为准，无新模块。
响应 `data` 包含 `dry_run`、`ok`、`summary`、`items`；每项为：

```json
{
  "workflow_id": "demo",
  "version": 3,
  "status": "updated",
  "db_hash": "sha256-of-canonical-db-definition",
  "disk_hash": "sha256-of-file-before-sync",
  "error": null
}
```

`status` 枚举：`unchanged / created / updated / would_create / would_update / orphan / failed`。
dry-run 使用 `would_create/would_update`；孤立项 version/db_hash 为 null。
`summary` 必含以上全部七个计数器（含零）；items 按去重 ID 排序；`ok` 表示没有 failed 项，orphan 是报告项而非自动删除指令。
指定 ID 在 DB/磁盘均不存在时以 failed + `WORKFLOW_NOT_FOUND` 报告。

批量比较完成返回 200，单项失败隔离且 `ok=false`；DB 整体不可访问返回 503；
权限与请求格式错误沿用 401/403/422；单定义损坏为 failed/DEFINITION_INVALID，不能
误报 DB 整体故障。error 仅为 CONTRACT §4.17 的脱敏码，不含异常原文、路径或凭据。
PUT 镜像警告使用 CONTRACT §4.16 冻结的 metadata.warnings 结构。接口只执行当前请求的一次
对比/同步，不隐含定时任务或后台无限重试。

### 5.2 hash 与写入算法

1. 从三表读出一致的当前定义及权威版本，生成规范化 YAML；不能直接信任旧 body/content_hash。
2. 规范化规则：UTF-8、固定换行/结尾换行、确定性的 mapping 键排序；保留所有 list 顺序。
   尤其不得排序条件 edges，首个命中规则依赖其声明顺序。
3. 计算规范化 YAML 字节的 SHA-256，并读取现有文件字节计算 SHA-256。
4. hash 相同跳过写入；文件缺失则创建；不同则用临时文件及原子替换更新。
5. 保留孤立 YAML，仅列为 orphan。不得调用旧双向 `apply_workspace_sync` 或 backfill。

这是字节级镜像一致性检查，不承诺保留人工注释/排版；受管理镜像的格式由 DB 规范化输出决定。
hash 可减少无变化的写操作，但不消除读取文件/重建定义的成本；不采用仅凭 mtime 的捷径。

### 5.3 并发一致性

- sync 与保存/删除使用同 ID 的协调机制。不得出现旧版本 sync 晚完成后覆盖新版本镜像，
  或删除后被尚未完成的 sync 重新创建成服务端可加载定义。
- 比较/替换时重新确认 DB 当前版本，或在跨进程有效的同 ID 互斥范围内读当前版本并写镜像。
  仅在 Python 进程内加锁不满足多 worker 下的同 ID 一致性。
- 原子替换必须保证读取者只看到完整旧文件或完整新文件；失败保留完整旧文件。
- 同步不改工作流业务字段、当前版本、快照，也不把镜像内容读回 DB。

## 6. 草稿懒编译与缓存

- 服务端启动读取三表，只做必要的反序列化/模型校验，不实例化节点、不编译图、不调用 LLM。
- 未安装插件、缺少执行依赖等不可编译草稿仍可查看和编辑；执行该流时给出明确、脱敏的
  编译错误，不影响其他定义。损坏 DB 行也须逐项定位，不能加载对应旧 YAML 掩盖损坏。
- 首次执行编译指定版本，成功后缓存到 `(id, version)`；不缓存编译错误，修复依赖后可重试。
- 保存新版本不会原地修改正在执行的旧定义/图；新请求使用新版本，旧 run 持有自己的不可变定义。
- 同版本并发首次执行需要安全的编译发布机制；不能产生半初始化缓存。
- registry 查询返回的可变定义不得被调用方修改后反向污染内部缓存。
- 既有 `register_workflow` 显式立即编译入口可留给确需编译的调用方；服务端启动必须使用
  仅注册定义的入口。编译失败仍沿用现有 execute 错误信封，不恢复 P1 的 409 过渡态。

## 7. VarPool 与运行输入隔离

### 7.1 可观察语义

- ref 保持原数据类型，但不承诺与来源对象是同一个 Python 对象。
- Python 节点的输入来自上游数据的隔离副本；正常编写方式是读取输入并返回自己的 outputs。
  即使节点误改了本地输入 list/dict，也不得改变上游 channel、调用方 payload 或 definition。
- `get_or` 命中时与 get 相同；snapshot、iteration_overlay、scoped 不得成为共享对象的后门。
- `set/set_meta/set_state` 收集的可变值在交付时必须与外部持有者隔离；set 后调用方再改原对象
  不能偷偷改变已收集更新。写身份与 assign-only 守卫继续生效。
- build_initial_state 对嵌套 payload/config/default 值隔离；独立 run 和 Send 实例互不共享可变值。
- list/dict/嵌套对象的类型保真与隔离同时成立，不以只读包装类型替代现有值语法契约。

### 7.2 必须覆盖的反例

- 下游修改 get 返回的上游列表，原 state 不变，不能通过空 drain 达成隐式写入。
- 相同定义及相同 payload 连续运行，两次结果一致，定义和调用方输入完全不变。
- fan-out 两兄弟修改各自输入副本，互相不可见。
- 并行循环多个实例读取同一 config/input，修改一个实例不影响其他实例或后续轮次。
- get→set 后继续修改 get 的结果、set 后修改传入对象、drain 后复用池，均不串写。

## 8. 统一拓扑、分支汇合与普通回边环

### 8.1 统一拓扑事实

增加纯分析层（建议私有实现集中于 `app/workflow/topology.py`），由保存校验、编译器、
输出投影及 catalog 使用，禁止各自再手写一套 body/终端推断。

分析至少提供：外层图、每个 loop 的 body 子图及成员归属、入口/末节点、条件路由顺序、
fan-out 区域与汇合关系、普通回边环入口、引用在求值时刻是否一定已有值。
不依赖 registry/DB、节点执行实例或 LLM。

- `nodes` 和 `body` 列表顺序不决定执行先后；执行关系由 edges/entry_point 决定。
- edges 的条件声明顺序仍有意义；同 source 混合条件边/普通边继续拒绝。
- body 成员不参与外层工作流 outputs 终端候选；loop 完成后的外层节点才能消费 collected。
- 无外层后继的节点可参与 V-23；显式到 END 与无后继具有相同终止含义。
- 保存期结构分析不可因为草稿尚未安装插件而去实例化插件；但错误拓扑仍应 422。

### 8.2 fan-out 与条件汇合

- 同一 source 的多条普通边表示并行启动；真正汇合处等待本次实际启动的全部分支完成。
- 长短不同、包含 loop、带内部条件路由的并行分支不得提前触发下游；汇合节点每次激活只执行一次。
- 条件分支只走首个命中路径；未选中路径不是屏障等待对象。普通条件汇合不能被错误编译成
  “等待全部静态入边”的 AND 屏障。
- 静态拓扑必须能够明确划分需要等待的分支和汇合边界；无法明确推导的交叉/歧义结构
  在保存期以 `GRAPH_JOIN_AMBIGUOUS` 拒绝，不由运行期挂起或重复执行兜底。
- 本轮不添加显式 join DSL、业务节点或前端字段。不能用“所有入边都 add_edge”或
  “所有入边都改为列表屏障”替代正确分析。

### 8.3 loop body 显式条件图

- body 是非空、不重复的成员集合；单成员 body 不要求内部边，多成员必须显式连接。
- body 内部是**唯一入口、唯一共同末节点的有向无环图**。所有成员从入口可达且可达末节点。
- 每个 source 可有一条普通出边，或按顺序选择的条件出边；多普通出边即 body fan-out，拒绝。
- 不能根据 body 列表顺序补边；少边、断连、多入口、多末节点、内部显式回边均保存失败。
- 每个条件分支最终到共同末节点；末节点到 cursor 的迭代连接由编译器生成，不写成 DSL 回边。
- 外部只能进入 loop 节点，不能直接进入其 body；body 不能直连外部节点或 END 绕过聚合。
  loop 自身的单条普通出边表示迭代结束后的外部去向；缺省为结束工作流。
- body 不能包含任何 loop 节点；同一成员不能属于多个 loop。整个调用的 task 子流视为普通
  subworkflow 节点，不展开其内部 loop 来判定同图嵌套。

示例（片段；节点业务实现省略，控制关系完整）：

```yaml
nodes:
  - key: batch
    type: loop
    config:
      items: {ref: [input, items]}
      body: [choose, left, right, finish]
      max_iterations: 100
      exit_when:
        op: truthy
        left: {ref: [nodes, finish, outputs, done]}
  # choose、left、right、finish、summary 的节点声明在此省略

# 以下为工作流 edges；选择分支后都到同一个 finish
edges:
  - source: choose
    target: left
    condition: {op: truthy, left: {ref: [nodes, choose, outputs, use_left]}}
  - source: choose
    target: right
    condition: {op: eq, left: {ref: [nodes, choose, outputs, use_left]}, right: false}
  - {source: left, target: finish}
  - {source: right, target: finish}
  - {source: batch, target: summary}
```

finish 若要读取某个分支输出，该输出必须在到达 finish 时保证已产生；不能同时引用互斥分支
然后期待运行期自动填 None。P8 merge 的缺省容忍仍是其专有语义，不在本轮偷偷推广。

### 8.4 普通回边环与引用顺序

- 工作流 entry_point 在环内时，它是入口；否则由环外进入该环的连接确定唯一入口。
- 外部可从不同节点进入同一环时拒绝；节点排列不能代替入口事实。
- 按入口和边分析同轮执行先后；无法确定单轮边界的复杂环结构明确拒绝，不以 DFS 的偶然顺序放行引用。
- 环内普通节点 inputs 只能引用同轮已产生的值，自身输出亦不例外；跨轮上下文走 state。
- V-22 的环外仅允许 exit 节点末轮输出/state 的限制保留。
- 不允许显式回边重新进入已完成的 loop，借此绕过“禁止同图 loop 嵌套”的边界；沿用
  LOOP_EDGE_BACK_TO_LOOP 的语义并补充外部回路反例。
- P8 的 max_cycles 业务轮次控制仍由 P8 交付；本轮修复 P2 已承担的结构/引用分析，
  不把 recursion_limit 冒充精确的业务轮次计数器。

## 9. loop 执行与输出

### 9.1 独立上下文

- 每个 loop、每次运行、每个并行迭代实例有独立的 cursor/iteration 上下文。
- body 节点及该 body 内出边条件，通过 VarPool 视图读取所属 loop 的 iteration_index/item。
  对外仍使用 `sys.iteration_*` 路径，不新增 DSL 路径语法。
- 游标上下文不能靠多个 cursor 覆写全图共享 LastValue sys 实现；bootstrap sys 元数据与
  迭代 overlay 分开。仅给全局 sys 加 merge reducer 不满足隔离要求。
- body 外不暴露 iteration 游标；while 模式未定义 item 时不得残留其他 loop/运行的 item。
- 独立 loop 可以在外层 fan-out 中并发；同图嵌套的所有排列均在保存期拒绝，运行期保留防御检查。
- 子 task 的变量池、循环上下文、执行预算独立；不得把父 loop overlay 隐式继承进子流。
  显式 inputs_mapping 传入 iteration_item 的契约保留给 P4。

### 9.2 一轮的开始、路径和聚合

1. 新一轮开始时，所有 body 输出/元数据必须在本轮视图中重新开始，不能遗留上一轮分支值。
2. 从分析出的唯一入口执行，仅运行本轮条件路由选中的路径，到共同末节点完成本轮。
3. collected 增加且只增加一项，包含本轮实际执行的节点：

```json
{
  "iteration_index": 0,
  "outputs": {
    "choose": {"use_left": true},
    "left": {"value": "left-result"},
    "finish": {"done": false}
  }
}
```

未执行的 right 不出现；不填旧值、空占位或伪造执行结果。这里改变了原“遍历 body 全体拷贝
outputs”的聚合方式，需回写 V-11。输出字典 key 顺序不决定执行顺序，迭代项按 index 排序。

### 9.3 结束条件

- 默认 do-while：本轮共同末节点完成后检查 exit_when/while；可读本轮游标和已执行输出。
- 多分支条件必须保证引用目标在条件求值时存在；通常引用共同末节点/必经节点。
  不允许依赖未选中分支，更不能读取其上一轮结果。
- check_before_first=true：首轮前额外检查，只读 body 外已有值，不可读本轮游标/body 输出；
  同一个条件还需满足后续轮次检查，保存期采用首轮前的更严格可见性。
- 首轮前即可退出时 collected=[]；空 items 也为零轮，仍有完整的 loop outputs。
- 保留 items 耗尽、max_iterations 安全阀、业务条件的现有优先顺序，条件在一次边界只求值一次。
- body 节点失败时本轮不产生伪造的成功 collected 项，错误继续上抛。

### 9.4 并行迭代

- parallel=true 仍仅适用于 foreach；while/exit_when/check_before_first 的并行互斥约束保留，
  并统一前移保存期，不能保存成功后才在编译时发现。
- items 在分发前解析一次。len(items)>max_iterations 且 raise_on_max=true 时，
  抛 LoopLimitExceededError，零 Send、零 body 副作用。
- 同样超限且 raise_on_max=false，只分发前 N 项，记录 loop_max_iterations_hit warning。
  len(items)<=N 正常分发；恰好 N 不误报超限。
- 每个实例都执行 §8.3 的条件图，不能再直接遍历整个 body 列表逐个 invoke。
- max_concurrency 限制所属 loop 的并行实例，不影响其他外层分支；实例之间不共享输出或游标。
- finalize 等所有实际分发实例完成，按原始 index 排序，支持空列表并正常进入 loop 的外部后继。
- 不允许实现退化为“忽略 parallel”或取消输出契约闸门；具体 LangGraph 编译配方须通过 §12 EXP。

### 9.5 覆盖与合并

- 普通节点 outputs/meta：每次执行覆盖自己的完整结果，不保留本次未写的上轮键。
  即使本次 outputs={} 也要发布完整空字典；由 BaseNode 中央模板实现，保留统一契约闸门
  和冻结公共签名，不新增 VarPool 公共方法或逐类型 bypass（Task 8 回归）。
- loop collected：单点维护完整结果或使用等价的幂等增量机制；禁止对完整列表反复 add 造成重复。
- workflow output：不同终端提供的字段合并，不互相覆盖丢失；同名多提供者依旧 OUTPUT_KEY_UNPROJECTED。
- loop body 不是 workflow output 的候选终端；只有 loop 本身的 collected 或外层终端可投影。
- 并行 body 的内部 reducer 表达可调整，但 VarPool 对节点的 outputs 视图始终是本实例字典，
  不能暴露聚合 list 冒充节点输出字典。
- 不承诺外部副作用恰好一次；checkpoint 恢复的至少一次语义不因聚合去重而改变。

### 9.6 执行预算

用户已选择禁止同图 loop 嵌套，因此不实施“支持 10×10 直接嵌套”的修复。
旧反例改为保存期拒绝用例；task 子流预算独立计算。

`GraphBuilder.recursion_limit(defn)` 签名保留。预算需要依据允许的拓扑与编译形态，覆盖：
普通路径、串行循环轮数/最长可执行 body 路径、普通回边环既有 max_cycles 预算、
cursor/dispatch/finalize/汇合等合成节点与固定调度开销。
不能只以“原公式包含 25”推断任意长路径都安全，也不能用极大常数掩盖计算错误。
实现必须给出可审查的有限预算计算及 EXP 实测；合同中的旧冻结公式与新配方冲突时，
Task 1 明确撤销旧安全结论，**Task 2 实测后回写明确公式再编码**，不允许静默改式。
**Task 2 原生 EXP 与独立评审已关闭**：39 项 native 测试及版本、步数、
checkpoint 重放记录见 `api-exploration-1x.md` 的 Fix-01 追加节。有限公式与适用前提
冻结在 CONTRACT §4.9；Tasks 8/9 已用项目编译器复测，最终证据与范围限制见验收记录。

## 10. 保存期校验

### 10.1 非法值语法

- 空 ref、ref 非列表、空路径段、非字符串段、模板空段等，统一 REF_INVALID。
- 必须递归覆盖 inputs、HTTP 复合对象、prompt/messages、条件左右值、loop 配置和
  subworkflow inputs_mapping；转义 `$${...}` 不识别为引用。
- 字面量对象只有 key 集合恰为 `{ref}` 时才按引用对象处理；不得误拒普通业务对象。
- `validate_definition` 聚合 ValidationIssue，不向 API 泄漏 InvalidRefError。
  运行期 resolver 的 InvalidRefError/MissingRefError 防御检查继续保留。
- 每条 issue 有精确 DSL 路径、节点 key 和规则说明；不输出原始密钥值。

### 10.2 可见性与投影

- 节点 inputs 求值在 execute 前，自身 outputs 不可见；出边条件在源节点完成后可见本次源输出。
- 仅有拓扑祖先关系还不够：普通节点引用的值应在到达该节点时保证已产生，不能读取互斥分支。
- fan-out 的兄弟互不可见，正确汇合后才可读已完成的相关分支；条件未选中分支不自动填 None。
- body scope、共同末节点、loop 条件的 late/pre-body 时机、普通回边环入口使用统一拓扑事实。
- catalog 复用同一成员归属、有效输出和 fields 深度；保留现有模型形态及不枚举 secrets 的规则。
- V-23 同名投影在校验和编译中使用相同终端集合，不能出现“保存认为可投影、执行却跳过”。

### 10.3 Python AST

- 仅接受模块顶层的同步 FunctionDef main；嵌套函数、类方法和 AsyncFunctionDef 不作为入口。
- 普通参数和 keyword-only 参数名集合与 inputs key 集合一致；默认值不放宽本轮的一一对应要求。
- 拒绝 positional-only、*args、**kwargs；检查实际 main(**resolved) 调用约定。
- 对多个顶层 main 定义、顶层明显覆盖 main 的情况保存期拒绝，不能拿第一份 AST 误判实际入口。
- 返回字面量的可见错误继续保存期报告；动态返回仍由统一 outputs 契约运行期复核。
- 保留现有沙箱/SSRF/provider 安全守卫，不因修复 AST 或懒编译放松策略。

### 10.4 已批准错误码

以下精确八码已随最终审批获准并回写 CONTRACT §4.5 ISSUE_CODES：

| code | 使用场景 |
| --- | --- |
| REF_INVALID | 引用对象/模板路径形态非法 |
| GRAPH_TOPOLOGY_INVALID | 边端点错误或无法形成受支持的确定执行结构 |
| GRAPH_JOIN_AMBIGUOUS | 不能静态确定并行分支的激活/汇合边界 |
| LOOP_NESTING_FORBIDDEN | body 内包含 loop，任何串并组合 |
| LOOP_BODY_INVALID | 显式 body 图缺边、断连、多入口/多末节点、内部环或非法越界 |
| LOOP_CONFIG_INVALID | 驱动配置不合法，或 parallel 与 while/exit_when/check_before_first 冲突 |
| CYCLE_ENTRY_AMBIGUOUS | 普通回边环存在多个入口，或无法唯一确定入口 |
| REF_NOT_GUARANTEED | 在当前求值时刻不保证已产生的引用，包括 inputs 自引用、可跳过的条件分支 |

沿用 REF_NOT_FOUND、REF_DOWNSTREAM、REF_SIBLING_INVISIBLE、REF_LOOP_SCOPE、
CHECK_BEFORE_FIRST_SCOPE、LOOP_BODY_FANOUT、LOOP_EDGE_BACK_TO_LOOP、
OUTPUT_KEY_UNPROJECTED 以及 PYTHON_*；有更具体的已有错误码时不重复报通用码。
这些为保存校验码，不增加新的运行期异常族。所有新码必须有正/反测试和 422 投影测试。

## 11. 模型对齐与一次性历史清理

### 11.1 Schema

- WorkflowVersionAsset 补 created_at，ORM 和 Alembic 同为有时区 UTC 时间；
  工作流四类相关时间列按 §4.17 的 TIMESTAMPTZ 约定对齐。
- 增量 schema revision 保留已存在的定义三表，不重新执行旧五表 DROP/CREATE。
- 对保留定义的旧无时区时间，按当前应用生成的 UTC 约定转换，不按机器本地时区猜测。
- schema 修复与数据清理分开：普通服务启动、sync 和日常迁移不得反复清空历史。

### 11.2 本次清理的精确范围

**允许清理：**`workflow_node_runs`、`workflow_runs`、`workflow_version` 全部旧行。

**必须保留：**`workflows`、`workflow_nodes`、`workflow_edges` 当前定义；
workflow_id、业务配置、nodes/edges/inputs/outputs 等内容不丢失。
用户、AgentApp、会话、模型凭据等其他模块数据不删除。
examples、模板和孤立 YAML 不删除。

### 11.3 操作流程

提供独立维护脚本，默认 dry-run；实施命令提案：

```bash
uv run python scripts/reset_workflow_history.py --env development --dry-run
uv run python scripts/reset_workflow_history.py --env development --apply
```

- apply 只在已停止工作流写入/执行的维护窗口运行，不能放入每次启动的 lifespan。
- dry-run 报告目标环境、各表行数、当前定义数、预计基线/镜像数和异常；不打印连接凭据。
- 先检查当前三表可重建；无法解析的行应定位并中止，不丢弃它们后宣称完成。
- 若保留定义存在显式钉选旧版本的子流配置，dry-run 列出并中止 apply；不得擅自把指向
  旧行为的引用改绑当前版本。需先显式处理这些定义，不能清理后留下悬空引用。
- 在事务中按依赖顺序清理三张历史表；每个当前定义 version 重置为 1，生成正确版本的
  body/hash 和一条 version=1 基线快照，基线时间使用本次重建时间并标明重建来源。
- 提交后清空旧 registry 编译缓存，从 DB 重新加载定义；用同一 sync 服务重建镜像。
  镜像失败仍不回滚已成功重建的 DB，可再次手动 sync。
- 执行完成须校验定义业务字段与清理前一致、历史运行表为空、每个当前定义恰有版本 1
  基线，且不存在错误版本正文。清理命令再次 apply 会销毁此后新历史，不能当幂等日常任务。
- 本次版本/hash 变化可能使宿主发布指纹过期：报告需重新发布的关联，不自动修改
  AgentApp 发布状态或清理其他模块数据。

**后续正常运行仍遵循 §4.3：删除保留历史、重建续号。** 本次重置不是该规则的永久例外。

## 12. EXP 门控与实施原则

本轮改变 body 编译形态，不能只引用旧线性 body/等长菱形 EXP 作为依据。
沿用原 EXP 分类，在 `api-exploration-1x.md` 对应章节追加 Fix-01 复核记录：

| 现有 EXP 分类 | 本轮必须验证 |
| --- | --- |
| EXP-VARCHAN | 可变值读写隔离、多个独立 loop 的 scope、output 多终端合并、无共享 sys 写冲突 |
| EXP-LOOPCYCLE | 显式条件 body 的唯一入口/末节点；分支交替执行无旧值；同图嵌套拒绝；支持结构的实际步数预算 |
| EXP-SEND | 每个实例执行条件图而非 body 列表；局部输出契约；超限零分发；空 items；乱序完成有序聚合 |

fan-out 复核同时覆盖不同长度分支、条件分支嵌在并行分支内、独立 loop 分支、重复激活
及汇合只执行一次。EXP 阶段以隔离实验验证原生机制、关闭配方门控；随后依赖该行为的
实现任务必须用本项目编译器回归用例验证，不能只凭原生小脚本宣称交付完成。
相应 EXP 未关闭前，不得开始依赖该行为的生产实现任务卡。

不新增真实 LLM/外部 HTTP 测试。数据库验收用隔离 PostgreSQL；SQLite 快测不能代替
时区、事务并发、唯一约束及真实 migration 验收。保留 structlog、tenacity、rich、顶层导入、
依赖注入和 rate limiting 等项目约定；不得用屏蔽异常、静默 None、跳过失败测试实现“全绿”。

## 13. 修复任务卡

### TC-FIX-01-01 · 契约与文档先行

- 将 §2 已确认行为及本文获批后的接口设计回写 CONTRACT 对应条目。
- 同步 P1/P2/P4 的适用描述，标注旧直接嵌套/隐式线性 body 方案作废。
- 明确新增错误码、拓扑模块白名单、sync DTO 与预算公式变更路径。
- DoD：相互冲突的规范被移除或明确标为历史；不得只修改代码注释。

### TC-FIX-01-02 · 关闭本轮 EXP

- 复核 §12 的 compiled join、条件 body、overlay、Send 和 recursion_limit 计量。
- 得到有限预算的明确公式，写回 CONTRACT；若原生编译方案无法满足行为，停止依赖任务并
  提交具体反例，不自行扩大支持范围或降低隔离保证。
- DoD：记录依赖版本、运行命令、观测结果及项目编译器需锁住的断言。

### TC-FIX-01-03 · 持久化与版本生命周期

- RED：提交失败后重启仍为旧定义；body/disk 落后不能覆盖三表；连续保存正文版本一致；
  请求回传错误版本不能决定编号；同 ID 并发保存编号唯一；删除后重建续号。
- GREEN：事务分配版本、三表/快照同提交、DB 真源读取、正确删除顺序、镜像尽力更新。
- DoD：DB/registry/镜像失败矩阵有回归，正常删除不删除历史快照/运行记录。

### TC-FIX-01-04 · 手动 sync API

- RED：相同 hash 不触发替换；缺失创建；过期/损坏镜像修复；旧 DB body/hash 不参与权威判断；
  dry-run 零写入；孤立文件保留；单项失败隔离；权限/限流；与并发保存不会倒退版本。
- GREEN：§5 DTO、路由、规范化序列化、原子替换和报告；停用服务端双向同步路径。
- DoD：sync 不新增版本/快照，不改 registry 的已编译状态，不触碰管理目录外文件。

### TC-FIX-01-05 · 服务端启动与懒编译

- RED：DB 定义无镜像仍可加载；镜像有孤立定义不注册；未知插件草稿不阻断启动；
  首次执行失败后可重试；新版本与正在执行的旧版本互不污染。
- GREEN：服务端/CLI 初始化分离；DB 加载、按版本懒编译与缓存发布。
- DoD：GET/执行不以 YAML 掩盖 DB 差异，单流编译失败隔离。

### TC-FIX-01-06 · VarPool 防御性隔离

- RED：§7.2 全部反例，包含 trusted Python、fan-out、Send 与深层嵌套可变对象。
- GREEN：读值、写收集、初始状态、snapshot/overlay/scoped 的隔离，不改 ref 返回类型。
- DoD：原写守卫、set_state 的 assign-only 与类型保真用例仍通过。

### TC-FIX-01-07 · 共用拓扑与保存检查

- RED：body 顺序打乱不改执行图；缺边不自动补；条件图多入口/末节点、fan-out/嵌套拒绝；
  body 不可投影；单入口普通回边环重排 nodes 不改引用判断；多入口拒绝。
- GREEN：纯拓扑分析层由 validation/compiler/catalog/projection 共用。
- DoD：每种非法结构有稳定错误码和定位；合法草稿无需节点实例化即可校验。

### TC-FIX-01-08 · fan-out 与条件汇合编译

- RED：不等长分支、两层结构化分支、条件选路、loop 分支、只执行一次、无未选路径等待。
- GREEN：从共享分析结果生成原生可验证的汇合机制，歧义结构保存拒绝。
- DoD：并行确实重叠执行，不能串行执行来绕过写冲突或等待问题。

### TC-FIX-01-09 · loop 条件图与隔离运行

- RED：串行选择不同分支、共同末节点后条件求值、前置零轮、两个独立 loop 并发、
  parallel 每实例不同分支、无旧输出、子流替身上下文隔离、超限零执行、乱序聚合。
- GREEN：显式条件 body 编译、局部迭代视图、单点聚合及 parallel 安全阀。
- DoD：禁止直接嵌套，保留 task 子流接口组合边界；合同预算覆盖允许的实际编译形态。

### TC-FIX-01-10 · ref 与 Python 保存契约

- RED：非法 ref 位置矩阵、模板转义、自 inputs 拒绝/条件自引用允许、未执行分支引用、
  正常 loop 条件读游标；模块顶层/嵌套 main、positional-only、keyword-only、*args/**kwargs。
- GREEN：统一 ValidationIssue 聚合、完整位置与新错误码、实际可调用入口检查。
- DoD：非法请求稳定 422，无未捕获 InvalidRefError，不回显凭据；保留运行期兜底。

### TC-FIX-01-11 · Schema 与历史重建工具

- RED：ORM/DDL created_at/timezone 一致；dry-run 零修改；事务失败整体回滚；仅清三张历史表；
  当前定义内容保留、每流一份正确的版本 1 基线、异常/旧 pin 预检阻断。
- GREEN：增量 schema revision 与独立 reset 工具分离，镜像复用 sync。
- DoD：在隔离 PostgreSQL 上验证迁移与清理；其他模块数据和模板文件不动。

### TC-FIX-01-12 · 样例、交接与整体验收

- 调整受影响样例/用例：多成员 body 必须有显式边；旧合法同图嵌套用例改为拒绝；
  不把原有测试简单删掉以消除失败。
- 将关键回归放入 tracked tests/fixtures；不能仅靠 gitignore user YAML 或临时脚本证明。
- 同步 CONTRACT/P1/P2/EXP/README 和 sync/reset 运维说明；形成测试实测表。
- DoD：§14 全部达成，并将条件 body、子 task loop 边界和版本基线策略明确交接给 P3–P8。

依赖顺序：01→02；03→04/05；06/07 为 08/09/10 的基础；11 依赖 03/04；12 汇总全部。
用户已授权按当前分支顺序实施；各任务仍须满足依赖/EXP 门控并独立评审。

## 14. 验收标准

2026-09-25 实测见 [验收记录](fix-01-acceptance.md)；[最终独立评审](fix-01-final-review.md)已确认
获批修正范围（含 Ruling 37）Spec PASS、Quality APPROVED、Ready to merge，M1/M2 为非阻塞维护项。
以下勾选对应已保存的实现、验证与评审证据，不表示 P3–P8 完整交付或已合并部署。

- [x] 最高契约与本 spec、P1/P2、EXP 无有效条款冲突；所有新签名/码/白名单已登记。
- [x] 15 项交互裁决都有对应的实现、正反例及明确的 P4 延后边界。
- [x] 所有已证实反例闭环：修复可运行行为，或按用户缩减后的范围在保存期明确拒绝。
- [x] `uv run pytest -m unit tests/unit/workflow` 全绿。
- [x] `uv run pytest -m unit` 全绿，确认宿主工作流集成受影响的既有用例未回归。
- [x] `uv run pytest -m integration tests/integration/workflow` 在隔离测试 DB 上全绿。
- [x] `make lint`、`make typecheck` 通过；新增代码覆盖率 ≥80%，并独立检查组合行为覆盖。
- [x] 新增 sync 路由具备管理员鉴权、rate limit、DTO、统一信封、脱敏及真实失败测试。
- [x] reset dry-run/apply 和 migration 在隔离 PostgreSQL 验证，真实目标环境未擅自清理。
- [x] 同图嵌套拒绝、body 条件分支支持、body fan-out 拒绝，三者不混淆。
- [x] 无旧值跨 run/迭代/Send 传播；join 无提前、重复或等待未执行条件分支的问题。
- [x] mirror 更新失败不把 DB 成功保存变为失败；同步不能覆盖更高版本或复活已删定义。
- [x] CONTRACT-v2 §10 相应机器门禁持续通过，不恢复 v1 魔法键、双写或第二套取值语法。

推荐执行命令：

```bash
uv run pytest -m unit tests/unit/workflow
uv run pytest -m unit
uv run pytest -m integration tests/integration/workflow
make lint
make typecheck
```

集成测试必须显式配置隔离测试数据库；不得为了复用先前环境把验收测试指向日常开发库。
测试报告写明实际环境、失败/跳过原因和覆盖率实测日期，不能复制旧 spec 的“全部达成”。

## 15. 人工审阅重点

以下审阅重点已随用户最终确认获批，并经实施与最终独立评审核对（原文见最终评审归档）：

1. §3：最高契约的修订范围，尤其直接嵌套禁用、显式条件 body、预算公式及 reducer 描述。
2. §5：sync 接口、dry-run/孤立项/部分失败，以及并发写入保证。
3. §8–§10：共同末节点、条件分支可见性、未执行节点不进入 collected、新增错误码。
4. §11：清理仅限工作流历史，保留当前定义；旧 pin 预检和关联发布指纹的处置边界。

**获批 Fix-01 范围已实施并通过最终独立审查。** 结论依据是已保存的实现、实际验证及独立评审，
本次文档整理未重跑行为测试。P3–P8 完整交付边界保留；没有对开发/生产目标执行 reset，未 push/merge/deploy。
