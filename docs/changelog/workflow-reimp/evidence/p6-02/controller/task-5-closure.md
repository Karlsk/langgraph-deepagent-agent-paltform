# P6-02 Task 5 收口（2026-10-06）

TC-P6-02-05 管理员 HTTP 临时调试入口、入站限制和 worker 生命周期已完成，源码范围 `1c03035..2c12a69`。[SPEC](../reviews/task-5-spec-review.md)和[QUALITY](../reviews/task-5-quality-review.md)均独立批准，Critical 0 / Important 0；三项相同 Minor 留最终复核，无需修复轮次。TC-06、TC-07、完整产品七维验收及 P6-03 均待推进。

两路由各自默认20/min，累计真实请求 bytes 后才解码 DTO，不能以 Content-Length 绕过。每次执行重新装配当前事实，hash 相同也不跳过；未 pin/hash/身份/类型/配置/provider/实际 root 工具及非 mock HTTP URL 安全错误均在 recorder 与节点创建前拒绝。安全定位与固定422/503/500消息不回显未知键值或秘密。

新 factory 复用宿主既有 engine，fresh owning Session 同事务完成只读装配、纯执行准备、literal root React 工具事实和 URL 策略，with 退出后才 submit。实际SQLite checkout/事务及错误路径证明真实释放；PostgreSQL 的 REPEATABLE READ READ ONLY、全表零写入与并发快照尚由 TC-07 验证。HTTP validator可能DNS，故安全准入不等同于Task4 DNS-free纯准备；runtime检查保持。

能力 DI clone现有factory/resolver/callbacks，清除recorder/event_sink/workflow_runner，由隔离执行器安装请求专属有界内存记录。live task set持有真实底层工作至完成，shield响应等待；真实ASGI send失败及请求取消都证实一次执行、断线继续、真实结束清空，无结果缓存/历史查询。业务 failed/TIMEOUT仍200，交付serializer故障安全500且不重跑。

最终同源码门禁：819 focused（4条正式React SDK弃用警告）、3588 unit（418 deselected、329 warnings、164.30秒），lint/typecheck/compile/sourceaudit通过。新增可执行语句139/142（97.89%），全app13694/15336（89.29%）分列；非分支/UI/PG覆盖率。真实RED与harness错误、先前过渡passing、原始警告均保留，早期unit-final不作为最终门禁。

controller source-only核对33完整manifest命令、45800历史BEFORE全文来源；六门禁1389项相同当前来源，6产品/测试文件逐一包含，11冻结文件对BASE字节不变。4项evidence-only变化均package.py.txt，未改变app/test。覆盖率JSON与SQLite hash独立核对，无同源码套件重复。原始证据尾随空格保留，产品源码空白检查通过。

工程裁决按时间：fresh owning Session factory/能力DI（错则本地DI、Session ownership与orchestration重作）；纠正直接DB import及纯service冷初始化，最小factory放现有agent_assets_common（错则共享host helper及消费者调整）；正式validate_http_url对已经解析的root literal作执行前准入（错则本地policy/locator/tests调整）。均不改变冻结公共引擎端口或数据schema。

SPEC Minor：325 SQLite ResourceWarnings未闭合根因归属、4个正式React SDK弃用、低层reader测试冗余常量zero-node断言（真实HTTPtrap覆盖存在）。连同Task1 indexed serializer及旧EXP captured span warning留最终整段复核，不能静默消失。后续Task6真实Axios拦截器/mounted panel及TC07PG/产品链/整体复核/七维门禁仍必须完成。

[实施报告](../task-5/task-5-report.md)、[独立证据核验](task5-candidate-evidence-check.json)、[账本快照](task5-ledger-snapshot.md)保存具体任务映射、原始结果和裁决代价。控制器首次在候选提交前误用BASE..HEAD计算coverage触发零分母，未写证书；提交后才验证实际diff，无应用执行或测试重跑。原始复核报告逐字复制并保留relocation/hash。
