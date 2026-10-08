# P6-02 临时单节点调试 · 书面设计

> 2026-10-08当前状态：**获批P6-02范围已实施、独立复核并完成[七维验收](../../changelog/workflow-reimp/evidence/p6-02/verification-report.md)**；六项非阻塞Minor保留，原稿51257b8批准来源不变。
> 十三项行为/架构A/五部分确认见[P6决策](../../changelog/workflow-reimp/p6-progress.md)。获批独立计划Task0 EXP与TC-01..07已闭环，源码7c8620dd。
> 当前最高权威：[CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md) v2.6.2。接口字段、诊断、任务卡和 DoD 的唯一细则见 [P6-02 spec](../../changelog/workflow-reimp/spec-p6-02-single-node-debug.md)；本稿解释架构和取舍，不建立第二份字段契约。
> 历史开工基准workflow-reimp@5a3d2ad；继续当前分支，逐项子代理实施/独立复核；本项未新增数据库迁移，未push/merge/deploy/reset，P6-03另行设计批准。

## 1. 用户要解决的问题

用户希望在画布中测试一个节点的配置和实际效果，无需先运行整个工作流，也无需为临时试验保存一个新定义版本。输入仍是节点原来的模板和 ref，用户给未运行上游的数据填写样例，执行结果能显示所选节点及其实际子流的过程。

例如节点原输入为 `"总结：${nodes.fetch.outputs.text}"`，用户填写路径 `["nodes","fetch","outputs","text"]` 的样例 `"测试材料"`。正式解析器得到 `"总结：测试材料"`，不改写表达式，不执行 fetch，也不改变 fetch 的任何数据。样例中的 `${...}` 和 `{ref: ...}` 都只是数据，不再求值。

调试成功只能证明该节点在这些样例上的执行结果；整个草稿是否可保存、发布、所有分支能否完成输出，仍由正式入口完整验证。

## 2. 执行方案与取舍

| 方案 | 做法 | 取舍 |
| --- | --- | --- |
| **A · 隔离执行入口（用户已选）** | 请求专属变量池、新建正式节点，通过 BaseNode Runnable 执行；子流交给请求专属 registry，注入内存 recorder | 不必伪造整流输出或重写原表达式；需明确目标校验、模拟 body 游标和运行上下文装配，并用专项 EXP 证明 |
| B · 临时单节点 LangGraph | 将选中节点重组成一个临时工作流，填入替身后编译运行 | 可复用整图调度，但必须改变原拓扑来引导引用、重构工作流最终输出；容易把“相关作用域”误判为该临时图的作用域，增加维护分支 |

A 的执行入口必须调用正式 `build_runnable`，不能调用节点 `execute` 绕过输入解析、输出闸门、NodeMeta、audit callback、tracing 或 deadline。复用工厂和模板不等于直接复用全局 registry 的可变定义与缓存。

## 3. 组件与依赖方向

```mermaid
flowchart TD
    UI[节点面板：草稿与样例] --> API[管理员 API：prepare / debug]
    API --> Facts[宿主：只读定义、版本、能力事实]
    Facts --> Target[引擎：目标校验与引用规则]
    API --> Service[宿主：请求生命周期与隔离依赖]
    Service --> Entry[引擎：single_node 私有入口]
    Entry --> Node[正式工厂与 BaseNode Runnable]
    Node --> Child[请求专属 registry：钉选子 task]
    Node --> Recorder[请求专属内存 RunRecorder]
    Child --> Recorder
    Recorder --> Projection[宿主：脱敏与有界投影]
    Projection --> API
    API --> UI
```

| 层 | 职责 |
| --- | --- |
| schema | 宿主专用 HTTP DTO，直接引用 DSL；不复制 RunResult，不让引擎依赖宿主模型 |
| API/服务 | 权限、限流、真实请求字节限额、只读事实装配、worker 生命周期和响应；使用现有统一信封 |
| 引擎目标校验 | 提取实际引用、证明原作用域合法、校验所选配置/值与执行闭包；复用 validation/resolver 私有规则，不在 API 重写规则 |
| 引擎执行入口 | 设置一次请求的身份、变量池、上下文与期限；新建正式节点，通过 Runnable 执行；finally 复位 |
| 局部 registry | 子流按不可变 pin 运行，复用正式编译器、完整子流校验与嵌套限制；不修改全局定义/编译缓存 |
| 内存 recorder/投影 | 以冻结 RunRecorder 端口收集实际身份和父链；不注入 DB recorder；共享正式脱敏规则，收集时控制容量 |
| 前端调试面板 | 准备输入、填写类型化样例、执行一次、显示结果与子流树；状态仅在本次组件内存中 |

provider、工具和 tracing 依赖仍由宿主装配。读取配置事实与实际调用分开，数据库事务不能持有到外部模型/工具调用结束。引擎不 import app.core，不新增持久化表或公开执行端口，不改冻结数据类。

## 4. 准备与执行的完整路径

prepare 接收完整未保存草稿，先做基本 DSL 模型解析，再检查所选节点与相关作用域。只读装配相关事实，将需要的子流版本固定下来，返回隔离规范化草稿、hash、依据版本、引用要求和本次 limits。它不运行节点、探测真实模型、创建审计或保存草稿。

execute 接收该隔离草稿、hash、样例和必要上下文；也允许未调用 prepare 的客户端提交等价且已 pin 的请求。它重新读取事实、复核目标与实际子流、校验 hash/样例/权限。任何缺失或非法值都在节点启动前返回定位问题，不能靠 hash 跳过校验，不能执行到中途再补跑上游。

执行装配完成后，释放读事务，建立本次 identity/deadline、内存 recorder 和局部 registry。根 run 从所选 Runnable 开始；实际子 task 按 pin 经正式 registry 完整运行。最终一次返回终态、脱敏输出、耗时和已收集过程；随后释放服务端内存。

根草稿依据的保存版本必须真实存在，但可以是旧版本；返回明确标识 temporary_draft/base_version，不冒充已保存的新版本。prepare 自动 pin 只改本次快照，不覆盖画布。执行时不再选“最新”，并发 PUT/publish 不改变装配完毕的副本。

## 5. 局部校验与替身

局部校验作用于**原草稿**。它不重排节点、补边、删除分支或将缺失上游视为已产生输出。合法性仍由原拓扑、保证已产出规则、声明类型、loop 和子流边界证明。无法可靠证明相关作用域时返回具体问题，不猜测。

无关节点的错误配置、未连接、不可用子流和根最终输出未完成不阻断；整个草稿基本 DSL 解析错误，以及确实影响所选 key/引用/body 归属的结构歧义仍阻断。不能先跑完整校验再丢掉错误列表，那样会把无关能力装配和不可靠作用域一起隐藏。

替身只为实际合法的业务引用提供值：workflow input、上游 outputs/meta、合法 output/state 等。config 取本次草稿，声明的环境变量/secret 按宿主正式规则解析；运行 ID、trace ID、开始时间由服务端生成。这些来源不能被 binding 覆盖，也不返回已解析密钥。

相同路径只填一次；如果原表达式同时读取 object 及其字段，面板依据 binding_path 填一次完整 object。只读取一个合法子字段时无需补全未引用兄弟；引用完整 object 时完整字段契约生效。必填、默认、null、bool/number、json 黑盒和深副本语义沿用正式规范。

loop 外只能读取 loop 对外 collected，不能把 body outputs 注入为“合法上游”。body 单节点使用模拟轮次（默认 0）；foreach 真正读取 item 时提供样例，while 无 item。调试不能执行 loop 的其他成员。模拟游标还必须进入真实 NodeMeta/执行身份，不能只有 VarPool 读值看起来正确。

chat 历史是本次输入样例，只在确实需要时提供，复用 P5 的 history/history_text 和 memory 开关/窗口规则；不读写真实会话。子 task 只接收已解析 inputs_mapping，不能继承根替身、chat 历史或根 loop 游标。

## 6. 内存过程、安全与容量

“临时”指调试基础设施不保存定义、审计、镜像、Valkey、聊天或 checkpoint。所选 HTTP/模型/工具仍按正式能力执行，其业务副作用不会自动撤销；已有 LLM tracing 仍启用。测试用假能力和离线 exporter，不访问真实 LLM/外网。

一个请求的 recorder 覆盖根、所有实际子 run 和节点 activation。重复 key、loop 轮次、并行 Send 使用实际执行身份配对，不能以 node_key 覆盖前一记录；React 内部工具调用不伪造为额外画布节点。root/child 关联使用正式字段，树不完整时直说不完整，不拼造父节点或 finish。

输入默认 2 MiB、过程默认 1,000 次节点执行及 2 MiB 脱敏投影、最终输出另留 2 MiB。阈值部署可调；实际入站字节解码前检查，不只看 Content-Length。过程在收集时限额，超限停止接纳或省略大 payload，业务继续按原限制运行；有界保留根身份、真实终态、错误摘要和缺失标记。

单文本沿用正式审计截断，outputs/error 为 10,000 字符；投影标明截断/整体省略/非 JSON 值。展示处理不改变原节点输入、输出闸门或子流实际入参。记录器故障不将成功业务改成失败，仍返回真实终态并标过程不完整。上述限额不等于 Python 对象大小或第三方 SDK 的硬内存限制。

## 7. 超时、断线与错误

总预算是部署上限（默认 600 秒）与草稿 features.timeout 的较小值，子流/节点的更短限额仍生效。采用单调时钟和正式执行边界检查；已开始同步调用无法保证立即中断，返回后超期必须 failed/TIMEOUT。React 内部次数和工具自身限制继续生效，不伪称所有调用在预算到点已停止。

授权/输入错误开执行前为 4xx，装配整体不可用为 503。启动后的业务失败返回 HTTP 200 的已处理结果，data.status=failed，包含脱敏错误、耗时和已收集过程。宿主无法形成协议响应仍可 500；不能因此自动重跑。调试 HTTP 200 与正式任务异常映射的差异必须先写入最高契约。

断线、abort 或关闭面板不会取消已启动的执行。宿主跟踪 worker 到真正结束后释放内存，无补读、后台查询或自动重新运行。前端显示“结果未收到”，不能推断服务端成功、失败或已取消。进程退出也不提供调试恢复承诺。

## 8. 前端流程与迟到响应

面板新增“临时调试”：准备 → 按引用要求填写样例与必要上下文 → 执行 → 结果、耗时、可展开子流过程。loop 容器提示完整 task 试运行；未知节点可继续编辑，但明确当前不可调试。

prepare 的归一化草稿/pin/hash 仅用于当前面板执行，不覆盖画布，不触发 PUT。请求经过统一 request.ts，使用本次 limits 的预算加交付余量，关闭执行请求的自动认证重发；其他业务默认策略不改变。一次点击只启动一次，不与正式 task SSE 的画布实例合并。

草稿修改、换节点、换工作流、关闭或 unmount 使请求代次立即失效。旧 prepare/execute 的 success 与 error 都不得修改当前面板。输入/结果只在组件内存中，不进入浏览器存储、URL 或长期审计查询。明确区分 failed、未收到结果、文本截断、结果省略和过程不完整；失败部分输出只标诊断。

## 9. 门禁、验收与交接

书面审阅已覆盖 spec §2 的定向契约增补：局部校验适配、临时根定义、内存 recorder 和调试专用 HTTP 结果语义；用户于 2026-10-02 批准，现已回写 CONTRACT v2.6.2。[独立实施计划](../plans/2026-10-02-workflow-p6-02-single-node-debug.md)已另获用户批准。

执行器前增加 EXP-P6-02：当前真实依赖下证明 Runnable callback/离线 tracing/线程上下文、body metadata、active-definition 到 pinned child registry、deadline/finally reset。关闭后方可编码依赖执行器；历史 SSE/Send EXP 不能替代本次证明，EXP 也不能替代最终产品验收。

后续计划按 spec 的七张 TC 卡拆分，由主代理依次派发实施者、契约及质量复核者。保留 RED/GREEN 原始命令、源快照、复核问题和裁决代价；最终整段独立复核，不让实施者自行缩范围或提高测试数量来替代验收。

验收必须覆盖五类节点、body、引用/类型、钉选子流、并发隔离、异常复位、断线、soft timeout、字节/条数限额、脱敏和前端迟到响应。真实隔离 PostgreSQL 加 SQL/端口证据证明调试无定义/审计/状态写入；假模型/工具及真实 SDK 离线 tracing 证明正式执行链。后端固定响应样例驱动前端组件联测。

按项目执行每卡 unit/lint/typecheck，前端相应测试/类型/构建，最终同快照全量与相关实库回归、公共签名/依赖比对、新增可执行覆盖率至少 80%、七维 rdp-verification。报告保留真实失败和环境限制，不声称平台或生产性能已验证。

证据持久保存在 spec 约定的 evidence/p6-02 目录，核对可读性后再清理本次临时 workspace。验证后同步原 spec、进度和导航，再交付分支；不提前 push/merge/deploy。P6-03 snippet 不随本稿提前设计、编码或关闭。

## 10. 本次书面自查

- 十三项行为、架构 A、五部分确认已映射到 spec；旧落库/短 TTL 目标保留历史边界，并明确被请求内存策略替换。
- DTO 细则只在 spec；本稿不复制冻结类，既有正式入口、公共签名、数据表与 retention 不变。
- 明确“所有相关 pin”而非无关子流可用性；明确 item 仅在需要时填写；binding_path 消除父子输入歧义。
- 发现统一请求层现有 401 自动重发，已将调试执行显式禁重发列入规格，避免与用户“不得自动重跑”冲突。
- 过程/结果总容量与单文本上限分开；投影标记和身份配对也有界，非 JSON 值不能破坏终态；不承诺硬内存或硬取消。
- 原稿/定向增补/独立计划已获用户批准；当前EXP/TC-01..07、整段与唯一限定复核及七维验收闭环。M2–M7六项Minor与历史证据限制如实保留；当前完整HTTP契约通过，M7任意越界索引过滤未修完。唯一验收状态见[报告](../../changelog/workflow-reimp/evidence/p6-02/verification-report.md)。
