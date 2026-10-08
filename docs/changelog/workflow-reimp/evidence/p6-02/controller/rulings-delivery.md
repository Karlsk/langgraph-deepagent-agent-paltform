# Rulings I made

依原账本顺序；完整原文和理由见[rulings-original](rulings-original.md)。

| # | 决定 | 错判代价 |
| --- | --- | --- |
| 1 | EXP评审后再关闭门禁 | 多一次文档提交 |
| 2 | 共享历史/默认值纯函数放outputs_contract | 回退提取并调整消费者 |
| 3 | 提取节点准入与相关节点发现 | 调整API/helper调用 |
| 4 | 内置工具名改为纯元数据 | 回退元数据及工具定义 |
| 5 | React动态工具在执行前同事务准入 | 重做阶段间交接 |
| 6 | 纯provider事实与服务惰性导出 | 调整服务包/旧facade |
| 7 | 只读reader借同Connection，隔离identity map | 重做局部事务所有权 |
| 8 | 共享原审计脱敏规则 | 回退helper/记录器适配 |
| 9 | 展示深度64保守省略 | 重做遍历与展示边界 |
| 10 | 微小预算保留6字节空数组协议开销 | 调整字节计账与展示 |
| 11 | 平台两次拒绝后复用独立QUALITY席位 | 必要时做新独立复核 |
| 12 | 已接纳记录预留真实终态空间 | 重做准入/容量计账 |
| 13 | 提取正式节点构造与身份引导 | 调整builder/执行器 |
| 14 | 用ContextVar/Event记录实际超期 | 重做分类与上下文复位 |
| 15 | 无sink时不构造节点结束事件 | 调整事件/collector消费者 |
| 16 | single_node不收执行日志/YAML快照 | 调整调试registry/log消费者 |
| 17 | loop结束事件采用同样sink守卫 | 回退局部loop事件处理 |
| 18 | React递归限制移到invoke config | 调整SDK调用与回归用例 |
| 19 | 根recorder启动纳入总预算 | 调整初始化与预算起点 |
| 20 | 复位前观察超期，共享HTTP参数规范化 | 调整期限/HTTP适配 |
| 21 | 复用既有_execute_node_debug组合结果 | 必要时另提取私有组合器 |
| 22 | DI使用独立Session工厂和能力副本 | 重做API生命周期 |
| 23 | 在现有agent_assets_common提供Session工厂 | 调整共享DI消费者 |
| 24 | 执行准入检查解析后的正式HTTP URL | 重做策略/定位处理 |
| 25 | TS FieldDef.default允许缺省 | 调整类型和fixture消费者 |
| 26 | 草稿捕获排除调试输入 | 重做UI捕获与时序用例 |
| 27 | 两个debug请求均禁认证重放 | 调整prepare体验/认证用例 |
| 28 | 替换实际provider请求并启用Node guard | 修正fixture/guard后复验 |
| 29 | 仅允许Vite所需localhost DNS形态 | 修正工具引导guard |
| 30 | 仅删除本次误收的机密源码副本并记遗漏 | 重做证据分类/核验 |
| 31 | 只读恢复精确专用PG的私有配置 | 修正本地环境配置 |
| 32 | owned schema guard覆盖native/子进程后才跑broad | 重做隔离适配/复验 |
| 33 | 只启动身份核验的既有标准PG容器 | 停止本次启动服务并修正环境 |
| 34 | 未选且未安装asyncpg记N/A | 若成为必需则补guard/证明 |
| 35 | legacy broad使用同端点psycopg2 | 调整私有验证环境后复验 |
| 36 | 测试仅替换静态数字地址DNS解析 | 修正fixture/guard |
| 37 | 修复已知llm-store engine所有权并去无效断言 | 调整夹具/行为断言 |
| 38 | reset CLI仅保留已核验bootstrap，启动守卫fail closed | 重做夹具/guard/复验 |
| 39 | M1/M7/M8合并为唯一最终修复波 | 局部DTO/夹具/联测返工 |
| 40 | 明确延期M2–M6五项Minor | 后续归因/SDK/噪声/性能工作 |
| 41 | 刷新受DTO影响的broad，仅精确适用时复用证据 | 补跑受影响检查或修复回归 |
| 42 | 恢复完整后续捕获，RED重建明确AFTER | 补证据并保留历史缺口 |
| 43 | 修复新增行75%不达标，补真实筛选用例 | 增加单测/重做相关实现 |
| 44 | 仅无损压缩历史JSON，保留原哈希和raw | 解压恢复及修正文档链接 |
| 45 | M7越界筛选真实缺陷保留为非阻塞Minor | 未来选择性DTO消费者可能失败，需独立补修 |
