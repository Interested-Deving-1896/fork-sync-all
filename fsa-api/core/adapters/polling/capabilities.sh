#!/usr/bin/env bash
# GET /api/fsa/polling/capabilities
# Describes FSA's Agnostic Polling Engine without starting a scheduler.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"
python3 - <<'PY'
import json
print(json.dumps({
    "schema": "fsa.polling-capabilities/v1",
    "engine": "agnostic-polling",
    "mode": "planning-only",
    "read_only_default": True,
    "supports": [
        "bounded-interval-policy",
        "exponential-backoff",
        "pause-state",
        "utc-deadlines",
        "versioned-observation-schema"
    ],
    "performs_network_io": False,
    "performs_mutations": False,
    "authorization_required_for_provider_adapters": True
}, sort_keys=True))
PY
