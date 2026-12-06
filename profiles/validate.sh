#!/usr/bin/env bash
set -euo pipefail
ROOT="$(pwd)"
python3 - "$ROOT" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "scripts"))
from agnostic_engine_gate_governance import validate_profile

expected = {
    "agnostic-contracts",
    "agnostic-contracting",
    "agnostic-contracted",
    "agnostic-contractor",
}
profiles = sorted((root / "profiles").glob("agnostic-*.json"))
observed = {path.stem for path in profiles}
if observed != expected:
    raise SystemExit(f"lifecycle profile set mismatch: expected={sorted(expected)} observed={sorted(observed)}")

required_evidence = {
    "uaapi-canonical-contract",
    "fsa-consumer-conformance",
    "global-policy-evaluation",
    "operation-identity",
    "writer-boundary-coverage",
}
for path in profiles:
    profile = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_profile(profile)
    if errors:
        raise SystemExit(f"{path.name}: {errors}")
    if profile.get("engine_id") != "agnostic-contract-lifecycle":
        raise SystemExit(f"{path.name}: unexpected engine identity")
    if profile.get("safety_class") != "plan_only" or profile.get("execution_boundary") != "plan_only":
        raise SystemExit(f"{path.name}: lifecycle profile must remain plan_only")
    if profile.get("mutation_classes") != ["none", "plan"]:
        raise SystemExit(f"{path.name}: unexpected mutation classes")
    if profile.get("provider_capabilities") or profile.get("credential_classes") or profile.get("workflow_bindings"):
        raise SystemExit(f"{path.name}: offline lifecycle profile cannot declare providers, credentials or workflows")
    actual = {item["id"] for item in profile["required_evidence"] if item["required"]}
    if not required_evidence.issubset(actual):
        raise SystemExit(f"{path.name}: required gate evidence is incomplete")
print(f"validated {len(profiles)} offline lifecycle gate profiles")
PY
