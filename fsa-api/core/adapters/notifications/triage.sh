#!/usr/bin/env bash
# POST /api/fsa/notifications/triage
# Auto-marks known-safe notification patterns as read.
# This adapter is plan-only until a verified operation-bound #1011 decision
# is enforced immediately before the notification mutation.
#
# Body (JSON): { "dry_run": true }
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

DRY_RUN="${BODY_dry_run:-true}"

if [[ "$DRY_RUN" != "true" && "$DRY_RUN" != "false" ]]; then
  fsa_error "invalid dry_run; expected boolean" 400
  exit 1
fi

if [[ "$DRY_RUN" != "true" ]]; then
  fsa_error "live notification triage denied: verified #1011 authorization is not integrated at this adapter boundary" 403
  exit 1
fi

NOTIF_SCRIPT="${_FSA_ROOT}/scripts/notifications.sh"
if [[ ! -f "$NOTIF_SCRIPT" ]]; then
  fsa_error "notifications.sh not found" 500
  exit 1
fi

# Read-only preview. The mutating --auto-triage path is unreachable.
output=$(GH_TOKEN="$GH_TOKEN" bash "$NOTIF_SCRIPT" --list --json 2>/dev/null | python3 -c "
import json, sys
data = json.load(sys.stdin)
safe_patterns = [
    'Mirror to OpenOS-Project-OSP', 'Sync btrfs-devel Branches',
    'Rate limit', 'rate limit', 'Quota', 'quota exhausted',
    'Dependabot', 'chore(deps)', 'chore: bump', 'build(deps)',
]
would_triage = [n for n in data if any(p in n.get('subject',{}).get('title','') for p in safe_patterns)]
print(json.dumps({'ok': True, 'dry_run': True, 'would_triage': len(would_triage), 'items': [n['id'] for n in would_triage]}))
" 2>/dev/null || echo '{"ok":false,"error":"failed to list notifications"}')
echo "$output"
