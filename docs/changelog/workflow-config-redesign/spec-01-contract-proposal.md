# Spec 01 契约修订记录（已批准、已归档）

> 本文是2026-10-13的批准记录，不是第二份实施spec，也不再作为待审提案。有效接口已集中到[CONTRACT-v2§4.19](../workflow-reimp/CONTRACT-v2.md)。
> **2026-10-14用户明确产品尚未上线，无历史兼容要求。** 下文旧版本/兼容策略仅记录当时决定，不约束后续设计；当前范围以[正式Spec 01](spec-01-node-descriptors-consistency.md)及[总设计](00-overall-design.md)为准。
>
> 2026-10-13；基准 `f0ec797ba273b46a08a74dee81dbecbf29de13ce`。**2026-10-13 用户已确认，定向同步到权威契约**。
> 依据：[spec 01](spec-01-node-descriptors-consistency.md)、[总设计](00-overall-design.md)、[现行权威契约](../workflow-reimp/CONTRACT-v2.md)。
> 用户已授权实施 spec 01，并明确在本地 `workflow-reimp` 分支开发，不使用 worktree。用户后续明确“确认两份文档，开始实施”；采用当前会话实施＋独立终审。

## 1. 需要裁决的具体条款

| 现行约束 | spec 01 要求 | 推荐修订 |
|---|---|---|
| CONTRACT §4.5：草稿未知插件不妨碍结构校验；当前保存没有注册类型门禁 | S01-09：未注册类型在保存/预检拒绝 | DSL `Node.type: str`、`config: dict` 不变；结构检查仍可返回其他诊断；新提交的完整保存/预检新增 `NODE_TYPE_UNKNOWN`，定位 `nodes/{index}/type`。已注册插件仍合法 |
| CONTRACT §3：validation 不导入运行节点；§4.8 config 由节点模块公开导出 | S01-10：默认输出、输入类型及配置描述单源 | 新增纯数据/语义模块；运行节点继续重导出同一 config 类；validation/catalog 不导入节点、factory 或宿主。共享描述注册只操作内存 |
| CONTRACT §4.5 冻结 ValidationContext 字段；没有提交/快照策略 | S01-11/13：新提交严格检查，旧快照和子流 pin 不重新收紧 | 在 ValidationContext 尾部添加 `node_admission: Literal["submission", "snapshot"] = "submission"`；所有既有函数签名不变。递归检查已钉子流一律使用 snapshot；纯 build 使用 snapshot，原构造模型及动态门禁仍执行 |
| CONTRACT §4.7：list/json/无 fields object 的节点输出只验存在；§4.15 工作流容器输出检查更严格 | S01-12：显式兼容策略 | spec 01 仅补差异回归，**保留 v2 节点输出原行为**；不调用工作流检查器替代节点检查。进一步收紧留到 spec 02 新 schema 的独立裁决；json 黑盒不变 |
| CONTRACT §4.16：没有节点描述只读 API | 总设计 D05、spec §4 | 新增认证、限流、无 DB 依赖的 `GET /api/v1/workflows/node-types`，在动态 ID 路由前注册，成功为宿主 200 信封 |

批准后将上述条款定向同步到 CONTRACT 的 §2/3/4.5/4.8/4.16/13；不改现有 DSL、GraphBuilder、registry、NodeDeps、ChatModelFactory、异常族或 Phase 签名，不预先引入 schema 3 或 output 节点。

## 2. 描述与注册接口

描述 DTO 名称冻结为 `NodeDescriptor`，定义于 `app/workflow/node_descriptors.py`。HTTP `data` 为 `{revision: str, node_types: list[NodeDescriptor]}`，按 type 排序；revision 根据规范描述内容生成稳定 hash，同一内容与同一注册状态得到同一 revision。

| DTO 字段 | 类型与语义 |
|---|---|
| type / revision | `str` / `str`，注册 key 与该类型语义描述版本 |
| config_schema / defaults | `dict[str, Any]` / `dict[str, Any]`，由原 Pydantic 模型生成；required 字段不虚构为模型默认 |
| input_slots | `dict[str, InputSlot]`；slot 含 accepted_types、required、supports_ref、supports_template、exclusive_with；开放键集由 `inputs_open: bool` 明示 |
| output_mode | `Literal["fixed", "declared", "dependency", "response-schema"]` |
| default_outputs | `list[FieldDef]`，v2 冻结默认契约的深隔离副本 |
| capabilities | `NodeCapabilities`：debug_supported、topology（ordinary/loop）、side_effects；不声明无条件 token 流资格 |
| editor_hints | `dict[str, Any]`，JSON 数据，控件/分区及必填字段的编辑占位；不执行远程脚本 |

`static_check` 为服务端纯 callable，不进入 HTTP DTO。纯模块使用本地 `NodeStaticIssue(code, path, message)` 返回违规，由 validation 适配为现有 `ValidationIssue` 和当前 Phase；避免描述模块反向导入 validation。值引用仍用正式解析器。

注册实现建议放在 `app/workflow/node_types.py`，持有描述与不透明构造 callable 的单一注册项，模块不导入运行节点或宿主。factory 保留统一 lookup，无 type switch。纯配置放在 `node_configs.py`；LoopConfig 和 SubWorkflowNodeConfig 继续引用现有纯模块，原公开路径不变。

建议保留旧调用 `register_node_type(type_name, node_class)`，允许关键字 `descriptor=None`、`static_check=None`。旧二参插件注册自动生成最小开放描述（开放配置/输入、无推测默认输出、高级 JSON 编辑）；提供完整描述的插件校验 `descriptor.type == type_name`。旧插件不必为热/冷编译改构造函数。此兼容适配需要随本提案确认；不要求旧插件突然增加必填方法。

六类内置描述分别对应 llm/react 的 fixed、http 的 response-schema、python 的 declared、subworkflow 的 dependency、loop 的 fixed。描述和 factory 注册必须同原子步骤替换；返回值、默认配置与输出副本不能污染注册项或下一次请求。初始化不读环境值、不连接 DB、不构造 client 或解析工具。

## 3. 提交与快照策略

- submission：对当前提交的已知节点按原配置模型校验，多余配置字段仍按其模型拒绝；新增静态参数冲突/不支持项与必填输入检查。普通表单保留未知字段是编辑保真，不等于服务端接受已知类型的所有未知字段。
- snapshot：原配置模型和原动态门禁继续有效；不套用新增字段范围、必填输入或新增冲突规则。历史正文、版本 hash、published 状态和 pin 不改写；最新 descriptor revision 不解释历史 defaults。
- PUT/preview 复用完整提交准入；debug/snippet 只检查其既有相关范围。无关未注册/坏配置节点不得扩大局部阻断范围。子流事实与 provider 可用性仍由宿主服务门面注入；纯描述不能代替这些服务。
- build 共用纯 checker 的 snapshot 策略，再运行原工厂/构造规则；正常运行仍使用 DB 当前定义或不可变快照。新提交必须先过 submission 门禁，不能靠 build 的策略绕过保存。
- 新增 `NODE_CONFIG_INVALID`、`NODE_PARAMETER_CONFLICT`、`NODE_PARAMETER_UNSUPPORTED`、`NODE_INPUT_REQUIRED` 及上述 `NODE_TYPE_UNKNOWN`，均使用现有 issue 模型；固定字段给精确路径，用户控制的任意键按现有脱敏定位规则处理，错误不回显配置值。

## 4. 参数 bug 修复与历史变化记录

这部分是 S01-03/04 已明确要求的 bug 修复；不改变 v2 缺省 temperature=0.7。审批不授权更换 provider 工厂目前使用 OpenAI 兼容 client 的策略。

| 参数 | 当前缺口 | 修复行为/历史影响 |
|---|---|---|
| temperature | env/provider 已传，但与额外参数可能冲突 | 显式 0 保真；无覆盖仍使用原 0.7。新提交冲突给字段错误 |
| max_tokens | OpenAI env 未传；Anthropic 使用 `or 4096`；provider 已映射 max_completion_tokens | env 传值，仅 None 使用原 Anthropic 4096；provider 保留既有命名转换。旧快照中原未应用的值开始生效，含 0，不偷偷变为默认值；不支持值按 client/供应商能力明确失败 |
| top_p | 所有路径未显式传；宿主工厂未装配 | 非 None 含 0 传入对应 client；旧显式值开始生效。新提交对越界值给字段错误，历史配置模型不新增范围约束 |
| extra_params | env 通过 model_kwargs；provider 未透传且宿主丢其他项 | 节点覆盖 provider 默认，支持的生成参数透传；端点/凭据/model/重试等保留键不可作为额外参数伪装覆盖；新提交重复配置给字段错误，实际 SDK 拒绝项也不得吞错 |
| retry | LLM 使用 tenacity；provider SDK 同时启用全局 retries；React 不重试整个 agent | LLM 节点调用由 tenacity 唯一负责，SDK=0；React 只在单次模型调用边界用 tenacity，不能重跑已经执行的工具/整个 agent。宿主其他调用者的默认重试保持原样 |
| model 身份 | LLM 输出及日志使用 config.model_name，而 provider 可解析另一实际 model_id | 优先实际响应/已装配 client 身份，无身份时用既有配置值。通过调用局部值传给输出/审计，不保存跨 run 可变实例身份 |

不以温度/top_p 等通用范围假装知道所有模型的能力；静态可确定的不支持项预先定位，依赖实际资源的能力错误由宿主解析/装配返回脱敏字段诊断。测试使用 fake client 和 stub provider，不调用真实模型。

## 5. 删除与草稿（D07）

保持完整 DSL 作为真源。删除纯函数先计算所有节点/边/body/布局/output source 变化，再由一个安装操作替换文档与画布投影。右键、面板、键盘、批量删除共用；确认等待期间有文档变化则旧操作失效。

删除入口置空 entry_point，显示可定位“请选择入口”，不自动选择其他节点；删除最后节点允许本地空草稿但正式保存拒绝。删除 Loop 前明确选择保留成员/同时删除成员/取消，依赖影响与选择在一次确认中展示，项目 useConfirm 执行最后确认；不隐式补跨边界连线。原 ref、模板、输出字段草稿及 workflow.outputs 保留，显示失效位置。

JSON 语法错误保留原文本，必须修复或明确放弃；合法 JSON 的语义问题不锁编辑，由预检/保存阻断。草稿状态带节点/区域所有权；子表单初始 invalid 不能被父 mounted false 覆盖。关闭/切换只能移除已销毁区域的锁；不得靠清锁丢弃未确认文本。该最小状态机制由 spec 04 复用，不新增撤销框架。

## 6. 批准与后续状态

用户2026-10-13确认本记录及实施计划；Spec 01随后实施、独立复核并验收。2026-10-14文档收口将精确接口归入权威契约，移除后续历史兼容目标；本文件保留当时决定供追溯，不再等待批准或承载第二套实施要求。
