# Spec04A 公共分页验收

2026-10-17，**PASS**。基准：[Spec04A](spec-04a-pagination.md)、[获批三任务计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-04a.md)、共享规则及AGENTS.md。本地`workflow-reimp`，用户明确不使用worktree；实现`d246a24d..3bc769d9`（Task1 `2c0b43de`、Task2 `2fcd7401`、集中修复`3bc769d9`）。本报告后续提交不改变受验产品代码。原始日志、唯一账本、362份源/测试/配置/依赖指纹及截图仅在本地ignored `evidence/spec-04a/`，Git不跟踪。

| 验证维度 | 状态 | 实际证据与边界 |
|---|---|---|
| 编译 | PASS | 最终`npm --prefix agent-web run type-check` exit0/4.69s，`run build` exit0/7.77s。项目无前端lint脚本；Python编译/lint/typecheck不适用于本次纯前端。 |
| 单元/组件集成 | PASS | 最终全量1626/1626、173文件、命令58.54s（Vitest57.88s），同次生成V8覆盖；TCP/fetch guard阻断真实网络/模型。真实Table、业务页面、API投影及受控EP替身，不以替身验证真实几何。 |
| 功能 | PASS | UI04P-A–D及P04-01–04逐项见下；独立复核发现的统计旁路写入已修复。真实浏览器分页、延迟、重试、键盘与全量显示通过。 |
| 当前接口 | PASS | Table columns/api/query/pagination/immediate/defaultPageSize、具名slot `{row}`与列配置保留；refresh可不await并返回Promise<void>，结束包含原请求及最多一次补读，错误留在状态、不重复toast。PageQuery/PageResult与各API参数投影保持，未新增后端字段。 |
| 覆盖率 | PASS | usePagination/WebAgentTable/AgentAppOverview三个受影响生产模块行和函数均100%，总体分支96.80%；hook分支93.61%，未覆盖的正常默认/Date等分支未冒充全覆盖。核心行门槛80%。 |
| 现有功能与依赖 | PASS；历史兼容N/A | 全量CRUD/表单/工作流回归通过，后端、API层、request/auth、路由、依赖及锁文件无改动。产品未上线，不建立历史格式/迁移验收。 |
| 性能冒烟 | PASS | 当前响应只允许一次归一，真实网络记录证明page3→2后停止，total0无多余请求；等值query/重复分页事件无多读。本轮fake故意延迟12秒验证乱序，非生产性能指标。无负载/真实模型SLO声明。 |

| 原条目 | 要求与实现/测试位置 | 证据 | 状态 / 下一步 |
|---|---|---|---|
| UI04P-A/B、P04-01 | `usePagination.ts`/use-pagination.spec：初始1/10、size/query变更回1、等值不读、refresh保页、独立过滤快照；Table保原事件与默认值。 | task1-red-clean/green/type/full；task2-table-red/green2 | PASS / 无 |
| UI04P-B、P04-02 | generation覆盖query/page/size/refresh的success/error/finally与卸载，保留成功rows/total并明确加载/错误；真实Table竞态回归。 | use-pagination.spec、web-agent-table.spec、browser/query-race.json及network.jsonl | PASS / 无 |
| UI04P-B、P04-03 | 只成功超界归一，最多补读一次；补读仍超界给重试error；total0回page1空且不重读；新query使旧补读失效。删除后沿相同refresh。 | composable回归、browser/delete-end-page.json、bounded-correction.json、empty.json、网络回执 | PASS / 无 |
| UI04P-A/C、P04-04 | props/列width/交互slot/expose、可等待refresh、初始不请求、成功空与失败分离。服务端Agent/MCP/Skill/SubAgent/Provider/权限投影，Chat agentAppId→agent_app_id，本地回收站、单页总览与模型详情>10条。 | pagination-consumers.spec、所有既有消费者回归、总览/回收站25项新增保真、browser/overview-full/trash-local/trash-detail-full.json | PASS / 无 |
| UI04P-C、P04-02 | 总览api原先在Table身份检查前写allRows；统计增加本页读身份+卸载失效。晚A跨越B成功或B失败，统计/表格均保最新可接受结果。 | review-fix-red/green、agentapp-overview.spec两项回归 | PASS / 无；未将此竞态宣称为浏览器实测 |
| UI04P-D、P04-01–04 | 完整回归/覆盖/类型/构建、范围审计、双主题分页/键盘/错误实测、一次review及集中修复。 | accepted-coverage-final/type/build、browser/matrix与下列记录、final-review.md及accepted-snapshot.json | PASS / 交付Spec04使用 |

共享hook为`usePagination<T>({api,query?,pagination?,immediate?,defaultPageSize?})`，返回rows/total/page/pageSize/loading/error、setPage/setPageSize/refresh。query为正常既有API过滤值；generation及参数快照不依赖数组或对象引用。pagination=false仅隐藏分页器，保持调用方api的全量或单页items，不隐式切片；immediate=false保留既有挂载不读规则，后续显式refresh/分页/query变化仍触发。错误时Promise表示已处理结束，业务成功检查error/结果状态，不返回假成功数据。

真实浏览器只连接专属127.0.0.1:5179及49754合成API，未连接业务DB/设备/LLM。Agent分页两主题×1440×900、1280×800、1920×1080、768×900、390×844共10组合，document宽均等于viewport，分页器横向边界在视口内；390px分页换两行。原Agent宽表有自身横向滚动，不宣称改为响应式卡片。

实际操作：21条App最后页删除唯一一项后3→2/10条/total20；size20回page1/20条；先slow后fast，网络显示fast先200、slow在12秒后200，界面仍fast。手动release晚于12秒自动释放，不将其冒充提前释放；没有Axios15秒超时。一次预期HTTP500保留旧数据/显示重试，重试保持keyword；权限列表连续收缩3→2仅补一次后错误，恢复fake数据重试成功。空结果回page1，错误不出现成功空态。390px Enter切页、Tab到page3时焦点rect775–807在844视口内；真实size下拉深浅主题可键盘打开、Escape关闭并保持combobox焦点。总览20行统计20/0/20且无分页器；本地回收站25条第3页5条、详情25模型无分页器。浏览器捕获console error/warn为空，网络中的预期500明确保留。

第一次键盘采样仍为桌面尺寸（浏览器viewport设置落在control页）；保留原桌面记录，关闭control后在真实390px重测通过。回收站有两个combobox，首次泛选择器歧义后改为已观察到的分页器作用域。模拟服务启动最初受sandbox bind限制，获准启动仅loopback测试服务后成功，未修改产品权限。专属28/29页均关闭、视口及原深色主题恢复、8906/8907两服务身份核对后停止、两个端口无监听。

一次fresh-context独立整段复核（gpt-6-astra/high，d246a24d..2fcd7401）Critical0/Important1/Minor0。总览统计旁路竞态进入唯一集中修复：两项真实页面RED→GREEN，当前全量/覆盖/类型/构建均在修复后执行；没有再次派发相同范围review。无遗留Minor或当前阻断问题。

范围裁决与成本（覆盖全部Declined条目）：

- Spec04依赖04A验收后才编码；其未来卡片不是04A缺项，不能用后续迁移绕过统计修复。成本：卡片需等本阶段收口；该门禁现已关闭。
- 历史兼容/迁移不设门禁，符合用户未上线的单一契约。成本：不承诺历史业务数据转换。
- 后端/DB/真实模型未扩展验收；只验证此次前端与合成API。成本：不据此证明真实环境集成或模型性能。
- 未扩展非法页码、循环对象/BigInt等公共输入平台；现有受控事件及API过滤不产生它们。成本：未来接入不可序列化/非法查询需调用方校验，本报告不承诺支持。
- request层迟到toast/认证和已发HTTP生命周期保留；只隔离分页状态。成本：旧请求失败仍可能有全局提示或认证副作用，不宣称取消服务端请求。
- 浏览器及文档由执行者收口，独立代码review不替代实测。成本：原生IME、真实模型、生产负载等未测行为仍按明确边界评估。

04A已完成；下一阶段Spec04按用户已批准计划继续，仍在本地当前分支，不推送、合并或部署。

后续交接（2026-10-17）：依赖方Spec04已完成[验收收口](spec-04-verification.md)，直接消费本阶段分页协议；以上1626项及3bc769d9为04A验收时快照，本轮联合最终回归1667项见Spec04报告，不改写04A历史证据。
