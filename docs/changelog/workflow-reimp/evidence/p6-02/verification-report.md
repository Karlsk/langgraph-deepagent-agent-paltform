# P6-02 临时单节点调试：七维验收报告

**验证对象**：[spec-p6-02](../../spec-p6-02-single-node-debug.md) §8/9、TC-P6-02-01..07；最高依据 [CONTRACT-v2](../../CONTRACT-v2.md) v2.6.2、获批计划及项目规范。**验收日期：2026-10-08**。
**快照**：完整实现 f35d569..7c8620dd；证据提交76e23c79，分支workflow-reimp。后续收口仅改文档/证据，不改应用/测试。
**总体结论：PASS（获批范围的全部必需项通过，六项非阻塞 Minor 保留）**。逐任务SPEC/QUALITY、一次[整段复核](reviews/final-code-review.md)及唯一[最终限定复核](reviews/final-fix-rereview.md)闭环。限定复核C0/I0/M6：M1/M8关闭，M2–M6延期，M7部分修复且越界嵌套索引筛选仍有真实失败。现有完整HTTP响应/内部顶层排除不使用该筛选；主控制器记录残留裁决，未改契约或宣称零缺陷。

## 七维检查

| 维度 | 状态 | 实际证据 | 限制/下一步 |
| --- | --- | --- | --- |
| 编译 | PASS | [compile](final-fix/compile-delivery.command.json)、[lint](final-fix/lint-delivery.log)、[typecheck](final-fix/typecheck-delivery.log) exit0；[前端强制类型](task-7/frontend-typecheck-final.command.json)/[build](task-7/frontend-build-final-2.log) exit0 | compile检查app；前端原执行由适用性核验采用 |
| 单元测试 | PASS | [最终backend](final-fix/unit-delivery.log)：3605 passed、442 deselected、318 warnings；[frontend](task-7/frontend-final-2.log)：93 files、968 tests passed | offline guard/假模型/工具；警告保留，非warning-free |
| 功能 | PASS | [真实PG产品链](final-fix/product-final-escalated.log)：27 passed（24 PG集成+3纯golden反例）；[mounted联测](task-7/frontend-cross-path-2.log)；下方全部TC及§8有实现/测试/复核证据 | 临时根/五正式节点/子task/无持久化按获批范围验收；P6-03/P7/P8不关闭 |
| 接口兼容 | PASS | [source audit](final-fix/source-coverage-audit.json)：冻结ports/DSL/models相同；公共签名/绑定/别名/async kind无偏差，新增engine→host/function-local imports为0；整段复核覆盖消费者 | 当前HTTP完整DTO契约通过；可选Pydantic索引过滤的M7仍未关闭 |
| 覆盖率 | PASS | [完整范围](controller/final-coverage-check.json)：后端1609/1671=96.29%，前端307/307=100%；每个受影响文件≥80%。[修复范围](controller/final-fix-coverage-check.json)36/40=90% | 后端整体13718/15364=89.29%；前端整体行90.46%、函数77.69%、分支88.55%；分母/未覆盖行/hash见证书 |
| 向后兼容 | PASS | [最终protected broad](final-fix/broad-final-integration.log)：362 passed；native/async/pool/saver/Alembic/reset子进程证明和正式task/chat/SSE/审计回归；全量unit/frontend通过 | legacy reset实际同端点psy2；未声明未选asyncpg/psy3 reset通用兼容 |
| 性能 | PASS | [最终规模/生命周期](final-fix/performance.json)：同768-byte payload，128/1024 activations × 并发1/4；上限后1000次拒收计账不增长；4 workers完成/4 collectors释放/active=0；冷import回归 | 获批离线规模/有界计账冒烟；非生产模型延迟/远程摄取/RSS硬上限/SLO证明 |

## 最终修复、适用性与失败探针

[作者原报告](final-fix/report.md)保留RED/GREEN/最终门禁；其M7修复主张由[限定复核](reviews/final-fix-rereview.md)校正。[越界筛选探针](final-fix/review-out-of-range-selector.log)为真实exit1：标准Pydantic接受长度1列表的索引1并选最后子字段，DTO丢失嵌套selector而触发strict zip异常。这是行为失败，不是环境/测试假设错误；M7明确未关闭。当前HTTP完整序列化（api.py:1675）和内部仅顶层exclude（node_debug.py:601）不触达该用法，用户不能通过请求控制include/exclude；未来selective DTO消费者仍有风险。

根[最终源码证书](controller/final-fix-source-check.json)核验30份原记录、1,077,351条BEFORE引用、33,770个完整blob、18份无损JSON压缩；[适用性裁决](controller/final-fix-applicability-adjudication.json)说明唯一证据helper演化和后续仅单测文件变化。实际DTO/PG夹具/隔离guard/SDK/原golden与有效PG/broad/performance一致；后续selector单测不被这些命令导入/收集，最终unit/static覆盖其最后版本。source-audit helper仅将输入从unit-final改为unit-delivery，不被其他门禁加载；source-audit-delivery捕获并执行了其当前字节。

[前端适用性](final-fix/frontend-applicability.json)核验原968测试/强制type/build消费的17,527项源码/测试/原fixture/package/安装依赖/guard，共165,092,448字节完全相同。因此引用原执行，不冒充重跑；DTO不由前端命令加载，原fixture未改。必要selector补测的多次unit执行均保留真实记录，重型命令顺序执行。

原修复RED只保存603份源码hash、原始失败及部分环境，未完整捕获当时依赖字节/有效环境。全部603记录已有匹配且明确AFTER重建，根核对原path/hash/length；不恢复遗漏的历史依赖事实。当前必需门禁有完整原始BEFORE证据，历史provenance限制保留，不以GREEN冒充旧RED完整性。新增失败探针另有[源码核验](controller/scoped-review-probe-check.json)：37,157份BEFORE输入、PG=0、无漂移，37,154项与已完整核验的source-audit记录相同，三项新/变更helper逐一核验。

## Task7 原快照30c61528的执行顺序与原字节（历史）

文档链接检查曾发现两份最终coverage JSON不存在：controller helper虽接收output_name却仍写旧task7文件，覆盖了原controller JSON。已修正输出路径，重新执行仅源码/coverage交集校验（不跑测试/DB），当前两份证书与原stdout同为1609/1671、36/40。旧Task7 JSON用钉选30c61528的git bytes、原BEFORE hash及原coverage显式AFTER重算，仍1585/1643；原controller JSON字节未恢复，原stdout保留，不能冒充原文件恢复。失败文档检查及两次工具输入解析SyntaxError均不作为成功/产品失败证据。

根 [源码证书](controller/task7-source-check.json) 验证49次历史命令的1,820,317条执行前引用、33,802个完整源码快照、原始输出与9项原字节迁移。11份当时最终命令输入与当时30c61528受影响源码一致；当时七项演化仅为证据文件，一项明确作用域差异是旧后端 typecheck 不加载的前端 fixture loader，当前 forced frontend type/build 单独验证其字节。依赖、guard和命令参数/环境保留在原始记录，不输出凭据。

最终重型时间链为 frontend-final-2 → frontend-build-final-2 → unit-final-2 → broad-integration-final → performance-final → product-final-sequential，各 exit0、时间不重叠。先前并行运行是顺序偏差，其真实记录不改写为合规通过。根首个只读校验器因重复文件解析中止143，不作成功证据；优化缓存后的检查0，并核对结束时文件stat/HEAD/gitdiff无漂移；未重跑测试或操作数据库。

## 数据库、失败历史与限制

仅使用经身份核验的既有专用容器 `codex-workflow-p6-db`、标签 `workflow-p6-editor`、`127.0.0.1:15449/workflow_fix01_test`、用户 `workflow_test`、public revision `w9e5c1a7f3d4`。新用例不请求旧清表 fixture；每次仅创建/清理随机 owned schema，debug interval 只读RR、捕获SQL动词/表名并设置写端口spy，registry/表digest与保留public行/对象/sequence指纹前后不变。

[broad-integration-2](task-7/broad-integration-2.command.json) 是真实失败：复制CLI fixture去掉PYTHONPATH，首个dry-run读取保留synthetic行，preflight失败1阻止apply启动；指纹不变不能证明隔离成功。随后validated bootstrap+启动前child env/flags/shell负例、EMPTY OWN schema真实reset dry-run/apply与native/async/pool/Alembic证明修正边界，才运行最终broad。原敏感日志仅保留在本地受限ignored档案，公开 [relocation](task-7/privacy-relocations.json) 说明哈希/大小/权限及独立 [脱敏副本](task-7/broad-integration-2-integration.redacted.log)，副本不冒充raw。

失败的缺失环境/停止容器、provider fixture、SSRF默认策略/离线resolver、JSON textarea、隔离startup/driver/child与TS6307检查均保留原exit与源码边界；详情见 [作者报告](task-7/task-7-report.md)。仅精确既有标准PG服务被恢复，没有重建/reset/删除保留数据。legacy reset/lock probe耦合psycopg2，通过验证环境同端点driver归一化运行，不宣称旧路径已有psycopg3兼容。

## 独立复核和遗留账

[Task7 SPEC](reviews/task-7-spec-review.md) Approved/C0/I0/M2；[Task7 QUALITY](reviews/task-7-quality-review.md) Approved/C0/I0/M7；整段复核C0/I0/M8；唯一限定复核C0/I0/M6。各原文/哈希/迁移sidecar可读，自检不替代独立复核。完整裁决与代价见[原始裁决](controller/rulings-original.md)。

| Finding | 当前处置 | 风险/后续 |
| --- | --- | --- |
| M1 完整golden比较 | ADDRESSED | 完整响应、身份关联和业务run_id反例/真实PG对照通过，原fixture未改 |
| M2 SQLite ResourceWarning | NOT ADDRESSED，非阻塞 | allocation owners仍缺，保留318条unit警告；后续分配栈调查，GC提示不是归因 |
| M3 React SDK弃用 | NOT ADDRESSED，非阻塞 | 当前真实工具/迭代通过；未来V2须单独迁移/验证等价性 |
| M4 span初始化警告 | NOT ADDRESSED，非阻塞 | 两次pre-root lookup提示仍在；离线关联通过，远程平台未测 |
| M5 Node/Vue配置警告 | NOT ADDRESSED，非阻塞 | localstorage/router/pagination提示保留，mounted/storage证明不等于消除警告 |
| M6 bundle过大 | NOT ADDRESSED，非阻塞 | 主包1114.56kB/gzip368.43kB，>500提示；部署下载/parse未测，后续拆包评估 |
| M7 任意索引过滤 | NOT ADDRESSED，部分修复，非阻塞 | 普通筛选/default保真通过；越界嵌套selector真实失败；当前HTTP不使用，后续单独修复和复核 |
| M8 setup资源所有权 | ADDRESSED | engine获取即try/finally；仅committed own schema清理，异常/真实PG/postcheck通过，不归因剩余SQLite警告 |

六项Minor不替代必需契约检查：没有未解决Critical/Important或当前必需HTTP产品缺口。已知llm-store修复不证明全部资源问题已解决。生产外部服务/平台可见性和RSS/SLO另行联调，P6-03/P7/P8不提前关闭。

## 原任务与 §8 的逐项证据映射

TC-01..07与EXP已完成；原任务、整段及唯一限定复核闭环。下表PASS指获批当前产品要求，M7可选筛选缺陷另列。

| 原条目 | 要求与实现/测试位置 | 证据 | 状态 | 剩余工作 |
| --- | --- | --- | --- | --- |
| EXP-P6-02 | Runnable/SDK/thread/body/child/deadline/reset 技术可行性 | [EXP](../../p6-02-exploration.md)及其中原始独立复核 | PASS | 不替代产品验收 |
| TC-P6-02-01 | workflow_debug DTO、validation/topology；models/validation unit | [Task1](controller/task-1-closure.md)、整段审查 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| TC-P6-02-02 | node_debug 只读事实/pin/hash；preparation unit/PG新PUT旧pin | [Task2](controller/task-2-closure.md)、PG24 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| TC-P6-02-03 | recorder/projection身份、完成预留、JSON容量/collector故障 | [Task3](controller/task-3-closure.md)、performance、整段审查 | PASS | 最终performance已按加载输入刷新 |
| TC-P6-02-04 | single_node 正式Runnable/子task/context/deadline；execution/isolation unit、PG五能力 | [Task4](controller/task-4-closure.md)、整段审查 | PASS | 平台摄取未验证 |
| TC-P6-02-05 | 两管理员入口/worker；API unit、ASGI lifecycle、PG SQL/释放/断线 | [Task5](controller/task-5-closure.md)、PG24 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| TC-P6-02-06 | useNodeDebug/panel/Designer/request；mounted时序/auth/storage/overlay | [Task6](controller/task-6-closure.md)、前端968 | PASS | 原fixture未改；17,527消费输入适用性已核验 |
| TC-P6-02-07 | 实库readonly→backend golden→mounted；完整门禁/coverage/review/七维/文档 | [作者报告](task-7/task-7-report.md)、整段审查 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| §8 范围 | 五节点/根邻居零执行/body单节点/loop容器及未知相关类型拒绝 | validation/execution unit、PG24、整段scope行 | PASS | snippet/P7/P8未实现 |
| §8 引用与数据 | 原拓扑可见性/ref/template/literal、required/default/null、替身副本/冲突、模拟history | models/validation/preparation/execution unit、整段ref/history行 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| §8 契约与能力 | Python main/AST/强制sandbox；动态SSRF；provider/React限制；输出gate/tracing | execution/isolation unit、PG24、整段capability行 | PASS | SDK V2与真实网络另列 |
| §8 子流 | 精确pin/版本并存/删除根/冷registry、task闭包/环/深度/child输入 | preparation/execution unit、PG24独立PUT v2后旧pin v1 | PASS | 不称数据库写压力测试 |
| §8 并发与上下文 | 同key/Send/loop身份、重叠根span/token/reset、异常/短子deadline | recorder/isolation/execution unit、整段concurrency行 | PASS | 不改变软中断限制 |
| §8 无持久化 | SQL/readonly RR/写端口、registry/checkpoint/表digest；全部终态 | PG24、broad362/native及child证明、整段no-persistence行 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| §8 容量与故障 | stream UTF8 body±1/伪header、bounded/reservation/非JSON/根真实终态 | API/projection/recorder/execution unit、performance | PASS | retained bytes不是RSS硬上限 |
| §8 交付与UI | 完整fixture/mounted；无重试、600s+15s、迟到不写/storage0 | 前端968/API lifecycle/PG24、整段delivery行 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |
| §8 兼容/性能 | frozen/default/alias/binding/async、依赖/冷import、旧入口及有界规模 | source audit、unit/broad/frontend/performance、整段compatibility行 | PASS | 当前正式路径/最终门禁及独立复核已闭环 |


## CannotVerify 与 Declined-to-judge 的主控制器处置

整段59文件审查及current-source证据关闭此前 scope/ref/default/history、只读事实/释放、auth/rate、trace/context、capacity/nonJSON、迟到响应和 frozen/async consumer 的跨任务 CannotVerify。Task7 CV4由controller源码证书关闭；CV2两席均Approved，七维/文档已按本报告闭环；不声称 reviewer重跑证书/测试。

| 整段明确不判定项 | controller处置与范围 | 状态 |
| --- | --- | --- |
| 1 真实模型/HTTP/MCP/远程Langfuse | 获批offline范围验证真实SDK/exporter/fake正式调用/精确span-token；部署摄取未验证 | N/A（本次范围） |
| 2 生产latency/RSS/SLO/bundle影响 | 当前门槛为collector规模/隔离并发/资源释放；保留M6体积风险 | N/A（生产测量） |
| 3 所有SQLite allocation owners | 日志缺分配栈；已知llm-store修复及M8均不归因剩余314次，明确M2 | NOT_RUN（非必需follow-up） |
| 4 任意未来SQL/subprocess普适沙箱 | 仅controlled scanned/executed命令source；native/async/pool/saver/Alembic/child/public fingerprints已覆盖 | N/A（普适声明） |
| 5 legacy reset psycopg3/未选asyncpg | legacy同端点psy2；正式async是psy3/pool/saver且实际证明，不新增portability承诺 | N/A（未选consumer） |
| 6 旧JSON物化null的历史来源 | 仅保留真实DTO/FieldDef fields_set来源，不猜旧数据是否省略 | N/A（历史复原） |
| 7 未来SDK V2/full golden漂移 | SDK V2保留M3；M1完整stable golden经限定复核关闭 | PASS（M1）；N/A（未来SDK） |
| 8 controller七维/文档/归档/集成 | 当前报告/DoD/导航/持久可读性已核验；保留当前分支，未授权merge/push/deploy | PASS（当前收口）；N/A（集成发布） |

导航读取曾误用不存在的根 verification-report.md，cat真实exit1，后续读取本文件正确路径；不作无报告/成功证据。一次controller文档helper使用未声明编码的python3遇SyntaxError exit1，解析前未写文件；本次/usr/bin/python3 -I显式UTF-8后才生成补充，不作第一次成功声明。

## 交付与证据归档

继续保留当前分支；未push/merge/deploy/reset，未删除原专用PG/保留数据。完整review/rulings/brief/helpers/命令/raw/source/归档索引在evidence/p6-02；受限原敏感日志仍在ignored本地档案，公开脱敏副本不冒充raw。新broad JSONL审计以[原字节迁移](final-fix/broad-final-audit-relocation.json)保存为可跟踪.jsonl.txt。仅本计划SDD临时目录在持久归档核验/收口提交后清理；其他计划/工作区/服务不清理。P6-03下一步仍须逐项澄清、书面设计/计划批准，不自动编码。
