# Spec03 前置与当前基线

记录日期2026-10-15，源码acd5a244，workflow-reimp本地分支；未创建worktree或修改产品源码。此次复用用户刚请求rdp-verification时实际执行的同源码结果，原输出从本次会话临时验证目录无损复制并gzip保存，不把旧报告或collect-only当fresh运行。

结果：4381 unit/467 deselected/333 warnings（222.62s），400真实PG（118.14s），1386前端/131文件（29.81s）；workflow94.37%、合并host LLM94.13%、前端核心99.81%，compile/lint/type/build/signature/dependency/import通过，最慢单测2.74s。原字节SHA、范围与标签记录于[baseline.json](baseline.json)，压缩内容可独立核对。

unit的333 warnings实际包含325个SQLite ResourceWarning、5个既有ReAct弃用、3个SDK测试提示。前次报告将多数称为coverage收集不准确，记录为基线非阻断问题；本阶段规划不擅自更改旧报告或修复范围外fixture。

网络guard禁止真实HTTP/asyncHTTP及外部/本机代理TCP，仅允许本任务owned15449 PostgreSQL；模型/HTTP/工具使用明确offline transport。专用PG已核对身份并删除，未触及部署DB或其他容器。此前浏览器证据在700源码指纹一致基础上复用，仅证明Spec02基线；Spec03最终仍须fresh浏览器及其具体控件行为验收。

计划/§4.21新DTO及接口尚待用户批准，没有关闭Spec03 F01–F09或新技术门控。当前流程进度与批准统一保存在[账本](../progress.md)。
