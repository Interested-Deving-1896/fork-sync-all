#!/usr/bin/env bash
# GET /api/fsa/skills/interoperability — normalized, read-only skill descriptors.
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

observed_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
exec python3 "${_FSA_ROOT}/scripts/agent-skills-interoperability.py" \
  --workspace-root "${_FSA_ROOT}" \
  list --provider "${QUERY_provider:-all}" \
  --source-id "${FSA_REPO:-fork-sync-all}" \
  --observed-at "${observed_at}"
