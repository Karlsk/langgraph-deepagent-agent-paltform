# SDD ledger — plan: docs/superpowers/plans/2026-10-13-workflow-config-redesign-spec-01.md

2026-10-13 用户确认契约提案与实施计划；本地 workflow-reimp，不使用 worktree。源码基准 f0ec797b，当前纯文档 HEAD 3c284448。基线见 baseline/README.md。

Pre-flight: Tasks 2→4：参数装配与静态参数诊断共用原 config 模型，Task 4 提取模型保留原字段/类导出；Tasks 3→5：完整 DSL 一次安装与描述默认共用创建入口，无接口冲突；Tasks 4→5：NodeDescriptor DTO 与默认生成同源；Task 6 消费以上全部接口和证据。

Ruling: 宿主 build_chat_model 采用显式 workflow_overrides 关键字选项；旧二参调用维持原参数与 SDK 重试，resolve_chat_model 原两参数签名保留 — 用户询问后的说明已约束其他调用者影响 — 若错误会影响 AgentApp/SubAgent 的模型行为，因此测试锁定两条路径。

Ruling: 计划 Task 标题改用脚本识别的 ASCII 冒号；临时 workspace 的 progress.md 链接此持久账本，不维护两份状态 — 消除 task-start 提取差异及唯一证据临时存放风险 — 若错误只影响账本定位，不影响产品语义。

Task 1: in_progress；冻结条款同步。
Task 1: complete (commits 3c28444..c02e590, tests: python -c 'import subprocess; subprocess.run(["git", "diff", "--check"], check=True); print("git diff --check passed")' → git diff --check passed)

Task 2: in_progress；参数、环境绑定、分区和单模型重试专项 RED→GREEN；前端全量 1384 通过；首次 backend 4124 通过/2 失败为旧探索断言仍期待 config hint，按获批实际模型身份修正断言并保留其余隔离/元数据断言，正在完整复跑。
Task 2: complete (commits c02e590..28587b1, tests: uv run --no-sync pytest -m unit -q --durations=10 → 4126 passed, 463 deselected, 5 warnings in 149.32s (0:02:29))
