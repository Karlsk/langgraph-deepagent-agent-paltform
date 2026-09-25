# EXP-CALLBACK：P3 离线回调与审计关联探索

日期：2026-09-25。状态：**CLOSED（技术可行性门禁）**。
探索子代理执行后，主代理独立复跑三个脚本，退出码均为 0。
本记录不代表生产接入、数据库配对或 P3 验收完成。

## 环境与隔离

基准源码 `12744a8`；没有生产代码或测试文件改动。
Python 3.13，langchain-core 1.5.4、langgraph 1.2.11、langfuse 3.9.1、
opentelemetry-sdk 1.34.1，使用项目已有 `.venv`，不升级依赖。

脚本以 `env -i PATH=/usr/bin:/bin` 启动，不读取项目配置或真实凭据；
SDK 导入前阻断 socket connect/connect_ex/create_connection。
真实 Langfuse SDK 与 CallbackHandler 使用假凭据，OTLP exporter 替换为内存 exporter，
模型为本地假 ChatModel，不调用网络、真实模型或 Langfuse 服务。

实验源码按原执行文本保存为 `.py.txt`，用于复现和审阅；它们包含在 SDK 导入前设置
禁网的实验引导段，不能直接作为生产模块或项目测试模板。正式测试须遵守顶层导入规范。

| 实验 | 脚本 | 独立复跑原始输出 | 结论 |
| --- | --- | --- | --- |
| callbacks | [源码](evidence/p3-callback/exp_callbacks.py.txt) | [输出](evidence/p3-callback/callbacks.log.txt) | chain→LLM 的 parent_run_id 传播正确，usage 为 3/2/5，真实 generation 属于指定 trace |
| context | [源码](evidence/p3-callback/exp_context.py.txt) | [输出](evidence/p3-callback/context.log.txt) | 两根 run 各 3 个 Send 实例，经 threadpool/独立 child invoke，6/6 上下文不串线 |
| span_return | [源码](evidence/p3-callback/exp_span_return.py.txt) | [输出](evidence/p3-callback/span_return.log.txt) | 两根 run 各 2 个同名 LLM 实例共享 handler，4 个 callback ID/span ID 唯一，逐项匹配导出的 trace/span 与 usage |

仓库根目录复现命令（三条原始实测使用 `/private/tmp/workflow-p3-callback-exp/exp_*.py`，
归档文件与其内容相同）：

```bash
env -i PATH=/usr/bin:/bin .venv/bin/python docs/changelog/workflow-reimp/evidence/p3-callback/exp_callbacks.py.txt
env -i PATH=/usr/bin:/bin .venv/bin/python docs/changelog/workflow-reimp/evidence/p3-callback/exp_context.py.txt
env -i PATH=/usr/bin:/bin .venv/bin/python docs/changelog/workflow-reimp/evidence/p3-callback/exp_span_return.py.txt
```

SDK 对假模型发出“无法识别模型名”的提示，仍产生真实 generation span；
没有把该提示隐藏为零警告，也没有由此推断真实模型名称或成本字段已验证。
探索过程曾因实验 child State 漏声明 `item` 出现 KeyError，补齐实验状态字段后通过；
初始 `flush_interval=3600` 导致 SDK 关闭等待过长，改为 0.1 秒后正常退出。
这两项是实验夹具修正，不是生产引擎修复。

## 已证明的实现路径

1. 宿主在运行上下文中使用 `start_as_current_observation(trace_context={"trace_id": ...})`
   指定根 trace。仅设置普通 LangChain metadata.trace_id 不会指定 OTel trace ID。
   引擎 `sys.trace_id`、RunContext 和审计行必须使用同一值。
2. 保留 LangGraph/RunnableConfig 的 callbacks 父链，假模型通过
   `llm.invoke(messages, config=config)` 得到正确 parent_run_id。
3. 宿主 CallbackHandler 子类在 `on_chat_model_start` 调用 super 后，按当前 callback
   `run_id` 读取 `self.runs[run_id].id/trace_id`，将值交给当前节点调用的独立上下文对象；
   `on_llm_end` 按同一 callback ID 取得 AIMessage.usage_metadata。
   每实例的 worker/start/end 经 thread ID 断言为同线程，ContextVar token 在 finally 复位。
4. 实测同一 handler 同时服务两根 run 和四个同名实例；每实例的 span ID 与内存导出器
   中真实 generation span 精确相等，A/B trace 分离，iteration 0/1 的 usage 分别为 1/4/5、2/5/7。
   不使用共享 `last_trace_id` 关联并发节点。

生产宿主适配器可向引擎已有调用上下文写入 NodeMeta，而引擎不导入 Langfuse/宿主包；
无需新增 NodeDeps 插槽或修改 RunRecorder 冻结签名。
SDK 的 `runs` 是内部映射，必须把依赖限制在宿主适配器，属性缺失/SDK 回调失败时安全降级，
并以真实 SDK 的离线测试锁住当前版本行为。

## 安装包源码核对

以下行号对应上述安装版本，供升级时重新核验，不是跨版本稳定接口承诺：

- langchain_core/language_models/chat_models.py:463–486、1641–1657、1695–1703：invoke 配置及回调分发。
- langfuse/langchain/CallbackHandler.py:382–399、561–590、811–816：按 callback run_id 建立并缓存 observation；
  400–437、884–917：结束移除与 usage 处理。
- langfuse/_client/span.py:124–125：真实 observation trace_id/id。
- langfuse/_client/client.py:1092–1131：带 trace_context 的 observation。
- starlette/concurrency.py:35–37、anyio/_backends/_asyncio.py:961–967：线程池 context 传播；
  langgraph/pregel/_executor.py:54–72：Send 工作项 copy_context。

## 留给生产 TDD 与验收的事项

- BaseNode→NodeMeta→DB 的完整链路，异常和 tenacity 重试的 token 复位、span/usage 对应及失败降级。
- 同 node_key 并发审计行的 start/finish 配对；本实验没有数据库事务，不证明此项。
- 串行 loop 的跨 cursor 调用生命周期，不得把单次调用的 ContextVar 自动当作跨 tick 状态。
- 禁用 tracing、exporter 失败及 SDK 内部属性变化时，业务执行仍成功。
- 输出 span token 属性与持久化 tokens 的一致性。
- 真实平台 UI 可见性另行环境联调；本门禁不声称验证了远端平台。
