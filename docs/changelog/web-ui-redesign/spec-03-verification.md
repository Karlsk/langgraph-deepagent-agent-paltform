# Spec03 公共表单与浮层验收

2026-10-17；目标：[Spec03](spec-03-form-surfaces.md)及[四任务计划](../../superpowers/plans/2026-10-16-web-ui-redesign-spec-03.md)。基线`8c8061f2`，最终生产快照`279087ed`，本地`workflow-reimp`。原始日志、唯一账本、覆盖率与截图只在本地忽略目录`evidence/spec-03/`；本报告随Git保存，克隆无需依赖本地证据理解结论。

状态：范围内实施、独立复核修复及七维适用验收完成。总体结论：通过。

| 维度 | 状态 | 依据及边界 |
|---|---|---|
| 编译 | PASS | `npm --prefix agent-web run type-check` exit0/4.75s；`run build` exit0/9.79s，包含生产及测试TypeScript。Python命令不适用于本次纯前端范围。 |
| 单元与集成回归 | PASS | 最终带V8覆盖率全量1571/1571、170文件、62.16s。TCP/fetch guard阻断真实网络/LLM；使用真实共享组件、业务调用方及受控Element Plus替身。 |
| 功能 | PASS | UI03-A–D/T03-01–05对应如下；真实浏览器48组合、真实下拉及键盘检查通过。独立复核另列，不由测试数量替代。 |
| 当前接口 | PASS | 四个公开方法签名、v-model、submit及slot `{form,mode}`保留；同一reactive对象、快照恢复、原生0/false/null/数组/JSON文本、引擎精确payload及生成回填通过。API/DTO/认证/DSL未改。 |
| 覆盖率 | PASS | 受影响五个Vue模块合计行99.52%、分支85.89%、函数85.00%；共享Dialog/Section行100%。行门槛80%；Agent函数71.79%、分支78.90%，未将这些指标冒充全部达到80%。 |
| 既有行为与依赖 | PASS / 历史兼容N/A | 全量回归通过，依赖清单/锁文件、后端、请求层与路由均无变更。按未上线产品单一契约，不建立旧版本兼容门禁；已有草稿/快照及显式生成能力仍保留。 |
| 性能冒烟 | PASS | Vite启动248ms；全量测试62.16s，日志中最慢已展开单项772ms（文件总耗时另计）；浏览器确认长正文滚动和键盘操作可用。本spec无延迟/吞吐SLO，不宣称生产性能基准。 |

| 原条目 | 要求与实现/测试 | 证据 | 状态 |
|---|---|---|---|
| UI03-A、T03-02/04 | `WebAgentFormDialog.vue`四方法、稳定引用、快照、校验、HTTP loading；dialog/cross-path及既有MCP/模型/工作流/技能调用方测试。关闭、重开、外部关闭后的旧校验不再提交。 | `task1-dialog-red.log`、`task1-done.log`、`task3-done.log` | PASS |
| UI03-B、T03-01/02/05 | 顶部标签、局部36px控件、13px说明、多行错误、独立滚动正文及固定操作区；纯展示`WebAgentFormSection`，原生字段显式opt-in，不引入表单生成器。 | `task1-section-red.log`、`browser-select-red/green.log`、主题消费者测试、`browser/matrix.json` | PASS |
| UI03-C、T03-03 | Agent四区、权限组两区；原prop/rules/禁用/已发布提示及payload保真；其他资源分区保留后续spec，迁移规范登记在前端README。 | `task2-red.log`、`task2-done.log` | PASS |
| UI03-C、T03-04 | 选项成功/失败/无匹配值保留输入；技能自动正文通过请求generation及同步编辑revision防迟到覆盖，包含输入后回到原占位值、关闭/重开/create/unmount。显式生成流程不改。 | `task3-red.log`、`task3-done.log`、`browser/late-body.json`及生成/PATCH回执 | PASS |
| UI03-D、T03-01–05 | 全量、构建、范围审计、覆盖率及下述真实浏览器检查；独立复核新增问题已修复。 | `accepted-coverage.log`、`accepted-type.log`、`accepted-build.log`、`scope-audit-final.json`、`browser/checks.json` | PASS |

真实浏览器使用本轮专属127.0.0.1:5179前端和49753模拟API，不连接数据库或模型。Agent/权限组新建、编辑在浅/深主题分别覆盖1440×900、1280×800、1920×1080、768×900、390×844及390×600，共48组合。标签位于字段上方、普通输入/下拉36px，正文无横向溢出，footer在视口内，长提示词/无空格描述/多选长标签保留。必填与38px高多行格式错误可读，编辑名称禁用，真实只读选择输入及主题状态有记录。

另外验证真实Teleport下拉深浅主题和视口边界、下拉Escape只关闭自身、Tab从末字段到取消/确认、表单Escape后重新打开恢复快照，以及技能嵌套生成弹窗Escape保留主表单草稿。技能自动正文迟到保留手输；显式生成loading、回填、手改及原PATCH payload通过。原生IME本轮未人工操作，前置工作流IME实现未修改，不将单元模拟当原生IME验证；独立详情/生成/发现弹窗没有宣称已迁移为新样板。

浏览器发现并修复普通下拉仍32px、长选项浮层被撑到1665px两项问题，分别有实际CSS及浏览器RED→GREEN。模拟服务器OAuth解析及PATCH处理器曾出错，已修正并成功重试；保留旧500及对应Vue事件warning，不宣称全程控制台零错误。修正后无未解释的产品console异常。构建的大chunk提示及Node测试localStorage提示为既有警告。

一次fresh-context整段独立复核（gpt-6-astra/high，`8c8061f2..035c65d9`）发现Important一项、Critical/Minor零项：正文滚动迁移后再次打开仍留在底部。集中一次修复中，新增新建/编辑两项回归从700px复现RED到0px GREEN；真实浏览器确认707.5→0、首字段可见，另一弹窗滚动及稳定form引用不受影响。修复提交`279087ed`，上述1571项及编译门禁均在修复后运行；没有再派发同范围复核。

范围裁决与既有业务风险（对应复核Declined to judge，两项均非本轮新增）：

- 保留CRUD的原HTTP完成/关闭流程：获批计划冻结业务submitting/关闭行为，本轮只处理校验与自动正文读取。代价：旧请求完成可能关闭后来打开的表单并丢失未提交输入；仍需专项修复。
- 保留技能读取中的原占位值及原提交校验：本轮保护迟到写入，不新增读取等待/提交锁。代价：在读取完成前保存，可能把“加载中…”占位文字提交为正文；仍需专项修复。

这两项没有被降为Minor或宣称已解决。范围内新增阻断问题已清零，无遗留Minor；本报告的通过结论仅覆盖Spec03获批范围。专属页面已关闭、视口已恢复、两个自建服务已停止；本地证据保留。
