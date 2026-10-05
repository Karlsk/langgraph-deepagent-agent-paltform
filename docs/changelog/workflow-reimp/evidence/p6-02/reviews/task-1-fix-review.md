- **I1 — 默认值存在性跨真实 DTO JSON 往返** — **ADDRESSED**。`app/schemas/workflow_debug.py:33` 的 debug 边界 serializer 按真实 `FieldDef.model_fields_set` 省略未声明的 default，保留显式 null；`tests/unit/workflow/test_node_debug_models.py:76` 实际经过 PrepareRequest JSON → 目标分析 → PrepareResponse JSON → ExecuteRequest → 再分析，两个分支分别保持 has_default=false/true；`:122` 覆盖嵌套 requirement.fields。冻结 DSL 的普通 dump 及 canonical hash 口径未改。已 materialize 为 null 的旧存储 JSON 不可恢复省略来源，报告明确了此兼容边界，没有伪称能恢复。
- **I2 — terminal 子流来源必须用有效 pin 输出契约发现** — **ADDRESSED**。`app/workflow/validation.py:1707` 从原 sink/END/body 归属发现候选，`:1869` 将 terminal subworkflow 纳入所需声明归一化，再由 `:1916` 的实际有效 outputs 判定唯一提供者；`:341` 保持 source-only 路径只获取输出声明。`tests/unit/workflow/test_node_debug_validation.py:507` 的 outputs=[] 唯一 pinned 来源通过，隐藏的第二提供者仍拒绝，无关 nonterminal 未配置子流不触发加载，原草稿输出不变。
- **I3 — 必要原拓扑证明与无关后继隔离** — **ADDRESSED**。`app/workflow/validation.py:1683` 反向闭合目标/引用源的全部前驱和相关 loop owner/member，回到证明节点的任何路径及 SCC 均留在锥内；`app/workflow/topology.py:464` 保留原入边、出边、真实端点和 edge index，`:371` 将离锥端点作为 postdominance 边界，未改造 DSL 或补边。`:528` 仍按原 entry 的可达性选激活 source，`:539` 保留 body 内与 loop 外保证。`tests/unit/workflow/test_node_debug_validation.py:535` 覆盖指定 harmless successor 反例和回流反例；`:622` 证明真正 AND join 可见、条件 merge/离开分支不能制造保证；`:649`、`:663`、`:672`、`:731` 分别覆盖后继环、双 owner、未知原前驱、相关 SCC 轮次入口/回边/exit 可见性。完整 topology 默认入口保持原有分析；未发现修复引入的作用域放行。
- **I4 — 所选 key 冻结结构规则** — **ADDRESSED**。`app/workflow/validation.py:581` 复用原 `_check_node_keys`，`:1888` 仅选择当前目标调用。`tests/unit/workflow/test_node_debug_validation.py:560` 经真实 WorkflowDefinition.model_validate 后仍得到精确 `NODE_KEY_INVALID` 与 `definition/nodes/0/key`，未复制宿主规则或放宽 `NODE_KEY_RE`。
- **I5 — 已接受深层有限 JSON 的预检与副本异常** — **ADDRESSED**。`app/workflow/validation.py:1584` 同时验证 finite JSON、真实 JSON serializer 和 deepcopy 能力；`:1596` 定位各 Any 默认/配置/输入/条件并检查完整定义容器；`:1628` 区分来源输出声明和实际 selected child 完整 pin 调用树；`:1840` 在第一次深复制前报告问题。`app/schemas/workflow_debug.py:109` 同步请求边界；`:2044` 的值校验继续在默认、binding 和 context 拷贝前预检。`tests/unit/workflow/test_node_debug_models.py:148` 的 600 层默认以安全 ValidationError 拒绝；validation 测试 `:574`、`:593`、`:687`、`:712`、`:753` 覆盖原定位、binding、child 输出、item、实际后代；`:602` 的 100 层默认经过真实 DTO JSON、默认填充和 VarPool 读取成功。不会把所有深层 JSON 一概禁止，宿主 hash 前置预检交接明确。

### New Breakage in the Fix Diff

- **Minor — indexed include/exclude 会使新增 serializer 失败**。`app/schemas/workflow_debug.py:48` 把原列表与已由 Pydantic include/exclude 过滤的序列化列表做 `zip(..., strict=True)`。包含两个 FieldDef 的 DebugRequirement 调用 `model_dump(exclude={"fields": {0}})`，在 python/json 两种 mode 均抛 `PydanticSerializationError: ... zip() argument 2 is shorter than argument 1`。应按实际 include/exclude 的原索引遍历，或将存在性处理限定到不会破坏标准过滤的字段序列化边界。已保存窄探针、argv、exit、原始日志与源 SHA；完整无过滤 wire 序列化及本任务指定 roundtrip 不受影响，因此不升为 Important，不阻断本轮。
- **Critical/Important 新回归：None**。

### Out-of-Scope Observations

- **None**。没有对未改业务代码、Task 2+ 或既有全任务审查结论重新开展广泛评审。

### Checks

- **检查范围**：FIX_BASE `a50e5f646b5a966864b5f108b1f02bc602cce6f2` → HEAD `ca162cb35ea3d5e33596c0dcd20a3c98c27f5864`；按提供的完整 diff 分产品/测试、证据 runner/manifest/coverage/audit 两遍审阅。重复历史源码按字节/SHA 核对，没有重新导出 git range、修改产品/测试/config/index/HEAD/branch 或委派。
- **冻结与 schema 检查**：diff 中公共引擎签名、DSL 数据类和 DTO 字段声明未改；schema hook 仅移除当前模型 serializer 描述后交还 Pydantic。独立窄探针通过全部 13 个公开 DTO 的 validation/serialization 模式 object、additionalProperties=false、完整命名 properties 检查。既有 schema 回归失败、Self serializer probe、typing/fixture 失败原样保留，均未当作最终成功证据。
- **既有测试证据检查**：读取 immutable runner，核对实际 argv/exit 与原始日志。最终仅采信 `fix1-final-focused-04`（465 passed）、`fix1-final-unit-03`（3285 passed / 418 deselected）、`fix1-final-lint-02`（All checks passed）、`fix1-final-typecheck-02`（0 errors / warnings / informations）、`fix1-final-compile`（exit 0、空日志）。未重跑已通过套件。
- **独立只读完整性检查**：`task-1-fix-review-check-runner.py` 验证 2,912 项历史快照的完整字节长度、UTF-8、SHA；最终五组各 112 项与当前文件逐字节一致。直接从所提供 diff 与最终 coverage JSON 重算本轮 140/146 = 95.89%，与报告一致；整 Task 609/634 = 96.06% 为本任务证据口径，Task 7 整仓最终验收仍未发生。
- **新增窄探针**：`env P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh uv run python <workspace>/task-1-fix-review-check-probe.py`，exit 0；只核查新增 hook 与此前证据没有回答的 indexed serialization 疑点。脚本完整字节先保存，再执行；记录为 `task-1-fix-review-check.command.json` / `.log`，包含精确 argv、时间、112 项消费源码及脚本/wrapper SHA、exit、raw-output SHA。无 app.main、网络、DB、LLM 或业务节点执行。
- **提交状态解释**：Fix 报告末尾 git 审批容量失败是保留的历史记录；控制器已将同一测试源码的精确任务文件提交到上述 HEAD，不视为仍然阻塞。

### Verdict

**Fix round: All findings addressed, no new Critical/Important breakage** — I1–I5 全部关闭；0 Critical、0 Important、1 Minor（indexed include/exclude serializer 兼容性），0 out-of-scope。Minor 留给控制器登记，不延长本轮重要问题修复循环。
