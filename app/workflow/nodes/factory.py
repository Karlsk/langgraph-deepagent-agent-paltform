"""Node factory and plugin registry (CONTRACT §4.8, R4).

v2 shape: **one registry lookup, zero per-type branches, zero signature
probing**. Every registered class — built-in or plugin — exposes the uniform
constructor ``__init__(key, config, inputs=None, outputs=None, deps=None)``, and
capabilities reach nodes inside ``NodeDeps`` (§4.12) instead of as factory
parameters, so shipping a new node type never edits this module: it only calls
:func:`register_node_type` (built-in modules self-register at import).

``outputs`` is forwarded as ``node.outputs or None``: an *undeclared* contract
must not disable a node's frozen default outputs (§4.8), while an explicitly
declared one always wins.

``**ctor_kwargs`` is a verbatim passthrough for workflow-level knobs the graph
builder threads into the constructors that declare them (today: the
``features.allow_private_networks`` SSRF switch, which §4.8 keeps out of
``HTTPConfig``). The factory never inspects them — the caller decides, so a knob
no class declares fails loudly as a TypeError.

Note: this module has no frozen §4.x signature in CONTRACT v2; the shape above
is the P2 design decision recorded here and asserted by
``tests/unit/workflow/nodes/test_factory.py``.

Dependency red-line 2: never import registry / graph_builder here.
"""

from __future__ import annotations

from typing import Any, Protocol, cast, override
from collections.abc import Iterator, MutableMapping

from app.workflow.node_descriptors import NodeDescriptor
from app.workflow.node_types import (
    StaticCheck,
    _constructor,
    _construction_snapshot,
    _constructor_types,
    _unregister,
    register_type,
)

from app.workflow.dsl import FieldDef, Node
from app.workflow.nodes.base import BaseNode
from app.workflow.ports import NodeDeps


class _ConstructorRegistry(MutableMapping[str, type[BaseNode]]):
    """Compatibility view over the single registration map (AD-08 fixtures)."""

    @override
    def __getitem__(self, key: str) -> type[BaseNode]:
        value = _constructor(key)
        if value is None:
            raise KeyError(key)
        return value

    @override
    def __setitem__(self, key: str, value: type[BaseNode]) -> None:
        register_node_type(key, value)

    @override
    def __delitem__(self, key: str) -> None:
        _unregister(key)

    @override
    def __iter__(self) -> Iterator[str]:
        return iter(_constructor_types())

    @override
    def __len__(self) -> int:
        return len(_constructor_types())


_NODE_REGISTRY = _ConstructorRegistry()


class NodeConstructor(Protocol):
    """The uniform constructor shape every registered node class satisfies."""

    def __call__(  # noqa: D102 — protocol stub for the uniform node constructor
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
        **ctor_kwargs: Any,
    ) -> BaseNode: ...


def register_node_type(
    type_name: str,
    node_class: type[BaseNode],
    *,
    descriptor: NodeDescriptor | None = None,
    static_check: StaticCheck | None = None,
) -> None:
    """注册前校验 BaseNode 子类，否则 TypeError（R4）；同名覆盖 = 宿主插件重载."""
    if not (isinstance(node_class, type) and issubclass(node_class, BaseNode)):
        msg = f"node_class must be a BaseNode subclass, got {node_class!r}"
        raise TypeError(msg)
    register_type(type_name, node_class, descriptor=descriptor, static_check=static_check)


def list_node_types() -> list[str]:
    """返回已注册的节点类型名列表（DSL ``Node.type`` 精确匹配，无大小写别名）."""
    return list(_NODE_REGISTRY)


def create_node(node: Node, *, deps: NodeDeps | None = None, **ctor_kwargs: Any) -> BaseNode:
    """Build the node declared by ``node`` through a single registry lookup.

    未注册类型 → ValueError（消息含类型名 + 节点 key + 已注册清单 + 注册 API 提示）。
    """
    node_class, default_outputs = _construction_snapshot(node.type)
    if node_class is None:
        msg = (
            f"Unknown node type '{node.type}' (node {node.key!r}). "
            f"Registered types: {list_node_types()}. "
            "Use register_node_type() to add custom types."
        )
        raise ValueError(msg)
    ctor = cast("NodeConstructor", node_class)
    runtime = ctor(
        key=node.key,
        config=node.config,
        inputs=node.inputs,
        outputs=node.outputs or None,
        deps=deps,
        **ctor_kwargs,
    )
    # Preserve constructor-owned v2 defaults and all declared contracts. A
    # descriptor supplies a contract only where a plugin had no default of its
    # own; opaque registrations have no inferred defaults.
    if not node.outputs and not runtime.outputs and default_outputs:
        runtime.outputs = default_outputs
    return runtime


# 顶层导入置于文件底部（AD-04）：节点模块自注册需先拿到 register_node_type，
# 打破 factory <-> 节点模块的循环导入。
import app.workflow.nodes.http_node  # noqa: E402, F401 — 触发 "http" 自注册
import app.workflow.nodes.llm_node  # noqa: E402, F401 — 触发 "llm" 自注册
import app.workflow.nodes.loop_node  # noqa: E402, F401 — 触发 "loop" 自注册（TC-P2-09）
import app.workflow.nodes.python_node  # noqa: E402, F401 — 触发 "python" 自注册
import app.workflow.nodes.react_node  # noqa: E402, F401 — 触发 "react" 自注册
import app.workflow.nodes.subworkflow_node  # noqa: E402, F401 — 触发 "subworkflow" 自注册（S23/S24）
