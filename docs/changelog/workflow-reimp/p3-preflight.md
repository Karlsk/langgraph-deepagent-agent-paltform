# P3 开工裁决与基线

日期：2026-09-25。基准提交：`12744a8`，分支：`workflow-reimp`。
历史开工状态：契约修订和实施计划已确认。本篇保留当时基线，不改写历史 NOT_RUN；当前 P3 已验收，见 [最终验收与交接](p3-acceptance.md)。
继续使用当前分支、子代理逐项实施及独立复核，沿用用户已经确认的工作方式。
计划：[P3 Run Tree Audit Implementation Plan](../../superpowers/plans/2026-09-25-workflow-p3-audit-run-tree.md)。

## 已确认裁决

以下七项均由用户逐项选择 A，已回写 [CONTRACT v2.4.0 §1](CONTRACT-v2.md)
及 [P3 spec](spec-p3-audit-run-tree.md)，此处仅作决策索引，不形成第二份契约。

| 项目 | 用户确认的边界 | 影响任务 |
| --- | --- | --- |
| 1 | P3 记录已有回边实际执行；dispatch 精确计数及上限业务告警留 P8 | TC-P3-08 |
| 2 | NodeMeta.meta 与节点表 meta JSON；仅保留数据的增量迁移 | TC-P3-01/08 |
| 3 | 管理员查全部，普通用户只查自己的会话及子流；各查询入口一致 | TC-P3-06 |
| 4 | RunContext.input_data 保存本次实际输入的隔离副本；宿主脱敏/截断 | TC-P3-01/02/03 |
| 5 | 真实 SDK、离线 exporter、假 LLM；真实平台可见性另行联调 | TC-P3-05 |
| 6 | 开始即 running，完成 success/failed；异常退出保留 running | TC-P3-01/02 |
| 7 | 旧接口保留一个版本周期并提示弃用；Sunset 仅使用可选固定日期配置 | TC-P3-06 |

本轮授权不包括清空现有审计数据、迁移真实开发/生产库或推送/合并分支。

## 实测基线

本次基线没有源码或测试改动，以下结果不能替代 P3 实施后的验收。

| 检查 | 实际结果 |
| --- | --- |
| 全项目 unit | **2615 passed, 228 deselected**，50.39 秒，退出码 0 |
| lint | All checks passed，退出码 0 |
| typecheck | 0 errors, 0 warnings, 0 informations，退出码 0 |
| PostgreSQL integration / migration | **NOT_RUN**：尚未创建一次性隔离库 |
| 真实 Langfuse 平台可见性 | **NOT_RUN**：按裁决列为独立环境联调 |

复现环境：现有 `.venv`，未升级依赖。静态检查通过下列缓存覆盖避开受限的默认 uv 缓存：

```bash
UV_CACHE_DIR=/private/tmp/codex-p3-uv-cache UV_NO_SYNC=1 UV_OFFLINE=1 make lint
UV_CACHE_DIR=/private/tmp/codex-p3-uv-cache UV_NO_SYNC=1 UV_OFFLINE=1 make typecheck
```

unit 使用 `APP_ENV=test`、`LANGFUSE_TRACING_ENABLED=false`、已有且包含
`cl100k_base` 的离线 tokenizer 缓存，经 `.venv/bin/python -m pytest -m unit -q` 执行。
本机缓存为 `/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache`。
首次未设置缓存时出现 30 个收集错误：tokenizer 尝试下载缺失缓存而网络不可用；
修正测试环境后全量通过，没有用修改代码、删除测试或跳过测试消除失败。

## 实施前和验收门禁

- EXP-CALLBACK：**CLOSED**，探索和主代理复跑均通过，见 [离线探索证据](p3-callback-exploration.md)。
  生产接入仍待计划审阅及 TDD，不能把探索通过当作实现完成。
- 计划须有明确的 TC 映射、任务边界、TDD、逐任务复核及最终验收/文档收口；呈现实际文件后由用户审阅。
- PostgreSQL 迁移/并发验收必须使用已核验身份的一次性隔离库，不能使用环境默认业务库。
- 最终验收报告必须保存当前快照、命令、结果、覆盖率、迁移保留数据与独立复核证据，
  在临时记录清理前归档；P8 与真实平台联调边界继续保留。
