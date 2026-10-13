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
