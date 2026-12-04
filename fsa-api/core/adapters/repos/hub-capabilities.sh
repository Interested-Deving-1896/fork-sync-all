#!/usr/bin/env bash
# GET /api/fsa/repos/hub/capabilities
# Read-only capability declaration. Does not query providers or invoke writers.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../" && pwd)"
CONFIG="$ROOT/fsa-api/config/git-repo-adhoc.yml"
python3 - "$CONFIG" <<'PY'
import json, sys
try:
    import yaml
except ImportError:
    print(json.dumps({"ok":False,"error":"PyYAML unavailable","inventory_state":"unknown"}))
    raise SystemExit(0)
with open(sys.argv[1], encoding="utf-8") as stream:
    config = yaml.safe_load(stream) or {}
hub = config.get("hub", {})
print(json.dumps({
    "ok": True,
    "schema_version": config.get("schema_version"),
    "hub_id": hub.get("id"),
    "owner_system": hub.get("owner_system"),
    "inventory_state": hub.get("inventory_state", "unknown"),
    "activation": hub.get("activation", {"enabled": False}),
    "capabilities": hub.get("capabilities", []),
    "provider_scope": hub.get("provider_scope", {}),
    "policy": hub.get("policy", {}),
}, sort_keys=True))
PY
