# Spec 01 七维验收报告（原收口时点）

**对象**：[spec 01](../../../spec-01-node-descriptors-consistency.md)；2026-10-13 验证、2026-10-14 收口；本地 workflow-reimp，无 worktree。基准为总体设计、用户批准提案、实施计划、AGENTS.md 与 CONTRACT-v2 §4.19。产品基线 f0ec797b；Tasks 1–5 截至 30eedc37，最终修复源码的逐文件 SHA256 见 [source-fingerprints.json](source-fingerprints.json)。本报告只关闭 spec 01，02–04 未实施/未冻结。

## 七维结论：通过

| 维度 | 结果与证据 |
|---|---|
| 编译 | compileall app/workflow app/services/llm tests 零退出；make check 的 Ruff、Pyright 0 errors/0 warnings；前端 type-check/build 零退出。见 compileall-final.log、check-closeout-green.log、frontend-typecheck.log.gz、frontend-build.log.gz |
| 单元测试 | 后端 4163 passed、467 deselected（integration 等）、327 warnings，230.25s；strict-markers；前端 1418 passed/127 files，43.16s。backend-final.log / frontend-final.log.gz；无真实网络或 LLM 调用 |
| 功能 | N01–N09、S01-01..13 均有实现和行为证据；真实开发服务器、浏览器鼠标/输入/键盘、正式保存及 runnable fake 调用通过；PG 45 passed，12.10s |
| 接口 | 基线 AST 比较 74 个既有公共签名、22 条 HTTP 路由保持；新增唯一 node-types 路由在动态 ID 前；获批 register_node_type 关键字扩展、build_chat_model workflow_overrides、ValidationContext 尾部字段另按批准提案核对。contracts_check.py / contracts.json / contracts.log.gz |
| 覆盖 | workflow 7093/7508 = **94.47%**（≥80%）；node_configs/node_descriptors 100%，node_types 98.68%；新前端 nodeDescriptors/useNodeDescriptors/v2Deletion 三个核心模块语句/行 100%，分支96.19%。coverage-summary.json，原完整 coverage-final.json.gz；frontend-coverage/coverage-final.json。此 FE 数字不代表整个前端覆盖率 |
| 向后兼容 | app.main 导入成功；5 个纯模块无 app.core/app.services/runtime nodes 依赖；全量旧测试通过；旧 published/root/子 pin 冷暖执行，正文/hash/current mirrors 不变，无执行 INSERT/UPDATE/DELETE。旧二参插件和 v2 容器宽松门禁保留 |
| 性能 | node_types 冷导入无 runtime/client/tool/DB；importtime.log 与冷导入行为测试；最慢 unit 2.43s（<5s），原片段性能断言通过；无全引擎性能收益宣称 |

所有最终命令 exit 0，命令与 raw 压缩校验见 [manifest.json](manifest.json)。独立终审两项 Important 经一次 RED→GREEN 修复，无未解决 Critical/Important/Minor；不重复独立复审。[复核记录](independent-review.md)。

## 任务和语义映射

| 任务 | 实现/验收 |
|---|---|
| N01 | baseline/README.md；批准提案与 CONTRACT-v2 定向修订；UUID/slug/空行行为不退化 |
| N02/N03 | task-2 RED/GREEN；LlmNodeForm 分区、Provider 直接绑定、env 独立状态；fake 装配零值与重试；S01-01..04 |
| N04/N05 | task-3 RED/GREEN；v2Deletion 一次安装、入口/body/output source、引用/模板保留、owner 锁；四入口浏览器文档相等及 Loop 三策略；S01-05..08 |
| N06/N07 | task-4 RED/GREEN；纯描述/注册/checker、API认证/限流/无DB、PUT/preview/build/debug/snippet范围；插件正式 runnable 回归；S01-09..12 |
| N08 | task-5 RED/GREEN；服务端默认/inputs/output来源、失败重试/请求代次、未知类型禁止创建、同名消歧；DTO fixture 后端一致性测试；S01-10 |
| N09 | 当前最终门禁、独立评审、真实浏览器、一次性 PostgreSQL、七维与原文档收口；S01-13 |

## PostgreSQL：45 项真实执行

隔离容器 codex-workflow-spec01-pg，postgres:17-alpine，127.0.0.1:15449/workflow_fix01_test；fixture 明确校验 URL、live database/user，未触碰已有部署 DB。仅 SQLModel 建表用于既有 schema 测试，无产品数据库迁移。

`test_node_descriptors_history.py` 三种旧配置（顶层 top_p=2、provider extra top_p=0.8、环境 extra top_p=0.8）均覆盖 published v1、父流保存接受旧 pin、子流新增 v2 后继续执行 v1、warm 再执行、独立 registry 冷编译与旧 root；4 次真实 runnable fake 调用，不改正文/hash/version/pin。SQL observer 明确无 INSERT/UPDATE/DELETE。

新增 actual ASGI 链覆盖正式 PUT、无写 preview、精确相同 unknown-type issues、相关 Python debug prepare/execute 和 snippet export/prepare；无关未知节点不阻断局部操作；原快照与当前镜像数据保持且 SQL observer 无后续写入。既有 version_pinning/fix01_persistence 一同通过。见 postgresql-acceptance-final.log。

初次新增测试曾因 fake 断言错把 system 当 user、sandbox 注入名错误、预检 URL 错误失败；原始日志保留，均纠正测试夹具，未隐藏为产品通过。先前42/44/45的日志分别是验收推进时点，以最终45为准。

## 真实浏览器验收

实际 Vite 产品前端18102 + 实际 FastAPI workflow/provider router18101；browser_spec01 与测试账号仅在本任务内存 SQLite。browser_harness.py 只替换 auth、DB、模型/工具外部端口；正式模型装配、LangGraph runnable、保存/预检路径仍运行。Fake 工具不执行、Fake 模型不访问网络；不接真实 provider 密钥。

- Agent max_iterations=7 → advanced extra_params seed=19 → USER 提示词连续编辑 → 保存/重载，所有字段保留（browser-before.json / browser-after-reload.json）。
- 两个 provider 的 model_id 均 same-model；先环境状态/执行，再显式 alpha/shared、beta/shared 保存重载。六个 fake 调用记录为 env 两次、alpha/beta 各两次；SDK max_retries=0，React seed19 保留。browser-fake-calls.json 与 browser-provider-selection.png / browser-final.png。
- 右键、面板、键盘删除 agent 的完整文档逐值一致；entry_point空、other 的 ref原值与 workflow.outputs 保留；确认显示失效路径。批量键盘 Enter/Control+Enter 多选、Delete 一次确认删除2节点，空草稿仍可编辑。browser-delete-*.json。
- Loop 取消正文相等；保留成员只删 loop与关联边，不补边；同时删除3节点得到空草稿；鼠标遮挡修复后完成。browser-loop-*.json。
- 无效节点 JSON 原文本保留，关闭与保存被阻止；修复原 JSON后关闭重开 Provider不丢；用户也有显式放弃入口。并未声称能关闭带语法错误的弹窗。browser-invalid-draft.txt/.png。
- 同名 Shared 的变量选项显示 type/key，实际选 agent.result 的 ref 存完整 nodes/agent/outputs/result。browser-variable-selection.json。

console/network持久保留。早期夹具端口前缀、缺 fake tool resolver、重启内存 DB导致旧run/task补读404属于验收配置过程；最终保存/试运行成功。浏览器观察到既有 ElementPlus 宽度警告，无最终产品JS异常。build保留既有chunk-size提示；backend coverage带Pydantic等327 warnings，均未降门槛或改warning设置。没有真实LLM评测或全量integration宣称。

## 模型参数历史变化

temperature仍0.7，显式0保真；OpenAI max_tokens/top_p现在真实传入，Anthropic max_tokens仅None用4096、显式0不替换；provider保持max_completion_tokens映射，top_p/extra生成项开始透传。extra与显式/保留键冲突的新提交给精确字段诊断，旧extra top_p表示不因新增准入规则拒绝。工作流SDK重试为0，tenacity为唯一单模型重试；React工具不重放；普通AgentApp/SubAgent旧二参宿主模型构造行为保持。实际response/client身份用于model和审计，调用间不共享。

v2 list/无fields object/json 原节点检查不收紧；workflow 输出检查仍独立。历史 defaults不按revision重新解释；factory优先保留DSL声明和既有构造默认，明示插件描述只填空缺契约，旧二参注册不推测默认。不涉及schema3、真实output节点或旧数据改写。

## 裁决与遗留

完整自主裁决见 [执行账本](../progress.md)，终审 Declined to judge 原项见 independent-review.md。revision遵守已批准内容hash定义，不增设客户端固定值白名单；未发生新的契约变更。Deferred minors：无。spec02–04继续等待各自批准/实施。工作留在本地分支，无push/merge/deploy；验收证据持久后清理本任务容器、服务器及scratch，保留用户无关改动。

收口新增只读 contracts_check.py 最初因证据脚本使用 assert 触发 Ruff S101（check-closeout.log，exit2）；改为显式检查后 check-closeout-green.log 通过。该变化不影响产品和已完成全量测试。


**2026-10-14 后续再验证已发现本文历史覆盖遗漏并完成补修**：最新参数兼容、4198unit/PG48/独立限定复核及当前工作区前端副本错误限制，见[后续补修报告](../history-compat-fix/verification-report.md)。本报告的旧结果保留其实际执行时点，不能单独用于宣称当前全部历史输入或当前工作区均通过。
