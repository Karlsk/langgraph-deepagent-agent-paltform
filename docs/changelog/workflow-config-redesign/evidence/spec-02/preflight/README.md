# Spec 02 实施前检查（2026-10-14）

当前本地workflow-reimp，基准3ccf1f4a。Spec02设计及单一当前契约已收口，用户调用rdp-imp要求实施；用户已确认执行计划与CONTRACT§4.20增补，Task1已完成并提交c95dd761，Task2产品编码进行中。

复用刚完成的Spec01当前全量复验4198/1418及编译/类型/构建门禁，确认产品源码/测试/依赖锁未变化并核对92份源码指纹；实际数量以baseline-reference.json为准。本次没有重复全量基线，也不把它当Spec02通过证据。

原生SDK离线预探针使用HTTPX MockTransport，全部TCP被阻断，2次模拟请求分别验证成功与解析失败，无真实模型。include_raw保留parsed/raw/parsing_error，usage含input/output_token_details等附加字段；应用只投影in/out/total。初次因断言usage字典必须恰好3键而失败，原始日志保留，改为读取规定3键后通过；未修改产品逻辑或弱化业务类型要求。

安装版本：langchain-core1.5.4、langchain-openai1.0.2、langchain-anthropic1.5.5、langgraph1.2.11、pydantic2.11.1。当前OpenAI client.profile为None，with_structured_output可调用不表示provider实际支持原生。计划冻结显式模型资源能力声明，未知能力JSON，禁止按熟悉model_id推断。

上述预探针仅说明当时准备状态。此后Task1正式离线实验8项通过，关闭Anthropic实际包装/回调与StateGraph reducer并发/序列化门控，完整证据见experiments-initial.log与api-exploration-1x追加节。严格业务解析仍属Task7产品编码及验收。无实际vendor能力或性能SLO宣称。
