#!/usr/bin/env python3
"""FSA compatibility entry point for the canonical UAAPI composer.

The implementation is owned by UAAPI and consumed from the pinned runtime
copy under fsa-api/uaa. This module preserves the historical FSA CLI path.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ENGINE_PATH = Path(__file__).resolve().parents[1] / "uaa" / "scripts" / "compose_apis.py"
SPEC = importlib.util.spec_from_file_location("uaapi_compose_apis", ENGINE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load canonical UAAPI composer: {ENGINE_PATH}")
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)

CompositionError = ENGINE.CompositionError
RegistryError = ENGINE.CompositionError
compose = ENGINE.compose
main = ENGINE.main

if __name__ == "__main__":
    raise SystemExit(main())
