#!/usr/bin/env bash
# POST /api/fsa/repos/onboard
# Produces a plan only. Live onboarding dispatch remains disabled until this
# adapter consumes a verified, immutable, one-time #1011 authorization.
#
# Body (JSON): { "repo": "repo-name", "dry_run": true }
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

REPO_NAME="${BODY_repo:-}"
DRY_RUN="${BODY_dry_run:-true}"

if [[ -z "$REPO_NAME" ]]; then
  fsa_error "Missing required field: repo" 400
  exit 1
fi

if [[ "$DRY_RUN" != "true" && "$DRY_RUN" != "false" ]]; then
  fsa_error "invalid dry_run; expected boolean" 400
  exit 1
fi

if [[ "$DRY_RUN" != "true" ]]; then
  fsa_error "live repository onboarding denied: verified #1011 authorization is not integrated at this adapter boundary" 403
  exit 1
fi

printf '{"ok":true,"action":"plan_only","dry_run":true,"repo":"%s","dispatch_performed":false}\n' "$REPO_NAME"
exit 0
