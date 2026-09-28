# 集成测试节点顺序断言诊断

最终验收首轮运行 `uv run pytest -m integration tests/integration/workflow -q` 得到 **342 passed、1 failed**，失败参数为 `test_sync_api.py::test_falsey_corrupt_json_isolated_across_authoritative_paths[node-inputs-False]`。旧断言预期错误位置 `('nodes', 0, 'inputs')`，实际为 `('nodes', 1, 'inputs')`。测试库已在该次运行后恢复到入场 revision `w9e5c1a7f3d4`。

调查确认：`WorkflowDefinitionAsset.nodes` 关系未定义 `order_by`；测试直接修改 `row.nodes[0]`，而生产 `store._load_definition()` 在构造 DSL 时明确按节点行 ID 排序。因此关系列表的第一个对象并不保证是 DSL 索引 0。本次 P6 产品改动没有修改该读取排序。对失败参数单独执行一次及重复 8 次均通过，说明它受关系查询顺序影响；全套首轮的索引 1 结果与此原因一致。这里修的是测试断言的错误假设，并未改动产品载入行为或弱化“损坏字段必须给准确位置”的要求。

测试现在根据被损坏节点的行 ID，计算它在生产重建顺序中的索引，再断言精确的 Pydantic `loc`。修改后该参数化测试 [50/50 通过](ordering-targeted.log)，最终完整工作流集成 [343/343 通过](backend-integration.log)，[守卫与恢复记录](integration-guard.log)确认专用数据库的 host、port、库名、用户和实时身份，且 Alembic revision 从测试基线 v8 恢复为入场的 `w9e5c1a7f3d4`。首次失败的原始终端输出未单独落盘，本文件保留了当时的失败摘要和诊断步骤，不冒充原始日志。
