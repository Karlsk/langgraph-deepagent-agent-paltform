# Spec03 一次独立整段复核

审查范围：4ce948e7086c9ec9dc08e560976a1d60b735f9e1..ed32fe3ed3d254caa8f344eec9f3e10bf90cb335。
复核者：fresh-context gpt-6-astra / high，独立只读子代理 spec03_whole_review；未派发二次复核。
输入：批准计划、Spec03、总设计、CONTRACT-v2 §4.21、完整 diff、唯一账本全部 Ruling 与原样 Review Focus。

## 独立结论

候选复用已有作用域证明，明确区分 ref/template/类型收窄；只读快照事务、错误分类、安全投影和异步身份一致；草稿按节点/路径归属；消息/HTTP/ReAct 有运行路径验证；无历史 DSL 适配层。

Critical：无。Important：两项。Minor：无。Declined to judge：空。Ready to merge：With fixes。

1. BoundValueField.vue 64–66 / StructuredValueEditor.vue 20：unset 或旧值切换 object/list 会写父级错误草稿，而新增条目被同一草稿阻止，普通表单不能完成初始化。复核者以实际 Vue mount 在内存中复现两种类型，添加按钮 disabled 且不 emit。
2. variable_candidates.py 56：consumer 数字索引 5000 位通过 DTO，却在 int(segment) 抛 ValueError，非法 consumer 返回 500 而非约定 422。复核者直接复现。最初建议 Minor，执行者按公开 API 约定与实际错误效果重评 Important，最终报告已采用。

另：作者在 fresh PG 先发现运行审计 snapshot 补入缺省 default:null，与保存正文不一致；独立报告确认须修复，不重复记为独立发现。

## 唯一修复轮次

- 容器初始化：四种 unset/旧字符串 × object/list 新测试真实 RED→GREEN；显式初始化按钮提交 {} / []，点击前保留旧值，随后可添加真实类型子值。
- 超长 consumer 索引：API 级回归真实 RED→GREEN；转换前用容器范围限制数字长度，返回 VARIABLE_CONSUMER_INVALID/422。
- 审计存在性：专用 omitted/null/0/false/嵌套/opaque JSON 原值回归真实 RED→GREEN，registry 复用既有纯声明投影，不改快照 hash 或正文。相关旧测试更新为当前声明存在性断言；fresh PG 正文相等回归通过。

修复后的冻结源码全量后端4452、前端1486通过；79条保存/快照/PG集成组合通过。精确命令、初次失败和最终日志见 commands.json；浏览器与七维验收另列。没有遗留 Critical/Important/Minor，没有以复核替代验收。
