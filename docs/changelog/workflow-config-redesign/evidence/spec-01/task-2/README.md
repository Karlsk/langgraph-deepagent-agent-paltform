# Task 2 — N02/N03

参数/分区/模型绑定回归 RED 见 backend-red.log、conflict-red.log、frontend-red.log；ReAct 工具执行后 503 单模型重试 RED 见 react-red.log.gz。测试全部 fake，无真实 LLM/工具副作用（工具仅写测试数组）。

GREEN：专项 128 通过（backend-green.log），并发本地身份补充通过（concurrent.log）。最终完整 backend unit 4126 通过/463 deselected，149.32 秒，exit 0（backend-unit-final.log）；frontend 1384 通过/125 files，25.72 秒，exit 0（frontend-test-summary.log，完整日志 gzip 可还原）；make check 0（check-final.log），frontend type-check 0（frontend-typecheck.log）。五条已有/新增真实 ReAct 配方测试触发同一弃用警告，本次不迁移配方。

首次全量两处失败为旧 P6 探索断言仍期待配置模型名，按获批契约更新为已解析 offline client 身份；其余上下文/迭代/审计隔离断言保留。历史性能证据未覆盖，本次观测副本保存在此目录。

兼容：temperature 默认 0.7 保持；Anthropic 仅 None 用 4096，显式 0 透传；OpenAI env 的 max_tokens、两路径 top_p 和 provider 额外生成项开始生效。Provider 仍采用原 OpenAI 兼容 client。SDK retries=0 仅 workflow_overrides 路径；AgentApp/SubAgent 二参调用保持全局 retries 和原参数装配。重复/保留 extra 参数明确失败。模型身份由调用局部 client/response 传递；ReAct 保持原 graph/工具/回调，仅模型调用边界 tenacity 重试。

自查：无新节点/DB/schema/调度改动；保留原 build_chat_client、ChatModelFactory、resolve_chat_model 签名；子表单合并仅清所属键，未知键保真；目录仅缓存成功、有失败重试和请求代次守卫。共享 checker 及精确静态字段诊断将在 Task 4 接入。
