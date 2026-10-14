"""Reproducible read-only comparison with the approved Spec 01 product baseline."""

import ast
import json
import subprocess
from pathlib import Path

from rich.console import Console

BASE = "f0ec797ba273b46a08a74dee81dbecbf29de13ce"
ROOT = Path(__file__).resolve().parents[6]
FILES = [
    "app/workflow/dsl.py",
    "app/workflow/ports.py",
    "app/workflow/models.py",
    "app/workflow/nodes/base.py",
    "app/workflow/nodes/factory.py",
    "app/workflow/nodes/llm_node.py",
    "app/workflow/nodes/react_node.py",
    "app/workflow/validation.py",
    "app/workflow/catalog.py",
    "app/workflow/graph_builder.py",
    "app/workflow/registry.py",
    "app/services/llm/provider_service.py",
    "app/services/llm/llm_store.py",
]


def signatures(tree: ast.Module) -> dict[str, str]:
    """Collect existing public functions and constructor signatures without importing clients."""
    values: dict[str, str] = {}
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
            values[item.name] = ast.unparse(item.args) + " -> " + ast.unparse(item.returns or ast.Constant(None))
        if isinstance(item, ast.ClassDef):
            for member in item.body:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    not member.name.startswith("_") or member.name == "__init__"
                ):
                    values[item.name + "." + member.name] = (
                        ast.unparse(member.args) + " -> " + ast.unparse(member.returns or ast.Constant(None))
                    )
    return values


def routes(tree: ast.Module) -> list[str]:
    """Read literal route declarations in registration order."""
    return [
        ast.unparse(decorator.func) + " " + str(decorator.args[0].value)
        for item in tree.body
        if isinstance(item, ast.AsyncFunctionDef)
        for decorator in item.decorator_list
        if isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and isinstance(decorator.func.value, ast.Name)
        and decorator.func.value.id == "router"
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
    ]


def baseline(path: str) -> ast.Module:
    """Read only the recorded Git baseline, never the working tree's user changes."""
    return ast.parse(subprocess.check_output(["git", "show", BASE + ":" + path], cwd=ROOT, text=True))  # noqa: S603, S607


def require(condition: bool, detail: object) -> None:
    """Fail the acceptance command even when Python optimization is enabled."""
    if not condition:
        raise RuntimeError(str(detail))


def main() -> None:
    """Assert frozen compatibility, approved extensions and pure dependency direction."""
    checked: list[str] = []
    approved = {
        "app/workflow/nodes/factory.py": "register_node_type",
        "app/services/llm/llm_store.py": "build_chat_model",
    }
    for path in FILES:
        old, current = signatures(baseline(path)), signatures(ast.parse((ROOT / path).read_text()))
        for name, signature in old.items():
            if name == approved.get(path):
                continue
            require(current.get(name) == signature, (path, name, signature, current.get(name)))
            checked.append(path + ":" + name)
    api_path = "app/workflow/api.py"
    old_routes = routes(baseline(api_path))
    new_routes = routes(ast.parse((ROOT / api_path).read_text()))
    require(set(old_routes) <= set(new_routes), "existing routes must remain")
    require(
        new_routes.index("router.get /workflows/node-types")
        < next(index for index, path in enumerate(new_routes) if "{workflow_id}" in path),
        "descriptor route must precede dynamic routes",
    )
    pure = ["node_configs.py", "node_descriptors.py", "node_types.py", "validation.py", "catalog.py"]
    for name in pure:
        tree = ast.parse((ROOT / "app/workflow" / name).read_text())
        for item in ast.walk(tree):
            modules = (
                [item.module or ""]
                if isinstance(item, ast.ImportFrom)
                else [alias.name for alias in item.names]
                if isinstance(item, ast.Import)
                else []
            )
            require(
                not any(module.startswith(("app.core", "app.services", "app.workflow.nodes")) for module in modules),
                (name, modules),
            )
    result = {
        "baseline": BASE,
        "unchanged_public_signatures": checked,
        "approved_signature_extensions": approved,
        "old_routes_retained": old_routes,
        "added_routes": sorted(set(new_routes) - set(old_routes)),
        "pure_dependency_checks": pure,
    }
    (Path(__file__).parent / "contracts.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    Console().print(
        f"[green]Compatibility passed: {len(checked)} unchanged signatures; {len(old_routes)} routes retained; 5 pure modules.[/green]"
    )


if __name__ == "__main__":
    main()
