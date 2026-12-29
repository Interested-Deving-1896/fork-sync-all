#!/usr/bin/env bash
# POST /api/fsa/chain/flush
# Requests a full chain flush via full-chain-flush.yml workflow_dispatch.
# Body (JSON): {"aggressive":false,"ref":"main","dry_run":true}
#
# Dispatch is gated before quota checks or provider API calls. Live execution
# remains denied until the centralized #1011 verifier consumes an immutable,
# exact-target, one-time authorization decision at this writer boundary.
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

REF="${BODY_ref:-main}"
AGGRESSIVE="${BODY_aggressive:-false}"
DRY_RUN="${BODY_dry_run:-true}"

uaa_1011_writer_gate "fsa.chain.flush.dispatch" "$DRY_RUN"
exit 0
