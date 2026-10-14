## Task 9: O12 独立复核、fresh验收与文档交付

**Files:** evidence/spec-02/final/、progress.md；spec02/README/总设计/CONTRACT状态；应用测试与示例仅当前契约相关变化。
**Interfaces:** 消费前八任务最终源码；产出O01–O12、S02-01..16与11验收场景逐项PASS/FAIL/NOT_RUN，未完成不能标整个spec通过。

- [ ] 一次独立最终代码复核覆盖完整变更与跨任务接口，携带ReviewFocus；重要缺陷用行为RED→GREEN修复，保留限定修复复核，禁止反复重派同范围整段复审。
- [ ] Fresh全量unit+workflow/宿主覆盖+durations，compileall、make lint/typecheck；frontend type-check/test/build/token和核心模块覆盖；精确契约签名、依赖方向、app.main隔离导入，零真实LLM。
- [ ] Fresh一次性PG真实保存/preview/publish/version/pin/子流/rollback/事务无写debug+snippet；不借部署DB，记录URL身份/fixture/容器label、仅清理自己资源。
- [ ] Fresh真实浏览器：LLM→summary正式绑定保存运行；HTTP object子字段；两互斥output/缺路发布失败；并行冲突/join；Loop.collected；structured→output→子流；chat Answer/SSE；无效schema/模式切换保真与console/network。不得以组件测试或旧Spec01截图替代。
- [ ] 所有命令/失败/源码指纹/审查/裁决先持久到evidence，核对可读，再调用rdp-verification按11场景/七维验收；失败项如实保留，真实provider冒烟只作可选独立项。
- [ ] 原spec逐任务完成状态/README/总设计/CONTRACT一致，Spec03/04仍待实施；链接和diff检查，commit `docs(workflow): close spec 02 with verified acceptance`。
- [ ] 证据持久核对后清理任务PG/browser/server/scratch，再用finishing-a-development-branch沿用本地交付；不push/merge/deploy。

## O/S映射与恢复点

| 原任务 | 执行任务 | 行为/验收 |
|---|---|---|
| O01 | 1 | 单一当前契约与前置门控 |
| O02/O03 | 2–3 | S02-01..05；场景1/2/5/7 |
| O04 | 4 | S02-06..10；场景3/4/5 |
| O05 | 3–5 | 统一节点/流检查、无历史mode |
| O06 | 5、9 | 场景8–11、准确pin/审计/局部入口 |
| O07 | 6 | 正式output编辑与保存运行 |
| O08/O09/O10 | 1、2、7 | S02-11..16；场景6、参数/重试/usage |
| O11 | 8 | LLM→output→子流与模式字段表 |
| O12 | 9 | 全部自动/PG/真实浏览器/七维与文档 |

2026-10-14已恢复本地分支、确认无已存Spec02计划或实施记录，生成本计划与§4.20待审增补。SDK预探针通过但不等于Task1全部EXP关闭；2026-10-14用户确认本计划与§4.20，Task1开始同步契约和关闭离线门控；其余任务依次执行。进度唯一来源：[Spec02账本](../../changelog/workflow-config-redesign/evidence/spec-02/progress.md)。
