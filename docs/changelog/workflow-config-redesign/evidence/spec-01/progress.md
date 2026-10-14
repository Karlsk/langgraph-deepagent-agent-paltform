# SDD ledger — plan: docs/superpowers/plans/2026-10-13-workflow-config-redesign-spec-01.md

2026-10-13 用户确认契约提案与实施计划；本地 workflow-reimp，不使用 worktree。源码基准 f0ec797b，当前纯文档 HEAD 3c284448。基线见 baseline/README.md。

Pre-flight: Tasks 2→4：参数装配与静态参数诊断共用原 config 模型，Task 4 提取模型保留原字段/类导出；Tasks 3→5：完整 DSL 一次安装与描述默认共用创建入口，无接口冲突；Tasks 4→5：NodeDescriptor DTO 与默认生成同源；Task 6 消费以上全部接口和证据。

Ruling: 宿主 build_chat_model 采用显式 workflow_overrides 关键字选项；旧二参调用维持原参数与 SDK 重试，resolve_chat_model 原两参数签名保留 — 用户询问后的说明已约束其他调用者影响 — 若错误会影响 AgentApp/SubAgent 的模型行为，因此测试锁定两条路径。

Ruling: 计划 Task 标题改用脚本识别的 ASCII 冒号；临时 workspace 的 progress.md 链接此持久账本，不维护两份状态 — 消除 task-start 提取差异及唯一证据临时存放风险 — 若错误只影响账本定位，不影响产品语义。

Task 1: in_progress；冻结条款同步。
Task 1: complete (commits 3c28444..c02e590, tests: python -c 'import subprocess; subprocess.run(["git", "diff", "--check"], check=True); print("git diff --check passed")' → git diff --check passed)

Task 2: in_progress；参数、环境绑定、分区和单模型重试专项 RED→GREEN；前端全量 1384 通过；首次 backend 4124 通过/2 失败为旧探索断言仍期待 config hint，按获批实际模型身份修正断言并保留其余隔离/元数据断言，正在完整复跑。
Task 2: complete (commits c02e590..845ef61, tests: uv run --no-sync pytest -m unit -q --durations=10 → 4126 passed, 463 deselected, 5 warnings in 149.32s (0:02:29))

Task 3: Ruling: 输出字段草稿的 semantic-validity 仅承接原阻断级冲突；UNRESOLVED/空行维持 v2 原 warning，语义提示不锁编辑 — 不借 spec 01 收紧 V-23 或空行行为；结构化节点 ref 的实际缺失仍由原保存/预检阻断 — 若错误会影响输出编辑/保存门禁，专项锁定两级状态。

Task 3: implementation_and_checks_passed；源码基准 845ef61；backend 4126、frontend 1407，typecheck/build/token 通过；完整 task-done 与提交收尾中。相关记录见 task-3/README.md。Task 4 尚未开始。
Task 3: complete (commits 845ef61..ffaa055, tests: npm --prefix agent-web run test →    Duration  20.74s (transform 5.48s, setup 8.24s, collect 18.76s, tests 41.89s, environment 23.64s, prepare 7.80s))

Task 4: implementation_and_checks_passed；基准 ffaa055；N06/N07 RED→GREEN，backend 4157、workflow coverage 94.48%、make check 0 errors/0 warnings；原 Loop/SubWorkflow 定位并存，共享参数路径、局部范围和历史 snapshot 回归通过。见 task-4/README.md。Task 5 尚未开始。
Task 4: complete (commits ffaa055..0eeb37f, tests: uv run --no-sync pytest tests/unit/workflow/test_node_descriptors.py tests/unit/workflow/test_node_admission.py tests/unit/workflow/test_node_descriptor_paths.py -q → 28 passed in 1.79s)

Task 5: implementation gates green — N08 authoritative descriptors; FE 1418/127, BE 4158, lint/type/build/token passed; evidence task-5/README.md. PostgreSQL/browser ongoing Task 6, not milestone completion.
Task 5: complete (commits 0eeb37f..30eedc3, tests: npm --prefix agent-web run test -- tests/workflow/node-descriptors.spec.ts tests/components/workflow-node-forms-v2.spec.ts tests/design-tokens.spec.ts →    Duration  2.16s (transform 1.02s, setup 343ms, collect 1.49s, tests 129ms, environment 707ms, prepare 515ms))


Task 6: in_progress；基准30eedc37。2026-10-13 独立fresh终审 Critical0/Important2/Minor0；两项 Important 一次修复，review-red 五用例真实失败，review-green 86通过；最终unit4163/FE1418/PG45、workflow94.47%、真实浏览器通过。报告2026-10-14收口；未再派复审。
Final: fixed historical extra_params admission leak — test_historical_extra_top_p_executes_but_new_submission_is_rejected RED→GREEN，suite4163/4163；PG旧root/旧子pin环境和provider实跑且零写入。
Final: fixed plugin default output runtime contract — test_explicit_plugin_defaults_enforce_the_real_runnable / test_factory_defaults_and_constructor_use_one_registration_snapshot RED→GREEN，suite4163/4163。
Final: fixed Loop choice pointer interception — 浏览器DOM命中pane RED→层叠修复命中按钮且三策略 GREEN；suite1418/1418。
Final: Ruling: revision依据批准的内容hash接口，不设客户端已知值枚举 — 新合法描述revision本应可加载，坏DTO仍拒绝 — 若错误，会接受形状合法但语义与客户端预期不同的新描述；不影响历史执行身份，接口和门禁已有行为测试。
Final: minor (deferred): none。独立终审Declined to judge完整保留于final/independent-review.md；此前P6阶段Minor不属于本次范围。
Task 6: complete (commits 30eedc3..20e89af, tests: uv run --no-sync pytest tests/unit/workflow/test_node_descriptor_review_regressions.py tests/unit/workflow/test_node_descriptors.py tests/unit/workflow/nodes/test_factory.py tests/unit/workflow/nodes/test_llm_node.py -q → 86 passed in 1.14s)

2026-10-14 rdp-verification 再验证：fullunit4163/FE1418通过，但旧provider extra_params max_retries/model_name 的snapshot/coldbuild放行、实际装配失败；S01-11/13验收重开。用户随后明确“修复后commit”，授权Task7补修与复验。原已验收记录保留其时点，新结论以补修证据为准。
Pre-flight Task7：new-submission checker继续拒绝保留键；runtime历史装配保留原合法范围，无新增公开策略参数；model/endpoint/auth/retries不可由extra覆盖。依赖Task2/4接口不变，Task6旧top_p回归扩展同一PG入口。

Task 7: GREEN；35新单元RED失败、PG新增3失败/4既有通过；最小修复后87专项、4198全量unit、48PG通过。独立限定复核C0/I0/M0；74签名/app.main/compile/lint/type通过。已跟踪FE只读导出1418/type/build通过，当前工作区用户未跟踪副本造成typecheck FAIL（TS1109/TS1005，v2IoNodes 2.ts:88），不改用户文件、不宣称整工作区全绿。持久报告history-compat-fix/verification-report.md。
Task 7: complete (commits a72e969..a654d29, tests: uv run --no-sync pytest tests/unit/llm/test_workflow_historical_parameters.py tests/unit/llm/test_llm_store.py tests/unit/llm/test_provider_service.py tests/unit/workflow/test_node_admission.py tests/unit/workflow/test_node_descriptor_review_regressions.py -q → 87 passed in 0.54s)

2026-10-14 上线前文档收口：用户明确产品尚未上线，无兼容性问题；01–04/总设计/导航同步单一当前契约，取消双schema/解释器/转换器及历史兼容门禁。01功能已完成，02–04设计收口但任务未实施。当前工作区全量复验4198unit/1418FE、编译/lint/type/build通过，workflow94.47%；副本已清理，PG/browser沿用指纹一致的此前证据。本次仅文档，当前snapshot路径尚未删除，02 O05负责统一。有效接口集中CONTRACT-v2§4.19；批准提案归档。当前报告prelaunch-closeout/verification-report.md，旧账本条目保留当时语义。
