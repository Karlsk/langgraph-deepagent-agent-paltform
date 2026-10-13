# Spec 01 编码前基线

2026-10-13（Asia/Shanghai）。产品源码基准 `f0ec797ba273b46a08a74dee81dbecbf29de13ce`；检查期间 HEAD 新增纯文档提交 `3c284448`，未改变产品源码，原未跟踪设计文件现已提交。开发位置为本地 `workflow-reimp`，用户明确不使用 worktree。

本轮仅检查既有实现，未编写产品代码或新行为测试。基线通过不能关闭 N02–N09、独立复核或产品验收。N01 的冻结条款确认仍待用户裁决。

| 命令（cwd） | exit code | 结果 | 原始输出 |
|---|---|---|---|
| `UV_CACHE_DIR=/private/tmp/workflow-config-redesign-uv-cache uv run --no-sync pytest -m unit -q --durations=10`（根） | 0 | 4117 passed / 463 deselected / 4 warnings，179.39s | [backend-unit.log](backend-unit.log) |
| `UV_CACHE_DIR=/private/tmp/workflow-config-redesign-uv-cache make check`（根） | 0 | lint 全通过；pyright 0 errors / 0 warnings | [backend-check.log](backend-check.log) |
| `npm run test`（agent-web） | 0 | 125 files / 1382 tests passed，36.59s | [摘要](frontend-test-summary.log)、[完整 gzip 输出](frontend-test.log.gz) |
| `npm run type-check`（agent-web） | 0 | vue-tsc 成功 | [frontend-type-check.log](frontend-type-check.log) |
| `npm run build`（agent-web） | 0 | vue-tsc 与 Vite 成功；Vite 构建 6.42s | [frontend-build.log](frontend-build.log) |

使用现有 .venv/node_modules，没有安装或更新依赖。make check 实际执行 `uv run ruff check .` 与 `uv run pyright`。

既有后端四条 warning 是 create_react_agent 的 LangGraph 弃用提示；前端构建保留既有较大 chunk 告警。最慢单测 call 3.59s，基线没有 >5s 单测；这不是新描述模块的性能验收。

前端原始测试输出 10,032,414 字节，已无损 gzip 为 133,139 字节，并核对解压后字节一致。原始 SHA256：`8d44be29d03828157af1982ad76e6fff11d65cf6a37e67edeef3b277606a7378`。摘要不代替原始输出。

既有 `tests/unit/workflow/test_snippet_performance.py:83` 会覆写三份历史性能 JSON。本轮观察已另存 [loop](performance-loop.json)、[many_paths](performance-many_paths.json)、[ordinary](performance-ordinary.json)；核对其 HEAD 与原基准字节一致后，仅恢复这三份测试写入的历史文件，不修改已有验收结论。

未运行覆盖率、真实 PG 集成、浏览器或新参数/删除/描述验收。按实施计划 N09 在最终源码执行；未把 collect-only 或已有历史结论算成本次验收。
