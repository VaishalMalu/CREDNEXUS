"""Architectural fitness tests enforcing strict Modular Monolith domain boundaries."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES_DIR = ROOT / "src" / "crednexus" / "modules"
SCHEMAS_DIR = ROOT / "api" / "schemas"


def _iter_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def test_domain_modules_never_import_api_layer() -> None:
    violations: list[str] = []
    for py_file in MODULES_DIR.rglob("*.py"):
        for mod in _iter_imports(py_file):
            if mod == "api" or mod.startswith("api.") or mod == "apps" or mod.startswith("apps."):
                violations.append(f"{py_file.relative_to(ROOT)} imports {mod}")
    assert not violations, f"Domain modules must not import API layer: {violations}"


def test_no_cross_module_internal_imports() -> None:
    violations: list[str] = []
    for mod_dir in MODULES_DIR.iterdir():
        if not mod_dir.is_dir() or mod_dir.name.startswith("__"):
            continue
        own_module = mod_dir.name
        for py_file in mod_dir.rglob("*.py"):
            for imp in _iter_imports(py_file):
                if imp.startswith("crednexus.modules."):
                    parts = imp.split(".")
                    # parts: ["crednexus", "modules", "<other_mod>", ...]
                    if len(parts) >= 4 and parts[2] != own_module:
                        violations.append(f"{py_file.relative_to(ROOT)} -> {imp}")
    assert not violations, (
        "Cross-module internal imports violate Modular Monolith boundaries "
        f"(import module root or shared contracts instead): {violations}"
    )


def test_api_schemas_stay_pure_validators() -> None:
    violations: list[str] = []
    for py_file in SCHEMAS_DIR.rglob("*.py"):
        for imp in _iter_imports(py_file):
            if imp.startswith("sqlalchemy") or imp.startswith("api.controllers"):
                violations.append(f"{py_file.relative_to(ROOT)} imports {imp}")
    assert not violations, f"API schemas must remain pure Pydantic validators: {violations}"
