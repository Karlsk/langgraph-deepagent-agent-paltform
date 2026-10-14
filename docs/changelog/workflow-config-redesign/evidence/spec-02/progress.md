# SDD ledger — plan: docs/superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md

# Spec 02 实施账本

- 日期：2026-10-14；目标spec-02-output-contract.md；总体设计D01–D04、CONTRACT-v2及AGENTS.md为基准。
- 产品未上线，无历史兼容；当前schema_version="2"，保留快照/pin/审计，task正式output与chat文本Answer按kind区分。
- 工作区：本地workflow-reimp，基准3ccf1f4a，初始干净；用户此前明确不使用worktree。
- 执行：沿用当前会话实施；最终一次独立代码复核；验收由rdp-verification完成，PG/browser必需fresh，证据持久后才清理/交付。
- 计划：docs/superpowers/plans/2026-10-14-workflow-config-redesign-spec-02.md；2026-10-14用户明确“确认”，计划与CONTRACT§4.20获批；当前会话实施，Task 1进行中。
- 基线：复用刚完成且源码/锁一致的Spec01复验4198unit/1418FE、94.47%及编译/lint/type/build，见preflight/baseline-reference.json；不是Spec02验收。
- 前置：既有G/C/L/X、Loop/Send/Callback/P6门控CLOSED；新SDK/reducer门控CLOSED：真实SDK与StateGraph离线8项通过；Task1全量unit/check及文档提交仍进行中。

| 原任务 | 实现/测试位置（计划） | 验收 | 状态 | 证据 |
|---|---|---|---|---|
| O01 | CONTRACT§4.20、test_spec02_experiments.py | 单一当前契约/门控 | Task1完成；跨链路待后续 | preflight/ |
| O02/O03 | output_bindings/node_output_contracts/OutputNode | S02-01..05，ref/原类型/runnable | Task2实现；runnable待Task3 | 待Task2/3 |
| O04 | output_bindings/validation/topology | S02-06..10，共同写/required | NOT_RUN | 待Task4 |
| O05 | checker/context/base/flow | 统一当前规则，无历史mode | NOT_RUN | 待Task3–5 |
| O06 | store/api/registry/debug/snippet | 精确pin/正文/事务/局部范围 | NOT_RUN | 待Task5/9 |
| O07 | taskOutputs/OutputNodeForm/canvas | 正式output保存运行 | NOT_RUN | 待Task6 |
| O08/O09/O10 | llm_structured/LLMNode/Provider facade | S02-11..16，格式/能力/usage/retry | NOT_RUN | SDK预探针，待Task1/7 |
| O11 | LlmNodeForm/FieldDefEditor/catalog | LLM→output→子流 | NOT_RUN | 待Task8 |
| O12 | 全门禁/PG/browser/review/报告 | 11场景与七维全部PASS | NOT_RUN | 待Task9 |

2026-10-14实施准备：已确定实际触点、任务边界与精确接口，写出计划和待审增补；产品源码未变。用户已确认，执行Task1，不重复确认worktree、产品阶段或执行器。

## Approval and pre-flight

用户2026-10-14“确认”：批准0151be36所呈现计划与§4.20；保留当前分支、不使用worktree，按任务执行和本地提交。

| Tasks | Producer / consumer | Finding |
|---|---|---|
| 2→3/4/5/6/7/8 | effective contracts, detached normalization, OutputStaticIssue | 一致；子流pin先准备；pure modules不反向import validation |
| 3→4/7 | validate_field_values, output node contribution | 一致；不补default；task独立冲突reducer，chat保留更新reducer |
| 4→5 | output writer / required proofs | 一致；共用拓扑有效边和guaranteed_completion_groups |
| 5→6/8 | normalized DTO and one current checker | 一致；snapshot/hash不可变，局部debug/snippet范围保留 |
| 6→8 | setOutputBinding/removeOutputBinding | 一致；正式Node，ui_layout只存展示 |
| 2→7 | split LLM/React config and omitted sampling | 一致；共同client helpers接受LLMConfig|ReactConfig |
| 7→8/9 | resource capability, structured result/raw usage | 一致；资源技术元数据不发送给SDK；格式校验在重试之外 |
| 1–8→9 | final evidence / independent review | 一致；先持久证据再清理资源，fresh PG/browser验收 |

Task 1: offline experiments 8/8 PASS；make check 0 errors/0 warnings PASS。首轮lint仅缺4个测试docstring，纠正后通过，原始输出保留。基线production sources/lockfiles再次核对无变；全量unit进行中。

Task 1: pre-commit全量unit 4206 passed / 470 deselected / 5 warnings（164.21s），make check PASS，diff与全部相关文档链接PASS。性能测试产生的三个旧证据已备份到preflight后恢复原字节，未混入本任务提交。
Task 1: complete (commits 0151be3..c95dd76, tests: uv run --no-sync pytest tests/unit/workflow/test_spec02_experiments.py -v → ============================== 8 passed in 0.31s ===============================)

Task 2: Ruling: 提前修复Provider facade的空override分派及宿主LLM/ReAct共享准入的类型判断 — 本阶段省略采样会把workflow override变为{}，原truthiness误走普通SDK重试路径；拆配置后React不再是LLMConfig子类，原isinstance让MCP/provider安全检查提前返回 — 若错误会改变普通调用SDK重试或漏掉资源准入，保留None普通路径并以真实调用/权限专项覆盖。Task5/7不得重复这两处修复。
Task 2: 首轮全量unit 97 FAIL/4158 PASS；失败原始输出保留。原因分类：空workflow overrides误走普通SDK；React宿主类型判断绕过资源准入；过时LLM自定义字段/固定0.7与4096/旧top_p范围夹具；descriptor fixture/schema未同步。逐类纠正，不跳过安全回归。

Task 2: 4256 unit PASS（159.19s），frontend1418/type/build PASS，make check PASS，新核心82%覆盖。三类行为RED→GREEN与全量失败纠正原始结果保存task-2/；本地提交后task-done复跑专项。下一步Task3正式output runnable与统一运行检查。
