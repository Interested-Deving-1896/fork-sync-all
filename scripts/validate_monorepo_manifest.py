"""Import-compatible module name for the hyphenated manifest validator script.

The CLI remains validate-monorepo-manifest.py; Python callers import this
module using the conventional underscore spelling.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_validator_path = Path(__file__).with_name("validate-monorepo-manifest.py")
_spec = importlib.util.spec_from_file_location("_cge_manifest_validator", _validator_path)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Cannot load manifest validator from {_validator_path}")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

validate_manifest = _module.validate_manifest

__all__ = ["validate_manifest"]
