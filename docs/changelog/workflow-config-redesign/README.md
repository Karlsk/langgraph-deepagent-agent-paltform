# Workflow 配置与编排改造 specs

> 创建日期：2026-10-13。状态：**spec 01 已获批准并实施中；spec 02–04 为设计草案，未实施、未冻结**。
> Python 基线：`workflow-reimp` / `f0ec797ba273b46a08a74dee81dbecbf29de13ce`。
> Go 对照基线：`59d701c`，项目 `go-hify` 的 `internal/workflow` 与 `web/src/views/workflow`。
> 本次仅新增本目录文档；未修改产品代码、旧 CONTRACT、数据库、依赖或测试。

> **2026-10-13 后续实施授权**：用户另行要求 `$rdp-imp spec-01-node-descriptors-consistency.md`，参考总体设计，并指定本地 `workflow-reimp` 分支、不创建 worktree。spec 01 已完成[编码前基线](evidence/spec-01/baseline/README.md)，[契约提案](spec-01-contract-proposal.md)与[实施计划](../../superpowers/plans/2026-10-13-workflow-config-redesign-spec-01.md)已获用户确认，定向契约已同步；spec 01 进入实施，独立复核/验收未开始。下文“仅探索和文档授权”及“未运行测试”属于此前文档调查时点；spec 02–04 继续未实施、未冻结。

## 1. 目标与结论

保留 Python 已有执行、版本、审计和调试能力，降低节点配置和流程编排成本。采用一份总设计、四份可独立验收的实施 spec；按用户可完成的行为拆分，每份同时覆盖所需前后端，不按语言拆分。

本目录承接用户要求：Python 的丰富功能尽量保留，以用户认可的 Go 配置体验为参照，根据实际代码决定改造范围。Go 的字符串池、单路径执行、无版本 pin 等能力边界不移植到 Python。

## 2. 文档导航

| 文档 | 用途 | 前置依赖 |
|---|---|---|
| [00-overall-design.md](00-overall-design.md) | 当前事实、总设计、共享不变量、契约决策、实施顺序和规模判断 | 无 |
| [spec-01-node-descriptors-consistency.md](spec-01-node-descriptors-consistency.md) | 修配置一致性；统一节点描述、静态准入和模型参数装配 | 总设计 |
| [spec-02-output-contract.md](spec-02-output-contract.md) | task 正式输出映射、LLM 结构化结果、DSL 版本和历史快照兼容 | spec 01 |
| [spec-03-node-forms-references.md](spec-03-node-forms-references.md) | 专用表单、所钉子流参数、上下文变量选择 | spec 01、spec 02 的接口与输出契约 |
| [spec-04-editor-orchestration.md](spec-04-editor-orchestration.md) | 文档变更、草稿状态、分支、Loop 容器、撤销重做 | spec 01–03 |

建议交付顺序：`01 → 02 → 03 → 04`。02 内拆为“显式输出”和“结构化 LLM”两个任务组；04 内拆为“状态收敛”和“编排体验”两个任务组。接口冻结后，03 可以提前开发不依赖新输出语义的 HTTP/Python/子流表单，但阶段验收仍须依赖项通过。

## 3. 草案与现行契约的关系

现行权威仍为 [CONTRACT-v2.md](../workflow-reimp/CONTRACT-v2.md)。该文件头部状态仍为 v2.6.5，§13 已记录最新 v2.7.0 的 UUID 与显示名裁决；不能只读取头部判断现状。

本目录不构成对现行冻结契约的自动覆盖。尤其以下内容属于**建议的新契约**：统一描述 API、DSL `schema_version: "3"`、真实 output 节点、结构化 LLM 配置、按消费者获取变量候选和历史版本输入契约接口。实施前需将接受的决策落实到新的权威契约；有冲突时不得直接修改旧实现以“兼容”本草案。

用户本次授权的是最新代码探索和 spec 落盘，不是实施、发布、提交或数据库迁移。本文档中任务全部未开始；勾选仅在完成实现与验证后进行。

## 4. 最新提交纳入情况

已重新核对 `17529235..f0ec797b` 产品差异、相关测试和当前源码：

- 新建节点用 `crypto.randomUUID()`；单节点配置 key 只读，修改显示名不会改引用。
- 后端节点 key 接受旧 slug 与小写 UUID 外形，字段 key 仍是 slug；旧节点不迁移。
- `labels.ts` 翻译显示名；原始引用和审计身份仍使用 key。
- 移除 `v2Refs.ts` 及单节点重命名机制；不再规划“补齐 renameNodeKey”。
- 右键/配置面板删除已清入出边并解绑输出 source；其他入口、入口节点、Loop 成员和下游引用仍需一致处理。
- 空输出行降为 warning、面板挂载/重开复位、草稿阻断提示已加入；本计划不重复开发这些功能，补足组合场景与状态所有权。
- UUID 粘贴冲突分配新 UUID；无冲突仍保留原 key，旧 slug 冲突仍加后缀。

“不可变 key”当前是普通前端编辑约束：全文 DSL 替换仍能删除旧节点并添加新身份，后端并未建立跨版本节点身份不可修改约束。本计划不新增一个无法区分“改 key”与“删旧建新”的数据库门禁。

## 5. 验证声明

调查使用源码、git 差异和测试代码；没有运行 pytest、Vitest、类型检查、构建、浏览器或真实模型调用。已有测试是验证资产，不能当作本次通过记录。实施验收必须包含自动化与真实浏览器；不能用 happy-dom 事件测试代替鼠标、输入法、拖拽和完整保存运行链路。

本目录最终检查仅验证文档结构、相对链接、任务编号和 git 改动范围。运行门禁与用例详见各 spec。
