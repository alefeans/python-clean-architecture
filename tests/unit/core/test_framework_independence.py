import ast
from pathlib import Path

import pytest

CORE = Path(__file__).parents[3] / "app" / "core"
FORBIDDEN = (
    "structlog",
    "opentelemetry",
    "fastapi",
    "sqlmodel",
    "sqlalchemy",
    "app.logger",
    "app.infra",
)


def imported_modules(path: Path) -> set[str]:
    modules = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


@pytest.mark.parametrize(
    "path", sorted(CORE.rglob("*.py")), ids=lambda p: str(p.relative_to(CORE))
)
def test_core_imports_no_framework_or_infra(path):
    offending = {
        module
        for module in imported_modules(path)
        if any(module == name or module.startswith(f"{name}.") for name in FORBIDDEN)
    }
    assert offending == set()
