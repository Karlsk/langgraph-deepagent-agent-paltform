# Spec 02 实施账本

- 日期：2026-10-14；目标spec-02-output-contract.md；总体设计D01–D04、CONTRACT-v2及AGENTS.md为基准。
- 产品未上线，无历史兼容；当前schema_version="2"，保留快照/pin/审计，task正式output与chat文本Answer按kind区分。
- 工作区：本地workflow-reimp，基准3ccf1f4a，初始干净；用户此前明确不使用worktree。
- 执行：沿用当前会话实施；最终一次独立代码复核；验收由rdp-verification完成，PG/browser必需fresh，证据持久后才清理/交付。
- 计划：docs/superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md；首次生成、待用户审阅。CONTRACT§4.20为待审增补，现行接口尚未切换。
- 基线：复用刚完成且源码/锁一致的Spec01复验4198unit/1418FE、94.47%及编译/lint/type/build，见preflight/baseline-reference.json；不是Spec02验收。
- 前置：既有G/C/L/X、Loop/Send/Callback/P6门控CLOSED；新SDK/reducer门控仅预探针部分通过，正式Task1仍NOT_RUN。

| 原任务 | 实现/测试位置（计划） | 验收 | 状态 | 证据 |
|---|---|---|---|---|
| O01 | CONTRACT§4.20、test_spec02_experiments.py | 单一当前契约/门控 | 待计划确认 | preflight/ |
| O02/O03 | output_bindings/node_output_contracts/OutputNode | S02-01..05，ref/原类型/runnable | NOT_RUN | 待Task2/3 |
| O04 | output_bindings/validation/topology | S02-06..10，共同写/required | NOT_RUN | 待Task4 |
| O05 | checker/context/base/flow | 统一当前规则，无历史mode | NOT_RUN | 待Task3–5 |
| O06 | store/api/registry/debug/snippet | 精确pin/正文/事务/局部范围 | NOT_RUN | 待Task5/9 |
| O07 | taskOutputs/OutputNodeForm/canvas | 正式output保存运行 | NOT_RUN | 待Task6 |
| O08/O09/O10 | llm_structured/LLMNode/Provider facade | S02-11..16，格式/能力/usage/retry | NOT_RUN | SDK预探针，待Task1/7 |
| O11 | LlmNodeForm/FieldDefEditor/catalog | LLM→output→子流 | NOT_RUN | 待Task8 |
| O12 | 全门禁/PG/browser/review/报告 | 11场景与七维全部PASS | NOT_RUN | 待Task9 |

2026-10-14实施准备：已确定实际触点、任务边界与精确接口，写出计划和待审增补；产品源码未变。下一步用户审阅后执行Task1，不重复确认worktree、产品阶段或执行器。
