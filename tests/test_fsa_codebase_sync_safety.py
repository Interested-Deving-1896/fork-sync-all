"""Regression tests for FSA codebase-sync mutation gating."""

import ast
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SYNC_ADAPTER = ROOT / "fsa-api" / "core" / "adapters" / "codebase" / "sync.sh"


def embedded_python() -> ast.Module:
    source = SYNC_ADAPTER.read_text()
    match = re.search(r"python3 - << PYEOF\n(.*?)\nPYEOF", source, re.DOTALL)
    assert match, "codebase sync adapter must retain its embedded Python entrypoint"
    return ast.parse(match.group(1))


def test_dry_run_dominates_force_before_provider_dispatch() -> None:
    module = embedded_python()
    dry_run_guards = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == "dry_run"
    ]

    assert len(dry_run_guards) == 1, "one unconditional dry_run mutation gate is required"
    guard = dry_run_guards[0]
    assert any(
        isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and target.value.id == "result"
            and isinstance(target.slice, ast.Constant)
            and target.slice.value == "action"
            for target in node.targets
        )
        and isinstance(node.value, ast.Constant)
        and node.value.value == "dry_run"
        for node in ast.walk(ast.Module(body=guard.body, type_ignores=[]))
    ), "dry-run branch must report a non-mutating dry_run action"

    dispatch_calls = [
        node
        for node in ast.walk(ast.Module(body=guard.orelse, type_ignores=[]))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "urlopen"
    ]
    assert dispatch_calls, "provider dispatch must exist only in the non-dry-run branch"
