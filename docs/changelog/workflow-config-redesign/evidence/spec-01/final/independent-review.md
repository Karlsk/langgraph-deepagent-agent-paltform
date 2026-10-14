# Spec 01 独立终审与一次修复

2026-10-13；独立只读 reviewer `/root/final_review`（gpt-6-astra，fresh context）评审完整产品范围 `f0ec797b..30eedc37`，并阅读历史 PG 集成测试。未修改工作区、未复跑昂贵套件。执行器要求一次修复、行为回归及完整套件，不再派复审。

## 评审原结论

Critical 0，Important 2，Minor 0；`Ready to merge? With fixes`。描述深隔离与原子注册、提交/快照分离、删除指纹守卫、React 单模型重试、前端失败重试及请求代次得到肯定。

1. **历史快照新增参数冲突**：`build_chat_client()` 无条件执行新增校验。旧 `extra_params={"top_p":0.8}` 的 snapshot checker 与冷编译通过，实际装配却抛 ConfigError；违反批准提案 §3 / S01-11/13。
2. **插件描述默认输出与 runnable 不一致**：目录声明 result:str，而工厂只转发 `node.outputs or None`；标准 BaseNode 插件 runtime.outputs 为空，缺字段及 result=42 均逃过正式输出门禁。

## 一次修复及验证

五项行为回归在 [review-red.log.gz](review-red.log.gz) 全部失败，原因分别为输出未拒绝／注册快照未消费／历史装配 ConfigError。修复后 [review-green.log](review-green.log) 86 个相关用例通过，最终 [backend-final.log](backend-final.log) 4163 unit 通过。

- 新增冲突留在 submission checker；删除运行期新增前置校验，旧环境 model_kwargs 与 provider 覆盖参数通过实际 fake 模型调用。原三条参数拒绝测试改在提交准入断言，保留精确字段路径和 snapshot 不收紧断言；未降低新提交门禁。
- factory 从一次注册锁读取构造类与深隔离默认输出，仍按冻结形状传递 `outputs=node.outputs or None`。仅在 DSL 未声明且构造实例未提供契约时补描述默认；已有 v2 构造默认和旧二参插件行为保留。构造时重注册测试证明不会混用新描述。
- PG 增补旧 root/旧子 pin 的环境及 provider extra_params 表示；正式 runnable 输出缺失／错误类型均被拒绝。

## 本地验收发现

真实浏览器发现 Loop 选择按钮被溢出的 Vue Flow pane 截获鼠标点击；DOM elementFromPoint 指向 pane，键盘 Enter 可正常激活。给 designer-body 独立层叠上下文、草稿条定位后，命中元素变为 loop-delete-keep，鼠标三策略验收通过。证据 [browser-loop-click-red.json](browser-loop-click-red.json)、[browser-loop-keep.json](browser-loop-keep.json)、[browser-loop-members.json](browser-loop-members.json)。属于同一次收尾修复；无产品语义调整。

## Declined to judge（完整保留）

- 未接入产品的旧 useWorkflowDesigner 空 config：全库无产品调用，当前页使用 V2，不判用户回归。
- HTTP method 模板字符串被枚举拒绝：基线构造与宿主准入已经如此，不判新增缺陷。
- revision 已知值白名单：批准接口定义内容 hash，不能自行要求固定枚举；执行者裁定以 DTO 结构有效性识别响应，合法新 hash 可以消费。
- Python 专用输出编辑、新输出执行语义、完整撤销：属于 spec 02–04，不提前实现。
- N09 PG／浏览器／验收：评审时主任务正在执行，不把未收口证据判作产品缺陷。
- 用户 docs/changelog/web-ui-redesign 修改：未检查。

未采纳的 Important/Critical：无。Deferred minors：无。终审是代码评审；七维与浏览器/PG 验收另见 [verification-report.md](verification-report.md)。
