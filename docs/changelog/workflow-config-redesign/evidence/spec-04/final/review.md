# Spec04 独立复核与修复

2026-10-16，唯一 fresh-context 复核者 `/root/spec04_final_review`，gpt-6-astra/high；只读、本地分支，无 worktree、无二次派生代理。整段范围 `35069cb9..b67b6f13`；集中修复后限定复核至 `f75a3dfa293c63e989deab85cab39f14d9e6b6b5`。复核不替代 PostgreSQL、浏览器或全量门禁。

初评：0 Critical、6 Important、1 Minor，结论需要修复。主代理逐项复现实际断言失败；集中修复过程中发现的来源快照回归、浏览器菜单缺陷一起闭环。最终不存在未解决的 Critical/Important。

| 发现 | 实际复现 / 修复 | 最终结果 |
|---|---|---|
| A 发布中导航 B，旧 finally 不释放父 busy | `workflow-final-review-route.spec.ts`；卸载释放本请求锁，路由清理父所有权，旧响应不影响新请求 | RED→GREEN；限定复核通过 |
| A 导入弹窗导航 B 后仍能覆盖 B | 同文件；导入捕获 workflowId/revision，路由关闭并废弃该弹窗 | RED→GREEN；限定复核通过 |
| 静态 LLM metadata.ref 被当成执行绑定 | `final-review-merge.spec.ts`；仅检查 inputs、Loop items/exit_when/while、subworkflow inputs_mapping | RED→GREEN；后端既有范围保持 |
| 删除 keyed 声明时丢弃文档侧 description 更新 | 同文件；删除前对照来源项，有重叠修改抛带路径冲突 | RED→GREEN |
| 旧画布坐标覆盖当前文档位置 | 同文件；x/y 分别三方合并，保留 opaque 布局字段 | RED→GREEN |
| 旧画布独立移动回退 nodes 声明顺序 | 同文件；按同源节点快照和 key 合并内容、删除及顺序 | RED→GREEN |
| 上述顺序修复先误用当前 baseline，旧位置编辑回退新 name | `final-review-provenance.spec.ts`；投影携带同源 originalNodes，优先使用自身 provenance；边也优先 originalEdges | 新用例实际 RED→GREEN；外部复现7/7通过 |
| 普通边列表显示 UUID | 原评 Minor；主代理按普通用户无法识别端点、S04-09 明确约束重定 Important；`workflow-branches.spec.ts`，复用 nodeLabelOf | RED→GREEN；最终限定复核通过 |
| 底部菜单越界，部分动作不可点击 | 浏览器 y990→bottom1152.5；`canvas-context-menu.spec.ts`；实际尺寸夹限、resize 重算、超长可滚动 | RED→GREEN；原生复验 bottom992；缩小后 right992/bottom692 |

原六项 RED 日志：[task9-review-red.log.gz](logs/task9-review-red.log.gz)；来源回归 RED：[task9-provenance-red.log.gz](logs/task9-provenance-red.log.gz)；边标签 RED：[task9-labels-red.log.gz](logs/task9-labels-red.log.gz)；菜单 RED：[task9-menu-red.log.gz](logs/task9-menu-red.log.gz)。最终定向17/17与全量1576/1576见命令索引。

复核者最终限定结论：六项原 Important、修复引入的 provenance 回归、普通边标签及菜单均已关闭，未发现明显新增回归。限定复核只检查这些修复，不冒称重跑全量门禁。**Declined to judge：空；本阶段 Deferred minors：无。**

五项原账本 Ruling 均获复核认可；主代理对标签严重度的重新裁定及成本另见账本和最终报告。旧 Spec03 报告 S03-18/19 映射注释属于此前文档观察，未在本阶段改写历史报告。
