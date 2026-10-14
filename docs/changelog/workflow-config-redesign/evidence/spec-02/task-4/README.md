# Task 4 — writer and publication proof

范围：O04/O05，正式绑定共同写检查与required完成证明。

- `check_output_writers`以有效first-match边求活跃writer；同名writer只在共同支配、非循环的条件门下分属不交叉分支时放行。并行同名、独立选择、重叠分支及未证明互斥均拒绝；逐writer字段定位。
- 不采用字段并集或祖先集合替代required证明：正规化正式output的producer组交给现有`guaranteed_completion_groups`。chat字段与Answer保持原证明。
- 正式绑定均必需解析，所以节点字段required=false不代表执行时可跳过；流required=false仍表示不同成功路径可缺字段。
- 真实StateGraph验证互斥同名、并行不同字段、不同长度join、共享AND join后条件选择、静态假/真剪枝、重复边、Loop零轮、环外出口、有效fallback。形状冲突另由纯正规化拒绝。
- `red.log`：10 FAIL / 35 PASS；`inferred-red.log`证明发布必须先正规化。GREEN专项46 PASS，见`green-final.log`及之后回归。
- `core-coverage-final.log`：64 PASS，output_bindings87.38%，>=80%。
- `check-final.log`：lint/typecheck PASS，0 errors/0 warnings。
- `samples-final.log`：仓库内5例+SDN模板及ref规则71 PASS；本机gitignored草稿保持原字节。
- `unit-final.log.gz`：4293 PASS / 470 deselected / 5既有ReAct提示，157.12s；外部网络guard开启。中间静态开发夹具失败/纠正日志保留；三类性能生成证据保存在本目录，旧证据字节恢复。

Task 5继续统一全入口正规化、当前静态准入、snapshot/debug/snippet范围；Task 6–9仍未完成。本任务通过不代表整个Spec02完成。
