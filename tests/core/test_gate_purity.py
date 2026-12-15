import ast
from pathlib import Path

FORBIDDEN_PREFIXES = (
    "intentlock.agent",
    "intentlock.env",
    "intentlock.detector",
    "intentlock.bench",
    "intentlock.api",
    "intentlock.defenses",
    "openai",
    "google",
    "httpx",
    "requests",
    "urllib",
    "socket",
    "fastapi",
    "sklearn",
    "anthropic",
)


def test_gate_imports_are_pure() -> None:
    gate_path = Path(__file__).resolve().parents[2] / "src" / "intentlock" / "core" / "gate.py"
    tree = ast.parse(gate_path.read_text(encoding="utf-8"), filename=str(gate_path))

    imported_modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.append(node.module)

    for mod in imported_modules:
        for forbidden in FORBIDDEN_PREFIXES:
            assert mod != forbidden and not mod.startswith(f"{forbidden}."), (
                f"Forbidden import in gate.py: {mod}"
            )
