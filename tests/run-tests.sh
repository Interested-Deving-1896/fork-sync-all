#!/usr/bin/env bash
set -euo pipefail
ROOT="$(pwd)"
python3 - "$ROOT" <<'PY'
import runpy
import sys
import traceback
from pathlib import Path

root = Path(sys.argv[1]).resolve()
test_file = root / "tests" / "test_agnostic_engine_gate_governance.py"
namespace = runpy.run_path(str(test_file))
tests = sorted((name, value) for name, value in namespace.items()
               if name.startswith("test_") and callable(value))
if not tests:
    raise SystemExit("no focused gate-governance tests discovered")
failures = []
for name, test in tests:
    try:
        test()
        print(f"PASS {name}")
    except Exception:
        failures.append(name)
        print(f"FAIL {name}")
        traceback.print_exc()
print(f"{len(tests) - len(failures)} passed; {len(failures)} failed")
raise SystemExit(1 if failures else 0)
PY
