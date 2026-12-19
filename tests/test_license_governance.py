"""Tests for FSA's advisory license-governance foundation."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("license_governance", ROOT / "scripts/license-governance.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_parses_dual_license_as_alternatives():
    ast = MODULE.parse_expression("MIT OR GPL-3.0-only")
    assert ast["op"] == "OR"
    assert ast["left"]["id"] == "MIT"
    assert ast["right"]["id"] == "GPL-3.0-only"


def test_parses_multi_license_and_grouping_precedence():
    ast = MODULE.parse_expression("(MIT OR Apache-2.0) AND BSD-3-Clause")
    assert ast["op"] == "AND"
    assert ast["left"]["op"] == "OR"
    assert ast["right"]["id"] == "BSD-3-Clause"


def test_parses_license_exception():
    ast = MODULE.parse_expression("GPL-2.0-only WITH Classpath-exception-2.0")
    assert ast["op"] == "WITH"
    assert ast["license"]["id"] == "GPL-2.0-only"
    assert ast["exception"] == "Classpath-exception-2.0"


def test_rejects_malformed_expressions():
    for expression in ("", "MIT AND", "(MIT OR Apache-2.0", "MIT WITH"):
        try:
            MODULE.parse_expression(expression)
        except MODULE.ExpressionError:
            pass
        else:
            raise AssertionError(f"expected invalid expression: {expression!r}")


def test_registry_defines_six_separate_engines_and_no_auto_relicensing():
    registry = json.loads((ROOT / "config/license-governance-engines.json").read_text())
    assert len(registry["engines"]) == 6
    assert {item["id"] for item in registry["engines"]} == {
        "agnostic-common-licenses", "agnostic-dual-multi-licenses",
        "agnostic-compatible-licenses", "agnostic-lgpl",
        "agnostic-gplv3", "agnostic-gpl-3-0-only",
    }
    assert registry["policy"]["never_auto_relicense"] is True
    assert registry["engines"][-1]["spdx_identifier"] == "GPL-3.0-only"


def test_cli_labels_result_as_syntax_only():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/license-governance.py"), "MIT OR Apache-2.0"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["assessment"] == "syntax_parsed_only"


def test_supports_document_reference_and_trailing_whitespace():
    ast = MODULE.parse_expression("DocumentRef-thirdparty:LicenseRef-Proprietary ")
    assert ast["id"] == "DocumentRef-thirdparty:LicenseRef-Proprietary"
