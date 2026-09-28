# Task 5 实施报告

- 范围：P6-01A Task 5 / TC-P6-01A-02 的 LLM、HTTP、Python、React 节点表单与变量目录；基线 `6de8af8`，当前 `workflow-reimp` 分支，共享目录。
- 依据：CONTRACT-v2 §4.1/4.3/4.6/4.8/4.16、spec-p6-01a-v2-editor、已批准 Task 5 计划与 brief。未发现契约矛盾。无后端修改；未实施 Task 6 loop/subworkflow/branch 专用 UI 或 Task 7 发布。
- 实施后由主代理派独立复核；此报告不替代独立复核或最终验收。

## 实现与决策

1. `NodeConfigPanel` 接收完整 `NodeV2DTO`；key/name 分开，key 由已有原子重命名路径改写引用，LLM/React 提供 Answer，输出使用递归 `FieldDefEditor`。设计器所选节点接入表单，同时保留完整节点 JSON。
2. LLM 保留 provider 分组模型选择与 env 模型回退。四类表单按冻结 inputs/config 分界编辑；值字段使用逐字段 JSON 控件，支持任意 JSON 字面量、模板、ref，不用旧 dot-path 输入。React 工具放 `inputs.tools`，MCP 与迭代上限留 config；Python 只有 code/sandboxed 配置，显式 main/inputs/outputs 说明。
3. `NodeValueFieldsV2` / `NodePortsFormV2` 复用端口控件；只 patch 对应字段，未编辑字段原样保留。非法 ref 属于合法 JSON 时不自动清理、归一化或过滤，由后端预检给出 issue。未知插件使用通用 JSON 后备，不限制其合法配置键。
4. `nodeCatalog` 默认值根据后端六种注册类型逐项核对：HTTP verify_ssl=false、mock_responses=null；Python sandboxed=false；React 继承 LLMConfig；P4 子流 inputs_mapping/version/timeout；loop 默认参数。新增独立 DEFAULT_INPUTS / DEFAULT_OUTPUTS，删除旧 config.prompt/system_prompt/url/body_template/response_path/python.inputs/input_map/inherit_input 的生成。Python outputs 留空待显式声明；子流 outputs 待服务端同步，不伪造可运行定义。
5. 暂定选择器只投影当前声明、已知默认 outputs 和保留系统键；object 子字段递归（深度 3），json 不展开、无 secrets/tool 目录。预检后只用权威 catalog；路径完整落 `{ref:[...]}` / `${...}`。路径段含点或花括号时只允许 ref，避免产生歧义模板。目录不声称当前节点可见性已通过，后端仍最终验证。
6. 显式“预检（不保存）”调用 validate；规范化副本/warnings 单独展示，不替换草稿或 status/version、不 PUT。“读取已保存目录”调用 GET /catalog，只在干净且与已加载/已保存定义一致时启用。修订计数淘汰迟到响应。文档/画布/面板及非法 JSON 编辑都清除 catalog。保存仍预检完整原稿 → PUT 独立再校验 → 完整权威结果刷新。
7. 未完成 JSON 保留本地文本并阻止保存、切换选择、完整 JSON 覆盖及离开；允许修正原字段。key 在局部草稿无效时禁止改名，避免重挂载丢稿。不完整节点 JSON 留作本地草稿，不送专用表单崩溃。

## RED → GREEN 证据

- 初始 RED：`cd agent-web && npm test -- tests/components/workflow-node-forms-v2.spec.ts tests/components/variable-picker-v2.spec.ts`，2026-09-28 14:27，2 files failed，6 assertions failed；四类 inputs 控件/Answer/key-name 尚不存在，默认 HTTP 配置仍为 v1；VariablePickerV2 尚不存在导致该 suite 导入失败。此前误在根目录运行 npm 的 ENOENT 只是命令目录错误，不作为 RED 证据，随即在 agent-web 重跑。
- 首轮 GREEN：同命令，14:31，2 files / 9 tests passed。
- 目录与设计器 RED：`npm test --prefix agent-web -- tests/composables/use-workflow-designer-v2.spec.ts tests/views/workflow-designer-v2.spec.ts tests/api/workflow.spec.ts`，14:31，3 files failed，5 failed / 34 passed；缺少 preflight、loadCatalog、invalidateCatalog、GET catalog 与所选节点表单。含“无效 JSON 编辑期间迟到预检丢弃”的断言。
- 目录与设计器 GREEN：同命令，14:33，3 files / 39 tests passed。
- 补充边界 RED：`npm test --prefix agent-web -- tests/views/workflow-designer-v2.spec.ts tests/components/variable-picker-v2.spec.ts`，14:36，3 failed / 16 passed：无效输入草稿期间 key 仍可编辑；不完整节点 JSON 导致 undefined config 渲染异常；带点 config key 仍可生成歧义模板。原始输出见 `docs/changelog/workflow-reimp/evidence/p6-01a/task-5/draft-boundaries-red.log`。
- 补充边界 GREEN：同命令，14:36，2 files / 19 tests passed；后续增加实际变量插入、React tools/config、chat/loop/state/default outputs 的覆盖用例。

## 旧测试迁移

全量首跑暴露 5 files / 47 failures，均为旧 v1 表单接口或旧 config 默认值断言。迁移 HTTP/Python/panel 测试到真实 v2 DOM 行为，并保留：readonly 无写入、输入修改不改 props、未知 config 字段不丢、provider/ref-env 映射、凭据输入禁区、JSON 错误保留、代码沙箱限制说明、后端 422 最终裁决、name/key 分离、删除使用 key。废弃断言（config.inputs dot-path、旧 state 代码模式、删除 sandboxed、禁止 api_key_env、旧子流字段）改为当前冻结契约；不是删除安全验证来换绿。子流旧独立测试保持到 Task 6 迁移，当前 v2 面板不给它旧 v1 表单入口。

## 最终门禁

- 焦点节点/变量测试：2 files / 14 tests passed。
- 全量 frontend Vitest + V8 coverage：77 files / **793 tests passed**；无真实网络/LLM。API/provider 均 mock，Element Plus 在相关组件测试中 stub。
- `npm run type-check --prefix agent-web`：通过。
- `npm run build --prefix agent-web`：通过。现有 >500 kB chunk 提示及依赖 PURE annotation 提示非失败，未扩大为拆包任务。
- `git diff --check`：通过。
- 不改后端，按本 spec §4 前端任务门禁未重复后端 unit/lint/typecheck。

覆盖率命令：

```sh
npm test --prefix agent-web -- --coverage --coverage.reporter=text --coverage.reporter=json-summary \
  --coverage.include='src/views/workflow/panel/NodePortsFormV2.vue' \
  --coverage.include='src/views/workflow/panel/NodeValueFieldsV2.vue' \
  --coverage.include='src/views/workflow/panel/VariablePickerV2.vue' \
  --coverage.include='src/composables/useWorkflowDesignerV2.ts' \
  --coverage.include='src/views/workflow/panel/LlmNodeForm.vue' \
  --coverage.include='src/views/workflow/panel/HttpNodeForm.vue' \
  --coverage.include='src/views/workflow/panel/PythonNodeForm.vue' \
  --coverage.include='src/views/workflow/panel/ReactNodeForm.vue' \
  --coverage.include='src/views/workflow/panel/NodeConfigPanel.vue' \
  --coverage.include='src/views/workflow/canvas/nodeCatalog.ts'
```

| 文件 | 行 | 分支 | 函数 |
| --- | ---: | ---: | ---: |
| 新 NodePortsFormV2.vue | 100% | 95% | 100% |
| 新 NodeValueFieldsV2.vue | 100% | 89.47% | 90.90% |
| 新 VariablePickerV2.vue | 100% | 86.66% | 100% |
| useWorkflowDesignerV2.ts | 94.16% | 87.50% | 100% |
| NodeConfigPanel.vue | 100% | 100% | 100% |
| LlmNodeForm.vue | 100% | 87.50% | 83.33% |
| Http/Python/ReactNodeForm.vue | 100% | 100% | 100% |
| nodeCatalog.ts | 100% | 100% | 100% |
| 上述整体 | 97.53% | 89.70% | 96.20% |

持久原始日志：`docs/changelog/workflow-reimp/evidence/p6-01a/task-5/` 的 `vitest-coverage.log`、`coverage-summary.json`、`build.log`、`draft-boundaries-red.log`。Node 本机 `--localstorage-file` warning 为既有环境提示。

## 风险与交接

- 节点值使用可保真逐字段 JSON 编辑，复杂 headers/messages/tools 不另做多层表格 UI；字符串需要双引号，控件有明确文案。
- 暂定与权威目录都不是 per-node 引用可见性的本地判定器；可见性、输入类型、插件可执行性仍交由后端。
- 子流/loop 的 dedicated forms 和 topology 改动留 Task 6；本任务仅维护准确默认值，不在 palette 新增 P7/P8 节点或假运行入口。
- 无浏览器真后端联调，本任务通过 DOM 组件与 mock API 行为验收；整体 Task 8 继续实际画布走查。
