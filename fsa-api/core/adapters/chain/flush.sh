#!/usr/bin/env bash
# POST /api/fsa/chain/flush
# Requests a full chain flush via full-chain-flush.yml workflow_dispatch.
# Body (JSON): {"aggressive":false,"ref":"main","dry_run":true}
#
# Load only the UAA response/gate helpers here; do not source fsa-adapter.sh,
# which initializes platform credentials. Dispatch is gated before any
# credential initialization, quota checks, or provider API calls.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../../uaa" && pwd)"
source "$REPO_ROOT/lib/adapter.sh"

REF="${BODY_ref:-main}"
AGGRESSIVE="${BODY_aggressive:-false}"
DRY_RUN="${BODY_dry_run:-true}"

uaa_1011_writer_gate "fsa.chain.flush.dispatch" "$DRY_RUN"
exit 0
