# Spec 10：只读变量检查与版本摘要

> 状态：已实施，2026-10-19通过[七维验收](spec-10-verification.md)；原预算：2–3 人天。前置：[共同门槛](README.md#2-强制前置门槛)、[spec 09](spec-09-run-dock.md)。

## 1. 交付

底部可折叠变量面板展示声明目录及所选审计实例已记录值；右侧提供只读版本摘要。两者是已有数据的呈现，不交付Dify截图中的运行变量编辑或历史正文画布。

## 2. 变量

T10-01：声明视图复用前置03目录：按input/sys/config/state/nodes等实际namespace分组、名称搜索、类型/来源/可用性提示。目录revision随草稿失效，不把旧权威目录标当前；无有效目录时标暂定或不可用。secrets不显示值，敏感config没有批准展示来源则只显示字段元信息。当前目录与历史run分开。

T10-02：运行值视图消费spec09选中run与实例的input_data/output_data及节点inputs/outputs。存在字段时显示真实值，区分null、空字符串、0、false；缺键或缺审计行默认显示“未记录/无法确定”，只有明确服务端省略标志才标“已省略”，只有明确执行证据才标“未执行”。实施基线登记实际DTO中的判定字段，泛型meta不自动当冻结标志。没有记录的sys/state/config值不能从当前default、目录或definition_snapshot正文补成运行值；额外字段只作审计数据，不加入声明目录。展开与复制采用相同可展示来源规则，敏感来源不因复制绕过隐藏。

T10-03：选择固定为run_id+execution_id/audit_id+path，显示iteration/attempt/sub_run；切实例更新值，不把多轮合并成全图VarPool。选中版本不一致时以审计值为准并标记契约差异；所选字段消失时保持失效提示而不自动选另一同名字段。大对象展开/复制只限服务端已返回的可展示数据，原脱敏/省略标记保留。

T10-04：底部默认收起，展开建议240px，可本页resize；宽度只在画布区，右侧面板仍独立。主题/开合不改DSL或dirty，变量搜索/选中不发运行请求；不引入持久化运行样本。无run时只提供声明视图。

## 3. 版本摘要

T10-05：复用listWorkflowVersions真实分页，显示version、kind、status、created_at、comment。加载/错误/空态与上一页/下一页明确，按workflow ID/request generation处理旧响应。当前版本只来自已保存元信息，dirty时提示草稿尚未保存；不存在本地草稿“历史快照”假条目。

T10-06：摘要列表行不提供“预览画布/恢复”按钮，不把version contract的inputs/outputs当完整定义。无完整正文能力也不回退当前图、运行快照或最新版本伪装所选历史。查看摘要不切换编辑定义、不更新pin/status/undo；历史完整阅读或恢复另立spec且需后端契约授权。

## 4. 触点

新VariableInspector/VersionSummaryPanel，前置catalog/labels/DTO、spec09运行选择及api/workflow版本摘要。目录与审计类型各自建前端view model，不能将不同来源混成一个可编辑state。

## 5. 任务

- [x] UI10-A：RED覆盖目录revision、缺失/null/零值、实例隔离与版本请求竞态。
- [x] UI10-B：实现底部声明/运行值两视图、搜索与只读数据展开。
- [x] UI10-C：迁移分页版本摘要，明确无正文/恢复边界。
- [x] UI10-D：门禁及双主题/长数据/面板开合浏览器验收。

## 6. 验收

1. 无run只显示声明；开始新运行、切实例、切ID不遗留前次值，旧请求不覆盖当前。
2. 两次同节点执行的不同值分别可查，0/false/null与缺失区分；没有标志的历史数据不猜省略或未执行。
3. 未记录state/sys值不伪造；敏感来源不展开或复制明文，不从快照正文补值，实际脱敏/截断标志保留。
4. 版本摘要跨页正确，失败重试可用，comment长文本安全以文本显示。
5. 主题、resize、搜索、版本摘要点击前后DSL/dirty/undo/pin完全不变，不新增保存/执行请求。
6. 展开底面板后画布仍可操作，768覆盖方式可关闭，键盘焦点不进入隐藏区域。

## 7. 范围外

完整运行state快照、写变量/重置、暂停/从节点续跑、历史正文API/恢复、运行数据本地持久化。

## 8. 实施准备（2026-10-19）

本地`workflow-reimp/25545dca`，准备前干净、无worktree。09/09A联合补修已验收；413份源/测试/配置/依赖指纹一致，采用1932项/205文件及type-check/build前置证据，本轮新跑目录/发布/审计/宿主等86项/7文件通过。已形成[四任务实施计划](../../superpowers/plans/2026-10-19-web-ui-redesign-spec-10.md)，等待审阅确认；当前未编写Spec10产品代码。

现状：`catalogEntries`与designer目录失效机制可直接复用，目录只有path/type/description及node scope等元信息，没有secrets段或值展示授权标志。运行详情提供run input_data/output_data及node inputs/outputs；持久记录器已脱敏，节点DTO的泛型meta不提供冻结省略/未执行标志。变量值仅消费已授权持久审计；所选live execution未关联明确audit行时显示无法确定，既有实时结果仍由09显示。缺失sys/state/config不从default或snapshot补值；复制和展开同源，保留服务端脱敏/截断内容。

底宿主已有240px/resize/覆盖/inert能力，本轮计划无run也可展开声明，保留原运行实例入口；右侧通过原草稿守卫接版本摘要。版本接口已有真实page/pageSize，当前历史popover在Actions内；计划抽为共享摘要组件，设计器停靠、列表保留popover。冻结路径/body/storage不改，仅允许版本GET的可选本地AbortSignal透传。实施方式沿用当前会话和最后一次独立复核；证据仅本地ignored，11仍未实施。

## 9. 实施与验收关闭（2026-10-19）

用户已确认[四任务计划](../../superpowers/plans/2026-10-19-web-ui-redesign-spec-10.md)，本地当前分支实施，无worktree。底部声明/授权审计值/既有实例三个入口及右侧真实分页版本摘要已交付，列表popover复用共享摘要。目录输入阶段即失效；失效实例/字段不自动换同名值，缺失值不补default或snapshot；版本元信息仅来自canonical成功读取/保存的只读savedMeta。

最终1971项/212文件、type-check/build、10模块行99.12%–100%、双主题8组尺寸及审计复制/子流/分页/焦点浏览器通过。一次整段复核1 Important集中修复，无延期Minor。代码提交ac983fdf、74811621、4db1414b、c6530993；完整逐项证据、裁决、真实失败及验证边界见[验收报告](spec-10-verification.md)。第8节为实施前时间点，当前状态以本节为准。证据仅本地ignored，Spec11仍未实施；未push/merge/deploy。
