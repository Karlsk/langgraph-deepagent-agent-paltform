# Binding Global Constraints

- 仅 EXP-P6-03、TC-P6-03-01..06。现有 llm/http/python/react/subworkflow/loop 与结构合法未知插件无损复制；不新增节点、迁移、执行器、片段库或 P7/P8 能力，不放开同图 loop 嵌套/body fan-out。
- 根是当前规范草稿，合法 ID 与路径一致，新建根不要求已保存；子流仍是 DB 已提交不可变 pin。导出缺 pin 只改隔离副本，prepare 不升级 pin；三条产品链最后经正式完整校验与假能力执行。
- `format=workflow-snippet`、严格整数 `snippet_version=1`、`schema_version="2"`；原 node.key 上限 128。default 未声明/null、嵌套 fields、未知 config 保真；不修改普通 DSL model_dump 或 P6-02 任意 selector serializer。
- 先保留全部目标 key 和片段原 key，依源顺序分配 `_copy`、`_copy_2`…；仅冲突新 key 可截短基干。结构 key/边端点/body/layout 同步；路径对原输入一次转换，外部 target 不再次内部改名。
- 正式值位置仅 node.inputs、subworkflow.config.inputs_mapping、loop.config.items/while/exit_when、保留边条件 left/right。转义 `$${...}` 原字节、静态代码/config/default/普通字面路径保持；旧 `rewrite_ref_paths` 签名与行为不变，私有适配复用正式提取/解析，不求值。
- 源必须在原拓扑证明选区及必要依赖；未知或歧义相关作用域拒绝，无关语义问题不阻断。导入重建真实引用/uses，metadata 不能授权。合法绑定后的待接线问题是 draft_issues，内部非法 ref/body/端点/子流闭包仍阻断；不得全量校验后丢错或按同一码统一降级。
- bindings 仅完整路径重定向，不是 P6-02 字面替身；父子实际路径分别绑定。generated 原路径不重绑；合法目标 sys 读取按使用位置证明。目录无 values/default/密钥内容，保持原 VariableCatalog 五段接口。
- 默认正整数：request/完整 response 各 4,194,304 bytes，片段节点 512，单图/候选和必要子闭包累计节点 2,048、边 8,192，JSON 根容器深度 1、上限 64；正式 fields 深度仍 3。实际字节流早止，拒绝重复 JSON key/非法 Unicode/非有限数；超限 413，不截断或返回部分补丁。
- `/api/v1/workflows/{workflow_id}/snippet`、`/snippet/prepare` 均 POST、`require_workflow_admin`、独立默认 `20 per minute`；信封 `{code,message,data}`。缺绑定 200/ready=false/prepared=null，非法输入 422，必要事实不可读 503，未知故障 500 脱敏。
- 不写定义/版本/引用/审计/镜像/checkpoint/聊天/Valkey，不改 registry，不创建 run/trace 或执行节点；不解密、不创建能力客户端、不访问网络。保持 caller 事务和 ORM new/dirty 不变，事实来自一致已提交视图。
- UI 临时多选与配置焦点分离；仅明确复制写剪贴板，失败可手动复制，粘贴用文本。全部构建成功才替换 definition/nodes/edges/baseline，保留旧图/global/status/version/entry，整体平移布局并标 dirty。代次及原快照防止旧 success/error、重复应用；不存浏览器或服务端历史。
- 引擎不依赖宿主/core/schema/service；共享数据模型单点，不复制 Node/Edge/FieldDef/RunResult。旧 public signature、Phase、异常族和正式 save/publish/tasks/chat/SSE/debug/catalog 不变；imports/structlog/限流遵循 AGENTS.md。
- RED→GREEN→REFACTOR；每卡 `uv run pytest -m unit`、`make lint`、`make typecheck`，前端卡另跑全量 Vitest/强制 type/build。新增/改动可执行行前后端分别总体及每个非零变更文件 ≥80%；最终同快照七维验收。
- 沿用当前 `workflow-reimp` 分支，顺序派发新实施子代理，主代理派独立 SPEC/QUALITY 复核；实施者不再委派。完成一次整段复核及必要限定修复复核，重要问题未关闭不进入下卡。不 push/merge/deploy/reset。
- 保存原始 RED/GREEN、exit、源码指纹、复核/裁决/限制到 evidence/p6-03，归档可读后才清本轮临时记录；不清理此前保留的数据/容器。提交只暂存本卡显式文件。

