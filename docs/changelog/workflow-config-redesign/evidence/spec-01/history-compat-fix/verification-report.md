# Spec 01 历史 Provider 兼容补修验收（2026-10-14）

对象 S01-11/S01-13、N09；用户要求“修复后commit”；基准a72e9699、本地workflow-reimp、不使用worktree。目标仅为只读再验证发现的历史参数装配缺陷，不修改冻结接口、DSL、准入范围、安全边界或普通AgentApp/SubAgent行为。精确源码以source-fingerprints.json与patch.diff.gz标识。

## 结论

本次后端补修及已跟踪源码门禁通过，S01-11/13所发现的阻断已关闭。**当前工作区的前端type-check仍FAIL**：用户未跟踪的src/workflow/v2IoNodes 2.ts第88行语法错误，未修改、未删除、未提交。不得将已跟踪源码的通过结果宣称为当前工作区整体通过。

| 维度 | 结果/证据 |
|---|---|
| 编译 | compileall、make check通过，pyright0 errors0 warnings。已跟踪前端只读导出typecheck/build通过；当前工作区typecheck与force均exit2，分别为副本声明缓存和副本语法错误 |
| 单元 | 全量后端4198 passed/470 deselected/329 warnings，190.84s；非回环TCP拦截。已跟踪前端1418/127通过，26.81s |
| 功能 | 新增35用例真实RED→GREEN，相关87专项通过；PG新增3场景先3failed/4passed，修复后含既有版本/持久化回归48passed，5.10s |
| 接口 | 74既有公共签名保持，build_chat_model keyword扩展不变；ModelConfig/Provider/body/hash无改写；submission精确拒绝保留键不变 |
| 覆盖 | workflow94.47%（≥80%），llm_store100%；新分支有直接行为测试。coverage-summary.json/coverage.json.gz |
| 向后兼容 | 节点/模型两种extra来源的16保留键、旧published root/旧子pin、warm重复/cold重建成功；观察SQL无INSERT/UPDATE/DELETE，snapshot/current mirrors字节/hash不变；app.main导入成功 |
| 性能 | backend-final.log.gz的durations无>5s单测；纯node_types冷导入正常，importtime.log.gz。没有额外性能收益宣称 |

## 修复与行为依据

原runtime把当前新增保留键/alias冲突拒绝规则套用到历史provider配置，snapshot/coldbuild却放行；S01-11/13不允许重定义原合法范围。workflow_overrides非None时，合并成新dict后过滤共享RESERVED_GENERATION_PARAMETERS；这些历史键仍不参与装配，Provider模型/端点/凭据权威，SDK retry0。new-submission checker继续拒绝相关键和重复公开参数；正常两参build_chat_model不进入过滤/新映射分支。

max_tokens原映射优先，含显式0；它为None时采用max_completion_tokens；最终只传一个canonical预算参数，不把第二预算混入model_kwargs。模型行和节点/版本正文不发生清理或改写。

新增单元覆盖真实LLM runnable→Provider facade→store→fake client，保留键来自节点或ModelConfig；assert实际模型、URL、凭据、SDK retry、生成seed、成功输出及原对象不变，不改旧拒绝断言。PG6种历史配置覆盖旧root/子pin的4次真实runnable执行与零写入，正式save/preview/debug/snippet链保持。

独立限定复核C0/I0/M0通过，见limited-review.md；不重跑此前整段复审。

## 证据复用与环境边界

本次没有修改已跟踪前端。当前工作区新增若干用户未跟踪“ 2”副本，正常/force类型检查失败；随后用git archive只读导出HEAD的已跟踪agent-web源码（没有创建worktree/branch），复用已安装包并隔离生成缓存，fresh type-check/build/test通过。用户副本及web-ui-redesign保留。前端UI黄金路径截图/交互证据沿用此前final目录，与本次未改FE的源码一致；模型装配变动由本次实际facade/runnable/PG证明。

一次性PG容器codex-workflow-spec01-fix-pg，标签workflow-config-spec01-fix，绑定127.0.0.1:15449，无产品卷；只创建既有SQLModel schema，不做产品migration。准备阶段宿主导入下载公共分词缓存，见bootstrap-note.md；不把该准备时点宣称零网络。pytest使用fake，无真实LLM调用；全量验收额外阻断非回环TCP，脚本见network-guard.txt。

此前只读探针的private/tmp文件已不可用，本次不复用其缺失原件；重新编写并实际执行的unit RED35及PG RED3、GREEN87/48是持久复现依据。可选旧探针重放因缺文件exit2，prior-probe-unavailable.log.gz保留，不纳入通过门禁。

原P6性能测试会生成3份跟踪JSON：本次值备份到本目录，原文件恢复执行前字节；没有覆写旧验收记录。既有build chunk-size、Pydantic/SDK等warnings如实保留。store/sandbox_worker覆盖补测仍属范围外建议，未扩展修复。

Spec02–04继续未实施/未冻结，无push/merge/deploy。日志/命令/源码fingerprint和无损压缩校验见manifest.json。
