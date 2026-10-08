# P6-02 临时单节点调试：七维验收报告（收口中）

**验证对象**：[spec-p6-02](../../spec-p6-02-single-node-debug.md) §8/9，TC-P6-02-01..07；最高依据 [CONTRACT-v2](../../CONTRACT-v2.md)。
**快照**：产品范围 `f35d569..30c61528cd9d589b977c66be18fb06264e1d4a6b`，当前分支 `workflow-reimp`。本报告是主控制器验收记录；不以作者自检代替独立复核。
**当前总体状态：NOT_RUN**。Task7 两席 SPEC/QUALITY 均已批准；[整段独立复核](reviews/final-code-review.md)已完成（C0/I0/M8），主控制器决定用唯一最终修复波关闭 M1/M7/M8，其余五项显式保留。最终修复的限定复核、受影响门禁及正式裁决尚未完成，组合 DoD 保持未关闭。本文在这些门禁关闭后更新；以下已完成检查保留实际执行和适用性边界。

## 七维检查

| 维度 | 当前状态 | 当前实际证据 | 剩余门禁 |
| --- | --- | --- | --- |
| 编译 | PASS | [compile](task-7/compile-final.command.json)、[lint](task-7/lint-final-3.command.json)、[backend typecheck](task-7/typecheck-final.command.json)、[forced frontend type](task-7/frontend-typecheck-final.command.json)、[build](task-7/frontend-build-final-2.command.json) 均 exit0；对应原始 `.log` 保留 | 新修复若影响本项须更新适用证据 |
| 单元测试 | PASS | [backend unit](task-7/unit-final-2.log)：3588 passed、442 deselected、318 warnings；[frontend](task-7/frontend-final-2.log)：93 files、968 tests passed | 原始警告单列，不等于 warning-free |
| 功能 | NOT_RUN | [PG 产品链](task-7/product-final-sequential.log)：24 passed；真实 router/正式 Runnable/子图/SDK 离线能力与 [mounted frontend](task-7/frontend-cross-path-2.log) 联测通过 | 当前完整语义的整段独立复核、controller逐项裁决待完成 |
| 接口兼容 | NOT_RUN | [源码/接口检查](task-7/source-coverage-audit.json)：冻结 ports/DSL/models 与基准相同，实际已有 public 签名、别名、binding、默认值与 async kind 未变；新增 engine→host/function-local imports 为0 | 整段独立检查和未决项裁决待完成，不改契约迎合实现 |
| 覆盖率 | PASS | 根 [独立覆盖证书](controller/task7-coverage-check.json)：后端新增1585/1643（96.47%），前端307/307（100%），每个受影响文件≥80；后端整体89.29%，前端整体行90.46% | 基准为完整实现范围，不用全仓平均掩盖新增缺口；Task7 无新增产品执行行 |
| 向后兼容 | NOT_RUN | [protected broad](task-7/broad-integration-final-integration.log)：362 passed，完整 workflow integration 加三份指定 agent chat/SSE 用例；当前 full-unit/frontend 无失败 | 整段共享接口/行为影响最终复核及遗留问题裁决待完成 |
| 性能 | PASS | [离线规模与生命周期](task-7/performance.json)：同768-byte payload，128/1024 activations × 并发1/4；上限后1000次拒收计账/集合不增长，pending/reserved归零；四workers完成且collectors释放 | 不验证生产LLM延迟、平台摄取、部署SLO或RSS硬上限 |

## 同快照、执行顺序与原字节

根 [源码证书](controller/task7-source-check.json) 验证49次历史命令的1,820,317条执行前引用、33,802个完整源码快照、原始输出与9项原字节迁移。11份最终命令输入与当前受影响源码一致；七项演化仅为证据文件，一项明确作用域差异是旧后端 typecheck 不加载的前端 fixture loader，当前 forced frontend type/build 单独验证其字节。依赖、guard和命令参数/环境保留在原始记录，不输出凭据。

最终重型时间链为 frontend-final-2 → frontend-build-final-2 → unit-final-2 → broad-integration-final → performance-final → product-final-sequential，各 exit0、时间不重叠。先前并行运行是顺序偏差，其真实记录不改写为合规通过。根首个只读校验器因重复文件解析中止143，不作成功证据；优化缓存后的检查0，并核对结束时文件stat/HEAD/gitdiff无漂移；未重跑测试或操作数据库。

## 数据库、失败历史与限制

仅使用经身份核验的既有专用容器 `codex-workflow-p6-db`、标签 `workflow-p6-editor`、`127.0.0.1:15449/workflow_fix01_test`、用户 `workflow_test`、public revision `w9e5c1a7f3d4`。新用例不请求旧清表 fixture；每次仅创建/清理随机 owned schema，debug interval 只读RR、捕获SQL动词/表名并设置写端口spy，registry/表digest与保留public行/对象/sequence指纹前后不变。

[broad-integration-2](task-7/broad-integration-2.command.json) 是真实失败：复制CLI fixture去掉PYTHONPATH，首个dry-run读取保留synthetic行，preflight失败1阻止apply启动；指纹不变不能证明隔离成功。随后validated bootstrap+启动前child env/flags/shell负例、EMPTY OWN schema真实reset dry-run/apply与native/async/pool/Alembic证明修正边界，才运行最终broad。原敏感日志仅保留在本地受限ignored档案，公开 [relocation](task-7/privacy-relocations.json) 说明哈希/大小/权限及独立 [脱敏副本](task-7/broad-integration-2-integration.redacted.log)，副本不冒充raw。

失败的缺失环境/停止容器、provider fixture、SSRF默认策略/离线resolver、JSON textarea、隔离startup/driver/child与TS6307检查均保留原exit与源码边界；详情见 [作者报告](task-7/task-7-report.md)。仅精确既有标准PG服务被恢复，没有重建/reset/删除保留数据。legacy reset/lock probe耦合psycopg2，通过验证环境同端点driver归一化运行，不宣称旧路径已有psycopg3兼容。

## 独立复核和遗留账（待最终裁决）

[Task7 SPEC 原文](reviews/task-7-spec-review.md)：Approved、C0/I0/M2。M1为golden回归只比较结果部分稳定字段的未来漂移防护；M2为继承警告账。Task1 indexed serializer filtering、未定位SQLite资源分配、现行React SDK deprecation、EXP No active span、Node/Vue/build提示均保留到整段审查；已定位LLMstore engine ownership和无效constant assertion只按实际限定修复关闭，不声称所有警告已解决。

[Task7 QUALITY 原文](reviews/task-7-quality-review.md)为 Approved、C0/I0/M7；独立保留 golden、SQLite allocation、React弃用、No active span、Node/Vue、bundle和indexed serializer各项。整段 review、所有 CannotVerify 与最终工程裁决尚待写入。生产外部服务、部署Langfuse可见性和生产SLO属于独立环境联调，不在获批离线测试范围内，保持未验证。P6-03/P7/P8不提前关闭。原spec、P6进度、README和CONTRACT状态将在完整验收后统一更新。


## 原任务与 §8 的逐项证据映射（最终修复中）

TC-01..06 原任务门禁已关闭；最终 DTO/夹具/联测修复影响组合快照，受影响最终验收保持 NOT_RUN。整段原审查的跨任务语义判断有效；修复后只复核 fix diff。

| 原条目 | 要求与实现/测试位置 | 证据 | 状态 | 剩余工作 |
| --- | --- | --- | --- | --- |
| EXP-P6-02 | Runnable/SDK/thread/body/child/deadline/reset 技术可行性 | [EXP](../../p6-02-exploration.md)及其中原始独立复核 | PASS | 不替代产品验收 |
| TC-P6-02-01 | workflow_debug DTO、validation/topology；models/validation unit | [Task1](controller/task-1-closure.md)、整段审查 | NOT_RUN | M7 indexed serialization 修复门禁 |
| TC-P6-02-02 | node_debug 只读事实/pin/hash；preparation unit/PG新PUT旧pin | [Task2](controller/task-2-closure.md)、PG24 | NOT_RUN | M8 setup清理及PG门禁 |
| TC-P6-02-03 | recorder/projection身份、完成预留、JSON容量/collector故障 | [Task3](controller/task-3-closure.md)、performance、整段审查 | PASS | 修复若改加载输入则更新适用性 |
| TC-P6-02-04 | single_node 正式Runnable/子task/context/deadline；execution/isolation unit、PG五能力 | [Task4](controller/task-4-closure.md)、整段审查 | PASS | 平台摄取未验证 |
| TC-P6-02-05 | 两管理员入口/worker；API unit、ASGI lifecycle、PG SQL/释放/断线 | [Task5](controller/task-5-closure.md)、PG24 | NOT_RUN | M8 API setup清理门禁 |
| TC-P6-02-06 | useNodeDebug/panel/Designer/request；mounted时序/auth/storage/overlay | [Task6](controller/task-6-closure.md)、前端968 | PASS | M1若改fixture则重查前端适用性 |
| TC-P6-02-07 | 实库readonly→backend golden→mounted；完整门禁/coverage/review/七维/文档 | [作者报告](task-7/task-7-report.md)、整段审查 | NOT_RUN | M1完整比较、fix review/收口 |
| §8 范围 | 五节点/根邻居零执行/body单节点/loop容器及未知相关类型拒绝 | validation/execution unit、PG24、整段scope行 | PASS | snippet/P7/P8未实现 |
| §8 引用与数据 | 原拓扑可见性/ref/template/literal、required/default/null、替身副本/冲突、模拟history | models/validation/preparation/execution unit、整段ref/history行 | NOT_RUN | M7不能改变absent/null |
| §8 契约与能力 | Python main/AST/强制sandbox；动态SSRF；provider/React限制；输出gate/tracing | execution/isolation unit、PG24、整段capability行 | PASS | SDK V2与真实网络另列 |
| §8 子流 | 精确pin/版本并存/删除根/冷registry、task闭包/环/深度/child输入 | preparation/execution unit、PG24独立PUT v2后旧pin v1 | PASS | 不称数据库写压力测试 |
| §8 并发与上下文 | 同key/Send/loop身份、重叠根span/token/reset、异常/短子deadline | recorder/isolation/execution unit、整段concurrency行 | PASS | 不改变软中断限制 |
| §8 无持久化 | SQL/readonly RR/写端口、registry/checkpoint/表digest；全部终态 | PG24、broad362/native及child证明、整段no-persistence行 | NOT_RUN | M8 owner setup/cleanup新证明 |
| §8 容量与故障 | stream UTF8 body±1/伪header、bounded/reservation/非JSON/根真实终态 | API/projection/recorder/execution unit、performance | PASS | retained bytes不是RSS硬上限 |
| §8 交付与UI | 完整fixture/mounted；无重试、600s+15s、迟到不写/storage0 | 前端968/API lifecycle/PG24、整段delivery行 | NOT_RUN | M1字段与身份漂移检测 |
| §8 兼容/性能 | frozen/default/alias/binding/async、依赖/冷import、旧入口及有界规模 | source audit、unit/broad/frontend/performance、整段compatibility行 | NOT_RUN | 修复后适用性/覆盖/静态门禁 |

## CannotVerify 与 Declined-to-judge 的主控制器处置

整段59文件审查及current-source证据关闭此前 scope/ref/default/history、只读事实/释放、auth/rate、trace/context、capacity/nonJSON、迟到响应和 frozen/async consumer 的跨任务 CannotVerify。Task7 CV4由controller源码证书关闭；CV2两席均Approved，但七维/文档仍进行；不声称 reviewer重跑证书/测试。

| 整段明确不判定项 | controller处置与范围 | 状态 |
| --- | --- | --- |
| 1 真实模型/HTTP/MCP/远程Langfuse | 获批offline范围验证真实SDK/exporter/fake正式调用/精确span-token；部署摄取未验证 | N/A（本次范围） |
| 2 生产latency/RSS/SLO/bundle影响 | 当前门槛为collector规模/隔离并发/资源释放；保留M6体积风险 | N/A（生产测量） |
| 3 所有SQLite allocation owners | 日志缺分配栈；已知llm-store修复及M8均不归因剩余314次，明确M2 | NOT_RUN（非必需follow-up） |
| 4 任意未来SQL/subprocess普适沙箱 | 仅controlled scanned/executed命令source；native/async/pool/saver/Alembic/child/public fingerprints已覆盖 | N/A（普适声明） |
| 5 legacy reset psycopg3/未选asyncpg | legacy同端点psy2；正式async是psy3/pool/saver且实际证明，不新增portability承诺 | N/A（未选consumer） |
| 6 旧JSON物化null的历史来源 | 仅保留真实DTO/FieldDef fields_set来源，不猜旧数据是否省略 | N/A（历史复原） |
| 7 未来SDK V2/full golden漂移 | SDK V2保留M3；M1当前增强完整stable golden，修复审查前未关闭 | NOT_RUN（M1）；N/A（未来SDK） |
| 8 controller七维/文档/归档/集成 | 当前报告、DoD/导航、持久可读性及分支提交必需；未授权merge/push/deploy | NOT_RUN（当前收口） |

导航读取曾误用不存在的根 verification-report.md，cat真实exit1，后续读取本文件正确路径；不作无报告/成功证据。一次controller文档helper使用未声明编码的python3遇SyntaxError exit1，解析前未写文件；本次/usr/bin/python3 -I显式UTF-8后才生成补充，不作第一次成功声明。
