# Task 6 — formal executable task outputs

O07：palette创建真实UUID output，使用definition.nodes和标准节点选择/批量删除/复制/调试。inputs绑定来源，outputs字段契约；ui_layout仅记录位置。输入伪节点与注释仍仅展示；END使用只读结束节点，不再重映射为任务伪输出。

- 冻结helper `setOutputBinding(node, field, value)` / `removeOutputBinding(node, key)` 已对齐CONTRACT§4.20。推导支持声明ref、object子字段、模板、字面量和sys/meta原类型；未知不猜str。
- OutputNodeForm复用值/变量/字段控件，聚合来源与字段语法草稿，支持显式结果required/description；删除绑定/节点不静默抹除flow声明及下游ref。
- 预检只展示规范副本；保存回传接纳同一当前契约，布局与兄弟字段保留；节点/流错误准确定位。output只接END，Loop成员入口禁选新output；手写非法草稿仍保留可取消。
- RED与回归日志按实际失败保存；退役伪输出执行配置及其专属测试直接删除，以当前正式绑定测试取代，不提供格式转换。
- 最终`frontend-delivery.log.gz`：1372/1372 PASS（27.02s），含design-tokens；`build-delivery.log`与`type-final.log` PASS；构建保留既有chunk-size/Rollup告警。
- 最终后端`unit-final.log`：4323 PASS、472 deselected、5既有ReAct warnings（191.21s）；make check0错误/0警告。此任务后端源码未变化；三份性能生成证据已保存并恢复旧原字节。
- 新链路专项25 PASS（`whole-source-specialty.log`），覆盖真实view palette/绑定/预检/保存/错误/删除/复制；Loop门禁另有5项。
- 前端V8范围taskOutputs/OutputNodeForm/v2IoNodes/IoSchemaDialog：1371全量运行100%语句/91.58%分支/89.13%函数；`frontend-final-types.log.gz`及frontend-coverage/coverage-summary.json。之后仅新增复制测试和删除不可达伪输出模板分支，最终1372全量另保存，不将此范围冒充整个前端覆盖率。

PG Task5容器身份复核后已单独移除；Task9将重新创建fresh环境验收。本任务不关闭整个Spec，后续结构化调用/表单及独立复核待Task7–9。
