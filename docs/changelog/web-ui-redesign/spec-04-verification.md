# Spec04 工作流与应用卡片验收

2026-10-17，**PASS（范围内必需项全部通过）**。当前统计展示M1已修复，最终1670项/179文件通过，无遗留Minor；补修记录见末节。下文1667项及cfd64254为原验收快照。基准：[Spec04](spec-04-application-cards.md)、[获批五任务计划](../../superpowers/plans/2026-10-17-web-ui-redesign-spec-04.md)、共享规则、AGENTS.md及前端规范。04A已先于本阶段正式验收。当前本地`workflow-reimp`，不使用worktree；代码`98b1b8cb..cfd64254`（四项实施`a15eb3a7`/`6d4f2f37`/`2bc1a4d7`/`8d6734bd`，集中修复`cfd64254`）。本报告后的文档提交不改变受验代码。原始日志、369份源/测试/配置/依赖指纹、账本和截图只在本地ignored `evidence/spec-04/`，不纳入Git。

| 验证维度 | 状态 | 实际证据与边界 |
|---|---|---|
| 编译 | PASS | 最终`npm --prefix agent-web run type-check` exit0/5.78s；`run build` exit0/14.29s（Vite8.50s）。无前端lint脚本；Python编译/lint/typecheck不适用于纯前端改动。构建已有大chunk建议仍保留，未扩大打包优化范围。 |
| 单元/组件集成 | PASS | 最终全量1667/1667、179文件，命令62.68s（Vitest61.98s），同次V8覆盖；TCP/fetch guard阻断真实网络/LLM。真实页面、API投影、Router及受控EP替身；不靠替身证明浮层几何。 |
| 功能 | PASS | UI04-A–D、T04-01–06逐项见下；最终30布局+20菜单组合和状态、分页、创建、绑定实测完成。 |
| 当前接口 | PASS | 直接消费04A的usePagination，不复制分页逻辑；Table具名slot及expose保持。API路径、payload/参数投影、认证、路由定义、DSL、后端与依赖未改。包装卡事件沿用既有动作。 |
| 覆盖率 | PASS | Card/Grid/latest-list/usePagination/WorkflowAppCard/WorkflowListView/AgentAppCard/AgentList/AgentAppOverview九模块行均100%，总分支89.28%、函数84.14%；核心行门槛80%。AgentList分支76.85%、函数72.22%及WorkflowAppCard函数75%未冒充全覆盖。 |
| 既有功能与依赖 | PASS；历史兼容N/A | 既有CRUD精确payload、提交身份/草稿、权限/Chat/本地回收站/单页全量、工作流回归均通过。产品未上线，沿单一当前契约，不建立历史转换/迁移门禁。 |
| 性能冒烟 | PASS | 总览每轮一份/apps及一份/workflows汇总，零逐卡详情；网络与unit覆盖无N+1、分页最多补读一次，query/size投影不增加无效筛选。最长测试文件51项共20.04s，日志无单项>5s；禁网，非网络等待。未声明生产负载或真实模型SLO。 |

| 原条目 | 要求与实现/测试 | 证据 | 状态 / 下一步 |
|---|---|---|---|
| UI04-A/B、T04-01/03/06 | WebAgentResourceCard/Grid、useLatestList；实体身份/安全摘要/metadata/icon、状态与latest read/unmount。 | task1-red/green；对应3测试文件；final-coverage；最终浏览器矩阵 | PASS / 公共组件供后续复用 |
| UI04-A/C、T04-01–04/06 | WorkflowAppCard/List：kind/status/version/nodecount；ID/entry高级信息；原菜单、task入口/chat隔离、本地关键词/kind、创建未保存路由。 | task2-red/green；workflow-app-card/workflow-list-view/workflow-create-dialog；browser/checks | PASS / 无 |
| UI04-A/C、T04-01–04/06 | AgentAppCard/List：直接共享04A分页、300ms防抖、删除归一、原精确CRUD/required/未知值/草稿隔离、per-ID发布pending/default双层禁删。 | task3有效RED/green；agent-list、application-pagination、form-surfaces-cross-path；真实网络21→20/page3→2、alpha→beta及size20 | PASS / 无 |
| UI04-A/C、T04-01–03/05/06 | AgentAppOverview：全量统计不受过滤影响；只读创建、精确ID、App pin独立于当前图、空/缺失/目录失败区分、deepagents到/agent。 | task4-red/green；agentapp-overview、application-card-navigation、router；browser绑定与目录/全量实测 | PASS / 非阻断M1见下 |
| UI04-D、T04-01–06 | 最终回归/覆盖/类型/构建/范围与依赖审计、独立review/一次集中修复、真实键盘与双主题响应式、持久证据/文档。 | final-coverage/type/build；final-review、accepted-snapshot、browser/matrix-final与menu-matrix/checks | PASS / 交付关闭 |

浏览器仅连接专属127.0.0.1:5179与49755合成API，无业务DB、真实设备或LLM。三页×深浅主题×1440×900、1280×800、1920×1080、768×900、390×844共30组合，文档宽等于视口，卡片未溢出；连续长标题省略、长模型换行、工作流摘要39px两行。两类可写卡片菜单共20组合均在视口内；总览无写菜单。390px两主题菜单right362/bottom837，在390×844内。

真实操作覆盖主入口和主体命中、Enter/方向键/Tab/Escape、外部点击、详情/删除取消焦点返回；default菜单禁删及原因；发布pending只锁本卡，另一卡发布仍可用，两卡同时pending及完成归属另由unit覆盖。新工作流创建只导航`new/design`并显示尚未创建，零提前保存；Task菜单打开原已保存v7输入弹窗，chat菜单无任务操作且未发task请求。没有运行真实任务或模型。

Agent删除21条中的末页唯一记录后GETpage3再GETpage2，总数20、行11–20；size20及刷新保持beta关键词、回page1。延迟alpha旧200晚于beta新200，释放后界面仍只有beta/total1；较早一轮alpha自动12秒释放同样迟到，不冒充提前手动释放。三页均实际检查loading、空、无匹配、错误及重试，工作流关键词+kind在重试后保留；总览统计全量21，过滤不改统计。总览晚旧成功不覆盖较新空结果，失败及卸载乱序由unit补充。

总览App pin v2、App自身v9，打开精确`/workflow/wf-chat/design`后侧栏显示图当前v7，无历史query或pin写入；不存在/空绑定给修正提示，目录500给独立读取失败和重试，deepagents仍可进入`/agent`。网络中的四次500为计划故障场景，control页favicon404为非业务图标；最终主页面console error/warn为空，无未知业务404。单元环境已有Node localstorage warning和构建chunk提示如实保留。

一次fresh-context独立整段代码复核（`98b1b8cb..8d6734bd`）Critical0/Important0/Minor1。随后执行者浏览器发现Escape未关闭及详情/取消焦点落BODY，按Important处理；读当前vendor代码确认根因后集中一轮TDD：2项焦点RED、1项Escape RED→GREEN。共享卡在派发动作前聚焦稳定trigger，关闭本菜单时恢复焦点且不抢外部控件，Escape调用成熟dropdown的handleClose。真实详情/取消/Escape复测返回同一按钮，最终1667项及30+20矩阵均在修复后验证；没有再派同范围review。

保留的非阻断建议及全部裁决/成本：

- **M1（原验收Minor，后续已修复，见末节）**：统计区首次读取未成功/失败时仍显示0；已加载统计在过滤无匹配后刷新失败，缺独立旧数据标记。列表loading/error仍明确，数据未被晚请求污染，未判为契约阻断。建议独立补统计占位/旧数据状态及两条测试，约20–40分钟；成本是用户需结合旁边加载/错误提示解释数字，不能把0视为已证实空库。
- **D1**：review未操作UI，不判断30组合、菜单/弹窗焦点；执行者已完成原Task5并修复F1。成本计入原浏览器/集中修复，不增加第二轮review；原生IME、平台差异及生产负载未据此全面证明。
- **D2**：review HEAD尚无最终报告，文档/七维由执行者收口，现已完成。本报告/原Spec/导航/前端README保持一致；成本为原Task5文档工作，不扩展后续spec。

04A继承裁决仍有效，完整原文见[04A报告](spec-04a-verification.md)：04等待04A验收的顺序已兑现（成本为依赖等待）；历史兼容/迁移N/A（不承诺历史数据转换）；真实后端/DB/模型不在本轮（不证明真实集成/性能）；非法页码及循环/BigInt query不扩展（未来调用方需校验）；全局request迟到toast/auth与HTTP生命周期保留（旧请求仍可能全局提示，不宣称服务端取消）；浏览器/文档由执行者验证（未实测平台行为仍有边界）。

本轮验收资源身份核对后停止：Vite19887、synthetic API19889，端口5179/49755无监听；临时tab30及control页关闭，视口reset、原深色主题恢复。日志/指纹/任务映射/裁决已持久保存后才清理本轮scratch；evidence保留且被Git忽略。仅本地提交，不推送、合并或部署；后续05–11未实施。


## 统计展示补修（2026-10-17）

用户在联合复验后明确要求“修复”，本轮从干净`08d6c47f`修复M1，不重启已完成的整段实施。`useLatestList`新增`hasLoaded: Ref<boolean>`，仅当前且未卸载的成功响应设为true，空数组同样代表成功；失败不清除此前已加载标记。总览统计在首次成功前显示“—”，首次加载/失败有独立提示；刷新已有统计时保留数字并标明刷新中或刷新失败，提示独立于过滤后的卡片数量。成功后清除提示，真实空结果正常显示0。

新增两项真实总览组件回归及一项hook所有权回归，三项RED→GREEN（原17项保真）。最终全量**1670/1670、179文件**，命令68.79s；type-check exit0/13.48s、build exit0/21.60s；联合10模块行均100%，总体分支90.20%、函数84.88%，hook行/分支/函数100%。记录见本地ignored `evidence/spec-04/m1-*`，未覆盖其他模块的分支不宣称全覆盖。

本轮专属合成API浏览器验证首次加载/首次500占位、无匹配过滤后500仍有独立旧统计提示、重试清除提示及成功空列表为0；深浅主题×1440×900/390×844四种提示布局无横向溢出，主页面console为空。工具宿主出现一次Statsig遥测网络提示，属于浏览器工具宿主，不是产品页面错误。其余原30布局/20菜单证据为此前阶段记录；本轮不将其冒充全部重跑。

针对性源码复核确认标记在与rows相同的generation/unmount守卫内，不因迟到成功变true，也不改变请求计数、绑定目录、过滤或全量统计；原独立整段复核保留，本轮没有重派相同范围review。M1已关闭，当前无Critical/Important/Minor遗留。API、认证、路由、DSL、04A分页与Table及依赖未改；本轮仍仅前端、禁真实模型/数据库、历史兼容N/A，沿原七维范围验收。证据/指纹持久保存，临时页及服务仅清理本轮owned资源，本地当前分支提交。
