# Spec02 一次独立整段复核

范围：3ccf1f4a52e75748001cb909e144a8944e744b62..d87ebd4f25f997647b1f5a091343f5755ced7539。
独立 reviewer：spec02_whole_review，gpt-6-astra/high；只读、没有 worktree 或再次派发。92 项专项复跑通过（1.64s）。结论 With fixes，3 Important/P2，无 Critical。

1. provider facade 先合并资源 max_completion_tokens 与节点 max_tokens，使合法跨层覆盖错误触发同层冲突。
2. 实际安装 ChatOpenAI 对未知网关 gpt-5-custom 会静默删除 temperature=0；profile=None 时原检查漏报。
3. 删除伪输出入口后 IoSchemaDialog 的 output/ChatAnswerOutlet 不可达，用户无法主动修复孤立流级声明。

三项均经主代理核对，集中一次行为 RED→GREEN 修复。资源/override 分层传递；实际 SDK 构造后验证显式采样值，无能力猜测、追加请求；工具栏“返回结果/Answer 出口”打开现有流契约面板，不恢复旧伪执行节点。具体证据 review-*-red/green.log。

Declined to judge 及裁决：
- Task9 fresh PG/浏览器/最终文档：合理时点限制，列入 Task9 强制验收，未验证不能标完成。
- 实际 vendor 是否支持声明原生能力：真实请求非本阶段门禁；离线实际 SDK+MockTransport 覆盖 adapter，本次不声称真实供应商冒烟。
- SDN assign：接受已记录 Task5 范围裁决，不在 Spec02 增设 P8 节点。
- 历史 DSL 转换/数据迁移：用户明确产品未上线，不增加兼容门槛。

Minor：本次审查未提出。后续仅针对三项修复作限定复核，不重开整段审查。

## 限定复核及最终关闭

同一 reviewer 仅复核三项修复：#1/#3已关闭；#2的属性检查仍不足，Responses模式 `_get_request_payload` 会再次丢弃采样值。主代理据此增加真实已安装 OpenAI/Anthropic 本地序列化字典检查（预算别名一并验证），不发送请求，也不根据模型名猜能力。`review-serialization-red.log`→`review-serialization-green.log`及最终 `test_workflow_current_parameters.py` 覆盖 provider/env 两条路径、0值和Responses。三项集中修复均已关闭；没有重复整段审查。

浏览器另发现正式output字段路径脱敏为*及完整HTTP调试白名单缺output：字段定位按合法结果名放行、其余键值继续脱敏；UI与宿主调试准备共同补output，真实HTTP普通来源/精确子流来源RED→GREEN，PG零DML/DDL。它们是验收发现，不冒充独立reviewer发现。

最终代码修复提交：cf7f0c05；完整单元4381、PG400、前端1386和静态门禁通过。Task9 fresh PG/browser/文档在最终报告关闭。实际vendor、SDN assign及历史迁移仍按上面的范围裁决；无未关闭Important/Critical，无deferred Minor。
