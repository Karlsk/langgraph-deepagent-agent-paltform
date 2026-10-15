# Spec 03 实施账本

- 日期：2026-10-15。目标[Spec03](../../spec-03-node-forms-references.md)，总设计、CONTRACT-v2§4.19/4.20及AGENTS.md为现行基准；新§4.21完整增补位于[实施计划](../../../../superpowers/plans/2026-10-15-workflow-config-redesign-spec-03.md)末尾，待批准才同步权威契约。
- 工作区：本地workflow-reimp，基准acd5a24405e19a5623f258004adf6bf953b8d6f2，初始干净；用户明确不使用worktree。
- 产品未上线，当前schema_version="2"；无旧版兼容、转换器或历史迁移；保留快照/pin/审计/SSE/chat history/用户草稿。
- 执行选择继承此前当前会话实施、最后一次独立整段复核；本阶段计划尚待用户审阅确认，不因调用rdp-imp把未存在计划当已批准。未派发实施者或重复复核。
- Spec01/02前置已实现且最新复验通过。[基线记录](preflight/baseline.json)及无损压缩原始输出保存本目录，复用刚执行的结果，不冒充规划阶段新跑。
- 当前：只读调查、计划及§4.21建议、记录用户补充；产品代码/测试未改。state与binding_mode均已确认并同步目标spec；整份计划及§4.21等待用户审阅。

## 确认与未决

| 决策 | 来源 | 状态 |
|---|---|---|
| 当前分支本地开发，不用worktree；产品未上线 | 前序用户明确指令，持续有效 | 已确认 |
| source枚举补state，保留现有状态变量能力 | 用户2026-10-15异步答复“加入state，保留现有能力” | 已确认，目标spec同步；未编码 |
| consumer增加必填binding_mode:ref/template，区分整值类型与模板字符串化 | 用户2026-10-15异步答复“新增binding_mode” | 已确认，目标spec同步；未编码 |
| 十任务计划及§4.21全文 | 本轮形成的具体可审阅成果 | 等待用户审阅，不先实施 |

## 代码事实与工程安排

- 当前POST /workflows/validate接收裸definition；新wrapper会同期更改所有前后端调用，不留两种wire格式。
- catalog已有state，未来节点/互斥/Loop/body/回边可复用validation._RefSite/_RefScope/_check_ref_site和现有拓扑；不会另造算法。
- 当前_load_version_definition把缺失/损坏均抛ValueError；新只读contract服务需精确分类并保持引擎公共异常族/既有loader签名。
- 当前resolver已执行inputs.tools规范名称与config.mcp_servers；MCP为server__tool，builtin裸名。资源表单复用现有API与实际resolver，不增加单tool协议。
- 当前NodeConfigPanel卸载发false，PromptTextarea只尾部插模板，非字符串依赖JSON。字段草稿将上移到页面作用域，按node key+field path保留，非全局状态框架或Spec04history。
- 本阶段不修复基线的SQLite资源警告或重写Spec02旧报告，仅诚实记录；若后续新变更造成回归则在实际任务修复。

## 任务/验收映射

| 原任务 | 实施/测试位置 | 主要语义 | 状态 | 证据 |
|---|---|---|---|---|
| F01 | 计划§4.21；editor_contracts/workflow_editor；EXP与DTO单元 | 当前接口/资源能力 | 待计划批准 | preflight基线、计划 |
| F02/F03 | variable_candidates、validation、picker、字段草稿/值控件 | S03-01..03/20..24 | NOT_RUN | Task2/3待实施 |
| F04 HTTP | HttpNodeForm/response与实际HTTP校验 | S03-09..11 | NOT_RUN | Task4待实施 |
| F04 Python | PythonNodeForm/参数建议/FieldDef | S03-12/13 | NOT_RUN | Task5待实施 |
| F05 | LLM/messages/output表单与SDK离线消息断言 | S03-06..08及输出来源 | NOT_RUN | Task6待实施 |
| F06 | version_contract/API/子流参数与PG | S03-16..19 | NOT_RUN | Task7待实施 |
| F07 ReAct | tools/server资源控件、fake resolver | S03-14/15 | NOT_RUN | Task8待实施 |
| F07 Loop | 模式/成员/条件consumer | S03-20与现有Loop限制 | NOT_RUN | Task9待实施 |
| F08/F09 | 独立整段复核、全门禁、fresh PG/browser、七维与状态 | §7八条验收 | NOT_RUN | Task10待实施 |

恢复顺序：两个DTO决定已确认、计划已完成自审；用户确认计划/§4.21后开始Task1。逐任务RED→GREEN及全量门禁/本地提交；全部范围验证和文档一致后才清理本计划临时资源。
