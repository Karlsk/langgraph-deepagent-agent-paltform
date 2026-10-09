# Snippet config 准入分工

Ruling: Task2/3 pure snippet validation reuses existing validation rules without importing nodes.llm_node/http_node/react_node: those files register_node_type at module tail and import runtime LLM code. Existing LLM/HTTP/React config model shape + host static admission must be checked for selected/required nodes in Task4 composition before export/prepare (reuse formal models, no cloned fields/Node instantiation/client/register). Current loop/subworkflow/python/secret/port/ref rules remain enforced in pure scope. This follows Task4 existing static-admission responsibility, not permission to skip final config validity. If wrong, a selected malformed config might reach product output; Task4 and final acceptance must verify rejection/locality before delivery.

事实位置：app/workflow/nodes/llm_node.py:425、http_node.py:311、react_node.py:223；导入会注册节点。Task4 已计划复用静态准入事实，不允许因为本卡纯层边界跳过最终所选配置检查。纯层已有 secret/plaintext、loop、子流、Python、端口/引用规则继续生效。Task4及最终验收必须覆盖相关坏配置拒绝和无关坏配置不阻断两个方向。
