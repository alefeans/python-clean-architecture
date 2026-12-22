import ast
import sys
from importlib.util import resolve_name
from pathlib import Path

import pytest

CORE = Path(__file__).parents[3] / "app" / "core"
ROOT = CORE.parents[1]


def package_of(path: Path) -> str:
    parts = path.relative_to(ROOT).with_suffix("").parts
    return ".".join(parts if path.name == "__init__.py" else parts[:-1]).removesuffix(
        ".__init__"
    )


def imported_modules(path: Path) -> set[str]:
    package = package_of(path)
    modules = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(resolve_name("." * node.level + (node.module or ""), package))
    return modules


def is_allowed(module: str) -> bool:
    return (
        module.split(".")[0] in sys.stdlib_module_names
        or module == "app.core"
        or module.startswith("app.core.")
    )


def test_core_modules_are_found():
    assert len(list(CORE.rglob("*.py"))) > 20


@pytest.mark.parametrize(
    "path", sorted(CORE.rglob("*.py")), ids=lambda p: str(p.relative_to(CORE))
)
def test_core_imports_only_the_standard_library_and_the_core(path):
    assert {m for m in imported_modules(path) if not is_allowed(m)} == set()
