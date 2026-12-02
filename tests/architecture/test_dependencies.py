"""Keep dependency direction enforceable as the project grows."""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def imports(path):
    package = ".".join(path.relative_to(ROOT).with_suffix("").parts[:-1])
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                yield resolve_name("." * node.level + (node.module or ""), package)
            elif node.module:
                yield node.module


@pytest.mark.parametrize(
    "layer, forbidden",
    [
        (
            "domain",
            (
                "app.application",
                "app.infrastructure",
                "app.api",
                "app.config",
                "app.main",
                "app.bootstrap",
                "httpx",
                "fastapi",
                "pydantic_settings",
            ),
        ),
        (
            "application",
            (
                "app.infrastructure",
                "app.api",
                "app.config",
                "app.main",
                "app.bootstrap",
                "httpx",
                "fastapi",
                "pydantic_settings",
            ),
        ),
        ("api", ("app.infrastructure", "app.main", "app.bootstrap", "httpx")),
        ("infrastructure", ("app.api", "app.main", "app.bootstrap", "fastapi")),
    ],
)
def test_layers_obey_dependency_boundaries(layer, forbidden):
    violations = []
    for path in (ROOT / "app" / layer).rglob("*.py"):
        for module in imports(path):
            if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden):
                violations.append(f"{path.relative_to(ROOT)} imports {module}")
    assert not violations, "\n".join(violations)
