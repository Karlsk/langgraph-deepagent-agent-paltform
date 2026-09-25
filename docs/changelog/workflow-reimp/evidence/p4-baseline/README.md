# P4 实施前基线（2026-09-26）

源码与依赖基准：`518c22b6bcd97c363771785dec12c04c083bd341`。运行时工作区只有批准状态/计划文档更新，无生产或测试代码修改。

| 命令 | 退出码 | 结果 | 原始输出 |
|---|---|---|---|
| `uv run pytest -m unit` | 0 | 2716 passed，328 deselected，62.78 秒 | [unit.log](unit.log) |
| `make lint` | 0 | All checks passed | [lint.log](lint.log) |
| `make typecheck` | 0 | 0 errors，0 warnings，0 informations | [typecheck.log](typecheck.log) |

执行使用现有虚拟环境、APP_ENV=test、LANGFUSE_TRACING_ENABLED=false、UV_NO_SYNC=1、UV_OFFLINE=1；UV_CACHE_DIR 指向专用临时目录，TIKTOKEN_CACHE_DIR 使用已有本地缓存。没有安装/更新依赖，没有启动或迁移数据库。

本次为普通 pytest 基线，无 coverage 采集；不能据此声称 P4 新代码覆盖率或集成测试已通过。
工作流 PostgreSQL 集成基线在实施计划 Task 2 建立专用资源并核验身份后运行；不使用 P3 历史结果替代。
